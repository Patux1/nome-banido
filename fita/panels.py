"""O que cada painel por cima do jogo mostra, no formato que o overlay desenha. Os nomes daqui são os de config.PANELS."""
from . import arena, cards, config


def view(svc, edit=False):
    """A resposta de /api/overlay: um pedaço por painel, mais como cada um deve se comportar."""
    st, c, name = svc.st, svc.cfg, svc.st.champ_name
    h, d = svc.hud.view() or {}, svc.draft.view()["draft"]
    d = d if d and "picks" in d else None
    gold, duel, dmg = h.get("gold"), h.get("duel"), h.get("damage")
    info = (svc.game.info or {}) if h else {}
    lane = info.get("brief") if h else svc.matchup.last if svc.draft.phase in LOADING else None
    out = {
        "brief": train(info, name) if info.get("combos") and (not lane or h.get("t", 0) >= FRESH) else brief(lane, h.get("level"), h.get("t")) if lane else None,
        "tilt": h.get("tilt"), "cards": svc.cards.now() if h else None, "look": "anel" if svc.cfg["tier_look"] == "anel" else "losango", "chaos": h.get("mode") in (cards.MODE, arena.MODE), "playing": bool(h), "t": h.get("t"), "farm": h.get("farm"), "gold": dict(gold, foe=name(gold["foe"]) if gold["foe"] else None) if gold else None,
        "lane": dict(duel, name=name(duel["foe"])) if duel else None, "plan": {"skill": h.get("skill"), "item": h.get("item")} if h.get("skill") or h.get("item") else None,
        "kit": kit(st, h["kit"]) if h.get("kit") else None, "focus": svc.focus() if h else None, "objs": h.get("objs"), "rows": [{"x": r["a"], "y": r["b"], "a": name(r["a"]), "b": name(r["b"]), "d": r["d"], "me": r["me"]} for r in h.get("rows") or []] or None, "dmg": {"mix": dmg["theirs"]["mix"], "hold": dmg["hold"]} if dmg else None,
        "foes": [{"champ": f["champ"], "name": name(f["champ"]), "spells": [[i, st.spells[i]["cd"]] for i in f["spells"]], "ult": ult(st, f["champ"])} for f in h.get("foes") or []] or None,
        "pace": h.get("pace"), "heal": heal(h["heal"], name) if h.get("heal") else None, "load": bool(h.get("load")), "xray": svc.xray.view() if h.get("load") else None, "hud": svc.radar.hud,
        "up": up(h.get("skill")), "goal": goal(h.get("item")), "board": {"rows": h["board"], "team": gold["team"], "blue": h["blue"]} if h.get("board") and gold else None,
        "picks": picks(st, d) if d else None, "builds": builds(svc, d) if d else None,
        "rest": svc.rest.view(), "map": svc.radar.view(not h or h.get("wide", True), bool(h)), "edit": edit, "menu": c["hud_menu"], "glass": c["hud_glass"], "size": c["hud_size"], "pos": c["hud_pos"], "usual": {k: c["hud_was"].get(k, config.usual(k)) for k in config.IN_GAME},
        "opts": {**{k: c["hud_" + k] for k in config.IN_GAME}, "picks": "sempre" if c["hud_picks"] else "nao", "builds": "sempre" if c["hud_builds"] else "nao", "map": "sempre" if c["map_blink"] > 0 else "nao"}}
    return out


def up(s):
    """A tecla da habilidade para subir agora. None sem ponto sobrando."""
    return s["key"] if s and s["free"] else None


def goal(it):
    """O próximo item, para a barra em cima do ouro: o nome, quanto falta e quanto você já tem, de 0 a 1."""
    i = next(iter((it or {}).get("list") or []), None)
    return {"name": i["name"], "miss": i["miss"], "share": round(1 - i["miss"] / (i["cost"] or 1), 2)} if i else None


