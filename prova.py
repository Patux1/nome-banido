"""Roda o resumo da luta, a sob medida do ARAM e os combos com os dados de verdade. Só campeão e item: nada de jogador."""
import json, os, sys, time, random, tempfile, traceback
os.environ["FITA_DATA"] = tempfile.mkdtemp(); sys.path.insert(0, "app")
from pathlib import Path
from fita import config, demo, modes
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
import gzip
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(os.environ["FITA_DATA"]) / "x.db"), demo.FakeClient())
t = time.time(); s.st.refresh(); print("dados do jogo", round(time.time() - t, 1), "s", s.st.version, len(s.st.champs), len(s.st.items)); out = {}
n = s.st.champ_name; I = s.st.item_name; r = random.Random(5)
by = {v["id"]: k for k, v in s.st.champs.items()}
teams = [("Graves", "Leona Jinx Lux Sett", "Ziggs Xerath Amumu Soraka Ezreal"), ("Ahri", "Garen Ashe Braum Vi", "Malphite Leona Amumu Yasuo Lulu"), ("Leona", "Jinx Brand Teemo Sona", "Zed Talon Khazix Jhin Senna"),
         ("Malphite", "Veigar Caitlyn Nami Ekko", "Vayne KogMaw Lulu Sion DrMundo"), ("Jinx", "Thresh Orianna Darius Zac", "Vladimir Sylas Swain Warwick Yuumi"), ("Yasuo", "Malphite Diana Karma Varus", "Syndra Viktor Azir Velkoz Hwei"),
         ("Soraka", "Draven Olaf Lissandra Shen", "Rengar Nocturne Fizz MissFortune Pyke"), ("Mel", "Ambessa Aurora Smolder Briar", "Zaahen Yunara Locke Naafiri Hwei")]
def one(me, mates, foes, key, place):
    me, mates, foes = by[me], [by[x] for x in mates.split() if x in by], [by[x] for x in foes.split() if x in by]
    got, t0 = [], time.time()
    s.fight.sheet(me, mates, foes, modes.of(key, place), lambda info, build, spare=(): got.append((round(time.time() - t0, 1), info, build, spare)))
    info, build = got[-1][1], got[-1][2]; b = info["brief"]; m = info.get("made") or {}
    print("\n==", key, n(me), "com", [n(x) for x in mates], "contra", [n(x) for x in foes], "| tempos", [g[0] for g in got])
    print("  ", b["title"], "|", b["say"], "\n   VOCÊ:", b["do"], "\n   COMPRE:", b["late"], "| mix", b["mix"], "\n   RESPEITE:", [(n(w["champ"]), w["text"]) for w in b["watch"]])
    print("   SOB MEDIDA:", m.get("sub"), [(I(i), (m.get("why") or {}).get(i)) for i in m.get("full") or []], "bota", m.get("boots") and I(m["boots"]))
    print("   popular:", [I(i) for i in (info["aram"] or {}).get("builds", [{}])[0].get("items", [])] if info["aram"] else None, "| respostas", [([n(x) for x in q["champs"]], I(q["item"]), q["why"]) for q in got[-1][3]], "| precisa", info.get("needs"))
    out[f"{key} {n(me)}"] = {"brief": b, "made": m, "tempos": [g[0] for g in got]}
for me, mates, foes in teams:
    try: one(me, mates, foes, "KIWI", 12)
    except Exception: traceback.print_exc()
for me, mates, foes in teams[:3]:
    try: one(me, mates, foes, "URF", 11)
    except Exception: traceback.print_exc()
for who, role in (("Ahri", "MIDDLE"), ("LeeSin", "JUNGLE"), ("Riven", "TOP"), ("Malphite", "TOP"), ("Locke", "TOP")):
    try: print("\nCOMBOS", who, [(" ".join(x["steps"]) if x["steps"] else "", x["name"]) for x in s.drill.combos(by[who], role)])
    except Exception: traceback.print_exc()
open("saida/modos.json.gz", "wb").write(gzip.compress(json.dumps(out, ensure_ascii=False).encode()))
