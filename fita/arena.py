"""A Arena: o tier das cartas e dos itens e a build de cada campeão.

Ninguém publica esses números por campeão para outro app usar, então a conta é daqui, um campeão por vez, a partir do que já se sabe dele:

1. Carta que também existe no ARAM: Desordem vale o quanto ela rende a mais naquele campeão, em dezenas de milhões de partidas de lá (`grades.py`).
2. Carta que só a Arena tem é prevista. Cada carta tem etiquetas do que ela premia, postas à mão em arena.json: ataque básico, vida, prender inimigo, curar aliado...
   As cartas do Desordem mostram quanto cada etiqueta vale para cada campeão, e a conta aplica isso na carta nova.
3. Item lendário é o que o campeão faz no Desordem, na versão da Arena. A build parte dos três itens que os jogadores mais fazem juntos com ele.
4. Item prismático é previsto como as cartas: pelos atributos e pelo que ele faz, com o que os lendários ensinam sobre o campeão.
5. A força geral entra por cima, com peso menor. É uma nota de -2 a 2, posta à mão olhando a lista geral do ggez.gg.

Conferido em 27/12/2026 com o que os jogadores de 60 campeões mais usam na Arena, segundo o ggez.gg, que não entrou na conta por campeão. Entre os da mesma cor, 79% das
cartas deles caem nos 20% de cima da lista daqui. Dos prismáticos, 90%. Dos lendários, 92% nos 10% de cima. No sorteio seriam 20%, 20% e 10%.
"""
import json
from math import log2
from pathlib import Path

from .foes import GOLD
from .grades import WIDE, letters

SHEET = Path(__file__).resolve().parent / "arena.json"
MODE, MAP = "CHERRY", "30"                                          # como o jogo chama a Arena, e o mapa dela
VERSION = 2                                                         # mudou a conta: refaz o que está guardado
TIE, RATE, SURE = 8., .6, 4000                                      # o freio da previsão, o peso da força geral e os jogos em que o resultado da carta vale tanto quanto a previsão
UNIT = {"ad": 50, "ap": 80, "as": 40, "crit": 25, "ah": 20, "hp": 400, "ar": 50, "mr": 50, "vamp": 13, "let": 18, "arpen": 30, "mpenp": 35, "mpen": 15, "mana": 600, "hsp": 15, "ten": 25}       # quanto de cada atributo um item costuma dar
FULL, DEAR, SHOES = 2500, 2750, 500                                 # o preço do lendário, do prismático e da bota
SLOTS = 5                                                           # além da bota
BRAVE = -3                                                          # o que o cliente do LoL mostra no lugar do campeão de quem escolheu a Bravura
KINDS = (("Mage", None, "um mago"), ("Marksman", "ad", "um atirador"), ("Assassin", "ad", "um assassino de dano físico"), ("Assassin", "ap", "um assassino de dano mágico"),
         ("Fighter", "ad", "um lutador"), ("Tank", None, "um tanque"), ("Support", None, "um suporte"))          # (tipo do campeão, dano da build, como se diz)
SPATULA = 224403                                                    # a Espátula Dourada tem preço de lendário, mas não se compra nem sai de bigorna


def solve(rows, right):
    """Resolve um sistema de equações do jeito da escola: uma linha apaga a outra."""
    n, m = len(right), [r + [b] for r, b in zip(rows, right)]
    for i in range(n):
        k = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[k] = m[k], m[i]
        for r in range(i + 1, n):
            f = m[r][i] / m[i][i]
            if f:
                m[r] = m[r][:i] + [a - f * b for a, b in zip(m[r][i:], m[i][i:])]
    out = [0.] * n
    for i in reversed(range(n)):
        out[i] = (m[i][n] - sum(m[i][c] * out[c] for c in range(i + 1, n))) / m[i][i]
    return out


def lesson(rows, tie=TIE):
    """Quanto vale cada etiqueta, das linhas [(etiquetas, resultado, peso)]: {etiqueta: valor}, com "" sendo o ponto de partida. `tie` segura o exagero de quem aparece pouco."""
    names = ["", *sorted({k for t, _, _ in rows for k in t})]
    at, n = {k: i for i, k in enumerate(names)}, len(names)
    m, b = [[0.] * n for _ in range(n)], [0.] * n
    for t, y, w in rows:
        l = [(0, 1.), *((at[k], v) for k, v in t.items())]
        for i, v in l:
            b[i] += w * v * y
            for j, u in l:
                m[i][j] += w * v * u
    for i in range(n):
        m[i][i] += tie if i else tie / 40
    return dict(zip(names, solve(m, b)))


def guess(told, t):
    return told[""] + sum(told.get(k, 0.) * v for k, v in t.items())


def tags(text):
    """"as:1.5 ad" -> {"as": 1.5, "ad": 1.0}"""
    return {k: float(v or 1) for k, _, v in (x.partition(":") for x in text.split())}


