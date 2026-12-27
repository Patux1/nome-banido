"""As cartas do ARAM: Desordem e da Arena: o tier de cada uma para o seu campeão. A conta da Arena fica em `arena.py`.

De onde vem o tier: AramHex, de czgreat, que soma dezenas de milhões de partidas do modo e publica o resultado sob CC BY-NC 4.0. O app baixa a tabela, faz a
própria conta (`grades.py`) e guarda só a letra e a ordem. A Riot não deixa app nenhum mostrar taxa de vitória de aprimoramento, então ela não aparece em lugar
nenhum: nem na tela, nem no banco.

Quais cartas foram oferecidas o jogo não conta para programa nenhum. Quem descobre é o olho (`eye.py`), que lê o título delas na tela, e aqui o texto lido
vira carta, pelo nome mais parecido.
"""
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zlib
from difflib import SequenceMatcher

from .grades import letters, measure, median, study

HOMES = ("https://raw.githubusercontent.com/czgreat/aramhex-data/main/", "https://cdn.jsdelivr.net/gh/czgreat/aramhex-data@main/")      # o segundo é um espelho, para quando o primeiro estiver lotado
CREDIT = "https://github.com/czgreat/aramhex-data"
CD = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/"
NAMES = "/lol-game-data/assets/v1/cherry-augments.json"             # a mesma lista no cliente do LoL, já no idioma dele
FRESH = 24 * 3600                                                   # de quanto em quanto tempo procurar tabela nova
BANDS = (("casual", .5), ("mid", 1.), ("high", 2.))                 # as faixas de habilidade que a tabela separa, e quanto cada uma pesa. A última são os 5% melhores
VERSION = 2                                                         # muda quando a conta muda: a tabela guardada pela versão anterior do app é refeita
RARITY = {"prismatic": "prisma", "gold": "ouro", "silver": "prata", "kPrismatic": "prisma", "kGold": "ouro", "kSilver": "prata"}
MODE, ROOTS = "KIWI", "KIWI_JADE"                                   # como o jogo chama o ARAM: Desordem, e o Desordem Raiz, que usa as mesmas cartas
CHAOS = (MODE, ROOTS)


def download(url, timeout=25):
    """Baixa e abre um JSON. Servidor lotado costuma passar em segundos, então tenta de novo antes de desistir."""
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=timeout) as r:
                raw = r.read()
                return json.loads(zlib.decompress(raw, 31) if r.headers.get("Content-Encoding") == "gzip" else raw)
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == 2:
                raise
        time.sleep(1.5 * (n + 1))


def plain(text):
    """Só letras e números, sem acento: o que sobra de comum entre o nome e o que foi lido na tela."""
    t = unicodedata.normalize("NFKD", str(text or "").lower().replace("ß", "ss"))
    return re.sub(r"[^a-z0-9]+", "", "".join(c for c in t if not unicodedata.combining(c)))


def alike(a, b):
    """O quanto dois textos já limpos se parecem, de 0 a 1."""
    if a == b:
        return 1.
    if not a or not b or min(len(a), len(b)) / max(len(a), len(b)) < .7:
        return 0.
    m = SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.quick_ratio() >= .7 else 0.


