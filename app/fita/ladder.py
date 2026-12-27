"""A sua temporada em duas linhas, só com o que a Riot mostrou.

O elo e o PDL são os que o cliente do LoL mostra depois de cada partida, e ficam guardados aqui. Do que veio antes do app, o cliente não guarda o elo, mas
guarda o resultado: daí sai o saldo de vitórias da temporada, partida a partida. Do OP.GG vem como cada temporada passada terminou. O app não calcula elo:
onde ninguém anotou, a linha de PDL não tem ponto.
"""
import bisect
import time
import urllib.parse

from . import board

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
APEX = ["MASTER", "GRANDMASTER", "CHALLENGER"]
DIVS = ["IV", "III", "II", "I"]
QUEUES = {"RANKED_SOLO_5x5": 420, "RANKED_FLEX_SR": 440}
SHOW = 1500                                      # uma temporada inteira de quem joga muito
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


# --- as partidas de antes do app ---------------------------------------------------------
SCAN = 3                                         # muda quando a leitura do histórico melhora, e aí ela é refeita uma vez
YEAR = 365 * 86400


def floor(now=None):
    """Desde quando ler: 1º de janeiro. No começo do ano, a temporada que interessa ainda pode ser a que está acabando."""
    day = time.localtime(now)
    return int(time.mktime((day.tm_year - (day.tm_yday < 45), 1, 1, 0, 0, 0, 0, 0, -1)))


def read(db, who, near=False):
    """O histórico desta temporada já foi lido até o fim nesta conta? Com `near`, também o elo das últimas partidas."""
    was = db.get("climb:" + (who or "")) or {}
    return was.get("v") == SCAN and was.get("since") == floor() and (not near or "near" in was)


def keep(db, who, games):
    """Guarda o resultado de cada ranqueada que aparece no histórico do cliente. Remake fica de fora, porque a Riot também não conta. O placar de todas vai para `board`."""
    board.keep(db, who, games)
    rows = []
    for g in games:
        ids = {i.get("participantId"): (i.get("player") or {}).get("puuid") for i in g.get("participantIdentities") or []}
        l = g.get("participants") or []
        p = next((p for p in l if ids.get(p.get("participantId")) == who), None) or (l[0] if len(l) == 1 else None)        # no histórico só vem a linha de quem está na conta
        s = (p or {}).get("stats") or {}
        if g.get("queueId") in QUEUES.values() and "win" in s and not s.get("gameEndedInEarlySurrender") and (g.get("gameDuration") or 0) >= 300:
            rows.append((who, f"{g.get('platformId', 'LOL')}_{g['gameId']}", g["queueId"], g["gameCreation"] // 1000 + g["gameDuration"], p["championId"], int(bool(s["win"])),
                         s.get("kills"), s.get("deaths"), s.get("assists")))
    if rows:
        with db.write:
            db.conn.executemany("INSERT OR REPLACE INTO games VALUES(?,?,?,?,?,?,?,?,?)", rows)
            db.conn.commit()


def climb(svc, job=None):
    """Lê no cliente do LoL as ranqueadas desde o começo da temporada, e o placar das outras até um ano antes. É uma vez por conta: dali em diante, cada partida nova já vem na sincronização."""
    db, who, since = svc.db, svc.client.me()["puuid"], floor()
    if not read(db, who):
        was, past = db.get("climb:" + who) or {}, False
        for block in svc.client.blocks(80):
            (board.keep if past else keep)(db, who, block)          # antes desta temporada, só o placar: o gráfico de elo não mistura temporadas
            if job:
                job.done = db.one("SELECT COUNT(*) n FROM games WHERE who=? AND ts>=?", who, since)["n"]
            last = min(g["gameCreation"] for g in block) // 1000
            past = past or last < since
            if last < since - YEAR:
                break
        db.set("climb:" + who, dict({k: was[k] for k in ("near", "tries") if k in was}, v=SCAN, since=since, at=int(time.time())))      # o elo de antes do app se pede uma vez só: depois ele some da lista do OP.GG
    if who == db.get("owner") and not read(db, who, near=True):
        was = db.get("climb:" + who)
        try:
            was["near"] = near(svc)
        except Exception as e:                                  # o OP.GG fora do ar, ou com outro formato: tenta mais duas vezes, com calma. A temporada já está guardada
            print(f"! o OP.GG não deu o elo das últimas partidas: {e!r}")
            was["tries"] = was.get("tries", 0) + 1
            if was["tries"] > 2:
                was["near"] = None
        db.set("climb:" + who, was)


