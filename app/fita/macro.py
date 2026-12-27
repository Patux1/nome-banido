"""Coach de macro: mede cada fase da partida, compara você com você mesmo e com os seus rivais, e
escolhe as três coisas que mais valem treino agora.

De onde sai a prioridade: a distância entre você e o seu rival de rota, vezes o quanto aquele
número anda junto com vitória nas suas partidas (contando os dez jogadores). O que você já
faz melhor que eles só entra se despenca quando você perde.
"""
import math
from collections import defaultdict

from .extract import cs_of, duration_s, events, frame_at, pf

CUTS = {"inicio": (0, 14), "meio": (14, 25), "fim": (25, 99)}
PHASE = {"inicio": "Início, até os 14 min", "meio": "Meio, dos 14 aos 25 min", "fim": "Fim, depois dos 25 min", "geral": "Partida inteira"}

SPAN = {"inicio": "até os 14 min", "meio": "dos 14 aos 25 min", "fim": "depois dos 25 min", "geral": "na partida"}      # "Farm por minuto até os 14 min"


class S:
    """Uma estatística: como mostrar, para que lado é bom e como treinar.
    `jg` é o treino de quem joga na selva, `whole` arredonda a meta (não existe meia morte) e `diff` já é uma diferença contra o rival."""
    def __init__(self, label, phase, up=True, d=1, act=None, how=(), pct=False, only=None, err=(), jg=(), whole=False, diff=False):
        self.label, self.phase, self.up, self.d, self.act, self.how, self.pct, self.only, self.err = label, phase, up, d, act, how, pct, only, err
        self.jg, self.whole, self.diff = jg, whole, diff


