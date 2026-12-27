"""Highlights dos modos que o coach não analisa: ARAM, Desordem, Arena, URF, Clássico, treino, personalizadas e o que mais aparecer.

O histórico desses modos não traz a partida minuto a minuto, então quem conta é o próprio jogo, ao vivo: cada abate, torre e objetivo com a hora exata e, a cada dois segundos, a sua
vida e quantos de cada lado estão de pé. Lugar no mapa ele não informa. Por isso nada daqui diz onde foi, e luta com menos gente só vale na ponte do ARAM, onde quem está vivo está nela.

O caderno que `note` escreve vai junto da gravação e some com ela. De nome não guarda nenhum: só o campeão de cada um.
"""
from collections import Counter

from . import modes
from .highlights import FLOOR, GROUP, MULTI, letter
from .reader import clock, join

# quanto vale a sequência de abates em cada jeito de jogo. No ARAM sai abate duplo toda hora, e na Arena ele é uma dupla inteira no chão
WORTH = {"aram": {2: 12, 3: 34, 4: 66, 5: 110}, "arena": {2: 20, 3: 44, 4: 70, 5: 100}, "solto": {2: 14, 3: 38, 4: 70, 5: 112}}
OBJECTIVES = {"DragonKill": ("DRAGON", "o Dragão", 52), "BaronKill": ("BARON_NASHOR", "o Barão", 88), "HeraldKill": ("RIFTHERALD", "o Arauto", 42), "HordeKill": ("HORDE", "uma Vastilarva", 26), "AtakhanKill": ("ATAKHAN", "Atakhan", 62)}
MOST = 8                                               # por partida: os oito melhores. ARAM rende jogada demais, e o disco é seu
ROUND = 40                                             # na Arena, quem morreu há mais tempo que isto era de outra rodada


def names(p):
    """Como os avisos do jogo chamam esta pessoa."""
    return [n for n in (p.get("riotIdGameName"), p.get("summonerName"), str(p.get("riotId") or "").split("#")[0]) if n]


def note(log, g, x, champ_of):
    """O caderno da partida depois de mais uma leitura. A lista de avisos do jogo vem sempre inteira, então ela é passada a limpo a cada vez."""
    players, me, t = g["allPlayers"], x["me"], x["s"]["t"]
    who = {n: i for i, p in reversed(list(enumerate(players))) for n in names(p)}
    of = lambda n: who.get(n, -1)
    out = {"mode": (g.get("gameData") or {}).get("gameMode") or "CLASSIC", "place": (g.get("gameData") or {}).get("mapNumber"), "me": next(i for i, p in enumerate(players) if p is me), "win": (log or {}).get("win"),
           "people": [[champ_of(p) or 0, p.get("team") == me.get("team"), bool(p.get("isBot"))] for p in players], "kda": [int((me.get("scores") or {}).get(k) or 0) for k in ("kills", "deaths", "assists")],
           "kills": [], "takes": [], "downs": [], "aces": [], "pulse": (log or {}).get("pulse") or [], "end": t}
    side = lambda name: "ORDER" if "TOrder" in name or "_T1" in name else "CHAOS"
    for e in (g.get("events") or {}).get("Events") or []:
        n, at = e.get("EventName"), round(e.get("EventTime") or 0, 1)
        if n == "ChampionKill":
            out["kills"].append([at, of(e.get("KillerName")), of(e.get("VictimName")), [i for i in map(of, e.get("Assisters") or []) if i >= 0]])
        elif n in OBJECTIVES:
            out["takes"].append([at, of(e.get("KillerName")), n, str(e.get("Stolen")) == "True", str(e.get("DragonType") or "") == "Elder"])
        elif n in ("TurretKilled", "InhibKilled"):
            out["downs"].append([at, "torre" if n == "TurretKilled" else "inibidor", side(str(e.get(n) or "")) == me.get("team")])
        elif n == "Ace":
            out["aces"].append([at, e.get("AcingTeam") == me.get("team")])
        elif n == "GameEnd":
            out["win"] = {"Win": True, "Lose": False}.get(str(e.get("Result")), out["win"])
    if not out["pulse"] or t > out["pulse"][-1][0]:
        out["pulse"].append([t, round(100 * x["s"]["hp"] / x["s"]["hpm"]) if x["s"]["hpm"] else 0, x["s"]["aa"], x["s"]["ea"], int(x["s"]["dead"])])
    return out


