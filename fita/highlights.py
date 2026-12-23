"""Highlights: acha as suas melhores jogadas em cada partida, com o trecho exato de cada uma.

Sequência de abates, objetivo roubado, backdoor, um contra dois, luta ganha com menos gente, fim da sequência de alguém, torre sozinho. Vale para as
cinco posições: quem joga de suporte aparece pelas lutas em que esteve em tudo, não só por abate.

Hora, lugar e autor de cada lance são os que o LoL registrou. Quantos estavam por perto sai do mapa (ver tracks.py). Roubo de objetivo é certeza
quando o app acompanhou a partida ao vivo, porque o jogo avisa; sem isso, é deduzido de quem estava no lugar.
"""
from collections import Counter

from .reader import SEAT, clock, join, mil
from .tracks import gap, home, place

MULTI = {2: ("Abate duplo", 22), 3: ("Abate triplo", 48), 4: ("Quadra kill", 78), 5: ("Penta kill", 120)}
STEAL = {"ELDER": 100, "BARON_NASHOR": 88, "ATAKHAN": 62, "DRAGON": 52, "RIFTHERALD": 42, "HORDE": 26}
GROUP = {"multi": "abates", "spree": "abates", "solo": "abates", "shut": "abates", "steal": "objetivos", "smite": "objetivos", "alone": "objetivos", "backdoor": "torres", "tower": "torres",
         "uphill": "lutas", "clutch": "lutas", "all": "lutas", "ace": "lutas"}
FLOOR = 15                                             # abaixo disso é jogada boa, mas não é highlight


def letter(score):
    return "S" if score >= 75 else "A" if score >= 45 else "B" if score >= 26 else "C"


def _the(e, name):
    return {"HORDE": "as Vastilarvas", "ATAKHAN": "Atakhan"}.get(e["kind"], "o " + name)


