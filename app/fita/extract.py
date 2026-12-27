"""Transforma o JSON bruto (partida + timeline) em linhas enxutas por jogador."""
import math
from collections import defaultdict

ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
LANE_END = 14 * 60_000          # fim da fase de rotas usado no app inteiro

# métricas cruas guardadas por jogador
METRICS = ("csm", "dpm", "dshare", "dead", "kp", "objm", "bldm", "vspm", "early", "earlyd",
           "solo", "tank", "heal", "cc", "gd14", "cs10", "first")


def patch_of(version):
    return ".".join(str(version).split(".")[:2])


def usable(match):
    """Só Summoner's Rift 5x5 que não virou remake."""
    i = match["info"]
    return (i.get("mapId") == 11 and len(i["participants"]) == 10 and duration_s(i) >= 600
            and all(p.get("teamPosition") in ROLES for p in i["participants"]))


def duration_s(info):
    d = info["gameDuration"]
    return d if info.get("gameEndTimestamp") else d / 1000     # partidas antigas vinham em ms


def events(timeline):
    for f in timeline["info"]["frames"]:
        yield from f.get("events", [])


def frame_at(timeline, ms):
    """Último frame (1 por minuto) antes do instante."""
    frames = timeline["info"]["frames"]
    best = frames[0]
    for f in frames:
        if f["timestamp"] > ms:
            break
        best = f
    return best


def pf(frame, pid):
    return frame["participantFrames"][str(pid)]


def cs_of(p):
    return p["minionsKilled"] + p["jungleMinionsKilled"]


def purchases(timeline):
    """Compras por jogador, já descontando o que foi desfeito."""
    buys = defaultdict(list)
    for e in events(timeline):
        t = e["type"]
        if t == "ITEM_PURCHASED":
            buys[e["participantId"]].append((e["timestamp"], e["itemId"]))
        elif t == "ITEM_UNDO":
            lst, gone = buys[e["participantId"]], e.get("beforeId") or e.get("itemId")
            for i in range(len(lst) - 1, -1, -1):
                if e["timestamp"] - lst[i][0] > 120_000:
                    break
                if not gone or lst[i][1] == gone:    # o cliente nem sempre diz qual item voltou
                    del lst[i]
                    break
    return buys


def skill_order(seq):
    """'Q > E > W' pela ordem em que cada habilidade maxa (ou por pontos, se a partida acabou antes)."""
    pts, maxed = {1: 0, 2: 0, 3: 0}, []
    for s in seq:
        if s in pts:
            pts[s] += 1
            if pts[s] == 5:
                maxed.append(s)
    rest = sorted((s for s in pts if s not in maxed), key=lambda s: -pts[s])
    return "".join("QWE"[s - 1] for s in maxed + rest)


def rows(match, timeline, st):
    info = match["info"]
    ps = info["participants"]
    mid = match["metadata"]["matchId"]
    mins = duration_s(info) / 60
    by_slot = {(p["teamId"], p["teamPosition"]): p for p in ps}
    team = defaultdict(lambda: defaultdict(float))
    for p in ps:
        team[p["teamId"]]["kills"] += p["kills"]
        team[p["teamId"]]["dmg"] += p["totalDamageDealtToChampions"]

    early, earlyd, solo = defaultdict(int), defaultdict(int), defaultdict(int)
    skills = defaultdict(list)
    for e in events(timeline):
        if e["type"] == "CHAMPION_KILL":
            helpers = e.get("assistingParticipantIds") or []
            if e.get("killerId") and not helpers:
                solo[e["killerId"]] += 1
            if e["timestamp"] <= LANE_END:
                earlyd[e["victimId"]] += 1
                for k in [e.get("killerId")] + helpers:
                    early[k] += 1
        elif e["type"] == "SKILL_LEVEL_UP" and e.get("levelUpType", "NORMAL") == "NORMAL":
            skills[e["participantId"]].append(e["skillSlot"])
    buys = purchases(timeline)
    knows_buys = bool(buys)
    from .macro import phases
    from .sevens import cut
    deep, sevens = phases(match, timeline), cut(match, timeline)
    f10, f14 = frame_at(timeline, 10 * 60_000 + 5000), frame_at(timeline, LANE_END + 5000)

    out = []
    for p in ps:
        pid = p["participantId"]
        opp = by_slot.get((300 - p["teamId"], p["teamPosition"]))
        oid = opp["participantId"] if opp else None
        legend, boots, start = [], None, []
        for t, i in buys[pid]:
            if i in st.legendary and i not in [x for x, _ in legend]:
                legend.append((i, round(t / 1000)))
            elif i in st.boots and boots is None:
                boots = st.boots[i]
            if t < 75_000:
                start.append(i)
        final = [p.get(f"item{n}", 0) for n in range(7)]
        if not knows_buys:                     # o cliente do LoL não informa as compras: sobra o inventário final, sem ordem
            legend = [(i, None) for i in dict.fromkeys(final[:6]) if i in st.legendary]
            boots = next((st.boots[i] for i in final + [p.get("roleBoundItem", 0)] if i in st.boots), None)
        chal = p.get("challenges") or {}
        t = team[p["teamId"]]
        epic = p.get("damageDealtToEpicMonsters") or p.get("damageDealtToObjectives", 0)
        m = {
            "csm": (p["totalMinionsKilled"] + p["neutralMinionsKilled"]) / mins,
            "dpm": p["totalDamageDealtToChampions"] / mins,
            "dshare": p["totalDamageDealtToChampions"] / (t["dmg"] or 1),
            "dead": p["deaths"] / mins,
            "kp": (p["kills"] + p["assists"]) / t["kills"] if t["kills"] else 0,
            "objm": math.log1p(epic / mins),
            "bldm": math.log1p(p.get("damageDealtToBuildings", p.get("damageDealtToTurrets", 0)) / mins),
            "vspm": p["visionScore"] / mins,
            "early": early[pid], "earlyd": earlyd[pid],
            "solo": chal.get("soloKills", solo[pid]),
            "tank": (p["totalDamageTaken"] + p.get("damageSelfMitigated", 0)) / mins,
            "heal": math.log1p((p.get("totalHealsOnTeammates", 0) + p.get("totalDamageShieldedOnTeammates", 0)) / mins),
            "cc": p.get("timeCCingOthers", 0) / mins,
            "gd14": pf(f14, pid)["totalGold"] - pf(f14, oid)["totalGold"] if oid else 0,
            "cs10": cs_of(pf(f10, pid)),
            "first": legend[0][1] if legend else None,
        }
        perks = p.get("perks", {}).get("styles", [])
        page = [[s["style"]] + [x["perk"] for x in s["selections"]] for s in perks]
        out.append({
            "match_id": mid, "pid": pid, "patch": patch_of(info["gameVersion"]),
            "ts": info.get("gameStartTimestamp") or info["gameCreation"],
            "champ": p["championId"], "role": p["teamPosition"], "win": int(p["win"]),
            "opp": opp["championId"] if opp else None,
            "data": {
                "p": deep[pid], "q": sevens[pid],
                "hit": [p.get(k + "DamageDealtToChampions", 0) for k in ("physical", "magic", "true")],
                "m": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()},
                "items": [i for i, _ in legend], "times": [x for _, x in legend if x],
                "boots": boots, "start": sorted(start), "sup": next((i for i in final if i in SUP), None),
                "page": page, "spells": sorted([p["summoner1Id"], p["summoner2Id"]]),
                "skills": skill_order(skills[pid]), "first3": skills[pid][:3],
            }})
    return out


from .static import SUPPORT_FINAL as SUP  # noqa: E402