def runs(kills):
    """Os abates de uma pessoa agrupados como o jogo agrupa: dez segundos de um para o outro, e trinta para o quinto."""
    out = []
    for k in kills:
        if out and len(out[-1]) < 5 and k[0] - out[-1][-1][0] <= (30 if len(out[-1]) == 4 else 10):
            out[-1].append(k)
        else:
            out.append([k])
    return out


def friends(log):
    """Quem joga do seu lado. Na Arena o jogo não diz quem é a dupla de quem, mas só a sua dá assistência em abate seu, e só você dá nos dela."""
    me = log["me"]
    if modes.of(log["mode"], log.get("place")).kind != "arena":
        return {i for i, p in enumerate(log["people"]) if p[1]}
    return ({me} | {i for _, k, _, a in log["kills"] if k == me for i in a} | {k for _, k, _, a in log["kills"] if me in a}) - {-1}


def find(log, name=lambda c: str(c), place=None):
    """As suas melhores jogadas, da melhor para a pior, no formato dos outros highlights. `name` dá o nome de um campeão, e `place` é a sua colocação na Arena, se já se sabe."""
    mode, me, people = modes.of(log["mode"], log.get("place")), log["me"], log["people"]
    kind, kills, end = mode.kind, sorted(log["kills"]), log["end"]
    ours = friends(log)
    theirs = {i for i in range(len(people)) if i not in ours}
    mine, died = [k for k in kills if k[1] == me], [k[0] for k in kills if k[2] == me]
    champ = lambda i: name(people[i][0]) if i >= 0 else "alguém"
    crowd = lambda l: join([f"{champ_}{f' {n} vezes' if n > 1 else ''}" for champ_, n in Counter(champ(i) for i in l).items()])
    lived = lambda t, s=8: not any(t < d <= t + s for d in died)
    part = lambda k: k[1] == me or me in k[3]
    out = []

    def pulse(a, b):
        return [p for p in log["pulse"] if a <= p[0] <= b]

    def add(kind_, title, score, ts, text, victims=(), before=9, after=5, short=None):
        foes = [v for v in victims if v >= 0]
        if foes and sum(people[v][2] for v in foes) * 2 > len(foes):             # contra bot, a mesma jogada vale metade
            score *= .5
        out.append({"kind": kind_, "title": title, "score": score, "at": sorted(round(t, 1) for t in ts), "text": text, "short": short or text, "victims": foes, "a": max(0, min(ts) - before), "b": min(max(end, max(ts) + 1), max(ts) + after)})

    # --- sequência de abates, com pouca vida ou não ------------------------------------------------------
    for run in runs(mine):
        a, b, n = run[0][0], run[-1][0], len(run)
        if n >= 2:
            title, score = MULTI[n]
            span = round(b - a)
            add("multi", title, WORTH.get(kind, {}).get(n, score), [k[0] for k in run], f"Derrubou {crowd([k[2] for k in run])} {'em ' + str(span) + ' segundos' if span > 1 else 'quase no mesmo instante'}.", [k[2] for k in run])
        low = min((p[1] for p in pulse(a - 3, b + 5) if p[1] > 0 and not p[4]), default=100)
        if low <= 12 and lived(b) and (n >= 2 or not run[0][3]):
            add("thin", f"Virou com {low}% de vida", 27 - low, [k[0] for k in run], f"Chegou a {low}% de vida, derrubou {crowd([k[2] for k in run])} e saiu vivo.", [k[2] for k in run], short=f"Chegou a {low}% de vida e saiu vivo.")

    # --- emendou abates sem morrer ------------------------------------------------------------------------
    streak, best, least = [], [], 8 if kind in ("aram", "solto") else 6
    for k in [k for k in kills if me in (k[1], k[2])]:
        streak = [] if k[2] == me else streak + [k]
        best = streak if len(streak) > len(best) else best
    if len(best) >= least:
        out.append({"kind": "spree", "title": f"{len(best)} abates sem morrer", "score": min(74, 16 + (4 if least == 8 else 6) * (len(best) - least + 1)), "at": [round(k[0], 1) for k in best], "victims": [k[2] for k in best], "a": 0, "b": 0,
                    "text": f"Dos {clock(round(best[0][0]))} aos {clock(round(best[-1][0]))}, {len(best)} abates seguidos: {crowd([k[2] for k in best])}."})

    # --- abates que valem sozinhos ---------------------------------------------------------------------------
    since, duel = Counter(), len(ours) == len(theirs) == 1
    for k in kills:
        t, killer, victim, helped = k
        run_of, since[victim] = since[victim], 0
        since[killer] += 1
        if killer != me or victim < 0:
            continue
        if run_of >= (6 if kind in ("aram", "solto") else 4) and kind != "arena":
            add("shut", "Acabou com a sequência", min(36, 13 + 3 * run_of - (6 if kind in ("aram", "solto") else 0)), [t], f"{champ(victim)} vinha de {run_of} abates sem morrer.", [victim])
        if duel:
            add("solo", "Ganhou o mano a mano", 26, [t], f"{champ(victim)} caiu no um contra um.", [victim])
        elif kind in ("rift", "antigo") and not helped and lived(t, 14) and not any(x is not k and abs(x[0] - t) < 14 for x in kills):
            add("solo", "Abate solo", 17, [t], f"{champ(victim)} caiu no mano a mano.", [victim])

    # --- lutas ---------------------------------------------------------------------------------------------------
    fights = []
    for k in kills:
        fights[-1].append(k) if fights and k[0] - fights[-1][-1][0] <= 12 else fights.append([k])
    for f in fights if kind != "arena" else []:
        a, b, my = f[0][0], f[-1][0], [k for k in f if part(k) and k[2] in theirs]
        won, lost = sum(k[2] in theirs for k in f), sum(k[2] in ours for k in f)
        if not my:
            continue
        ts, down = [k[0] for k in my], [k[2] for k in my]
        if kind == "aram":
            start = next(iter(pulse(a - 4, a - .1)[-1:]), None)
            left = next((p for p in pulse(a, b + 14) if p[2] == 1 and p[3] >= 2 and not p[4]), None)          # só você de pé, e pelo menos dois deles
            after = [k for k in kills if left and k[1] == me and left[0] - 1 <= k[0] <= left[0] + 25 and not any(left[0] <= d < k[0] for d in died)]
            if after and (len(after) >= 2 or lived(after[-1][0])):
                add("uphill", f"Sozinho contra {left[3]}", 14 + 7 * (min(5, left[3]) - 1) + 14 * (len(after) - 1) + 6 * lived(after[-1][0]), [k[0] for k in after],
                    f"Só sobrava você contra {left[3]}, e ainda deu para derrubar {crowd([k[2] for k in after])}{' e sair vivo' if lived(after[-1][0]) else ''}.", [k[2] for k in after])
            elif start and 2 <= start[2] < start[3] and won >= 2 and won - lost >= 1 and len(my) * 2 >= won:
                add("uphill", f"Luta ganha em {start[2]} contra {start[3]}", 14 + 8 * (start[3] - start[2]) + 2 * len(my) + 3 * (won - lost), ts,
                    f"Eram {start[2]} de vocês vivos contra {start[3]}, e a luta terminou {won} a {lost}, com você em {len(my)} {'abate' if len(my) == 1 else 'abates'}.", down)
        if len(theirs) >= 4 and len(my) >= 2 and any(o and a <= t <= b + 1 for t, o in log["aces"]):
            add("ace", "Ace", 12 if kind == "aram" else 28, ts, "O time deles inteiro no chão ao mesmo tempo.", down)
        if len(my) >= (5 if kind == "aram" else 4) and sum(k[1] == me for k in my) <= 1:
            add("all", f"Em {len(my)} dos {won} abates da luta" if len(my) < won else f"Em todos os {won} abates da luta", 20 + 7 * (len(my) - (5 if kind == "aram" else 3)), ts,
                "Teve a sua mão em " + ("todos eles." if len(my) == won else f"{len(my)} dos {won}."), down)

    # --- Arena: a sua dupla caiu, e a rodada continuou ---------------------------------------------------------------
    if kind == "arena":
        for run in runs(mine):
            fell = [k[0] for k in kills if k[2] in ours - {me} and 0 <= run[0][0] - k[0] <= ROUND]
            if len(ours) > 1 and len(fell) >= len(ours) - 1 and not any(min(fell) <= d < run[0][0] for d in died) and lived(run[-1][0]):          # caiu logo em seguida: a rodada foi deles
                add("uphill", "Virada depois de perder a dupla", 32 + 16 * (len(run) - 1), [k[0] for k in run], f"{'A sua dupla caiu' if len(ours) == 2 else 'O resto do seu time caiu'} antes, e você ainda derrubou {crowd([k[2] for k in run])}.", [k[2] for k in run])
        if place == 1 and kills and part(kills[-1]):
            add("clutch", "O lance do título", 48, [kills[-1][0]], f"O último abate da partida: {champ(kills[-1][2])} caiu, e a Arena ficou com você.", [kills[-1][2]], before=12)

    # --- objetivos -----------------------------------------------------------------------------------------------------
    for t, killer, what, stolen, elder in log["takes"]:
        if killer == me and stolen:
            the, score = ("o Dragão Ancião", 100) if elder else OBJECTIVES[what][1:]
            add("steal", f"Roubou {the}", score, [t], "O golpe final foi seu, na frente deles.", before=14)
    return merge(log, out)


