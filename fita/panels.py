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
        "tilt": h.get("tilt"), "cards": svc.cards.now() if h else None, "look": "anel" if svc.cfg["tier_look"] == "anel" else "losango", "chaos": h.get("mode") in (*cards.CHAOS, arena.MODE), "playing": bool(h), "t": h.get("t"), "farm": h.get("farm"), "gold": dict(gold, foe=name(gold["foe"]) if gold["foe"] else None) if gold else None,
        "lane": dict(duel, name=name(duel["foe"])) if duel else None, "plan": {"skill": h.get("skill"), "item": h.get("item")} if h.get("skill") or h.get("item") else None,
        "kit": kit(st, h["kit"]) if h.get("kit") else None, "focus": svc.focus() if h else None, "objs": h.get("objs"), "rows": [{"x": r["a"], "y": r["b"], "a": name(r["a"]), "b": name(r["b"]), "d": r["d"], "me": r["me"]} for r in h.get("rows") or []] or None, "dmg": {"mix": dmg["theirs"]["mix"], "hold": dmg["hold"]} if dmg else None,
        "foes": [{"champ": f["champ"], "name": name(f["champ"]), "spells": [[i, st.spells[i]["cd"]] for i in f["spells"]], "ult": ult(st, f["champ"])} for f in h.get("foes") or []] or None,
        "picks": picks(st, d) if d else None, "builds": builds(svc, d) if d else None,
        "rest": svc.rest.view(), "map": svc.radar.view(not h or h.get("wide", True)), "edit": edit, "menu": c["hud_menu"], "glass": c["hud_glass"], "size": c["hud_size"], "pos": c["hud_pos"], "usual": {k: c["hud_was"].get(k, config.DEFAULTS["hud_" + k]) for k in config.IN_GAME},
        "opts": {**{k: c["hud_" + k] for k in config.IN_GAME}, "picks": "sempre" if c["hud_picks"] else "nao", "builds": "sempre" if c["hud_builds"] else "nao", "map": "sempre" if c["map_blink"] > 0 else "nao"}}
    return out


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
