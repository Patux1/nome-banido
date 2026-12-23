"""A trajetória do seu elo, sempre com o nome e o PDL que a Riot dá.

São três fontes. O que o cliente do LoL mostra depois de cada partida fica guardado aqui. O OP.GG anota de tempos em tempos o elo do seu perfil
público, e também tem como cada temporada passada terminou. Onde não existe nem um nem outro, sobra uma estimativa pelas vitórias e derrotas, que
a tela desenha tracejada e chama de estimativa.
"""
import time
import urllib.parse

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
APEX = ["MASTER", "GRANDMASTER", "CHALLENGER"]
DIVS = ["IV", "III", "II", "I"]
QUEUES = {"RANKED_SOLO_5x5": 420, "RANKED_FLEX_SR": 440}
STEP = 20                                               # PDL de uma partida comum, enquanto não há medida sua
SHOW = 120
REGION = {"BR1": "BR", "NA1": "NA", "EUW1": "EUW", "EUN1": "EUNE", "KR": "KR", "LA1": "LAN", "LA2": "LAS", "OC1": "OCE", "TR1": "TR", "RU": "RU", "JP1": "JP",
          "SG2": "SEA", "PH2": "SEA", "TH2": "SEA", "TW2": "TW", "VN2": "VN", "ME1": "ME"}


def total(tier, div, lp):
    """O elo em uma escala só: 100 por divisão, 400 por elo. De Mestre para cima não tem divisão, só PDL."""
    if tier in APEX:
        return 2800 + (lp or 0)
    return TIERS.index(tier) * 400 + (DIVS.index(div) if div in DIVS else 0) * 100 + (lp or 0)