LANE = ("TOP", "MIDDLE", "BOTTOM")
FARM = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM")
STATS = {
    # --- início
    "e_cs": S("Farm por minuto", "inicio", act="Farmar mais até os 14 minutos", only=FARM, err=("cs10", "escapou", "selva_lenta"), how=(
        "Faça uma partida no modo de treino, só com o último golpe, até chegar a 70 tropas aos 10 minutos.", "Na rota, só troque dano depois que as tropas prestes a morrer já tiverem caído.",
        "Volte para a base com a onda empurrada, nunca no meio dela."), jg=(
        "No modo de treino, repita a primeira limpeza até ela sair igual três vezes seguidas.", "O gank não rendeu? O próximo destino é o acampamento mais perto, não outro gank.",
        "Antes de sair da base, já decida quais são os próximos três acampamentos.")),
    "e_deaths": S("Mortes", "inicio", up=False, whole=True, act="Morrer menos até os 14 minutos", err=("gank", "solo", "rota", "insistiu"), how=(
        "Antes de passar do meio da rota ou do rio, localize o caçador inimigo no mapa.", "Morreu uma vez? Dois minutos de farm seguro antes da próxima luta.",
        "Sem Flash, jogue como se o caçador inimigo estivesse no arbusto."), jg=(
        "Só invada se você souber onde está o caçador inimigo ou se as rotas do lado chegarem antes.", "Fazer gank com menos de metade da vida é arriscar entregar dois abates de uma vez.",
        "Uma rota que já perdeu duas vezes não se salva com mais uma morte sua.")),
    "e_kp": S("Participação em abates", "inicio", d=0, pct=True, act="Participar mais das lutas do começo", err=("preso", "pouca_pressao", "esquecida"), how=(
        "Olhe o minimapa a cada tropa que cair. A luta da rota vizinha começa ali.", "Empurrou a onda? Você tem uns 15 segundos livres para ajudar no rio.")),
    "e_ka": S("Abates e assistências", "inicio"),
    "e_gd": S("Ouro contra o rival aos 14 min", "inicio", d=0, diff=True),
    "e_xd": S("Experiência contra o rival aos 14 min", "inicio", d=0, diff=True),
    "e_lv6": S("Minuto em que chega ao nível 6", "inicio", up=False),
    "e_away": S("Tempo no lado inimigo do mapa", "inicio", d=0, pct=True),
    "e_obj": S("Objetivos em que participou", "inicio"),
    # --- meio
    "m_cs": S("Farm por minuto", "meio", act="Continuar farmando depois dos 14 minutos", only=FARM, err=("cslate", "farm", "laterais", "parado"), how=(
        "Entre um objetivo e outro, passe por uma onda ou um acampamento. Sempre há um no caminho.", "Pegue a onda da lateral antes de se juntar ao time, não depois.",
        "Se o time está parado no meio sem lutar, você está perdendo farm à toa."), jg=(
        "Veja quais acampamentos já renasceram antes de ir para qualquer rota.", "A luta acabou e sobrou vida? Passe pela selva inimiga no caminho de volta.",
        "Se o time está parado no meio sem lutar, você está perdendo acampamentos à toa.")),
    "m_gpm": S("Ouro por minuto", "meio", d=0),
    "m_deaths": S("Mortes", "meio", up=False, whole=True, act="Morrer menos no meio da partida", err=("pego", "tilt", "de_graca", "em_menor", "ganancia"), how=(
        "Conte quantos inimigos aparecem no mapa antes de ir para uma área sem visão. Menos de três? Não vá.", "Renasceu? Compre, olhe o mapa inteiro e farme uma onda.")),
    "m_kp": S("Participação em abates", "meio", d=0, pct=True, act="Estar nas lutas do meio da partida", err=("kp", "fora_luta", "plateia"), how=(
        "Trinta segundos antes de um objetivo, já comece a andar para lá.", "Se você escolheu a lateral, a torre dela precisa cair. Se não vai cair, junte-se ao time.")),
    "m_obj": S("Participação nos objetivos do time", "meio", d=0, pct=True, act="Chegar com o time aos objetivos", err=("objetivo", "morto_obj", "ausente", "atrasado", "demora"), how=(
        "Um minuto antes do Dragão ou do Barão: volte à base, gaste o ouro e chegue com o time.", "Use o painel de objetivos do Nome Banido para saber a hora certa.")),
    "m_away": S("Tempo no lado inimigo do mapa", "meio", d=0, pct=True),
    "m_tow": S("Torres em que participou", "meio", whole=True, act="Transformar vantagem em torre", err=("throw", "converter", "lateral_vazia", "viagem"), how=(
        "Ganhou a luta e sobrou gente viva? A próxima parada é a torre mais perto, não a selva.", "Com o rival morto ou longe, empurre a onda e bata na torre.")),
    # --- fim
    "l_cs": S("Farm por minuto", "fim", only=FARM),
    "l_gpm": S("Ouro por minuto", "fim", d=0),
    "l_deaths": S("Mortes", "fim", up=False, whole=True, act="Não morrer nas lutas do fim", err=("recompensa", "primeiro"), how=(
        "Depois dos 25 minutos, uma morte sua pode custar a partida. Só entre se estiver vendo os cinco.", "É você quem mais causa dano no time? Fique atrás de quem aguenta, mesmo batendo menos.")),
    "l_kp": S("Participação em abates", "fim", d=0, pct=True),
    "l_obj": S("Participação nos objetivos do time", "fim", d=0, pct=True),
    # --- partida inteira
    "w_kda": S("KDA", "geral"),
    "w_kp": S("Participação em abates", "geral", d=0, pct=True),
    "w_dead": S("Tempo morto", "geral", up=False, d=1, pct=True),
    "w_alone": S("Mortes sem aliado por perto", "geral", up=False, whole=True, act="Parar de ser pego sozinho", err=("pego", "risco"), how=(
        "Antes de entrar na selva inimiga, veja quem do seu time chega em três segundos. Ninguém? Espere.", "Primeiro a sentinela, depois você.")),
    "w_bag": S("Ouro parado", "geral", up=False, d=0, act="Gastar o ouro mais cedo", err=("ouro", "bolso", "sem_gastar"), how=(
        "Passou de 1.300 e a onda está empurrada? Volte.", "Antes de toda luta marcada, passe na loja.")),
    "w_vis": S("Placar de visão por minuto", "geral", d=2, act="Colocar mais visão", err=("visao", "visao_time"), how=(
        "Uma sentinela de controle a cada volta à base.", "Use o amuleto sempre que ele recarregar, de preferência no caminho do próximo objetivo.")),
    "w_pink": S("Sentinelas de controle compradas", "geral", whole=True, act="Comprar sentinelas de controle", err=("visao",), how=(
        "Toda volta à base termina com uma sentinela de controle na mochila. Custa 75 de ouro.", "O melhor lugar é o caminho que você vai usar no próximo minuto, não o que já passou.")),
    "w_ward": S("Sentinelas colocadas por minuto", "geral", d=2),
    "w_sweep": S("Sentinelas destruídas por minuto", "geral", d=2),
    "w_dpm": S("Dano em campeões por minuto", "geral", d=0),
    "w_dshare": S("Parte do dano do time", "geral", d=0, pct=True),
    "w_dpg": S("Dano para cada ouro ganho", "geral", d=2, act="Tirar mais dano do seu ouro", how=(
        "Item parado não causa dano. Entre na luta que o time já decidiu travar.", "Fique vivo até o fim da luta: boa parte do dano sai nos últimos segundos.")),
    "w_tur": S("Dano em torres por minuto", "geral", d=0),
    "w_epic": S("Dano em objetivos por minuto", "geral", d=0),
    "w_tank": S("Dano sofrido por minuto", "geral", up=None, d=0),
    "w_cc": S("Controle de grupo por minuto, em segundos", "geral"),
    "w_steal": S("Farm roubado da selva inimiga por minuto", "geral", d=2, only=("JUNGLE",)),
    "w_cs": S("Farm por minuto", "geral", only=FARM),
}
RESPAWN = (10, 10, 12, 12, 14, 16, 20, 25, 28, 32.5, 35, 37.5, 40, 42.5, 45, 47.5, 50, 52.5)


