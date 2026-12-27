"""O olho de analista: lê a partida inteira pelo mapa, com os cinco do seu time, e diz o que faltou em cada jogada.

Perguntas que ele faz: quem estava longe quando o objetivo caiu e o que fazia, quem saiu da rota e voltou sem nada, quem nunca saiu dela, qual luta
foi perdida porque faltava gente, qual luta foi ganha e não virou nada, qual torre caiu sem ninguém por perto e sem troca.

Tudo sai do que o LoL registra: abates, torres e monstros com hora e lugar exatos, e a posição, o ouro e o farm dos dez a cada minuto. Quando a
resposta depende da estimativa do caminho (ver tracks.py), o achado pesa menos e o texto avisa.
"""
from collections import Counter, defaultdict

from .extract import cs_of, duration_s, events
from .ledger import CS, GOLD, HELPED, WAVE, Due, Ledger, worth
from .tracks import BARON, DRAGON, TELEPORT, Tracks, gap, home, lane_at, lane_distance, place, side

MONSTER = {"DRAGON": "Dragão", "BARON_NASHOR": "Barão", "RIFTHERALD": "Arauto", "HORDE": "Vastilarvas", "ATAKHAN": "Atakhan"}
ELEMENT = {"FIRE_DRAGON": "Infernal", "WATER_DRAGON": "do Oceano", "EARTH_DRAGON": "da Montanha", "AIR_DRAGON": "das Nuvens", "HEXTECH_DRAGON": "Hextec", "CHEMTECH_DRAGON": "Quimtec"}
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
SEAT = {"TOP": "topo", "JUNGLE": "caçador", "MIDDLE": "meio", "BOTTOM": "atirador", "UTILITY": "suporte"}
LANE = {"TOP": "TOP", "MIDDLE": "MIDDLE", "BOTTOM": "BOTTOM", "UTILITY": "BOTTOM"}
LANE_PT = {"TOP": "topo", "MIDDLE": "meio", "BOTTOM": "rota inferior"}
LANES_END = 14 * 60 + 30
# (nasce, renasce, some) em segundos
CLOCK = {"DRAGON": (300, 300, None), "HORDE": (480, None, 885), "RIFTHERALD": (900, None, 1185), "BARON_NASHOR": (1200, 360, None)}
WORTH = {"DRAGON": 1.5, "HORDE": .9, "RIFTHERALD": 1.3, "BARON_NASHOR": 3., "ATAKHAN": 2., "ELDER": 4.}
# o quanto se espera cada posição em cada objetivo, enquanto há rota para cuidar e depois que as rotas acabam
DUTY = {("baixo", 0): {"JUNGLE": 1, "MIDDLE": .8, "BOTTOM": .8, "UTILITY": .9, "TOP": .2}, ("cima", 0): {"JUNGLE": 1, "TOP": .9, "MIDDLE": .8, "UTILITY": .75, "BOTTOM": .25},
        ("baixo", 1): {"JUNGLE": 1, "MIDDLE": .9, "BOTTOM": .9, "UTILITY": 1, "TOP": .65}, ("cima", 1): {"JUNGLE": 1, "MIDDLE": .9, "BOTTOM": .9, "UTILITY": 1, "TOP": .9}}
FIGHT = {"cima": {0: {"JUNGLE": 1, "TOP": 1, "MIDDLE": .8, "UTILITY": .4, "BOTTOM": 0}}, "baixo": {0: {"JUNGLE": 1, "TOP": 0, "MIDDLE": .8, "UTILITY": 1, "BOTTOM": 1}}, None: {0: {"JUNGLE": 1, "TOP": .4, "MIDDLE": 1, "UTILITY": .7, "BOTTOM": .4}}}
TURRETS = {100: {"TOP": [(981, 10441), (1512, 6699), (1169, 4287)], "MIDDLE": [(5846, 6396), (5048, 4812), (3651, 3696)], "BOTTOM": [(10504, 1029), (6919, 1483), (4281, 1253)]},
           200: {"TOP": [(4318, 13875), (7943, 13411), (10481, 13650)], "MIDDLE": [(8955, 8510), (9767, 10113), (11134, 11207)], "BOTTOM": [(13866, 4505), (13327, 8226), (13624, 10572)]}}
PASSIVE = 125              # ouro que cai sozinho por minuto


