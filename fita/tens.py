"""A nota dos dez, de 0 a 10, e quem foi o melhor em campo.

Cada número do jogador é comparado com o que se costuma fazer na rota dele, então suporte concorre com suporte e o farm do atirador não vira vantagem. O costume de cada rota é o de 720 jogadores
de 72 partidas ranqueadas. O peso do ouro contra o rival, dos abates, das mortes, dos objetivos, da visão e da participação partiu do que mais separa quem vence de quem perde nelas. O do dano no
time, do controle e do quanto o jogador aguenta foi posto à mão, porque isso não aparece em quem vence: some dentro do próprio time. 5,5 é o jogador médio.

Fora do Rift não existe rota para comparar: a nota põe lado a lado só os dez daquela partida, com o que o placar mostra.
"""
import math

W = {"gd": .22, "ka": .18, "dead": .18, "dsh": .14, "obj": .10, "vis": .08, "kp": .05, "cc": .03, "tank": .02}
SAY = {"gd": "ouro contra o rival", "ka": "abates e assistências", "dead": "mortes", "dsh": "dano no time", "obj": "dano em objetivos e torres", "vis": "visão", "kp": "participação nos abates", "cc": "controle", "tank": "dano aguentado"}
# por rota: (o costume, o quanto varia) de cada número, na ordem de W
USUAL = {
    "TOP": ((0, 116.6), (.342, .179), (.222, .103), (.223, .068), (5.75, .988), (.86, .156), (.343, .133), (.911, .289), (6.827, .555)),
    "JUNGLE": ((0, 121.2), (.471, .191), (.233, .1), (.2, .061), (6.606, .961), (.93, .126), (.487, .134), (.885, .351), (6.958, .553)),
    "MIDDLE": ((0, 106.9), (.426, .178), (.231, .1), (.234, .061), (5.666, .843), (.857, .137), (.431, .124), (.812, .365), (6.299, .497)),
    "BOTTOM": ((0, 133.8), (.456, .215), (.243, .103), (.22, .068), (5.682, 1.056), (.794, .175), (.455, .136), (.638, .325), (5.974, .316)),
    "UTILITY": ((0, 79.6), (.431, .182), (.227, .12), (.123, .056), (4.126, 1.385), (1.453, .221), (.495, .138), (1.196, .29), (6.141, .715))}
MID, WIDE, SPREAD = 5.5, 1.9, .649                       # a nota do jogador médio, quanto vale cada desvio, e o desvio da soma nas 72 partidas
PLAIN = {"kp": .15, "ka": .25, "dead": .2, "dsh": .25, "gold": .15}                                     # fora do Rift, só o que o placar tem


def scale(v):
    return round(max(.5, min(10., MID + WIDE * v)), 1)


def crown(rows):
    """Do melhor para o pior, com o lugar de cada um, o melhor em campo e o melhor de quem perdeu. Empate vai para quem somou mais por baixo do arredondamento."""
    rows = sorted(rows, key=lambda r: -r["raw"])
    top = {side: next((r for r in rows if r["ours"] == side), None) for side in (True, False)}
    return [{**{k: v for k, v in r.items() if k != "raw"}, "place": n + 1, "best": "campo" if not n else "time" if r is top[r["ours"]] else None} for n, r in enumerate(rows)]


def ten(match, pid):
    """[{champ, role, ours, me, kda, dmg, note, place, best, up, down}] dos dez de uma partida do Rift, do melhor para o pior. `up` e `down` são o que mais puxou a nota para cada lado."""
    info = match["info"]
    ps, mins = info["participants"], (info["gameDuration"] if info.get("gameEndTimestamp") else info["gameDuration"] / 1000) / 60
    team = next(p["teamId"] for p in ps if p["participantId"] == pid)
    if mins < 5 or len(ps) != 10 or any(p.get("teamPosition") not in USUAL for p in ps):
        return []
    add = lambda t, k: sum(p[k] for p in ps if p["teamId"] == t) or 1
    kills, dmg, rows = {t: add(t, "kills") for t in (100, 200)}, {t: add(t, "totalDamageDealtToChampions") for t in (100, 200)}, []
    for p in ps:
        rival = next((q for q in ps if q["teamId"] != p["teamId"] and q["teamPosition"] == p["teamPosition"]), None)
        n = lambda k: p.get(k) or 0
        got = {"gd": (n("goldEarned") - (rival or p)["goldEarned"]) / mins, "ka": (p["kills"] + .7 * p["assists"]) / mins, "dead": p["deaths"] / mins, "dsh": p["totalDamageDealtToChampions"] / dmg[p["teamId"]],
               "obj": math.log1p(n("damageDealtToObjectives") / mins), "vis": math.sqrt(n("visionScore") / mins), "kp": (p["kills"] + p["assists"]) / kills[p["teamId"]], "cc": math.sqrt(n("timeCCingOthers") / mins),
               "tank": math.log1p((p["damageSelfMitigated"] if p.get("damageSelfMitigated") is not None else n("totalDamageTaken")) / mins)}
        part = {k: W[k] * (-1 if k == "dead" else 1) * max(-3, min(3, (got[k] - avg) / sd)) for k, (avg, sd) in zip(W, USUAL[p["teamPosition"]])}
        raw, most, least = sum(part.values()) / SPREAD, max(part, key=part.get), min(part, key=part.get)
        rows.append({"champ": p["championId"], "role": p["teamPosition"], "ours": p["teamId"] == team, "me": p["participantId"] == pid, "kda": [p["kills"], p["deaths"], p["assists"]], "dmg": p["totalDamageDealtToChampions"],
                     "note": scale(raw), "raw": raw, "up": ("poucas mortes" if most == "dead" else SAY[most]) if part[most] > .05 else None, "down": SAY[least] if part[least] < -.05 else None})
    return crown(rows)


def plain(players):
    """A nota pelo placar, comparando só quem jogou aquela partida. `players`: [{k, d, a, dmg, gold, ours}]. Devolve uma lista na mesma ordem: [(nota, lugar, melhor)]. Vazia se não forem dois times com gente dos dois lados."""
    sides = {s: [p for p in players if p["ours"] == s] for s in (True, False)}
    if len(players) < 4 or not all(sides.values()) or not any(p["k"] + p["a"] for p in players):
        return []
    tot = {s: {k: sum(p[k] for p in l) or 1 for k in ("k", "dmg", "gold")} for s, l in sides.items()}
    rows = [{"kp": (p["k"] + p["a"]) / tot[p["ours"]]["k"], "ka": p["k"] + .7 * p["a"], "dead": -p["d"], "dsh": p["dmg"] / tot[p["ours"]]["dmg"], "gold": p["gold"] / tot[p["ours"]]["gold"]} for p in players]
    mean = {k: sum(r[k] for r in rows) / len(rows) for k in PLAIN}
    dev = {k: math.sqrt(sum((r[k] - mean[k]) ** 2 for r in rows) / len(rows)) or 1 for k in PLAIN}
    raw = [sum(PLAIN[k] * (r[k] - mean[k]) / dev[k] for k in PLAIN) for r in rows]
    wide = math.sqrt(sum(v * v for v in raw) / len(raw)) or 1
    out = crown([{"n": n, "ours": p["ours"], "note": scale(v / wide * .9), "raw": v} for n, (p, v) in enumerate(zip(players, raw))])
    return [(r["note"], r["place"], r["best"]) for r in sorted(out, key=lambda r: r["n"])]
