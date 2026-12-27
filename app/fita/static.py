"""Dados estáticos do Data Dragon (campeões, itens, runas, feitiços) em PT-BR."""
import json
import re
import time
import urllib.request

from .kits import ap_share

DD = "https://ddragon.leagueoflegends.com"
SUPPORT_FINAL = {3869, 3870, 3871, 3876, 3877}
VERSION = 6                              # formato do que fica guardado: mudou, baixa de novo
# atributos de base que a conta de dano e resistência usa, nesta ordem
BASE = ("hp", "hpperlevel", "armor", "armorperlevel", "spellblock", "spellblockperlevel", "attackdamage", "attackdamageperlevel", "attackspeed", "attackspeedperlevel", "mpperlevel")
STATS = {"Ability Power": "ap", "Attack Damage": "ad", "Health": "hp", "Armor": "ar", "Magic Resist": "mr", "Attack Speed": "as", "Critical Strike Chance": "crit",
         "Lethality": "let", "Armor Penetration": "arpen", "Magic Penetration": "mpen", "Ability Haste": "ah", "Tenacity": "ten", "Omnivamp": "vamp", "Life Steal": "vamp",
         "Mana": "mana", "Heal and Shield Power": "hsp"}
# o que a descrição em inglês diz que o item faz, além dos atributos
DOES = (("cura", r"\bWounds\b"), ("escudo", r"reduces? Shields|damage to shields"), ("estase", r"Enter Stasis"), ("renasce", r"Upon taking lethal damage"), ("segura", r"\bLifeline\b"),
        ("anula", r"Spell Shield that blocks"), ("limpa", r"Removes all crowd control debuffs"), ("rasga", r"target's Armor by|their Magic Resist|more magic damage"),
        ("vida", r"enemy's current Health|target's Current Health|enemies for [\d.]+% max Health|based on their bonus Health"), ("freia", r"Reduces? the Attack Speed of nearby"),
        ("crit", r"less damage from Critical Strikes"), ("ataque", r"Reduces incoming damage from Attacks"))
# componentes que só deixam ter um item da família
UNIQUE = {3035: "Último Sussurro", 3077: "Tiamat", 3070: "Lágrima", 3057: "Fulgor", 3140: "Faixa de Mercúrio", 4630: "Joia da Podridão", 6660: "Brasa de Bami"}
SAME = {"Lifeline", "Spellblade", "Annul", "Immolate", "Cleave", "Manaflow"}
# e quem entra num grupo sem que a receita nem a descrição digam (arquivos do jogo, 26.24 e teste do 27.1): Cutelo Negro, Terminus, Maldição da Sanguinária e Cajado do Arcanjo
GROUPS = {UNIQUE[3035]: (3033, 3036, 3071, 3302, 6694), UNIQUE[4630]: (3135, 3137, 3302, 8010), "Lifeline": (2525, 3003, 3040, 3053, 3156, 6673), UNIQUE[3077]: (3074, 3748, 6631, 6698)}
# Preço, atributos e texto vêm do Data Dragon a cada patch. O que ele não diz em número fica aqui, com o patch em que passou a valer: {item: {desde: valores}}
# HIDDEN: o que a passiva dá com tudo acumulado. Aproximado: serve para a conta de dano e resistência
HIDDEN = {3302: {(0, 0): {"arpen": 30, "mpenp": 30, "ar": 18, "mr": 18}, (27, 1): {"arpen": 30, "mpenp": 30}}}
# FORCE: quanto o efeito vale, com o do 26.24 como 1. A Espada do Rei Destruído tirava 9% da vida atual de perto e 6% de longe, e passa a tirar 10% e 7%.
# A Presa da Serpente cortava o escudo em 50% (35% de longe), e passa a só causar esse tanto a mais de dano nele
FORCE = {3153: {(27, 1): {"vida": 1.14}}, 6695: {(27, 1): {"escudo": .6}}}
# nome da runa de atributo na Leaguepedia -> id
SHARDS = {"adaptive force": 5008, "attack speed": 5005, "ability haste": 5007, "move speed": 5010, "movement speed": 5010, "health scaling": 5001, "health": 5011,
          "tenacity and slow resist": 5013}
SHARD_NAMES = {5008: "Força Adaptativa", 5005: "Velocidade de Ataque", 5007: "Aceleração de Habilidade", 5010: "Velocidade de Movimento", 5001: "Vida por nível",
               5011: "Vida", 5013: "Tenacidade"}
plain = lambda name: re.sub(r"[^a-z0-9]", "", name.lower())


