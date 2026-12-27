"""Laboratório de draft: chance da partida inteira, bans, sinergia, plano de jogo e montador de conjunto.

A chance soma pedaços, cada um com jogos de verdade por trás: confronto de cada rota, duplas
e sua mão no campeão. Cada pedaço aparece na tela com quanto puxou. Composição (dano, frente,
entrada) vira aviso, não número, porque o OP.GG não mede isso.
"""
import math
import time
from collections import Counter
from itertools import combinations

from . import kits
from .extract import ROLES
from .foes import join
from .opgg import ELOS
from .stats import hand, shrink

logit = lambda p: math.log(p / (1 - p))
sig = lambda x: 1 / (1 + math.exp(-x))
# Duplas com jogo suficiente no OP.GG, e quantos jogos valem para acreditar pela metade: no bot a sinergia existe, no resto é quase ruído
PAIRS = {("BOTTOM", "UTILITY"): 800, ("JUNGLE", "MIDDLE"): 2000, ("JUNGLE", "TOP"): 2000}
SPANS = ((0, "até 25"), (25, "25 a 30"), (30, "30 a 35"), (35, "35 a 40"), (40, "40+"))      # minutos de partida
GRADES = ("S+", "S", "A", "B", "C", "D")              # do 0 ao 5 do OP.GG
STANCE = {"defensive": "defensivo", "aggressive": "agressivo", "even": "equilibrado"}


