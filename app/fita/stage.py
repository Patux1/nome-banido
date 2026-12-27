"""O palco: recorta da partida só o que a tela precisa para animar um trecho no minimapa."""


def cut(view, cuts):
    """`view` é o mapa guardado no relatório (reader.view). Devolve o mesmo formato, só com o caminho e os lances dos trechos pedidos."""
    lo, hi = min(a for a, _ in cuts), max(b for _, b in cuts)
    tracks = {}
    for i, t in view["tracks"].items():
        keep, p = set(), t["p"]
        for a, b in cuts:
            before = [n for n, q in enumerate(p) if q[0] <= a][-1:]
            after = [n for n, q in enumerate(p) if q[0] >= b][:1]
            keep |= {*before, *after, *(n for n, q in enumerate(p) if a <= q[0] <= b)}
        tracks[i] = {"p": [p[n] for n in sorted(keep)], "d": [d for d in t["d"] if d[1] >= lo and d[0] <= hi]}
    near = lambda t: any(a - 6 <= t <= b + 1 for a, b in cuts)
    return {"seats": view["seats"], "blue": view["blue"], "me": view["me"], "tracks": tracks, "kills": [k for k in view["kills"] if near(k[0])], "downs": [d for d in view["downs"] if d[0] <= hi],
            "takes": [t for t in view["takes"] if near(t[0])]}