def patch_name(version):
    """O patch como a Riot chama, para poder comparar: o 17.1.1 do Data Dragon é o (27, 1). Desde 2025 o nome anda dez na frente do número do jogo."""
    a, b = ([int(x) for x in re.findall(r"\d+", str(version))] + [0, 0])[:2]
    return (a + 10 if 15 <= a < 25 else a), b


def since(table, patch):
    """Os valores que valem nesse patch, em uma tabela {desde: valores}."""
    past = [k for k in table if k <= patch]
    return table[max(past)] if past else {}


def words(html, size):
    """O texto de um item ou runa sem as etiquetas, cortado numa palavra inteira."""
    t = re.sub(r"<(stats|flavorText)>.*?</\1>", " ", html or "", flags=re.S)
    t = re.sub(r"</(passive|active)>\s*(<br\s*/?>)?", ": ", t)
    t = re.sub(r"(<br\s*/?>\s*)+", ". ", t)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|@[^@ ]+@|%i:\w+%", "", t))
    t = re.sub(r"\s+([.,:;])", r"\1", t)
    t = re.sub(r"([.:])(?:\s*[.:])+", r"\1", t).strip(" .:")
    return t if len(t) <= size else t[:size].rsplit(" ", 1)[0].rstrip(" ,.:;") + "..."


def _fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nome-banido"}), timeout=25) as r:
        return json.loads(r.read())


