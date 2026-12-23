"""Quanto cada erro custou, em ouro. É essa conta que põe um erro na frente do outro na análise.

A conta de uma morte tem três pedaços: "morte" (o que ela pagou a eles e o que a pessoa deixou de ganhar fora do jogo), "sequencia" (o extra por ter
emendado abates) e "depois" (o que eles levaram logo em seguida). Cada pedaço fica com um erro só, o que melhor explica: o mesmo ouro não é cobrado
duas vezes, e a soma dos erros é a conta da partida.

O cliente não informa quanto cada abate pagou, então o valor sai das regras do jogo. Objetivo entra pelo que paga mais uma estimativa do bônus, que o LoL não
paga em ouro. O que não dá para contar assim, como visão, fica com um peso fixo e sem valor na tela.
"""
from collections import Counter, defaultdict

from .extract import duration_s, events
from .macro import respawn

KILL = 300                       # um abate: é a unidade do peso dos achados
HELPED = 450                     # um abate com assistência
CS = 21                          # ouro de um ponto de farm, na rota ou na selva
WAVE = 135                       # ouro de uma onda
GOLD = {"DRAGON": 700, "HORDE": 100, "RIFTHERALD": 600, "BARON_NASHOR": 2000, "ATAKHAN": 1000, "ELDER": 2500,      # HORDE é por larva
        "torre": 500, "inibidor": 400, "torre do nexus": 300}            # a torre é medida: nas partidas de verdade, a diferença dos times anda uns 500 no minuto seguinte
COLD = (300, 274, 220, 176, 140, 112, 100)                       # quem morre de novo sem abate nem assistência vale cada vez menos
HOT = {3: 150, 4: 300, 5: 400, 6: 500, 7: 600}                   # e quem emenda abates vale mais, até 700
PASSIVE = 125 / 60               # ouro que cai sozinho por segundo, mesmo para quem está fora do jogo
WALK = 15                        # segundos da base até voltar a render

# Quem fica com cada pedaço quando dois erros falam da mesma morte: do mais específico para o mais geral.
OWNER = ("objetivo", "abriu", "gank", "solo", "ganancia", "insistiu", "viagem", "tilt", "inferior", "vida", "pego", "pego_ali", "primeiro", "de_graca", "recompensa")
# Erros medidos no mesmo farm: o geral só leva o que sobra dos específicos.
WITHIN = {"cslate": ("laterais", "parado"), "farm": ("cslate", "laterais", "parado"), "rota": ("cs10", "escapou"), "item": ("rota", "cs10", "escapou", "farm", "gank", "solo")}


def worth(kind, nth=0):
    """Valor de um objetivo em ouro. O terceiro Dragão já ameaça a Alma, e o quarto é ela."""
    return 2000 if kind == "DRAGON" and nth >= 4 else 900 if kind == "DRAGON" and nth == 3 else GOLD.get(kind, 500)


class Due:
    """O que um achado põe na conta: `gold` é ouro fora de morte, `dies` são os segundos das mortes, `parts` quais pedaços delas, `rate` a fração
    que cabe a ele, e `inside` as mortes que já estão dentro de `gold`."""
    def __init__(self, gold=0, dies=(), parts=("morte", "sequencia"), rate=1, inside=()):
        self.gold, self.claims, self.rate, self.inside = max(0, gold), [(round(t), p) for t in dies for p in parts], rate, [(round(t), "morte") for t in inside]