class Arena:
    def __init__(self, svc):
        self.svc, self.st, self.db, self._table = svc, svc.st, svc.db, None
        sheet = json.loads(SHEET.read_text("utf-8"))
        self.cards = {i: (twin, rate, tags(text)) for i, (_, twin, rate, text) in (*sheet["cards"].items(), *sheet["event"].items())}          # {carta: (a mesma no Desordem, força geral, etiquetas)}
        self.event = set(sheet["event"])                            # itens antigos que os convidados de honra dão: aparecem como carta, e só entre eles
        self.known = {i: tags(text) for i, (_, text) in sheet["tags"].items()}
        for i, (twin, rate, t) in list(self.cards.items()):
            if twin:
                self.cards[i] = twin, rate, self.known.get(str(twin)) or t
        self.does = {int(i): {"faz_" + k: v for k, v in tags(text).items()} for i, (_, text) in sheet["effects"].items()}
        self.prisma = {int(i): (rate, force) for i, (_, rate, force) in sheet["prismatic"].items()}

    # --- o que fica guardado -----------------------------------------------------------------------------
    @property
    def table(self):
        if self._table is None:
            self._table = self.db.get("arena") or {}
        return self._table

    def stale(self, seq):
        return self.table.get("v") != VERSION or self.table.get("seq") != seq

    def learn(self, found, colors, get, base, top):
        """Refaz tudo quando sai tabela nova. `found` vem de grades.study, `colors` é {carta da Arena: cor}. Só letra e ordem ficam guardadas."""
        out = {"v": VERSION, "seq": top.get("seq"), "patch": top.get("patch"), "cards": {c: letters(l, colors, 1.) for c, l in self.fits(found).items()}}
        out.update(self.items(get(base + "hero_item_holdings.json"), get(base + "equipment_heroes.json"), get(base + "core_builds.json")))
        self.db.set("arena", out)
        self._table = None

    # --- as cartas ------------------------------------------------------------------------------------------
    def fits(self, found):
        """{campeão: {carta: (nota, é a cara dele)}}"""
        out = {}
        for c, l in found.items():
            rows = [(t, l[i][0] * 100, l[i][2] / (l[i][2] + 3000)) for i, t in self.known.items() if i in l]
            if len(rows) < 30:                                      # campeão novo demais: sem saber do que ele gosta, não há o que prever
                continue
            told, marks = lesson(rows), {}
            for i, (twin, rate, t) in self.cards.items():
                fit, seen = guess(told, t), l.get(str(twin))
                if seen:
                    k = seen[2] / (seen[2] + SURE)
                    fit = k * seen[0] * 100 + (1 - k) * fit
                marks[i] = (fit + RATE * rate) / 100, fit >= 1.5
            out[c] = marks
        return out

    # --- os itens ----------------------------------------------------------------------------------------------
    def sold(self, price):
        """Os lendários (FULL) ou os prismáticos (DEAR) da Arena, sem as botas. Prismático é o que está na lista do jogo, custe o que custar: um deles tem preço de lendário."""
        return [i for i, it in self.st.items.items() if (it.get("maps") or {}).get(MAP) and it.get("name") and "Boots" not in it.get("tags", []) and i != SPATULA
                and (i in self.prisma if price == DEAR else i not in self.prisma and (it.get("gold") or {}).get("total") == price and it["gold"].get("purchasable", True))]

    def grown(self):
        """{item: o que ele era antes de crescer}. A bigorna oferece os dois, como o Cajado do Arcanjo e o Abraço de Seraph, e o que vale para um vale para o outro."""
        out = {}
        for i, it in self.st.items.items():
            was = it.get("specialRecipe") or 0
            if was and i > 10000 and (it.get("maps") or {}).get(MAP):
                out[i] = was if was > 10000 else int(f"22{was:04}")
        return out

    def shoes(self):
        return [i for i, it in self.st.items.items() if (it.get("maps") or {}).get(MAP) and "Boots" in it.get("tags", []) and i > 10000 and (it.get("gold") or {}).get("total") == SHOES]

    def twins(self, i, there):
        """O mesmo item no Desordem: o Gume do Infinito é 223031 na Arena e 3031 lá."""
        s, en = str(i), self.st.items[i].get("en")
        same = [str(k) for k, it in self.st.items.items() if en and it.get("en") == en and k < 10000]
        return [k for k in dict.fromkeys([*([s[2:], "12" + s[2:]] if i > 10000 else [s, "12" + s]), *same]) if k in there]

    def traits(self, i, magic):
        """Os atributos e os efeitos de um item, em partes do que um item costuma dar. A força adaptativa vira o que o campeão usa."""
        it, out = self.st.items[i], {}
        for k, v in (it.get("st") or {}).items():
            if k in UNIT:
                out[k] = v / UNIT[k]
        force = self.prisma.get(i, (0, 0))[1]
        if force:
            out["ap" if magic else "ad"] = out.get("ap" if magic else "ad", 0) + (force / UNIT["ap"] if magic else force * .6 / UNIT["ad"])
        out.update(self.does.get(i) or self.does.get(int(str(i)[-4:])) or {})
        return out

    def cores(self, routes, back):
        """Os trios que os jogadores mais fazem juntos, do mais feito para o menos, com os itens da Arena. `back`: {item do Desordem: item da Arena}."""
        n = {}
        for r in routes or []:
            l = [back[i] for i in map(str, r.get("items") or []) if i in back]                     # o que não existe na Arena, como a Warmog lendária, fica de fora
            if len(l) >= 2:
                n.setdefault(frozenset(l), []).append((r.get("games") or 0, l))
        return [max(x)[1] for x in sorted(n.values(), key=lambda x: -sum(g for g, _ in x))]       # de cada trio, a ordem mais comum

    def items(self, held, heroes, routes):
        """{"legend": {campeão: [[item, letra]]}, "prisma": ..., "shoes": {campeão: [item]}, "cores": {campeão: [trio]}}, do que cada campeão carrega no fim das partidas do Desordem."""
        there = {i for l in held.values() for i in l}
        full, dear, shoes = self.sold(FULL), self.sold(DEAR), self.shoes()
        same = {i: self.twins(i, there) for i in (*full, *shoes)}
        share = {c: {i: sum((held[c].get(k) or {}).get("games", 0) for k in l) / max(1, h.get("games") or 1) for i, l in same.items() if l} for c, h in heroes.items() if c in held}
        mean = {i: max(1e-6, sum(l[i] for l in share.values()) / len(share)) for i in same if same[i]} if share else {}
        back = {k: i for i in reversed(full) for k in same[i]}
        out = {"legend": {}, "prisma": {}, "shoes": {}, "cores": {c: self.cores(l, back) for c, l in routes.items()}}
        for c, l in share.items():
            magic = sum(x for i, x in l.items() if "ap" in (self.st.items[i].get("st") or {})) > sum(x for i, x in l.items() if "ad" in (self.st.items[i].get("st") or {}))
            like = {i: max(-6., min(4., log2(max(1e-4, l[i]) / mean[i]))) for i in full if i in l}
            if len(like) < 25:
                continue
            told = lesson([(self.traits(i, magic), y, 1.) for i, y in like.items()], 3.)
            use = {i: log2(max(1e-4, l[i])) if i in l else min(guess(told, self.traits(i, magic)), 0) - 5 for i in full}        # o que não existe no Desordem fica abaixo do que ele sempre faz
            fit = {i: guess(told, self.traits(i, magic)) + .4 * self.prisma[i][0] for i in dear}
            for name, marks in (("legend", use), ("prisma", fit)):
                k = WIDE / max(.3, (sum((x - sum(marks.values()) / len(marks)) ** 2 for x in marks.values()) / max(1, len(marks))) ** .5) if marks else 1
                out[name][c] = [[i, t] for i, t, _ in letters({str(i): (x * k, False) for i, x in marks.items()}, {str(i): "ouro" for i in marks}, 1.)]
            out["shoes"][c] = sorted((i for i in shoes if i in l), key=lambda i: -l[i])[:3]
        return out

    # --- o que o app mostra ----------------------------------------------------------------------------------------
    def names(self):
        """[(item, nome no idioma do jogo, nome em inglês)] do que sai nas bigornas: é por aqui que o olho reconhece um item na tela."""
        return [(i, self.st.items[i].get("name"), self.st.items[i].get("en")) for i in (*self.sold(FULL), *self.sold(DEAR), *self.grown())]

    def family(self, i):
        """Os grupos em que o jogo só deixa ter um. O item da Arena não diz, mas o do Rift diz."""
        return self.st.family(i) | self.st.family(int(str(i)[-4:]))

    def style(self, i):
        """Para que serve um item: dano mágico, dano físico ou só aguentar. Velocidade de ataque é de quem bate no físico, a não ser que venha com poder de habilidade, como no Dente de Na'Shor."""
        s = self.st.items[i].get("st") or {}
        return {k for k, l in (("ap", ("ap",)), ("ad", ("ad", "crit", "let", "arpen"))) if any(s.get(x) for x in l)} or {"ad" if s.get("as") else "tanque"}

    def goes(self, items):
        """Que tipos de item combinam com estes. Um trio só aceita os dois tipos de dano quando ele mesmo se divide: o de Mata-Cráquens, Guinsoo e Terminus não termina com Chama Sombria."""
        worth = {"ap": 0., "ad": 0.}
        for i in items:
            s = self.st.items[i].get("st") or {}
            worth["ap"] += s.get("ap", 0) * GOLD["ap"]
            worth["ad"] += sum(s.get(k, 0) * GOLD[k] for k in ("ad", "crit", "let", "arpen")) + (0 if s.get("ap") else s.get("as", 0) * GOLD["as"])
        whole = sum(worth.values())
        return {k for k, v in worth.items() if whole and v >= .35 * whole} | {"tanque" for i in items if self.style(i) == {"tanque"}}

    def fill(self, core, ranked):
        """O trio completado até cinco com o que ele mais faz, sem dois da mesma família e sem misturar jeitos de jogar: quem começa de mago não termina de tanque."""
        out, taken = [], set()
        for i in core:
            if not self.family(i) & taken:
                out.append(i)
                taken |= self.family(i)
        kind = self.goes(out) if out else None
        for i in ranked:
            if len(out) >= SLOTS:
                break
            if i not in out and not self.family(i) & taken and (kind is None or self.style(i) & kind):
                out.append(i)
                taken |= self.family(i)
                kind = kind or self.goes(out)
        return out, [i for i in ranked if i not in out and self.style(i) & (kind or {"tanque"})][:6]

    def build(self, champ):
        """A bota, os cinco itens na ordem, os que ficam na fila e outros jeitos de montar que mudam de verdade."""
        c = str(champ)
        ranked = [i for i, _ in (self.table.get("legend") or {}).get(c) or []]
        cores = (self.table.get("cores") or {}).get(c) or []
        items, late = self.fill(cores[0] if cores else [], ranked)
        other = []
        for core in cores[1:]:
            l = self.fill(core, ranked)[0]
            if all(len(set(l) & set(x)) <= 3 for x in (items, *other)):
                other.append(l)
        return {"boots": ((self.table.get("shoes") or {}).get(c) or [])[:2], "items": items, "late": late, "other": other[:2]}

    def places(self, champ):
        """{carta ou item: (letra, posição, de quantos)}. Item vem com o número negativo, para não se confundir com carta."""
        c, out, by, colors = str(champ), {}, {}, self.svc.cards.arena_colors()
        for i, t, _ in (self.table.get("cards") or {}).get(c) or []:
            by.setdefault(colors.get(str(i)), []).append((i, t))
        for name in ("prisma", "legend"):
            by[name + "_item"] = [(-i, t) for i, t in (self.table.get(name) or {}).get(c) or []]
        for l in by.values():
            out.update({i: (t, n, len(l)) for n, (i, t) in enumerate(l, 1)})
        out.update({-i: out[-was] for i, was in self.grown().items() if -was in out})
        return out

    def view(self, champ):
        """Tudo da Arena com um campeão: a build, os prismáticos e as cartas, do melhor para o pior."""
        c, t, card = str(champ), self.table, self.svc.cards.card
        rows = [dict(card(i), tier=x, own=bool(own)) for i, x, own in (t.get("cards") or {}).get(c) or []]
        return {"champ": champ, "patch": t.get("patch"), "busy": not rows and self.svc.cards.lock.locked(), "error": self.svc.cards.error if not rows else None, "build": self.build(champ) if rows else None,
                "prisma": [{"id": i, "tier": x} for i, x in (t.get("prisma") or {}).get(c) or []],
                "groups": [{"color": k, "list": [r for r in rows if r["color"] == k]} for k in ("prisma", "ouro", "prata")] if rows else []}

    def mixed(self):
        """A loja de quem confirmou a Bravura, enquanto ninguém sabe o campeão: para cada tipo, a build de verdade que mais se parece com as dos outros campeões dele."""
        all_, out = [((self.st.champs.get(int(c), {}).get("tags") or [None])[0], self.build(c)) for c in self.table.get("legend") or {}], []
        for kind, hurt, title in KINDS:
            some = [b["boots"][:1] + b["items"] for k, b in all_ if k == kind and b["items"] and (not hurt or hurt in self.goes(b["items"]))]
            n = {}
            for l in some:
                for i in l:
                    n[i] = n.get(i, 0) + 1
            if some:
                out.append((f"Se cair {title}", [(i, 1) for i in max(some, key=lambda l: sum(n[i] for i in l) / len(l))]))
        return out

    def blocks(self, champ):
        """A build no formato da loja do cliente."""
        if champ == BRAVE:
            return self.mixed()
        b, st = self.build(champ), self.st
        out = [("Botas", b["boots"]), ("Sua build na Arena", b["items"]), *(("Outro jeito", l) for l in b["other"]), ("Prismáticos, do melhor para o pior", [i for i, _ in ((self.table.get("prisma") or {}).get(str(champ)) or [])[:10]]), ("Para trocar", b["late"])]
        return [(t, [(i, 1) for i in l if i in st.items]) for t, l in out if l]