def near(svc):
    """O elo das últimas partidas de antes do app, que o OP.GG anotou. A lista dele só vai até a vigésima. Devolve quantas entraram na linha de PDL."""
    db, who, rid, reg = svc.db, svc.db.get("owner"), svc.db.get("riot_id") or "", region(svc.db)
    if "#" not in rid or not reg:
        return 0
    first = db.one("SELECT MIN(ts) t FROM elo WHERE who=? AND queue='RANKED_SOLO_5x5' AND src='lol'", who)["t"] or time.time()
    return settle(db, who, svc.gg.near(reg, *rid.split("#", 1), until=first + 120))[0]


def settle(db, who, rows):
    """Transforma as partidas do OP.GG em pontos: {quando, elo, vitórias e derrotas até ali}. Devolve quantos ficaram e o jeito que a conta fechou.

    O OP.GG anota o elo quando lê a partida, e isso pode ser antes ou depois de os pontos dela entrarem. O app descobre qual dos dois olhando os
    resultados: depois de uma vitória o elo sobe, depois de uma derrota ele cai. Quando várias partidas foram lidas de uma vez, todas ficam com o mesmo
    elo, e só a última delas vale. O que contradiz os resultados fica de fora."""
    q = "RANKED_SOLO_5x5"
    if not rows:
        return 0, [0, 0]                                        # nada novo: o que já está na linha fica
    first = db.one("SELECT ts,wins,losses FROM elo WHERE who=? AND queue=? AND src='lol' AND wins IS NOT NULL ORDER BY ts LIMIT 1", who, q)
    until = first["ts"] if first else time.time()
    rows = sorted(r for r in rows if r[0] + r[1] <= until + 120)
    known = [r[4] in TIERS + APEX and r[6] is not None for r in rows]
    v = [total(r[4], r[5], r[6]) if ok else None for r, ok in zip(rows, known)]
    fits = lambda shift: [(v[i + 1] > v[i]) == bool(rows[i + shift][3]) for i in range(len(rows) - 1) if known[i] and known[i + 1] and v[i + 1] != v[i]]
    share = lambda l: sum(l) / len(l) if l else 0
    after, before = share(fits(1)), share(fits(0))
    late = after >= before                                      # o elo anotado já conta a própria partida
    marks, w, l = [], first["wins"] if first else None, first["losses"] if first else None
    for i in range(len(rows) - 1, -1, -1):                      # de trás para a frente, descontando cada resultado do total que o cliente mostrou
        r, src = rows[i], rows[i] if late else rows[i - 1] if i else None
        if w is not None and not late:
            w, l = w - r[3], l - (not r[3])
        if w is not None and min(w, l) < 0:
            w = l = None                                        # a lista deles tem mais partidas do que o cliente contou: daqui para trás, sem total
        if known[i]:
            marks.append({"ts": r[0] + r[1] if late else r[0], "v": v[i], "at": r[4:7], "w": w, "l": l, "champ": src and src[2], "win": src and src[3], "i": i})
        if w is not None and late:
            w, l = w - r[3], l - (not r[3])
    marks.reverse()
    out = []
    for m, nxt in zip(marks, [*marks[1:], None]):
        if nxt and nxt["v"] == m["v"]:
            continue                                            # lidas de uma vez só: vale a última
        if out:
            won = {rows[k][3] for k in (range(out[-1]["i"] + 1, m["i"] + 1) if late else range(out[-1]["i"], m["i"]))}
            if won == {1} and m["v"] < out[-1]["v"] or won == {0} and m["v"] > out[-1]["v"]:
                continue                                        # só vitórias e o elo caiu, ou o contrário: esta anotação é de outra hora
            if m["i"] - out[-1]["i"] != 1:                      # junta mais de uma partida: não dá para pôr na conta de um campeão só
                m = dict(m, champ=None, win=None)
        out.append(m)
    if max(after, before) < .6 and len(out) > 12:
        return 0, [round(after, 2), round(before, 2)]           # não bate com os resultados: melhor não mostrar
    with db.write:
        db.run("DELETE FROM elo WHERE who=? AND queue=? AND src='jogo'", who, q)
        for m in out:
            db.run("INSERT OR IGNORE INTO elo(who,queue,ts,src,tier,div,lp,wins,losses,champ,win) VALUES(?,?,?,'jogo',?,?,?,?,?,?,?)", who, q, m["ts"], m["at"][0],
                   m["at"][1] if m["at"][1] in DIVS else None, m["at"][2], m["w"], m["l"], m["champ"], m["win"])
    return len(out), [round(after, 2), round(before, 2)]