def find(r, events=()):
    """`r` é o leitor da partida (reader.Reader). `events` são os avisos do jogo guardados ao vivo: [{n, t, me, stolen}]."""
    me, mine, tr, out = r.pid, r.mine, r.tr, []
    champ, dead = r.champ, tr.dead

    def add(kind, title, score, ts, p, text, victims=(), who=None, before=9, after=5):
        out.append({"kind": kind, "title": title, "score": score, "at": sorted(round(t, 1) for t in ts), "p": p, "text": text, "victims": list(victims), "a": max(0, min(ts) - before), "b": min(max(r.dur, max(ts) + 1), max(ts) + after)})

    near = lambda l, t, p, who=(): [i for i in l if tr.state(i, t - .5, p, who) in ("la", "perto")]
    my = [k for k in r.kills if k["k"] == me]

    # --- sequência de abates -------------------------------------------------------------
    runs, run = [], []
    for k in my:
        if run and (len(run) >= 5 or k["t"] - run[-1]["t"] > (30 if len(run) == 4 else 10)):
            runs.append(run)
            run = []
        run.append(k)
    for run in runs + [run]:
        if len(run) >= 2:
            name, score = MULTI[min(5, len(run))]
            span = round(run[-1]["t"] - run[0]["t"])
            add("multi", name, score, [k["t"] for k in run], run[-1]["p"], f"Derrubou {join([champ(k['v']) for k in run])} {'em ' + str(span) + ' segundos' if span > 1 else 'quase no mesmo instante'}.", [k["v"] for k in run])

    # --- emendou abates sem morrer ----------------------------------------------------------
    streak, best = [], []
    for k in [k for k in r.kills if k["k"] == me or k["v"] == me]:
        streak = [] if k["v"] == me else streak + [k]
        best = streak if len(streak) > len(best) else best
    if len(best) >= 6:
        out.append({"kind": "spree", "title": f"{len(best)} abates sem morrer", "score": min(74, 16 + 6 * (len(best) - 5)), "at": [round(k["t"], 1) for k in best], "p": best[-1]["p"], "victims": [k["v"] for k in best], "a": 0, "b": 0,
                    "text": f"Dos {clock(round(best[0]['t']))} aos {clock(round(best[-1]['t']))}, {len(best)} abates seguidos" + (": " + join([f"{champ(c)}{f' {n} vezes' if n > 1 else ''}" for c, n in Counter(k["v"] for k in best).most_common()]) + ".")})

    # --- abates que valem sozinhos ------------------------------------------------------------
    since = {i: 0 for i in r.them}
    for n, k in enumerate(r.kills):
        if k["k"] in since:
            since[k["k"]] += 1
        if k["v"] not in since:
            continue
        run_of, since[k["v"]] = since[k["v"]], 0
        if k["k"] != me:
            continue
        if run_of >= 4:
            add("shut", "Acabou com a sequência", min(36, 13 + 3 * run_of), [k["t"]], k["p"], f"{champ(k['v'])} vinha de {run_of} abates sem morrer.", [k["v"]])
        if n == 0:
            add("solo", "Primeiro abate da partida", 13, [k["t"]], k["p"], f"O primeiro a cair foi {champ(k['v'])}.", [k["v"]])
        t, p = k["t"], k["p"]
        others = [x for x in r.us if x != me and not dead(x, t) and tr.state(x, t - .5, p, k["who"]) in ("la", "perto", "talvez")]
        if k["who"] == {me} and not others and not any(x is not k and abs(x["t"] - t) < 14 and gap(x["p"], p) < 4500 for x in r.kills):
            foes = near(r.them, t, p, {k["v"]})
            rival = k["v"] == r.rival[me]
            lived = not any(t < a < t + 14 for a, _ in tr.deaths[me])
            if lived:
                add("solo", "Abate solo", 17 + 4 * rival + 5 * (len(foes) >= 2), [t], p, f"{champ(k['v'])} caiu no mano a mano{', o seu rival de rota' if rival and t < 900 else ''}{', na própria base dele' if home(p, 300 - mine) else ''}.", [k["v"]])

    # --- lutas -----------------------------------------------------------------------------------
    for f in r.fights:
        part = [k for k in f["kills"] if k["team"] == mine and me in k["who"]]
        won, a, b = f["for"] - f["against"], len(f["ours"]) + len(f["maybe"]), len(f["theirs"])
        if not part or won < 1:
            continue
        ts, down = [k["t"] for k in part], [k["v"] for k in part]
        lived = not any(f["a"] <= x <= f["b"] + 6 for x, _ in tr.deaths[me])
        if a == 1 and b >= 2 and me in f["ours"] and (len(part) >= 2 or lived):
            add("uphill", f"1 contra {b}", 22 + 9 * (b - 1) * (len(part) >= 2) + 12 * (len(part) - 1) + 10 * lived, ts, f["p"], f"Sozinho contra {b}, derrubou {join([champ(x) for x in down])}{' e saiu andando' if lived else ''}.", down)
        elif 2 <= a < b and f["for"] >= 2 and len(part) * 2 >= f["for"]:
            add("uphill", f"Luta ganha em {a} contra {b}", 22 + 9 * (b - a) + 3 * len(part) + 3 * won, ts, f["p"], f"O time era {a} contra {b} e ganhou por {f['for']} a {f['against']}, com você em {len(part)} {'abate' if len(part) == 1 else 'abates'}.", down)
        gone = [i for i in r.them if dead(i, f["b"] + .5)]
        if len(gone) == 5 and len(part) >= 2:
            add("ace", "Ace", 30, ts, f["p"], "O time deles inteiro no chão ao mesmo tempo.", down)
        if len(part) >= 4 and sum(k["k"] == me for k in part) <= 1:
            add("all", f"Em {len(part)} dos {f['for']} abates da luta" if len(part) < f["for"] else f"Em todos os {len(part)} abates da luta", 20 + 7 * (len(part) - 3), ts, f["p"], "Teve a sua mão em " + ("todos eles." if len(part) == f["for"] else f"{len(part)} dos {f['for']}."), down)
        if won >= 2 and len(part) >= 2 and f["a"] > 600:
            before, after, moved = r.lead_at(f["a"] - 8), r.lead_at(min(r.dur, f["b"] + 50)), r.swing(f["a"], f["b"])
            if before <= -1000 and moved >= 1800 and after > before * .35:
                add("clutch", "Luta que recolocou o time no jogo", 26 + min(24, moved / 160), ts, f["p"], f"O time estava {mil(round(-before))} de ouro atrás, e a luta devolveu {mil(moved)}.", down)
            elif moved >= 3000 and f["a"] > 1200:
                add("clutch", "Luta que decidiu", 20 + min(22, moved / 220), ts, f["p"], f"Foram {mil(moved)} de ouro de diferença em uma luta só.", down)

    # --- objetivos ----------------------------------------------------------------------------------
    calls = [e for e in events if e.get("n") in ("DragonKill", "BaronKill", "HeraldKill", "HordeKill", "AtakhanKill")]
    jg = r.at_seat.get((300 - mine, "JUNGLE"))
    for o in (o for o in r.objs if o["ours"] and o["k"] == me):
        t, p, the = o["t"], o["p"], _the(o, o["short"])
        heard = next((e for e in calls if abs(e["t"] - t) < 4), None)
        foes, ours = o["theirs_near"], [i for i in o["ours_near"] if i != me]
        value = STEAL.get(o["kind"], 30) + (18 if o["nth"] >= 4 else 0)
        sure = bool(heard and heard.get("stolen") and heard.get("me"))
        if sure or not heard and r._stolen(o):
            add("steal", f"Roubou {the}", value, [t], p, (f"Eles estavam em {len(foes)}, e o golpe final foi seu." if foes else "O golpe final foi seu, na frente deles.") + ("" if sure else " Pelo mapa, o objetivo era deles."), before=14)
        elif o["who"] == {me} and not ours and not foes and o["kind"] in ("BARON_NASHOR", "ELDER", "RIFTHERALD", "DRAGON"):
            add("alone", f"Fez {the} sozinho", value * .36, [t], p, "Sem ajuda e sem ninguém deles perceber a tempo.", before=14)
        elif len(foes) >= 2 and jg in foes and r.role[me] == "JUNGLE":
            add("smite", f"Ganhou a disputa d{the}", value * .55, [t], p, f"Com {len(foes)} deles em cima e o caçador deles junto, o Golpear que valeu foi o seu.", before=14)
        elif len(foes) >= 2 and r.role[me] != "JUNGLE":
            add("smite", f"Golpe final {'nas Vastilarvas' if o['kind'] == 'HORDE' else 'n' + the} no meio da disputa", value * .6, [t], p, f"Com {len(foes)} deles em cima, quem finalizou foi o seu {SEAT[r.role[me]]}: você.".replace("o seu ", ""), before=14)

    # --- torres ---------------------------------------------------------------------------------------
    solo, group = [b for b in r.builds if b["owner"] != mine and me in b["who"] and len(b["who"]) == 1 and b["t"] > 300], []
    for b in solo + [None]:
        if group and (not b or b["t"] - group[-1]["t"] > 60 or gap(b["p"], group[-1]["p"]) > 6000):
            t, p = group[-1]["t"], group[-1]["p"]
            ours = [i for i in r.us if i != me and tr.state(i, t - 1, p) in ("la", "perto", "talvez")]
            up = [i for i in r.them if not dead(i, t)]
            away = [i for i in up if tr.state(i, t - 1, p) == "longe"]
            deep = any(x["what"] != "torre" for x in group)
            end = r.win and r.dur - t < 50
            names = Counter(x["what"] for x in group)
            what = join([(f"{'um' if k == 'inibidor' else 'uma'} {k}" if n == 1 else f"{n} {k.replace('torre', 'torres') if k != 'inibidor' else 'inibidores'}") for k, n in names.items()])
            if not ours and len(up) >= 2 and len(away) >= 2 and (deep or end):
                add("backdoor", "Backdoor", 58 + 10 * len(group) + (34 if end else 0), [x["t"] for x in group], p, f"Derrubou {what} sozinho, com {len(away)} deles longe dali." + (" E a partida acabou nisso." if end else ""), before=16)
            elif not ours and len(up) >= 3 and (len(away) >= 3 or len(group) >= 2):
                add("tower", f"Levou {what} sozinho", 15 + 7 * (len(group) - 1) + 2 * len(away), [x["t"] for x in group], p, f"Com {len(away)} deles do outro lado do mapa.", before=14)
            group = []
        if b:
            group.append(b)
    return _merge(r, out)


