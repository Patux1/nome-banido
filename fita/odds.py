"""A chance de vitória minuto a minuto, depois que a partida acaba.

A conta olha quatro coisas: quanto do ouro do jogo está com cada time, quantos dragões cada um pegou, quem está com o Barão e quantos inibidores estão no chão. O peso de cada uma foi ajustado
em 7.620 partidas profissionais, minuto a minuto, e depois acertado para a fila comum com 9.879 partidas de Diamante e 72 de elos mais baixos. Nessas 72, conferidas sem que os pesos as tivessem
visto: quando a conta disse perto de 10%, o time venceu 5% das vezes; perto de 30%, 26%; perto de 50%, 49%; perto de 70%, 72%; perto de 90%, 88%.

Vale só para o Summoner's Rift, e só no fim: durante a partida o app não mostra chance nenhuma.
"""
import math

# ouro na frente, em % do ouro dos dois times: o peso no minuto zero, o que ele cresce a cada dez minutos e o quanto isso freia. Depois, por inibidor no chão, por dragão a mais e pelo bônus do Barão
GOLD, INHIB, DRAGON, BARON = (.1266, .0787, -.0092), .3834, .325, .2314
DOWN, BUFF = 300, 180                                    # quanto o inibidor fica no chão e quanto dura o Barão, em segundos
FIRST = 180                                              # a conta foi feita do minuto 3 em diante
WARM = 480                                               # e vantagem de começo de jogo vale menos do que parece: até os 8 minutos ela entra aos poucos. Medido nas partidas comuns, onde erro cedo se desfaz
STEP, LONG, REAL, APART, MOST = 30, 90, 9, 150, 3        # a virada é procurada de meio em meio minuto, em trechos de um minuto e meio, e só conta com 9 pontos ou mais. No máximo três, longe uma da outra
MONSTER = {"DRAGON": "dragao", "BARON_NASHOR": "barao", "RIFTHERALD": "arauto"}


def chance(t, a, b, dragons=0, baron=0, inhibs=0):
    """A chance do time A, de 0 a 1. `a` e `b` são o ouro de cada time, e o resto é a diferença a favor do A."""
    s, lead = t / 600, 100 * (a - b) / ((a + b) or 1)
    z = lead * (GOLD[0] + GOLD[1] * s + GOLD[2] * s * s) + DRAGON * dragons + BARON * baron + INHIB * inhibs
    return 1 / (1 + math.exp(-max(-12, min(12, z * min(1, t / WARM)))))


