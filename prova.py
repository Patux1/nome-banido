"""Varredura das builds com dados de verdade: todo campeão em toda rota dele, contra o rival mais comum e um time sorteado. Só campeão, item e runa: nada de jogador."""
import json, os, sys, time, tempfile, traceback, gzip, random
os.environ["FITA_DATA"] = tempfile.mkdtemp(); sys.path.insert(0, "app")
from collections import Counter, defaultdict
from pathlib import Path
from fita import config, demo
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(os.environ["FITA_DATA"]) / "x.db"), demo.FakeClient())
st = s.st; st.refresh(); I, N = st.item_name, st.champ_name; r = random.Random(17); t0 = time.time()
lanes = {role: [x for x in s.gg.lanes().get(role, [])] for role in ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")}
jobs = [(x["champ"], role) for role, l in lanes.items() for x in l]; r.shuffle(jobs)
print("versao", st.version, "rotas", {k: len(v) for k, v in lanes.items()}, "total", len(jobs))
bad, seen, out = defaultdict(list), Counter(), []
def flag(k, *a): bad[k].append(a)
def items_ok(who, o):
    l = [i for i in o.get("full") or []]
    if len(l) != len(set(l)): flag("item repetido", who, o["id"], [I(i) for i in l])
    if len(l) < 6 and o["id"] in ("medida", "popular"): flag("menos de seis", who, o["id"], [I(i) for i in l])
    for i in l:
        if not st.ranked(i): flag("item fora da ranqueada", who, o["id"], I(i), i)
        if i not in st.legendary: flag("item que nao e final", who, o["id"], I(i))
        if st.clash(i, [x for x in l if x != i]): flag("dois do mesmo grupo", who, o["id"], [I(x) for x in l])
    if o.get("boots") and (o["boots"] not in st.boots or not st.ranked(o["boots"])): flag("bota estranha", who, o["id"], I(o["boots"]))
    if not o.get("boots") and who.split()[0] != "Cassiopeia": flag("sem bota", who, o["id"])
    if not st.page_ok(o["page"]): flag("runas invalidas", who, o["id"], o["page"])
    if len(o.get("shards") or []) != 3: flag("fragmentos", who, o["id"], o.get("shards"))
    if len(set(o.get("spells") or [])) != 2: flag("feiticos", who, o["id"], o.get("spells"))
    od = o.get("order") or []
    if od:
        n = Counter(od[:18])
        if any(n[k] > 5 for k in "QWE") or n["R"] > 3 or od[:5].count("R"): flag("ordem de habilidade", who, o["id"], "".join(od))
for champ, role in jobs:
    if time.time() - t0 > 1290: print("PAREI por tempo em", len(out), "de", len(jobs)); break
    who = f"{N(champ)} {role}"
    try:
        foe = s.engine.popular_foe(role, champ); e = foe and foe["champ"]
        rest = [r.choice(lanes[x][:25])["champ"] for x in lanes if x != role]
        theirs = [e, *[c for c in rest if c not in (e, champ)]] if e else rest
        v = s.builds.view(champ, role, e, theirs)
        if not v["options"]: flag("sem opcao", who, e and N(e)); continue
        ids = [o["id"] for o in v["options"]]
        if len(ids) != len(set(ids)): flag("opcao repetida", who, ids)
        for o in v["options"]:
            seen[o["id"].split(":")[0]] += 1; items_ok(who, o)
            sm = 11 in (o.get("spells") or [])
            if (role == "JUNGLE") != sm: flag("golpear", who, o["id"], o.get("spells"))
        m = next((o for o in v["options"] if o["id"] == "medida"), None)
        if not m: flag("sem sob medida", who, [N(x) for x in theirs]); continue
        team = [c for c in theirs if c in st.champs]; mix = s.teams.mix([(c, None) for c in team])["mix"]
        why = m.get("why") or {}
        for i in m["full"]:
            if not why.get(i): flag("item sem motivo", who, I(i))
            ar, mr = st.stat(i, "ar"), st.stat(i, "mr")
            if mr >= 20 and ar < 20 and mix[1] <= 12: flag("res. magica contra AD", who, I(i), mix, why.get(i))
            if ar >= 20 and mr < 20 and mix[0] <= 12: flag("armadura contra AP", who, I(i), mix, why.get(i))
        out.append([champ, role, e, theirs, m["how"], m["full"], m.get("boots"), m.get("sub"), [why.get(i) for i in m["full"]], mix, next((o["full"] for o in v["options"] if o["id"] == "popular"), None)])
    except Exception as ex: flag("EXCECAO " + repr(ex)[:120], who); traceback.print_exc()
print("conferidas", len(out), "em", round(time.time() - t0), "s | opcoes", dict(seen))
for k, l in sorted(bad.items(), key=lambda x: -len(x[1])): print(f"### {k}: {len(l)}"); [print("   ", x) for x in l[:14]]
print("jeitos", Counter(x[4] for x in out).most_common()); print("contra", Counter(x[7] for x in out).most_common(25))
open("saida/varre.json.gz", "wb").write(gzip.compress(json.dumps(out, ensure_ascii=False).encode()))