def clock(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def mil(n):
    return f"{n:,}".replace(",", ".")


def join(l):
    l = [x for x in l if x]
    return " e ".join([", ".join(l[:-1]), l[-1]]) if len(l) > 1 else "".join(l)


def times(n):
    return "uma vez" if n == 1 else f"{n} vezes"


def count(n, one, many):
    """"uma luta perdida", "3 lutas perdidas"."""
    return one if n == 1 else f"{n} {many}"


def few(l, n=4):
    """Lista de momentos sem virar extrato: os primeiros e um "e mais 3"."""
    return "; ".join(l[:n]) + (f"; e mais {len(l) - n}" if len(l) > n else "")


# quanto do antes e do depois cada achado precisa mostrar no clipe, em segundos; sem nada aqui vale (14, 6)
SPAN = {"ausente": (36, 7), "atrasado": (4, 47), "viagem": (42, 34), "preso": (16, 8), "fora_luta": (22, 14), "converter": (13, 58), "demora": (0, 62), "sem_gastar": (0, 66), "parado": (0, 60), "escapou": (8, 52),
        "objetivo": (12, 50), "abriu": (12, 46), "sem_resposta": (22, 26), "torre_gratis": (32, 6), "lateral_vazia": (22, 28), "aproveitar": (13, 56), "risco": (12, 14), "ganancia": (28, 6), "esquecida": (18, 8),
        "fechar": (12, 34), "picado": (8, 30), "aram": (0, 60), "laterais": (0, 60), "cs10": (55, 5), "cslate": (0, 60), "farm": (0, 60), "kp": (14, 10), "throw": (10, 45), "morto_obj": (26, 6), "item": (30, 5)}
# estes só fazem sentido com o mapa inteiro na tela; os outros aproximam no lugar da jogada
WIDE = {"ausente", "atrasado", "viagem", "preso", "fora_luta", "converter", "demora", "sem_gastar", "parado", "escapou", "objetivo", "abriu", "sem_resposta", "torre_gratis", "lateral_vazia", "aproveitar", "esquecida", "fechar", "aram",
        "laterais", "cs10", "cslate", "farm", "kp", "throw", "morto_obj", "item", "pouca_pressao", "selva_lenta", "um_lado", "invadido"}
AIM = {"atrasado": 40, "sem_gastar": 60}               # nestes o momento marcado é antes do lance, para dar tempo de ver a decisão


def readable(match, tl):
    """Dá para ler o mapa? Precisa dos dez, uma pessoa por posição em cada time, e do lugar de cada um a cada minuto."""
    ps, frames = match["info"]["participants"], [f for f in tl["info"]["frames"] if f.get("participantFrames")]
    seats = sorted((p["teamId"], p["teamPosition"]) for p in ps)
    return seats == sorted((t, r) for t in (100, 200) for r in ROLES) and len(frames) > 9 and all("x" in (f["participantFrames"].get(str(p["participantId"]), {}).get("position") or {}) for f in frames for p in ps)


DYING = {"gank", "solo", "pego", "objetivo", "tilt", "ouro", "recompensa", "vida", "inferior", "de_graca", "ganancia"}      # achados que saem das suas mortes


def grade(notes, caps=(2, 5, 9)):
    """A regulagem de quão minucioso: cada achado ganha o nível a partir do qual aparece, de 1 (só o que decidiu) a 4 (não perdoa nada).
    `caps` é quantos cabem até cada nível. Achado que é só "você morreu" não ocupa a lista toda: divide o espaço com a leitura do mapa."""
    room, dying = list(caps), [1, 2, 4]
    for n, f in enumerate(notes):
        w = f["weight"]
        lvl = 1 if w >= 3 or not n and w >= 1.2 else 2 if w >= 1.8 else 3 if w >= 1.05 else 4
        while lvl < 4 and (sum(x["lvl"] <= lvl for x in notes[:n]) >= room[lvl - 1] or f["code"] in DYING and sum(x["lvl"] <= lvl and x["code"] in DYING for x in notes[:n]) >= dying[lvl - 1]):
            lvl += 1
        f["lvl"] = lvl
    return notes


class Reader:
    def __init__(self, match, tl, pid, st, tracks=None):
        info = match["info"]
        self.st, self.pid, self.tr = st, pid, tracks or Tracks(match, tl)
        self.ps = self.tr.ps
        self.me, self.mine = self.ps[pid], self.ps[pid]["teamId"]
        self.dur, self.win = duration_s(info), bool(self.me["win"])
        self.us = sorted((i for i, p in self.ps.items() if p["teamId"] == self.mine), key=lambda i: ROLES.index(self.ps[i]["teamPosition"]))
        self.them = sorted((i for i in self.ps if i not in self.us), key=lambda i: ROLES.index(self.ps[i]["teamPosition"]))
        self.role = {i: p["teamPosition"] for i, p in self.ps.items()}
        self.at_seat = {(p["teamId"], p["teamPosition"]): i for i, p in self.ps.items()}
        self.rival = {i: self.at_seat.get((300 - p["teamId"], p["teamPosition"])) for i, p in self.ps.items()}
        self.frames = self.tr.frames
        self.led = Ledger(match, tl)
        self._events(tl)
        self.fights = self._fights()
        self.objs = self._objectives()
        self.asked, self.notes, self.good = [], [], defaultdict(list)

    # --- o que aconteceu ----------------------------------------------------------
    def _events(self, tl):
        self.kills, self.epics, self.builds = [], [], []
        for e in events(tl):
            q = e.get("position") or {}
            p = (q.get("x", 0), q.get("y", 0))
            who = {i for i in [e.get("killerId"), *(e.get("assistingParticipantIds") or [])] if i in self.ps}
            base = {"t": e["timestamp"] / 1000, "p": p, "who": who, "k": e.get("killerId") if e.get("killerId") in self.ps else None}
            if e["type"] == "CHAMPION_KILL":
                self.kills.append(dict(base, v=e["victimId"], team=300 - self.tr.team[e["victimId"]]))
            elif e["type"] == "BUILDING_KILL":
                inhib = "INHIB" in (e.get("buildingType") or "")
                nexus = "NEXUS" in (e.get("towerType") or "")
                self.builds.append(dict(base, owner=e.get("teamId"), lane=(e.get("laneType") or "").replace("_LANE", "").replace("MID", "MIDDLE").replace("MIDDLEDLE", "MIDDLE").replace("BOT", "BOTTOM").replace("BOTTOMTOM", "BOTTOM"),
                                        what="inibidor" if inhib else "torre do nexus" if nexus else "torre"))
            elif e["type"] == "ELITE_MONSTER_KILL":
                kind, sub = e.get("monsterType"), e.get("monsterSubType") or ""
                team = e.get("killerTeamId") or self.tr.team.get(e.get("killerId"), 0)
                old = next((x for x in reversed(self.epics) if x["kind"] == "HORDE" == kind and base["t"] - x["last"] < 90), None)
                if old:                                  # as três larvas do mesmo ninho contam como um objetivo só, de quem ficou com a maior parte
                    old["split"][team] += 1
                    old.update(last=base["t"], n=old["n"] + 1, team=max(old["split"], key=lambda k: (old["split"][k], k == old["team"])))
                    old["who"] |= who
                    continue
                self.epics.append(dict(base, kind="ELDER" if "ELDER" in sub else kind, sub=sub, team=team, n=1, last=base["t"], split=Counter({team: 1})))
        self.outer = {(o, l): next((b["t"] for b in self.builds if b["owner"] == o and b["lane"] == l), 1e9) for o in (100, 200) for l in ("TOP", "MIDDLE", "BOTTOM")}

    def name_of(self, e):
        if e["kind"] == "HORDE":
            most, all_ = e["split"][e["team"]], e["n"]
            return f"{most} Vastilarva{'s' if most > 1 else ''}" + (f" (de {all_})" if all_ > most else "")
        return "Dragão Ancião" if e["kind"] == "ELDER" else MONSTER.get(e["kind"], "Objetivo")

    def frame(self, t):
        n = min(len(self.frames) - 1, max(0, int(t // 60)))
        while n + 1 < len(self.frames) and self.frames[n + 1]["timestamp"] / 1000 <= t:
            n += 1
        while n and self.frames[n]["timestamp"] / 1000 > t:
            n -= 1
        return self.frames[n]["participantFrames"]

    def stat(self, i, t):
        return self.frame(t)[str(i)]

    def lead(self, t):
        f = self.frame(t)
        return sum(f[str(i)]["totalGold"] for i in self.us) - sum(f[str(i)]["totalGold"] for i in self.them)

    def lead_at(self, t):
        """A mesma diferença, acompanhando o caminho entre um minuto e outro."""
        a = next((f["timestamp"] / 1000 for f in reversed(self.frames) if f["timestamp"] / 1000 <= t), 0)
        b = next((f["timestamp"] / 1000 for f in self.frames if f["timestamp"] / 1000 > t), a)
        x, y = self.lead(a), self.lead(b)
        return x + (y - x) * (t - a) / (b - a) if b > a else x

    def swing(self, a, b):
        """Quanto a diferença de ouro dos times mudou de pouco antes de `a` até quase um minuto depois de `b`."""
        return round(self.lead_at(min(self.dur, b + 50)) - self.lead_at(max(0, a - 8)))

    def haul(self, team, a, b, who=None):
        """O que um time levou nesse intervalo: [(segundo, texto, tipo)]. `who` limita ao que essa pessoa participou."""
        ok = lambda e: a <= e["t"] <= b and (who is None or who in e["who"])
        out = [(e["t"], self.name_of(e), "epic") for e in self.epics if e["team"] == team and ok(e)]
        out += [(e["t"], f"{e['what']}{' do topo' if e['lane'] == 'TOP' else ' do meio' if e['lane'] == 'MIDDLE' else ' da rota inferior' if e['lane'] == 'BOTTOM' and e['what'] != 'torre do nexus' else ''}", "build")
                for e in self.builds if e["owner"] == 300 - team and ok(e)]
        return sorted(out)

    def takes(self, i, a, b):
        return [k for k in self.kills if a <= k["t"] <= b and i in k["who"]]

    def _fights(self):
        """Abates próximos no tempo e no lugar viram uma luta só."""
        out = []
        for k in self.kills:
            f = next((f for f in reversed(out) if k["t"] - f["b"] <= 18 and gap(f["p"], k["p"]) < 4600), None)
            if f:
                f["kills"].append(k)
                f["b"] = k["t"]
                n = len(f["kills"])
                f["p"] = tuple((f["p"][j] * (n - 1) + k["p"][j]) / n for j in (0, 1))
            else:
                out.append({"a": k["t"], "b": k["t"], "p": k["p"], "kills": [k]})
        for f in out:
            f["in"] = set().union(*(k["who"] | {k["v"]} for k in f["kills"]))
            f["for"], f["against"] = sum(k["team"] == self.mine for k in f["kills"]), sum(k["team"] != self.mine for k in f["kills"])
            f["state"] = {i: self.tr.state(i, f["a"] - .5, f["p"], f["in"]) for i in self.ps}
            f["ours"] = [i for i in self.us if f["state"][i] in ("la", "perto")]
            f["theirs"] = [i for i in self.them if f["state"][i] in ("la", "perto")]
            f["maybe"] = [i for i in self.us if f["state"][i] == "talvez"]
        return out

    def alive(self, kind, t):
        """O objetivo estava em campo nesse instante?"""
        first, again, gone = CLOCK[kind]
        last = [e for e in self.epics if e["t"] < t and (e["kind"] == kind or kind == "DRAGON" and e["kind"] == "ELDER")]
        if t < first or gone and t > gone or last and not again:
            return False
        if kind == "HORDE" and sum(e["n"] for e in last) >= 3:
            return False
        souls = max(Counter(e["team"] for e in self.epics if e["kind"] == "DRAGON" and e["t"] < t).values(), default=0) >= 4
        return not last or t >= last[-1]["last"] + (360 if kind == "DRAGON" and souls else again)

    def _objectives(self):
        out, drakes = [], Counter()
        for e in self.epics:
            if e["team"] not in (100, 200):
                continue
            ours, t = e["team"] == self.mine, e["t"]
            pit = "baixo" if gap(e["p"], DRAGON) < gap(e["p"], BARON) else "cima"
            if e["kind"] == "DRAGON":
                drakes[e["team"]] += 1
            state = {i: self.tr.state(i, t - .5, e["p"], e["who"]) for i in self.ps}
            near = lambda l: [i for i in l if state[i] in ("la", "perto")]
            trade = [x for x in self.haul(300 - e["team"], t - 45, t + 75) if x[0] != t]
            fight = next((f for f in self.fights if f["a"] - 40 <= t <= f["b"] + 45 and gap(f["p"], e["p"]) < 5200), None)
            o = {"t": t, "kind": e["kind"], "name": self.name_of(e) + (f" {ELEMENT[e['sub']]}" if e["sub"] in ELEMENT else ""), "short": self.name_of(e) + (" da Alma" if e["kind"] == "DRAGON" and drakes[e["team"]] == 4 else ""), "ours": ours, "pit": pit, "p": e["p"], "state": state, "who": e["who"], "k": e["k"],
                 "ours_near": near(self.us), "theirs_near": near(self.them), "maybe": [i for i in self.us if state[i] == "talvez"], "trade": trade, "fight": fight,
                 "nth": drakes[e["team"]] if e["kind"] == "DRAGON" else 0, "gold": worth(e["kind"], drakes[e["team"]]) * (e["split"][e["team"]] if e["kind"] == "HORDE" else 1), "worth": WORTH.get(e["kind"], 1) + (1.5 if e["kind"] == "DRAGON" and drakes[e["team"]] >= 4 else .5 if e["kind"] == "DRAGON" and drakes[e["team"]] == 3 else 0)}
            a, b, dead = len(o["ours_near"]), len(o["theirs_near"]), [i for i in self.us if state[i] in ("morto", "voltando")]
            if ours:
                o["verdict"] = "roubado" if self._stolen(o) else "disputado" if fight or b >= 2 else "livre"
            elif sum(self._worth(x) for x in trade) >= .6 * WORTH.get(e["kind"], 1):
                o["verdict"] = "trocado"
            elif len(dead) >= 3:
                o["verdict"] = "mortos"
            elif not a and (not o["maybe"] or b <= 2):
                o["verdict"] = "entregue"
            elif a + len(o["maybe"]) < b:
                o["verdict"] = "desvantagem"
            else:
                o["verdict"] = "perdido"
            out.append(o)
        return out

    @staticmethod
    def _worth(x):
        """Quanto vale o que foi levado em troca, na mesma régua dos objetivos."""
        name = x[1]
        return 1.6 if "inibidor" in name or "nexus" in name else 1. if "torre" in name else 4 if "Ancião" in name else 3 if "Barão" in name else 1.5 if "Dragão" in name else 1.3 if "Arauto" in name else .9

    def _stolen(self, o):
        """Objetivo que era deles e saiu com o nosso golpe: eles estavam em maioria ou só um dos nossos participou no meio de dois ou mais."""
        return len(o["who"]) == 1 and len(o["theirs_near"]) >= 2 and len(o["theirs_near"]) > len(o["ours_near"])

    # --- como dizer ------------------------------------------------------------------
    def champ(self, i):
        return self.st.champ_name(self.ps[i]["championId"])

    def subj(self, i, start=True):
        if i == self.pid:
            return "Você" if start else "você"
        return f"{'O' if start else 'o'} seu {SEAT[self.role[i]]} ({self.champ(i)})"

    def their(self, i):
        return f"o {SEAT[self.role[i]]} deles ({self.champ(i)})"

    def doing(self, i, o):
        """O que a pessoa rendeu no minuto em que o objetivo caiu."""
        a, b = self.stat(i, o["t"]), self.stat(i, o["t"] + 60)
        farm, gold = cs_of(b) - cs_of(a), b["totalGold"] - a["totalGold"]
        when = f"Na hora d{'as' if o['kind'] == 'HORDE' else 'o'} {o['short'] if o['kind'] != 'HORDE' else 'Vastilarvas'}, "
        if farm >= 4:
            return when + f"estava farmando ({farm} nesse minuto). "
        if gold < PASSIVE + 60 and self.role[i] != "UTILITY":
            return when + "não estava nem farmando: o ouro quase não mexeu nesse minuto. "
        return ""

    def tower_near(self, p, t, reach=4300):
        """A torre deles mais perto que ainda estava de pé: {"lane"} ou None."""
        up = [(gap(q, p), ln) for ln, l in TURRETS[300 - self.mine].items() for q in l if not any(b["owner"] != self.mine and b["t"] <= t and gap(b["p"], q) < 700 for b in self.builds)]
        near = min(up, default=(9e9, None))
        return near[1] if near[0] < reach else None

    def add(self, i, code, due, title, text, fix, moments=(), sure=True, team=False):
        """`i` é de quem é o achado; `due`, o ouro que ele custou (ver ledger.py) ou um peso fixo quando não dá para contar; `team` marca o que é do time todo."""
        if isinstance(due, Due):
            due.gold *= 1 if sure else .7
        else:
            due *= 1 if sure else .7
        self.asked.append({"pid": i, "code": code, "due": due, "title": title, "text": text, "drill": fix, "moments": sorted({round(m) for m in moments}), "team": team, "me": i == self.pid and not team})

    def lost(self, f):
        """O ouro que uma luta perdida custou ao time. A diferença medida minuto a minuto às vezes não pega o lance, então os abates valem como piso."""
        return max(0, -self.swing(f["a"], f["b"]), (f["against"] - f["for"]) * HELPED)

    # --- as perguntas -------------------------------------------------------------------
    def read(self):
        for ask in (self.missing, self.late, self.died_before, self.trips, self.stuck, self.outnumbered, self.unused, self.free_towers, self.jungle, self.one_side, self.lanes, self.slipped,
                    self.first_down, self.one_by_one, self.for_free, self.greed, self.pocket, self.bystander, self.sides, self.waited, self.heavy_bag, self.wasteful,
                    self.no_pressure, self.side_alone, self.risky, self.uphill, self.aram, self.idle, self.caught, self.vision, self.closing):
            ask()
        self.praise()
        for i, team in sorted({(n["pid"], n["team"]) for n in self.asked}):
            self.notes += self.led.bill(i, [n for n in self.asked if (n["pid"], n["team"]) == (i, team)])
        self.notes.sort(key=lambda n: -n["weight"])
        return self

    def missing(self):
        """Quem estava vivo e longe quando eles levaram um objetivo, sem tirar nada em troca."""
        items = defaultdict(list)
        for o in self.objs:
            if o["ours"] or o["verdict"] == "trocado":
                continue
            late = 1 if o["t"] > LANES_END else 0
            for i in self.us:
                duty = DUTY[o["pit"], late][self.role[i]]
                if o["state"][i] != "longe" or self.haul(self.mine, o["t"] - 60, o["t"] + 75, i) or self.takes(i, o["t"] - 45, o["t"] + 45):
                    continue
                alone = len(o["theirs_near"]) <= 1
                gone = sum(o["state"][x] == "longe" and DUTY[o["pit"], late][self.role[x]] >= .5 for x in self.us)              # faltou mais de um? a conta se divide, até a metade
                w = o["gold"] * duty * {0: 1, 1: 1, 2: .65}.get(gone, .5) * {"mortos": .4, "perdido": .7}.get(o["verdict"], 1) * (1 if self.tr.sure(i, o["t"], o["p"]) else .8)
                if w > 60:
                    items[i].append((w, o, alone))
        for i, l in items.items():
            total, big = sum(w for w, *_ in l), max(l, key=lambda x: x[0])[1]
            say = [f"{o['short']} aos {clock(o['t'])}, {'com você ' if i == self.pid else ''}{place(self.tr.at(i, o['t']), self.mine)}" for _, o, _ in l]
            text = f"{self.subj(i)} estava longe quando eles levaram: {few(say)}. "
            text += self.doing(i, big)
            short = [o for _, o, _ in l if o["verdict"] == "desvantagem"]
            if short:
                o = short[0]
                text += f"Aos {clock(o['t'])} a conta no lugar era de {len(o['ours_near'])} contra {len(o['theirs_near'])}. "
            if any(a and o["verdict"] == "entregue" for _, o, a in l):
                text += "E teve objetivo que o caçador deles fez praticamente sozinho. "
            self.add(i, "ausente", Due(total), f"Longe de {count(len(l), 'um objetivo perdido', 'objetivos perdidos')}", text.strip(), self.advice("ausente", i), [o["t"] for _, o, _ in l], all(self.tr.sure(i, o["t"], o["p"]) for _, o, _ in l[:1]))

    def late(self):
        """Quem participou da disputa, mas ainda estava longe 40 segundos antes: chegou sem visão e sem posição."""
        for i in self.us:
            l = [o for o in self.objs if not o["ours"] and o["verdict"] != "trocado" and o["t"] > 420 and o["state"][i] in ("la", "perto") and self.tr.state(i, o["t"] - 40, o["p"]) == "longe" and DUTY[o["pit"], 1 if o["t"] > LANES_END else 0][self.role[i]] >= .6]
            if l:
                self.add(i, "atrasado", Due(.35 * sum(o["gold"] for o in l)), f"Chegou em cima da hora em {count(len(l), 'um objetivo', 'objetivos')}",
                         f"{self.subj(i)} apareceu na disputa, mas 40 segundos antes ainda estava longe: {few([o['short'] + ' aos ' + clock(o['t']) + ', vindo d' + place(self.tr.at(i, o['t'] - 40), self.mine)[1:] for o in l])}. Quem chega depois entra no escuro e sem escolher onde lutar.",
                         self.advice("atrasado", i), [o["t"] - 40 for o in l])

    def for_free(self):
        """Mortes que não compraram nada: nem abate, nem objetivo, nem torre em volta."""
        for i in self.us:
            ds = [k for k in self.kills if k["v"] == i]
            free = [k for k in ds if not [x for x in self.kills if x["team"] == self.mine and abs(x["t"] - k["t"]) < 22 and gap(x["p"], k["p"]) < 4200] and not self.haul(self.mine, k["t"] - 25, k["t"] + 45)]
            if len(free) >= 3 and len(free) / len(ds) >= .5:
                after = [[n for _, n, _ in self.haul(300 - self.mine, k["t"], k["t"] + 55)] for k in free]
                paid, cost = sum(map(bool, after)), [n for l in after for n in l]
                self.add(i, "de_graca", Due(dies=[k["t"] for k in free], parts=("morte", "sequencia", "depois")), f"{len(free)} mortes de graça",
                         f"{('As suas ' + str(len(ds)) + ' mortes' if len(free) == len(ds) else str(len(free)) + ' das suas ' + str(len(ds)) + ' mortes') if i == self.pid else ('Todas as ' + str(len(ds)) if len(free) == len(ds) else str(len(free)) + ' das ' + str(len(ds))) + ' mortes d' + self.subj(i, False)} foram de graça: nenhum abate por perto, nenhum objetivo, nenhuma torre ({few([clock(k['t']) + ' ' + place(k['p'], self.mine) for k in free], 5)})."
                         + (f" E em menos de um minuto {'uma' if paid == 1 else paid} delas {'virou' if paid == 1 else 'viraram'} {join(sorted(set(cost)))} para eles." if cost else ""), self.advice("de_graca", i), [k["t"] for k in free])

    def greed(self):
        """Fez a jogada, ficou mais um pouco e morreu sem ninguém por perto."""
        for i in self.us:
            l = []
            for k in (k for k in self.kills if k["v"] == i):
                win = [e for e in self.kills + self.epics + self.builds if i in e["who"] and 9 < k["t"] - e["t"] < 45 and gap(e["p"], k["p"]) < 6000]
                others = [x for x in self.kills if x is not k and -4 < k["t"] - x["t"] < 13 and gap(x["p"], k["p"]) < 4500 and (x["who"] | {x["v"]}) & (set(self.us) - {i})]
                if win and not others and not [x for x in self.us if x != i and self.tr.state(x, k["t"] - .5, k["p"]) in ("perto", "talvez")]:
                    l.append((k, max(win, key=lambda e: e["t"])))
            if l and (i == self.pid or len(l) >= 2):
                say = [f"{clock(k['t'])}, {round(k['t'] - e['t'])} segundos depois {'do abate' if 'v' in e else 'da torre' if 'owner' in e else 'do ' + self.name_of(e) if e['kind'] != 'HORDE' else 'das Vastilarvas'}" for k, e in l]
                self.add(i, "ganancia", Due(dies=[k["t"] for k, _ in l]), "Ficou tempo demais depois da jogada", f"{self.subj(i)} fez a parte difícil e morreu sozinho logo em seguida: {few(say)}. O ouro que tinha ganhado foi junto.", self.advice("ganancia", i), [k["t"] for k, _ in l])

    def pocket(self):
        """Ouro parado na mochila por minutos seguidos, mesmo sem morrer. Só o seu: o dos outros não ajuda ninguém."""
        run, bad = [], []
        for f in self.frames[4:]:
            t, bag = f["timestamp"] / 1000, f["participantFrames"][str(self.pid)]["currentGold"]
            if bag >= 1700:
                run.append((t, bag))
            else:
                bad += [run] if len(run) >= 3 else []
                run = []
        bad += [run] if len(run) >= 3 else []
        bad = [r for r in bad if r[0][0] < self.dur - 240 and r[0][1] < 9000]
        if bad:
            top = max((x for r in bad for x in r), key=lambda x: x[1])
            self.add(self.pid, "bolso", min(2, .3 * sum(len(r) for r in bad)), "Segurou ouro demais", f"Você andou com mais de 1.700 de ouro sem gastar por {few([str(len(r)) + ' minutos seguidos, a partir dos ' + clock(r[0][0]) for r in bad])}. O máximo foi {mil(top[1])}, aos {clock(top[0])}. É um item inteiro que lutou na loja.",
                     "Bateu 1.300 depois dos 15 minutos? A próxima onda empurrada é a deixa para voltar. Volta curta agora rende mais do que volta longa depois de morrer.", [r[0][0] for r in bad])

    def bystander(self):
        """Aliado morrendo do seu lado sem você entrar. Só conta quando dá para confiar na sua posição."""
        l = []
        for k in self.kills:
            if k["team"] == self.mine or k["v"] == self.pid or self.tr.dead(self.pid, k["t"]) or k["t"] < 180:
                continue
            a, b = self.tr._around(self.pid, k["t"])
            near = min((a, b), key=lambda x: abs(x[0] - k["t"]))
            f = next(f for f in self.fights if k in f["kills"])
            if abs(near[0] - k["t"]) <= 9 and gap(near[1:3], k["p"]) < 2100 and self.pid not in f["in"] and not home(k["p"], self.mine):
                l.append((k, f))
        if l:
            self.add(self.pid, "plateia", Due(HELPED / 3 * len(l)), f"{count(len(l), 'Um aliado caiu', 'aliados caíram')} do seu lado sem você entrar",
                     f"Você estava a poucos passos e não participou da luta: {few([self.subj(k['v'], False) + ' aos ' + clock(k['t']) + ', ' + str(len([x for x in k['who'] if x in self.them])) + ' contra ele' for k, _ in l])}. Pode ter sido a escolha certa. O que não pode é ser falta de olhar o mapa.",
                     "Nesses instantes, decida em um segundo: ou entra junto, ou usa o tempo que ele comprou para levar onda, torre ou acampamento do outro lado.", [k["t"] for k, _ in l])

    def one_side(self):
        """Por onde a selva jogou: só para um lado, ou insistindo na rota que já tinha virado."""
        j = self.at_seat.get((self.mine, "JUNGLE"))
        if not j:
            return
        until, plays, sunk = min(900, self.dur), Counter(), []
        for k in [k for k in self.kills if 120 < k["t"] < until and (j in k["who"] or k["v"] == j)]:
            ln = min(LANE_PT, key=lambda n: lane_distance(k["p"], n))
            if lane_distance(k["p"], ln) > 2600:
                continue
            own = [i for i in self.us if LANE.get(self.role[i]) == ln]
            behind = sum(self.stat(i, k["t"] - 30)["totalGold"] - self.stat(self.rival[i], k["t"] - 30)["totalGold"] for i in own if self.rival[i])
            if k["v"] == j:
                if behind < -600:
                    sunk.append((k, ln, behind))
            else:
                plays[ln] += 1
        total = sum(plays.values())
        if len(sunk) >= 2:
            worst = Counter(ln for _, ln, _ in sunk).most_common(1)[0][0]
            self.add(j, "insistiu", Due(dies=[k["t"] for k, *_ in sunk]), "Insistiu na rota que já tinha virado", f"{self.subj(j)} morreu {times(len(sunk))} tentando ajudar rota que já estava bem atrás em ouro ({few([clock(k['t']) + ' ' + ('na rota inferior' if ln == 'BOTTOM' else 'no ' + LANE_PT[ln]) for k, ln, _ in sunk])}). Rota que perde 600 de ouro perde também a luta de dois contra dois.",
                     self.advice("insistiu", j), [k["t"] for k, *_ in sunk])
        if total >= 6 and max(plays.values()) / total >= .8:
            ln = plays.most_common(1)[0][0]
            self.add(j, "um_lado", 1, f"Jogou quase só para {'a rota inferior' if ln == 'BOTTOM' else 'o ' + LANE_PT[ln]}", f"{plays[ln]} das {total} jogadas de rota {'suas' if j == self.pid else 'd' + self.subj(j, False)} até os {clock(until)} foram no mesmo lugar. Funciona enquanto essa rota ganha; quando eles entendem, as outras duas ficam sozinhas.",
                     self.advice("um_lado", j))

    def slipped(self):
        """O trecho da fase de rotas em que a sua vantagem de farm e ouro escapou, e o que aconteceu ali."""
        i, r = self.pid, self.rival[self.pid]
        if self.role[i] == "JUNGLE" or not r or self.dur < 700:
            return
        diff = [(f["timestamp"] / 1000, f["participantFrames"][str(i)]["totalGold"] - f["participantFrames"][str(r)]["totalGold"], cs_of(f["participantFrames"][str(i)]) - cs_of(f["participantFrames"][str(r)])) for f in self.frames[2:16]]
        worst = min(((a, b) for a, b in zip(diff, diff[3:])), key=lambda x: x[1][1] - x[0][1], default=None)
        if not worst or worst[1][1] - worst[0][1] > -520:
            return
        (t0, g0, c0), (t1, g1, c1) = worst
        why = [f"você morreu aos {clock(k['t'])}" for k in self.kills if k["v"] == i and t0 - 40 <= k["t"] <= t1] + [f"{self.champ(r)} participou de abate {place(k['p'], self.mine)} aos {clock(k['t'])}" for k in self.kills if r in k["who"] and k["v"] != i and t0 <= k["t"] <= t1]
        text = f"Entre {clock(t0)} e {clock(t1)}, a diferença para {self.champ(r)} foi de {g0:+d} para {g1:+d} de ouro".replace("-", "−")
        if self.role[i] != "UTILITY" and c0 - c1 >= 5:
            text += f", com {c0 - c1} de farm perdido"
        text += f": {join(why[:3])}." if why else ". Não teve abate no meio: foi onda perdida mesmo, provavelmente em uma volta à base na hora errada."
        self.add(i, "escapou", Due(g0 - g1, inside=[k["t"] for k in self.kills if k["v"] == i and t0 - 40 <= k["t"] <= t1]), f"A rota escapou entre {clock(t0)} e {clock(t1)}", text, self.advice("escapou", i), [t0, *[k["t"] for k in self.kills if k["v"] == i and t0 - 40 <= k["t"] <= t1]])

    def sides(self):
        """Depois das rotas, quem deixou de pegar as ondas das laterais."""
        if self.dur < 1500:
            return
        for i in self.us:
            r = self.rival[i]
            if self.role[i] not in ("TOP", "MIDDLE", "BOTTOM") or not r:
                continue
            end = self.dur - 30
            gained = lambda x: cs_of(self.stat(x, end)) - cs_of(self.stat(x, 840))
            a, b, mins = gained(i), gained(r), (end - 840) / 60
            if b / mins >= 5 and a < b * .62 and b - a >= 28:
                self.add(i, "laterais", Due((b - a) * CS), f"{b - a} de farm a menos depois dos 14 minutos", f"{self.subj(i)} fez {a} de farm dos 14 em diante, e {self.their(r)} fez {b}. São uns {round((b - a) / 6.5)} ondas, ou {mil(round((b - a) * CS, -2))} de ouro, que ficaram no chão.", self.advice("laterais", i), [840])

    def _spans(self):
        """Cada vez que um objetivo esteve em campo: (tipo, nasceu, saiu, quem levou ou None)."""
        out = []
        for kind in ("DRAGON", "RIFTHERALD", "BARON_NASHOR"):
            born, again, gone = CLOCK[kind]
            until, souls = min(gone or 9e9, self.dur - 20), Counter()
            for e in [e for e in self.epics if e["kind"] == kind or kind == "DRAGON" and e["kind"] == "ELDER"]:
                out.append((e["kind"], born, e["t"], e))
                souls[e["team"]] += e["kind"] == "DRAGON"
                born = e["t"] + (360 if kind == "DRAGON" and max(souls.values()) >= 4 else again) if again else 9e9
            if born < until:
                out.append(("ELDER" if kind == "DRAGON" and max(souls.values(), default=0) >= 4 else kind, born, until, None))
        return out

    def waited(self):
        """Objetivo em campo por minutos com o seu time na frente, sem ninguém começar."""
        l = []
        for kind, born, gone, e in self._spans():
            stay, floor = gone - born, {"DRAGON": 170, "RIFTHERALD": 150}.get(kind, 260)
            leads = [self.lead_at(born + 15 + n * 30) for n in range(int((stay - 15) // 30) + 1)] if stay > floor else []
            if leads and min(leads) >= 1500:
                l.append((worth(kind) * (.7 if e and e["team"] != self.mine else .25 * min(2, stay / floor)), kind, born, stay, round(sum(leads) / len(leads), -2), e))
        if l:
            one = lambda k: {"ELDER": "o Dragão Ancião"}.get(k) or "o " + MONSTER[k]
            say = [f"{one(k)} ficou {clock(stay)} em campo a partir dos {clock(born)}, com vocês uns {mil(round(lead))} na frente, e {'quem levou foram eles' if e and e['team'] != self.mine else 'só então alguém fez' if e else 'ninguém fez'}" for _, k, born, stay, lead, e in sorted(l, key=lambda x: -x[0])]
            text = few(say, 3)
            hunter = self.role[self.pid] == "JUNGLE"
            self.add(self.pid, "demora", Due(sum(w for w, *_ in l)), "Objetivo esperando com vocês na frente", f"{text[0].upper() + text[1:]}. Quem está na frente quer o próximo objetivo o quanto antes: cada minuto parado é ouro que eles recuperam farmando.",
                     "Está na frente e o objetivo nasceu? Nos primeiros 60 segundos, junte quem está perto e comece. Eles vêm em desvantagem ou entregam." if hunter else
                     "Com vantagem, o objetivo é o destino de todo mundo. Sinalize assim que nascer e vá limpando a visão do rio: o caçador começa quando vê gente chegando.", [b for _, _, b, *_ in l], True, team=not hunter)

    def heavy_bag(self):
        """Luta de objetivo com o ouro de um item inteiro na mochila."""
        l = []
        for o in self.objs:
            if not o["fight"] or o["state"][self.pid] not in ("la", "perto") or o["t"] < 480:
                continue
            a = o["fight"]["a"]
            n = next((n for n in range(len(self.frames) - 2, -1, -1) if self.frames[n]["timestamp"] / 1000 <= a), 0)
            now, after = (self.frames[x]["participantFrames"][str(self.pid)] for x in (n, n + 1))
            if a - self.frames[n]["timestamp"] / 1000 < 50 and now["currentGold"] >= (1500 if a < 1200 else 1900) and after["currentGold"] > now["currentGold"] - 500 and not home((now["position"]["x"], now["position"]["y"]), self.mine):
                l.append((o, now["currentGold"]))
        if l:
            lost = [o for o, _ in l if not o["ours"]]
            self.add(self.pid, "sem_gastar", Due(.35 * sum(o["gold"] for o in lost)) if lost else min(1.2, .6 * len(l)), f"Foi para {'o objetivo' if len(l) == 1 else 'os objetivos'} com o item no bolso", f"Você lutou pelo objetivo com ouro de sobra na mochila: {few([o['short'] + ' aos ' + clock(o['t']) + ', com uns ' + mil(round(g, -1)) for o, g in l])}."
                     + (f" {'Esse foi deles.' if len(l) == 1 else 'Todos foram deles.' if len(lost) == len(l) and len(l) > 1 else 'Um deles se perdeu.' if len(lost) == 1 else str(len(lost)) + ' se perderam.'}" if lost else "")
                     + " Um item a mais na luta certa vale mais do que na próxima.", "O relógio manda: faltam 90 segundos para o objetivo e tem um item pago? Volte já. Dá tempo de ir à loja e chegar junto com o time.", [o["t"] - 60 for o, _ in l])

    def wasteful(self):
        """Quanto de cada luta ganha virou torre ou objetivo, nos dois times."""
        def rate(team):
            won = [f for f in self.fights if f["a"] > 360 and f["b"] < self.dur - 60 and (f["for"] - f["against"]) * (1 if team == self.mine else -1) >= 1]
            return len(won), sum(bool(self.haul(team, f["a"], f["b"] + 80)) for f in won), won
        (a, x, won), (b, y, _) = rate(self.mine), rate(300 - self.mine)
        if a >= 5 and b >= 3 and x / a <= .4 and y / b - x / a >= .2:
            dry = [f for f in won if not self.haul(self.mine, f["a"], f["b"] + 80)]
            self.add(self.pid, "aproveitar", Due((y / b - x / a) * a * GOLD["torre"] * .6), "Eles aproveitaram melhor cada luta", f"Vocês ganharam {a} lutas depois dos 6 minutos, e {'só uma virou' if x == 1 else 'nenhuma virou' if not x else 'só ' + str(x) + ' viraram'} torre ou objetivo. Eles ganharam {b}, e {y} {'virou' if y == 1 else 'viraram'}.",
                     "Crie o hábito: acabou a luta, alguém sinaliza. Torre mais perto, objetivo vivo ou a selva deles, nessa ordem.", [f["b"] for f in dry], True, team=True)
        elif a >= 5 and x / a >= .6 and x / a - y / max(b, 1) >= .15:
            self.good[self.pid].append(f"O time transformou {x} de {a} lutas ganhas em torre ou objetivo.")

    def no_pressure(self):
        """O caçador que quase não aparece nas rotas, contra um que aparece."""
        j, e, until = self.at_seat.get((self.mine, "JUNGLE")), self.at_seat.get((300 - self.mine, "JUNGLE")), min(840, self.dur)
        if not j or not e:
            return
        plays = lambda i: [k for k in self.takes(i, 120, until)]
        a, b = plays(j), plays(e)
        if len(b) - len(a) >= 3:
            farm = self.stat(j, until)["jungleMinionsKilled"] - self.stat(e, until)["jungleMinionsKilled"]
            self.add(j, "pouca_pressao", Due(max(150, (len(b) - len(a)) * HELPED * .4 - farm * CS)), "Pouca presença nas rotas", f"Até os {clock(until)}, {self.subj(j, False)} participou de {len(a)} {'abate' if len(a) == 1 else 'abates'}, e {self.their(e)} participou de {len(b)}. "
                     + (f"A diferença de farm na selva foi de {abs(farm)} {'a favor' if farm > 0 else 'contra'}{', então nem o farm compensou' if farm < 8 else ''}." if farm else "E o farm da selva ficou igual, então nem isso compensou."), self.advice("pouca_pressao", j), [k["t"] for k in b[:8]])

    def side_alone(self):
        """Minutos sozinho na lateral que não derrubaram torre nem puxaram ninguém."""
        if self.dur < 1380:
            return
        for i in self.us:
            if self.role[i] not in ("TOP", "MIDDLE", "BOTTOM"):
                continue
            mins = []
            for f in self.frames[15:]:
                t = f["timestamp"] / 1000
                p = self.tr.at(i, t)
                if t < self.dur - 60 and not self.tr.dead(i, t) and lane_at(p) in ("TOP", "BOTTOM") and not home(p, self.mine) and not [x for x in self.us if x != i and not self.tr.dead(x, t) and gap(self.tr.at(x, t), p) < 3200]:
                    pull = sum(not self.tr.dead(x, t) and gap(self.tr.at(x, t), p) < 3600 for x in self.them)
                    mins.append((t, pull))
            alone = [t for t, pull in mins if pull < 2]
            took = [b for b in self.builds if i in b["who"] and b["t"] > 900 and b["lane"] in ("TOP", "BOTTOM")]
            if len(mins) >= 6 and not took and len(alone) / len(mins) >= .7:
                self.add(i, "lateral_vazia", min(2.4, .24 * len(mins)), f"{len(mins)} minutos sozinho na lateral, nenhuma torre", f"{self.subj(i)} passou {len(mins)} minutos sozinho nas laterais depois dos 15 e não participou de nenhuma torre por lá. Em {len(alone)} deles, também não puxou dois inimigos. O time jogou 4 contra 5 sem nada em troca.",
                         self.advice("lateral_vazia", i), alone[:8])

    def risky(self):
        """Lugar perigoso em que nada aconteceu também é erro: sozinho do lado deles, com dois ou mais por perto."""
        i, l = self.pid, []
        for f in self.frames[3:]:
            t = f["timestamp"] / 1000
            here = lambda x: (f["participantFrames"][str(x)]["position"]["x"], f["participantFrames"][str(x)]["position"]["y"])
            p = here(i)
            deep = (p[0] + p[1] - 14850) / 1.4142 * (1 if self.mine == 100 else -1)
            if self.tr.dead(i, t) or deep < 700 or [x for x in self.us if x != i and not self.tr.dead(x, t) and gap(here(x), p) < 3300]:
                continue
            foes = [x for x in self.them if not self.tr.dead(x, t) and gap(here(x), p) < 3600]
            if len(foes) >= 2 and not self.takes(i, t - 20, t + 20):
                l.append((t, p, len(foes), any(t < a < t + 30 for a, _ in self.tr.deaths[i])))
        safe = [x for x in l if not x[3]]
        if len(safe) >= 2:
            self.add(i, "risco", min(2, .4 * len(safe)), f"{len(safe)} vezes no lugar errado, sem pagar por isso", f"Você estava sozinho do lado deles, com dois ou mais inimigos a uma tela e meia de distância: {few([clock(t) + ' ' + place(p, self.mine) + ' (' + str(n) + ' deles)' for t, p, n, _ in safe])}. Não morreu, mas foi por eles não terem visto, não por ter sido uma boa ideia.",
                     "Antes de cruzar o rio sozinho, ache três deles no minimapa. Não achou? Eles estão perto de você.", [t for t, *_ in safe])

    def uphill(self):
        """Lutas perdidas em que você entrou com menos gente."""
        l = []
        for f in self.fights:
            a, b = len(f["ours"]), len(f["theirs"])
            if f["a"] > 420 and self.pid in f["in"] and f["against"] > f["for"] and a >= 2 and a + len(f["maybe"]) < b and b >= 3:
                l.append((f, a, b))
        if l:
            self.add(self.pid, "em_menor", Due(.35 * sum(self.lost(f) for f, *_ in l)), f"Entrou em {count(len(l), 'uma luta', 'lutas')} com menos gente", f"O time estava em menor número e a luta foi aceita mesmo assim: {few([clock(f['a']) + ', ' + str(a) + ' contra ' + str(b) + ' ' + place(f['p'], self.mine) + ' (' + str(f['for']) + ' a ' + str(f['against']) + ' em abates)' for f, a, b in l])}. Perder a luta aqui já estava decidido antes do primeiro golpe.",
                     self.advice("em_menor", self.pid), [f["a"] for f, *_ in l])

    def died_before(self):
        """Morte logo antes de eles levarem um objetivo. A sua já tem regra própria na análise individual."""
        for i in self.us:
            if i == self.pid:
                continue
            l = [(o, a) for o in self.objs if not o["ours"] and o["worth"] >= 1.2 and o["verdict"] != "trocado" for a, b in self.tr.deaths[i] if 8 < o["t"] - a < 50 and o["t"] < b + 20
                 and not any(f["a"] <= a <= f["b"] and len(f["ours"]) >= 3 for f in self.fights)]
            if l:
                self.add(i, "abriu", Due(dies=[a for _, a in l], parts=("depois",)), f"Morreu {'logo antes de um objetivo' if len(l) == 1 else f'antes de {len(l)} objetivos'}",
                         f"{self.subj(i)} caiu pouco antes: {few(['aos ' + clock(a) + ', e eles levaram ' + o['short'] + ' aos ' + clock(o['t']) for o, a in l])}. Com um a menos, eles só tiveram que andar até lá.",
                         self.advice("abriu", i), [a for _, a in l])

    def _path(self, i, a, b):
        return [(t, (x, y)) for t, x, y, _ in self.tr.points[i] if a <= t <= b]

    def _trips(self, i, until):
        """Saídas da rota: de quando deixou o próprio lado até voltar para ele, para a base ou morrer."""
        lane, team, out, cur, last = LANE[self.role[i]], self.tr.team[i], [], None, 0
        for t, p in self._path(i, 150, until):
            near = lane_distance(p, lane) < 2600 and lane_at(p) in (None, lane)
            if self.tr.dead(i, t) or home(p, team) or near:
                if cur:
                    cur["back"] = t
                    out.append(cur)
                    cur = None
                last = t
            elif lane_distance(p, lane) > 4200:
                cur = cur or {"left": last, "there": t, "p": p}
                if lane_at(p) and not lane_at(cur["p"]):
                    cur["p"] = p
        if cur:
            cur["back"] = min(until, self.dur)
            out.append(cur)
        for x in out:
            x["got"], x["hits"] = self.haul(team, x["left"], x["back"] + 5, i), [k for k in self.takes(i, x["left"], x["back"] + 5) if lane_distance(k["p"], lane) > 2600]
            x["fell"] = [b for b in self.builds if b["owner"] == team and b["lane"] == lane and x["left"] < b["t"] < x["back"] + 12]
            x["died"] = any(x["left"] < a <= x["back"] + 1 for a, _ in self.tr.deaths[i])
            r = self.rival[i]
            x["lost"] = (cs_of(self.stat(r, x["back"] + 30)) - cs_of(self.stat(r, x["left"]))) - (cs_of(self.stat(i, x["back"] + 30)) - cs_of(self.stat(i, x["left"]))) if r else 0
            x["jump"] = TELEPORT in (self.ps[i]["summoner1Id"], self.ps[i]["summoner2Id"]) and gap(self.tr.at(i, x["left"]), x["p"]) > 9000 and x["there"] - x["left"] < 70
        return out

    def trips(self):
        """Quem largou a rota e voltou de mãos vazias, e o que isso custou."""
        for i in self.us:
            role = self.role[i]
            if role == "JUNGLE":
                continue
            until = min(1080, self.outer[self.mine, LANE[role]] + 30, self.dur)            # depois que a primeira torre cai, andar pelo mapa é o normal
            all_trips = self._trips(i, max(until, 840))
            bad = [x for x in all_trips if not x["got"] and not x["hits"] and (x["fell"] or x["died"] or x["lost"] >= 9)]
            paid = [x for x in all_trips if x["got"] or x["hits"]]
            if paid:
                self.good[i].append(f"Saiu da rota e rendeu {times(len(paid))}: {few([clock(x['there']) + ' ' + place(x['p'], self.mine) for x in paid], 3)}.")
            if not bad:
                continue
            due = Due(sum(GOLD["torre"] * bool(x["fell"]) + max(0, min(25, x["lost"])) * CS for x in bad), [a for x in bad for a, _ in self.tr.deaths[i] if x["left"] < a <= x["back"] + 1])
            worst = max(bad, key=lambda x: (bool(x["fell"]), x["died"], x["lost"]))
            way = " (pelo tempo e pela distância, de Teleporte)" if worst["jump"] else ""
            text = f"{self.subj(i)} foi parar {place(worst['p'], self.mine)} aos {clock(worst['there'])}{way} e não saiu de lá com abate, objetivo nem torre. "
            if worst["fell"]:
                text += f"Enquanto isso, {'a sua' if i == self.pid else 'a'} torre {'do ' if LANE[role] != 'BOTTOM' else 'da '}{LANE_PT[LANE[role]]} caiu, aos {clock(worst['fell'][0]['t'])}. "
            if worst["died"]:
                text += "E ainda morreu na volta. " if not worst["fell"] else "E ainda teve morte no caminho. "
            if worst["lost"] >= 6:
                text += f"O rival de rota fez {worst['lost']} de farm a mais nesse tempo. "
            if len(bad) > 1:
                text += f"Aconteceu mais {times(len(bad) - 1)}: {few([clock(x['there']) for x in bad if x is not worst])}."
            title = "Saiu da rota e perdeu a torre" if worst["fell"] else count(len(bad), "Saiu da rota e voltou sem nada", "saídas de rota sem retorno")
            self.add(i, "viagem", due, title, text.strip(), self.advice("viagem", i), [x["there"] for x in bad])

    def _outs(self, i, until):
        """Jogadas fora da própria rota em que a pessoa participou."""
        lane = LANE[self.role[i]]
        evs = [e for e in self.kills + self.epics if 150 < e["t"] < until and i in e["who"] and lane_distance(e["p"], lane) > (2600 if lane != "BOTTOM" else 3600)]
        out = []
        for e in sorted(evs, key=lambda e: e["t"]):
            if not out or e["t"] - out[-1]["t"] > 45:
                out.append(e)
        return out

    def stuck(self):
        """Quem nunca saiu da rota enquanto o rival rodava o mapa. Vale para o meio e o suporte, que são quem mais pode andar, e para o topo com menos peso."""
        until = min(960, self.dur)
        if until < 720:
            return
        fights = [f for f in self.fights if 150 < f["a"] < until]
        for i in self.us:
            role, r = self.role[i], self.rival[i]
            if role not in ("MIDDLE", "UTILITY", "TOP") or not r:
                continue
            a, b = self._outs(i, until), self._outs(r, until)
            away = [f for f in fights if lane_distance(f["p"], LANE[role]) > 3000 and len(f["in"]) >= 3]
            if len(a) >= 3 and len(a) >= len(b):
                self.good[i].append(f"Apareceu em {len(a)} jogadas fora da rota até os {clock(until)}.")
            if len(a) > 1 or len(b) - len(a) < 2 and not (role == "MIDDLE" and not a and len(away) >= 5):
                continue
            cost = sum(HELPED if "v" in e else worth(e["kind"]) for e in b) * .5 * (len(b) - len(a)) / len(b) if b else sum(self.lost(f) for f in away if f["against"] > f["for"]) * .2
            cost *= {"MIDDLE": 1, "UTILITY": .85, "TOP": .5}[role]
            s, q = self.stat(i, until), self.stat(r, until)
            ahead = cs_of(s) - cs_of(q)
            text = f"Até os {clock(until)}, {self.subj(i, False)} {'não participou de nenhuma jogada' if not a else 'só participou de uma jogada'} fora da rota"
            text += f", e {self.their(r)} apareceu em {len(b)}: {few([clock(e['t']) + ' ' + place(e['p'], self.mine) for e in b])}. " if b else f". Nesse tempo houve {len(away)} lutas nas outras rotas e no rio. "
            if ahead >= 15 and role != "UTILITY":
                text += f"Em troca, farmou {ahead} a mais, então não foi tempo jogado fora. "
                cost -= ahead * CS
            self.add(i, "preso", Due(cost) if cost >= 150 else .5, {"MIDDLE": "Meio que não sai do meio", "UTILITY": "Suporte colado no atirador", "TOP": "Ilha no topo"}[role], text.strip(), self.advice("preso", i), [e["t"] for e in b] or [f["a"] for f in away[:6]])

    def outnumbered(self):
        """Lutas perdidas com gente de menos porque alguém estava em outro lugar sem tirar nada de lá."""
        items = defaultdict(list)
        for f in self.fights:
            if f["against"] - f["for"] < 1 or len(f["in"]) < 4 or f["a"] < 480:
                continue
            a, b = len(f["ours"]), len(f["theirs"])
            if a + len(f["maybe"]) >= b or a < 2:
                continue
            for i in self.us:
                duty = FIGHT[side(f["p"])][0][self.role[i]] if f["a"] < LANES_END else 1
                if duty and f["state"][i] == "longe" and not self.haul(self.mine, f["a"] - 40, f["b"] + 70, i) and not self.takes(i, f["a"] - 40, f["b"] + 40):
                    lane = f["a"] < LANES_END and self.role[i] != "JUNGLE" and lane_at(self.tr.at(i, f["a"])) == LANE[self.role[i]]
                    items[i].append((self.lost(f) * .35 * duty * (.4 if lane else 1) * (1 if self.tr.sure(i, f["a"], f["p"]) else .7), f))
        for i, l in items.items():
            total = sum(w for w, _ in l)
            say = [f"{clock(f['a'])}, {len(f['ours'])} contra {len(f['theirs'])} {place(f['p'], self.mine)}, com {'você' if i == self.pid else 'ele'} {place(self.tr.at(i, f['a']), self.mine)}" for _, f in l]
            self.add(i, "fora_luta", Due(total), f"Fora de {count(len(l), 'uma luta perdida', 'lutas perdidas')} por falta de gente",
                     f"{self.subj(i)} estava em outro canto do mapa e não levou torre nem objetivo por lá: {few(say, 3)}.", self.advice("fora_luta", i), [f["a"] for _, f in l], True)

    def unused(self):
        """Luta ganha que não virou torre nem objetivo."""
        l = []
        for f in self.fights:
            if f["for"] - f["against"] < 2 or f["b"] > self.dur - 45:
                continue
            up = [i for i in self.us if not self.tr.dead(i, f["b"] + 5)]
            down = [i for i in self.them if self.tr.dead(i, f["b"] + 12)]
            if len(up) < 3 or len(down) < 2 or self.haul(self.mine, f["a"], f["b"] + 85):
                continue
            t, spot = f["b"], []
            if self.alive("BARON_NASHOR", t + 15) and len(down) >= 3:
                spot.append((GOLD["BARON_NASHOR"], "o Barão"))
            if self.alive("DRAGON", t + 15) and gap(f["p"], DRAGON) < 7000:
                spot.append((GOLD["DRAGON"], "o Dragão"))
            if self.alive("RIFTHERALD", t + 15) and gap(f["p"], BARON) < 6500:
                spot.append((GOLD["RIFTHERALD"], "o Arauto"))
            if self.alive("HORDE", t + 15) and gap(f["p"], BARON) < 6500:
                spot.append((3 * GOLD["HORDE"], "as Vastilarvas"))
            lane = self.tower_near(f["p"], t)
            if t > 600 and lane:
                spot.append((GOLD["torre"], f"a torre {'da ' if lane == 'BOTTOM' else 'do '}{LANE_PT[lane]}"))
            if spot:
                l.append((max(w for w, _ in spot), f, [n for _, n in sorted(spot, reverse=True)][:2], len(up), len(down)))
        if not l:
            return
        inside = [x for x in l if self.pid in x[1]["ours"] and not self.tr.dead(self.pid, x[1]["b"] + 5)]
        mine = len(inside) * 2 >= len(l)
        say = [f"{clock(f['b'])}, {f['for']} abates a {f['against']}, com {join(n)} ali" for _, f, n, _, _ in l]
        self.add(self.pid, "converter", Due(sum(x[0] for x in l) * .6), "Luta ganha que não virou nada" if len(l) == 1 else f"{len(l)} lutas ganhas que não viraram nada",
                 f"O time venceu e cada um foi para um lado: {few(say, 4)}. Nos 85 segundos seguintes não caiu torre nem objetivo. Abate é tempo comprado: se ninguém gasta, ele vence.",
                 self.advice("converter", self.pid), [f["b"] for _, f, *_ in l], True, team=not mine)

    def free_towers(self):
        """Torre que caiu sem defesa e sem troca."""
        l = []
        for b in self.builds:
            if b["owner"] != self.mine or b["what"] != "torre" or b["t"] < 300:
                continue
            near = [i for i in self.us if self.tr.state(i, b["t"] - 8, b["p"]) in ("perto", "talvez")]
            if near or self.haul(self.mine, b["t"] - 60, b["t"] + 60) or sum(k["team"] == self.mine for k in self.kills if abs(k["t"] - b["t"]) < 40) >= 2:
                continue
            dead = [i for i in self.us if self.tr.dead(i, b["t"] - 8)]
            if len(dead) < 3:
                l.append((b, dead))
        if len(l) >= 2:
            say = [f"{LANE_PT[b['lane']]} aos {clock(b['t'])}" for b, _ in l]
            self.add(self.pid, "torre_gratis", Due(GOLD["torre"] * .6 * len(l)), f"{len(l)} torres caíram sem defesa e sem troca",
                     f"Ninguém do time por perto e nada em troca do outro lado do mapa: {few(say, 5)}. Torre pode cair, de graça não.",
                     "Não dá para defender? Então alguém do outro lado tem que estar batendo em uma torre, em um objetivo ou nos acampamentos deles naquele mesmo minuto.", [b["t"] for b, _ in l], True, team=True)

    def jungle(self):
        """A selva dos dois times: rotas esquecidas, resposta do outro lado e ritmo."""
        j, e = self.at_seat.get((self.mine, "JUNGLE")), self.at_seat.get((300 - self.mine, "JUNGLE"))
        if not j or not e:
            return
        until = min(900, self.dur)
        def visits(i):
            out = defaultdict(list)
            for k in self.takes(i, 120, until):
                ln = min(LANE_PT, key=lambda n: lane_distance(k["p"], n))
                if lane_distance(k["p"], ln) < 2300 and (not out[ln] or k["t"] - out[ln][-1] > 40):
                    out[ln].append(k["t"])
            for t, p in self._path(i, 120, until):
                ln = lane_at(p)
                if ln and all(abs(t - x) > 50 for x in out[ln]):
                    out[ln].append(t)
            return out
        a, b = visits(j), visits(e)
        for ln in LANE_PT:
            hurt = [k for k in self.takes(e, 120, until) if k["team"] != self.mine and lane_distance(k["p"], ln) < 2300 and min(LANE_PT, key=lambda n: lane_distance(k["p"], n)) == ln]
            if not a[ln] and len(b[ln]) >= 2 and hurt:
                self.add(j, "esquecida", Due(HELPED * .6 * len(hurt)), f"{'Rota inferior esquecida' if ln == 'BOTTOM' else 'Topo esquecido' if ln == 'TOP' else 'Meio esquecido'}",
                         f"Até os {clock(until)}, {self.subj(j, False)} não passou {'pela rota inferior' if ln == 'BOTTOM' else 'pelo ' + LANE_PT[ln]}, e {self.their(e)} esteve lá {times(len(b[ln]))}, com {len(hurt)} {'abate' if len(hurt) == 1 else 'abates'} ({few([clock(k['t']) for k in hurt])}).",
                         self.advice("esquecida", j), [k["t"] for k in hurt])
        plays, dry = [], []
        for x in sorted([k for k in self.takes(e, 150, min(1200, self.dur)) if k["team"] != self.mine] + [o for o in self.epics if o["team"] != self.mine and e in o["who"] and o["t"] < 1200], key=lambda x: x["t"]):
            if plays and x["t"] - plays[-1]["t"] < 50:
                continue
            if self.tr.state(j, x["t"] - .5, x["p"], x["who"]) != "longe":
                continue
            plays.append(x)
            t = x["t"]
            farm = cs_of(self.stat(j, t + 75)) - cs_of(self.stat(j, max(0, t - 30)))
            if not self.haul(self.mine, t - 45, t + 80, j) and not [k for k in self.takes(j, t - 45, t + 80) if k["team"] == self.mine] and farm < 8:
                dry.append(x)
        if len(plays) >= 3:
            if len(dry) >= 2 and len(dry) / len(plays) >= .45:
                self.add(j, "sem_resposta", Due(sum(HELPED if "v" in x else worth(x["kind"]) for x in dry) * .5), "O caçador deles jogava, e não vinha resposta",
                         f"Em {len(dry)} das {len(plays)} jogadas dele até os 20 minutos, {self.subj(j, False)} estava do outro lado do mapa e não tirou nada em troca: nem abate, nem objetivo, nem dois acampamentos. Foi aos {join([clock(x['t']) for x in dry[:5]])}.",
                         self.advice("sem_resposta", j), [x["t"] for x in dry])
            elif len(plays) - len(dry) >= 3:
                self.good[j].append(f"Respondeu do outro lado do mapa em {len(plays) - len(dry)} das {len(plays)} jogadas do caçador deles.")
        t = min(840, self.dur)
        gapf = self.stat(j, t)["jungleMinionsKilled"] - self.stat(e, t)["jungleMinionsKilled"]
        if gapf <= -14:
            self.add(j, "selva_lenta", Due(-gapf * CS), f"{-gapf} de farm atrás na selva aos {clock(t)}",
                     f"{self.subj(j)} tinha {self.stat(j, t)['jungleMinionsKilled']} e {self.their(e)} tinha {self.stat(e, t)['jungleMinionsKilled']}. Cada acampamento vale 4, então foram uns {round(-gapf / 4)} acampamentos a menos.", self.advice("selva_lenta", j), [t])
        elif gapf >= 14:
            self.good[j].append(f"Ganhou a selva no ritmo: {gapf} de farm a mais aos {clock(t)}.")
        stolen = self.ps[e].get("neutralMinionsKilledEnemyJungle", 0)
        if stolen >= 20:
            self.add(j, "invadido", Due(stolen * CS), f"Selva invadida: {stolen} de farm levados", f"{self.their(e)[0].upper() + self.their(e)[1:]} levou {stolen} de farm de dentro da sua selva na partida.",
                     "Coloque visão na entrada por onde ele entrou da última vez e, se ele apareceu do outro lado, limpe a metade que ele quer antes." if j == self.pid else
                     "Se a sua rota está empurrada, dê uma olhada na selva do seu time: visão ali vale mais do que na rota.", [])
        lost = [o for o in self.objs if not o["ours"] and o["state"][j] in ("la", "perto") and e in o["who"] and o["worth"] >= 1.2]
        if len(lost) >= 2:
            self.add(j, "golpear", Due(.4 * sum(o["gold"] for o in lost)), f"Estava lá e o objetivo foi deles {times(len(lost))}", f"{self.subj(j)} estava vivo e por perto, e quem levou foi {self.their(e)}: {few([o['short'] + ' aos ' + clock(o['t']) for o in lost])}.",
                     "Com os dois caçadores vivos, o objetivo é cara ou coroa. Tire o caçador deles da jogada primeiro: force a luta antes de o monstro ficar com pouca vida.", [o["t"] for o in lost])

    def lanes(self):
        """Como cada rota saiu da fase de rotas, e por quê."""
        t = 840
        if self.dur < t + 60:
            return
        for i in self.us:
            r, role = self.rival[i], self.role[i]
            if not r or role == "JUNGLE":
                continue
            a, b = self.stat(i, t), self.stat(r, t)
            gold, farm = a["totalGold"] - b["totalGold"], cs_of(a) - cs_of(b)
            deaths = [k for k in self.kills if k["v"] == i and k["t"] < t]
            jg = self.at_seat.get((300 - self.mine, "JUNGLE"))
            ganks = [k for k in deaths if jg in k["who"]]
            if gold <= -850:
                why = [f"{farm:+d} de farm".replace("-", "−")] if role != "UTILITY" and farm <= -8 else []
                if deaths:
                    why.append(f"{len(deaths)} {'morte' if len(deaths) == 1 else 'mortes'}" + (f", {'uma' if len(ganks) == 1 else len(ganks)} com o caçador deles junto" if ganks else ""))
                if i == self.pid and not why:
                    continue
                self.add(i, "rota", Due(-gold, inside=[k["t"] for k in deaths]), f"Rota perdida por {mil(-gold)} de ouro",
                         f"Aos 14 minutos, {self.subj(i, False)} estava {mil(-gold)} de ouro atrás de {self.champ(r)}" + (f": {join(why)}." if why else "."), self.advice("rota", i), [k["t"] for k in deaths])
            elif gold >= 700:
                self.good[i].append(f"Ganhou a rota: {mil(gold)} de ouro na frente de {self.champ(r)} aos 14 minutos.")

    def first_down(self):
        """Quem costuma ser o primeiro do time a cair nas lutas."""
        big = [f for f in self.fights if len(f["ours"]) >= 3 and len(f["theirs"]) >= 3 and f["against"]]
        first = Counter(next(k["v"] for k in f["kills"] if k["team"] != self.mine) for f in big)
        for i, n in first.items():
            if i in self.us and n >= 3 and n / len(big) >= .38:
                carry = self.role[i] in ("BOTTOM", "MIDDLE")
                mine = [f for f in big if next(k["v"] for k in f["kills"] if k["team"] != self.mine) == i]
                lost = sum(f["against"] > f["for"] for f in mine)
                self.add(i, "primeiro", Due(dies=[next(k["t"] for k in f["kills"] if k["v"] == i) for f in mine], rate=.35 if carry else .2), "Primeiro a cair nas lutas",
                         f"{self.subj(i)} foi o primeiro do time a morrer em {n} das {len(big)} lutas grandes, e o time perdeu {lost} delas. {'É de quem mais se espera dano, e morto não causa dano.' if carry else 'Se era para puxar a luta, o time tinha que estar colado; se não era, foi cedo demais.'}",
                         self.advice("primeiro", i), [f["a"] for f in mine])

    def one_by_one(self):
        """O time entrando um de cada vez."""
        l = []
        for f in self.fights:
            ds = [k["t"] for k in f["kills"] if k["team"] != self.mine]
            if len(ds) >= 3 and f["for"] <= 1 and ds[-1] - ds[0] >= 15 and (ds[-1] - ds[0]) / (len(ds) - 1) >= 6:
                l.append(f)
        if l:
            self.add(self.pid, "picado", Due(.4 * sum(self.lost(f) for f in l)), f"Entraram um de cada vez {'em uma luta' if len(l) == 1 else f'em {len(l)} lutas'}",
                     f"O time caiu em conta-gotas, sem levar quase ninguém junto: {few([clock(f['a']) + ', ' + str(f['against']) + ' mortes em ' + str(round(f['b'] - f['a'])) + ' segundos' for f in l])}. Depois da segunda morte, a luta já acabou.",
                     "Caíram dois e eles estão inteiros? Vire as costas e limpe a onda. Perder a luta custa menos do que perder a luta e a torre.", [f["a"] for f in l], True, team=True)

    def aram(self):
        """O time inteiro parado no meio sem ganhar nada, com as laterais livres para eles."""
        run, bad = [], []
        for f in self.frames[15:]:
            t = f["timestamp"] / 1000
            mid = [i for i in self.us if not self.tr.dead(i, t) and lane_at(self.tr.at(i, t)) == "MIDDLE"]
            quiet = not self.haul(self.mine, t - 45, t + 60) and not [k for k in self.kills if abs(k["t"] - t) < 45]
            if len(mid) >= 4 and quiet:
                run.append(t)
            else:
                bad += [run] if len(run) >= 2 else []
                run = []
        bad += [run] if len(run) >= 2 else []
        n = sum(len(r) for r in bad)
        if n >= 3:
            self.add(self.pid, "aram", Due(WAVE * n), f"{n} minutos com o time parado no meio", f"Quatro ou mais juntos na rota do meio, sem luta, torre nem objetivo: {few([clock(r[0]) + ' a ' + clock(r[-1]) for r in bad])}. Enquanto isso, as ondas das laterais eram de graça para eles.",
                     "Dois seguram o meio, um em cada lateral, e todo mundo junto só um minuto antes do objetivo.", [r[0] for r in bad], True, team=True)

    def idle(self):
        """Minutos inteiros sem render nada, comparados com os do rival."""
        def lazy(i):
            out = []
            for a, b in zip(self.frames[3:], self.frames[4:]):
                t0, t1 = a["timestamp"] / 1000, b["timestamp"] / 1000
                lost = sum(max(0, min(t1, y) - max(t0, x)) for x, y in self.tr.deaths[i])
                got = b["participantFrames"][str(i)]["totalGold"] - a["participantFrames"][str(i)]["totalGold"]
                if lost < 8 and got < PASSIVE + 65 and t1 - t0 > 50:
                    out.append(t0)
            return out
        for i in self.us:
            if self.role[i] == "UTILITY" or not self.rival[i]:
                continue
            a, b = lazy(i), lazy(self.rival[i])
            if len(a) >= 3 and len(a) - len(b) >= 2:
                self.add(i, "parado", Due(WAVE * (len(a) - len(b))), f"{len(a)} minutos sem render nada", f"{self.subj(i)} passou {len(a)} minutos inteiros vivo e quase sem ganhar ouro ({few([clock(t) for t in a], 6)}). {'O seu rival' if i == self.pid else 'O rival dele'} teve {len(b)}. Cada um desses minutos era uma onda ou dois acampamentos.",
                         self.advice("parado", i), a)

    def caught(self):
        """Colegas pegos sozinhos depois da fase de rotas. As suas mortes já são lidas uma a uma."""
        for i in self.us:
            if i == self.pid:
                continue
            l = [k for k in self.kills if k["v"] == i and k["t"] > LANES_END and len(k["who"]) >= 1 and not [x for x in self.us if x != i and self.tr.state(x, k["t"] - .5, k["p"], set()) in ("perto", "talvez")]
                 and not any(k in f["kills"] and f["for"] for f in self.fights)]
            if len(l) >= 2:
                cost = [x for k in l for x in self.haul(300 - self.mine, k["t"], k["t"] + 60)]
                self.add(i, "pego_ali", Due(dies=[k["t"] for k in l], parts=("morte", "sequencia", "depois")), f"Pego sozinho {times(len(l))}", f"{self.subj(i)} morreu sem ninguém por perto: {few([clock(k['t']) + ' ' + place(k['p'], self.mine) for k in l])}."
                         + (f" Em até um minuto, eles levaram {join(sorted({n for _, n, _ in cost}))}." if cost else ""), self.advice("pego_ali", i), [k["t"] for k in l])

    def vision(self):
        """Visão contra o rival da mesma posição."""
        mins = self.dur / 60
        for i in self.us:
            r = self.rival[i]
            if not r or i == self.pid and self.role[i] != "UTILITY":
                continue
            a, b, pink = self.ps[i].get("visionScore", 0), self.ps[r].get("visionScore", 0), self.ps[i].get("visionWardsBoughtInGame", 0)
            sup = self.role[i] == "UTILITY"
            if b / mins > (1.2 if sup else .6) and a < b * (.75 if sup else .55):
                self.add(i, "visao_time", (1.9 if sup else .8) * min(1.5, b / max(a, 1) - .6), "Visão muito abaixo do rival", f"{self.subj(i)} fez {a} de visão, e {self.their(r)} fez {b}. {'Nenhuma sentinela' if not pink else 'Uma sentinela' if pink == 1 else f'{pink} sentinelas'} de controle na partida.",
                         self.advice("visao_time", i))
            elif sup and a >= b * 1.25:
                self.good[i].append(f"Dominou a visão: {a} contra {b}.")

    def closing(self):
        """Vantagem grande que ficou parada, e o momento em que a partida virou."""
        series = [(f["timestamp"] / 1000, self.lead(f["timestamp"] / 1000)) for f in self.frames]
        top = max(series, key=lambda s: s[1])
        if self.dur > 1320 and top[1] >= 4000 and not self.win:
            late = [t for t, v in series if v >= 3500 and t >= 1230 and self.alive("BARON_NASHOR", t)]
            text = f"O time chegou a {mil(top[1])} de ouro na frente, aos {clock(top[0])}, e perdeu. "
            if len(late) >= 3:
                text += f"O Barão ficou vivo por {len(late)} minutos com vocês na frente, e ninguém levou. "
            gone = next((t for t, v in series if t > top[0] and v <= top[1] * .35), self.dur)            # daqui para a frente já não havia o que fechar
            turn = min((f for f in self.fights if top[0] - 60 <= f["a"] <= gone), key=lambda f: self.swing(f["a"], f["b"]), default=None)
            drop = self.swing(turn["a"], turn["b"]) if turn else 0
            if drop < -1000:
                absent = [i for i in self.us if turn["state"][i] == "longe"]
                text += f"A vantagem começou a ir embora aos {clock(turn['a'])}, {place(turn['p'], self.mine)}: {turn['against']} mortes por {turn['for']} e {mil(-drop)} de ouro de volta para eles"
                text += f", com {join([self.subj(i, False) for i in absent])} longe da luta. " if absent else ". "
            self.add(self.pid, "fechar", min(5.5, 2.2 + (top[1] - 4000) / 2500), "Vantagem que ninguém fechou", text.strip(),
                     "Com 4 mil na frente, pare de caçar abate. Empurre as duas laterais, junte no Barão e obrigue eles a virem até você.", [top[0], *([turn["a"]] if drop < -1000 else [])], True, team=True)

    def praise(self):
        fair = [o for o in self.objs if o["ours"] or o["verdict"] in ("disputado", "perdido", "desvantagem")]
        for i in self.us:
            role = self.role[i]
            due = [o for o in fair if DUTY[o["pit"], 1 if o["t"] > LANES_END else 0][role] >= .55]
            there = [o for o in due if o["state"][i] in ("la", "perto")]
            if len(due) >= 4 and len(there) / len(due) >= .7:
                self.good[i].insert(0, f"Esteve em {len(there)} dos {len(due)} objetivos que {'eram com você' if i == self.pid else 'eram com ele'}.")
            if len(self.tr.deaths[i]) <= 2 and self.dur > 1300:
                self.good[i].append("Quase não morreu." if self.tr.deaths[i] else "Não morreu nenhuma vez.")

    def show(self, code):
        """Erro medido na partida inteira também merece exemplo: os momentos que melhor mostram farm fraco, falta de visão, ausência e dano sem resposta."""
        i, dies = self.pid, [k for k in self.kills if k["v"] == self.pid]
        if code in ("farm", "cslate"):
            slow = []
            for a, b in zip(self.frames, self.frames[1:]):
                t, u = a["timestamp"] / 1000, b["timestamp"] / 1000
                if t < (840 if code == "cslate" else 170) or u - t < 50 or any(x < u and y > t for x, y in self.tr.deaths[i]) or self.takes(i, t, u):
                    continue
                slow.append((cs_of(b["participantFrames"][str(i)]) - cs_of(a["participantFrames"][str(i)]), t))
            return sorted(t for _, t in sorted(slow)[:3])
        if code == "kp":
            away = [f for f in self.fights if i not in f["in"] and f["a"] > 420 and len(f["in"]) >= 4 and f["state"][i] in ("longe", "talvez")]
            return sorted(f["a"] for f in sorted(away, key=lambda f: -abs(self.swing(f["a"], f["b"])))[:4])
        if code == "visao":
            dies = [k for k in dies if not [x for x in self.us if x != i and self.tr.state(x, k["t"] - .5, k["p"]) in ("la", "perto")]]
        return [k["t"] for k in dies[:4]] if code in ("visao", "defesa") else []

    def clip(self, code, m, i):
        """O trecho que mostra esse momento: [começo, fim, aproxima?, x, y]. O lugar é o do lance registrado mais perto, ou o da pessoa."""
        before, after = SPAN.get(code, (14, 6))
        t = m + AIM.get(code, 0)
        near = [e for e in self.kills + self.epics + self.builds if abs(e["t"] - t) < 9]
        e = min(near, key=lambda e: (i not in e["who"] and e.get("v") != i, abs(e["t"] - t)), default=None)
        p = e["p"] if e and (i in e["who"] or e.get("v") == i or code in WIDE) else self.tr.at(i, t)
        end = min(max(self.dur, m + 1), m + after)                     # lance no último segundo ainda precisa de um trecho para mostrar
        return [round(max(0, min(m - before, end - 6))), round(end), int(code not in WIDE), round(p[0]), round(p[1])]

    # --- a história e o quadro dos objetivos ------------------------------------------------
    def story(self):
        """A partida contada em poucos parágrafos, do jeito que um analista contaria."""
        out = []
        if self.dur > 900:
            lead, l = self.lead(840), []
            for name, seats in (("o topo", ("TOP",)), ("a selva", ("JUNGLE",)), ("o meio", ("MIDDLE",)), ("a rota inferior", ("BOTTOM", "UTILITY"))):
                ids = [self.at_seat.get((self.mine, x)) for x in seats]
                l.append((sum(self.stat(i, 840)["totalGold"] - self.stat(self.rival[i], 840)["totalGold"] for i in ids if i and self.rival[i]), name, ids))
            best, worst = max(l), min(l)
            text = f"O time saiu da fase de rotas {mil(abs(lead))} de ouro {'na frente' if lead > 0 else 'atrás'}" if abs(lead) >= 900 else "A fase de rotas terminou equilibrada"
            up = lambda n: {"o": "pelo", "a": "pela"}[n[0]] + n[1:]
            if best[0] >= 700:
                text += f", {'puxado' if lead >= 900 else 'segurado' if lead <= -900 else 'com a melhor parte vindo'} {up(best[1]) if abs(lead) >= 900 else {'o': 'do', 'a': 'da'}[best[1][0]] + best[1][1:]} ({mil(best[0])} a mais)"
            text += ". "
            if worst[0] <= -700:
                text += f"Quem mais ficou para trás foi {worst[1]}, com {mil(-worst[0])} a menos. "
            mine = next(x for x in l if self.pid in x[2])
            if mine[1] not in (best[1] if best[0] >= 700 else "", worst[1] if worst[0] <= -700 else ""):
                text += f"{'A sua selva' if mine[1] == 'a selva' else 'A sua rota'} {'ficou no zero a zero' if abs(mine[0]) < 250 else 'ficou ' + mil(abs(mine[0])) + (' na frente' if mine[0] > 0 else ' atrás')}."
            out.append({"key": "rotas", "title": "Fase de rotas", "text": text.strip(), "t": 840, "lvl": 2})
        score = []
        for kind, one, many in (("DRAGON", "Dragão", "Dragões"), ("HORDE", "Vastilarvas", "Vastilarvas"), ("RIFTHERALD", "Arauto", "Arautos"), ("BARON_NASHOR", "Barão", "Barões"), ("ELDER", "Dragão Ancião", "Dragões Anciões"), ("ATAKHAN", "Atakhan", "Atakhan")):
            a, b = (sum(o["split"][self.mine if ours else 300 - self.mine] for o in self.epics if o["kind"] == kind) if kind == "HORDE" else sum(o["kind"] == kind and (o["team"] == self.mine) == ours for o in self.epics) for ours in (True, False))
            if a or b:
                score.append(f"{one if a + b == 1 else many} {a} a {b}")
        lost = [o for o in self.objs if not o["ours"]]
        if score:
            text = ", ".join(score) + ". "
            kinds = Counter(o["verdict"] for o in lost)
            bits = [(kinds["entregue"], "sem ninguém do seu time por perto"), (kinds["desvantagem"], "com vocês em menor número"), (kinds["mortos"], "com três ou mais do seu time mortos"), (kinds["trocado"], "em troca de torre ou de outro objetivo"), (kinds["perdido"], "na disputa mesmo")]
            bits = [f"{'um' if n == 1 else n} {what}" for n, what in bits if n]
            if lost and bits:
                text += f"O único que eles levaram saiu {bits[0].split(' ', 1)[1]}." if len(lost) == 1 else f"Os {len(lost)} que eles levaram saíram {bits[0].split(' ', 1)[1]}." if len(bits) == 1 else f"Dos {len(lost)} que eles levaram: {join(bits)}."
            out.append({"key": "objetivos", "title": "Objetivos", "text": text.strip(), "t": round(lost[0]["t"]) if lost else None, "lvl": 2})
        big = [f for f in self.fights if len(f["kills"]) >= 2 and (self.swing(f["a"], f["b"]) > 0) == self.win]
        if big:
            f = max(big, key=lambda f: abs(self.swing(f["a"], f["b"])) * (1 + .35 * f["a"] / self.dur))
            s, ours, theirs = self.swing(f["a"], f["b"]), len(f["ours"]), len(f["theirs"])
            text = f"Aos {clock(f['a'])}, {place(f['p'], self.mine)}: {f['for']} a {f['against']} em abates e {mil(abs(s))} de ouro de diferença {'para vocês' if s > 0 else 'para eles'}. "
            gone = [i for i in self.us if f["state"][i] in ("longe", "morto", "voltando")]
            if not self.win and ours + len(f["maybe"]) < theirs:
                text += f"Eram {ours} contra {theirs}" + (f", sem {join([self.subj(i, False) for i in gone])}. " if gone else ". ")
            elif not self.win and f["against"]:
                v = next(k["v"] for k in f["kills"] if k["team"] != self.mine)
                text += f"Em número estava igual, e o primeiro a cair foi {self.subj(v, False) if v != self.pid else 'você'}. "
            elif self.win and ours <= theirs:
                text += f"E vocês nem eram maioria: {ours} contra {theirs}. "
            got = [n for _, n, _ in self.haul(self.mine if s > 0 else 300 - self.mine, f["a"], f["b"] + 90)]
            if got:
                text += f"Na sequência, {'vocês levaram' if s > 0 else 'eles levaram'} {join(list(dict.fromkeys(got))[:4])}."
            out.append({"key": "decisao", "title": "A luta que mais pesou", "text": text.strip(), "t": round(f["a"]), "lvl": 1})
        last = next((f for f in reversed(self.fights) if len(f["kills"]) >= 2), None)
        quit = any(p.get("gameEndedInSurrender") for p in self.ps.values())
        if last:
            text = f"Acabou aos {clock(self.dur)}{', por rendição' if quit else ''}, {round((self.dur - last['b']))} segundos depois da última luta ({clock(last['a'])}, {last['for']} a {last['against']}). " if self.dur - last["b"] < 150 else f"Acabou aos {clock(self.dur)}{', por rendição' if quit else ''}. "
            text += f"A diferença final foi de {mil(abs(self.lead(self.dur)))} de ouro {'a favor' if self.lead(self.dur) > 0 else 'contra'}."
            out.append({"key": "fim", "title": "O fim", "text": text, "t": round(last["a"]), "lvl": 3})
        return out

    def verdict(self):
        """O parecer: o que mais pesou no resultado, somando você, os colegas e o time, e o foco da próxima."""
        ranked = sorted(self.notes, key=lambda n: -n["weight"] * (1.15 if n["team"] else 1))
        mates, seen = [], set()
        for n in ranked:
            if not n["me"] and n["pid"] not in seen and n["weight"] >= 2 and len(mates) < 3:
                mates.append(n)
                seen.add(n["pid"] if not n["team"] else -len(mates))
        low = lambda s: s[0].lower() + s[1:]
        def name(n):
            return f"{low(n['title'])}" + ("" if n["team"] else f" ({SEAT[self.role[n['pid']]]}, {self.champ(n['pid'])})")
        lead = self.lead(self.dur)
        how = "Vitória" if self.win else "Derrota"
        how += " tranquila" if self.win and min(self.lead(f["timestamp"] / 1000) for f in self.frames) > -1500 and lead > 6000 else " de virada" if self.win and min(self.lead(f["timestamp"] / 1000) for f in self.frames) < -3500 else \
               " depois de estar na frente" if not self.win and max(self.lead(f["timestamp"] / 1000) for f in self.frames) > 3500 else ""
        text = f"{how} em {clock(self.dur)}. "
        if mates:
            text += (f"O que mais pesou {'contra' if self.win else ''}".strip() + f" no time: {'; '.join(name(n) for n in mates)}. ") if len(mates) > 1 else f"No time, o que mais pesou foi {name(mates[0])}. "
        elif self.win:
            text += "O time não deixou nenhum buraco grande. "
        return text.strip()

    def line(self, o):
        """Uma frase para cada objetivo: o que aconteceu e quem faltou."""
        a, b = len(o["ours_near"]), len(o["theirs_near"])
        gone = [i for i in self.us if o["state"][i] == "longe"]
        dead = [i for i in self.us if o["state"][i] in ("morto", "voltando")]
        who = lambda l: join(["você" if i == self.pid else SEAT[self.role[i]] for i in l])
        trade, coming = join(list(dict.fromkeys(n for _, n, _ in o["trade"]))[:3]), f" {who(o['maybe'])[0].upper() + who(o['maybe'])[1:]} podia{'m' if len(o['maybe']) > 1 else ''} estar a caminho." if o["maybe"] else ""
        cheap = f" Em troca, só {trade}." if trade else ""
        if o["verdict"] == "roubado":
            return f"Roubado: eles estavam em {b}, e o golpe final foi {'seu' if o['k'] == self.pid else 'do seu ' + SEAT[self.role[o['k']]] if o['k'] in self.role else 'de vocês'}."
        if o["ours"]:
            return (f"Com disputa, {a} contra {b}." if o["verdict"] == "disputado" and b else "Sem ninguém deles por perto." if not b else f"Só {b} deles por perto.") + (f" Em troca, eles levaram {trade}." if trade else "")
        if o["verdict"] == "trocado":
            return f"Trocado: vocês levaram {trade}."
        if o["verdict"] == "mortos":
            return f"{len(dead)} do seu time fora do jogo: {who(dead)}.{cheap}"
        if o["verdict"] == "entregue":
            return f"Ninguém do seu time lá{', e só ' + ('um' if b == 1 else str(b)) + ' deles' if 0 < b <= 2 else ''}." + (coming or (f" Longe: {who(gone)}." if gone else "")) + cheap
        if o["verdict"] == "desvantagem":
            return f"{a} contra {b}." + (f" Faltou: {who(gone + dead)}." if gone or dead else "") + cheap
        return (f"Disputado, {a} contra {b}, e foi deles." if a and b else f"Eles estavam em {b}.{coming}" if b else "Vocês estavam por perto, e foi deles.") + cheap

    def battles(self):
        """Cada luta da partida: quantos eram, quem faltou e o que veio depois."""
        out = []
        for f in self.fights:
            n, a, b, s = len(f["kills"]), len(f["ours"]), len(f["theirs"]), self.swing(f["a"], f["b"])
            gone = [i for i in self.us if f["state"][i] == "longe"] if f["a"] > LANES_END or n >= 3 else []
            got = lambda team: join(list(dict.fromkeys(x for _, x, _ in self.haul(team, f["a"] - 5, f["b"] + 75)))[:3])
            us, them = got(self.mine), got(300 - self.mine)
            text = f"{max(a, 1)} contra {max(b, 1)}." if a and b and a + b > 2 else "Mano a mano." if a and b else ""
            if gone and (f["against"] > f["for"] or n >= 4):
                text += f" Longe: {join(['você' if i == self.pid else SEAT[self.role[i]] for i in gone])}."
            text += f" Depois, vocês levaram {us}." if us else ""
            text += f" {'E eles' if us else 'Depois, eles'} levaram {them}." if them else ""
            big = n >= 4 or abs(s) >= 1500
            out.append({"t": round(f["a"]), "end": round(f["b"]), "place": place(f["p"], self.mine), "for": f["for"], "against": f["against"], "swing": s, "me": self.pid in f["in"], "text": text.strip(), "lvl": 2 if big else 3 if n >= 2 else 4})
        return out

    def view(self):
        """Tudo o que a tela e a IA precisam, pronto para guardar."""
        roles, slim = [], lambda l, caps: grade([dict({k: n[k] for k in ("code", "weight", "cost", "shared", "title", "text", "drill", "moments")}, clips=[self.clip(n["code"], m, n["pid"]) for m in n["moments"]]) for n in l], caps)
        for i in self.us:
            mine = [n for n in self.notes if n["pid"] == i and not n["team"]]
            weight, plus = sum(n["weight"] for n in mine), len(self.good[i])
            r = self.rival[i]
            tag = "Segurou o time" if weight < 2.5 and plus >= 4 and (self.ps[i]["kills"] + self.ps[i]["assists"]) >= 2 * max(1, self.ps[i]["deaths"]) else "Fez a parte dele" if weight < 3.5 else "Deixou buracos" if weight < 12 else "Pesou contra"
            if i == self.pid:
                tag = tag.replace("dele", "sua").replace("Fez a parte sua", "Fez a sua parte")
            roles.append({"pid": i, "role": self.role[i], "champ": self.ps[i]["championId"], "rival": self.ps[r]["championId"] if r else None, "me": i == self.pid, "tag": tag, "weight": round(weight, 1), "good": self.good[i],
                          "notes": [] if i == self.pid else slim(mine, (1, 2, 4))})                  # as suas vão para a lista principal
        xy = lambda p: [round(p[0] / 10), round(p[1] / 10)]
        return {"verdict": self.verdict(), "roles": roles, "team": slim([n for n in self.notes if n["team"]], (1, 2, 4)), "story": self.story(), "fights": self.battles(),
                "objs": [{"t": round(o["t"]), "name": o["name"], "ours": o["ours"], "pit": o["pit"], "verdict": o["verdict"], "text": self.line(o), "us": [[i, o["state"][i]] for i in self.us], "near": len(o["theirs_near"])} for o in self.objs],
                "seats": {i: [p["championId"], self.role[i], int(i in self.us)] for i, p in self.ps.items()}, "tracks": self.tr.drawn(), "blue": self.mine == 100, "me": self.pid,
                "kills": [[round(k["t"], 1), *xy(k["p"]), k["v"], k["k"], sorted(k["who"] - {k["k"]})] for k in self.kills],
                "downs": [[round(b["t"], 1), *xy(b["p"]), int(b["owner"] == self.mine), b["what"]] for b in self.builds],
                "takes": [[round(e["t"], 1), *xy(e["p"]), e["kind"], int(e["team"] == self.mine)] for e in self.epics]}

    # --- o que fazer no lugar --------------------------------------------------------------
    def advice(self, code, i):
        """Se o achado é seu, o que treinar. Se é de um colega, o que dá para você fazer com isso, porque é só isso que está na sua mão."""
        return (OWN if i == self.pid else MATE)[code].get(self.role[i]) or (OWN if i == self.pid else MATE)[code]["*"]


OWN = {
    "pouca_pressao": {"*": "Duas idas a rota antes dos 8 minutos, de preferência na que está empurrada contra o seu time. Se não vai sair jogada, pelo menos apareça no mapa: o rival joga recuado e a rota respira."},
    "lateral_vazia": {"TOP": "Lateral se joga com destino: ou a torre cai, ou dois deles vêm até você. Passou uma onda e meia sem nenhum dos dois? Vá para o time pelo rio.", "BOTTOM": "Atirador na lateral só com a onda chegando na metade do mapa e o time segurando o meio. Pegou a onda, volte.",
                      "*": "Pegue a onda da lateral, empurre até a torre e saia. Ficar esperando a próxima deixa o seu time com um a menos."},
    "em_menor": {"TOP": "Viu que vai faltar gente? Bata na torre do outro lado. Troca é melhor do que chegar para morrer junto.", "JUNGLE": "Quem começa ou cancela é você. Com um a menos, sinalize recuar, dê o objetivo e pegue algo do outro lado.",
                 "UTILITY": "Você enxerga a luta antes de todo mundo. Conte os dois lados e use o controle para o time sair, não para começar.", "*": "Conte antes de entrar: aliados a uma tela contra inimigos no mapa. Faltou um? Limpe a onda e espere."},
    "atrasado": {"*": "Coloque um alarme na cabeça: 60 segundos antes do objetivo você já está andando, com o ouro gasto. Quem chega primeiro escolhe a luta."},
    "de_graca": {"*": "Antes de se arriscar, complete a frase: se eu morrer aqui, o time ganha o quê? Se não souber responder, não vá."},
    "ganancia": {"*": "Conseguiu o que foi buscar? Saia pelo caminho que você já viu. O próximo passo é a loja, não mais uma onda."},
    "insistiu": {"*": "Jogue pela rota que está ganhando. A que virou só precisa de visão e de alguém para segurar a onda quando ela bater na torre."},
    "um_lado": {"*": "Continue no lado forte, mas mostre a cara no outro uma vez a cada duas limpezas. Já basta para eles não poderem jogar soltos lá."},
    "escapou": {"UTILITY": "Repare no que mudou nesse trecho e jogue a próxima rota com ele em mente: quem controla a visão do arbusto controla a troca.", "*": "Volte para a base só com a onda batendo na torre deles. E depois de morrer, as próximas duas ondas são de farm, não de vingança."},
    "laterais": {"BOTTOM": "Entre um objetivo e outro, pegue a onda do meio ou a da lateral com visão. Andar atrás do time sem luta é o que faz o terceiro item atrasar.", "*": "Depois dos 14, sempre tem uma onda voltando para o seu lado. Pegue, empurre e só então vá até o time."},
    "ausente": {
        "TOP": "Quarenta segundos antes de o objetivo nascer, empurre a onda e decida: Teleporte pronto e caminho livre, você vai; senão, bata na torre enquanto eles lutam. O que não pode é ficar no meio-termo.",
        "JUNGLE": "Escolha o lado 90 segundos antes: os seus últimos acampamentos têm que ser os do lado do objetivo. Não vai dar tempo? Troque na hora por torre, acampamentos deles ou o objetivo do outro lado.",
        "MIDDLE": "Meia onda antes de o objetivo nascer, limpe rápido e ande antes do rival. O meio chega primeiro nos dois lados do mapa, e chegar depois da luta não conta.",
        "BOTTOM": "Um minuto antes: empurre, volte, gaste o ouro e chegue com item e vida cheia. Uma onda perdida custa menos do que um objetivo.",
        "UTILITY": "Saia da rota um minuto antes do atirador, coloque visão na entrada do rio e segure ali. No lado de cima, vá quando a onda de baixo estiver empurrada ou o atirador for voltar para a base."},
    "viagem": {
        "TOP": "Só saia do topo com a onda batendo na torre deles e com algo certo do outro lado: aliado com controle na mão, inimigo sem Flash ou objetivo nascendo. Sem isso, o Teleporte rende mais na volta para a rota.",
        "MIDDLE": "Empurre a onda até a torre deles antes de andar. Se em 15 segundos não apareceu jogada, volte: insistir na lateral custa uma onda inteira.",
        "BOTTOM": "Atirador sozinho andando é convite. Saia da rota com o suporte ou com o caçador, e sempre com a onda empurrada.",
        "UTILITY": "Saia quando o atirador volta para a base ou a onda está batendo na torre deles. Sair no meio da troca deixa ele em dois contra um.", "*": "Saia só com a onda empurrada e com jogada certa."},
    "preso": {
        "MIDDLE": "Toda vez que a onda bater na torre deles, olhe os dois lados por dois segundos: tem rota empurrada contra o seu time ou o seu caçador entrando? Ande. Nem precisa sair abate: o rival já tem que respeitar.",
        "UTILITY": "Duas saídas antes dos 14 minutos, no mínimo: uma pelo meio na volta da base e uma nas Vastilarvas ou no Arauto, sempre quando a onda de baixo estiver empurrada.",
        "TOP": "Você não precisa morar no rio, mas precisa estar pronto: onda empurrada e olho no lado de cima do mapa quando o seu caçador entrar."},
    "fora_luta": {
        "TOP": "Na lateral, a sua função é fazer alguém ir até você ou derrubar a torre. Se nenhum dos dois está acontecendo e o time vai lutar, comece a andar antes, não quando a luta abre.",
        "JUNGLE": "Antes de começar um acampamento depois dos 15 minutos, olhe onde o time está. Quatro juntos perto deles quer dizer que a luta é agora, e ela precisa de você.",
        "MIDDLE": "Pegou a onda da lateral? Volte para o lado do time assim que ela acabar. A segunda onda é a que faz você perder a luta.",
        "BOTTOM": "Depois da fase de rotas, o atirador só fica sozinho na lateral se os cinco deles aparecem no mapa.",
        "UTILITY": "Suporte longe da luta não existe. Depois dos 15 minutos, ande com quem mais causa dano e coloque visão com o time, não sozinho."},
    "converter": {
        "TOP": "Ganhou a luta? Diga para onde e vá na frente: a onda mais perto da torre deles é a sua.",
        "JUNGLE": "Você tem o Golpear: a chamada é sua. Acabou a luta, sinalize o objetivo na hora, antes de alguém voltar para a base.",
        "MIDDLE": "Você limpa onda rápido: empurre a mais próxima enquanto o time bate na torre ou começa o objetivo.",
        "BOTTOM": "Você é quem derruba torre e monstro mais rápido. Sobreviveu à luta, a próxima parada é a torre, não a base.",
        "UTILITY": "Sinalize o objetivo antes de a luta terminar e vá abrindo caminho com visão."},
    "esquecida": {"*": "Até os 10 minutos, mostre a cara pelo menos uma vez em cada rota. Não precisa de abate: tirar um Flash ou limpar a onda já muda a rota."},
    "sem_resposta": {"*": "Viu o caçador deles de um lado, jogue do outro na mesma hora: gank, objetivo ou os acampamentos dele. A pior escolha é atravessar o mapa atrás da jogada que já acabou."},
    "selva_lenta": {"*": "O gank não apareceu em cinco segundos? Volte para o acampamento. E planeje a próxima limpeza inteira antes de sair da base."},
    "rota": {"TOP": "Perdeu a primeira troca? Deixe a onda vir para perto da sua torre e farme ali. A rota do topo é a mais longa: quem força atrás morre de novo.",
             "MIDDLE": "Atrás na rota, o seu trabalho é limpar a onda de longe e não morrer. O meio volta para a partida com uma boa ajuda na lateral.",
             "BOTTOM": "Atrás em item, não lute em igualdade: farme perto da torre e espere o seu caçador ou o próximo item.",
             "UTILITY": "Rota de baixo perdendo? Pare de trocar dano, proteja o farm do atirador e procure jogo no meio."},
    "primeiro": {"BOTTOM": "Entre por último. Conte quais habilidades de controle deles já saíram e só então chegue para bater.", "MIDDLE": "Espere o seu tanque entrar ou eles gastarem o controle. O seu combo no segundo segundo vale mais do que no primeiro.",
                 "*": "Antes de entrar, veja quem está a menos de um segundo de você. Ninguém? Recue e puxe eles para o time."},
    "parado": {"*": "Está andando sem saber para onde? Vá até a onda ou o acampamento mais perto e decida de lá. Ficar esperando a luta aparecer é o que faz o item atrasar."},
    "visao_time": {"*": "Gaste o amuleto toda vez que ele recarregar e termine toda volta à base com uma sentinela de controle na mochila."},
}
MATE = {
    "pouca_pressao": {"*": "O que está na sua mão: jogue como se o caçador não fosse vir. Onda perto da sua torre, visão no rio e troca só quando for boa para você."},
    "lateral_vazia": {"*": "O que está na sua mão: com ele longe, o time não luta. Segure o meio, limpe a onda e espere ele puxar alguém ou voltar."},
    "atrasado": {"*": "O que está na sua mão: não abra a disputa enquanto ele não chega. Trinta segundos segurando a entrada do rio resolvem."},
    "de_graca": {"*": "O que está na sua mão: não vá atrás para vingar. A morte dele já foi; use o tempo que eles gastaram para levar alguma coisa do outro lado."},
    "ganancia": {"*": "O que está na sua mão: sinalize recuar assim que a jogada acabar. Muita gente fica só porque ninguém saiu."},
    "insistiu": {"*": "O que está na sua mão: se a sua rota está atrás, avise o caçador para não vir e segure a onda perto da torre."},
    "um_lado": {"*": "O que está na sua mão: se o seu caçador joga do outro lado, a sua rota é de sobreviver. Visão no rio e onda perto da torre."},
    "laterais": {"*": "O que está na sua mão: se ele não pega a lateral, pegue você no caminho do objetivo. Onda sem dono é ouro no chão."},
    "ausente": {"*": "O que está na sua mão: sinalize o objetivo um minuto antes e confira quem está vindo. Se falta gente, não comece: peça a troca do outro lado do mapa."},
    "abriu": {"*": "O que está na sua mão: um aliado caiu e falta um minuto para o objetivo? Não dispute no peito. Limpe as ondas, troque por torre e guarde a luta para o próximo."},
    "viagem": {"*": "O que está na sua mão: se você vir a rota dele vazia e a onda empurrada contra a torre, cubra. Uma onda salva já segura a torre até ele voltar."},
    "preso": {"MIDDLE": "O que está na sua mão: chame antes de começar a jogada, com a onda dele empurrada. Se ele não vem, jogue do lado em que você tem mais gente.", "*": "O que está na sua mão: conte com um a menos nesse lado do mapa e escolha jogadas que funcionam sem ele."},
    "fora_luta": {"*": "O que está na sua mão: antes de aceitar a luta, conte quantos aliados estão a uma tela de distância. Menos gente do que eles? Recue até ele chegar."},
    "esquecida": {"*": "O que está na sua mão: se o seu caçador não vai passar, jogue recuado com visão no rio e sinalize quando o deles aparecer."},
    "sem_resposta": {"*": "O que está na sua mão: o caçador deles apareceu longe de você? É a sua hora de pressionar. Force a jogada sem esperar o seu."},
    "selva_lenta": {"*": "O que está na sua mão: não puxe o seu caçador para luta sem futuro. Deixe ele limpar e chame só quando a jogada for certa."},
    "rota": {"*": "O que está na sua mão: não tente salvar uma rota que já virou. Jogue pela que está ganhando e avise quem perdeu para ficar na torre."},
    "primeiro": {"*": "O que está na sua mão: se ele entra cedo demais, ou você entra junto na hora, ou não entra. Chegar três segundos depois é morrer em segundo."},
    "parado": {"*": "O que está na sua mão: dê um destino com sinalização. Quem está parado costuma seguir quem sabe para onde vai."},
    "pego_ali": {"*": "O que está na sua mão: quando ele some na lateral, coloque visão no caminho ou avise quantos deles sumiram do mapa. E não vá sozinho atrás da vingança."},
    "visao_time": {"*": "O que está na sua mão: compre você as sentinelas de controle do lado do próximo objetivo. Custa 75 de ouro e resolve o que ninguém está fazendo."},
}
