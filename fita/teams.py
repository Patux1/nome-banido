"""Os dois times lado a lado: de que tipo é o dano de cada um e como as duplas se entendem.

Ninguém publica quanto cada campeão causa de físico, mágico e verdadeiro, mas o LoL informa isso no fim de cada partida, para os dez jogadores.
Então a conta sai das partidas que o app já leu: a média do que cada campeão causou nelas. Quem ainda não apareceu, ou apareceu pouco, parte do
palpite pelo kit e pelos itens que ele costuma fazer. Conferido em 88 times de partidas de verdade, o erro médio foi de uns 5 pontos.
"""
from collections import defaultdict

from . import kits
from .extract import ROLES
from .lab import PAIRS, sig

# o que um campeão de dano físico e um de dano mágico causam na média: (físico, mágico, verdadeiro). O resto vem de runa, item e feitiço
PHYS, MAGIC = (.85, .09, .06), (.12, .82, .06)
# que parte do dano do time costuma sair de cada classe. No suporte, só o mago passa de um décimo
LOAD = {"Assassin": .22, "Fighter": .215, "Mage": .25, "Marksman": .215, "Tank": .19, "Support": .1}
ENOUGH = 100                     # jogos que uma dupla precisa ter no OP.GG para valer alguma coisa
LEVELS = ((1.2, "Forte"), (.4, "Boa"), (-.4, "Normal"), (-99, "Fraca"))       # em pontos de vitória


def whole(parts):
    """Porcentagens inteiras que somam 100."""
    tot = sum(parts)
    if not tot:
        return [0] * len(parts)
    raw = [100 * x / tot for x in parts]
    out = [int(x) for x in raw]
    for i in sorted(range(len(raw)), key=lambda i: out[i] - raw[i])[:100 - sum(out)]:
        out[i] += 1
    return out


class Teams:
    def __init__(self, svc):
        self.svc, self._from, self._seen = svc, None, {}

    def seen(self):
        """{campeão: [(físico, mágico, verdadeiro, parte do dano do time)]}, uma entrada por partida lida."""
        d = self.svc.engine.data()
        if d is not self._from:
            by = defaultdict(list)
            for r in d["rows"]:
                hit = r["data"].get("hit") or ()
                if sum(hit):
                    by[r["champ"]].append((*(x / sum(hit) for x in hit), r["data"]["m"]["dshare"]))
            self._seen, self._from = by, d
        return self._seen

    def guess(self, c, role=None, live=None):
        """O palpite de um campeão, no mesmo formato: pelo kit e, em quem faz os dois tipos, pelos itens."""
        light = bool(live) or self.svc.st.champs[c]["ap"] != .5       # só em quem faz os dois tipos vale a pena perguntar ao OP.GG que itens ele costuma fechar
        try:
            f = self.svc.foes.read(c, role, 3, live, light=light)
        except RuntimeError:                                          # sem internet agora: vale o item médio da classe
            f = self.svc.foes.read(c, role, 3, live, light=True)
        ap = f.magic / ((f.magic + f.phys) or 1)
        true = max(PHYS[2], .8 * f.true)
        a, b = (PHYS[i] + (MAGIC[i] - PHYS[i]) * ap for i in (0, 1))
        load = .1 if role == "UTILITY" and f.cls != "Mage" else LOAD.get(f.cls, .2) * (.75 if role == "UTILITY" else 1)
        return a / (a + b) * (1 - true), b / (a + b) * (1 - true), true, load

    def mix(self, team, live=None):
        """De que tipo é o dano de um time: {"mix": [físico, mágico, verdadeiro], "n": campeões, "games": partidas por trás, "who": quem puxa cada tipo}.
        `team` é [(campeão, rota)]. `live`, com a partida rolando, é {campeão: {"items", "level", "gold"}}: quem está na frente em itens pesa mais."""
        team, live, seen = [(c, r) for c, r in team if c in self.svc.st.champs], live or {}, self.seen()
        if not team:
            return None
        gold = [(live.get(c) or {}).get("gold") or 0 for c, _ in team]
        avg, tot, games, who = sum(gold) / len(gold), [0.] * 3, 0, []
        for (c, role), g in zip(team, gold):
            got, now = seen.get(c, []), live.get(c)
            k = 5 if now and self.svc.st.champs[c]["ap"] == .5 else 2             # quem faz os dois tipos: os itens de agora dizem mais que as partidas passadas
            *hit, load = ((k * p + sum(x[i] for x in got)) / (k + len(got)) for i, p in enumerate(self.guess(c, role, now)))
            if avg > 500:
                load *= max(.5, min(2., g / avg))
            tot = [t + load * h for t, h in zip(tot, hit)]
            games += len(got)
            who.append((c, load, hit))
        out = whole(tot)
        return {"mix": out, "n": len(team), "games": games, "who": [[c for c, load, hit in sorted(who, key=lambda x: -x[1] * x[2][i]) if hit[i] >= (.35, .35, .15)[i]] for i in range(3)]}

    def pairs(self, ours, theirs):
        """As duplas que mais jogam juntas em cada time: {"a", "b", "ours", "roles", "pts", "n", "level"}. `pts` é quanto a dupla vence além do que os dois já vencem sozinhos."""
        lab, out = self.svc.engine.lab, []
        for mine, team in ((True, ours), (False, theirs)):
            for ra, rb in PAIRS:
                a, b = team.get(ra), team.get(rb)
                if not a or not b:
                    continue
                x, n = lab.duo(ra, a, rb, b)
                pts = round(100 * (sig(x) - .5), 1) if n >= ENOUGH else None
                out.append({"ours": mine, "a": a, "b": b, "roles": [ra, rb], "pts": pts, "n": n, "level": next((i for i, (lo, _) in enumerate(LEVELS) if pts >= lo), None) if pts is not None else None})
        return out

    def view(self, ours, theirs):
        """A comparação dos dois times antes da partida. {rota: campeão} de cada lado."""
        lay = lambda t: [(t[r], r) for r in ROLES if t.get(r)]
        out = {"ours": self.mix(lay(ours)), "theirs": self.mix(lay(theirs)), "pairs": [], "levels": [t for _, t in LEVELS]}
        try:
            out["pairs"] = self.pairs(ours, theirs)
        except RuntimeError as e:                                     # o OP.GG não respondeu: o tipo de dano não depende dele
            print(f"! as sinergias não vieram: {e}")
        return out
