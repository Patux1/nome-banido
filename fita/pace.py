"""Seu ritmo: o seu farm, ouro, participação e visão de agora, do lado da média do seu elo nesta mesma altura da partida.

A média é a dos outros jogadores da sua rota nas partidas que o app já leu, que o LoL juntou pelo nível. Farm e ouro estão guardados em pedaços de sete minutos, então dá para
saber quanto a média tinha neste minuto. A visão o LoL só conta no fim: comparando partidas de tamanhos diferentes, sai como ela cresce com o tempo. São médias de partidas que
já acabaram, e nada daqui olha para o inimigo.
"""
import math
from collections import defaultdict

from .macro import FARM

SPANS = (("1", 7), ("2", 7), ("3", 7), ("4", 7), ("5", 999))          # os pedaços da partida, como em sevens.py, e quantos minutos cada um dura
FEW, SOME, SOON = 12, 5, 180                                          # quantos jogadores a média precisa ter, quantos cada pedaço, e a partir de que segundo já dá para comparar
GROW = 1.5                                                            # a visão cresce com o tempo elevado a isto. É o que saiu de 441 jogadores, e vale até haver partidas para medir
KILLS = 3                                                             # com menos abates que isso no time, participação ainda não quer dizer nada


def mean(l):
    return sum(l) / len(l)


class Pace:
    def __init__(self, svc):
        self.svc, self._from, self._by = svc, None, {}

    def norm(self, role):
        """O que a média da rota faz, ou None sem partidas que cheguem."""
        d = self.svc.engine.data()
        if d is not self._from:
            self._from, self._by = d, {}
        if role not in self._by:
            self._by[role] = self.learn(d["rows"], role)
        return self._by[role]

    def learn(self, rows, role):
        them = [r for r in rows if not r["me"] and r["role"] == role and r["data"].get("q")]
        if len(them) < FEW:
            return None
        out = {"n": len(them), "kp": 100 * mean([r["data"]["m"]["kp"] for r in them])}
        for k in ("cs", "gpm"):
            rate, last = [], None
            for tag, _ in SPANS:
                got = [r["data"]["q"][f"{tag}_{k}"] for r in them if f"{tag}_{k}" in r["data"]["q"]]
                last = mean(got) if len(got) >= SOME else last          # quase ninguém chega aos 28 minutos: vale o ritmo do pedaço anterior
                rate.append(last)
            out[k] = rate if rate[0] is not None else None
        long = {r["match_id"]: r["duration"] for r in self.svc.db.all("SELECT match_id, duration FROM mine")}
        logs = defaultdict(list)
        for r in rows:
            mins, seen = (long.get(r["match_id"]) or 0) / 60, r["data"]["m"].get("vspm") or 0
            if not r["me"] and mins > 5 and seen > 0:
                logs[r["role"]].append((math.log(mins), math.log(seen * mins)))
        up = down = 0
        for l in logs.values():
            a, b = mean([x for x, _ in l]), mean([y for _, y in l])
            up, down = up + sum((x - a) * (y - b) for x, y in l), down + sum((x - a) ** 2 for x, _ in l)
        grow = max(1., min(2., up / down)) if sum(map(len, logs.values())) >= 60 and down > 1 else GROW
        l = logs[role]
        out["vis"] = (math.exp(mean([y for _, y in l]) - grow * mean([x for x, _ in l])), grow) if len(l) >= FEW else None
        return out

    @staticmethod
    def by_now(rate, mins):
        """Quanto a média já tinha neste minuto, somando os pedaços."""
        tot, at = 0, 0
        for r, (_, long) in zip(rate, SPANS):
            step = min(long, mins - at)
            if step <= 0:
                break
            tot, at = tot + r * step, at + step
        return tot

    def view(self, role, t, cs, gold, scores, kills):
        """[[nome, o seu número, o da média ou None, casas, em %]]. None cedo demais ou fora do Rift."""
        if not role or t < SOON:
            return None
        n, mins, s = self.norm(role) or {}, t / 60, scores or {}
        took, seen = (s.get("kills") or 0) + (s.get("assists") or 0), s.get("wardScore")
        out = []
        if role in FARM:
            out.append(["Farm por minuto", cs / mins, n.get("cs") and self.by_now(n["cs"], mins) / mins, 1, False])
        if gold:
            out.append(["Ouro por minuto", gold / mins, n.get("gpm") and self.by_now(n["gpm"], mins) / mins, 0, False])
        if kills >= KILLS:
            out.append(["Participação", 100 * min(1, took / kills), n.get("kp"), 0, True])
        if isinstance(seen, (int, float)):
            out.append(["Visão por minuto", seen / mins, n.get("vis") and n["vis"][0] * mins ** (n["vis"][1] - 1), 1, False])
        return [[name, round(me, d), None if elo is None else round(elo, d), d, pct] for name, me, elo, d, pct in out] or None
