"""Raio-x dos jogadores da partida, em palavras, com o que o seu próprio cliente mostra de cada perfil.

Só roda depois que a partida abre, quando os nomes já estão na tela para todo mundo. Quem escondeu
o nome no jogo fica de fora: a Riot não deixa identificar nem analisar essa gente, e faz sentido.
"""
import threading
import time
import traceback

from .client import SMITE, ClientError

SOLO = "RANKED_SOLO_5x5"
RIFT = {400, 420, 430, 440, 480, 490}
br = lambda v, d=1: f"{v:.{d}f}".replace(".", ",")


def visible(p):
    """O jogo está mostrando o nome dele? Nome igual ao do campeão ou vazio é gente escondida."""
    name = (p.get("riotIdGameName") or p.get("summonerName") or "").strip()
    return bool(name) and name.lower() not in {str(p.get("championName", "")).lower(), str(p.get("rawChampionName", "")).rsplit("_", 1)[-1].lower()} and not p.get("isBot")


def tags(champ, role, games, points):
    """[(texto, tom)]. tom: 'forte' é bom para ele, 'fraco' é ruim, 'info' é só jeito de jogar."""
    out, n = [], len(games)
    if n < 5:
        return [("Quase sem histórico recente", "info")] if n else []
    on = [g for g in games if g["champ"] == champ]
    if len(on) >= max(6, .4 * n):
        out.append((f"Especialista: {len(on)} das últimas {n} com ele", "forte"))
    elif not on:
        out.append((f"Nenhuma das últimas {n} com esse campeão" + (", mas tem maestria alta" if points >= 100_000 else ""), "info" if points >= 100_000 else "fraco"))
    if len(on) >= 4:
        w = sum(g["win"] for g in on)
        if w / len(on) >= .65 or w / len(on) <= .35:
            out.append((f"{w} vitórias em {len(on)} com ele", "forte" if w / len(on) >= .65 else "fraco"))
    run = 1
    while run < n and games[run]["win"] == games[0]["win"]:
        run += 1
    if run >= 3:
        out.append((f"Vem de {run} {'vitórias' if games[0]['win'] else 'derrotas'} seguidas", "forte" if games[0]["win"] else "fraco"))
    d = sum(g["d"] for g in games) / n
    if d >= 7:
        out.append((f"Morre bastante: {br(d)} por jogo", "fraco"))
    elif d <= 4:
        out.append((f"Difícil de matar: {br(d)} mortes por jogo", "forte"))
    fb = sum(g["fb"] for g in games)
    if fb / n >= .4:
        out.append((f"Luta cedo: participou do primeiro abate em {fb} de {n}", "info"))
    if role in ("TOP", "MIDDLE", "BOTTOM"):
        cs, ka = sum(g["cs"] for g in games) / n, sum(g["ka"] for g in games) / n
        if cs >= 7.4:
            out.append((f"Prefere farmar: {br(cs)} por minuto", "info"))
        elif ka >= .62 and cs < 6.3:
            out.append(("Prefere lutar a farmar", "info"))
    jungled = sum(g["smite"] for g in games)
    if role == "JUNGLE" and jungled / n <= .25:
        out.append((f"Raramente vai de selva: {jungled} das últimas {n}", "fraco"))
    elif role not in ("JUNGLE", None) and jungled / n >= .6:
        out.append(("Costuma jogar na selva, não nesta rota", "fraco"))
    return out[:4]


