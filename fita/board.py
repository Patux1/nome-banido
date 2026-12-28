"""Todas as partidas da conta, de qualquer modo: ranqueada, normal, ARAM, Arena e o que mais aparecer no histórico do cliente do LoL.

Aqui fica só o placar de cada uma, que é o que o próprio histórico já traz, e por isso ele chega inteiro em segundos. A análise do coach continua sendo só do
Rift, nas filas marcadas em Ajustes, e nada daqui entra nas médias, no estilo ou no gráfico de elo.
"""
import json
import time
from collections import Counter

from . import modes, tens
from .arena import MODE as ARENA
from .cards import MODE as CHAOS
from .client import ClientClosed, ClientError
from .db import pack, unpack
from .modes import KINDS

QUEUES = {420: "solo", 440: "flex", 400: "normal", 430: "normal", 490: "normal", 480: "normal", 700: "clash", 720: "clash"}
MODES = {"ARAM": "aram", CHAOS: "caos", ARENA: "arena", "URF": "urf", "ARURF": "urf", "SNOWURF": "urf", "PRACTICETOOL": "treino", "SWIFTPLAY": "normal"}
NAMES = {430: "Escolha às Cegas", 480: "Jogo Dinâmico", 490: "Jogo Rápido", 720: "Clash no ARAM", 0: "Personalizada"}          # os nomes que o cliente usa em português
BOTS = (*range(830, 860), *range(870, 900), 31, 32, 33, 52)
OPEN = f"mode NOT IN ({','.join(repr(m) for m in modes.BARRED)})"          # a Riot não quer estes em aplicativo: o que já estava guardado fica no banco e não aparece
COLS = "who,match_id,queue,mode,ts,duration,champ,win,early,k,d,a,cs,gold,dmg,level,place,items,spells,cards"


def kind(queue, mode):
    """Em que filtro a partida entra."""
    return "bots" if queue in BOTS else QUEUES.get(queue) or MODES.get(mode) or "outros"


def title(queue, mode, named={}):
    """O nome da fila, para a linha da partida. O dos modos de evento é o que o cliente deu."""
    k = kind(queue, mode)
    known = modes.TABLE.get(mode) if mode not in ("CLASSIC", "") else None
    return NAMES.get(queue) or k == "outros" and (named.get(str(queue)) or known and known.name) or ("Outro modo" if k == "outros" else KINDS[k])


def learn(svc):
    """Modo de evento vem e vai, com número novo a cada vez: o nome dele sai do próprio cliente, no idioma do jogo, e fica guardado."""
    named = svc.db.get("queue_names") or {}
    seen = [(r["queue"], r["mode"]) for r in svc.db.all(f"SELECT DISTINCT queue, mode FROM board WHERE {OPEN}")]
    want = {str(q) for q, m in seen if q not in NAMES and kind(q, m) == "outros"} - set(named)
    if any(kind(q, m) in ("caos", "arena") for q, m in seen):
        svc.cards.refresh()                                       # as cartas que você escolheu aparecem com nome e ícone
    for path in ("/lol-game-queues/v1/queues", "/lol-game-data/assets/v1/queues.json") if want else ():
        try:
            l = svc.client.get(path) or []
        except ClientError:
            continue
        for q in [dict(q, id=i) for i, q in l.items()] if isinstance(l, dict) else l:          # a lista já foi um dicionário, em versões antigas
            name = next((q[k].strip() for k in ("description", "shortName", "name") if isinstance(q.get(k), str) and q[k].strip()), "")
            if str(q.get("id")) in want and name:
                named[str(q["id"])] = name[:40]
                want.discard(str(q["id"]))
        svc.db.set("queue_names", named)
        if not want:
            break


def score(p):
    """O que interessa da linha de um jogador, no formato do cliente."""
    s = p.get("stats") or {}
    n = lambda k: s.get(k) or 0
    champ = p.get("championId") or 0                              # no Clássico, os campeões têm o número de sempre mais 60 mil
    return {"champ": champ - 60000 if champ > 60000 else champ, "win": bool(s.get("win")), "k": n("kills"), "d": n("deaths"), "a": n("assists"), "cs": n("totalMinionsKilled") + n("neutralMinionsKilled"), "gold": n("goldEarned"),
            "dmg": n("totalDamageDealtToChampions"), "level": n("champLevel"), "place": n("subteamPlacement"), "team": n("playerSubteamId"), "items": [n(f"item{i}") for i in range(7)],
            "spells": [p.get("spell1Id") or 0, p.get("spell2Id") or 0], "cards": [s[f"playerAugment{i}"] for i in range(1, 7) if s.get(f"playerAugment{i}")]}


