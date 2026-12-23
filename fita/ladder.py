"""A trajetória do seu elo, só com o que a Riot mostrou.

São duas fontes. O elo e o PDL que o cliente do LoL mostra depois de cada partida ficam guardados aqui. O OP.GG anota de tempos em tempos o elo do
seu perfil público, e também tem como cada temporada passada terminou. Onde não existe nem um nem outro, o gráfico não tem ponto: o app não calcula elo.
"""
import time
import urllib.parse

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
APEX = ["MASTER", "GRANDMASTER", "CHALLENGER"]
DIVS = ["IV", "III", "II", "I"]
QUEUES = {"RANKED_SOLO_5x5": 420, "RANKED_FLEX_SR": 440}
SHOW = 500                                       # uma temporada inteira de quem joga muito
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


def renewed(a, b):
    """A temporada virou entre estes dois elos? A contagem de partidas volta para o zero. Quando ela não veio, sobra o tombo na virada do ano."""
    if None not in (a["n"], b["n"]):
        return b["n"] < a["n"]
    return a["v"] - b["v"] > 200 and time.localtime(a["ts"]).tm_year != time.localtime(b["ts"]).tm_year


def path(svc, queue="RANKED_SOLO_5x5"):
    """Um ponto para cada elo que a Riot mostrou, com as partidas que levaram até ele. `new` marca o primeiro de uma temporada."""
    who = svc.db.get("owner")
    if not svc.db.one("SELECT 1 FROM elo WHERE who=? LIMIT 1", who):
        carry(svc.db, who)
    marks = [{"ts": r["ts"], "v": total(r["tier"], r["div"], r["lp"]), "at": (r["tier"], r["div"], r["lp"]), "w": r["wins"], "n": r["wins"] + r["losses"] if None not in (r["wins"], r["losses"]) else None}
             for r in svc.db.all("SELECT * FROM elo WHERE who=? AND queue=? ORDER BY ts", who, queue) if r["tier"] in TIERS + APEX]
    games = [{"ts": r["ts"] // 1000 + (r["duration"] or 0), "win": r["win"], "champ": r["champ"], "match": r["match_id"]}
             for r in svc.db.all("SELECT match_id,ts,duration,win,champ FROM mine WHERE queue=? ORDER BY ts", QUEUES[queue])]
    out = {"queue": queue, "queues": [q for q in QUEUES if svc.db.one("SELECT 1 FROM elo WHERE who=? AND queue=? LIMIT 1", who, q)], "points": [], "now": None}
    if not marks:
        return out
    same = lambda a, b: a["at"] == b["at"] and (None in (a["n"], b["n"]) or a["n"] == b["n"])           # o mesmo elo lido duas vezes
    marks = [b for a, b in zip([None, *marks], marks) if not a or not same(a, b)]
    pts = []
    for a, b in zip([None, *marks], marks):
        # o primeiro elo só diz respeito à partida que tinha acabado de terminar
        inside = [g for g in games if a["ts"] < g["ts"] <= b["ts"]] if a else [g for g in games if b["ts"] - 1800 < g["ts"] <= b["ts"]][-1:]
        new = bool(a) and renewed(a, b)
        won = sum(bool(g["win"]) for g in inside)
        lost = len(inside) - won
        if a and None not in (a["n"], b["n"]):                    # o cliente conta até as partidas que o app não viu
            base = (0, 0) if new else (a["w"], a["n"] - a["w"])
            won, lost = b["w"] - base[0], b["n"] - b["w"] - base[1]
        g = inside[-1] if len(inside) == 1 and (won, lost) == ((1, 0) if inside[-1]["win"] else (0, 1)) else {}
        d = b["v"] - a["v"] if a and not new else None
        tier, div, lp = b["at"]
        pts.append({"ts": b["ts"], "v": b["v"], "tier": tier, "div": div, "lp": lp, "new": new, "won": max(0, won), "lost": max(0, lost), "delta": d,
                    "win": g.get("win"), "champ": g.get("champ"), "match": g.get("match")})
    last = marks[-1]
    out.update(points=pts[-SHOW:], now={"tier": last["at"][0], "div": last["at"][1], "lp": last["at"][2], "v": last["v"]})
    return out