def _merge(r, plays):
    """Tudo o que aconteceu na mesma jogada vira um highlight só, com o melhor na frente e o resto de selo."""
    out, rest = [], sorted((p for p in plays if p["kind"] != "spree"), key=lambda p: p["a"])
    groups = []
    for p in rest:
        g = next((g for g in groups if p["a"] <= max(x["b"] for x in g) + 6 and gap(g[-1]["p"], p["p"]) < 5200), None)
        g.append(p) if g else groups.append([p])
    for g in groups:
        g.sort(key=lambda p: -p["score"])
        top, seen = g[0], {g[0]["title"]}
        tags = [p["title"] for p in g[1:] if not (p["title"] in seen or seen.add(p["title"]))]
        a, b = min(p["a"] for p in g), max(p["b"] for p in g)
        if b - a > 50:                       # luta comprida demais: fica o miolo do lance principal
            a, b = max(a, top["a"] - 4), min(b, top["b"] + 4)
        first = min(p["at"][0] for p in g)
        text = f"Aos {clock(round(top['at'][0]))}, {place(top['p'], r.mine)}. {top['text']}"
        text += "".join(" " + p["text"] for p in g[1:] if p["kind"] in ("uphill", "clutch", "steal", "shut", "backdoor") and p["kind"] != top["kind"])
        got = [n for t, n, _ in r.haul(r.mine, max(p["at"][-1] for p in g) + .5, b + 75)]
        if got and top["kind"] not in ("steal", "smite", "alone"):
            text += f" Na sequência, o time levou {join(list(dict.fromkeys(got))[:3])}."
        victims = list(dict.fromkeys(v for p in g for v in p["victims"]))
        out.append(_pack(r, top, round(top["score"] + .3 * sum(p["score"] for p in g[1:])), tags, text, victims, [[round(a), round(b)]], sorted({t for p in g for t in p["at"]}), first))
    for p in plays:
        if p["kind"] == "spree":             # a sequência inteira: um corte por abate, sem repetir os colados
            cuts = []
            for t in p["at"]:
                if cuts and t - 6 <= cuts[-1][1] + 2:
                    cuts[-1][1] = round(t + 4)
                else:
                    cuts.append([round(max(0, t - 6)), round(t + 4)])
            out.append(_pack(r, p, round(p["score"]), [], p["text"], p["victims"], cuts, p["at"], p["at"][0]))
    out = [h for h in out if h["score"] >= FLOOR]
    return sorted(out, key=lambda h: -h["score"])


def _pack(r, top, score, tags, text, victims, cuts, at, t):
    return {"t": round(t), "kind": top["kind"], "group": GROUP[top["kind"]], "title": top["title"], "tags": tags[:4], "score": score, "tier": letter(score), "text": text,
            "victims": [r.ps[v]["championId"] for v in victims], "cuts": cuts, "at": at, "x": round(top["p"][0]), "y": round(top["p"][1])}
