"""Onde você morre: as mortes das últimas partidas, juntas num mapa só, e a frase que elas contam.

O lugar é o exato, porque o LoL guarda a posição de cada abate. A comparação é com os outros jogadores da sua rota nas mesmas partidas.
"""
from collections import Counter

LAST, FEW, SOME = 20, 10, 5                              # quantas partidas entram, com quantas mortes já dá para dizer alguma coisa, e quantas um lugar precisa ter
HALF = 14881 / 2                                         # o meio do mapa: a soma de x e y dá 14.881 na diagonal do rio
SPOT = {"rio de cima": "no rio de cima, perto do Barão", "rio de baixo": "no rio de baixo, perto do Dragão", "selva deles": "na selva deles", "sua selva": "na sua própria selva", "topo": "na rota do topo", "meio": "na rota do meio",
        "baixo": "na rota inferior", "base deles": "na base deles", "sua base": "na sua base"}
WHEN = ((0, 14, "antes dos 14 minutos"), (14, 25, "entre os 14 e os 25 minutos"), (25, 999, "depois dos 25 minutos"))


def spot(x, y, blue):
    """O pedaço do mapa, em palavras de quem joga. `blue`: o time dele começa embaixo, na esquerda."""
    mine = (x + y < 2 * HALF) == blue
    if (x - 700) ** 2 + (y - 700) ** 2 < 4700 ** 2 or (x - 14150) ** 2 + (y - 14150) ** 2 < 4700 ** 2:
        return "sua base" if mine else "base deles"
    if x < 2300 or y > 12600:
        return "topo"
    if y < 2300 or x > 12600:
        return "baixo"
    if abs(x - y) < 1500:
        return "meio"
    if abs(x + y - 2 * HALF) < 1700:
        return "rio de cima" if y > x else "rio de baixo"
    return "sua selva" if mine else "selva deles"


def falls(rep):
    """([[x, y, segundo]] das suas mortes, o mesmo dos outros da sua rota) de uma análise guardada. O mapa guarda as posições divididas por dez."""
    m, mine, others = rep.get("map"), [[d["x"], d["y"], d["t"]] for d in rep.get("deaths") or [] if d.get("x") or d.get("y")], []
    if m:
        seats = {str(k): v for k, v in m["seats"].items()}
        for k in m["kills"]:
            s = seats.get(str(k[3]))
            if s and s[1] == rep["role"] and k[3] != m["me"]:
                others.append([k[1] * 10, k[2] * 10, k[0], bool(s[2]) == (rep.get("team") == 100)])
    return mine, others


def view(reports):
    """`reports`: as análises, da mais nova para a mais velha. As posições saem todas vistas do lado azul, senão a sua selva de uma partida cairia em cima da selva deles na outra."""
    dots, there, them, games = [], Counter(), Counter(), 0
    times = {}
    for rep in reports[:LAST]:
        blue, (mine, others) = rep.get("team") != 200, falls(rep)
        games += 1
        for x, y, t in mine:
            s = spot(x, y, blue)
            there[s] += 1
            times.setdefault(s, []).append(t / 60)
            dots.append([*((round(x), round(y)) if blue else (round(14881 - y), round(14881 - x))), round(t), games - 1])      # dobra o mapa no rio: a base troca de canto, e topo, Dragão e Barão ficam onde estão
        for x, y, t, side in others:
            them[spot(x, y, side)] += 1
    n, m = sum(there.values()), sum(them.values())
    return {"games": games, "n": n, "dots": dots, "say": say(there, times, n, them, m)}


def say(there, times, n, them, m):
    """Uma frase, sobre o lugar que mais foge do que os outros da rota fazem. Sem mortes que cheguem, só a contagem."""
    if n < FEW:
        return f"{n} {'morte' if n == 1 else 'mortes'} por enquanto. Com mais partidas aparece onde elas se juntam." if n else "Nenhuma morte nas partidas guardadas."
    share = lambda s: there[s] / n
    usual = lambda s: (them[s] + 2) / (m + 18)
    spots = [s for s in there if there[s] >= SOME]
    if not spots:
        return f"As suas {n} mortes estão espalhadas: nenhum lugar do mapa se repete de verdade."
    s = max(spots, key=lambda s: there[s] * (1 if not m else max(.2, share(s) / usual(s) - .6)))
    text = f"{there[s]} das suas {n} mortes foram {SPOT[s]}"
    inside = [sum(a <= t < b for t in times[s]) for a, b, _ in WHEN]
    k = max(range(3), key=lambda i: inside[i])
    text += f", quase todas {WHEN[k][2]}." if inside[k] >= .75 * there[s] else "."
    if m >= 30 and share(s) >= 1.35 * usual(s):
        more = share(s) / usual(s)
        text += f" É {f'{more:.1f}'.replace('.0', '').replace('.', ',')} vezes o que os outros da sua rota morrem ali." if more < 6 else " Os outros da sua rota quase não morrem ali."
    return text
