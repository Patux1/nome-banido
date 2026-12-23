"""A partida em pedaços de sete minutos: a nota de cada fase, o que puxa ela para baixo ou para cima, e como cada número vem mudando.

A comparação é com o seu elo: os outros jogadores da mesma rota nas suas partidas, que o LoL junta pelo nível. "Melhor que 40%" quer dizer que,
pegando uma partida sua e uma deles ao acaso, a sua é a melhor em 40 de cada 100 vezes. A nota da fase parte da média disso, com mais peso para o
que anda junto com vitória, e conta em dobro a distância até o meio, porque quase todo mundo fica perto dele. Por isso 50 é a média do elo.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from types import SimpleNamespace

from . import macro
from .extract import ROLES, cs_of, duration_s, events, frame_at, pf
from .ledger import Ledger

SPANS = {"1": (0, 7), "2": (7, 14), "3": (14, 21), "4": (21, 28), "5": (28, 99)}
NAME = {"1": "0 a 7 min", "2": "7 a 14 min", "3": "14 a 21 min", "4": "21 a 28 min", "5": "Depois dos 28"}
WHEN = {"1": "até os 7 min", "2": "dos 7 aos 14 min", "3": "dos 14 aos 21 min", "4": "dos 21 aos 28 min", "5": "depois dos 28 min"}
LEAST, FEW = 3, 8                # minutos que uma fase precisa ter durado para contar, e com quantas partidas a nota já diz alguma coisa


def T(label, what, fam, up=True, d=1, pct=False, whole=False, diff=False, only=None, act=None, how=()):
    """Um número: nome, o que é, família e para que lado é bom. `how` aponta para os treinos do Resumo, no começo, no meio e no fim da partida.
    `diff` já é uma diferença contra o rival, então a média do elo é zero."""
    return SimpleNamespace(label=label, what=what, fam=fam, up=up, d=d, pct=pct, whole=whole, diff=diff, only=only, act=act, how=how)


FAMS = {"mortes": "Mortes", "lutas": "Lutas", "farm": "Farm e ouro", "rival": "Contra o rival", "mapa": "Mapa"}
STATS = {
    "loss": T("Ouro entregue nas mortes", "O ouro que as suas mortes entregaram: o que o abate pagou a eles, o que você deixou de ganhar fora do jogo e o que eles levaram logo em seguida, com uma estimativa para os objetivos.", "mortes", up=False, d=0),
    "deaths": T("Mortes", "Quantas vezes você morreu nessa fase.", "mortes", up=False, d=1, whole=True, act="Morrer menos", how=("e_deaths", "m_deaths", "l_deaths")),
    "alone": T("Mortes sem aliado por perto", "Quantas vezes você morreu sem ninguém do seu time na mesma luta.", "mortes", up=False, d=1, whole=True, act="Parar de ser pego sozinho", how=("w_alone",) * 3),
    "dead": T("Tempo fora do jogo", "Quanto da fase você passou esperando renascer.", "mortes", up=False, d=0, pct=True),
    "gain": T("Ouro que os abates renderam", "O ouro que os seus abates e assistências tiraram deles, contando o que o seu time levou logo em seguida. Cada abate é dividido entre quem participou.", "lutas", d=0),
    "kp": T("Participação em abates", "Em quantos dos abates do seu time você esteve. Só conta a fase em que o time fez pelo menos dois.", "lutas", d=0, pct=True, act="Estar em mais lutas do time", how=("e_kp", "m_kp", "m_kp")),
    "ka": T("Abates e assistências", "Quantos abates e assistências você fez nessa fase.", "lutas"),
    "cs": T("Farm por minuto", "Tropas e monstros que você abateu por minuto.", "farm", only=macro.FARM, act="Farmar mais", how=("e_cs", "m_cs", "m_cs")),
    "gpm": T("Ouro por minuto", "Todo o ouro que entrou para você, de farm, abates e objetivos.", "farm", d=0),
    "xpm": T("Experiência por minuto", "Quanto você evoluiu por minuto. Cai quando você morre, anda sem rumo ou divide a rota.", "farm", d=0),
    "bag": T("Ouro parado", "Quanto ouro você carregava sem gastar, na média de cada minuto.", "farm", up=False, d=0, act="Gastar o ouro mais cedo", how=("w_bag",) * 3),
    "gd": T("Ouro ganho sobre o rival", "Quanto a sua diferença de ouro contra o rival de rota andou nessa fase. Positivo quer dizer que você abriu vantagem.", "rival", d=0, diff=True),
    "xd": T("Experiência ganha sobre o rival", "Quanto a sua diferença de experiência contra o rival de rota andou nessa fase. Positivo quer dizer que você abriu vantagem.", "rival", d=0, diff=True),
    "obj": T("Participação nos objetivos do time", "Em quantos Dragões, Arautos, Vastilarvas e Barões do seu time você ajudou.", "mapa", d=0, pct=True, act="Chegar com o time aos objetivos", how=("m_obj",) * 3),
    "tow": T("Torres em que participou", "Torres e inibidores que caíram com você ajudando.", "mapa", d=1, whole=True, act="Transformar vantagem em torre", how=("m_tow",) * 3),
}


def cut(match, tl):
    """{participante: {"3_deaths": 2, ...}} de uma partida. Fase que não chegou a durar três minutos fica de fora."""
    info = match["info"]
    ps = {p["participantId"]: p for p in info["participants"]}
    team = {i: p["teamId"] for i, p in ps.items()}
    rival = {i: next((j for j, q in ps.items() if q["teamId"] != p["teamId"] and q["teamPosition"] == p["teamPosition"]), None) for i, p in ps.items()}
    mins, evs, book = duration_s(info) / 60, list(events(tl)), Ledger(match, tl)
    kills = [e for e in evs if e["type"] == "CHAMPION_KILL"]
    epics = [e for e in evs if e["type"] == "ELITE_MONSTER_KILL"]
    towers = [e for e in evs if e["type"] == "BUILDING_KILL"]
    who = lambda e: {i for i in [e.get("killerId")] + (e.get("assistingParticipantIds") or []) if i in ps}
    side = lambda e: e.get("killerTeamId") or team.get(e.get("killerId"), 0)
    price = lambda e: sum(book.death(e["victimId"], e["timestamp"] / 1000).values())
    out = {i: {} for i in ps}
    for tag, (a, b) in SPANS.items():
        end = min(b, mins)
        if end - a < LEAST:
            continue
        lo, hi, span = a * 60_000, end * 60_000, end - a
        inside = lambda e: lo <= e["timestamp"] < hi
        f0, f1 = frame_at(tl, lo + 5000), frame_at(tl, hi + 5000)
        now, big, down = [k for k in kills if inside(k)], [e for e in epics if inside(e)], [e for e in towers if inside(e)]
        bags = [f for f in tl["info"]["frames"] if lo + 30_000 < f["timestamp"] <= hi + 5000]
        grew = lambda i, k: pf(f1, i)[k] - pf(f0, i)[k]
        for i, p in ps.items():
            t, o = team[i], rival[i]
            mine, ours = [k for k in now if k["victimId"] == i], [k for k in now if team.get(k.get("killerId")) == t]
            took = [k for k in ours if i in who(k)]
            s = {"deaths": len(mine), "loss": sum(map(price, mine)), "alone": sum(macro.alone(k, kills, team) for k in mine), "ka": len(took),
                 "gain": sum(price(k) / len(who(k)) for k in took), "tow": sum(e.get("teamId") != t and i in who(e) for e in down),
                 "cs": (cs_of(pf(f1, i)) - cs_of(pf(f0, i))) / span, "gpm": grew(i, "totalGold") / span, "xpm": grew(i, "xp") / span}
            gone = sum(max(0, min(f["back"], hi / 1000) - max(f["t"], lo / 1000)) for f in book.falls[i])
            s["dead"] = 100 * gone / (span * 60)
            if bags:
                s["bag"] = sum(pf(f, i)["currentGold"] for f in bags) / len(bags)
            if len(ours) >= 2:
                s["kp"] = 100 * len(took) / len(ours)
            won = [e for e in big if side(e) == t]
            if won:
                s["obj"] = 100 * sum(i in who(e) for e in won) / len(won)
            if o:
                s["gd"], s["xd"] = grew(i, "totalGold") - grew(o, "totalGold"), grew(i, "xp") - grew(o, "xp")
            out[i].update({f"{tag}_{k}": round(v, 2) for k, v in s.items() if not STATS[k].only or p["teamPosition"] in STATS[k].only})
    return out


# --- treino -------------------------------------------------------------------------
def spec(key):
    """A estatística de um treino: uma das do Resumo ou uma de fase, como "3_deaths". None se ela não existe mais."""
    tag, _, k = (key or "").partition("_")
    if tag not in SPANS:
        return macro.STATS.get(key)
    s = STATS.get(k)
    return s and SimpleNamespace(**vars(s), phase=tag)


def when(phase):
    return WHEN.get(phase) or macro.SPAN[phase]


def value(data, key):
    return (data.get("q" if key[:1] in SPANS else "p") or {}).get(key)


def check(data, focus):
    """O treino escolhido, conferido numa partida."""
    s, v, goal = spec(focus["key"]), value(data, focus["key"]), focus["goal"]
    if not s or v is None:
        return None
    return {"key": focus["key"], "title": s.act, "label": s.label, "phase": s.phase, "when": when(s.phase), "value": v, "goal": goal, "d": s.d, "pct": s.pct, "up": s.up,
            "ok": v >= goal if s.up else v <= goal}


def tips(key, role):
    """Como treinar, com as dicas do Resumo para a mesma altura da partida."""
    tag, _, k = key.partition("_")
    how = STATS[k].how
    s = macro.STATS[how[0 if tag in "12" else 1 if tag in "34" else 2]] if how else None
    return list(role == "JUNGLE" and s.jg or s.how) if s else []


# --- a tela -------------------------------------------------------------------------
def better(mine, others, up):
    """Em quantas de cada 100 comparações a sua partida sai melhor. Empate vale meio."""
    s = sorted(others)
    won = sum(bisect_left(s, v) + bisect_right(s, v) for v in mine) / 2 / (len(mine) * len(s))
    return 100 * (won if up else 1 - won)


mean = macro.mean


def report(rows, me, games, role=None, queue=None, focus=None):
    """rows: todo mundo das suas partidas. me: as suas linhas, da mais nova para a mais velha. games: {partida: (fila, duração)}."""
    known = [r for r in me if r["match_id"] in games and r["data"].get("q")]
    queues = Counter(games[r["match_id"]][0] for r in known)
    queue = queue if queue in queues else max(queues, key=queues.get, default=None)
    known = [r for r in known if games[r["match_id"]][0] == queue]
    roles = Counter(r["role"] for r in known)
    role = role if role in roles else max(roles, key=roles.get, default=None)
    mine = [r for r in known if r["role"] == role][::-1]                       # da mais velha para a mais nova: é assim que o gráfico anda
    others = [r for r in rows if not r["me"] and r["role"] == role and games.get(r["match_id"], (None,))[0] == queue and r["data"].get("q")]
    pull, phases = macro.weigh([r for r in rows if games.get(r["match_id"], (None,))[0] == queue], "q"), []
    for tag in SPANS:
        stats = []
        for k, s in STATS.items():
            key = f"{tag}_{k}"
            vals = [r["data"]["q"].get(key) for r in mine]
            got, them = [v for v in vals if v is not None], [r["data"]["q"][key] for r in others if key in r["data"]["q"]]
            if len(got) < 3 or not s.diff and len(them) < 3 or not any(got) and not any(them):
                continue
            up = 100 * sum((v > 0) + (v == 0) / 2 for v in got) / len(got) if s.diff else better(got, them, s.up)
            stats.append({"key": key, "stat": k, "n": len(got), "me": round(mean(got), 3), "elo": 0 if s.diff else round(mean(them), 3), "better": round(up), "pull": round(max(.04, pull.get(key, 0) * (1 if s.up else -1)), 3),
                          "sure": min(1, len(got) / 10), "values": vals})
        n = sum(any(k.startswith(tag) for k in r["data"]["q"]) for r in mine)
        if not stats:
            continue
        edge = lambda x: x["pull"] * (x["better"] - 50) * x["sure"]
        def lead(sign):
            """Um número por família, dos que mais pesam para esse lado. A família inteira aparece na tabela, então não precisa de duas abas dela."""
            fam = {}
            for x in sorted(stats, key=lambda x: -sign * edge(x)):
                fam.setdefault(STATS[x["stat"]].fam, x["key"])
            return list(fam.values())[:3]
        phases.append({"key": tag, "name": NAME[tag], "when": WHEN[tag], "n": n, "few": n < FEW, "grade": round(max(2, min(98, 2 * sum(x["pull"] * x["better"] for x in stats) / sum(x["pull"] for x in stats) - 50))),
                       "stats": [{k: v for k, v in x.items() if k not in ("pull", "sure")} for x in stats], "weak": lead(-1), "strong": lead(1)})
    last = {}
    for r in mine[:-11:-1]:
        last.setdefault(r["champ"], [0, 0])[0 if r["win"] else 1] += 1
    sure = [p for p in phases if not p["few"]]
    return {"role": role, "roles": dict(roles), "queue": queue, "queues": dict(queues), "others": len(others), "wins": sum(r["win"] for r in mine), "phases": phases,
            "games": [{"id": r["match_id"], "ts": r["ts"], "champ": r["champ"], "opp": r["opp"], "win": r["win"], "dur": games[r["match_id"]][1]} for r in mine],
            "last": sorted(([c, *wl] for c, wl in last.items()), key=lambda x: -(x[1] + x[2])),
            # a mais fraca e a mais forte sempre saem marcadas; a segunda, só se estiver mesmo do lado de cá da média
            "train": [p["key"] for i, p in enumerate(sorted(sure, key=lambda p: p["grade"])[:2]) if not i or p["grade"] < 50],
            "best": [p["key"] for i, p in enumerate(sorted(sure, key=lambda p: -p["grade"])[:2]) if not i or p["grade"] > 50],
            "stats": {k: {"label": s.label, "what": s.what, "fam": s.fam, "up": s.up, "d": s.d, "pct": s.pct, "diff": s.diff, "act": s.act} for k, s in STATS.items()},
            "tips": {x["key"]: tips(x["key"], role) for p in phases for x in p["stats"] if STATS[x["stat"]].act},
            "focus": {"key": focus["key"], "since": focus["since"], "goal": focus["goal"]} if focus and focus.get("key") else None}


def aim(rep, key):
    """(valor de agora, meta) para começar um treino de fase. A meta é a média do elo ou, se você já passou dela, um passo à frente."""
    x = next((x for p in rep["phases"] for x in p["stats"] if x["key"] == key), None)
    s = spec(key)
    if not x or not s or not s.act:
        raise ValueError("Esse número ainda não tem partidas suficientes para virar treino.")
    goal = x["elo"] if (x["elo"] > x["me"]) == s.up else x["me"] * (1.08 if s.up else .85)
    return x["me"], max(1, round(goal)) if s.whole else round(goal, 2)
