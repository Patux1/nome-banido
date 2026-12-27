"""As opções de build: runas e itens com quanto cada um vence, para você escolher antes de mandar para o jogo.

Os números somam os confrontos mais comuns do campeão no OP.GG, e o do seu rival quando ele já é conhecido.
O OP.GG não cruza runa com item, então cada opção traz as duas taxas separadas. A de item é sempre mais alta,
porque só conta quem chegou a fechar os três: serve para comparar caminho com caminho, não com a runa.
"""
import math
import threading
from collections import Counter, OrderedDict

from .aram import face
from .opgg import ELOS, TIERS
from .stats import DIMS, SMITE, center, shrink

logit = lambda p: math.log(p / (1 - p))
sig = lambda x: 1 / (1 + math.exp(-x))

FOES = 5                    # quantos confrontos comuns entram na soma
DUEL = 100                  # jogos contra o seu rival para o confronto abrir a lista
FEW = 30                    # jogos que a página de runas precisa ter para valer em uma rota em que o campeão quase não aparece
BARE = {2003, 3865}         # só o suporte começa sem item de rota: o dele vem à parte, e o OP.GG lista as poções
# que jeito de itemizar cada runa principal costuma acompanhar. Só decide que runa anda com que itens nas opções alternativas.
# 8359 (Cleptomancia) e 8466 (Titanato) entram no 27.1: a primeira dá ouro para quem alterna habilidade e ataque, a outra rende em luta longa para quem tem vida
FITS = {8005: "contato critico lutador", 8008: "contato critico", 8021: "contato critico lutador mago", 8010: "lutador magoduro contato mago", 8112: "mago letal magoduro",
        8128: "mago letal critico magoduro", 9923: "critico letal contato", 8351: "apoio tanque contato", 8359: "critico contato letal lutador mago apoio", 8360: "tanque mago", 8369: "mago letal critico magoduro",
        8437: "tanque lutador", 8439: "tanque lutador", 8465: "apoio tanque", 8466: "tanque lutador magoduro", 8214: "apoio mago", 8229: "mago letal magoduro", 8230: "mago lutador tanque contato magoduro",
        8992: "mago magoduro"}


class Sum:
    """Guias de confronto do mesmo campeão, somados."""
    KINDS = ("runes", "pages", "paths", "deep", "boots", "start", "spells", "skills", "last")

    def __init__(self, st):
        self.st, self.foes = st, []
        for k in self.KINDS:
            setattr(self, k, {})
        self.slots, self.orders, self.shards, self.shape = {n: {} for n in range(1, 7)}, {}, {}, {}

    @staticmethod
    def plus(acc, key, x):
        a = acc.setdefault(key, [0, 0])
        a[0] += x["play"]
        a[1] += x["win"]

    def fix(self, ids):
        """Os itens como se compram na ranqueada. None se algum não existe nela."""
        out = [self.st.shop(i) for i in ids]
        return tuple(out) if out and None not in out and len(set(out)) == len(out) else None

    def path(self, ids, x):
        ids = self.fix(ids)
        if ids and all(i in self.st.legendary for i in ids):
            key = tuple(sorted(ids))                     # a mesma compra em outra ordem é a mesma opção
            self.plus(self.paths if len(ids) == 3 else self.deep, key, x)
            self.shape.setdefault(key, Counter())[ids] += x["play"]

    def add(self, foe, g):
        pages = g.get("rune_pages") or []
        self.foes.append({"champ": foe, "n": sum(p["play"] for p in pages)})
        for p in pages:
            self.plus(self.pages, (p["primary_page_id"], p["secondary_page_id"]), p)
        for b in [b for p in pages for b in p.get("builds") or []] or g.get("runes") or []:
            key = rune_key(b)
            self.plus(self.runes, key, b)
            self.shape.setdefault(key, Counter())[page_of(b)] += b["play"]
            if b.get("stat_mod_ids"):
                self.shards.setdefault(key, Counter())[tuple(b["stat_mod_ids"])] += b["play"]
        got = set()
        for depth in g.get("combination_items") or []:
            for x in depth.get("items") or []:
                if len(x["ids"]) >= 3:
                    got.add(tuple(x["ids"]))
                    self.path(x["ids"], x)
        for x in g.get("core_items") or []:              # amostra menor que a dos caminhos: só entra o que falta neles
            if len(x["ids"]) == 3 and tuple(x["ids"]) not in got:
                self.path(x["ids"], x)
        for depth in g.get("single_items") or []:
            for x in depth.get("items") or []:
                ids = self.fix(x["ids"])
                if ids and ids[0] in self.st.legendary and depth["depth"] in self.slots:
                    self.plus(self.slots[depth["depth"]], ids[0], x)
        for x in g.get("last_items") or []:
            ids = self.fix(x["ids"])
            if ids:
                self.plus(self.last, ids[0], x)
        for x in g.get("boots") or []:
            ids = self.fix(x["ids"])
            if ids:
                self.plus(self.boots, ids[0], x)
        for k in ("starter_items", "summoner_spells", "skill_masteries"):
            for x in g.get(k) or []:
                self.plus({"starter_items": self.start, "summoner_spells": self.spells, "skill_masteries": self.skills}[k], tuple(sorted(x["ids"]) if k == "summoner_spells" else x["ids"]), x)
        for x in [x for m in g.get("skill_masteries") or [] for x in m.get("builds") or []] or g.get("skills") or []:
            self.plus(self.orders, tuple(x["order"]), x)

    def feed(self, o):
        """Quando não há guia de confronto, a amostra é o resumo do campeão na rota: a página, o caminho e os itens mais jogados nela."""
        self.add(None, {**{k: many(o, k) for k in ("runes", "core_items", "boots", "starter_items", "summoner_spells", "skill_masteries", "skills")},
                        "single_items": [{"depth": n, "items": many(o, k)} for n, k in ((4, "fourth_items"), (5, "fifth_items"), (6, "sixth_items"))]})
        self.foes = []

    @property
    def n(self):
        return sum(f["n"] for f in self.foes)

    def best_shape(self, key):
        """A ordem mais jogada dessa opção."""
        return self.shape[key].most_common(1)[0][0]


