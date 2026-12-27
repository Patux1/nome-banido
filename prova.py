"""Mede a build sob medida com a conta de antes e com a de agora, com dados de verdade. Só campeão, item e runa: nada de jogador."""
import gzip, json, math, os, random, sys, tempfile, time, traceback
from collections import Counter, defaultdict
from pathlib import Path
from unittest import mock
DATA = os.environ.get("FITA_DATA") or tempfile.mkdtemp(); os.environ["FITA_DATA"] = DATA; os.makedirs(DATA, exist_ok=True)
sys.path.insert(0, os.environ.get("APP", "app"))
from fita import aram, config, demo, tailor
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(DATA) / "x.db"), demo.FakeClient()); st = s.st; st.refresh(); I, N = st.item_name, st.champ_name; r = random.Random(17); t0 = time.time()
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"); LIMIT = float(os.environ.get("LIMIT", 1330))
def old_face(st, items):
    tags = Counter(t for i in items for t in st.items.get(i, {}).get("tags", [])); n = len(items) or 1
    ap, ad = tags["SpellDamage"], tags["Damage"]; bulk = sum(bool({"Health", "Armor", "SpellBlock"} & set(st.items.get(i, {}).get("tags", []))) for i in items)
    if sum(aram.helps(st, i) for i in set(items)) >= n / 2: return "apoio"
    if ap >= n * .6: return "magoduro" if bulk >= n * .6 else "mago"
    if ad == 0 and ap <= n * .4 and bulk >= n * .6: return "tanque"
    if tags["CriticalStrike"] >= n * .5: return "critico"
    if tags["OnHit"] >= n * .5 or (tags["AttackSpeed"] >= n * .6 and bulk < n * .6): return "contato"
    if tags["ArmorPenetration"] >= n * .5 and bulk < n * .6: return "letal"
    return "lutador" if bulk else "letal" if ad else "tanque"
def flat(self, champ, t, me, s, main): me.lean = [(me.off, me.body)] * 7; return me
def before(fn):
    with mock.patch.object(tailor, "style", lambda st, c, i: old_face(st, i)), mock.patch.object(tailor.Tailor, "lean", flat): return fn()
lanes = {q: list(s.gg.lanes().get(q, [])) for q in ROLES}
first = {"Fighter": 0, "Tank": 0, "Marksman": 1, "Assassin": 2, "Mage": 3, "Support": 3}
jobs = [(x["champ"], q) for q, l in lanes.items() for x in l]; r.shuffle(jobs); jobs.sort(key=lambda j: first.get(st.champs[j[0]]["tags"][0], 2))
print("versao", st.version, "total", len(jobs), flush=True)
def score(t, full):
    """O quanto cada item da build é feito de verdade na altura em que ela põe: média do log2 da parcela, separada em começo e fim. E quantos quase ninguém faz."""
    out, none = [[], []], 0
    for n, i in enumerate(full, 1):
        near = [t["slots"][k][i]["there"] for k in (n - 1, n, n + 1) if i in t["slots"].get(k, {})]
        x = max(near, default=0); out[n > 3].append(math.log2(max(x, .002)))
        none += max((t["slots"][k][i]["share"] for k in t["slots"] if i in t["slots"][k]), default=0) < .01
    return [sum(l) / len(l) for l in out if l], none
rows, tot = [], {k: [0, 0, 0, 0] for k in ("antes", "agora")}
for champ, role in jobs:
    if time.time() - t0 > LIMIT: print("PAREI em", len(rows), "de", len(jobs)); break
    try:
        foe = s.engine.popular_foe(role, champ); e = foe and foe["champ"]
        rest = [r.choice(lanes[q][:25])["champ"] for q in ROLES if q != role]; theirs = [e, *[x for x in rest if x not in (e, champ)]]
        d = s.builds.data(champ, role, e)
        if not d: continue
        s.foes.warm(theirs)
        a, b = before(lambda: s.tailor.build(champ, role, e, theirs)), s.tailor.build(champ, role, e, theirs)
        if not a or not b: print("sem build", N(champ), role); continue
        t = s.builds.tables(d); me = s.tailor.lean(champ, t, s.tailor.me(champ, role, b["how"]), d["sum"], True)
        x, y = score(t, a["full"]), score(t, b["full"])
        for k, z in (("antes", x), ("agora", y)):
            tot[k][0] += z[0][0]; tot[k][1] += z[0][-1]; tot[k][2] += z[1]; tot[k][3] += 1
        pop = max(t["paths"], key=lambda k: t["paths"][k]["there"], default=()); late = [max(((v["there"], i) for i, v in t["slots"][n].items()), default=(0, 0))[1] for n in (4, 5, 6)]
        rows.append([champ, role, e, theirs, a["how"], b["how"], a["full"], b["full"], a.get("boots"), b.get("boots"), [round(z, 2) for z in me.lean[4]], list(pop), late, x, y, [b["why"].get(i) for i in b["full"]]])
    except Exception as ex: print("### EXCECAO", N(champ), role, repr(ex)[:140]); traceback.print_exc()
print("medidas", len(rows), "em", round(time.time() - t0), "s")
for k, (a, b, n, m) in tot.items(): print(f"### {k}: começo {a / (m or 1):.3f} | fim {b / (m or 1):.3f} | itens que quase ninguém faz {n} em {6 * m}")
diff = [x for x in rows if x[6] != x[7]]; print("### mudaram", len(diff), "| jeito novo", sum(x[4] != x[5] for x in rows))
cls = defaultdict(lambda: [0, 0, 0, 0, 0])
for x in rows:
    k = cls[st.champs[x[0]]["tags"][0]]; k[0] += 1; k[1] += x[13][0][-1]; k[2] += x[14][0][-1]; k[3] += x[13][1]; k[4] += x[14][1]
for k, v in cls.items(): print(f"### {k}: {v[0]} | fim {v[1] / v[0]:.2f} -> {v[2] / v[0]:.2f} | raros {v[3]} -> {v[4]}")
for x in rows:
    if x[4] != x[5]: print(f"  {N(x[0])} {x[1][:3]} {x[4]}->{x[5]} {x[10]} popular {[I(i) for i in [*x[11], *x[12]] if i]}\n      antes {[I(i) for i in x[6]]}\n      agora {[I(i) for i in x[7]]}")
open("saida/mede.json.gz", "wb").write(gzip.compress(json.dumps(rows, ensure_ascii=False).encode()))