def respawn(level, sec):
    """Segundos fora do jogo. Depois dos 15 minutos o tempo cresce a cada meio minuto, até somar metade."""
    m = sec / 60
    extra = 0 if m < 15 else math.ceil(2 * (m - 15)) * .425 if m < 30 else 12.75 + math.ceil(2 * (m - 30)) * .3 if m < 45 else 21.75 + math.ceil(2 * (m - 45)) * 1.45
    return RESPAWN[max(1, min(level, 18)) - 1] * (1 + min(50, extra) / 100)


def alone(k, kills, team):
    """Essa morte aconteceu sem nenhum aliado na mesma luta?"""
    t, q = team.get(k["victimId"]), k.get("position") or {"x": 0, "y": 0}
    near = [x for x in kills if x is not k and abs(x["timestamp"] - k["timestamp"]) < 12_000 and x.get("position")
            and math.hypot(x["position"]["x"] - q["x"], x["position"]["y"] - q["y"]) < 3200]
    return k.get("killerId") in team and not any(team.get(x["victimId"]) == t or team.get(x.get("killerId")) == t for x in near)


def phases(match, tl):
    """{participante: {estatística: valor}} de uma partida. Fase que não aconteceu fica de fora."""
    info = match["info"]
    ps = {p["participantId"]: p for p in info["participants"]}
    team = {i: p["teamId"] for i, p in ps.items()}
    rival = {i: next((j for j, q in ps.items() if q["teamId"] != p["teamId"] and q["teamPosition"] == p["teamPosition"]), None) for i, p in ps.items()}
    dur = duration_s(info)
    mins, evs, frames = dur / 60, list(events(tl)), tl["info"]["frames"]
    kills = [e for e in evs if e["type"] == "CHAMPION_KILL"]
    epics = [e for e in evs if e["type"] == "ELITE_MONSTER_KILL"]
    towers = [e for e in evs if e["type"] == "BUILDING_KILL"]
    who = lambda e: {i for i in [e.get("killerId")] + (e.get("assistingParticipantIds") or []) if i in ps}
    side = lambda e: e.get("killerTeamId") or team.get(e.get("killerId"), 0)
    dmg = defaultdict(float)
    for p in ps.values():
        dmg[p["teamId"]] += p["totalDamageDealtToChampions"]
    out = {}
    for i, p in ps.items():
        t, o, s = p["teamId"], rival[i], {}
        for tag, (name, (a, b)) in zip("eml", CUTS.items()):
            end = min(b, mins)
            if end - a < (8 if name != "fim" else 4):        # fase curta demais não diz nada
                continue
            lo, hi = a * 60_000, end * 60_000
            inside = lambda e: lo <= e["timestamp"] < hi
            f0, f1 = pf(frame_at(tl, lo + 5000), i), pf(frame_at(tl, hi + 5000), i)
            ours = [k for k in kills if inside(k) and team.get(k.get("killerId")) == t]
            mine = sum(i in who(k) for k in ours)
            s[tag + "_cs"] = (cs_of(f1) - cs_of(f0)) / (end - a)
            s[tag + "_deaths"] = sum(inside(k) and k["victimId"] == i for k in kills)
            if len(ours) >= 2:
                s[tag + "_kp"] = 100 * mine / len(ours)
            taken = [e for e in epics if inside(e) and side(e) == t]
            if tag == "e":
                s["e_ka"], s["e_obj"] = mine, sum(i in who(e) for e in taken)
                if o:
                    r = pf(frame_at(tl, hi + 5000), o)
                    s["e_gd"], s["e_xd"] = f1["totalGold"] - r["totalGold"], f1["xp"] - r["xp"]
                six = next((f["timestamp"] / 60_000 for f in frames if pf(f, i)["level"] >= 6), None)
                if six:
                    s["e_lv6"] = six
            else:
                s[tag + "_gpm"] = (f1["totalGold"] - f0["totalGold"]) / (end - a)
                if taken:
                    s[tag + "_obj"] = 100 * sum(i in who(e) for e in taken) / len(taken)
            if tag == "m":
                s["m_tow"] = sum(inside(e) and e.get("teamId") != t and i in who(e) for e in towers)
            if tag != "l":
                pos = [pf(f, i).get("position") for f in frames if lo + 110_000 * (tag == "e") <= f["timestamp"] < hi]
                pos = [(q["x"] + q["y"] - 14850) * (1 if t == 100 else -1) for q in pos if q and "x" in q]
                if len(pos) >= 5:
                    s[tag + "_away"] = 100 * sum(x > 0 for x in pos) / len(pos)
        ours = [k for k in kills if team.get(k.get("killerId")) == t]
        mine = [k for k in kills if k["victimId"] == i]
        bag = [pf(f, i)["currentGold"] for f in frames if f["timestamp"] >= 300_000]
        gone = sum(min(respawn(pf(frame_at(tl, k["timestamp"]), i)["level"], k["timestamp"] / 1000), max(0, dur - k["timestamp"] / 1000)) for k in mine)
        s.update(
            w_kda=(p["kills"] + p["assists"]) / max(1, p["deaths"]), w_dead=100 * gone / dur, w_alone=sum(alone(k, kills, team) for k in mine), w_bag=sum(bag) / len(bag) if bag else 0,
            w_vis=p["visionScore"] / mins, w_pink=p.get("visionWardsBoughtInGame", 0), w_ward=p.get("wardsPlaced", 0) / mins, w_sweep=p.get("wardsKilled", 0) / mins,
            w_dpm=p["totalDamageDealtToChampions"] / mins, w_dshare=100 * p["totalDamageDealtToChampions"] / (dmg[t] or 1),
            w_dpg=p["totalDamageDealtToChampions"] / max(1, p.get("goldEarned") or 1), w_tur=p.get("damageDealtToBuildings", 0) / mins,
            w_epic=p.get("damageDealtToEpicMonsters", 0) / mins, w_tank=p["totalDamageTaken"] / mins, w_cc=p.get("timeCCingOthers", 0) / mins,
            w_steal=p.get("neutralMinionsKilledEnemyJungle", 0) / mins, w_cs=(p["totalMinionsKilled"] + p["neutralMinionsKilled"]) / mins)
        if len(ours) >= 3:
            s["w_kp"] = 100 * (p["kills"] + p["assists"]) / len(ours)
        out[i] = {k: round(v, 3) for k, v in s.items() if not STATS[k].only or p["teamPosition"] in STATS[k].only}
    return out