def keep(db, who, games):
    """Guarda o placar de cada partida de um bloco do histórico. Uma partida não muda depois que acaba: a que já está aqui fica como está."""
    rows = []
    for g in games:
        if g.get("gameMode") in modes.BARRED:
            continue
        try:
            rows.append(row(who, g))
        except (KeyError, TypeError, ValueError, AttributeError) as e:          # uma linha estranha não pode parar a sincronização
            print(f"! partida {g.get('gameId')} com placar estranho, pulei: {e!r}")
    rows = [r for r in rows if r]
    if rows:
        with db.write:
            db.conn.executemany(f"INSERT OR IGNORE INTO board({COLS}) VALUES({','.join('?' * 20)})", rows)
            db.conn.commit()


def row(who, g):
    """A sua linha de uma partida do histórico, na ordem de COLS. None se ela não tem resultado."""
    ids = {i.get("participantId"): (i.get("player") or {}).get("puuid") for i in g.get("participantIdentities") or []}
    l = g.get("participants") or []
    p = next((p for p in l if ids.get(p.get("participantId")) == who), None) or (l[0] if len(l) == 1 else None)          # no histórico só vem a linha de quem está na conta
    if not p or "win" not in (p.get("stats") or {}) or not g.get("gameId") or not g.get("gameCreation"):
        return None
    x, early = score(p), bool(p["stats"].get("gameEndedInEarlySurrender")) or (g.get("gameDuration") or 0) < 240
    return (who, f"{g.get('platformId', 'LOL')}_{g['gameId']}", int(g.get("queueId") or 0), g.get("gameMode") or "", int(g["gameCreation"]), int(g.get("gameDuration") or 0), x["champ"], int(x["win"]), int(early),
            x["k"], x["d"], x["a"], x["cs"], x["gold"], x["dmg"], x["level"], x["place"], json.dumps(x["items"]), json.dumps(x["spells"]), json.dumps(x["cards"]))


def line(svc, r, named={}):
    """Uma partida, do jeito que a tela desenha."""
    return {"id": r["match_id"], "ts": r["ts"], "kind": kind(r["queue"], r["mode"]), "name": title(r["queue"], r["mode"], named), "champ": r["champ"], "win": bool(r["win"]), "early": bool(r["early"]),
            "kda": [r["k"], r["d"], r["a"]], "cs": r["cs"], "gold": r["gold"], "dmg": r["dmg"], "duration": r["duration"], "place": r["place"] or None, "items": json.loads(r["items"] or "[]"),
            "cards": svc.cards.hand(r["champ"], json.loads(r["cards"] or "[]"), r["mode"] == CHAOS, r["mode"] == ARENA)}


def told(svc, r):
    """A linha de uma partida que o coach analisou antes de o app guardar o placar de todas: vale o que a análise sabe."""
    x = svc.report(r["match_id"])
    return dict(match_id=r["match_id"], queue=r["queue"], mode="CLASSIC", ts=r["ts"], duration=r["duration"], champ=r["champ"], win=r["win"], early=0, k=x["kda"][0], d=x["kda"][1], a=x["kda"][2], cs=x["cs"],
                gold=0, dmg=0, level=0, place=0, items=json.dumps(x["items"]), cards="[]")


