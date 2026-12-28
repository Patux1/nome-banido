"""Análise pós-jogo: lê a timeline oficial e aponta erro com minuto e prova.

Cada achado carrega: código (para rastrear reincidência), o ouro que custou (ver ledger.py),
momentos e um exercício. Nada aqui é chute de IA: é regra em cima de evento registrado.
"""
import bisect
import math
import traceback
from collections import Counter

from . import highlights, odds, tens
from .extract import LANE_END, cs_of, duration_s, events, frame_at, patch_of, pf, purchases
from .ledger import CS, GOLD, KILL, Due, Ledger
from .macro import respawn
from .reader import Reader, grade, readable
from .stats import zscore

MID = 14850                    # x + y no meio do rio
MONSTER = {"DRAGON": "Dragão", "BARON_NASHOR": "Barão", "RIFTHERALD": "Arauto",
           "HORDE": "Vastilarvas", "ATAKHAN": "Atakhan"}
ROLE_PT = {"TOP": "topo", "JUNGLE": "selva", "MIDDLE": "meio", "BOTTOM": "atirador", "UTILITY": "suporte"}
AT = {"TOP": "no topo", "JUNGLE": "na selva", "MIDDLE": "no meio", "BOTTOM": "de atirador", "UTILITY": "de suporte"}


