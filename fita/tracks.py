"""Onde cada um dos dez estava, a qualquer momento da partida.

O LoL grava a posição de todo mundo uma vez por minuto. Abate, torre e monstro dizem a posição exata de quem participou. No meio disso o caminho é
uma estimativa, e quem pergunta recebe junto o quanto dá para confiar: "longe" só vale quando nem correndo a pessoa chegaria, ou quando a estimativa
passa muito do limite.
"""
import bisect
import math

from .extract import events, frame_at, pf
from .macro import respawn

FOUNTAIN = {100: (400, 400), 200: (14340, 14390)}
DRAGON, BARON = (9866, 4414), (5007, 10471)
SPEED = 470                # unidades por segundo: mais do que quase todo mundo anda com bota e bônus
NEAR, FAR = 2600, 5200     # até aqui participa da jogada; daqui para a frente está em outro lugar do mapa
TOP = [(1000, 4500), (1200, 10500), (2300, 12600), (4300, 13800), (10300, 13900)]
LANES = {"TOP": TOP, "MIDDLE": [(4500, 4500), (10300, 10300)], "BOTTOM": [(y, x) for x, y in TOP]}
TELEPORT = 12
# quem aparece num abate do outro lado do mapa sem sair do lugar
GLOBAL = {30, 22, 81, 222, 51, 119, 16, 98, 3, 76, 421, 4, 56, 80, 101, 115, 110, 235, 266, 147, 902, 888, 518, 202, 163, 245}


def gap(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def lane_distance(p, lane):
    pts = LANES[lane]
    return min(_seg(p, a, b) for a, b in zip(pts, pts[1:]))


def home(p, team):
    return gap(p, FOUNTAIN[team]) < 4700


def lane_at(p):
    """A rota em que o ponto está, ou None se é rio, selva ou base."""
    if home(p, 100) or home(p, 200):
        return None
    best = min(LANES, key=lambda k: lane_distance(p, k))
    return best if lane_distance(p, best) < 1250 else None


def side(p):
    """"cima" é o lado do Barão, "baixo" é o do Dragão. Perto da rota do meio não é nenhum."""
    d = p[1] - p[0]
    return "cima" if d > 2200 else "baixo" if d < -2200 else None


def place(p, team):
    """O lugar por extenso, do ponto de vista do time: "na selva inimiga de cima"."""
    if home(p, team):
        return "na sua base"
    if home(p, 300 - team):
        return "na base inimiga"
    lane = lane_at(p)
    if lane:
        return {"TOP": "na rota do topo", "MIDDLE": "na rota do meio", "BOTTOM": "na rota inferior"}[lane]
    where, river = side(p), abs(p[0] + p[1] - 14850)
    part = f" de {where}" if where else ""
    if river < 1900:
        return f"no rio{part}"
    mine = (p[0] + p[1] < 14850) == (team == 100)
    return f"na {'sua selva' if mine else 'selva inimiga'}{part}"


class Tracks:
    def __init__(self, match, tl):
        self.ps = {p["participantId"]: p for p in match["info"]["participants"]}
        self.team = {i: p["teamId"] for i, p in self.ps.items()}
        self.frames = [f for f in tl["info"]["frames"] if f.get("participantFrames")]
        self.end = self.frames[-1]["timestamp"] / 1000
        self.points, self.deaths = {i: [] for i in self.ps}, {i: [] for i in self.ps}
        for f in self.frames:
            for i in self.ps:
                q = pf(f, i).get("position")
                if q:
                    self.points[i].append((f["timestamp"] / 1000, q["x"], q["y"], 0))
        self.steps = {i: list(l) for i, l in self.points.items()}            # só os quadros, um por minuto
        evs = list(events(tl))
        for e in evs:
            if e["type"] == "CHAMPION_KILL" and e.get("position"):
                self._death(tl, e)
        for e in evs:
            if e.get("position") and e["type"] in ("CHAMPION_KILL", "BUILDING_KILL", "ELITE_MONSTER_KILL"):
                self._credit(e)
        for l in self.points.values():
            l.sort(key=lambda a: a[0])
        self.times = {i: [a[0] for a in l] for i, l in self.points.items()}

    def _death(self, tl, e):
        i, t, p = e["victimId"], e["timestamp"] / 1000, (e["position"]["x"], e["position"]["y"])
        back = t + respawn(pf(frame_at(tl, e["timestamp"]), i)["level"], t)
        for s, x, y, _ in self.steps[i]:                 # o quadro mostra a pessoa andando antes do previsto: já tinha voltado
            if t < s < back and gap((x, y), p) > 120:
                back = max(t + 1, s - gap((x, y), FOUNTAIN[self.team[i]]) / SPEED)
                break
        self.deaths[i].append((t, back))
        self.points[i] += [(t, *p, 0), (back, *FOUNTAIN[self.team[i]], 0)]

    def _credit(self, e):
        """Quem matou ou ajudou estava por ali, a não ser que tenha feito isso de longe."""
        t, p = e["timestamp"] / 1000, (e["position"]["x"], e["position"]["y"])
        for i in {e.get("killerId"), *(e.get("assistingParticipantIds") or [])}:
            if i in self.ps and not self.dead(i, t):
                near = min(self.steps[i], key=lambda a: abs(a[0] - t))
                jump = gap(near[1:3], p) - SPEED * abs(near[0] - t)
                if jump > 1500 and self.ps[i]["championId"] in GLOBAL:
                    continue
                self.points[i].append((t, *p, 900))

    def dead(self, i, t):
        return any(a <= t < b for a, b in self.deaths[i])

    def _around(self, i, t):
        l, n = self.points[i], bisect.bisect_right(self.times[i], t)
        return l[max(0, n - 1)], l[min(n, len(l) - 1)]

    def at(self, i, t):
        """A melhor estimativa da posição."""
        a, b = self._around(i, t)
        w = 0 if b[0] <= a[0] else max(0, min(1, (t - a[0]) / (b[0] - a[0])))
        return a[1] + (b[1] - a[1]) * w, a[2] + (b[2] - a[2]) * w

    def least(self, i, t, p):
        """A menor distância possível até `p` nesse instante, correndo o tempo todo."""
        a, b = self._around(i, t)
        return max(0, gap(a[1:3], p) - a[3] - SPEED * abs(t - a[0]), gap(b[1:3], p) - b[3] - SPEED * abs(b[0] - t))

    def state(self, i, t, p, who=()):
        """"la" (participou), "perto", "talvez", "longe", "morto" ou "voltando" (acabou de renascer: não dava tempo de estar lá)."""
        if i in who:
            return "la"
        if self.dead(i, t):
            return "morto"
        if any(b <= t < b + 25 for _, b in self.deaths[i]):
            return "voltando"
        far = gap(self.at(i, t), p)
        if self.least(i, t, p) > NEAR or far > FAR:
            return "longe"
        return "perto" if far < NEAR else "talvez"

    def sure(self, i, t, p):
        return self.least(i, t, p) > NEAR

    def drawn(self):
        """O que o minimapa da tela precisa: {jogador: {"p": [[segundo, x, y]...], "d": [[morreu, voltou]...]}}."""
        return {i: {"p": [[round(t), round(x / 10), round(y / 10)] for t, x, y, _ in l], "d": [[round(a), round(b)] for a, b in self.deaths[i]]} for i, l in self.points.items()}