def view(svc, want="", size=40):
    """{kinds: quantas de cada modo, rows: as mais novas do filtro, sum: o resumo dele}. As que o coach analisou vêm marcadas em `deep`."""
    db, who, named = svc.db, svc.db.get("owner"), svc.db.get("queue_names") or {}
    deep = {r["match_id"]: r for r in db.all("SELECT match_id, ts, queue, champ, win, duration FROM mine")}
    l = [dict(r) for r in db.all(f"SELECT {COLS} FROM board WHERE who=? AND {OPEN}", who)]
    l += [told(svc, deep[mid]) for mid in deep.keys() - {r["match_id"] for r in l}]
    l.sort(key=lambda r: -r["ts"])
    count = Counter(kind(r["queue"], r["mode"]) for r in l)
    want = want if want in count else ""
    some = [r for r in l if not want or kind(r["queue"], r["mode"]) == want]
    real, champs = [r for r in some if not r["early"]], {}
    for r in real:
        champs.setdefault(r["champ"], []).append(bool(r["win"]))
    add = lambda k: sum(r[k] for r in real)
    high = {p["match_id"]: len(json.loads(p["data"])["high"]) for p in db.all("SELECT match_id, data FROM plays WHERE who=?", who)}
    return {"kind": want, "kinds": [[k, t, count[k]] for k, t in KINDS.items() if count[k]], "total": len(l), "of": len(some), "rows": [dict(line(svc, r, named), deep=r["match_id"] in deep, high=high.get(r["match_id"], 0), **({} if r["match_id"] in deep else mark(db, who, r))) for r in some[:size]],
            "plain": want == "normal" and any(r["queue"] == 400 and r["match_id"] not in deep for r in some),
            "sum": {"n": len(real), "wins": add("win"), "kda": [add("k"), add("d"), add("a")], "time": add("duration"),
                    "champs": [[c, len(w), sum(w)] for c, w in sorted(champs.items(), key=lambda x: -len(x[1]))[:3]]} if real else None}


def mark(db, who, r):
    """A sua nota numa partida que o coach não analisa, quando o placar inteiro dela já está guardado."""
    x = None if r["early"] or MODES.get(r["mode"]) == "arena" else db.one("SELECT more FROM board WHERE who=? AND match_id=?", who, r["match_id"])
    l = unpack(x["more"]) if x and x["more"] else []
    me = next((n for n, p in enumerate(l) if p["me"]), None)
    got = tens.plain([{**{k: p[k] for k in ("k", "d", "a", "dmg", "gold")}, "ours": p["side"] == l[me]["side"]} for p in l]) if me is not None else []
    return dict(zip(("note", "rank", "best"), got[me]), of=len(l)) if got else {}


def newest(db, who):
    """A partida mais nova que o app conhece, de qualquer modo."""
    return db.one("SELECT match_id, ts, queue FROM board WHERE who=? ORDER BY ts DESC LIMIT 1", who)


def whole(client, mid, who):
    """O placar com todos os jogadores, pedido ao cliente do LoL: uma partida por vez."""
    g = client.get(f"/lol-match-history/v1/games/{int(mid.rsplit('_', 1)[1])}")
    ids = {i.get("participantId"): i.get("player") or {} for i in g.get("participantIdentities") or []}
    out = []
    for p in g.get("participants") or []:
        pl = ids.get(p.get("participantId")) or {}
        out.append(dict(score(p), side=p.get("teamId"), who=pl.get("gameName") or pl.get("summonerName") or "", id=pl.get("puuid") or "", me=pl.get("puuid") == who))
    return out


def fill(svc, job, todo, slow=1.):
    """Busca com calma o placar inteiro das partidas que ainda só têm a sua linha, da mais nova para a mais velha. Para assim que você entra na fila ou fecha o cliente, e continua de onde parou.

    Três erros seguidos param a busca: ou o serviço da Riot caiu, ou dali para trás o cliente não entrega mais. Ele tenta de novo mais tarde, e só desiste de uma partida quando a culpa é dela: ela
    falhou em duas buscas em que outras vieram, ou está falhando há um dia inteiro. Abrir o placar dela na mão sempre tenta outra vez."""
    db, who, down, came, now = svc.db, svc.db.get("owner"), [], 0, time.time()
    save = lambda mid, l: db.run("UPDATE board SET more=? WHERE who=? AND match_id=?", pack(l), who, mid)
    was, fell, at = db.get("crew_bad") or {}, [], 0                     # was: {partida: [desde quando falha, quanto já pesa contra ela]}
    job.total = len(todo)
    for at, mid in enumerate(todo):
        if len(down) == 3 or not svc.free() or db.get("owner") != who:
            break
        job.done, job.text = at, f"Lendo quem jogou com você ({at + 1} de {len(todo)})"
        try:
            l = whole(svc.client, mid, who)
            if not any(p["me"] for p in l):
                raise ValueError("veio sem você")
        except ClientClosed:
            break
        except (ClientError, KeyError, TypeError, ValueError, AttributeError) as e:
            print(f"! o placar de {mid} não veio: {e!r}")
            down.append(mid)
            fell.append(mid)
        else:
            save(mid, l)
            was.pop(mid, None)
            down, came = [], came + 1
        time.sleep(slow)
    for mid in fell:
        since, weight = was.get(mid) or (now, 0)
        was[mid] = [since, weight + (3 if came else 0 if len(down) == 3 else 1)]
    old = lambda mid: now - was[mid][0] >= 86400
    gone = [mid for mid in fell if was[mid][1] >= 6 or old(mid)]
    if len(down) == 3 and all(map(old, down)):                          # um dia inteiro batendo na mesma parede: o que vem depois dela é mais velho ainda
        gone += todo[todo.index(down[-1]) + 1:]
    for mid in gone:
        save(mid, [])
        was.pop(mid, None)
    db.set("crew_bad", was)
    if len(down) == 3 or down and not came:
        job.error = "O histórico da Riot não está respondendo. O app tenta de novo daqui a pouco."


