"""A sob medida do ARAM com os dados de verdade, nos campeões que ficavam sem build. Só campeão e item: nada de jogador."""
import json, os, sys, time, tempfile, traceback, gzip
os.environ["FITA_DATA"] = tempfile.mkdtemp(); sys.path.insert(0, "app")
from pathlib import Path
from fita import config, demo, modes
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(os.environ["FITA_DATA"]) / "x.db"), demo.FakeClient())
s.st.refresh(); print("dados do jogo", s.st.version); I = s.st.item_name; n = s.st.champ_name; out = {}
by = {v["id"]: k for k, v in s.st.champs.items()}
def one(me, mates, foes, key="KIWI", place=12):
    me, mates, foes = by[me], [by[x] for x in mates.split() if x in by], [by[x] for x in foes.split() if x in by]
    got, t0 = [], time.time()
    s.fight.sheet(me, mates, foes, modes.of(key, place), lambda info, build, spare=(): got.append((round(time.time() - t0, 1), info, build, spare)))
    info, build = got[-1][1], got[-1][2]; m = info.get("made") or {}; a = info["aram"] or {}
    print("\n==", key, n(me), "contra", [n(x) for x in foes], "| tempos", [g[0] for g in got])
    print("   BUILDS:", [(b["title"], b["from"], b["n"], [I(i) for i in b["items"]]) for b in a.get("builds") or []], "| depois", [I(x["id"]) for x in a.get("late") or []])
    print("   SOB MEDIDA:", m.get("sub"), [(I(i), i if i > 9999 else "", (m.get("why") or {}).get(i)) for i in m.get("full") or []], "bota", m.get("boots") and I(m["boots"]))
    print("   RESPOSTAS", [([n(x) for x in q["champs"]], I(q["item"]), q["why"], q.get("plan")) for q in got[-1][3]], "| LISTA", {k: [I(i) for i in l] for k, l in (info.get("answers") or {}).items()})
    try: print("   LOJA", [(t, [I(i) for i, _ in l]) for t, l in s.aram.blocks(a)] if a.get("builds") else None)
    except Exception: traceback.print_exc()
mates, tank, squishy = "Leona Jinx Lux Sett", "Malphite Leona Amumu Ornn Lulu", "Ziggs Xerath Jinx Soraka Ezreal"
for me, foes in (("Zed", squishy), ("Talon", tank), ("Rengar", squishy), ("Khazix", tank), ("Jayce", tank), ("Qiyana", squishy), ("Pyke", squishy), ("Naafiri", tank), ("Ryze", tank), ("Anivia", squishy), ("Corki", tank), ("Ezreal", "Malphite Leona Amumu Ornn Lulu"), ("Nami", "Zed Talon Khazix Jhin Senna"), ("MissFortune", tank), ("Samira", tank), ("Jhin", squishy)):
    try: one(me, mates, foes)
    except Exception: traceback.print_exc()
open("saida/ok.json.gz", "wb").write(gzip.compress(b"{}"))