class Ledger:
    def __init__(self, match, tl):
        info = match["info"]
        self.team = {p["participantId"]: p["teamId"] for p in info["participants"]}
        self.dur = duration_s(info)
        self.frames = [f for f in tl["info"]["frames"] if f.get("participantFrames")]
        self.falls, self.taken, self.memo = defaultdict(list), [], {}
        hot, cold, drakes = Counter(), Counter(), Counter()
        for e in events(tl):
            t, k, help_ = e["timestamp"] / 1000, e.get("killerId"), [i for i in e.get("assistingParticipantIds") or [] if i in self.team]
            if e["type"] == "CHAMPION_KILL" and e.get("victimId") in self.team:
                v = e["victimId"]
                base = COLD[min(cold[v], 6)] if k in self.team or help_ else 0                       # torre e monstro não ganham ouro
                self.falls[v].append({"t": t, "back": t + respawn(self.stat(v, t).get("level", 1), t), "paid": base * (1.5 if help_ and k in self.team else 1), "hot": 0 if not base else HOT.get(hot[v], 700 if hot[v] > 7 else 0)})
                cold[v] += 1
                hot[v] = 0
                for i in [k, *help_]:
                    cold[i] = 0
                hot[k] += 1
            elif e["type"] == "BUILDING_KILL":
                kind = "inibidor" if "INHIB" in (e.get("buildingType") or "") else "torre do nexus" if "NEXUS" in (e.get("towerType") or "") else "torre"
                self.taken.append((t, kind, 300 - (e.get("teamId") or 0), GOLD[kind], 45))
            elif e["type"] == "ELITE_MONSTER_KILL":
                kind, team = "ELDER" if "ELDER" in (e.get("monsterSubType") or "") else e.get("monsterType"), e.get("killerTeamId") or self.team.get(k, 0)
                drakes[team] += kind == "DRAGON"
                self.taken.append((t, kind, team, worth(kind, drakes[team]), 60))

    def stat(self, i, t):
        f = next((f for f in reversed(self.frames) if f["timestamp"] / 1000 <= t), self.frames[0] if self.frames else {"participantFrames": {}})
        return f["participantFrames"].get(str(i)) or {}

    def income(self, i, t):
        """Ouro por segundo que a pessoa vinha fazendo nos últimos quatro minutos, sem contar o que cai sozinho."""
        a, b = max(0, t - 240), max(60, t)
        return min(9, max(0, (self.stat(i, b).get("totalGold", 0) - self.stat(i, a).get("totalGold", 0)) / (b - a) - PASSIVE))

    def death(self, i, t):
        """A conta de uma morte: {"morte", "sequencia", "depois"}, em ouro."""
        t = round(t)
        if (i, t) not in self.memo:
            f = min(self.falls[i], key=lambda f: abs(f["t"] - t), default=None)
            if not f or abs(f["t"] - t) > 2:
                return dict.fromkeys(("morte", "sequencia", "depois"), 0)
            after = 0
            for x, _, team, gold, reach in self.taken:
                if team == 300 - self.team[i] and 0 < x - f["t"] < reach:
                    down = sum(any(d["t"] <= x < d["back"] for d in self.falls[j]) for j, tm in self.team.items() if tm == self.team[i])           # a conta se divide entre quem estava fora
                    after += gold / max(1, down) * (1 if x < f["back"] + WALK else .5)
            self.memo[i, t] = {"morte": f["paid"] + self.income(i, f["t"]) * (min(f["back"] + WALK, self.dur) - f["t"]), "sequencia": f["hot"], "depois": after}
        return self.memo[i, t]

    @staticmethod
    def tell(n):
        """O preço de um achado em uma frase, para o texto que vai para a IA."""
        return "" if n.get("cost") is None else " O ouro deste erro já está na conta de outro." if n["shared"] == 2 else f" Custou uns {n['cost']} de ouro{', fora o que já está em outro erro' if n['shared'] else ''}."

    def bill(self, i, notes):
        """Fecha a conta dos achados de uma pessoa: cada um sai com `weight` (em abates), `cost` (em ouro; None quando não dá para contar) e
        `shared`: 1 se parte do ouro dele já está em outro achado, 2 se está tudo. Devolve só os que passam do limite."""
        taken, out = set(), {}
        late = lambda n: n["code"] in WITHIN or isinstance(n["due"], Due) and bool(n["due"].inside)
        for n in sorted(notes, key=lambda n: (late(n), len(WITHIN.get(n["code"], ())), OWNER.index(n["code"]) if n["code"] in OWNER else 0)):
            d = n["due"]
            if not isinstance(d, Due):
                n.update(weight=round(d, 2), cost=None, shared=0)
                continue
            free = [c for c in d.claims if c not in taken]
            again = sum(self.death(i, t)[p] for t, p in d.inside if (t, p) in taken) + sum(out.get(c, 0) for c in WITHIN.get(n["code"], ()))
            cost = max(0, d.gold - again) + d.rate * sum(self.death(i, t)[p] for t, p in free)
            asked = d.gold + d.rate * sum(self.death(i, t)[p] for t, p in d.claims)
            taken.update(d.claims, d.inside)
            out[n["code"]] = out.get(n["code"], 0) + cost
            shared = 0 if cost > asked * .85 else 1 if cost >= 100 else 2
            n.update(weight=round(cost / KILL if shared < 2 else min(1.6, .2 + .4 * len({t for t, _ in d.claims})) if asked >= 150 else 0, 2), cost=round(cost / 50) * 50 if shared < 2 else 0, shared=shared)
        return sorted((n for n in notes if n["weight"] >= .5), key=lambda n: -n["weight"])