def notes(svc, mid, l, teams, ours):
    """[(nota, lugar, melhor)] na ordem de `l`. A partida que o coach analisou usa a nota da análise, que compara com a rota. As outras, só com o que está no placar."""
    if len(teams) != 2 or ours is None:
        return []
    if mid:
        ten = {(p["champ"], p["ours"]): (p["note"], p["place"], p["best"]) for p in (svc.report(mid) or {}).get("ten") or []}
        found = [ten.get((p["champ"], p["side"] == ours)) for p in l]
        if all(found):
            return found
    return tens.plain([{**{k: p[k] for k in ("k", "d", "a", "dmg", "gold")}, "ours": p["side"] == ours} for p in l])


def game(svc, mid):
    """O placar inteiro de uma partida, com todos os jogadores. Vem do cliente do LoL na primeira vez, e depois fica guardado. Com ele fechado, a analisada sai do que o coach guardou,
    só que sem os nomes, e das outras sobra a sua linha."""
    db, who, why = svc.db, svc.db.get("owner"), None
    deep, row = db.one("SELECT match_id, ts, queue, champ, win, duration, raw FROM mine WHERE match_id=?", mid), db.one(f"SELECT * FROM board WHERE who=? AND match_id=? AND {OPEN}", who, mid)
    if not row and not deep:
        raise KeyError("Essa partida não está no seu histórico.")
    row = dict(row) if row else dict(told(svc, deep), more=None)
    l = unpack(row["more"]) if row["more"] else []
    if not l:
        try:
            l = whole(svc.client, mid, who)
        except ClientError as e:
            why = "Abra o cliente do LoL para ver o placar com todos os jogadores." if not svc.client.is_open() else str(e)
        if l:
            db.run("UPDATE board SET more=? WHERE who=? AND match_id=?", pack(l), who, mid)
        elif deep:
            l, why = [dict(score({"championId": p["championId"], "spell1Id": p.get("summoner1Id"), "spell2Id": p.get("summoner2Id"), "stats": p}), side=p["teamId"], who="", me=p.get("puuid") == who)
                      for p in unpack(deep["raw"])["info"]["participants"]], None
    row["dmg"] = next((p["dmg"] for p in l if p["me"]), row["dmg"])
    pairs, teams = any(p["team"] for p in l) and MODES.get(row["mode"]) == "arena", {}
    for p in l:
        teams.setdefault(p["team"] if pairs else p["side"], []).append(p)
    ours = next((k for k, t in teams.items() if any(p["me"] for p in t)), None)
    for p, n in zip(l, [] if pairs or row["early"] else notes(svc, mid if deep else None, l, teams, ours)):
        p["note"] = n
    out = []
    for k in sorted(teams, key=lambda k: teams[k][0]["place"] or 99 if pairs else k != ours):
        t = teams[k]
        rows = [dict({x: p[x] for x in ("champ", "who", "me", "cs", "gold", "dmg", "level", "items", "spells")}, kda=[p["k"], p["d"], p["a"]], note=p.get("note"),
                     cards=svc.cards.hand(p["champ"], p["cards"], row["mode"] == CHAOS, row["mode"] == ARENA)) for p in t]
        out.append({"ours": k == ours, "win": t[0]["win"], "place": pairs and t[0]["place"] or None, "kills": sum(p["k"] for p in t), "gold": sum(p["gold"] for p in t), "players": rows})
    tale = None if deep else db.one("SELECT data FROM plays WHERE who=? AND match_id=?", who, mid)
    return dict(line(svc, row, db.get("queue_names") or {}), teams=out, why=why, deep=bool(deep), high=json.loads(tale["data"])["high"] if tale else [])
