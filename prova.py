"""Varredura dos modos sem rota, do treino, dos picks e dos resumos com dados de verdade. Só campeão, item, runa e carta: nada de jogador."""
import json, os, re, sys, time, tempfile, traceback, gzip, random
os.environ["FITA_DATA"] = tempfile.mkdtemp(); sys.path.insert(0, os.environ.get("APP", "app"))
from collections import Counter, defaultdict
from pathlib import Path
from fita import config, demo, modes
from fita.config import Config
from fita.db import DB
from fita.service import Service
os.makedirs("saida", exist_ok=True)
MOCK = bool(os.environ.get("MOCK"))
c = Config(demo=MOCK); c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
db = DB(Path(os.environ["FITA_DATA"]) / "x.db")
s = Service(c, db, demo.FakeClient(), demo.fake_opgg, demo.static) if MOCK else Service(c, db, demo.FakeClient())
if MOCK: s.cards.get = demo.fake_cards
st = s.st; st.refresh(); I, N = st.item_name, st.champ_name; r = random.Random(int(os.environ.get("SEED", 23))); t0 = time.time()
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
LIMIT = float(os.environ.get("LIMIT", 1290))
lanes = {role: list(s.gg.lanes().get(role, [])) for role in ROLES}
champs = sorted(st.champs); r.shuffle(champs)
for role in ROLES:
    tot = sum(x["play"] for x in lanes[role]) / 2 or 1
    l = sorted(lanes[role], key=lambda x: -x["play"])
    print("taxas", role, "partidas", round(tot), [(x["name"], x["play"], x["pick"], round(x["play"] / tot, 4), x["ban"]) for x in [*l[:4], *l[len(l) // 2:len(l) // 2 + 3], *l[-3:]]])
print("versao", st.version, "rotas", {k: len(v) for k, v in lanes.items()}, "campeoes", len(champs))
bad = defaultdict(list); left = lambda: LIMIT - (time.time() - t0)
def flag(k, *a): bad[k].append(a)
ODD = re.compile(r"None|nan|undefined|\{|\}|  |\.\.|,\.| \.| ,|;\.|:\.|\(\)|\bItem \d")
def text(where, who, *ts):
    for t in ts:
        if t and ODD.search(str(t)): flag("texto estranho em " + where, who, t)
        if t and re.match(r"[a-zà-ú]", str(t)) and where in ("resumo", "luta"): flag("frase com minuscula em " + where, who, t)
stamp = lambda k: print(f"--- {k} aos {time.time() - t0:.0f}s", flush=True)

# 1. Arena e cartas: uma descarga só, depois é tudo conta
try:
    s.cards.refresh(wait=True); print("cartas", s.cards.table.get("patch"), "arena", s.arena.table.get("patch"), "erro", s.cards.error)
    kinds = Counter()
    for ch in champs:
        who = N(ch); v = s.arena.view(ch); k = s.cards.view(ch)
        if not v["build"]: flag("arena sem build", who); continue
        b = v["build"]; l = b["items"]
        kinds[len(l)] += 1
        if len(l) != 5: flag("arena com menos de cinco", who, [I(i) for i in l])
        if not b["boots"]: flag("arena sem bota", who)
        for name, x in [("build", l), *(("outra", o) for o in b["other"])]:
            if len(set(x)) != len(x): flag("arena item repetido", who, name, [I(i) for i in x])
            fam = Counter(f for i in x for f in s.arena.family(i))
            if any(n > 1 for n in fam.values()): flag("arena dois da mesma familia", who, name, [I(i) for i in x], [f for f, n in fam.items() if n > 1])
            sty = set().union(*(s.arena.style(i) for i in x)) if x else set()
            ap, ad = sum("ap" in s.arena.style(i) for i in x), sum("ad" in s.arena.style(i) for i in x)
            if ap and ad and min(ap, ad) >= 2: flag("arena mistura AP e AD", who, name, [I(i) for i in x])
            mana = [i for i in x if st.stat(i, "mana")]
            if mana and st.champs[ch].get("st") and not st.champs[ch]["st"][10] > 0: flag("arena mana em quem nao usa", who, name, [I(i) for i in mana])
        for i in {*l, *b["late"], *(i for o in b["other"] for i in o), *(x["id"] for x in v["prisma"])}:
            if not (st.items[i].get("maps") or {}).get("30"): flag("arena item que nao vende la", who, I(i), i)
        if len(v["prisma"]) < 20: flag("arena poucos prismaticos", who, len(v["prisma"]))
        if len(v["groups"]) != 3 or any(len(g["list"]) < 10 for g in v["groups"]): flag("arena cartas faltando", who, [len(g["list"]) for g in v["groups"]])
        if not k["groups"]: flag("desordem sem tier", who, k.get("error"))
        else:
            for g in k["groups"]:
                n = Counter(x["tier"] for x in g["list"])
                if not (n["S"] if "S" in n else n[max(n, key=lambda z: z == "S")]): flag("desordem cor sem S", who, g["color"], dict(n))
    print("tamanho das builds da arena", dict(kinds))
except Exception as ex: flag("EXCECAO arena " + repr(ex)[:120]); traceback.print_exc()
stamp("arena")

# 2. Picks, tier list, bans, resumos da rota
try:
    tiers = s.engine.lab.tiers(); print("tiers", {k: len(v) if hasattr(v, "__len__") else v for k, v in (tiers.get("lanes") or tiers).items()} if isinstance(tiers, dict) else type(tiers))
    for role in ROLES:
        there = {x["champ"] for x in lanes[role]}
        for n in range(3 if not MOCK else 1):
            pool = {q: [x["champ"] for x in lanes[q][:22]] for q in ROLES}
            theirs, ours = {}, {}
            for q in ROLES:
                a, b = r.sample(pool[q], 2) if len(pool[q]) > 1 else (pool[q][0], None)
                if a not in (*theirs.values(), *ours.values()): theirs[q] = a
                if b and b not in (*theirs.values(), *ours.values()): ours[q] = b
            foe = theirs.get(role); mates = {q: x for q, x in ours.items() if q != role}
            o = s.picks.best(role, foe, mates, theirs, taken=[*theirs.values(), *mates.values()], anyone=True, limit=6)
            rows = o if isinstance(o, list) else o.get("list") or o.get("picks") or []
            if not rows: flag("sem pick", role, foe and N(foe))
            seen = [x["champ"] for x in rows]
            if len(set(seen)) != len(seen): flag("pick repetido", role, [N(x) for x in seen])
            for x in rows:
                if x["champ"] not in there: flag("pick fora da rota", role, N(x["champ"]))
                if x["champ"] in (*theirs.values(), *mates.values()): flag("pick ja escolhido", role, N(x["champ"]))
                if not x.get("why"): flag("pick sem motivo", role, N(x["champ"]))
                text("pick", (role, N(x["champ"])), *(x.get("why") or []))
            print("  ", role, "contra", foe and N(foe), "->", [(N(x["champ"]), x.get("score")) for x in rows][:6])
            bans = s.engine.lab.bans(role, [(x["champ"], 1.) for x in lanes[role][:3]])
            if not bans: flag("sem ban", role)
            for b in bans: text("ban", role, b.get("why") if isinstance(b.get("why"), str) else " ".join(b.get("why") or []))
except Exception as ex: flag("EXCECAO picks " + repr(ex)[:120]); traceback.print_exc()
stamp("picks")
try:
    done = 0
    for role in ROLES:
        pool = [x["champ"] for x in lanes[role]]
        for n in range(26 if not MOCK else 4):
            if left() < 1000 and not MOCK: break
            me, foe = r.sample(pool, 2); ours, theirs = {role: me}, {role: foe}
            for q in ROLES:
                if q != role:
                    a, b = r.sample([x["champ"] for x in lanes[q][:30] if x["champ"] not in (me, foe, *ours.values(), *theirs.values())] or [None, None], 2)
                    ours[q], theirs[q] = a, b
            v = s.matchup.view(role, ours, theirs); done += 1
            who = f"{N(me)} contra {N(foe)} {role}"
            if not v: flag("resumo vazio", who); continue
            text("resumo", who, v["do"], v["say"], v["late"], v["title"], *(w["text"] for w in v["watch"]))
            text("resumo curto", who, v["short"])
            if done % 13 == 1: print("  ", who, "|", v["title"], "|", v["do"], "|", v["say"], "|", v["late"])
    print("resumos", done)
except Exception as ex: flag("EXCECAO resumo " + repr(ex)[:120]); traceback.print_exc()
stamp("resumos")

# 3. ARAM: resumo da luta, build sob medida, respostas e reservas
mode, out, n = modes.of("ARAM", 12), [], 0
for ch in champs:
    if left() < 20: print("PAREI por tempo no ARAM em", n, "de", len(champs)); break
    who = N(ch); n += 1
    try:
        rest = r.sample([x for x in champs if x != ch], 9); mates, theirs = rest[:4], rest[4:]
        got = {}
        def tell(info, follow, spare=None): got.update(info=info, follow=follow, spare=spare or got.get("spare"))
        s.fight.sheet(ch, mates, theirs, mode, tell)
        info = got["info"]; b, m, a = info["brief"], info.get("made"), info.get("aram") or {}
        if not b: flag("luta sem resumo", who)
        else: text("luta", who, b["title"], b["say"], b["do"], b["late"], *(w["text"] for w in b["watch"]))
        if not a.get("builds"): flag("aram sem build", who, a.get("n"))
        for x in a.get("builds") or []:
            l = x["items"]
            if len(set(l)) != len(l): flag("aram item repetido", who, x["title"], [I(i) for i in l])
            for i in l:
                if not st.sold(i, 12): flag("aram item que nao vende la", who, x["title"], I(i), i)
                if not st.final(i): flag("aram item que nao e final", who, x["title"], I(i), i)
                if st.clash(st.base(i), [st.base(k) for k in l if k != i]): flag("aram dois do mesmo grupo", who, x["title"], [I(k) for k in l]); break
        for k in ("boots", "start", "spells", "skills", "order", "pages"):
            if not a.get(k): flag("aram sem " + k, who)
        for i in a.get("boots") or []:
            if not st.sold(i, 12): flag("aram bota que nao vende la", who, I(i), i)
        if 11 in (a.get("spells") or []): flag("aram com golpear", who)
        for p in a.get("pages") or []:
            if not st.page_ok(p["page"]): flag("aram runas invalidas", who, p["page"])
        if not m: flag("aram sem sob medida", who); continue
        l = m["full"]
        if len(l) != 6: flag("aram sob medida sem seis", who, [I(i) for i in l])
        if len(set(l)) != len(l) or len({st.base(i) for i in l}) != len(l): flag("aram sob medida repetida", who, [I(i) for i in l])
        for i in l:
            if not st.sold(i, 12): flag("aram sob medida nao vende la", who, I(i), i)
            if st.clash(st.base(i), [st.base(k) for k in l if k != i]): flag("aram sob medida mesmo grupo", who, [I(k) for k in l]); break
            if not (m["why"] or {}).get(i): flag("aram item sem motivo", who, I(i))
            text("aram motivo", who, (m["why"] or {}).get(i))
        if not m.get("boots") and who != "Cassiopeia": flag("aram sob medida sem bota", who)
        elif m.get("boots") and not st.sold(m["boots"], 12): flag("aram bota da sob medida nao vende", who, I(m["boots"]))
        for x in got.get("spare") or []:
            if not st.sold(x["item"], 12): flag("aram reserva nao vende la", who, I(x["item"]))
            text("aram reserva", who, x["why"])
        for k, x in (info.get("answers") or {}).items():
            for i in x:
                if not st.sold(i, 12): flag("aram resposta nao vende la", who, k, I(i))
        if not got["follow"].get("order"): flag("aram painel sem ordem", who)
        out.append([ch, theirs, l, m.get("boots"), [m["why"].get(i) for i in l], b and [b["title"], b["say"], b["do"], b["late"]], [[x["item"], x["why"]] for x in got.get("spare") or []]])
        lane = s.fight.home(ch); cs = s.drill.combos(ch, lane)
        for x in cs:
            text("combo", who, x["name"], *(x["steps"] or []))
            if not x["steps"] and re.search(r"\b(the|with|and|of|to|combo|trick|tips?)\b", x["name"], re.I): flag("combo em ingles", who, x["name"])
    except Exception as ex: flag("EXCECAO aram " + repr(ex)[:120], who); traceback.print_exc()
stamp("aram")
print("conferidos", n)
for k, l in sorted(bad.items(), key=lambda x: -len(x[1])): print(f"### {k}: {len(l)}"); [print("   ", x) for x in l[:12]]
open("saida/varre2.json.gz", "wb").write(gzip.compress(json.dumps(out, ensure_ascii=False).encode()))