class Lab:
    def __init__(self, engine):
        self.eng, self.st, self.gg, self.db, self.cfg = engine, engine.st, engine.gg, engine.db, engine.cfg
        self._by, self._by0, self._spots = (None, None), (None, None), (None, None)

    # --- tijolos --------------------------------------------------------------
    def lane(self, role):
        lanes = self.gg.lanes()
        if self._by[0] is not lanes:
            self._by = (lanes, {r: {c["champ"]: c for c in l} for r, l in lanes.items()})
        return self._by[1][role]

    def lane0(self, role):
        """A mesma rota de Esmeralda para cima, que é de onde vêm os confrontos e as duplas."""
        lanes = self.gg.base()
        if self._by0[0] is not lanes:
            self._by0 = (lanes, {r: {c["champ"]: c for c in l} for r, l in lanes.items()})
        return self._by0[1][role]

    def places(self):
        """(fração dos jogos de cada campeão em cada rota, fração das partidas de cada rota em que ele aparece). Uma conta só para todos, refeita quando os números mudam."""
        lanes = self.gg.lanes()
        if self._spots[0] is not lanes:
            play, games = {}, {r: sum(c["play"] for c in l) / 2 or 1 for r, l in lanes.items()}          # cada partida tem dois de cada rota
            for r, l in lanes.items():
                for c in l:
                    play.setdefault(c["champ"], {k: 0 for k in lanes})[r] = c["play"]
            self._spots = (lanes, ({c: {r: n / sum(x.values()) for r, n in x.items()} for c, x in play.items() if sum(x.values())}, {c: {r: n / games[r] for r, n in x.items()} for c, x in play.items()}))
        return self._spots[1]

    def pick(self, role, champ):
        """Em que fração das partidas ele aparece nessa rota. O OP.GG arredonda a dele para 1%, então a conta sai dos jogos."""
        return self.places()[1].get(champ, {}).get(role, 0.)

    def wr(self, role, champ):
        c = self.lane(role).get(champ)
        return (shrink(c["win"], c["play"], 1000), c["play"]) if c else (.5, 0)

    def wr0(self, role, champ):
        c = self.lane0(role).get(champ)
        return shrink(c["win"], c["play"], 1000) if c else .5

    def tilt(self, role, champ):
        """Quanto o campeão rende a mais no elo escolhido do que de Esmeralda para cima, em logit. Zero sem filtro."""
        return logit(self.wr(role, champ)[0]) - logit(self.wr0(role, champ)) if self.gg.on and champ in self.lane(role) else 0.

    def versus(self, role, a, b, n, won, prior=None):
        """Chance de `a` contra `b`. O OP.GG só solta confronto de Esmeralda para cima: com outro elo escolhido, entra na conta o quanto cada um rende a mais ou a menos nele."""
        p = shrink(won, n, 400, sig(logit(self.wr0(role, a)) - logit(self.wr0(role, b))) if prior is None else prior)
        x = self.tilt(role, a) - self.tilt(role, b)
        return sig(logit(p) + x) if x else p

    def table(self, role, champ, against=None):
        """Confrontos de `champ` contra a rota toda: {rival: (jogos, vitórias dele)}.
        Todo guia do OP.GG traz essa lista, então serve o que já veio; o do confronto direto só tem amostra maior."""
        lane = {**self.lane(role), **self.lane0(role)}
        me, rival = lane.get(champ), lane.get(against)
        if not me:
            return {}
        have = self.gg.guides.get((role, me["name"]), [])
        foe = rival["name"] if rival and (rival["name"] in have or not have) else have[0] if have else (self.eng.popular_foe(role, champ) or {}).get("name")
        g = self.gg.matchup(role, me["name"], foe) if foe else None
        return {c["champion_id"]: (c["play"], c["win"]) for c in (g or {}).get("counters") or []}

    def duel(self, role, a, b):
        """Chance de `a` contra `b`, pela lista de confrontos do `b`."""
        n, w = self.table(role, b, a).get(a, (0, 0))
        return self.versus(role, a, b, n, n - w), n

    def field(self, role, gone=(), top=8):
        """Enquanto o rival não escolhe: ([(campeão, chance de ser ele)] dos mais prováveis, [(campeão, a chance que ele tinha)] dos comuns que já saíram, quanto da rota saiu).
        `gone`: banidos e escolhidos por alguém."""
        rows = sorted(((self.pick(role, c), c) for c in self.lane(role)), reverse=True)
        tot = sum(p for p, _ in rows) or 1
        out = sum(p for p, c in rows if c in gone) / tot
        return [(c, p / tot / ((1 - out) or 1)) for p, c in rows if c not in gone][:top], [(c, p / tot) for p, c in rows[:top + 6] if c in gone][:4], out

    def open(self, role, champ, field):
        """Como o campeão vai contra quem ainda pode aparecer na rota: {p, base, worst: (campeão, taxa), freed: [quem batia nele e já saiu]}.
        A taxa geral já é a média contra todo mundo. Um ban muda só isto: tira gente dessa média, e sem o pior confronto a vitória esperada sobe.
        Quem bate nele é quem vence mais do que a força dos dois explica: o Sion que vence de todo mundo não é um problema deste campeão."""
        left, away, out = field
        base, seen = self.wr(role, champ)[0], {}
        for foe, _ in (*left, *away):
            n, w = self.table(role, foe).get(champ, (0, 0)) if foe != champ else (0, 0)
            if n >= 100:
                seen[foe] = self.versus(role, champ, foe, n, n - w)
        hard = lambda foe: foe in seen and seen[foe] < .49 and seen[foe] <= self.versus(role, champ, foe, 0, 0) - .02
        worst = min(((f, seen[f]) for f, _ in left if hard(f)), key=lambda x: x[1], default=None)
        was = {**{f: p * (1 - out) for f, p in left}, **dict(away)}                # a chance de cada um antes de alguém sair
        rest = (base - sum(was[f] * v for f, v in seen.items())) / ((1 - sum(was[f] for f in seen)) or 1)      # a média contra quem não foi perguntado
        now = sum(p * seen.get(f, rest) for f, p in left) + (1 - sum(p for _, p in left)) * rest
        return {"p": now, "base": base, "worst": worst, "freed": [f for f, _ in away if hard(f)]}

    def duo(self, ra, a, rb, b, fresh=None):
        """Quanto a dupla rende além do que os dois já rendem sozinhos (em logit) e com quantos jogos.
        `fresh` é um campeão ainda em avaliação: olha só a lista do parceiro, para não fazer um pedido por candidato."""
        name = lambda r, c: (self.lane(r).get(c) or self.lane0(r).get(c) or {}).get("name")
        for r1, c1, r2, c2 in ((ra, a, rb, b), (rb, b, ra, a)):
            if c1 != fresh and name(r1, c1):
                n, w = self.gg.duos(r1, name(r1, c1), r2).get(c2, (0, 0))
                if n:
                    want = sig(logit(self.wr0(ra, a)) + logit(self.wr0(rb, b)))
                    k = PAIRS.get((ra, rb)) or PAIRS.get((rb, ra)) or 2000
                    return logit(shrink(w, n, k, want)) - logit(want), n
        return 0., 0

    def mine(self, champ, role=None):
        mast = {int(k): v for k, v in (self.db.get("mastery") or {}).items()}
        rs = [r for r in self.eng.data()["me"] if r["champ"] == champ and (not role or r["role"] == role)]
        return mast.get(champ, 0), len(rs), sum(r["win"] for r in rs)

    def warm(self, ours, theirs):
        """Adianta os guias e as duplas que a conta da partida vai pedir."""
        jobs = [lambda r=r, a=ours[r], b=theirs[r]: self.table(r, b, a) for r in ROLES if ours.get(r) and theirs.get(r)]
        jobs += [lambda ra=ra, rb=rb, t=t: self.duo(ra, t[ra], rb, t[rb]) for t in (ours, theirs) for ra, rb in PAIRS if t.get(ra) and t.get(rb)]
        self.gg.many(jobs, 2)

    # --- a partida inteira --------------------------------------------------------
    def estimate(self, ours, theirs, role=None, duos=True, fresh=None):
        """ours e theirs: {rota: campeão}. Devolve a chance, a margem e cada pedaço da conta."""
        parts, var = [], 0.
        for r in ROLES:
            a, b = ours.get(r), theirs.get(r)
            if a and b:
                p, n = self.duel(r, a, b)
                parts.append({"kind": "rota", "role": r, "a": a, "b": b, "x": logit(p), "n": n})
                var += 1 / ((n + 400) * p * (1 - p))
            elif a or b:
                p, n = self.wr(r, a or b)
                parts.append({"kind": "rota", "role": r, "a": a, "b": b, "x": logit(p) * (1 if a else -1), "n": n})
                var += 4 / (n + 1000)
        if duos:
            for sign, team in ((1, ours), (-1, theirs)):
                for ra, rb in PAIRS:
                    if team.get(ra) and team.get(rb):
                        x, n = self.duo(ra, team[ra], rb, team[rb], fresh)
                        if n >= 100:
                            parts.append({"kind": "dupla", "ours": sign > 0, "a": team[ra], "b": team[rb], "x": sign * x, "n": n})
                            var += 4 / (n + PAIRS[(ra, rb)])
        if role and ours.get(role):
            pts, n, w = self.mine(ours[role], role)
            pts = round(self.eng.here(ours[role], role, pts))
            parts.append({"kind": "mao", "a": ours[role], "x": logit(hand(pts, n, w)), "n": n, "mastery": pts})
            var += 4 / (n + 100)
        total = sum(p["x"] for p in parts)
        chance = sig(total)
        for p in parts:                                  # em pontos percentuais, tirando só esse pedaço
            p["pts"] = round(100 * (chance - sig(total - p["x"])), 1)
        side = 100 * (sig(total + math.sqrt(var)) - chance) if parts else 0
        return {"p": round(chance, 4), "margin": round(side), "parts": sorted(parts, key=lambda p: -abs(p["pts"])), "known": sum(p["kind"] == "rota" for p in parts)}

    def notes(self, ours, theirs):
        """Leitura de composição, em palavras."""
        out = []
        for who, team, foe in (("Seu time", list(ours), False), ("O time deles", list(theirs), True)):
            known = [c for c in team if c in self.st.champs]
            if len(known) < 4:
                continue
            magic = sum(self.st.champs[c]["ap"] for c in known)
            if magic <= 1 or magic >= len(known) - 1:
                kind, item = ("físico", "armadura") if magic <= 1 else ("mágico", "resistência mágica")
                out.append({"foe": foe, "about": "dano", "text": f"{who} causa quase só dano {kind}, então {item} rende mais contra eles." if foe
                            else f"{who} causa quase só dano {kind}. Eles vão acumular {item}."})
            if not any(self.st.champs[c]["tags"][:1] in (["Tank"], ["Fighter"]) for c in known):
                out.append({"foe": foe, "text": f"{who} não tem linha de frente."})
            n = len(kits.count(self.st, known, kits.ENGAGE))
            if n == 0 or n >= 3:
                out.append({"foe": foe, "text": f"{who} {'não tem iniciação forte e prefere lutas curtas' if n == 0 else f'tem {n} campeões que iniciam lutas'}."})
            heal = kits.count(self.st, known, kits.HEAL)
            if len(heal) >= 2 and foe:
                out.append({"foe": True, "text": f"Eles curam bastante com {join([self.st.champ_name(c) for c in heal[:3]])}. Vale a pena comprar um item que reduz a cura."})
        return out

    # --- bans -----------------------------------------------------------------------
    def bans(self, role, picks, skip=(), limit=5):
        """picks: seus campeões com peso. O valor do ban é a chance de topar com o inimigo vezes o quanto ele atrapalha você."""
        lanes = self.gg.lanes()
        tot = sum(w for _, w in picks) or 1
        tables = {c: self.table(role, c) for c, _ in picks if c in self.lane(role)}
        own, base, out = {c for c, _ in picks}, sum(w * self.wr(role, c)[0] for c, w in picks) / tot, {}
        hist = {}
        for r in self.eng.data()["me"]:
            if r["role"] == role and r["opp"]:
                h = hist.setdefault(r["opp"], [0, 0])
                h[0] += 1
                h[1] += not r["win"]
        for r, lane in lanes.items():
            for c in lane:
                e = c["champ"]
                if e in skip or e in own or c["pick"] < .005:
                    continue
                meet = min(.5, c["pick"] / max(.35, 1 - c["ban"]) / 2)
                if r == role and tables:
                    # em grupo: seus campeões contra ele, cada um com o peso de quanto você usa
                    p, seen = 0., 0
                    for ch, w in picks:
                        n, won = tables.get(ch, {}).get(e, (0, 0))
                        p += w / tot * self.versus(role, ch, e, n, won)
                        seen += n
                    lose, text = base - p, f"Segura os seus campeões em {p:.1%} de vitória".replace(".", ",")
                else:
                    p, seen = self.wr(r, e)
                    lose, text = p - .5, f"Vence {p:.1%} das partidas {self.where()}".replace(".", ",")
                worth = 100 * meet * lose
                if worth <= 0:
                    continue
                h = hist.get(e, (0, 0)) if r == role else (0, 0)
                if e not in out or worth > out[e]["worth"]:
                    out[e] = {"champ": e, "role": r, "mine": r == role, "p": round(p, 4), "n": seen, "meet": round(meet, 4), "worth": round(worth, 3),
                              "why": f"{text} e aparece contra você em 1 de cada {max(1, round(1 / meet))} partidas" + (f". Nas suas partidas, ele venceu {h[1]} de {h[0]}" if h[1] >= 2 else "")}
        return sorted(out.values(), key=lambda b: -b["worth"])[:limit]

    def usual(self, role, n=4):
        """Os campeões que você mais deve escolher na rota, com peso: conjunto salvo, depois histórico, depois maestria."""
        saved = [c for c in self.cfg["pool"].get(role, []) if c in self.lane(role)]
        played = Counter(r["champ"] for r in self.eng.data()["me"] if r["role"] == role)
        if saved:
            return [(c, 1 + played.get(c, 0)) for c in saved[:6]]
        got = [(c, k) for c, k in played.most_common(n) if c in self.lane(role)]
        if got:
            return got
        mast = {int(k): v for k, v in (self.db.get("mastery") or {}).items()}
        home = self.eng.homes
        here = {c: home.here(c, role, mast[c]) for c in self.lane(role) if c in mast and home.belongs(c, role)}
        return [(c, 1) for c in sorted((c for c in here if here[c] >= 10_000), key=lambda c: -here[c])[:n]]

    # --- plano da partida ---------------------------------------------------------------
    def plan(self, role, ours, theirs):
        """A folha da partida: rota, quem fica forte quando, e o que comprar conforme a partida pede."""
        champ, foe = ours.get(role), theirs.get(role)
        out = {"role": role, "champ": champ, "foe": foe, "ours": ours, "theirs": theirs, "notes": self.notes(ours.values(), theirs.values())}
        lane = self.lane(role)
        g = self.gg.matchup(role, lane[champ]["name"], lane[foe]["name"]) if champ in lane and foe in lane else None
        if g:
            ids = {c["name"]: c["champ"] for c in lane.values()}
            p, n = self.duel(role, champ, foe)
            side = lambda k: 0 if g.get(k) == "EVEN" else ids.get(g.get(k))          # 0 é empate
            out["lane"] = {"p": round(p, 4), "n": n, "edge": side("lane_advantage_champion"), "solo": side("lane_solo_kill_advantage_champion"),
                           "stance": STANCE.get(str(g.get("recommended_play_style")).lower()), "tip": g.get("opponent_champion_tip")}
        out["curve"] = self.curve(ours, theirs)
        return out

    def lengths(self, role, champ, against=None):
        """Vitória do campeão por duração de partida: {minuto em que a faixa começa: taxa}. Faixa com jogos de menos vem sem taxa do OP.GG e fica de fora."""
        lane = self.lane(role)
        rival = lane.get(against) or self.eng.popular_foe(role, champ)
        g = self.gg.matchup(role, lane[champ]["name"], rival["name"]) if champ in lane and rival else None
        return {x["game_length"]: x["rate"] for x in (g or {}).get("game_lengths") or [] if x.get("rate") is not None}

    def spans(self, role, champ):
        """As taxas em ordem de duração, só quando vieram as cinco faixas. None se faltar alguma."""
        lane = self.lane(role)
        if champ not in lane:
            return None
        have = self.gg.guides.get((role, lane[champ]["name"]), [])
        got = self.lengths(role, champ, next((c for c, x in lane.items() if x["name"] in have), None))      # vale o guia que já veio: a taxa por duração é a mesma em todos
        return [got[k] for k in sorted(got)] if len(got) == len(SPANS) else None

    def curve(self, ours, theirs):
        """Vitória média de cada time por duração de partida."""
        acc = {True: {}, False: {}}
        for side, team, other in ((True, ours, theirs), (False, theirs, ours)):
            for r, c in team.items():
                for m, rate in self.lengths(r, c, other.get(r)).items():
                    acc[side].setdefault(m, []).append(rate)
        rows = [{"from": m, "label": t, "ours": round(sum(acc[True][m]) / len(acc[True][m]), 4), "theirs": round(sum(acc[False][m]) / len(acc[False][m]), 4)}
                for m, t in SPANS if len(acc[True].get(m, ())) >= 2 and len(acc[False].get(m, ())) >= 2]
        if len(rows) < 3:
            return None
        diff = [r["ours"] - r["theirs"] for r in rows]
        start, end = diff[0], sum(diff[-2:]) / 2
        text = ("Quanto mais a partida dura, melhor para vocês." if end - start > .01 else "Quanto mais a partida dura, melhor para eles." if start - end > .01
                else "Os dois times escalam de forma parecida.")
        return {"rows": rows, "text": text}

    # --- itens conforme a partida ------------------------------------------------------------
    def answers(self, champ, role, g=None, shop=None):
        """Dos itens que esse campeão costuma fazer, quais respondem a cada problema. Sem item próprio, o mais próximo do perfil dele."""
        lane = self.lane(role)
        if g is None and champ in lane:
            foe = self.eng.popular_foe(role, champ)
            g = self.gg.matchup(role, lane[champ]["name"], foe["name"]) if foe else None
        count = Counter()
        for k in ("last_items", "core_items"):
            for x in (g or {}).get(k) or []:
                for i in x["ids"]:
                    count[self.st.base(i)] += x["play"]
        for depth in (g or {}).get("single_items") or []:
            for x in depth["items"]:
                count[x["ids"][0]] += x["play"]
        mine = [i for i, n in count.most_common() if i in self.st.legendary and self.st.sold(i, shop)]
        taste = Counter()                                    # o perfil de item dele, em etiquetas (vida, dano, crítico...)
        for i in mine:
            for t in self.st.items[i].get("tags", []):
                taste[t] += count[i]
        size = math.sqrt(sum(v * v for v in taste.values())) or 1
        def like(i):
            tags = self.st.items[i].get("tags", [])
            return sum(taste[t] for t in tags) / size / math.sqrt(len(tags) or 1)
        def best(test, least=.5):
            own = [i for i in mine if test(i)][:2]
            rest = sorted((i for i in self.st.legendary if test(i) and i not in own and like(i) >= least and self.st.sold(i, shop)), key=lambda i: -like(i))
            return (own + rest)[:2]
        anti = lambda kind: lambda i: self.st.items[i].get("anti") == kind
        out = {"cura": best(anti("cura"), .3), "escudo": best(anti("escudo"), .6), "fisico": best(lambda i: self.st.has_tag(i, "Armor")),
               "magico": best(lambda i: self.st.has_tag(i, "SpellBlock") or self.st.has_tag(i, "MagicResist"))}
        return {k: v for k, v in out.items() if v}

    def needs(self, theirs):
        """Quais desses problemas o time deles traz, e por quê."""
        known = [c for c in theirs if c in self.st.champs]
        names = lambda l: join([self.st.champ_name(c) for c in l[:3]])
        out, heal, shield = {}, kits.count(self.st, known, kits.HEAL), kits.count(self.st, known, kits.SHIELD)
        if heal:
            out["cura"] = f"{names(heal)} cura{'m' if len(heal) > 1 else ''}"
        if len(shield) >= 2:
            out["escudo"] = f"{names(shield)} dão escudo"
        kinds = [self.st.champs[c]["ap"] for c in known]
        does = lambda n: "causa" if n == 1 else "causam"
        hits = lambda k: f"{kinds.count(k)} de {len(known)} {does(kinds.count(k))}"
        both = f" e {kinds.count(.5)} {does(kinds.count(.5))} os dois tipos" if .5 in kinds else ""
        if len(known) >= 3 and sum(kinds) / len(known) >= .6:
            out["magico"] = f"{hits(1.)} dano mágico{both}"
        if len(known) >= 3 and sum(kinds) / len(known) <= .4:
            out["fisico"] = f"{hits(0.)} dano físico{both}"
        return out

    # --- conjunto de campeões --------------------------------------------------------------------
    def pool(self, role, size=3, keep=(), avoid=(), tell=lambda *a: None):
        """Monta o conjunto que cobre melhor a rota: metade do valor é escolher antes do rival, metade é responder a ele."""
        lane = self.lane(role)
        size = max(1, min(6, size))
        rec = [c for c in self.eng.recommend(role, None, "partida")["list"] if c["champ"] not in avoid]
        fit = {c["champ"]: c for c in rec}
        keep = [c for c in keep if c in lane][:size]
        cand = keep + [c["champ"] for c in rec if c["champ"] not in keep][:max(0, 12 - len(keep))]
        foes = sorted(lane.values(), key=lambda c: -c["pick"])[:40]
        tot = sum(c["pick"] for c in foes) or 1
        share = {c["champ"]: c["pick"] / tot for c in foes}
        now = [c for c, _ in self.usual(role)][:6]
        score = {}
        for k, c in enumerate(dict.fromkeys(cand + now)):
            tell(k, len(cand) + len(now))
            t, exp = self.table(role, c), logit(hand(*self.mine(c, role)))
            score[c] = {e: logit(self.versus(role, c, e, *t.get(e, (0, 0)))) + exp
                        for e in share if e != c}
        free = {c: max(.2, 1 - lane[c]["ban"] - lane[c]["pick"]) for c in score}
        avg = {c: sum(w * score[c].get(e, 0.) for e, w in share.items()) for c in score}
        def value(team):
            tot_v = 0.
            for e, w in share.items():
                left = 1.
                for v, c in sorted(((score[c].get(e, 0.), c) for c in team), reverse=True):
                    tot_v += .5 * w * left * v * free[c]
                    left *= 1 - free[c]
                tot_v -= .5 * w * left * .12                     # todos ocupados: você joga de campeão que não conhece
            blind = max(avg[c] for c in team)
            kinds = {self.st.champs[c]["magic"] for c in team if c in self.st.champs and avg[c] > -.06}     # variar o dano só vale com campeão que você segura
            style = sum(((fit[c]["fit"] if c in fit else 50) - 50) / 50 for c in team) / len(team)
            return tot_v + .5 * blind + .05 * sum(avg[c] for c in team) / len(team) + .008 * (len(kinds) == 2) + .03 * style
        best = max(combinations(cand, min(size, len(cand))), key=lambda t: value(t) if set(keep) <= set(t) else -9)
        cover = lambda team: sum(w for e, w in share.items() if max((score[c].get(e, -9) for c in team), default=-9) >= 0)
        lead = max(best, key=lambda c: avg[c])
        out = []
        for c in sorted(best, key=lambda c: (c != lead, -avg[c])):
            edge = {e: score[c].get(e, -9) - max((score[o].get(e, -9) for o in best if o != c), default=-9) for e in share if e != c}
            ans = [e for e in sorted(edge, key=lambda e: -share[e]) if edge[e] > .02 and score[c][e] > 0][:5]
            pts, n, w = self.mine(c, role)
            out.append({"champ": c, "blind": c == lead, "avg": round(sig(avg[c]), 4), "wr": round(self.wr(role, c)[0], 4), "answers": ans, "own": [n, w], "mastery": pts,
                        "fit": round(fit[c]["fit"]) if c in fit else None, "kept": c in keep, "magic": self.st.champs.get(c, {}).get("magic", False)})
        holes = sorted(({"champ": e, "p": round(sig(max(score[c].get(e, -9) for c in best)), 4), "pick": lane[e]["pick"]} for e in share if e not in best),
                       key=lambda h: (h["p"] - .5) * h["pick"])[:4]
        return {"role": role, "size": size, "list": out, "holes": [h for h in holes if h["p"] < .495], "cover": round(cover(best), 3),
                "today": {"list": now, "cover": round(cover(now), 3)} if now else None}

    # --- tier list ------------------------------------------------------------------------------------
    def tiers(self):
        """A tier list das cinco rotas, só com quem é da rota. A nota é a do OP.GG, que junta vitória, escolha e banimento: 0 é o topo e 5 é o fundo."""
        mast, own = {int(k): v for k, v in (self.db.get("mastery") or {}).items()}, Counter()
        for r in self.eng.data()["me"]:
            own[(r["champ"], r["role"])] += 1
        roles, home = {}, self.eng.homes
        for role, lane in self.gg.lanes().items():
            roles[role] = [{"champ": c["champ"], "grade": GRADES[max(0, min(len(GRADES) - 1, c["tier"] if isinstance(c["tier"], int) else 3))], "wr": round(shrink(c["win"], c["play"], 1000), 4), "pick": c["pick"],
                            "ban": c["ban"], "n": c["play"], "rank": c["rank"], "move": c["prev"] - c["rank"] if c["prev"] else 0, "mine": own[(c["champ"], role)], "mastery": mast.get(c["champ"], 0)}
                           for c in sorted(lane, key=lambda c: c["rank"]) if home.belongs(c["champ"], role)]
        return {"version": self.st.version, "at": self.gg.on and round(time.time() - 3600 * self.gg.age(self.gg.on)) or self.db.get("meta_at"), "grades": GRADES, "roles": roles, "elo": self.gg.on}

    def where(self):
        """De que jogos vêm os números, no meio de uma frase."""
        return ELOS[self.gg.on][2] if self.gg.on else "no geral"

    # --- tabela de todo mundo ------------------------------------------------------------------------
    def everyone(self, role):
        return [{"champ": c["champ"], "wr": round(shrink(c["win"], c["play"], 1000), 4), "pick": c["pick"], "ban": c["ban"], "n": c["play"], "tier": c["tier"],
                 "rank": c["rank"], "prev": c["prev"], "own": list(self.mine(c["champ"], role)[1:]), "mastery": self.mine(c["champ"])[0]} for c in self.gg.lanes()[role]]