def run(db, who, queue):
    """O saldo de vitórias, partida a partida. O cliente do LoL diz quantas vitórias e derrotas você tem na temporada: descontando os resultados de trás para
    a frente, sai a conta exata depois de cada partida, mesmo quando ele não lista mais as primeiras. Quando ela chega a 0 a 0, a temporada começou ali."""
    l = {r["match_id"]: {"ts": r["ts"], "champ": r["champ"], "win": r["win"], "kda": [r["k"], r["d"], r["a"]], "match": None, "new": False}
         for r in db.all("SELECT * FROM games WHERE who=? AND queue=?", who, QUEUES[queue])}
    for r in db.all("SELECT match_id,ts,duration,champ,win FROM mine WHERE queue=?", QUEUES[queue]):
        l.setdefault(r["match_id"], {"ts": r["ts"] // 1000 + (r["duration"] or 0), "champ": r["champ"], "win": r["win"], "kda": None, "new": False})["match"] = r["match_id"]
    l, ends = sorted(l.values(), key=lambda g: g["ts"]), []
    for m in db.all("SELECT ts,wins,losses FROM elo WHERE who=? AND queue=? AND src='lol' AND wins IS NOT NULL ORDER BY ts", who, queue):
        if ends and m["wins"] + m["losses"] >= sum(ends[-1][1:]):
            ends.pop()                                          # só a última contagem de cada temporada interessa
        ends.append(tuple(m))
    hi = len(l)
    for ts, w, d in reversed(ends):
        i = next((i for i in range(hi, 0, -1) if l[i - 1]["ts"] <= ts + 120), 0)
        a, b = w, d
        for g in l[i:hi]:                                       # partidas depois da última contagem
            a, b = a + g["win"], b + (not g["win"])
            g.update(v=a - b, w=a, l=b)
        while i and min(w - l[i - 1]["win"], d - (not l[i - 1]["win"])) >= 0:
            i -= 1
            l[i].update(v=w - d, w=w, l=d)
            w, d = w - l[i]["win"], d - (not l[i]["win"])
        if i < hi:
            l[i]["new"] = i > 0 or w + d == 0
        hi = i
    if ends:
        return l[hi:]                                           # o que sobra é de temporada que o app não viu, e dela não se sabe a conta
    v = 0
    for g in l:                                                 # nenhuma contagem: o saldo começa na primeira partida conhecida
        v += 1 if g["win"] else -1
        g.update(v=v, w=None, l=None)
    return l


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
    rows = [r for r in svc.db.all("SELECT * FROM elo WHERE who=? AND queue=? ORDER BY ts", who, queue) if r["tier"] in TIERS + APEX]
    per = [r["ts"] for r in rows if r["src"] == "jogo"]
    if per:                                                   # com o elo partida a partida, as anotações soltas do perfil não acrescentam nada
        rows = [r for r in rows if r["src"] != "opgg" or not per[0] - 86400 < r["ts"] < per[-1] + 86400]
    marks = [{"ts": r["ts"], "v": total(r["tier"], r["div"], r["lp"]), "at": (r["tier"], r["div"], r["lp"]), "w": r["wins"], "n": r["wins"] + r["losses"] if None not in (r["wins"], r["losses"]) else None,
              "champ": r["champ"], "win": r["win"]} for r in rows]
    games = [{"ts": r["ts"] // 1000 + (r["duration"] or 0), "win": r["win"], "champ": r["champ"], "match": r["match_id"]}
             for r in svc.db.all("SELECT match_id,ts,duration,win,champ FROM mine WHERE queue=? ORDER BY ts", QUEUES[queue])]
    out = {"queue": queue, "queues": [q for q in QUEUES if svc.db.one("SELECT 1 FROM elo WHERE who=? AND queue=? LIMIT 1", who, q)], "points": [], "now": None}
    if not marks:
        return out
    l = run(svc.db, who, queue)[-SHOW:]
    when = [g["ts"] for g in l]
    for m in marks:                                           # o elo oficial entra na partida que levou até ele
        k = bisect.bisect(when, m["ts"] + 120) - 1
        if k >= 0:
            l[k]["at"] = m["at"]
    out.update(run=l, read=read(svc.db, who))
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
        if not g and b["champ"] and a and not inside and (won, lost) in ((0, 0), (1, 0) if b["win"] else (0, 1)):         # de antes do app: só o campeão e o resultado
            g = {"win": b["win"], "champ": b["champ"]}
            won, lost = (1, 0) if b["win"] else (0, 1)
        d = b["v"] - a["v"] if a and not new else None
        tier, div, lp = b["at"]
        pts.append({"ts": b["ts"], "v": b["v"], "tier": tier, "div": div, "lp": lp, "new": new, "won": max(0, won), "lost": max(0, lost), "delta": d,
                    "win": g.get("win"), "champ": g.get("champ"), "match": g.get("match")})
    last = marks[-1]
    out.update(points=pts[-SHOW:], now={"tier": last["at"][0], "div": last["at"][1], "lp": last["at"][2], "v": last["v"]})
    return out