class Scout:
    def __init__(self, svc):
        self.svc, self.key, self.list, self.state, self.cache = svc, None, [], None, {}

    def feed(self, g, x):
        """Primeira leitura da partida: dispara a busca uma vez."""
        me = x["me"]
        key = (round((time.time() - x["s"]["t"]) / 120), tuple(sorted(p.get("rawChampionName", "") for p in g["allPlayers"])))
        if not self.svc.cfg["scout"] or (self.key and key[1] == self.key[1] and abs(key[0] - self.key[0]) <= 1):
            return
        self.key, self.list, self.state = key, [], "lendo"
        who = []
        for p in g["allPlayers"]:
            champ = self.svc.st.by_id.get((p.get("rawChampionName") or "").rsplit("_", 1)[-1].lower())
            who.append({"champ": champ, "ours": p["team"] == me["team"], "me": p is me, "role": p.get("position") if p.get("position") != "NONE" else None,
                        "name": p.get("riotIdGameName") or p.get("summonerName") or "", "shown": visible(p)})
        threading.Thread(target=self.run, args=(key, who), daemon=True).start()

    def run(self, key, who):
        try:
            data = (self.svc.client.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}
            teams, me = [data.get("teamOne") or [], data.get("teamTwo") or []], self.svc.db.get("owner")
            home = next((i for i, t in enumerate(teams) if any(p.get("puuid") == me for p in t)), None)
            ids = {(p.get("championId"), i == home): p["puuid"] for i, t in enumerate(teams) for p in t if p.get("puuid")} if home is not None else {}
            out = {}
            for n, p in sorted(enumerate(who), key=lambda x: x[1]["me"]):          # você por último: os outros é que interessam primeiro
                if self.key != key:
                    return
                puuid = ids.get((p["champ"], p["ours"])) if p["shown"] or p["me"] else None
                row = {k: p[k] for k in ("champ", "ours", "me", "role")}
                row.update(name=p["name"] if p["shown"] else None, tags=[], rank=None, n=0)
                if puuid:
                    row.update(self.profile(puuid, p["champ"]))
                out[n] = row
                self.list = [out[i] for i in sorted(out)]
            self.state = "pronto" if ids else "falhou"          # sem nenhum perfil liberado, não finge que olhou
        except ClientError as e:
            self.state = "falhou" if not self.list else "pronto"
            print(f"! o raio-x não saiu: {e}")
        except Exception:
            traceback.print_exc()
            self.state = "falhou"
        finally:
            self.svc.db.close()

    def profile(self, puuid, champ):
        hit = self.cache.get((puuid, champ))
        if hit and time.time() - hit[0] < 1800:
            return hit[1]
        ask = self.svc.client.get
        rank, games, points = None, [], 0
        try:
            q = ((ask(f"/lol-ranked/v1/ranked-stats/{puuid}") or {}).get("queueMap") or {}).get(SOLO) or {}
            if q.get("tier") not in (None, "", "NONE", "NA"):
                rank = {"tier": q["tier"], "div": q.get("division"), "pdl": q.get("leaguePoints")}
        except ClientError:
            pass
        time.sleep(self.svc.client.pause)
        try:
            games = [self.slim(g) for g in ((ask(f"/lol-match-history/v1/products/lol/{puuid}/matches?begIndex=0&endIndex=19") or {}).get("games") or {}).get("games") or []
                     if g.get("queueId") in RIFT and g.get("gameDuration", 0) >= 600 and g.get("participants")]
        except ClientError:
            pass
        time.sleep(self.svc.client.pause)
        try:
            points = next((m["championPoints"] for m in ask(f"/lol-champion-mastery/v1/{puuid}/champion-mastery") or [] if m["championId"] == champ), 0)
        except (ClientError, TypeError, KeyError):
            pass
        games.sort(key=lambda g: -g["ts"])
        wins = sum(g["win"] for g in games)
        out = {"rank": rank, "n": len(games), "wins": wins, "points": points, "games": games,
               "kda": round(sum(g["ka_n"] for g in games) / max(1, sum(g["d"] for g in games)), 1) if games else None}
        self.cache[(puuid, champ)] = (time.time(), out)
        return out

    @staticmethod
    def slim(g):
        p = g["participants"][0]                         # no histórico de outra pessoa o cliente só manda a linha dela
        s, mins = p["stats"], g["gameDuration"] / 60
        return {"ts": g.get("gameCreation", 0), "champ": p["championId"], "win": bool(s["win"]), "d": s["deaths"], "ka_n": s["kills"] + s["assists"],
                "ka": (s["kills"] + s["assists"]) / mins, "cs": (s["totalMinionsKilled"] + s["neutralMinionsKilled"]) / mins,
                "fb": bool(s.get("firstBloodKill") or s.get("firstBloodAssist")), "smite": SMITE in (p.get("spell1Id"), p.get("spell2Id"))}

    def view(self):
        """As etiquetas saem na hora: se você troca alguém de rota, "costuma jogar na selva" acompanha."""
        spot = {(c, side == "ours"): r for side in ("ours", "theirs") for r, c in self.svc.seats.now[side].items()}
        out = []
        for row in self.list:
            row = dict(row, role=spot.get((row["champ"], row["ours"])) or row["role"])
            games = row.pop("games", None)
            out.append(dict(row, tags=tags(row["champ"], row["role"], games, row["points"]) if games else []))
        return {"state": self.state, "list": out}