def clock(ms):
    s = int(ms // 1000)
    return f"{s // 60}:{s % 60:02d}"


def mil(n):
    return f"{n:,}".replace(",", ".")


def depth(pos, team):
    """Distância até o rio. Positivo = do lado inimigo."""
    d = (pos["x"] + pos["y"] - MID) / math.sqrt(2)
    return d if team == 100 else -d


def zone(pos, team):
    x, y = pos["x"], pos["y"]
    mine = depth(pos, team) < 0
    if math.hypot(x - 700, y - 700) < 4700 or math.hypot(x - 14150, y - 14150) < 4700:
        return "na sua base" if mine else "na base inimiga"
    if x < 2300 or y > 12600:
        return "na rota do topo"
    if y < 2300 or x > 12600:
        return "na rota inferior"
    if abs(x - y) < 1500:
        return "na rota do meio"
    if abs(x + y - MID) < 1700:
        return "no rio"
    return "na sua selva" if mine else "na selva inimiga"


def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def many(n, one, more):
    """Título com número: "Uma morte...", "3 mortes..."."""
    return one if n == 1 else f"{n} {more}"


class Live:
    """Leitura da gravação ao vivo, quando existe."""
    def __init__(self, data):
        self.s = (data or {}).get("samples") or []
        self.t = [x["t"] for x in self.s]

    def before(self, ms, back=3):
        i = bisect.bisect_right(self.t, ms / 1000 - back) - 1
        return self.s[i] if i >= 0 and ms / 1000 - self.t[i] < 20 else None

    def low_hp(self, ms, limit=.35, horizon=60):
        """Segundos seguidos com pouca vida até a morte."""
        end = ms / 1000
        i, start = bisect.bisect_right(self.t, end - 1) - 1, None
        while i >= 0 and end - self.t[i] < horizon:
            x = self.s[i]
            if x["dead"] or not x["hpm"] or x["hp"] / x["hpm"] > limit:
                break
            start = self.t[i]
            i -= 1
        return round(end - start) if start is not None else 0


def analyze(match, tl, pid, st, base, live=None):
    info = match["info"]
    ps = {p["participantId"]: p for p in info["participants"]}
    me = ps[pid]
    team, role = me["teamId"], me["teamPosition"]
    opp = next((p for p in ps.values() if p["teamId"] != team and p["teamPosition"] == role), None)
    oid = opp["participantId"] if opp else None
    allies = {i for i, p in ps.items() if p["teamId"] == team}
    dur = duration_s(info)
    mins = dur / 60
    evs = list(events(tl))
    lv = Live(live)
    name = lambda i: st.champ_name(ps[i]["championId"]) if i in ps else "a selva"
    oname = name(oid) if oid else "o adversário"
    farmer = role != "UTILITY"
    lane = {"BOTTOM", "UTILITY"} if role in ("BOTTOM", "UTILITY") else {role}

    # --- série por minuto --------------------------------------------------
    series = []
    for f in tl["info"]["frames"]:
        a, b = pf(f, pid), pf(f, oid) if oid else None
        gold = {t: sum(pf(f, i)["totalGold"] for i in ps if ps[i]["teamId"] == t) for t in (100, 200)}
        series.append({"t": round(f["timestamp"] / 1000), "gd": a["totalGold"] - b["totalGold"] if b else 0,
                       "cs": cs_of(a), "ocs": cs_of(b) if b else 0, "bag": a["currentGold"], "lv": a["level"],
                       "olv": b["level"] if b else 0, "team": gold[team] - gold[300 - team]})
    at = lambda minute: min(series, key=lambda s: abs(s["t"] - minute * 60))

    kills = [e for e in evs if e["type"] == "CHAMPION_KILL"]
    epics = [e for e in evs if e["type"] == "ELITE_MONSTER_KILL"]
    builds = [e for e in evs if e["type"] == "BUILDING_KILL"]
    epic_team = lambda e: e.get("killerTeamId") or (ps[e["killerId"]]["teamId"] if e.get("killerId") in ps else 0)

    drakes = [[x["timestamp"] for x in epics if x.get("monsterType") == "DRAGON" and "ELDER" not in (x.get("monsterSubType") or "") and epic_team(x) == t] for t in (100, 200)]
    souls = {t for l in drakes for t in l[3:4]}

    # --- mortes --------------------------------------------------------------
    deaths, dealt = [], Counter()
    dmg_from = Counter()
    for e in kills:
        if e["victimId"] != pid:
            continue
        t, pos = e["timestamp"], e.get("position") or {"x": 0, "y": 0}
        foes = {i for i in [e.get("killerId")] + (e.get("assistingParticipantIds") or []) if i in ps and i not in allies}
        around = [k for k in kills if k is not e and abs(k["timestamp"] - t) < 12_000
                  and k.get("position") and dist(k["position"], pos) < 3200]
        help_near = any(k["victimId"] in allies or k.get("killerId") in allies for k in around)
        if not foes:
            kind = "execucao"
        elif len(foes) == 1 and not help_near:
            kind = "1v1"
        elif t < LANE_END and role != "JUNGLE" and not help_near:
            kind = "gank" if any(ps[i]["teamPosition"] not in lane for i in foes) else "rota"
        elif not help_near:
            kind = "pego"
        else:
            kind = "luta"
        for d in e.get("victimDamageReceived") or []:
            for typ in ("physicalDamage", "magicDamage", "trueDamage"):
                dealt[typ] += d.get(typ, 0)
            if d.get("participantId") in ps:
                dmg_from[d["participantId"]] += sum(d.get(x, 0) for x in ("physicalDamage", "magicDamage", "trueDamage"))
        cost = [(x["timestamp"], "Dragão Ancião" if "ELDER" in (x.get("monsterSubType") or "") else "Dragão da Alma" if x["timestamp"] in souls else MONSTER.get(x.get("monsterType"), "objetivo")) for x in epics
                if 0 < x["timestamp"] - t < 60_000 and epic_team(x) == 300 - team]
        cost += [(x["timestamp"], "inibidor" if "INHIB" in x.get("buildingType", "") else "torre")
                 for x in builds if 0 < x["timestamp"] - t < 45_000 and x.get("teamId") == team]
        cost = [f"{n} aos {clock(c)}" for c, n in sorted(cost)]
        frame = frame_at(tl, t)
        s = lv.before(t)
        d = {"t": round(t / 1000), "kind": kind, "zone": zone(pos, team), "deep": depth(pos, team) > 1200,
             "foes": [ps[i]["championId"] for i in foes], "killer": ps[e["killerId"]]["championId"] if e.get("killerId") in ps else None,
             "gold": round(s["g"]) if s else pf(frame, pid)["currentGold"], "exact": bool(s),
             "lv": pf(frame, pid)["level"], "cost": cost,
             "x": pos["x"], "y": pos["y"]}
        if s:
            d["hp"] = round(100 * s["hp"] / s["hpm"]) if s["hpm"] else None
            d["alive"] = [s["aa"], s["ea"]]
            d["low"] = lv.low_hp(t)
        deaths.append(d)
    for d in deaths:                         # quanto a diferença de ouro dos times mexeu em volta da morte
        a, b = [s for s in series if s["t"] <= d["t"]], [s for s in series if s["t"] >= d["t"] + 45]
        d["swing"] = b[0]["team"] - a[-1]["team"] if a and b else None
    since = 0                                # abates desde a última morte
    for d in deaths:
        d["streak"] = sum(since < k["timestamp"] / 1000 < d["t"] for k in kills if k.get("killerId") == pid)
        since = d["t"]
    for a, b in zip(deaths, deaths[1:]):
        b["chain"] = b["t"] - a["t"] < 120

    def dead_at(sec):
        for d in deaths:
            if d["t"] <= sec < d["t"] + respawn(d["lv"], d["t"]):
                return True
        return False

    # --- objetivos -------------------------------------------------------------
    objs = []
    for e in epics:
        who = [e.get("killerId")] + (e.get("assistingParticipantIds") or [])
        ours = epic_team(e) == team
        objs.append({"t": round(e["timestamp"] / 1000), "name": MONSTER.get(e.get("monsterType"), "Objetivo"),
                     "ours": ours, "there": pid in who, "dead": dead_at(e["timestamp"] / 1000)})
    towers = [{"t": round(e["timestamp"] / 1000), "name": "Inibidor" if "INHIB" in e.get("buildingType", "") else "Torre",
               "ours": e.get("teamId") != team} for e in builds]
    takes = [{"t": round(e["timestamp"] / 1000), "victim": ps[e["victimId"]]["championId"],
              "assist": e.get("killerId") != pid} for e in kills
             if pid in [e.get("killerId")] + (e.get("assistingParticipantIds") or [])]

    # --- números lado a lado ----------------------------------------------------
    cs = me["totalMinionsKilled"] + me["neutralMinionsKilled"]
    tk = sum(ps[i]["kills"] for i in allies) or 1
    td = sum(ps[i]["totalDamageDealtToChampions"] for i in allies) or 1
    val = lambda p: {"csm": (p["totalMinionsKilled"] + p["neutralMinionsKilled"]) / mins,
                     "dpm": p["totalDamageDealtToChampions"] / mins, "vspm": p["visionScore"] / mins,
                     "dead": p["deaths"] / mins}
    mv, ov = val(me), val(opp) if opp else {}
    kp, dshare = (me["kills"] + me["assists"]) / tk, me["totalDamageDealtToChampions"] / td
    z = {k: zscore(base, role, k, v) for k, v in {**mv, "kp": kp, "dshare": dshare}.items()}
    avg = lambda k: base.get(role, {}).get(k, (None,))[0]
    s10, s14 = at(10), at(14)
    metrics = [
        {"label": "Farm por minuto", "me": mv["csm"], "opp": ov.get("csm"), "avg": avg("csm"), "d": 1},
        {"label": "Dano por minuto", "me": mv["dpm"], "opp": ov.get("dpm"), "avg": avg("dpm"), "d": 0},
        {"label": "Participação em abates (%)", "me": kp * 100, "opp": None, "avg": avg("kp") * 100 if avg("kp") else None, "d": 0},
        {"label": "Visão por minuto", "me": mv["vspm"], "opp": ov.get("vspm"), "avg": avg("vspm"), "d": 2},
        {"label": "Mortes", "me": me["deaths"], "opp": opp["deaths"] if opp else None,
         "avg": avg("dead") * mins if avg("dead") else None, "d": 0, "low": True},
        {"label": "Tropas aos 10 min", "me": s10["cs"], "opp": s10["ocs"], "avg": avg("cs10"), "d": 0}]

    # --- achados ----------------------------------------------------------------
    F, good, led = [], [], Ledger(match, tl)

    def add(code, due, title, text, drill, moments=()):
        """`due` é o que o erro custou em ouro, ou um peso fixo quando não dá para contar."""
        F.append({"code": code, "due": due, "title": title, "text": text, "drill": drill,
                  "moments": sorted(set(int(m) for m in moments))})

    def fell(l, *parts, **kw):
        """A conta das mortes de uma lista."""
        return Due(dies=[d["t"] for d in l], parts=parts or ("morte", "sequencia"), **kw)

    def mom(pred):
        return [d for d in deaths if pred(d)]

    ganks = mom(lambda d: d["kind"] == "gank")
    if len(ganks) >= 2 or (ganks and any(d["deep"] for d in ganks)):
        add("gank", fell(ganks), many(len(ganks), "Uma morte para gank na fase de rotas", "mortes para ganks na fase de rotas"),
            f"Você morreu com gente de fora da sua rota em cima ({', '.join(clock(d['t'] * 1000) for d in ganks)}). "
            + (("Você já estava do lado inimigo do rio. " if len(ganks) == 1 else "Em pelo menos uma, você já estava do lado inimigo do rio. ") if any(d["deep"] for d in ganks) else "")
            + "Isso quase sempre começa 20 segundos antes: rota empurrada, sem sentinela e sem saber onde o caçador está.",
            "Só passe do meio da rota se viu o caçador inimigo no mapa nos últimos 20 segundos ou se há uma sentinela no rio.",
            [d["t"] for d in ganks])
    solo = mom(lambda d: d["kind"] in ("1v1", "rota") and d["t"] < LANE_END / 1000)
    if len(solo) >= 2:
        who = Counter(d["killer"] or d["foes"][0] for d in solo).most_common(1)[0][0]
        duo = any(d["kind"] == "rota" for d in solo)
        add("solo", fell(solo), f"{plural(len(solo), 'morte', 'mortes')} {'trocando dano na rota' if duo else 'no mano a mano na rota'}",
            f"Você perdeu a troca{'' if duo else ' sozinho'}, principalmente contra {st.champ_name(who)}. Depois da primeira morte, ele tem item e nível na sua frente, "
            "então repetir a mesma luta é doar ouro.",
            "Morreu uma vez na troca? Os próximos dois minutos são só de farm seguro, até igualar item ou nível.", [d["t"] for d in solo])
    caught = mom(lambda d: d["kind"] == "pego" or (d["kind"] == "1v1" and d["deep"] and d["t"] >= LANE_END / 1000))
    if caught:
        deep = sum(d["deep"] for d in caught)
        add("pego", fell(caught), "Pego longe do time" + (f" {len(caught)} vezes" if len(caught) > 1 else ""),
            "Você morreu sem nenhum aliado lutando por perto"
            + (f", {'uma' if deep == 1 else deep} delas do lado inimigo do mapa" if deep and len(caught) > 1 else ", do lado inimigo do mapa" if deep else "")
            + f" ({', '.join(clock(d['t'] * 1000) + ' ' + d['zone'] for d in caught[:4])}). O inimigo ganha ouro e ainda joga os próximos segundos com um a mais.",
            "Antes de ir para uma área sem visão, conte quantos inimigos aparecem no mapa. Viu menos de três? Não vá.",
            [d["t"] for d in caught])
    costly = [d for d in deaths if any(MONSTER[m] in c for c in d["cost"] for m in ("DRAGON", "BARON_NASHOR", "RIFTHERALD"))]
    if costly:
        add("objetivo", fell(costly, "depois"), many(len(costly), "Uma morte entregou um objetivo", "mortes entregaram objetivos"),
            "Menos de um minuto depois de você morrer, o inimigo levou: "
            + "; ".join(f"{' e '.join(d['cost'][:3])} (você morreu aos {clock(d['t'] * 1000)})" for d in costly[:3])
            + ". Pode não ser só culpa sua, mas disputar objetivo com um a menos é um convite para eles.",
            "Um minuto antes de o objetivo nascer: volte à base, gaste o ouro e chegue com o time. Nada de última onda.", [d["t"] for d in costly])
    chain = mom(lambda d: d.get("chain"))
    if chain:
        add("tilt", fell(chain), "Morreu, renasceu e morreu de novo",
            f"Aconteceu {'uma vez' if len(chain) == 1 else str(len(chain)) + ' vezes'}: menos de dois minutos entre uma morte e a outra. Isso é jogar com raiva.",
            "Renasceu? Compre, olhe o mapa inteiro e farme uma onda antes de qualquer luta.", [d["t"] for d in chain])
    rich = mom(lambda d: d["gold"] >= 1300 and d["t"] > 300)
    if rich:
        top = max(rich, key=lambda d: d["gold"])
        add("ouro", min(2.4, .8 * len(rich)), "Morreu com o bolso cheio",
            f"{plural(len(rich), 'morte', 'mortes')} com 1.300 de ouro ou mais sem gastar. A pior foi aos {clock(top['t'] * 1000)}, com "
            + ("" if top["exact"] else "cerca de ") + f"{mil(top['gold'])}. Era meio item que podia ter mudado a luta.",
            "Passou de 1.300 de ouro e a onda está empurrada? Volte. Não espere a luta decidir por você.", [d["t"] for d in rich])
    if farmer and role != "JUNGLE" and s10["ocs"] and s10["cs"] - s10["ocs"] <= -12:
        add("cs10", Due((s10["ocs"] - s10["cs"]) * CS), f"{s10['ocs'] - s10['cs']} tropas atrás aos 10 minutos",
            f"Você tinha {s10['cs']} e {oname} tinha {s10['ocs']}. Umas 15 tropas valem mais ou menos um abate, então foi como entregar "
            f"{max(1, round((s10['ocs'] - s10['cs']) / 15))} de graça sem ninguém ver.",
            "Dez minutos no modo de treino só dando o último golpe, sem habilidades. Meta: 70 tropas aos 10 minutos.", [600])
    elif farmer and z["csm"] <= -.8:
        add("farm", Due((avg("csm") - mv["csm"]) * mins * CS), "Farm abaixo da média da rota",
            f"{mv['csm']:.1f} por minuto, contra uma média de {avg('csm'):.1f} de quem joga {AT[role]} nas suas partidas.".replace(".", ",", 2),
            "Entre um objetivo e outro, sempre há uma onda ou um acampamento no caminho. Passe por ele.")
    if farmer and dur > 23 * 60:
        early, late = s14["cs"] / 14, (cs - s14["cs"]) / (mins - 14)
        if early > 4 and late < early * .62:
            add("cslate", Due((early * .8 - late) * (mins - 14) * CS), "Parou de farmar depois da fase de rotas",
                f"Foram {early:.1f} por minuto até os 14 e só {late:.1f} depois. Andar com o time sem luta nenhuma é o jeito mais comum de ficar sem ouro.".replace(".", ",", 2),
                "Depois dos 14 minutos: pegue a onda da lateral, empurre e só então vá até o time.", [840])
    vis_z = -.7 if role != "UTILITY" else -.5
    if z["vspm"] <= vis_z:
        add("visao", min(3, 1.4 - z["vspm"]), "Jogou no escuro",
            f"Visão de {mv['vspm']:.2f} por minuto, contra {avg('vspm'):.2f} de média na rota.".replace(".", ",", 2)
            + ((f" Comprou {plural(me['visionWardsBoughtInGame'], 'sentinela de controle', 'sentinelas de controle')} na partida toda." if me.get("visionWardsBoughtInGame") else " Não comprou nenhuma sentinela de controle.")
               if me.get("visionWardsBoughtInGame", 0) <= 2 else ""),
            "Uma sentinela de controle a cada volta à base. Custa menos que uma morte.")
    if z["kp"] <= -.9 and dur > 1200:
        add("kp", Due((avg("kp") - kp) * tk * KILL / 3), "Longe das lutas",
            f"Você participou de {kp:.0%} dos abates do time. O normal da rota nas suas partidas é {avg('kp'):.0%}."
            + (" Se estava empurrando a lateral, tudo bem, mas aí a torre tinha que cair." if me.get("damageDealtToBuildings", 0) < 3000 else ""),
            "Ou você está na luta, ou está levando torre. Se não é nenhum dos dois, está passeando.")
    lost = [o for o in objs if not o["ours"] and o["t"] > 300]
    absent = [o for o in lost if o["dead"]]
    if len(absent) >= 2 and not costly:
        add("morto_obj", Due(sum(next((g for t, _, _, g, _ in led.taken if abs(t - o["t"]) < 2), GOLD["DRAGON"]) for o in absent) * .5), f"Morto em {plural(len(absent), 'objetivo', 'objetivos')}",
            "Você esperava para renascer quando o inimigo levou " + ", ".join(f"{o['name']} aos {clock(o['t'] * 1000)}" for o in absent) + ".",
            "Olhe o relógio do objetivo antes de aceitar uma luta.", [o["t"] for o in absent])
    if s14["gd"] >= 800 and not me["win"]:
        peak = max(series, key=lambda s: s["gd"])
        add("throw", max(1, min(4, (peak["gd"] - series[-1]["gd"]) / 2 / KILL)), "Vantagem desperdiçada",
            f"Você estava {mil(s14['gd'])} de ouro na frente de {oname} aos 14 minutos e perdeu a partida. O pico foi aos {clock(peak['t'] * 1000)}, com {mil(peak['gd'])}. "
            "Vantagem de rota só vale quando vira torre, dragão ou ajuda para a rota vizinha.",
            "Ganhou a rota? Derrube a torre, empurre e leve o seu item para outra rota antes dos 16 minutos.", [840, peak["t"]])
    sd = [d for d in deaths if d["streak"] >= 4]
    if sd:
        add("recompensa", fell(sd, "sequencia"), "Entregou a sequência de abates",
            f"Você morreu {'uma vez' if len(sd) == 1 else str(len(sd)) + ' vezes'} depois de emendar abates sem cair ("
            + ", ".join(f"{d['streak']} seguidos, aos {clock(d['t'] * 1000)}" for d in sd[:3]) + "). Nessa hora, você vale ouro extra para eles.",
            "Emendou quatro abates? Entre na próxima luta em segundo, nunca em primeiro.", [d["t"] for d in sd])
    whole = not sum(dealt.values())          # sem o detalhe por morte, usa o dano da partida inteira
    if whole:
        for k in ("physicalDamage", "magicDamage", "trueDamage"):
            dealt[k] = me.get(k + "Taken", 0)
    tot = sum(dealt.values())
    final = [me.get(f"item{i}", 0) for i in range(6)]
    if tot > 6000 and len(deaths) >= 4:
        for key, tag, label in (("magicDamage", "SpellBlock", "mágico"), ("physicalDamage", "Armor", "físico")):
            if dealt[key] / tot >= .62 and not any(st.has_tag(i, tag) for i in final if i):
                add("defesa", min(3, sum(led.death(pid, d["t"])["morte"] for d in deaths) / 5 / KILL), f"Nenhuma resposta ao dano {label}",
                    f"{dealt[key] / tot:.0%} do dano que você sofreu {'na partida' if whole else 'nas mortes'} foi {label}, e você terminou sem um item sequer contra isso."
                    + (f" Quem mais causou: {name(dmg_from.most_common(1)[0][0])}." if dmg_from else ""),
                    "No segundo item, abra o placar, veja quem está matando você e compre pensando nele.")
    if lv.s:
        low = mom(lambda d: d.get("low", 0) >= 12)
        if low:
            w = max(low, key=lambda d: d["low"])
            add("vida", fell(low), "Ficou em campo quase sem vida",
                f"{plural(len(low), 'morte', 'mortes')} depois de passar um tempo com menos de 35% de vida. A pior: {w['low']} segundos assim antes dos {clock(w['t'] * 1000)}.",
                "Com menos de um terço da vida e sem cura pronta, a jogada é voltar.", [d["t"] for d in low])
        few = mom(lambda d: d.get("alive") and d["alive"][1] - d["alive"][0] >= 2)
        if few:
            add("inferior", fell(few), "Lutou em desvantagem numérica",
                "Você morreu com o time em desvantagem: " + ", ".join(f"{d['alive'][0]} contra {d['alive'][1]} aos {clock(d['t'] * 1000)}" for d in few[:3]) + ".",
                "Conte os vivos no placar antes de entrar. Com dois a menos, recue sempre.", [d["t"] for d in few])
    first = next(((t, i) for t, i in purchases(tl)[pid] if i in st.legendary), None)
    usual = base.get(role, {}).get("first")
    if first and usual and usual[2] >= 10 and first[0] / 1000 - usual[0] > max(150, usual[1]):
        add("item", Due(min(900, (first[0] / 1000 - usual[0]) * led.income(pid, first[0] / 1000))), "Primeiro item atrasado",
            f"Você fechou {st.item_name(first[1])} aos {clock(first[0])}. A média da rota nas suas partidas é {clock(usual[0] * 1000)}.",
            "Item atrasado quase sempre é onda perdida em uma volta mal calculada. Empurre a onda antes de voltar.", [first[0] / 1000])

    # --- o que deu certo -----------------------------------------------------------
    if farmer and role != "JUNGLE" and s10["cs"] - s10["ocs"] >= 10:
        good.append(f"Ganhou o farm da rota: {s10['cs']} a {s10['ocs']} aos 10 minutos.")
    if s14["gd"] >= 500:
        good.append(f"Saiu da rota com {mil(s14['gd'])} de ouro na frente de {oname}.")
    if me["deaths"] <= 2 and dur > 1200:
        good.append("Quase não morreu. Só isso já ganha partidas." if me["deaths"] else "Nenhuma morte. Impecável.")
    if z["kp"] >= .7:
        good.append(f"Presente em {kp:.0%} dos abates do time.")
    if z["vspm"] >= .7:
        good.append("Visão acima da média da rota.")
    if z["dshare"] >= .8:
        good.append(f"Responsável por {dshare:.0%} do dano do time.")
    there = [o for o in objs if o["ours"] and o["there"]]
    if len(there) >= 3:
        good.append(f"Estava em {len(there)} dos {sum(o['ours'] for o in objs)} objetivos que o time levou.")

    # --- a leitura do mapa inteiro: os cinco do seu time, cada objetivo e cada luta -------------
    rd = view = None
    if readable(match, tl):
        try:
            rd = Reader(match, tl, pid, st).read()
            view, high = rd.view(), highlights.find(rd, (live or {}).get("events") or ())
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):      # partida esquisita não pode levar a análise inteira junto
            traceback.print_exc()
            rd = view = None
    if view:
        drop = {"visao_time"} if any(f["code"] == "visao" for f in F) else set()
        F += [n for n in rd.asked if n["me"] and n["code"] not in drop]
        good += [g for g in rd.good[pid] if not g.startswith(("Quase não", "Não morreu", "Ganhou a rota", "Esteve em"))]
    F = [{k: n[k] for k in ("code", "weight", "cost", "shared", "title", "text", "drill", "moments")} for n in led.bill(pid, F)]           # do mais caro para o mais barato
    grade(F)
    for f in F:
        if view and (not f["moments"] or f["code"] == "cslate"):
            f["moments"] = [round(t) for t in rd.show(f["code"])] or f["moments"]
            at = [clock(t * 1000) for t in f["moments"]]
            at = " e ".join([", ".join(at[:-1]), at[-1]]) if len(at) > 1 else "".join(at)
            if at and f["code"] in ("farm", "cslate", "kp"):
                f["text"] += f" As lutas grandes sem você foram aos {at}." if f["code"] == "kp" else f" Os minutos em que você menos rendeu começam aos {at}."
        f["clips"] = [rd.clip(f["code"], m, pid) for m in f["moments"]] if view else []
    try:
        chance, dez = odds.view(match, tl, team), tens.ten(match, pid)
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, StopIteration):
        traceback.print_exc()
        chance, dez = None, []
    if view and F and F[0]["weight"] >= 1.2:
        view["verdict"] += f" Da sua parte, o que mais custou foi: {F[0]['title'][0].lower() + F[0]['title'][1:]}."
    return {
        "champ": me["championId"], "opp": opp["championId"] if opp else None, "role": role, "win": bool(me["win"]),
        "kda": [me["kills"], me["deaths"], me["assists"]], "cs": cs, "duration": round(dur), "team": team,
        "items": final, "trinket": me.get("item6", 0), "bound": me.get("roleBoundItem", 0),
        "series": series, "deaths": deaths, "objs": objs, "towers": towers, "takes": takes, "metrics": metrics,
        "findings": F, "good": good, "odds": chance, "ten": dez, "map": view, "high": high if view else [], "live": bool(lv.s), "patch": patch_of(info["gameVersion"]),
        "board": [{"champ": p["championId"], "role": p["teamPosition"], "ours": p["teamId"] == team, "me": i == pid, "kda": [p["kills"], p["deaths"], p["assists"]],
                   "cs": p["totalMinionsKilled"] + p["neutralMinionsKilled"], "gold": p.get("goldEarned", 0), "dmg": p["totalDamageDealtToChampions"], "vis": p["visionScore"],
                   "lv": p.get("champLevel", 0), "items": [p.get(f"item{n}", 0) for n in range(6)]} for i, p in sorted(ps.items())],
        "dmg": {"dealt": [me.get(k + "DamageDealtToChampions", 0) for k in ("physical", "magic", "true")],
                "taken": [me.get("physicalDamageTaken", 0), me.get("magicDamageTaken", 0), me.get("trueDamageTaken", 0)]},
        "teams": [[ps[i]["championId"] for i in sorted(ps) if ps[i]["teamId"] == t] for t in (team, 300 - team)]}