def merge(log, plays):
    """Tudo o que aconteceu na mesma jogada vira um highlight só, com o melhor na frente e o resto de selo."""
    groups, out = [], []
    for p in sorted((p for p in plays if p["kind"] != "spree"), key=lambda p: p["a"]):
        g = next((g for g in groups if p["a"] <= max(x["b"] for x in g) + 2), None)
        g.append(p) if g else groups.append([p])
    for g in groups:
        g.sort(key=lambda p: -p["score"])
        top, seen = g[0], {g[0]["title"]}
        tags = [p["title"] for p in g[1:] if not (p["title"] in seen or seen.add(p["title"]))]
        a, b = min(p["a"] for p in g), max(p["b"] for p in g)
        if b - a > 50:                                 # no ARAM uma luta emenda na outra: fica o miolo do lance principal
            a, b = max(a, top["a"] - 4), min(b, top["b"] + 4)
        text = f"Aos {clock(round(top['at'][0]))}. {top['text']}" + "".join(" " + p["short"] for p in g[1:] if p["kind"] in ("uphill", "steal", "shut", "thin") and p["kind"] != top["kind"])
        out.append(pack(log, top, round(top["score"] + .3 * sum(p["score"] for p in g[1:])), tags, text, list(dict.fromkeys(v for p in g for v in p["victims"])), [[round(a), round(b)]], sorted({t for p in g for t in p["at"]})))
    for p in plays:
        if p["kind"] == "spree":                       # a sequência inteira: um corte por abate, sem repetir os colados
            cuts = []
            for t in p["at"]:
                if cuts and t - 6 <= cuts[-1][1] + 2:
                    cuts[-1][1] = round(t + 4)
                else:
                    cuts.append([round(max(0, t - 6)), round(t + 4)])
            out.append(pack(log, p, round(p["score"]), [], p["text"], list(dict.fromkeys(p["victims"])), cuts, p["at"]))
    return sorted((h for h in out if h["score"] >= FLOOR), key=lambda h: -h["score"])[:MOST]


