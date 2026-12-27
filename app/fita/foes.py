"""Leitura de campeão: quanto cada um aguenta, como bate e o que traz, na altura da partida em que a conta é feita.

Os atributos de base são do Data Dragon. Os itens são os que ele costuma fechar na rota dele, pelo OP.GG, ou os que ele tem de
verdade quando a partida já está rolando. Quem cura, prende, apaga em um combo ou bate com dano verdadeiro vem de kits.py.
É essa leitura que a build sob medida e os picks usam para pensar inimigo por inimigo.
"""
from types import SimpleNamespace

from . import kits
from .aram import face

LEVEL = (1, 8, 10, 12, 14, 16, 17)                 # nível provável quando o item de número n fecha
# Quantas vezes o rival pesa mais que os outros inimigos, por item. Medido em 176 confrontos do OP.GG: no topo e no meio ele decide o primeiro item, e depois a rota acaba.
# Na selva ele quase não muda o que as pessoas compram, porque quem joga ali encontra o time inteiro. Embaixo são dois rivais, e nenhum deles manda sozinho
NEAR = {"TOP": {1: 6., 2: 2.4, 3: 1.2}, "MIDDLE": {1: 6., 2: 2.4, 3: 1.2}, "JUNGLE": {1: 1.4, 2: 1.2}, "BOTTOM": {1: 2.5, 2: 1.6, 3: 1.2}, "UTILITY": {1: 2.5, 2: 1.6, 3: 1.2}}
PARTNER = {1: 2., 2: 1.4, 3: 1.1}                  # e o parceiro do seu rival, na rota de baixo
DUO = {"BOTTOM": "UTILITY", "UTILITY": "BOTTOM"}
# vida que ele parece ter com três itens, contando as resistências. Medido nas builds de verdade: Kayn de assassino tem 2.800, Yasuo 3.200, Jax 4.800 e Ornn passa de 6.000
TOUGH, FRONT = 3800, 4300
# atributos de quem o Data Dragon ainda não trouxe, na ordem de static.BASE
BASE = {"Marksman": (620, 104, 24, 4.4, 30, 1.3, 60, 3., .66, 3., 40), "Mage": (585, 103, 22, 4.7, 30, 1.3, 53, 3., .64, 2., 40), "Assassin": (620, 104, 30, 4.5, 33, 1.7, 62, 3.2, .65, 2.5, 40),
        "Fighter": (640, 106, 34, 4.6, 32, 2.05, 64, 3.6, .65, 2.8, 40), "Tank": (650, 108, 36, 4.8, 32, 2.05, 61, 3.4, .63, 2.5, 40), "Support": (580, 98, 27, 4.5, 30, 1.3, 50, 3., .64, 2.2, 40)}
# o que um item médio da classe dá, para quando o OP.GG não sabe o que ele costuma fazer
TYPICAL = {"Marksman": {"ad": 48, "crit": 25, "as": 22}, "Mage": {"ap": 88, "hp": 90, "mpen": 4}, "Assassin": {"ad": 56, "let": 14, "ah": 10}, "Fighter": {"ad": 44, "hp": 380, "ar": 9, "ah": 14},
           "Tank": {"hp": 400, "ar": 38, "mr": 22}, "Support": {"ap": 38, "hp": 190, "ah": 15}}
# quanto do dano do time costuma sair de cada classe, e quanto do dele é ataque básico
LOAD = {"Marksman": 1.15, "Mage": 1.05, "Assassin": 1.05, "Fighter": .9, "Tank": .5, "Support": .4}
SWING = {"Marksman": .75, "Mage": .06, "Assassin": .3, "Fighter": .5, "Tank": .3, "Support": .12}
# preço de cada ponto de atributo, em ouro: separa o que o item dá em número do que ele dá em efeito
GOLD = {"ap": 20, "ad": 35, "hp": 2.67, "ar": 20, "mr": 20, "as": 25, "crit": 40, "let": 30, "arpen": 41, "mpen": 46, "mpenp": 46, "ah": 30, "ten": 15, "vamp": 40, "mana": 1, "hsp": 60}


def join(names, last=" e "):
    return ", ".join(names[:-1]) + last + names[-1] if len(names) > 1 else names[0] if names else ""


def grown(base, i, level):
    """Atributo de base no nível, com a curva que o jogo usa."""
    n = level - 1
    return base[i] + base[i + 1] * n * (.7025 + .0175 * n)


