"""ARAM e ARAM: Desordem: a build que mais jogam e outras que mudam de verdade o jeito de jogar.

O OP.GG guarda poucos caminhos de ARAM por campeão. As variações vêm do que já foi testado no
Rift com o mesmo campeão, e a tela diz isso. As cartas do Desordem ficam em cards.py.
"""
from collections import Counter

from .stats import shrink

# estilo de build: (nome na tela, o que ela faz)
FACES = {
    "tanque": ("Paredão", "aguenta tudo e prende os inimigos"), "lutador": ("Não morre, incomoda", "vida e dano para lutas longas"),
    "mago": ("Canhão de vidro", "o máximo de dano mágico, sem resistência"), "magoduro": ("Mago teimoso", "dano mágico com vida para ficar na luta"),
    "critico": ("Roleta de crítico", "bate forte de longe"), "contato": ("Metralhadora", "efeitos a cada ataque e muita velocidade"),
    "letal": ("Sumiu com um combo", "letalidade para eliminar um alvo"), "apoio": ("Enfermaria", "cura e escudos para o time inteiro")}

# Turíbulo, Aquafluxo, Pedra Lunar, Helia, Auronúcleo, Redenção, Mikael, Shurelya, Solari, Zeke, Juramento, Mandato, Bandocanos, Tiara Sussurrante e Diadema de Canções
SUPPORT = {3504, 6616, 6617, 6620, 6621, 3107, 3222, 2065, 3190, 3050, 3109, 4005, 2524, 2526, 2530}


def helps(st, i):
    """Item de quem cuida do time. Os de cura e escudo entram pelo atributo, então os que chegarem com a temporada nova já contam."""
    return i in SUPPORT or bool(st.stat(i, "hsp"))


def face(st, items):
    """O jeito de jogar que um caminho de itens pede."""
    kinds = [set(st.items.get(i, {}).get("tags", [])) for i in items]
    count, n = Counter(t for k in kinds for t in k), len(items) or 1
    ap = sum("SpellDamage" in k and not (st.stat(i, "ad") and 1.2 * st.stat(i, "ad") >= st.stat(i, "ap")) for i, k in zip(items, kinds))      # a Faca de Statikk e o Guinsoo dão os dois: não são de mago
    ad, bulk = count["Damage"], sum(bool({"Health", "Armor", "SpellBlock"} & k) for k in kinds)
    fast = sum({"OnHit", "AttackSpeed"} <= k for k in kinds)                 # o Cutelo Negro e as Hidras também têm efeito ao acertar, e são de lutador
    if sum(helps(st, i) for i in set(items)) >= n / 2:
        return "apoio"
    if ap >= n * .6:
        return "magoduro" if bulk >= n * .6 else "mago"
    if ad == 0 and ap <= n * .4 and bulk >= n * .6:
        return "tanque"
    if count["CriticalStrike"] >= n * .5:
        return "critico"
    if (fast >= n * .5 or count["AttackSpeed"] >= n * .6) and bulk < n * .6:
        return "contato"
    if count["ArmorPenetration"] >= n * .5 and bulk < n * .6:
        return "letal"
    return "lutador" if bulk else "letal" if ad else "tanque"


def style(st, champ, items):
    """O mesmo, sabendo quem é o campeão: quem bate de longe não vira lutador porque um dos itens tem vida. O Ezreal faz Trindade e continua sendo atirador."""
    f, info = face(st, items), st.champs.get(champ, {})
    return "contato" if f == "lutador" and info.get("range", 0) >= 450 else f


