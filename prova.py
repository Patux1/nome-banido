"""Confere o ARAM dos campeões todos com os dados de verdade: quem fica sem build e que item não devia estar lá. Só campeão e item."""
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
s.st.refresh(); print("dados do jogo", s.st.version, len(s.st.champs)); t = time.time(); I = s.st.item_name
raw, empty, odd = {}, [], []
for cid in sorted(s.st.champs):
    try:
        g = s.aram.raw(cid); raw[cid] = g
        b = s.aram.build(cid)
        if not b["builds"] or b["builds"][0]["from"] != "aram": empty.append((s.st.champ_name(cid), b["n"], [(x.get("ids"), x.get("play")) for x in ([g.get("core_items")] if isinstance(g.get("core_items"), dict) else g.get("core_items") or [])][:3], len(b["builds"]), sorted(g)[:20]))
        for x in b["builds"]:
            if x["from"] == "aram":
                bad = [I(i) for i in x["items"] if i not in s.st.legendary]
                if bad or len(x["items"]) != 3: odd.append((s.st.champ_name(cid), [I(i) for i in x["items"]], bad, x["n"]))
    except Exception: print("ERRO", cid); traceback.print_exc()
print("tempo", round(time.time() - t), "s, campeões", len(raw))
print("SEM BUILD DO ARAM", len(empty)); [print("  ", e) for e in empty[:60]]
print("ESTRANHOS", len(odd)); [print("  ", e) for e in odd[:80]]
open("saida/aram.json.gz", "wb").write(gzip.compress(json.dumps(raw, ensure_ascii=False).encode()))