class Foes:
    def __init__(self, svc):
        self.svc, self.memo = svc, {}

    st = property(lambda self: self.svc.st)

    def kind(self, c, role=None):
        """A classe do campeão. No meio, o tanque ou lutador que também é mago vai de mago: Malphite, Gragas, Galio."""
        tags = self.st.champs[c]["tags"] or ["Fighter"]
        return "Mage" if role == "MIDDLE" and tags[0] in ("Tank", "Fighter") and "Mage" in tags else tags[0]

    def nature(self, cls, items):
        """A classe pelo que ele faz na rota em que está: Malphite de mago não é um tanque, e quem fecha três itens de tanque é. Se os itens não contradizem, vale a classe do jogo."""
        way = face(self.st, items[:3]) if len(items) >= 3 else None
        return {"mago": "Mage", "letal": "Assassin"}.get(way, cls) if cls == "Tank" else "Tank" if way == "tanque" and cls != "Support" else cls

    def bulk(self, base, items, boots=None):
        """Quanto ele aguenta com três itens, em vida que já desconta as resistências."""
        add, n = self.total([*items[:3], *([boots] if boots else [])]), LEVEL[3]
        return (grown(base, 0, n) + add.get("hp", 0)) * (1 + (grown(base, 2, n) + add.get("ar", 0) + grown(base, 4, n) + add.get("mr", 0)) / 200)

    def total(self, items):
        """Soma dos atributos de uma lista de itens."""
        out = {}
        for i in items:
            for k, v in (self.st.items.get(i, {}).get("st") or {}).items():
                out[k] = out.get(k, 0) + v
        return out

    def lanes(self, champs):
        """Quem vai em qual rota: {campeão: rota}. O que você trocou na mão vale aqui também."""
        return {c: r for r, c in self.svc.seats.place([c for c in champs if c in self.st.champs], "theirs")[0].items()}

    def warm(self, champs):
        """Adianta a leitura de vários campeões ao mesmo tempo."""
        lanes = self.lanes(champs)
        self.svc.gg.many([lambda c=c: self.usual(c, lanes.get(c)) for c in champs if c in self.st.champs])

    def usual(self, c, role=None):
        """(itens que ele costuma fechar, na ordem, bota). Vazio se o OP.GG não souber."""
        eng = self.svc.engine
        odds = eng.role_odds(c)
        role = role if role and odds.get(role, 0) >= .05 else max(odds, key=odds.get)
        key = (c, role, self.st.version, self.svc.db.get("meta_at"))
        if key not in self.memo:
            lane = eng.lab.lane(role).get(c)
            if not lane:
                return [], None
            try:
                o = eng.gg.overall(role, lane["name"])
            except RuntimeError:
                return [], None                                            # sem internet agora: vale a média da classe, e tenta de novo depois
            x = o and self.svc.builds.from_overall(None, o)
            self.memo[key] = (x[2]["full"], x[2].get("boots")) if x else ([], None)
        return self.memo[key]

    def read(self, c, role=None, stage=3, seen=None, light=False):
        """Um campeão na altura do item de número `stage`. `seen` é o que a partida mostra dele agora: {"items": [...], "level": n}.
        `light` não pergunta nada para o OP.GG: usa o item médio da classe."""
        st, info, cls = self.st, self.st.champs[c], self.kind(c, role)
        cid, base = info["id"], info.get("st") or BASE.get(cls, BASE["Fighter"])
        items, boots = ([], None) if light else self.usual(c, role)
        cls = self.nature(cls, items)
        turned = self.kind(c) == "Tank" and cls != "Tank"                  # o tanque que foi de dano: mata em um combo e não aguenta
        if seen and seen.get("items"):
            has = [i for i in (st.shop(x) for x in seen["items"]) if i]
            big = [i for i in has if i in st.legendary]
            items, boots = big + [i for i in items if i not in big], next((i for i in has if i in st.boots), boots)
        level = max(LEVEL[stage], (seen or {}).get("level") or 0)
        got = [*items[:stage], *([boots] if boots and stage else [])]
        add = self.total(got) if items else {k: v * stage for k, v in TYPICAL.get(cls, TYPICAL["Fighter"]).items()}
        get = lambda k: add.get(k, 0)
        true, magic = kits.TRUE.get(cid, 0), info["ap"]
        if magic == .5 and items:                                          # dano misto: os itens dizem para que lado ele vai
            a, d = get("ap") * GOLD["ap"], get("ad") * GOLD["ad"] + get("crit") * GOLD["crit"] + get("as") * GOLD["as"] / 2
            magic = .25 + .5 * a / (a + d) if a + d else .5
        # a classe engana: Kayn e Yasuo são lutadores na ficha e caem rápido, e Thresh é suporte e aguenta. Com a build conhecida, vale a conta
        wall = self.bulk(base, items, boots) if len(items) >= 3 else FRONT + 1 if cls == "Tank" or cls == "Fighter" and "Assassin" not in info["tags"] and cid not in kits.CRIT else TOUGH if cls == "Fighter" and cid not in kits.CRIT else 0
        soft = cls in ("Support", "Mage") and cid in kits.PEEL and cid not in kits.ENGAGE     # encantador: quase não bate
        load = .35 if soft else LOAD.get(cls, .9) * (.7 if role == "UTILITY" and cls not in ("Tank", "Support") else 1)
        return SimpleNamespace(
            champ=c, role=role, cls=cls, items=items, boots=boots, known=bool(items), level=level, load=load, near=1., rival=False,
            hp=grown(base, 0, level) + get("hp"), ar=grown(base, 2, level) + get("ar"), mr=grown(base, 4, level) + get("mr"),
            phys=(1 - magic) * (1 - true), magic=magic * (1 - true), true=true, swing=.62 if cid in kits.AUTO else SWING.get(cls, .4), pct=kits.MELT.get(cid, 0),
            let=get("let"), arpen=min(60, get("arpen")), mpen=get("mpen"), mpenp=min(60, get("mpenp")), crit=min(100, get("crit")) if cid in kits.CRIT or get("crit") >= 25 else 0,
            heal=1. if cid in kits.HEAL_BIG else .45 if cid in kits.HEAL else 0., shield=cid in kits.SHIELD, hold=cid in kits.HOLD, burst=cls == "Assassin" or turned or cid in kits.BURST,
            dive=cid in kits.DIVE, poke=cid in kits.POKE, tank=cls == "Tank", tough=cls == "Tank" or wall >= TOUGH, front=cls == "Tank" or wall >= FRONT, melee=info.get("range", 0) <= 250 if info.get("range") else cls in ("Tank", "Fighter", "Assassin"))

    def team(self, theirs, stage=3, foe=None, live=None, lanes=None, role=None):
        """O time inteiro nessa altura, com `load` já pesando a rota e quem está na frente. `role` é a sua rota: em cada uma o rival pesa de um jeito."""
        known = [c for c in dict.fromkeys(theirs) if c in self.st.champs]
        lanes = lanes if lanes is not None else self.lanes(known)
        live = live or {}
        gold = {c: (live[c].get("gold") or 0) if isinstance(live.get(c), dict) else live.get(c, 0) for c in known}
        mean = sum(gold.values()) / (len(known) or 1)
        out = []
        for c in known:
            f = self.read(c, lanes.get(c), stage, live[c] if isinstance(live.get(c), dict) else None)
            if mean > 500:                                                 # quem está na frente em itens pesa mais, até o dobro
                f.load *= max(.5, min(2., gold[c] / mean))
            f.rival = c == foe
            f.near = NEAR.get(role or f.role, NEAR["TOP"]).get(stage, 1.) if f.rival else PARTNER.get(stage, 1.) if foe and role in DUO and f.role == DUO[role] else 1.
            f.load *= f.near
            out.append(f)
        return out

    # --- em palavras ------------------------------------------------------------------------------
    def says(self, f):
        """Meia frase sobre um inimigo: o que ele traz de mais importante."""
        kind = "dano verdadeiro e " + ("mágico" if f.magic > f.phys else "físico") if f.true >= .25 else "dano mágico" if f.magic >= .7 else "dano físico" if f.phys >= .7 else "dano físico e mágico"
        bits = []
        if f.tank or f.tough and max(f.ar, f.mr) >= 130 or f.hp >= 3600:
            bits.append("aguenta muito")
        if f.burst:
            bits.append("mata em um combo")
        if f.pct >= .25:
            bits.append("derrete quem tem muita vida")
        if f.heal == 1:
            bits.append("se cura muito" if self.kind(f.champ) != "Support" else "cura muito")
        elif f.heal and len(bits) < 2:
            bits.append("tem cura")
        if f.hold and len(bits) < 2:
            bits.append("tem controle forte")
        if f.crit >= 25 and len(bits) < 2:
            bits.append("acerta críticos")
        elif f.swing >= .6 and len(bits) < 2:
            bits.append("vive de ataques básicos")
        if f.shield and len(bits) < 2:
            bits.append("dá escudo")
        if f.poke and len(bits) < 2:
            bits.append("desgasta de longe")
        return ", ".join([kind, *bits[:2]])