def many(o, k):
    """As linhas de uma parte do resumo que têm jogo. O OP.GG manda uma só ou uma lista."""
    v = (o or {}).get(k)
    return [x for x in ([v] if isinstance(v, dict) else v or []) if x.get("play")]


rune_key = lambda b: (b["primary_page_id"], tuple(b["primary_rune_ids"]), b["secondary_page_id"], tuple(sorted(b["secondary_rune_ids"])))
page_of = lambda b: ((b["primary_page_id"], *b["primary_rune_ids"]), (b["secondary_page_id"], *b["secondary_rune_ids"]))
top = lambda acc: max(acc, key=lambda k: acc[k][0], default=None)


# quantos jogos valem para acreditar pela metade: (na diferença geral, na diferença que só existe contra esse rival).
# Diferença entre páginas de runa costuma ser de um ponto; entre itens na mesma posição, de uns dois
TRUST = {"runes": (1500, 2500), "paths": (900, 2000), "deep": (900, 2000), "boots": (1000, 2000), "slots": (700, 1500)}
# e para acreditar que contra ele as pessoas mudam mesmo de escolha. O OP.GG guarda poucos jogos do começo, dos feitiços e das habilidades de cada confronto
HABIT = {"start": 25, "spells": 25, "skills": 25}


def merge(general, duel=None, kind="slots", whole=None, whole_duel=None):
    """Junta o geral com o confronto: {chave: linha}. O geral puxa para a média da categoria e o confronto puxa para o geral.
    `edge` é quanto a opção rende acima da média, em pontos, já descontada a sorte de amostra pequena.
    `there` é a parcela que faz isso contra esse rival, e `turn`, o quanto ela cresce ou encolhe perto dos outros rivais (0,7 é o dobro). É aqui que a rota aparece:
    a vitória de cada item quase não muda de um rival para outro, mas o que as pessoas compram muda muito (Volibear faz Semblante contra Akali, e contra Yasuo não)."""
    k, kd = TRUST.get(kind, TRUST["slots"])
    def base(acc):
        n, w = sum(a[0] for a in acc.values()), sum(a[1] for a in acc.values())
        return (w + 25) / (n + 50)
    duel = duel or {}
    bg = base(whole or general)
    bd = base(whole_duel or duel) if duel else bg
    tot, vtot, out = sum(a[0] for a in general.values()) or 1, sum(a[0] for a in duel.values()), {}
    others, hold = tot - vtot if tot - vtot >= 60 else 0, HABIT.get(kind, 120)          # a soma já inclui o confronto: a comparação é com os outros rivais
    for key in dict.fromkeys([*general, *duel]):
        (n, w), (vn, vw) = general.get(key, (0, 0)), duel.get(key, (0, 0))
        lift = logit(shrink(w, n, k, bg)) - logit(bg)
        p = shrink(vw, vn, kd, sig(logit(bd) + lift)) if duel else sig(logit(bg) + lift)
        usual = max(0, n - vn) / others if others else n / tot
        there = (hold * usual + vn) / (hold + vtot) if duel else n / tot
        out[key] = {"n": n, "w": w, "vn": vn, "vw": vw, "edge": 100 * (p - (bd if duel else bg)), "share": n / tot, "there": there, "usual": usual, "turn": math.log((there + .04) / (usual + .04)) if duel and others else 0.}
    return out