class Tale:
    """O que a conta precisa saber de uma partida, visto do lado de um time."""
    def __init__(self, match, tl, team):
        info = match["info"]
        self.team, self.won = team, bool(next(p["win"] for p in info["participants"] if p["teamId"] == team))
        self.side = {p["participantId"]: p["teamId"] for p in info["participants"]}
        self.gold = [(f["timestamp"] / 1000, *(sum(x["totalGold"] for i, x in f["participantFrames"].items() if (self.side[int(i)] == team) == ours) for ours in (True, False))) for f in tl["info"]["frames"]]
        self.end = self.gold[-1][0]
        self.kills, self.epics, self.downs = [], [], []
        for f in tl["info"]["frames"]:
            for e in f.get("events", []):
                t, kind = e["timestamp"] / 1000, e["type"]
                if kind == "CHAMPION_KILL" and e.get("killerId") in self.side:
                    self.kills.append((t, self.side[e["killerId"]] == team))
                elif kind == "ELITE_MONSTER_KILL":
                    who = e.get("killerTeamId") or self.side.get(e.get("killerId"))
                    name = "anciao" if "ELDER" in (e.get("monsterSubType") or "") else MONSTER.get(e.get("monsterType"))
                    if who and name:
                        self.epics.append((t, who == team, name))
                elif kind == "BUILDING_KILL":
                    self.downs.append((t, e.get("teamId") != team, "inibidor" if "INHIB" in (e.get("buildingType") or "") else "torre"))

    def purse(self, t):
        """O ouro dos dois times num instante, em linha reta entre um minuto e outro."""
        g = self.gold
        k = next((n for n in range(1, len(g)) if g[n][0] >= t), len(g) - 1)
        (t0, a0, b0), (t1, a1, b1) = g[k - 1], g[k]
        x = max(0, min(1, (t - t0) / ((t1 - t0) or 1)))
        return a0 + (a1 - a0) * x, b0 + (b1 - b0) * x

    def at(self, t):
        sign = lambda l: sum(1 if x[1] else -1 for x in l)
        return chance(t, *self.purse(t), sign([e for e in self.epics if e[2] == "dragao" and e[0] <= t]), sign([e for e in self.epics if e[2] == "barao" and t - BUFF < e[0] <= t][-1:]),
                      sign([d for d in self.downs if d[2] == "inibidor" and t - DOWN < d[0] <= t]))

    def line(self):
        """[[segundo, chance em %]], de meio em meio minuto e logo depois de cada objetivo, fechando no resultado."""
        ts = {round(n * STEP) for n in range(int(self.end // STEP) + 1)} | {round(e[0] + 1) for e in (*self.epics, *self.downs) if e[2] in ("dragao", "barao", "inibidor")}
        out = [[t, round(100 * self.at(t), 1)] for t in sorted(ts) if t < self.end - 5]
        return [*out, [round(self.end), 100. if self.won else 0.]]

    def what(self, a, b, ours):
        """O que um lado fez entre dois instantes, em palavras: "3 abates, o Barão e 2 torres"."""
        inside = lambda l: [x for x in l if a - 8 <= x[0] <= b + 5]
        kills, against = (sum(k[1] == x for k in inside(self.kills)) for x in (ours, not ours))
        took = [e[2] for e in inside(self.epics) if e[1] == ours]
        towers, inhibs = (sum(d[1] == ours and d[2] == x for d in inside(self.downs)) for x in ("torre", "inibidor"))
        bits = [f"{kills} {'abate' if kills == 1 else 'abates'}" + (f" contra {against}" if against else "")] if kills and kills > against else []
        bits += [say for name, say in (("barao", "o Barão"), ("anciao", "o Dragão Ancião"), ("dragao", "o dragão"), ("arauto", "o Arauto")) if name in took]
        bits += [f"{n} {one if n == 1 else more}" for n, one, more in ((inhibs, "inibidor", "inibidores"), (towers, "torre", "torres")) if n]
        return " e ".join([", ".join(bits[:-1]), bits[-1]] if len(bits) > 1 else bits)

    def swings(self):
        """Os trechos em que a chance mais mudou: [{"t", "to", "d", "text"}], na ordem em que aconteceram."""
        grid = [(n * STEP, 100 * self.at(n * STEP)) for n in range(int((self.end - 20) // STEP) + 1)]
        far, found = LONG // STEP, []
        moves = sorted(((q[1] - p[1], p[0], q[0]) for p, q in zip(grid, grid[far:]) if p[0] >= FIRST), key=lambda m: -abs(m[0]))
        for d, a, b in moves:
            if len(found) == MOST or abs(d) < REAL:
                break
            if all(abs(a - f["t"]) >= APART for f in found):
                did = self.what(a, b, d > 0)
                found.append({"t": a, "to": b, "d": round(d), "text": did or ("o ouro foi para vocês aos poucos" if d > 0 else "o ouro foi para eles aos poucos")})
        return sorted(found, key=lambda f: f["t"])

    def say(self, line):
        """(o segundo em que a partida virou de vez, ou None, a frase)."""
        body = [p for p in line[:-1] if p[0] >= FIRST]
        if len(body) < 4:
            return None, ""
        mm = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"
        good = (lambda c: c > 50) if self.won else (lambda c: c < 50)
        other = [p for p in body if not good(p[1])]
        turn = next((p[0] for p in body if p[0] > other[-1][0]), None) if other else None
        late = [p for p in body if p[0] >= WARM] or body                 # buraco de onde se volta é buraco de meio de jogo
        top, low = max(late, key=lambda p: p[1]), min(late, key=lambda p: p[1])
        if self.won:
            if not other:
                return None, "Vocês ficaram na frente do começo ao fim."
            if low[1] <= 30:
                return turn, f"Vocês chegaram a {round(low[1])}% aos {mm(low[0])} e viraram." + (f" Passaram na frente de vez aos {mm(turn)}." if turn else " Foi no fim.")
            return turn, f"Passaram na frente de vez aos {mm(turn)}." if turn else "Foi decidida no fim, com eles na frente."
        if not other:
            return None, "Eles ficaram na frente do começo ao fim."
        if top[1] >= 70:
            return turn, f"Vocês chegaram a {round(top[1])}% aos {mm(top[0])}." + (f" A partida virou aos {mm(turn)}." if turn else " Ela virou só no fim.")
        return turn, f"A partida foi embora de vez aos {mm(turn)}." if turn else "Foi decidida no fim, com vocês na frente."


def view(match, tl, team):
    """Tudo o que a tela da partida desenha. None em partida curta demais."""
    if len(tl["info"]["frames"]) < 6:
        return None
    tale = Tale(match, tl, team)
    line = tale.line()
    turn, say = tale.say(line)
    return {"line": line, "marks": tale.swings(), "turn": turn, "say": say}
