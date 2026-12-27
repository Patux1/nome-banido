"""A conta do tier das cartas: quanto cada uma rende na mão de cada campeão.

O campeão vem antes de tudo, e nenhuma escolha sua entra aqui. Para cada um dos campeões, um por um:

1. O ganho da carta é a vitória com ela menos a vitória de costume daquele campeão. Isso é feito dentro de cada faixa de habilidade e só depois juntado, para que uma
   carta não pareça boa só porque quem a escolhe joga melhor. Quem joga melhor pesa mais, porque tira da carta o que ela tem.
2. Com pouco jogo, a conta se apoia no que a carta faz em geral e no quanto quem joga com aquele campeão gosta dela. Carta que ninguém pega nele quase sempre é ruim nele.
3. O que a carta faz em qualquer um conta um pouco menos do que o que ela faz nele.
4. A letra compara com as outras da mesma cor, porque é entre elas que você escolhe.

Medido em 27/12/2026, com 64 milhões de partidas: escolher entre três cartas pela ordem desta conta rende 95% do que daria para ganhar acertando sempre, em partidas que ela não viu.
Escolher pela mais popular, que é como a maioria dos sites ordena, rende 31%.
"""
from math import log2

LETTERS = ((.047, "S+"), (.025, "S"), (.011, "A"), (-.004, "B"), (-.02, "C"), (-9., "D"))       # quanto acima da carta do meio, em chance de vencer
TASTE = ((-5, -.048), (-4, -.038), (-3, -.025), (-2, -.017), (-1, -.0095), (0, 0.), (1, .008), (2, .0127), (3, .0175))       # quanto rende a mais ou a menos a carta que aquele campeão pega 2^x vezes mais que os outros
ANYONE = .15                                                        # a parte do efeito geral da carta que sai da nota
LEAST = 200                                                         # com menos jogos que isso, a carta nem é oferecida àquele campeão: fica sem letra
OWN = .02                                                           # rendendo isso a mais nele do que nos outros, a carta é a cara dele
WIDE, STRETCH = .0253, .7                                           # o desvio comum entre as cartas de uma cor, e o quanto a régua acompanha o de cada campeão


def median(l):
    """O do meio. O módulo statistics do Python não vai no executável."""
    l = sorted(l)
    return (l[(len(l) - 1) // 2] + l[len(l) // 2]) / 2


def spread(l):
    """O desvio padrão."""
    m = sum(l) / len(l)
    return (sum((x - m) ** 2 for x in l) / len(l)) ** .5


def taste(x):
    """O que o gosto de quem joga com o campeão diz da carta, em chance de vencer."""
    if x <= TASTE[0][0]:
        return TASTE[0][1]
    for (a, p), (b, q) in zip(TASTE, TASTE[1:]):
        if x <= b:
            return p + (q - p) * (x - a) / (b - a)
    return TASTE[-1][1]


def usual(rows):
    """(efeito, variância entre campeões) de uma carta, dos pares [(ganho, variância)]: a média em que cada campeão pesa pelo que a gente sabe dele."""
    w = [1 / v for _, v in rows]
    m = sum(d * x for (d, _), x in zip(rows, w)) / sum(w)
    q, k = sum(x * (d - m) ** 2 for (d, _), x in zip(rows, w)), sum(w) - sum(x * x for x in w) / sum(w)
    far = max(.0001, (q - len(rows) + 1) / k) if k > 0 else .0001
    w = [1 / (v + far) for _, v in rows]
    return sum(d * x for (d, _), x in zip(rows, w)) / sum(w), far


def study(parts, rarity):
    """{campeão: {carta: (o que ela rende nele além do que rende em geral, o que rende em geral, jogos, o quanto a pegam nele)}}.
    `parts`: [(campeões, pares, peso)], um por faixa de habilidade, no formato de quem publica. `rarity`: {carta: cor}."""
    pairs, plays = {}, {}
    for heroes, table, weight in parts:
        for c, h in heroes.items():
            base = h["win_rate"]
            plays[c] = plays.get(c, 0) + (h.get("games") or 0)
            for i, r in (table.get(c) or {}).items():
                n = r.get("games") or 0
                if n and i in rarity:
                    sure = n / max(.01, base * (1 - base)) * weight                              # quanto mais jogo, mais certeza
                    t = pairs.setdefault(c, {}).setdefault(i, [0., 0., 0., 0])
                    t[0], t[1], t[2], t[3] = t[0] + (r["wins"] / n - base) * sure, t[1] + sure, t[2] + sure * weight, t[3] + n
    share = {c: {i: t[3] / plays[c] for i, t in l.items()} if plays[c] else {} for c, l in pairs.items()}
    mean = {}
    for l in share.values():
        for i, x in l.items():
            mean[i] = mean.get(i, 0.) + x / len(pairs)
    like = lambda c, i: log2(max(1e-6, share[c][i]) / mean[i]) if i in share[c] else 0.          # sem saber quantos jogos o campeão tem, o gosto não opina
    seen = {}
    for c, l in pairs.items():
        for i, t in l.items():
            if t[3] >= LEAST:
                seen.setdefault(i, []).append((t[0] / t[1] - taste(like(c, i)), t[2] / t[1] ** 2))
    general = {i: usual(l) for i, l in seen.items()}
    out = {}
    for c, l in pairs.items():
        for i, t in l.items():
            if t[3] < LEAST:
                continue
            (g, far), v, x = general[i], t[2] / t[1] ** 2, like(c, i)
            out.setdefault(c, {})[i] = (t[0] / t[1] * far + (g + taste(x)) * v) / (far + v) - g, g, t[3], x
    return out


def measure(found):
    """{campeão: {carta: (nota, é a cara dele)}}, do que `study` achou."""
    return {c: {i: (fit + (1 - ANYONE) * g, fit >= OWN and x >= 0) for i, (fit, g, _, x) in l.items()} for c, l in found.items()}


def letters(marks, colors, stretch=STRETCH):
    """As letras de um campeão, da melhor carta para a pior dentro de cada cor: [[carta, letra, é a cara dele]]. Com `stretch` 1, a régua é toda a do campeão."""
    out = []
    for color in ("prisma", "ouro", "prata", "evento"):
        l = sorted(((x, int(i), own) for i, (x, own) in marks.items() if colors.get(i) == color), reverse=True)
        if len(l) < 6:                                              # pouca carta para comparar: melhor não dizer nada
            continue
        mid = median(x for x, _, _ in l)
        rule = (max(.012, spread([max(-.07, min(.07, x - mid)) for x, _, _ in l])) / WIDE) ** stretch       # um punhado de cartas absurdas não estica a régua das outras
        out += [[i, next(t for c, t in LETTERS if (x - mid) / rule >= c), int(own)] for x, i, own in l]
    return out