class Cards:
    def __init__(self, svc):
        self.svc, self.db, self.lock, self.get, self.error, self._table, self._named, self._arena = svc, svc.db, threading.Lock(), download, None, None, None, None
        self.tried, self.book, self.held, self.at, self.many = 0., {}, [], 0., 0        # book: o índice de nomes já limpo, um por modo. held: [(carta, leituras sem ver)] do que está na tela agora

    # --- a tabela ---------------------------------------------------------------------------------
    @property
    def table(self):
        """A tabela guardada. Fica na memória: a tela pergunta por ela várias vezes por segundo."""
        if self._table is None:
            self._table = self.db.get("cartas") or {}
        return self._table

    @property
    def named(self):
        """{carta: [nome no idioma do jogo, nome em inglês, ícone, cor]}"""
        if self._named is None:
            self._named = (self.db.get("cartas_nomes") or {}).get("list") or {}
        return self._named

    @property
    def arena(self):
        """As que só a Arena tem, no mesmo formato."""
        if self._arena is None:
            self._arena = (self.db.get("cartas_nomes") or {}).get("arena") or {}
        return self._arena

    def arena_colors(self):
        """{carta: cor} das que saem na Arena. Umas são só dela, outras vieram do Desordem, e os itens dos convidados de honra só se comparam entre eles."""
        have = getattr(self.svc, "arena", None)
        return {i: "evento" if i in have.event else r[3] for i in (have.cards if have else ()) for r in [self.arena.get(i) or self.named.get(i)] if r and (r[3] or i in have.event)}

    def refresh(self, wait=False):
        """Baixa a tabela se ela tem mais de um dia. Em segundo plano, a não ser que alguém esteja esperando."""
        if not self.stale() or time.time() - self.tried < 60:
            return
        self.tried = time.time()
        if wait:
            return self.pull()
        threading.Thread(target=self.pull, daemon=True).start()

    def stale(self):
        t, arena = self.table, getattr(self.svc, "arena", None)
        return time.time() - (t.get("at") or 0) > FRESH or t.get("v") != VERSION or not self.named or bool(arena) and arena.stale(t.get("seq"))

    def source(self):
        """(endereço, latest.json) do primeiro lugar que responder."""
        for n, home in enumerate(HOMES):
            try:
                return home, self.get(home + "latest.json")
            except (OSError, ValueError):
                if n == len(HOMES) - 1:
                    raise

    def pull(self):
        with self.lock:
            try:
                (home, top), old = self.source(), self.table
                arena, found = getattr(self.svc, "arena", None), None
                base = home + str(top["path"]).strip("/") + "/"
                if old.get("seq") != top.get("seq") or old.get("v") != VERSION or arena and arena.stale(top.get("seq")):
                    rarity = {i: RARITY[x["rarity"]] for i, x in self.get(base + "augments.json").items() if x.get("rarity") in RARITY}
                    found = study(self.parts(base, top.get("bands")), rarity)
                    tiers = {c: letters(l, rarity) for c, l in measure(found).items()}
                    old = {"v": VERSION, "seq": top.get("seq"), "patch": top.get("patch"), "until": str(top.get("snapshot_at") or "")[:10], "matches": top.get("matches"), "rarity": rarity, "tiers": tiers}
                self.db.set("cartas", dict(old, at=time.time()))
                self._table = None
                self.names()
                self._named = self._arena = None
                if arena and found:
                    arena.learn(found, self.arena_colors(), self.get, base, top)
                self.error = None
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                self.error = f"Não consegui baixar o tier das cartas: {e}"
                print("! " + self.error)
            finally:
                self._table = self._named = self._arena = None
                self.book = {}
                self.db.close()

    def parts(self, base, bands):
        """[(campeões, pares, peso)] de cada faixa de habilidade. Tabela sem as faixas entra inteira."""
        if bands:
            try:
                return [(self.get(f"{base}bands/{b}/heroes.json"), self.get(f"{base}bands/{b}/hero_augments.json"), w) for b, w in BANDS]
            except (OSError, ValueError):
                pass
        return [(self.get(base + "heroes.json"), self.get(base + "hero_augments.json"), 1.)]

    # --- os nomes -----------------------------------------------------------------------------------
    def names(self):
        """O nome e o ícone de cada carta: do cliente do LoL, que já vem no idioma do jogo, ou da lista pública. O inglês vai junto, para quem joga em inglês."""
        have = set(self.table.get("rarity") or {})
        try:
            mine = self.svc.client.get(NAMES)
        except (RuntimeError, OSError, ValueError):
            mine = None
        if not isinstance(mine, list) or not mine:
            mine = self.get(CD + "pt_br/v1/cherry-augments.json")
        try:
            english = {x["id"]: x.get("nameTRA") for x in self.get(CD + "default/v1/cherry-augments.json")}
        except (OSError, ValueError, KeyError, TypeError):
            english = {}
        out, arena = {}, {}
        for x in mine:
            i = x.get("id")
            if not isinstance(i, int):
                continue
            path = str(x.get("augmentSmallIconPath") or "").lower()
            (arena if i < 1000 and str(i) not in have else out)[str(i)] = [         # abaixo de mil são as da Arena, com os mesmos nomes: o olho não pode confundir
                x.get("nameTRA") or "", english.get(i) or "", CD + "default/" + path.split("/lol-game-data/assets/")[-1] if path else "", RARITY.get(x.get("rarity"), "")]
        if out:
            self.db.set("cartas_nomes", {"at": time.time(), "list": out, "arena": arena})

    def hand(self, champ, ids, chaos=True, arena=False):
        """As cartas que alguém escolheu na partida, na ordem, com o tier do modo em que foi. A que ainda não tem nome fica de fora."""
        tiers = self.tiers(champ) if chaos else {i: t for i, (t, _, _) in self.svc.arena.places(champ).items()} if arena and getattr(self.svc, "arena", None) else {}
        return [c for c in (dict(self.card(i), tier=tiers.get(i)) for i in ids if str(i) in self.named or str(i) in self.arena) if c["name"]]

    def card(self, i):
        name, english, icon, color = self.named.get(str(i)) or self.arena.get(str(i)) or ["", "", "", ""]
        return {"id": int(i), "name": name or english or f"Carta {i}", "icon": icon, "color": (self.table.get("rarity") or {}).get(str(i)) or color}

    # --- o que aparece no app -------------------------------------------------------------------------
    def graded(self, champ):
        """[[carta, letra, é a cara dele]] de um campeão. A tabela de uma versão anterior do app vem sem o último."""
        return [r if len(r) > 2 else [*r, 0] for r in (self.table.get("tiers") or {}).get(str(champ)) or []]

    def tiers(self, champ):
        """{carta: letra} de um campeão."""
        return {i: t for i, t, _ in self.graded(champ)}

    def places(self, champ):
        """{carta: (letra, posição, de quantas)}: a posição é entre as da mesma cor naquele campeão, e é ela que desempata duas com a mesma letra."""
        by, color = {}, self.table.get("rarity") or {}
        for i, t, _ in self.graded(champ):
            by.setdefault(color.get(str(i)), []).append((i, t))
        return {i: (t, n, len(l)) for l in by.values() for n, (i, t) in enumerate(l, 1)}

    def view(self, champ):
        """As cartas de um campeão, por cor e da melhor para a pior. Sem número nenhum: só a letra e a ordem."""
        self.refresh()
        t = self.table
        rows = [dict(self.card(i), tier=x, own=bool(own)) for i, x, own in self.graded(champ)]
        return {"champ": champ, "patch": t.get("patch"), "until": t.get("until"), "matches": t.get("matches"), "credit": CREDIT, "error": self.error if not rows else None, "busy": not rows and self.lock.locked(),
                "groups": [{"color": c, "list": [r for r in rows if r["color"] == c]} for c in ("prisma", "ouro", "prata")] if rows else []}

    # --- o que o olho leu ----------------------------------------------------------------------------------
    def index(self, arena=False):
        """{nome limpo: [cartas]}, com o nome no idioma do jogo e em inglês. Na Arena entram também os itens das bigornas, com o número negativo, e saem as cartas que só o Desordem tem."""
        if arena not in self.book:
            a, out = self.svc.arena if arena else None, {}
            have = a.cards if a else self.table.get("rarity") or {}
            for i, (name, english, _, _) in ({**self.named, **self.arena} if a else self.named).items():
                if a and int(i) >= 1000 and i not in have:
                    continue
                for n in {plain(name), plain(english)} - {""}:
                    out.setdefault(n, []).append(int(i))
            for i, name, english in a.names() if a else ():
                for n in {plain(name), plain(english)} - {""}:
                    out.setdefault(n, []).append(-i)
            # donos do mesmo nome: primeiro a carta que tem tier neste modo, depois o item, e por último carta que não leva tier. Crueldade é prismático na Arena e carta no Desordem
            self.book[arena] = {n: sorted(l, key=lambda i: 0 if str(i) in have else 1 if i < 0 else 2) for n, l in out.items()}
        return self.book[arena]

    def find(self, text, arena=False):
        """(carta, semelhança) do nome mais parecido com o que foi lido, ou None. Nome curto precisa bater quase inteiro."""
        t, book = plain(text), self.index(arena)
        if len(t) < 3:
            return None
        hit = book.get(t)
        if hit:
            return hit[0], 1.
        n, x = max(((n, alike(t, n)) for n in book), key=lambda y: y[1], default=("", 0.))
        return (book[n][0], x) if x >= (.9 if len(n) < 8 else .8) else None

    @staticmethod
    def rows(lines, h):
        """O que foi lido, linha por linha: [[texto, onde começa, onde termina, y]]. O leitor às vezes parte um título em pedaços, e aqui eles se juntam.
        Entre uma carta e outra sobra espaço, então duas nunca viram uma."""
        out = []
        for text, x0, x1, y in sorted(lines, key=lambda l: l[1]):
            near = next((r for r in out if abs(r[3] - y) < .014 * h and -.02 * h < x0 - r[2] < .03 * h), None)
            if near:
                near[0], near[2], near[3] = f"{near[0]} {text}", max(near[2], x1), (near[3] + y) / 2
            else:
                out.append([text, x0, x1, y])
        return out

    @staticmethod
    def fit(xs, w, h, usual=None):
        """(quantas cartas, distância entre elas, lugar de cada uma) que explica onde os títulos estão. As cartas ficam lado a lado, no meio da tela: três quase sempre,
        e quatro quando o Maestro Jhin está em cena. `usual` é a distância de sempre naquele modo. None: isso não é a escolha de cartas."""
        best, usual = None, usual or PITCH
        for n, tight, far, slack, rare in ((3, .31, .36, .045, 0), (4, .26, .36, .04, .004), (5, .24, .36, .035, .02), (2, .31, .4, .035, .02)):
            alone = len(xs) == 1                                  # um título só se explica de muitos jeitos: aí vale apenas o lugar de sempre
            for p in (usual, *(() if alone else (k / 200 for k in range(round(tight * 200), round(far * 200) + 1)))):
                at = [(x - w / 2) / (p * h) + (n - 1) / 2 for x in xs]
                spot = [round(x) for x in at]
                off = max(abs(x - k) for x, k in zip(at, spot)) * p
                if off < (.025 if alone else slack) and len(set(spot)) == len(spot) and 0 <= min(spot) and max(spot) < n:
                    cost = off + abs(p - usual) * .1 + rare                                  # na dúvida, a distância de sempre e a quantidade mais comum
                    if best is None or cost < best[0]:
                        best = cost, n, p, spot
        return best and best[1:]

    def read(self, lines, w, h, arena=False):
        """Do texto da tela para as cartas, da esquerda para a direita. `lines`: [[texto, onde começa, onde termina, y do meio]] em pixels do jogo.
        Vale uma linha ou duas seguidas, porque nome comprido quebra. Os títulos ficam todos na mesma altura e bem espaçados: é isso que separa um título de uma palavra
        da descrição que também é nome de carta, como Power. Nada aqui conta com três cartas: o lugar delas sai do que foi lido."""
        rows, found, best = self.rows(lines, h), [], []             # found: (carta, semelhança, tamanho, x, y)
        usual, rise, wide, lift = SEAT if arena else (PITCH, TOP, WIDTH, 0)
        mid = lambda r: (r[1] + r[2]) / 2
        pairs = [(f"{a[0]} {b[0]}", (mid(a) + mid(b)) / 2, b[3] if arena else (a[3] + b[3]) / 2) for a in rows for b in rows if .008 * h < b[3] - a[3] < .05 * h and abs(mid(a) - mid(b)) < .03 * h]
        for text, x, y in [(r[0], mid(r), r[3]) for r in rows] + pairs:
            got = self.find(text, arena)
            if got:
                found.append((got[0], got[1], len(text), x, y))
        for _, _, _, _, y in found:
            row = []
            for f in sorted((f for f in found if abs(f[4] - y) < .03 * h), key=lambda f: (-f[1], -f[2])):          # "Aprimorar Dança da Morte" em duas linhas ganha de "Dança da Morte"
                if all(abs(f[3] - o[3]) > .15 * h for o in row):
                    row.append(f)
            while len(row) > 1 and not self.fit([f[3] for f in row], w, h, usual):                                        # um intruso na mesma altura: sai o menos certo
                row.pop()
            if row and self.fit([f[3] for f in row], w, h, usual) and (len(row), sum(f[1] for f in row)) > (len(best), sum(f[1] for f in best)):
                best = row
        if not best:
            return []
        n, p, spot = self.fit([f[3] for f in best], w, h, usual)
        y, out = median(f[4] for f in best), []
        for slot, (i, sure, _, x, _) in sorted(zip(spot, best)):     # a carta está no meio da coluna, e não onde a letra treme
            mid = w / 2 + (slot - (n - 1) / 2) * p * h
            out.append({"slot": slot, "of": n, "wide": round(wide * p / usual * h), "id": i, "sure": sure, "x": round(mid if abs(x - mid) < .02 * h else x), "y": round(y), "top": round(y - rise * min(1., p / usual) * h), "lift": lift})       # carta mais apertada é carta menor
        return out

    def called(self, i):
        """O nome de uma carta, ou do item se o número é negativo."""
        return self.card(i)["name"] if i > 0 else self.svc.arena.st.item_name(-i)

    def look(self, lines, box, champ, arena=False):
        """Uma leitura do olho: guarda as cartas que estão na tela, com a letra de cada uma, e diz quantas são. Para começar precisa de duas, porque um nome solto
        pode ser outra coisa. Depois, uma carta só some se faltar em duas leituras seguidas: o brilho dela às vezes atrapalha."""
        x0, y0, w, h = box
        got, tiers, old = self.read(lines, w, h, arena), self.svc.arena.places(champ) if arena else self.places(champ), self.held if time.time() - self.at < 3 else []
        self.at = time.time()
        if len(got) < 2 and not old:
            got = []
        if len(got) > 1 and got[0]["of"] != self.many:              # três viraram quatro, ou o contrário: é outra escolha, e nada da anterior vale
            old, self.many = [], got[0]["of"]
        now = [({"id": c["id"], "name": self.called(c["id"]), **dict(zip(("tier", "place", "of"), tiers.get(c["id"]) or (None, None, None))), "x": x0 + c["x"], "y": y0 + c["top"], "w": c["wide"], "h": h, "lift": c["lift"]}, 0) for c in got]
        now += [(c, miss + 1) for c, miss in old if miss < 1 and all(abs(c["x"] - x["x"]) > .12 * h for x, _ in now)]          # no lugar dela não apareceu outra
        self.held = sorted(now, key=lambda x: x[0]["x"])
        return len(now)

    def clear(self):
        self.held = []

    def now(self):
        """As cartas que estão na tela, da esquerda para a direita, para o painel. Somem sozinhas se o olho parar de ver. A que não tem tier fica sem selo: uma interrogação não ajuda ninguém a escolher."""
        return [c for c, _ in self.held if c["tier"]] if self.held and time.time() - self.at < 3 else None


PITCH, TOP, WIDTH = .341, .229, .293                                # em partes da altura do jogo: a distância entre uma carta e outra, do título até o alto dela, e a largura
SEAT = .328, .2325, .297, 20                                        # o mesmo na Arena, medido na gravação de uma partida. No alto da carta ficam as estrelas do nível dela, e o emblema sobe isto (em 1080) para não tampar
