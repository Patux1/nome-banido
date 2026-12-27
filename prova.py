"""Conferência final, com dados de verdade: ARAM, Arena, respostas prontas e a sob medida em todo campeão. Só campeão, item, runa e carta."""
import json, os, re, sys, time, tempfile, traceback, gzip, random
DATA = os.environ.get("FITA_DATA") or tempfile.mkdtemp(); os.environ["FITA_DATA"] = DATA; os.makedirs(DATA, exist_ok=True); sys.path.insert(0, os.environ.get("APP", "app"))
from collections import Counter, defaultdict
from pathlib import Path
from fita import config, demo, modes
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
c = Config(); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
s = Service(c, DB(Path(DATA) / "x.db"), demo.FakeClient()); st = s.st; st.refresh(); I, N = st.item_name, st.champ_name; r = random.Random(31); t0 = time.time()
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"); LIMIT = float(os.environ.get("LIMIT", 1280)); left = lambda: LIMIT - (time.time() - t0)
lanes = {q: list(s.gg.lanes().get(q, [])) for q in ROLES}; champs = sorted(st.champs); r.shuffle(champs)
bad = defaultdict(list)
def flag(k, *a): bad[k].append(a)
ODD = re.compile(r"None|nan|undefined|\{|\}|  |\.\.|,\.| \.| ,|;\.|:\.|\(\)|\bItem \d")
print("versao", st.version, "campeoes", len(champs), flush=True)
s.cards.refresh(wait=True)
mixed = []
for ch in champs:
    v = s.arena.view(ch); b = v["build"]
    if not b or len(b["items"]) != 5: flag("arena incompleta", N(ch), b and [I(i) for i in b["items"]]); continue
    for name, x in [("build", b["items"]), *(("outra", o) for o in b["other"])]:
        fam = Counter(f for i in x for f in s.arena.family(i))
        if any(n > 1 for n in fam.values()): flag("arena familia", N(ch), name, [I(i) for i in x])
        ap, ad = (sum(s.arena.style(i) == {k} for i in x) for k in ("ap", "ad"))
        if ap and ad: mixed.append((N(ch), name, [I(i) for i in x]))
print("--- arena com os dois tipos de dano:", len(mixed)); [print("   ", x) for x in mixed]
print("arena", round(time.time() - t0)); mode, n, spares, brief = modes.of("ARAM", 12), 0, Counter(), 0
for ch in champs:
    if left() < 700: print("PAREI no ARAM em", n); break
    n += 1; got = {}
    for _ in range(3):
        rest = r.sample([x for x in champs if x != ch], 9)
        def tell(info, follow, spare=None): got.update(info=info, follow=follow, spare=spare)
        try: s.fight.sheet(ch, rest[:4], rest[4:], mode, tell)
        except Exception as ex: flag("EXCECAO aram " + repr(ex)[:90], N(ch)); traceback.print_exc(); continue
        m = got["info"].get("made")
        if not m: flag("aram sem sob medida", N(ch)); continue
        l = m["full"]; spares[len(got.get("spare") or [])] += 1
        if len(l) != 6 or len({st.base(i) for i in l}) != 6: flag("aram sem seis", N(ch), [I(i) for i in l])
        for i in l:
            if not st.sold(i, 12): flag("aram fora da loja", N(ch), I(i))
            if st.clash(st.base(i), [st.base(k) for k in l if k != i]): flag("aram familia", N(ch), [I(k) for k in l]); break
            if not m["why"].get(i) or ODD.search(m["why"][i]): flag("aram motivo", N(ch), I(i), m["why"].get(i))
        full = got["follow"].get("full") or []
        if any(st.clash(st.base(i), [st.base(k) for k in full if k != i]) for i in full): flag("painel com familia repetida", N(ch), [I(i) for i in full])
print("aram", n, "respostas", dict(spares), round(time.time() - t0), flush=True)
done, spares = 0, Counter()
jobs = [(x["champ"], q) for q, l in lanes.items() for x in l]; r.shuffle(jobs)
for champ, role in jobs:
    if left() < 15: print("PAREI no Rift em", done, "de", len(jobs)); break
    try:
        foe = s.engine.popular_foe(role, champ); e = foe and foe["champ"]
        for k in range(2):
            theirs = [e, *[x for x in (r.choice(lanes[q][:30])["champ"] for q in ROLES if q != role) if x not in (e, champ)]]
            o = s.tailor.build(champ, role, e, theirs); done += not k
            if not o: flag("rift sem sob medida", N(champ), role); break
            l = o["full"]
            if len(set(l)) != 6: flag("rift sem seis", N(champ), role, [I(i) for i in l])
            for i in l:
                if not st.ranked(i) or st.clash(i, [x for x in l if x != i]): flag("rift item", N(champ), role, [I(x) for x in l]); break
                if not o["why"].get(i) or ODD.search(o["why"][i]): flag("rift motivo", N(champ), role, I(i), o["why"].get(i))
            f = s.builds.follow(o)["full"]
            if any(st.clash(i, [x for x in f if x != i]) for i in f): flag("painel com familia repetida", N(champ), role, [I(i) for i in f])
            sp = s.tailor.spare(champ, role, e, theirs, l); spares[len(sp)] += 1
            for x in sp:
                if ODD.search(x["why"]): flag("reserva texto", N(champ), x["why"])
        for o in s.builds.stats(champ, role, e) if left() > 200 else []:
            f = s.builds.follow(o)["full"]
            if any(st.clash(i, [x for x in f if x != i]) for i in f): flag("painel com familia repetida", N(champ), role, o["id"], [I(i) for i in f])
    except Exception as ex: flag("EXCECAO rift " + repr(ex)[:90], N(champ), role); traceback.print_exc()
print("rift", done, "de", len(jobs), "respostas", dict(spares), round(time.time() - t0))
for k, l in sorted(bad.items(), key=lambda x: -len(x[1])): print(f"### {k}: {len(l)}"); [print("   ", x) for x in l[:12]]
print("fim, problemas:", sum(map(len, bad.values())))
json.dump(dict(ok=1), open("saida/ok.json", "w"))
