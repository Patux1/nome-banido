"""O diário: o que se tira de uma partida para a outra. A sequência de derrotas da sessão, o caderno de confrontos e o quanto a chance do draft acerta.

Nada aqui decide por você. O aviso de derrotas seguidas é só um aviso, o caderno é seu, e a conferência da previsão existe para você saber o quanto
dá para confiar no número que o app mostra na seleção.
"""
import json
import math
import time

GAP = 2 * 3600              # menos que isso entre o fim de uma partida e o começo da outra: é a mesma sessão
STOP = 3                    # derrotas seguidas que acendem o aviso
COOL = 3 * 3600             # parado há mais tempo que isso, a sessão acabou e o aviso sai do Início
BANDS = (("Draft difícil", 0, .47), ("Draft parelho", .47, .53), ("Draft a favor", .53, 1.01))
TEXT = 1200                 # tamanho máximo de uma anotação


class Diary:
    def __init__(self, svc):
        self.svc, self.db, self.memo = svc, svc.db, (None, None)

    # --- sessão ---------------------------------------------------------------------
    def sessions(self):
        """As suas partidas guardadas, em sessões, da mais velha para a mais nova."""
        out = []
        for r in self.db.all("SELECT match_id, ts, duration, win FROM mine ORDER BY ts"):
            at = r["ts"] / 1000
            if not out or at - out[-1][-1]["end"] > GAP:
                out.append([])
            out[-1].append({"id": r["match_id"], "at": at, "end": at + (r["duration"] or 0), "win": bool(r["win"])})
        return out

    def tilt(self, match=None, now=None):
        """Três derrotas seguidas ou mais na mesma sessão. Sem `match`, olha a de agora, e só enquanto ela está quente. Com `match`, conta até ela.
        `after`: das outras vezes em que você continuou depois de três seguidas, quantas foram e quantas venceu."""
        all_ = self.sessions()
        s = next((s for s in all_ if any(g["id"] == match for g in s)), None) if match else all_[-1] if all_ else None
        if not s:
            return None
        if match:
            s = s[:next(n for n, g in enumerate(s) if g["id"] == match) + 1]
        run = 0
        while run < len(s) and not s[-1 - run]["win"]:
            run += 1
        hot = (now or time.time()) - s[-1]["end"] < COOL
        if run < STOP or not (match or hot):
            return None
        after = []
        for x in all_:
            lost = 0
            for g in x:
                if lost >= STOP:
                    after.append(g["win"])
                lost = 0 if g["win"] else lost + 1
        return {"n": run, "long": round(s[-1]["end"] - s[-run]["at"]), "hot": hot, "after": [len(after), sum(after)], "match": s[-1]["id"]}

    # --- caderno de confrontos ---------------------------------------------------------
    def faced(self):
        """{campeão: as suas partidas contra ele na rota, da mais nova para a mais velha}."""
        key = (*self.db.one("SELECT COUNT(*), MAX(ts), MAX(rowid) FROM parts WHERE source='mine' AND me=1"), self.db.get("owner"), self.db.get("rows_version"))
        if self.memo[0] != key:
            out = {}
            for r in self.db.all("SELECT match_id, ts, champ, role, win, opp, data FROM parts WHERE source='mine' AND me=1 AND opp IS NOT NULL ORDER BY ts DESC"):
                p = json.loads(r["data"]).get("p") or {}
                out.setdefault(r["opp"], []).append({"id": r["match_id"], "ts": r["ts"], "champ": r["champ"], "role": r["role"], "win": bool(r["win"]), "gd": p.get("e_gd")})
            self.memo = (key, out)
        return self.memo[1]

    def notes(self):
        return {r["champ"]: {"text": r["text"], "at": r["at"]} for r in self.db.all("SELECT champ, text, at FROM notes")}

    def page(self, foe, games, note):
        """Uma página do caderno: o placar, o ouro aos 14 e a anotação."""
        gd = [g["gd"] for g in games if g["gd"] is not None]
        return {"champ": foe, "n": len(games), "w": sum(g["win"] for g in games), "gd": round(sum(gd) / len(gd)) if gd else None, "games": games[:6], "text": (note or {}).get("text") or "", "at": (note or {}).get("at")}

    def against(self, foe):
        """O que você tem sobre este rival, para a seleção e para a partida. None se nunca jogou contra ele nem anotou nada."""
        games, note = self.faced().get(foe) or [], self.notes().get(foe)
        return self.page(foe, games, note) if foe and (games or note) else None

    def book(self):
        """O caderno inteiro, de quem você mais enfrentou para quem você só anotou."""
        faced, notes = self.faced(), self.notes()
        return sorted((self.page(c, faced.get(c) or [], notes.get(c)) for c in {*faced, *notes}), key=lambda x: (-x["n"], not x["text"], self.svc.st.champ_name(x["champ"])))

    def write(self, champ, text):
        """Guarda a anotação sobre um campeão. Vazia apaga."""
        if champ not in self.svc.st.champs:
            raise ValueError("Não conheço esse campeão.")
        text = str(text or "").strip()[:TEXT]
        if text:
            self.db.run("INSERT OR REPLACE INTO notes(champ, text, at) VALUES(?,?,?)", champ, text, int(time.time()))
        else:
            self.db.run("DELETE FROM notes WHERE champ=?", champ)
        return self.against(champ) or self.page(champ, [], None)

    # --- a previsão do draft -------------------------------------------------------------
    def guess(self, started, champ, role, foe, chance):
        """Guarda a chance que o draft dava quando a partida abriu. Trocou alguém de rota: a conta nova fica no lugar da antiga."""
        if chance and chance.get("known") == 5:                                 # só com os dez na conta: pela metade não é previsão
            self.db.run("DELETE FROM guesses WHERE ABS(at-?)<120", int(started))      # o app reaberto no meio da partida mede o começo com um segundo de diferença
            self.db.run("INSERT OR REPLACE INTO guesses(at, champ, role, foe, p, margin) VALUES(?,?,?,?,?,?)", int(started), champ, role, foe, chance["p"], chance["margin"])

    def settle(self):
        """Casa cada previsão com a partida que saiu dela, quando ela chega ao histórico. A de fila que você não guarda some depois de uns dias."""
        self.db.run("DELETE FROM guesses WHERE match_id IS NULL AND at<?", int(time.time()) - 5 * 86400)
        for g in self.db.all("SELECT at, champ FROM guesses WHERE match_id IS NULL"):
            r = self.db.one("SELECT match_id, win FROM mine WHERE champ=? AND ABS(ts/1000-?)<480 ORDER BY ABS(ts/1000-?) LIMIT 1", g["champ"], g["at"], g["at"])
            if r:
                self.db.run("UPDATE guesses SET match_id=?, win=?, who=? WHERE at=?", r["match_id"], r["win"], self.db.get("owner"), g["at"])

    def said(self, match):
        """A chance que o draft dava antes desta partida. None se ela não foi guardada."""
        r = self.db.one("SELECT p FROM guesses WHERE match_id=?", match)
        return r and r["p"]

    def trust(self):
        """O quanto a previsão acerta: o que ela esperava, o que aconteceu, e quanto disso a sorte explica."""
        rows = [(r["p"], r["win"], r["match_id"]) for r in self.db.all("SELECT p, win, match_id FROM guesses WHERE who=? AND win IS NOT NULL ORDER BY at", self.db.get("owner"))]
        n = len(rows)
        out = {"n": n, "waiting": self.db.one("SELECT COUNT(*) n FROM guesses WHERE match_id IS NULL AND at>?", int(time.time()) - 86400)["n"]}
        if not n:
            return out
        want, got, luck = sum(p for p, _, _ in rows), sum(w for _, w, _ in rows), 1.96 * math.sqrt(sum(p * (1 - p) for p, _, _ in rows))
        bands = []
        for name, lo, hi in BANDS:
            l = [(p, w) for p, w, _ in rows if lo <= p < hi]
            bands.append({"name": name, "lo": lo, "hi": min(hi, 1), "n": len(l), "said": sum(p for p, _ in l) / len(l) if l else None, "won": sum(w for _, w in l) / len(l) if l else None})
        sided = [(p > .5) == bool(w) for p, w, _ in rows if abs(p - .5) >= .015]
        return dict(out, want=round(want, 1), got=got, luck=round(luck, 1), bands=bands, sided=[len(sided), sum(sided)], last=[[round(p, 3), int(w), m] for p, w, m in rows[-30:]], say=self.verdict(n, want, got, luck, bands))

    @staticmethod
    def verdict(n, want, got, luck, bands):
        """O resultado em uma ou duas frases, sem fingir certeza que a amostra não dá."""
        br = lambda v: f"{v:.0f}" if abs(v - round(v)) < .05 else f"{v:.1f}".replace(".", ",")
        off, games = got - want, "partida" if n == 1 else "partidas"
        head = f"Em {n} {games}, o draft esperava {br(want)} {'vitória' if round(want, 1) == 1 else 'vitórias'}, e você venceu {got}."
        if n < 10:
            return f"{head} Ainda é pouco para julgar: volte com umas vinte."
        if abs(off) > luck:
            return f"{head} É diferença demais para ser sorte: a previsão está {'pessimista' if off > 0 else 'otimista'} com você."
        low, high = bands[0], bands[2]
        if low["n"] >= 5 and high["n"] >= 5:
            gap = high["won"] - low["won"]
            return (f"{head} Está dentro do que a sorte explica. " + (f"E ela separa bem: você vence {high['won']:.0%} com o draft a favor e {low['won']:.0%} com ele difícil." if gap >= .05
                    else "Mas ela ainda não separa: com o draft a favor ou difícil, você vence quase a mesma coisa."))
        return f"{head} Está dentro do que a sorte explica, que com esse tanto de partidas é até {br(luck)} para mais ou para menos."
