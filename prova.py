"""Suportes no Rift: a sob medida antes e depois de a Tiara Sussurrante contar como item de suporte. Só campeão e item: nada de jogador."""
import json, os, sys, time, tempfile, traceback, gzip
os.environ["FITA_DATA"] = tempfile.mkdtemp(); sys.path.insert(0, "app")
from pathlib import Path
from fita import config, demo, aram, tailor
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(os.environ["FITA_DATA"]) / "x.db"), demo.FakeClient())
s.st.refresh(); print("dados do jogo", s.st.version); I = s.st.item_name; n = s.st.champ_name
by = {v["id"]: k for k, v in s.st.champs.items()}
OLD = {3504, 6616, 6617, 6620, 6621, 3107, 3222, 2065, 3190, 3050, 3109, 4005}
new = aram.helps
for me, foe, rest in (("Soraka", "Leona", "Darius LeeSin Zed Jinx"), ("Nami", "Blitzcrank", "Malphite Amumu Ahri Vayne"), ("Lulu", "Pyke", "Garen Vi Yasuo Caitlyn"), ("Janna", "Nautilus", "Riven Khazix Talon Draven"), ("Sona", "Thresh", "Ornn Zac Viktor KogMaw"),
                      ("Braum", "Lux", "Teemo Lillia Syndra Ezreal"), ("Leona", "Yuumi", "Camille Graves Orianna Kaisa"), ("Milio", "Zyra", "Sion Sejuani Azir Jhin"), ("Karma", "Rell", "Aatrox Viego Sylas Lucian"), ("Renata", "Senna", "Gnar Nocturne LeBlanc Ashe")):
    try:
        a, f, l = by[me], by[foe], [by[x] for x in [foe, *rest.split()]]
        res = []
        for fn in (lambda st, i: i in OLD, new):
            aram.helps = tailor.helps = fn; o = s.tailor.build(a, "UTILITY", f, l, ours=[]); res.append(o)
        t = s.tailor.table(a, "UTILITY", f, l, ours=[])
        print("\n==", n(a), "contra", n(f), "| jeitos", [(k, round(x, 2)) for k, x in t.ways])
        for w, o in zip(("ANTES ", "AGORA "), res): print("  ", w, o["how"], [I(i) for i in o["full"]], I(o["boots"]) if o.get("boots") else "")
    except Exception: traceback.print_exc()
open("saida/ok.json.gz", "wb").write(gzip.compress(b"{}"))