def rate(r):
    """A linha que vai para a tela: jogos e taxa crua, no geral e contra o rival."""
    return {"n": r["n"], "wr": r["w"] / r["n"] if r["n"] else None, "vs": {"n": r["vn"], "wr": r["vw"] / r["vn"]} if r["vn"] >= 20 else None}


class Builds:
    def __init__(self, svc):
        self.svc, self.memo, self.lock, self.shown = svc, OrderedDict(), threading.RLock(), OrderedDict()

    st = property(lambda self: self.svc.st)
    gg = property(lambda self: self.svc.engine.gg)

    # --- a soma -----------------------------------------------------------------
    def data(self, champ, role, enemy=None):
        """Os guias somados, o do confronto e a ficha do campeão NESTA rota. A build muda com ela (Malphite é tanque no topo e mago no meio), então número de outra rota
        nunca entra. Se ele quase não aparece aqui, valem os poucos jogos que existem, com `rare` avisando. None se ninguém joga com ele nesta rota."""
        stamp = (self.st.version, self.svc.db.get("meta_at"), self.gg.fresh_after, self.gg.turn)
        key = (champ, role, enemy, self.gg.elo())
        with self.lock:
            hit = self.memo.get(key)
            if hit and hit[0] == stamp:
                self.memo.move_to_end(key)
                return hit[1]
        lanes = self.gg.base()                           # os guias de confronto são todos de Esmeralda para cima
        lane = {c["champ"]: c for c in lanes[role]}
        me, over = lane.get(champ), None
        if not me:
            me, over = self.rare(champ, role)
            if not me:
                return None
        first = self.svc.engine.popular_foe(role, champ)
        ask = lambda foe: self.gg.matchup(role, me["name"], foe["name"])
        # cada guia leva uns dois segundos: em duas levas, tudo ao mesmo tempo, a build inteira fica pronta em cinco
        self.gg.many([*(lambda f=f: ask(f) for f in (first, lane.get(enemy)) if f), *(lambda t=t: self.gg.overall(role, me["name"], t) for t in (None, *(t for _, t, _ in self.elos())))])
        g = ask(first) if first else None
        common = sorted((c for c in (g or {}).get("counters") or [] if c["champion_id"] in lane and c["champion_id"] != champ), key=lambda c: -c["play"])
        want = [first["champ"]] if g else []
        for c in common:
            if len(want) < FOES and c["champion_id"] not in want and c["play"] >= 60:
                want.append(c["champion_id"])
        duel = ask(lane[enemy]) if enemy in lane else None
        if duel and enemy not in want:
            want.append(enemy)
        self.gg.many([lambda f=f: ask(lane[f]) for f in want[1:] if f != enemy])
        whole = Sum(self.st)
        for foe in want:
            whole.add(foe, duel if foe == enemy else g if foe == want[0] and g else ask(lane[foe]) or {})
        whole.foes.sort(key=lambda f: -f["n"])
        one = None
        if duel:
            one = Sum(self.st)
            one.add(enemy, duel)
        pick, over = self.gg.elo(), over or self.gg.overall(role, me["name"]) or {}
        if not whole.runes and over:
            whole.feed(over)
        out = {"me": me, "sum": whole, "duel": one, "over": over, "guide": duel or g or {}, "rare": me["play"] if me.get("rare") else 0,
               "elo": pick and self.gg.overall(role, me["name"], ELOS[pick][0]) or None}
        with self.lock:
            self.memo[key] = (stamp, out)
            while len(self.memo) > 24:
                self.memo.popitem(last=False)
        return out

    def rare(self, champ, role):
        """(ficha, resumo) de um campeão que o OP.GG não lista nesta rota. Pergunta por ele mesmo assim, e abre para todos os elos se for preciso. (None, None) se ninguém joga."""
        name, (_, home, _) = self.svc.aram.name(champ), self.gg.spots().get(champ, (0, None, None))
        if not name:
            return None, None
        usual = home and self.gg.overall(home, name)
        for tier in (None, "all"):
            o = self.gg.overall(role, name, tier)
            page = (many(o, "runes") or [None])[0]
            if page and page["play"] >= FEW and many(o, "core_items") and not self.elsewhere(role, o, usual):
                return {"champ": champ, "name": name, "play": page["play"], "win": page["win"], "pick": 0., "ban": 0, "tier": None, "rank": 0, "prev": None, "rare": True}, o
        return None, None

    @staticmethod
    def elsewhere(role, o, usual=None):
        """A resposta é de outra rota? Golpear é só da selva, começar sem item de rota é só do suporte, e resposta igual à da rota principal dele é a da rota principal."""
        ids = lambda k: ((many(o, k) or [{}])[0].get("ids") or [])
        spells, start = ids("summoner_spells"), ids("starter_items")
        return bool(spells and (SMITE in spells) != (role == "JUNGLE") or start and (set(start) <= BARE) != (role == "UTILITY") or usual and usual.get("runes") == o.get("runes"))

    # --- peças ------------------------------------------------------------------------
    def tables(self, d):
        """Runas, caminhos, botas e itens por posição, já com o confronto dentro."""
        if "tables" not in d:
            s, v = d["sum"], d.get("duel")
            get = lambda k: merge(getattr(s, k), v and getattr(v, k), k)
            d["tables"] = {"runes": merge(s.runes, v and v.runes, "runes", s.pages, v and v.pages), "paths": get("paths"), "deep": get("deep"), "boots": get("boots"), "last": get("last"),
                           "start": get("start"), "spells": get("spells"), "skills": get("skills"), "slots": {n: merge(s.slots[n], v and v.slots[n]) for n in s.slots}}
        return d["tables"]

    def taste(self, items, count=None):
        """O perfil de um conjunto de itens em etiquetas, para medir parecença."""
        c = Counter()
        for i in items:
            for t in self.st.items.get(i, {}).get("tags", []):
                c[t] += count[i] if count else 1
        return c

    def like(self, i, taste):
        tags = self.st.items.get(i, {}).get("tags", [])
        size = math.sqrt(sum(v * v for v in taste.values())) or 1
        return sum(taste[t] for t in tags) / size / math.sqrt(len(tags) or 1)

    def later(self, d, core):
        """O que vem depois dos três: até três opções para cada posição, do jeito desse caminho e sem repetir família."""
        t, have, taste, out = self.tables(d), set(core), self.taste(core), []
        follow = Counter()                                  # quem já fez esses três e emendou outro
        for key, r in t["deep"].items():
            if have <= set(key):
                for i in set(key) - have:
                    follow[i] += r["n"]
        for n in (4, 5, 6):
            rows = []
            for i, r in t["slots"][n].items():
                if i in have or self.st.clash(i, core) or r["n"] < 5:
                    continue
                fit = self.like(i, taste)
                if fit >= .35 or follow[i] >= 10:
                    rows.append((r["n"] * (.4 + fit) + 3 * follow[i], i, r))
            out.append([dict(rate(r), id=i) for _, i, r in sorted(rows, key=lambda x: -x[0])[:3]])
        return [x for x in out if x]

    def full(self, core, later):
        """Os seis itens: o caminho e o mais comum de cada posição seguinte."""
        out = list(core)
        for row in later:
            i = next((x["id"] for x in row if not self.st.clash(x["id"], out)), None)
            if i and len(out) < 6:
                out.append(i)
        return out

    def lead(self, d, kind, plain=False):
        """O que mais fazem nessa rota contra o seu rival. Sem rival, ou com `plain`, o que mais fazem na rota."""
        rows = self.tables(d)[kind]
        return max(rows, key=lambda k: (0 if plain else rows[k]["there"], rows[k]["n"]), default=None)

    def shift(self, d):
        """O que as pessoas mudam de verdade contra o seu rival, do que mais muda para o que menos muda: [{what, slot, ids, here, usual, n}].
        `here` é a parcela que faz isso contra ele, e `usual`, contra os outros rivais comuns. Só entra o que passa da sorte de uma amostra pequena."""
        s, v, out = d["sum"], d.get("duel"), []
        if not v or v.n < DUEL:
            return []
        def look(what, whole, mine, slot=0, least=.06, wear=lambda k: [k], once=False):
            a, b = Counter(), Counter()                          # contra ele, contra os outros
            for acc, c in ((whole, b), (mine, a)):
                for k, (n, _) in acc.items():
                    for x in wear(k):
                        c[x] += n
            here, tot = sum(n for n, _ in mine.values()), sum(n for n, _ in whole.values())
            rest = tot - here
            if here < 80 or rest < 200:
                return
            rows = []
            for x in b:
                p, q = a[x] / here, max(0, b[x] - a[x]) / rest
                luck = 2.5 * math.sqrt(max(p, q, .01) * (1 - min(max(p, q), .99)) * (1 / here + 1 / rest))
                if max(p, q) >= least and abs(p - q) > luck and abs(math.log((p + .02) / (q + .02))) >= .3:
                    rows.append({"what": what, "slot": slot, "ids": list(x) if isinstance(x, tuple) else [x], "here": round(p, 4), "usual": round(q, 4), "n": here, **({"key": x in heads} if what == "runa" else {})})
            out.extend(sorted(rows, key=lambda r: (r["here"] < r["usual"], weight(r)))[:1] if once else rows)      # um só: o que passam a fazer diz mais que o que deixam de fazer
        heads = {k[1][0] for k in s.runes}
        weight = lambda r: -abs(math.log((r["here"] + .02) / (r["usual"] + .02))) * math.sqrt(max(r["here"], r["usual"]))
        look("runa", s.runes, v.runes, wear=lambda k: {*k[1], *k[3]}, least=.1)
        for n in (1, 2, 3):
            look("item", s.slots[n], v.slots[n], n)
        look("bota", s.boots, v.boots)
        look("inicio", s.start, v.start, least=.15, once=True)
        look("feitico", s.spells, v.spells, least=.15, once=True)
        return sorted(out, key=weight)

    def bits(self, d, plain=False):
        """Começo, bota, feitiços e habilidades: a rota decide tudo isso, então vale o que mais fazem contra o seu rival. `plain` não olha para ele."""
        s, over = d["sum"], d["over"]
        pick = lambda kind, k: list(self.lead(d, kind, plain) or (many(over, k)[0]["ids"] if many(over, k) else []))
        order = over.get("skills") if isinstance(over.get("skills"), dict) else None
        skills = pick("skills", "skill_masteries")
        same = {o: v for o, v in s.orders.items() if skills and self.maxes(o) == skills}
        return {"start": [i for i in pick("start", "starter_items") if i in self.st.items], "boots": self.lead(d, "boots", plain) or next((b for x in many(over, "boots") for b in [self.st.shop(x["ids"][0])] if b), None),
                "spells": pick("spells", "summoner_spells"), "skills": skills, "order": list(top(same or s.orders) or (order or {}).get("order") or [])}

    @staticmethod
    def maxes(order):
        """Em que ordem as habilidades chegam no máximo."""
        last = {}
        for n, k in enumerate(order):
            if k != "R":
                last[k] = (-order.count(k), n)
        return sorted(last, key=lambda k: last[k])

    def fits(self, key, core):
        """Essa runa principal combina com o jeito desses itens?"""
        return face(self.st, core) in FITS.get(key[1][0], "").split()

    # --- as opções ----------------------------------------------------------------------
    def option(self, d, id, group, title, sub, rk, pk, plain=False, **kw):
        """Uma opção inteira a partir da chave da runa e da chave do caminho. `plain`: a da rota, sem nada que dependa do rival."""
        t, s, v, b = self.tables(d), d["sum"], None if plain else d.get("duel"), self.bits(d, plain)
        near = lambda kind, k: v if v and getattr(v, kind).get(k, (0,))[0] >= 30 else s                      # a ordem de compra e os fragmentos também mudam com o rival
        page = [list(x) for x in s.best_shape(rk)]
        core = list(near("paths", pk).best_shape(pk)) if pk else []
        bits = near("runes", rk).shards.get(rk) or s.shards.get(rk)
        later = self.later(d, core) if core else []
        return dict({"id": id, "group": group, "title": title, "sub": sub, "tags": [], "page": page, "shards": list(bits.most_common(1)[0][0]) if bits else [5008, 5008, 5001],
                     "runes": rate(t["runes"][rk]), "items": core, "path": rate(t["paths"][pk]) if pk else None, "later": later, "full": self.full(core, later)}, **dict(b, **kw))

    def stats(self, champ, role, enemy=None):
        """As opções que saem dos números. A rota vem primeiro: com o rival na mesa, abrem a lista a mais jogada e a que mais vence CONTRA ELE.
        Depois vêm a mais popular do seu elo, a da rota sem olhar o rival, as alternativas e as de outros elos."""
        d = self.data(champ, role, enemy)
        if not d or not d["sum"].runes:
            return self.fallback(champ, role, d)
        t, out, used = self.tables(d), [], {}
        runes, paths = t["runes"], t["paths"]
        tot = lambda rows: sum(r["n"] for r in rows.values()) or 1
        solid = lambda rows, share: [k for k in sorted(rows, key=lambda k: -rows[k]["n"]) if rows[k]["n"] >= max(40, share * tot(rows))] or sorted(rows, key=lambda k: -rows[k]["n"])[:1]
        rs, ps = solid(runes, .04), solid(paths, .04)
        name = lambda k: self.st.runes.get(k[1][0], {}).get("name", "outra runa")

        def add(id, title, sub, rk, pk, **kw):
            if (rk, pk) in used:                             # mesma runa e mesmos itens: vira etiqueta em vez de repetir o cartão
                used[(rk, pk)]["tags"].append(kw.pop("tag", title.lower()))
                return
            kw.pop("tag", None)
            used[(rk, pk)] = o = self.option(d, id, "numeros", title, sub, rk, pk, **kw)
            out.append(o)
        r0, p0 = rs[0], ps[0] if ps else None
        pick, mine, foe = self.gg.elo(), None, d["duel"] and d["duel"].n >= DUEL and self.st.champ_name(enemy)
        x = d["elo"] and self.from_overall(d, d["elo"])
        best = max(ps, key=lambda k: paths[k]["edge"]) if ps else None
        fine = [k for k in rs if not best or self.fits(k, best)] or rs
        boots = {b: r for b, r in t["boots"].items() if r["share"] >= .08}
        def winner(title):
            add("vence", title, "a melhor taxa entre as que têm muitos jogos", max(fine, key=lambda k: runes[k]["edge"]), best, tag=title[:1].lower() + title[1:],
                **({"boots": max(boots, key=lambda b: boots[b]["edge"])} if boots else {}))
        if foe:
            rv, pv = self.lead(d, "runes"), self.lead(d, "paths")
            if pv and not self.fits(rv, pv):                 # a runa e os itens vêm de listas separadas: não vale juntar runa de um jeito de jogar com item de outro
                rv = max([k for k in runes if self.fits(k, pv) and runes[k]["there"] >= .5 * runes[rv]["there"]] or [rv], key=lambda k: runes[k]["there"])
            add("popular", f"Mais jogada contra {foe}", "o que mais fazem nessa rota contra esse rival", rv, pv)
            winner(f"Maior vitória contra {foe}")
        if x:                                                # filtro de elo: sem rival na mesa, a mais jogada dele abre a lista, e é ela a "mais popular"
            rk, pk, extra = x
            if (rk, pk) in used:
                used[(rk, pk)]["tags"].append(f"mais popular {ELOS[pick][2]}")
                mine = used[(rk, pk)]
            else:
                used[(rk, pk)] = mine = dict(self.bits(d), id="elo" if foe else "popular", group="numeros", title=f"Mais popular {ELOS[pick][2]}", sub="só com jogos desse elo", tags=[], **extra)
                out.append(mine)
        if mine or foe:
            add("geral", "Mais popular de Esmeralda para cima" if mine else "Mais popular na rota", "o padrão de quem joga com ele, sem olhar o rival" if foe else "o padrão de quem joga com ele", r0, p0, plain=True)
        else:
            add("popular", "Mais popular", "o padrão de quem joga com ele", r0, p0)
        if not foe:
            winner("Maior taxa de vitória")
        keys = {k[1][0] for k, _ in used}
        for k in rs:                                         # outra runa principal, com o caminho mais jogado que combina com ela
            if len(out) >= (6 if foe else 5):
                break
            if k[1][0] not in keys:
                keys.add(k[1][0])
                free = [p for p in ps if self.fits(k, p)] or ps
                fresh = [p for p in free if p not in {x for _, x in used}] or free
                add(f"alt{len(out)}", f"Com {name(k)}", "outra runa principal", k, fresh[0] if fresh else None)
        for p in ps:                                         # e outro jeito de itemizar, se nenhum cartão mostrou ainda
            if len(out) >= (7 if foe else 6):
                break
            if p not in {x for _, x in used} and all(len(set(p) & set(x or ())) <= 1 for _, x in used):
                k = next((k for k in rs if self.fits(k, p)), rs[0])
                add(f"alt{len(out)}", f"Começando por {self.st.item_name(d['sum'].best_shape(p)[0])}", "outro caminho de itens", k, p)
        for id, tier, title in self.elos():
            if mine and tier == ELOS[pick][0]:
                continue
            o = self.gg.overall(role, d["me"]["name"], tier)
            x = o and self.from_overall(d, o)
            if x:
                rk, pk, extra = x
                if (rk, pk) in used:
                    used[(rk, pk)]["tags"].append(f"mais popular {title}")
                else:
                    used[(rk, pk)] = o = dict(self.bits(d), id=id, group="numeros", title=f"Mais popular {title}", sub="só com jogos desse elo", tags=[], **extra)
                    out.append(o)
        return out

    def flavor(self, options, champ, role):
        """O que é seu: quantas vezes você já abriu assim e qual delas combina com seu jeito de jogar."""
        eng = self.svc.engine
        rows = [r for r in eng.data()["me"] if r["champ"] == champ and r["role"] == role]
        for o in options:
            did = [r for r in rows if len(o["items"]) > 1 and set(o["items"][:2]) <= set(r["data"]["items"])]
            o["mine"] = [len(did), sum(r["win"] for r in did)] if did else None
        v = eng.my_vector(role)
        lean = dict(zip(DIMS, center(v["vec"])))
        # quem morre muito ou joga na frente aproveita item de resistência; quem joga solto aproveita dano
        need = lean["frente"] * .6 - lean["cautela"] * .6 if v["games"] or any(self.svc.cfg["prefs"].values()) else 0
        hard = [(eng.tankiness(o["full"][:4]), o) for o in options if o["items"]]
        if abs(need) > .15 and hard and max(t for t, _ in hard) - min(t for t, _ in hard) >= .25:
            best = max(hard, key=lambda x: (x[0] if need > 0 else -x[0], (x[1]["path"] or {}).get("wr") or 0))[1]
            best["tags"].append("combina com você")
            best["fit"] = "Tem mais resistência, e você costuma sofrer mais dano ou morrer acima da média." if need > 0 else "Foca mais em dano, e você se expõe pouco."
        return options

    def elos(self):
        """Quais recortes de elo valem a consulta: o que você filtrou, ou o seu, e o topo."""
        pick, mine = self.gg.elo(), next((r["tier"] for r in self.svc.db.get("rank") or [] if r["queueType"] == "RANKED_SOLO_5x5"), None)
        own = [("elo", ELOS[pick][0], ELOS[pick][2])] if pick else [("elo", *TIERS[mine])] if mine in TIERS else []
        return own + ([] if own and own[0][1] == "master_plus" else [("mestre", "master_plus", "do Mestre para cima")])

    def from_overall(self, d, o):
        """A opção de um recorte de elo: o OP.GG só dá a runa e o caminho mais jogados dele. `d` pode faltar, quando só interessam os itens."""
        rows = lambda k: [x for x in many(o, k) if x.get("ids")]
        rune, core = o.get("runes"), rows("core_items")
        rune = rune[0] if isinstance(rune, list) and rune else rune
        ids = Sum(self.st).fix(core[0]["ids"]) if core else None
        if not isinstance(rune, dict) or not rune.get("play") or not ids or len(ids) != 3 or rune["play"] < 100:
            return None
        line = lambda x: {"n": x["play"], "wr": x["win"] / x["play"], "vs": None}
        later, seen = [], set(ids)
        for k in ("fourth_items", "fifth_items", "sixth_items"):
            row = [dict(line(x), id=i) for x in rows(k) for i in [self.st.shop(x["ids"][0])] if i and i not in seen and not self.st.clash(i, ids)][:3]
            if row:
                later.append(row)
        boots = next((b for x in rows("boots") for b in [self.st.shop(x["ids"][0])] if b), None)
        extra = {"page": [list(x) for x in page_of(rune)], "shards": rune.get("stat_mod_ids") or [5008, 5008, 5001], "runes": line(rune), "items": list(ids), "path": line(core[0]),
                 "later": later, "full": self.full(ids, later)}
        if boots:
            extra["boots"] = boots
        for name, k in (("start", "starter_items"), ("spells", "summoner_spells"), ("skills", "skill_masteries")):       # o começo, os feitiços e as habilidades também são desse elo
            got = [i for i in (rows(k) or [{"ids": []}])[0]["ids"] if name != "start" or i in self.st.items]
            if got:
                extra[name] = got
        order = next((x["order"] for x in many(o, "skills") if x.get("order")), None)
        if order and extra.get("skills") == self.maxes(order):
            extra["order"] = list(order)
        elif d and extra.get("skills"):                      # sem a ordem nível a nível desse elo, vale a mais jogada que chega no mesmo lugar
            same = {k: v for k, v in d["sum"].orders.items() if self.maxes(k) == extra["skills"]}
            extra["order"] = list(top(same) or ())
        return rune_key(rune), tuple(sorted(ids)), extra

    def fallback(self, champ, role, d):
        """Sem guia de confronto (campeão raro na rota), vale o resumo geral."""
        pick = self.gg.elo()
        for o, title in ((d and d["elo"], f"Mais popular {ELOS[pick][2]}"), (d and d["over"], "Mais popular")):
            x = o and self.from_overall(d, o)
            if x:
                return [dict(self.bits(d), id="popular", group="numeros", title=title, sub="poucos jogos nessa rota", tags=[], **x[2])]
        return []

    def quick(self, champ, role):
        """A mais jogada nesta rota, em um pedido só. É ela que vai para o cliente no segundo em que você confirma o campeão, enquanto a conta inteira chega.
        None se ele quase não aparece nesta rota: aí a conta inteira é que procura."""
        pick, me = self.gg.elo(), next((c for c in self.gg.base()[role] if c["champ"] == champ), None)
        for tier in ([ELOS[pick][0]] if pick else []) + [None] if me else []:
            o = self.gg.overall(role, me["name"], tier)
            d = {"sum": Sum(self.st), "over": o or {}}
            x = o and self.from_overall(d, o)
            if x:
                return dict(self.bits(d), id="popular", group="numeros", title=f"Mais popular {ELOS[pick][2]}" if tier else "Mais popular", sub="", tags=[], **x[2])
        return None

    # --- o que os outros módulos usam ------------------------------------------------------
    def view(self, champ, role, enemy=None, theirs=(), live=None, have=(), how=None):
        """Tudo que a tela de escolha precisa, menos pros e mains, que chegam depois."""
        d = self.data(champ, role, enemy)
        out = {"champ": champ, "role": role, "enemy": enemy if d and d["duel"] else None, "asked": enemy, "options": [], "auto": self.svc.cfg["auto_pick"], "rare": d["rare"] if d else 0, "home": self.gg.spots().get(champ, (0, None, None))[1],
               "from": {"foes": d["sum"].foes, "n": d["sum"].n} if d else None, "shift": self.shift(d) if d else [], "duel": d["duel"].n if d and d["duel"] else 0, "elo": self.gg.elo(), "thin": bool(self.gg.elo() and d and not (d["elo"] and self.from_overall(d, d["elo"])))}
        if d:
            out["options"] = self.flavor(self.stats(champ, role, enemy), champ, role)
            made = self.svc.tailor.build(champ, role, enemy, theirs, live, have, how) if theirs or enemy else None
            out["options"][:0] = [o for o in (made, self.svc.ai.last(champ, role, enemy, theirs)) if o]
        have = {o["id"] for o in out["options"]}             # a que vai mesmo: sem inimigo na mesa ainda não existe sob medida
        out["goes"] = next((k for k in (out["auto"], *(["medida"] if out["auto"] == "ia" else []), "popular") if k in have), None)
        self.shown[(champ, role)] = (enemy, {o["id"]: o for o in out["options"]})
        while len(self.shown) > 30:
            self.shown.popitem(last=False)
        return out

    def pick(self, champ, role, enemy, id, theirs=()):
        """A opção que você clicou, exatamente como estava na tela."""
        foe, options = self.shown.get((champ, role), (None, {}))
        return options.get(id) if foe == enemy and id in options else self.find(champ, role, enemy, id, theirs)

    def find(self, champ, role, enemy, id, theirs=(), how=None):
        """Uma opção pelo id, venha de onde vier. `how`: o jeito de jogar que você pediu na sob medida."""
        if id.startswith(("pro:", "mono:")):
            return self.svc.pros.find(champ, role, id)
        if id == "ia":
            return self.svc.ai.last(champ, role, enemy, theirs)
        if id == "medida":
            return self.svc.tailor.build(champ, role, enemy, theirs, how=how)
        return next((o for o in self.stats(champ, role, enemy) if o["id"] == id), None)

    def follow(self, option):
        """A opção no formato que os painéis da partida acompanham."""
        after = [x for row in option.get("later") or [] for x in row[:2]]
        rest = [i for i in option.get("full") or [] if i not in option["items"]]
        ids, full = dict.fromkeys([*rest, *(x["id"] for x in after)]), list(dict.fromkeys([*option["items"], *rest]))
        for i in ids:                                        # faltou item para fechar os seis: entra a segunda opção de cada posição, se ela não repete família
            if len(full) < 6 and i not in full and not self.st.clash(i, full):
                full.append(i)
        return {"cores": [{"items": option["items"] or list(ids)[:3]}], "fourth": [{"id": i} for i in ids if i not in option["items"]], "order": option.get("order") or [],
                "skills": [{"id": option.get("skills") or []}], "option": {"id": option["id"], "title": option["title"]},
                "full": full[:6], "boots": option.get("boots")}