def pack(log, top, score, tags, text, victims, cuts, at):
    return {"t": round(at[0]), "kind": top["kind"], "group": GROUP.get(top["kind"], "abates"), "title": top["title"], "tags": tags[:4], "score": score, "tier": letter(score), "text": text,
            "victims": [log["people"][v][0] for v in victims], "cuts": cuts, "at": at, "x": None, "y": None, "stage": stage(log, cuts)}


def stage(log, cuts):
    """Os lances do trecho, para a lista ao lado do vídeo. Mapa aqui não existe: o jogo não diz onde ninguém estava."""
    near, ours = lambda t: any(a - 1 <= t <= b + 1 for a, b in cuts), friends(log)
    kills = [k for k in log["kills"] if near(k[0])]
    seen = {i for k in kills for i in (k[1], k[2], *k[3]) if i >= 0} | {log["me"]}
    return {"flat": True, "me": log["me"] + 1, "seats": {str(i + 1): [log["people"][i][0], "", i in ours or i == log["me"]] for i in sorted(seen)},
            "kills": [[t, 0, 0, v + 1, k + 1, [i + 1 for i in a]] for t, k, v, a in kills], "downs": [[t, 0, 0, own, what] for t, what, own in log["downs"] if near(t)],
            "takes": [[t, 0, 0, OBJECTIVES[n][0] if not elder else "ELDER", k in ours] for t, k, n, _, elder in log["takes"] if near(t)]}