class Aram:
    def __init__(self, engine):
        self.eng, self.st, self.gg = engine, engine.st, engine.gg

    def name(self, champ):
        """Nome em inglês, que é como o OP.GG acha o campeão."""
        return next((n for n, c in self.gg.champions().items() if c == champ), None)

    def raw(self, champ):
        name = self.name(champ)
        return (self.gg.aram(name) if name else None) or {}

    def power(self, champ):
        s = ((self.raw(champ).get("summary") or {}).get("average_stats")) or {}
        return {"champ": champ, "wr": s.get("win_rate"), "n": s.get("play") or 0, "tier": s.get("tier"), "rank": s.get("rank")}

    def on_map(self, i):
        it = self.st.items.get(i)
        return bool(it) and it.get("maps", {}).get("12", True) and it.get("gold", {}).get("purchasable", True)

    def buy(self, ids):
        """Os itens como se compram no ARAM. None se algum não existe lá ou repete."""
        out = [self.st.shop(i, "12") for i in ids]
        return out if None not in out and len(set(out)) == len(out) else None

    def rows(self, g, k):
        """As linhas de uma tabela do OP.GG, com os itens como se compram: Fimbulwinter vira Aproximação Invernal."""
        rows = [x for x in ([g[k]] if isinstance(g.get(k), dict) else g.get(k) or []) if x.get("play") and x.get("ids")]
        if k == "core_items":                         # o caminho da Nami vem com a Lágrima da Deusa, e o do Zed com a Adaga Serrilhada. Item é o que está pronto
            return [dict(x, ids=ids) for x in rows for ids in [[i for i in dict.fromkeys(self.st.shop(i, "12") for i in x["ids"]) if i and self.st.final(i)]] if len(ids) >= 2]
        if k.endswith("_items") and k != "starter_items" or k == "boots":
            return [dict(x, ids=ids) for x in rows for ids in [self.buy(x["ids"])] if ids]
        return rows

    def guide(self, champ):
        """Os itens que se fazem com o campeão no ARAM, no formato que a lista de respostas lê."""
        g = self.raw(champ)
        return g and {"core_items": self.rows(g, "core_items"), "last_items": [x for k in ("fourth_items", "fifth_items", "last_items") for x in self.rows(g, k)]}

    def build(self, champ):
        g, p = self.raw(champ), self.power(champ)
        if not g:
            return {"champ": champ, "n": 0, "builds": []}
        many = lambda k: self.rows(g, k)
        wr = p["wr"] or .5
        late = {}
        for k in ("fourth_items", "fifth_items"):
            for x in many(k):
                i = x["ids"][0]
                if self.on_map(i) and x["play"] > late.get(i, (0, 0))[0]:
                    late[i] = (x["play"], shrink(x["win"], x["play"], 200, wr))
        late = sorted(({"id": i, "n": n, "wr": w} for i, (n, w) in late.items()), key=lambda x: -x["n"])
        builds, seen = [], set()
        core, common = many("core_items"), [x for x in many("last_items") if self.on_map(x["ids"][0])][:3]
        if core and core[0]["play"] >= 30 or core and len(common) < 3:
            builds.append({"items": core[0]["ids"], "n": core[0]["play"], "from": "aram", "exact": True})
        elif len(common) == 3:                        # caminho exato quase sem jogo: valem os três itens que mais aparecem no fim
            builds.append({"items": [x["ids"][0] for x in common], "n": common[0]["play"], "from": "aram", "exact": False})
        for b in builds:
            b["face"] = style(self.st, champ, b["items"])
            seen.add(b["face"])
        rift = []                                     # caminhos do Rift, de todas as rotas em que ele aparece
        for role, lane in self.gg.lanes().items():
            me = next((c for c in lane if c["champ"] == champ), None)
            foe = me and self.eng.popular_foe(role, champ)
            for x in ((self.gg.matchup(role, me["name"], foe["name"]) or {}).get("core_items") or []) if foe else []:
                ids = [i for i in self.buy(x["ids"]) or [] if self.st.final(i)]
                if len(ids) >= 2 and x["play"] >= 20:
                    rift.append({"items": ids, "n": x["play"], "from": role, "face": style(self.st, champ, ids)})
        for x in sorted(rift, key=lambda x: -x["n"]):
            if x["face"] not in seen and len(builds) < 4:
                seen.add(x["face"])
                builds.append(x)
        for b in builds:
            b["title"], b["say"] = FACES[b["face"]]
        for x in sorted(rift, key=lambda x: -x["n"]):          # todos do mesmo jeito? pelo menos um caminho com outros itens
            if len(builds) < 3 and all(len(set(x["items"]) & set(b["items"])) <= 1 for b in builds):
                builds.append(dict(x, title="Outro caminho", say=FACES[x["face"]][1]))
        r = many_runes(g)
        return {"champ": champ, "n": p["n"], "wr": p["wr"], "tier": p["tier"], "rank": p["rank"], "builds": builds, "late": late[:6],
                "hard": bool(p["wr"] and p["wr"] < .47),
                "boots": [x["ids"][0] for x in many("boots")[:2]], "start": many("starter_items")[0]["ids"] if many("starter_items") else [],
                "spells": many("summoner_spells")[0]["ids"] if many("summoner_spells") else [], "skills": many("skill_masteries")[0]["ids"] if many("skill_masteries") else [],
                "order": self.eng.skill_order(g, {}),
                "pages": [{"page": [[x["primary_page_id"]] + x["primary_rune_ids"], [x["secondary_page_id"]] + x["secondary_rune_ids"]],
                           "shards": x.get("stat_mod_ids") or [5008, 5008, 5001], "n": x["play"]} for x in r[:1]]}

    def bench(self, mine, others):
        """Seu campeão e os do banco, do mais forte no ARAM para o mais fraco."""
        out = [dict(self.power(c), mine=c == mine) for c in dict.fromkeys([mine, *others]) if c > 0]
        return sorted(out, key=lambda x: -(x["wr"] or 0))

    def blocks(self, b):
        st, start = self.st, Counter(b["start"])
        out = [("Itens iniciais", list(start.items())), ("Botas", [(i, 1) for i in b["boots"]])]
        out += [(f"{x['title']}: {'mais popular no ARAM' if x['from'] == 'aram' else 'variação que veio do Rift'}", [(i, 1) for i in x["items"]]) for x in b["builds"]]
        out.append(("Para completar", [(x["id"], 1) for x in b["late"]]))
        return [(t, [(i, n) for i, n in items if i in st.items]) for t, items in out]


def many_runes(g):
    r = g.get("runes")
    return [r] if isinstance(r, dict) else r or []