def named(v):
    """O caminho de volta: (elo, divisão, PDL)."""
    v = max(0, round(v))
    if v >= 2800:
        return "MASTER", None, v - 2800
    return TIERS[v // 400], DIVS[v % 400 // 100], v % 100


def note(db, who, ranks, now=None):
    """Guarda o elo de agora se ele mudou desde a última vez."""
    for r in ranks or []:
        if r.get("queueType") not in QUEUES or r.get("tier") not in TIERS + APEX:
            continue
        row = (r["tier"], r["rank"] if r["rank"] in DIVS else None, r.get("leaguePoints") or 0, r.get("wins"), r.get("losses"))
        last = db.one("SELECT tier,div,lp,wins,losses FROM elo WHERE who=? AND queue=? AND src='lol' ORDER BY ts DESC LIMIT 1", who, r["queueType"])
        if not last or tuple(last) != row:
            db.run("INSERT OR REPLACE INTO elo(who,queue,ts,src,tier,div,lp,wins,losses) VALUES(?,?,?,'lol',?,?,?,?,?)", who, r["queueType"], int(now or time.time()), *row)


def carry(db, who):
    """Quem já usava o app antes de ele anotar o elo: aproveita o da última leitura, que é de logo depois da última partida guardada."""
    last = db.one("SELECT MAX(ts / 1000 + duration) t FROM mine")
    if last and last["t"]:
        note(db, who, db.get("rank"), last["t"] + 60)


def region(db):
    r = db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")
    return REGION.get(r["match_id"].split("_")[0]) if r else None


def fetch(svc):
    """O que o OP.GG tem do seu perfil: as temporadas passadas, o pico desta, e os últimos pontos anotados, que entram na sua linha."""
    who, rid, reg = svc.db.get("owner"), svc.db.get("riot_id") or "", region(svc.db)
    if "#" not in rid or not reg:
        return {"past": [], "peak": None, "link": None}
    d = svc.gg.ladder(reg, *rid.split("#", 1))
    for ts, tier, div, lp in d["marks"]:
        near = svc.db.one("SELECT 1 FROM elo WHERE who=? AND queue='RANKED_SOLO_5x5' AND src='lol' AND ABS(ts-?)<5400 LIMIT 1", who, ts)
        if not near:                                    # o cliente do LoL já contou essa parte, e conta melhor
            svc.db.run("INSERT OR IGNORE INTO elo(who,queue,ts,src,tier,div,lp) VALUES(?,'RANKED_SOLO_5x5',?,'opgg',?,?,?)", who, ts, tier, div, lp)
    return {"past": d["past"], "peak": d["peak"], "link": None if d.get("known", True) else f"https://op.gg/lol/summoners/{reg.lower()}/{urllib.parse.quote(rid.replace('#', '-'))}"}


def gains(marks, games):
    """Quanto você ganha por vitória e perde por derrota, pelas partidas em que deu para medir."""
    up, down = [], []
    for a, b in zip(marks, marks[1:]):
        if a["n"] is None or b["n"] is None or b["n"] - a["n"] != 1:
            continue
        inside = [g for g in games if a["ts"] < g["ts"] <= b["ts"]]
        d = b["v"] - a["v"]
        if len(inside) == 1 and 0 < abs(d) < 60 and (d > 0) == bool(inside[0]["win"]):
            inside[0]["gain"] = d
            (up if d > 0 else down).append(abs(d))
    mean = lambda l: sum(l) / len(l) if len(l) > 2 else STEP
    return mean(up), mean(down)


def path(svc, queue="RANKED_SOLO_5x5"):
    """A linha: um passo por partida, preso aos elos conhecidos."""
    who = svc.db.get("owner")
    if not svc.db.one("SELECT 1 FROM elo WHERE who=? LIMIT 1", who):
        carry(svc.db, who)
    marks = [{"ts": r["ts"], "v": total(r["tier"], r["div"], r["lp"]), "at": (r["tier"], r["div"], r["lp"]), "n": r["wins"] + r["losses"] if r["wins"] is not None and r["losses"] is not None else None}
             for r in svc.db.all("SELECT * FROM elo WHERE who=? AND queue=? ORDER BY ts", who, queue) if r["tier"] in TIERS + APEX]
    games = [{"ts": r["ts"] // 1000 + (r["duration"] or 0), "win": r["win"], "champ": r["champ"], "match": r["match_id"], "gain": None}
             for r in svc.db.all("SELECT match_id,ts,duration,win,champ FROM mine WHERE queue=? ORDER BY ts", QUEUES[queue])]
    out = {"queue": queue, "queues": [q for q in QUEUES if svc.db.one("SELECT 1 FROM elo WHERE who=? AND queue=? LIMIT 1", who, q)], "points": [], "now": None}
    if not marks:
        return out
    won, lost = gains(marks, games)
    step = lambda g: g["gain"] or (won if g["win"] else -lost)
    pts, first = [], marks[0]

    def add(g, v, real=None, cut=False):
        tier, div, lp = real["at"] if real else named(v)
        pts.append({"ts": g["ts"], "v": round(v), "tier": tier, "div": div, "lp": lp, "real": bool(real), "cut": cut, "win": g.get("win"), "champ": g.get("champ"), "match": g.get("match"), "gain": g.get("gain")})

    before = [g for g in games if g["ts"] <= first["ts"]]       # antes do primeiro elo conhecido: de trás para a frente
    v, back = first["v"], []
    for g in reversed(before):
        back.append((g, v))
        v = max(0, v - step(g))
    for k, (g, v) in enumerate(reversed(back)):
        add(g, v, first if k == len(back) - 1 else None)
    if not before:
        add({"ts": first["ts"]}, first["v"], first)
    for a, b in zip(marks, marks[1:]):
        inside = [g for g in games if a["ts"] < g["ts"] <= b["ts"]]
        if not inside:
            if b["v"] != a["v"]:
                add({"ts": b["ts"]}, b["v"], b, cut=abs(b["v"] - a["v"]) > 200)
            continue
        guess, v = [], a["v"]
        for g in inside:
            v += step(g)
            guess.append(v)
        rest = b["v"] - guess[-1]
        jump = abs(rest) > 60 + 15 * len(inside) and (b["n"] is None or a["n"] is None or b["n"] - a["n"] <= len(inside) + 1 or b["n"] < a["n"])          # virou a temporada: não é partida que explica
        for k, (g, v) in enumerate(zip(inside, guess)):
            end = k == len(inside) - 1
            add(g, b["v"] if end else max(0, v if jump else v + rest * (k + 1) / len(inside)), b if end else None, cut=jump and end)
    v = marks[-1]["v"]
    for g in [g for g in games if g["ts"] > marks[-1]["ts"]]:         # terminou agora, e o cliente ainda não mostrou o elo novo
        v = max(0, v + step(g))
        add(g, v)
    last = marks[-1]
    out.update(points=pts[-SHOW:], now={"tier": last["at"][0], "div": last["at"][1], "lp": last["at"][2], "v": last["v"]}, measured=won != STEP or lost != STEP, up=round(won), down=round(lost))
    return out