class Static:
    def __init__(self, db, source=None):
        self.db, self.source = db, source
        self.raw = None
        self.version, self.patch = None, (0, 0)
        self.champs, self.by_id, self.items, self.boots, self.legendary = {}, {}, {}, {}, set()
        self.runes, self.trees, self.spells, self.rune_text = {}, {}, {}, {}
        self.en_items, self.en_runes, self.kits = {}, {}, {}
        cached = db.get("static")
        if cached and cached.get("v") in range(2, VERSION + 1):
            self._load(cached)

    @property
    def ready(self):
        return self.raw is not None

    @property
    def outdated(self):
        """Guardado por uma versão antiga do app: falta o que esta precisa (atributos dos itens e nomes em inglês)."""
        return self.source is None and (self.raw or {}).get("v") != VERSION

    def refresh(self):
        """Baixa de novo só quando sai patch."""
        if self.source:
            self._load(self.source())
            return
        version = _fetch(f"{DD}/api/versions.json")[0]
        if version == self.version and self.raw.get("v") == VERSION:
            return
        base = f"{DD}/cdn/{version}/data/"
        raw = {"version": version, "champion": _fetch(base + "pt_BR/champion.json"), "item": _fetch(base + "pt_BR/item.json"),
               "runes": _fetch(base + "pt_BR/runesReforged.json"), "summoner": _fetch(base + "pt_BR/summoner.json"),
               "en": {"item": _fetch(base + "en_US/item.json"), "runes": _fetch(base + "en_US/runesReforged.json")}}
        raw = self._slim(raw)
        self._load(raw)
        self.db.set("static", raw)

    @staticmethod
    def _slim(raw):
        keep = ("name", "into", "from", "gold", "tags", "maps", "inStore", "requiredChampion", "requiredAlly", "specialRecipe")
        en = raw.pop("en", None) or {}
        eng = (en.get("item") or {}).get("data") or {}
        raw["item"] = {"data": {k: dict({f: v[f] for f in keep if f in v}, **Static._anti(v), **Static._traits(eng.get(k)), **({"txt": words(v["description"], 260)} if v.get("description") else {})) for k, v in raw["item"]["data"].items()}}
        raw["champion"] = {"data": {k: {"key": v["key"], "id": v["id"], "name": v["name"], "tags": v.get("tags", []), "info": v.get("info", {}),
                                        "range": (v.get("stats") or {}).get("attackrange", 0), "st": [(v.get("stats") or {}).get(x, 0) for x in BASE] if v.get("stats") else None}
                                   for k, v in raw["champion"]["data"].items()}}
        raw["en_runes"] = {plain(r["name"]): r["id"] for t in en.get("runes") or [] for slot in t["slots"] for r in slot["runes"]}
        raw["v"] = VERSION
        return raw

    @staticmethod
    def _anti(v):
        """Item que corta cura ou quebra escudo: a descrição diz, e assim vale para patch novo também."""
        text = re.sub(r"<[^>]+>", " ", v.get("description", ""))
        if re.search(r"Ferimento|Feridas Dolorosas", text, re.I):
            return {"anti": "cura"}
        return {"anti": "escudo"} if re.search(r"reduz[^.]{0,30}escudos|dano a escudos", text, re.I) else {}

    @staticmethod
    def _traits(v):
        """Atributos e efeitos, lidos do texto em inglês, que muda menos de um patch para o outro."""
        if not v:
            return {}
        text = v.get("description", "")
        head = re.search(r"<stats>(.*?)</stats>", text, re.S)
        st = {}
        for n, name in re.findall(r"<attention>\s*([\d.]+%?)\s*</attention>\s*([^<]+)", head.group(1) if head else ""):
            k = STATS.get(name.strip())
            if k:
                k = k + "p" if k == "mpen" and n.endswith("%") else k         # penetração mágica em % é outra coisa
                st[k] = st.get(k, 0) + float(n.rstrip("%"))
        words = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text[head.end():] if head else text))
        does = [k for k, rx in DOES if re.search(rx, words)]
        names = {re.sub(r"\s*\(.*", "", n).strip() for n in re.findall(r"<(?:passive|active)>([^<]+)<", text)}
        return {"en": v.get("name", ""), "st": st, "does": does, "one": sorted(names & SAME)}

    def _load(self, raw):
        self.version = raw["version"]
        self.patch = patch_name(self.version)
        self.champs = {int(c["key"]): {"id": c["id"], "name": c["name"], "tags": c.get("tags", []), "ap": ap_share(c["id"], c.get("info", {})),
                                       "magic": ap_share(c["id"], c.get("info", {})) > .5, "range": c.get("range", 0), "st": c.get("st")}
                       for c in raw["champion"]["data"].values() if not c["id"].startswith("Jade_")}
        self.by_id = {c["id"].lower(): k for k, c in self.champs.items()}
        items = {int(k): v for k, v in raw["item"]["data"].items()}
        for i, table in HIDDEN.items():
            if items.get(i, {}).get("st"):
                items[i] = dict(items[i], st={**items[i]["st"], **since(table, self.patch)})
        self.items = items
        self.boots, self.legendary = {}, set()
        for i, it in items.items():
            tags, total = it.get("tags", []), it.get("gold", {}).get("total", 0)
            if "Boots" in tags:
                if total >= 800:        # ignora a bota básica e a das runas
                    self.boots[i] = i
                continue
            # evolução de Ornn e transformação (Muramana etc.) não conta como componente
            into = [int(x) for x in it.get("into", []) if self.ranked(int(x))]
            if total >= 2000 and not into and self.ranked(i):
                self.legendary.add(i)
        for i in list(self.boots):       # bota de nível 3 volta para de nível 2
            parents = [int(x) for x in items[i].get("from", []) if int(x) in self.boots]
            if parents:
                self.boots[i] = parents[0]
        self.en_items = {plain(it["en"]): i for i, it in sorted(items.items(), reverse=True) if it.get("en") and i < 10000}
        self.en_runes = raw.get("en_runes") or {}
        self.runes, self.trees, self.rune_text = {}, {}, {}
        for tree in raw["runes"]:
            self.trees[tree["id"]] = {"name": tree["name"], "icon": tree.get("icon", ""), "slots": [[r["id"] for r in slot["runes"]] for slot in tree["slots"]]}
            for n, slot in enumerate(tree["slots"]):
                for r in slot["runes"]:
                    self.runes[r["id"]] = {"name": r["name"], "icon": r.get("icon", ""), "key": n == 0, "tree": tree["id"], "row": n}
                    self.rune_text[r["id"]] = words(r.get("shortDesc"), 170)
        self.spells = {int(s["key"]): {"name": s["name"], "id": s["id"], "cd": round((s.get("cooldown") or [0])[0])} for s in raw["summoner"]["data"].values()}
        self.kits, self.raw = {}, raw

    def kit(self, champ, ask=True):
        """As quatro habilidades de um campeão, com a recarga de tabela em cada nível: [{key, name, cd}].

        Vem do Data Dragon, um arquivo pequeno por campeão, guardado até o próximo patch. `ask=False` só devolve o que já está aqui."""
        if champ in self.kits or champ not in self.champs or not ask:
            return self.kits.get(champ) or []
        key = f"kit:{self.version}:{champ}"
        row = self.db.one("SELECT v FROM cache WHERE k=?", key)
        if row:
            self.kits[champ] = json.loads(row["v"])
        elif self.source:
            self.kits[champ] = self.raw.get("kits", {}).get(champ) or []
        else:
            cid = self.champs[champ]["id"]
            d = _fetch(f"{DD}/cdn/{self.version}/data/pt_BR/champion/{cid}.json")["data"][cid]
            self.kits[champ] = [{"key": k, "name": s["name"], "cd": str(s.get("cooldownBurn") or "")} for k, s in zip("QWER", d["spells"])]
            self.db.run("INSERT OR REPLACE INTO cache VALUES(?,?,?)", key, int(time.time()), json.dumps(self.kits[champ], ensure_ascii=False))
        return self.kits[champ]

    def ranked(self, i):
        """Dá para comprar numa ranqueada? O Data Dragon marca como do Rift umas cópias que só existem em outros modos
        (Espada do Divino, Placa Gargolítica, versões de ARAM...). Todas têm id de cinco dígitos ou mais; as de verdade têm até quatro."""
        it = self.items.get(i)
        return i < 10000 and self._buyable(it) and it.get("maps", {}).get("11", True)

    def local(self, i, where):
        """O número do item na loja daquele mapa, ou None se lá ele não existe. Anjo Guardião não existe no ARAM, e a Húbris de lá é outra, com o número do mapa na frente (126697)."""
        for x in (i, int(where) * 10000 + i):
            it = self.items.get(x)
            if (x < 10000 or x // 10000 == int(where)) and self._buyable(it) and it.get("maps", {}).get(str(where), True):
                return x
        return None

    def sold(self, i, where=None):
        """Vende na loja deste mapa? Sem dizer o mapa, não há o que barrar."""
        return where is None or self.local(i, where) is not None

    def base(self, i):
        """A versão do Rift de um item que tem uma só do ARAM. É ela que tem estatística e entra nas contas."""
        return i % 10000 if i // 10000 == 12 and i % 10000 in self.items else i

    def final(self, i):
        """Item pronto, em qualquer loja? Os do Rift, os que só o ARAM tem, e nada de Lágrima da Deusa ou Adaga Serrilhada, que o OP.GG conta como item em alguns caminhos."""
        it = self.items.get(i) or {}
        return self.base(i) in self.legendary or it.get("gold", {}).get("total", 0) >= 2000 and "Boots" not in it.get("tags", []) and not any(self._buyable(self.items.get(int(x))) for x in it.get("into") or [])

    def shop(self, i, where="11"):
        """O item como se compra na loja: Muramana vira Manamune, bota de nível 3 vira a de nível 2. None se não existir nesse mapa."""
        it = self.items.get(i)
        if it and it.get("specialRecipe"):
            i = int(it["specialRecipe"])
        return self.local(self.boots.get(i, i), where)

    def page_ok(self, page):
        """Página que o cliente aceita: uma runa de cada linha na árvore principal e duas de linhas diferentes na outra."""
        try:
            (a, *first), (b, *second) = page
            row = lambda tree, r: self.runes[r]["row"] if self.runes[r]["tree"] == tree else -1
            return a != b and [row(a, r) for r in first] == [0, 1, 2, 3] and len(second) == 2 and len({row(b, r) for r in second} & {1, 2, 3}) == 2
        except (KeyError, TypeError, ValueError):
            return False

    def family(self, i):
        """Grupos em que o jogo só deixa ter um: Último Sussurro, Lágrima, Fulgor, Linha da Vida..."""
        it = self.items.get(i, {})
        out = {UNIQUE[int(c)] for c in it.get("from", []) if int(c) in UNIQUE} | set(it.get("one", [])) | {g for g, l in GROUPS.items() if i in l}
        return out | ({"corta-cura"} if it.get("anti") == "cura" or "cura" in it.get("does", []) else set())

    def clash(self, i, others):
        fam = self.family(i)
        return i in others or any(fam & self.family(o) for o in others)

    def stat(self, i, k):
        return (self.items.get(i, {}).get("st") or {}).get(k, 0)

    def does(self, i, what):
        it = self.items.get(i, {})
        return what in it.get("does", []) or it.get("anti") == what

    def force(self, i, what):
        """Quanto esse efeito vale neste patch, com 1 sendo o de antes."""
        return since(FORCE.get(i, {}), self.patch).get(what, 1)

    @staticmethod
    def _buyable(it):
        return bool(it) and it.get("gold", {}).get("purchasable", True) and it.get("inStore", True) \
            and not it.get("requiredChampion") and not it.get("requiredAlly")

    def champ_name(self, cid):
        return self.champs.get(cid, {}).get("name", f"Campeão {cid}")

    def item_name(self, iid):
        return self.items.get(iid, {}).get("name", f"Item {iid}")

    def has_tag(self, iid, tag):
        return tag in self.items.get(iid, {}).get("tags", [])

    def public(self):
        if not self.ready:
            return {"version": None, "champs": {}, "items": {}, "runes": {}, "trees": {}, "spells": {}}
        return {"version": self.version, "champs": {k: {f: c[f] for f in ("id", "name", "tags", "ap", "magic", "range")} for k, c in self.champs.items()}, "shards": SHARD_NAMES,
                "items": {i: {"name": v.get("name", ""), "gold": v.get("gold", {}).get("total", 0)} for i, v in self.items.items()},
                "runes": self.runes, "trees": self.trees, "spells": self.spells}