def heal(h, name):
    """Quem se cura do lado de lá, e a última linha: quem do seu time já tem corta-cura."""
    say = lambda r: "cura muito o time" if r["kit"] == 2 and r["help"] else "se cura muito" if r["kit"] == 2 else f"{r['vamp']}% de roubo de vida"
    who = [name(c["champ"]) for c in h["cut"]]
    cut = f"{' e '.join([', '.join(who[:-1]), who[-1]] if len(who) > 1 else who)} {'já têm' if len(who) > 1 else 'já tem'} corta-cura." if who else "Ninguém do seu time tem corta-cura."
    return {"rows": [{"champ": r["champ"], "name": name(r["champ"]), "text": say(r), "items": r["items"]} for r in h["rows"]], "cut": cut, "ok": bool(who)}


LOADING = ("GameStart", "InProgress", "Reconnect")          # a seleção fechou e o jogo ainda não responde: é a tela de carregamento


FRESH = 180                                                 # até que segundo da partida o resumo fica na tela sozinho


def brief(b, level=None, t=None):
    """O resumo da rota, ou o da luta, para ler no carregamento e até a primeira troca. Só o seu nível anda, e ele está na sua barra de vida."""
    return {"title": b["title"], "stance": b["stance"], "me": b["me"], "foe": b["foe"], "cells": b["cells"], "level": level, "say": b["say"], "do": b["do"], "short": b["short"],
            "watch": [[w["champ"], w["text"]] for w in b["watch"]], "late": b["late"], "doubt": b.get("doubt"), "fight": bool(b.get("fight")), "mix": b.get("mix"), "fresh": t is None or t < FRESH}


def train(info, name):
    """No treino, o lugar do resumo é dos combos: os mais curtos, do jeito que se aperta."""
    rows = [" + ".join("AA" if k == "ataque" else k for k in c["steps"]) if c["steps"] else c["name"] for c in info["combos"]]
    return {"title": f"Combos com {name(info['champ'])}", "stance": "parelho", "me": [], "foe": [], "cells": [], "say": "", "do": "", "short": "", "watch": [], "late": "", "combos": list(dict.fromkeys(rows))[:7], "fresh": True}


def kit(st, k):
    """A build inteira e as respostas prontas, com os nomes."""
    return dict(k, spare=[{"champ": x["champs"][0], "who": say_fed(st, x["champs"]), "item": x["item"], "name": st.item_name(x["item"])} for x in k["spare"]])


def say_fed(st, champs):
    """"Se Zed ficar forte", "Se Zed ou Talon ficarem fortes"."""
    names = [st.champ_name(c) for c in champs[:2]]
    return f"Se {' ou '.join(names)} {'ficar forte' if len(names) == 1 else 'ficarem fortes'}"


def ult(st, champ):
    """Recarga de tabela da ultimate em cada nível, sem contar aceleração. Vazio enquanto não chegou."""
    return next((s["cd"] for s in st.kit(champ, ask=False) if s["key"] == "R"), "")


def picks(st, d):
    name = st.champ_name
    if d["to_ban"] and d["ban_ideas"]:
        return [{"champ": x["champ"], "name": "Ban: " + name(x["champ"]), "score": None, "why": x["why"]} for x in d["ban_ideas"][:3]]
    return [{"champ": x["champ"], "name": name(x["champ"]), "score": x["score"], "why": ", ".join(x["why"])} for x in d["picks"][:3]] or None


def builds(svc, d):
    """A lista de builds, com o campeão travado. É o único painel que aceita clique sem segurar nada."""
    if not d.get("locked") or not d.get("menu"):
        return None
    here = {v["id"] for v in svc.draft.inside.values() if v["champ"] == d["locked"]}
    ids = [i for i in d.get("spells") or [] if i]
    return {"champ": d["locked"], "name": svc.st.champ_name(d["locked"]), "role": d["role"], "enemy": d["foe"], "foes": d["enemies"], "rows": [dict(r, on=r["id"] in here) for r in d["menu"]], "ids": ids}