# --- contas -------------------------------------------------------------------------
def mean(v):
    return sum(v) / len(v) if v else None


def sd(v):
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) if len(v) > 1 else 0.


def weigh(rows, field="p"):
    """Quanto cada estatística anda junto com vitória, somando os dez jogadores e tirando o efeito da rota."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        for k, v in (r["data"].get(field) or {}).items():
            by[k][r["role"]].append((v, r["win"]))
    out = {}
    for k, roles in by.items():
        z = []
        for pts in roles.values():
            m, s = mean([v for v, _ in pts]), sd([v for v, _ in pts])
            if s > 1e-9:
                z += [((v - m) / s, w) for v, w in pts]
        if len(z) < 10:
            continue
        mw = mean([w for _, w in z])
        sw = math.sqrt(mw * (1 - mw)) or 1
        out[k] = sum(v * (w - mw) for v, w in z) / len(z) / sw * len(z) / (len(z) + 60)       # puxada para zero com poucas partidas
    return out


def report(rows, me, role=None, champ=None, errors=()):
    """rows: todo mundo das suas partidas. me: as suas linhas, da mais nova para a mais velha."""
    imp = weigh(rows)
    foes = {(r["match_id"], r["role"]): r for r in rows if not r["me"]}
    mine = [r for r in me if (not role or r["role"] == role) and (not champ or r["champ"] == champ) and r["data"].get("p")]
    rate = {e["code"]: len(e["hits"]) for e in errors}
    out, n = [], len(mine)
    for k, s in STATS.items():
        got = [(r["data"]["p"][k], r) for r in mine if k in r["data"]["p"]]
        if len(got) < 3:
            continue
        vals = [v for v, _ in got]
        pair = [(v, foes[(r["match_id"], r["role"])]["data"]["p"][k]) for v, r in got
                if k in (foes.get((r["match_id"], r["role"])) or {"data": {}})["data"].get("p", {})]
        wins, losses = [v for v, r in got if r["win"]], [v for v, r in got if not r["win"]]
        if not any(vals) and not any(b for _, b in pair):
            continue                                                       # número que o cliente não preenche
        spread, sign = sd(vals + [b for _, b in pair]), {True: 1, False: -1, None: 0}[s.up]
        gap = sign * mean([a - b for a, b in pair]) / spread if pair and spread > 1e-9 else 0.
        split = sign * (mean(wins) - mean(losses)) / spread if len(wins) >= 2 and len(losses) >= 2 and spread > 1e-9 else 0.
        new, old = vals[:5], vals[5:]
        drift = sign * (mean(new) - mean(old)) / spread if len(old) >= 5 and spread > 1e-9 else 0.
        out.append({
            "key": k, "label": s.label, "phase": s.phase, "up": s.up, "d": s.d, "pct": s.pct, "n": len(vals), "me": mean(vals), "foe": None if s.diff else mean([b for _, b in pair]),
            "win": mean(wins), "loss": mean(losses), "gap": round(gap, 3), "split": round(split, 3), "weight": round(imp.get(k, 0), 3),
            "trend": 1 if drift > .35 else -1 if drift < -.35 else 0, "line": [round(v, 2) for v in vals[:20]][::-1],
            "sure": min(1., len(vals) / 10)})
    by = {x["key"]: x for x in out}
    ranked = []
    for x in out:
        s = STATS[x["key"]]
        if not s.act:
            continue
        pull = max(.04, x["weight"] * (1 if s.up else -1))                # só pesa se anda junto com vitória para o lado certo
        seen = sum(rate.get(c, 0) for c in s.err) / max(1, n)
        x["need"] = pull * (max(0., min(1.5, -x["gap"])) + .45 * max(0., min(1.5, x["split"]))) * (1 + min(1., seen)) * x["sure"]
        x["good"] = pull * max(0., x["gap"]) * x["sure"]
        ranked.append(x)
    jungle = role == "JUNGLE" or not role and sum(r["role"] == "JUNGLE" for r in mine) > n / 2
    top, used = [], set()
    for x in sorted(ranked, key=lambda x: -x["need"]):
        family = x["key"].split("_")[1]
        if x["need"] <= .012 or family in used:
            continue
        used.add(family)
        s = STATS[x["key"]]
        behind = x["foe"] is not None and x["gap"] < -.05
        goal = x["foe"] if behind else x["win"]
        if goal is None or (goal <= x["me"]) == s.up:
            goal = x["me"] * (1.08 if s.up else .85)
        goal = max(1, round(goal)) if s.whole else round(goal, 2)
        top.append({"key": x["key"], "title": s.act, "how": list(jungle and s.jg or s.how), "behind": behind, "goal": goal, "label": s.label, "phase": s.phase})
        if len(top) == 3:
            break
    good = [x["key"] for x in sorted(ranked, key=lambda x: -x["good"]) if x["good"] > .015 and x["key"] not in [t["key"] for t in top]][:3]
    grades = {}
    for ph in PHASE:
        xs = [x for x in out if x["phase"] == ph and x["up"] is not None and x["foe"] is not None]
        w = sum(abs(x["weight"]) + .03 for x in xs)
        if xs:
            grades[ph] = round(max(5, min(95, 50 + 32 * sum(x["gap"] * (abs(x["weight"]) + .03) for x in xs) / w)))
    ahead = [r["win"] for r in mine if r["data"]["p"].get("e_gd", 0) >= 300]
    back = [r["win"] for r in mine if r["data"]["p"].get("e_gd", 0) <= -300]
    return {"games": n, "wins": sum(r["win"] for r in mine), "stats": out, "top": top, "good": good, "grades": grades, "phases": PHASE,
            "ahead": [len(ahead), sum(ahead)], "back": [len(back), sum(back)], "talk": talk(by, n)}


def check(p, focus):
    """O foco escolhido, conferido numa partida."""
    s = STATS.get(focus["key"])
    v = (p or {}).get(focus["key"])
    if not s or v is None:
        return None
    goal = focus["goal"]
    return {"key": focus["key"], "title": s.act, "label": s.label, "phase": s.phase, "value": v, "goal": goal, "d": s.d, "pct": s.pct, "up": s.up,
            "ok": v >= goal if s.up else v <= goal}


# --- zoeira e elogio -----------------------------------------------------------------
br = lambda v, d=1: f"{v:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
ROAST = {
    "w_pink": lambda m, f: f"{'Nenhuma' if m < .05 else br(m)} {'sentinelas' if m >= 2 else 'sentinela'} de controle por jogo. Custa 75 de ouro. Você gasta mais que isso morrendo no escuro.",
    "e_deaths": lambda m, f: f"{br(m)} mortes por jogo antes dos 14 minutos. O caçador inimigo já trata você como acampamento.",
    "m_deaths": lambda m, f: f"No meio da partida você morre {br(m)} vezes. Seu rival, {br(f)}. Um dos dois sabe usar o minimapa.",
    "w_vis": lambda m, f: f"Visão de {br(m, 2)} por minuto, contra {br(f, 2)} do seu rival. Você joga de olhos fechados e chama de instinto.",
    "w_bag": lambda m, f: f"Média de {br(m, 0)} de ouro parado no bolso. A loja não morde.",
    "w_alone": lambda m, f: f"{br(m)} mortes por jogo sem um aliado por perto. Isso não é flanquear, é passear.",
    "e_cs": lambda m, f: f"{br(m)} de farm por minuto no começo. As tropas agradecem a sua misericórdia.",
    "m_cs": lambda m, f: f"Depois da fase de rotas, seu farm cai para {br(m)} por minuto. Aposentou cedo.",
    "m_kp": lambda m, f: f"Presente em {br(m, 0)}% dos abates do meio da partida. O resto você assistiu de longe, com pipoca.",
    "m_obj": lambda m, f: f"Em {br(m, 0)}% dos objetivos do seu time. Dragão não é decoração.",
    "m_tow": lambda m, f: f"{br(m)} torres por jogo. Elas caem se você bater, sabia?",
    "l_deaths": lambda m, f: f"{br(m)} mortes por jogo depois dos 25 minutos, bem na hora em que uma já entrega a partida.",
    "w_dpg": lambda m, f: f"{br(m, 2)} de dano para cada ouro. Seu rival tira {br(f, 2)}. Esses itens estão saindo caros."}
PRAISE = {
    "e_deaths": lambda m, f: f"Só {br(m)} mortes por jogo antes dos 14 minutos, contra {br(f)} do rival. Com você, o caçador inimigo volta de mãos vazias.",
    "e_cs": lambda m, f: f"{br(m)} de farm por minuto no começo, contra {br(f)} deles. Coisa linda.",
    "m_cs": lambda m, f: f"Mantém {br(m)} de farm por minuto depois da fase de rotas, contra {br(f)} dos rivais. É aí que muita gente relaxa.",
    "w_vis": lambda m, f: f"Visão de {br(m, 2)} por minuto, acima dos {br(f, 2)} deles. Seu time enxerga por sua causa.",
    "m_kp": lambda m, f: f"Em {br(m, 0)}% dos abates do meio da partida. Onde tem luta, tem você.",
    "e_kp": lambda m, f: f"Em {br(m, 0)}% dos abates do começo, contra {br(f, 0)}% do rival. O mapa sente quando você acorda.",
    "m_obj": lambda m, f: f"Presente em {br(m, 0)}% dos objetivos do time. Dá para contar com você.",
    "w_dpg": lambda m, f: f"{br(m, 2)} de dano por ouro, contra {br(f, 2)} do rival. Você faz o dinheiro render.",
    "m_deaths": lambda m, f: f"{br(m)} mortes no meio da partida, contra {br(f)} do rival. Sangue-frio.",
    "w_alone": lambda m, f: f"Só {br(m)} mortes por jogo longe do time. Aprendeu a ler o mapa.",
    "w_bag": lambda m, f: f"Anda com {br(m, 0)} de ouro no bolso, menos que os {br(f, 0)} do rival. Investe bem.",
    "m_tow": lambda m, f: f"{br(m)} torres por jogo. Você termina o que começa.",
    "l_deaths": lambda m, f: f"{br(m)} mortes por jogo depois dos 25 minutos. Na hora que vale, você fica de pé."}


def talk(by, n):
    if n < 3:
        return {"roast": [], "praise": []}
    fair = lambda k: not (by[k]["pct"] and by[k]["me"] >= 75)                # ninguém merece ser zoado por estar em 90% dos objetivos
    pick = lambda book, sign: [book[k](by[k]["me"], by[k]["foe"]) for k in sorted((k for k in book if k in by and by[k]["foe"] is not None and sign * by[k]["gap"] > .08
                                                                                      and (sign > 0 or fair(k))),
                                                                                     key=lambda k: -sign * by[k]["gap"])]
    return {"roast": pick(ROAST, -1), "praise": pick(PRAISE, 1)}
