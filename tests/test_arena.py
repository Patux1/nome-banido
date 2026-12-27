"""A Arena: a conta que prevê carta e item por campeão, a build, o que o olho reconhece, a seleção e os painéis."""
import io
import json
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import arena, cards, config, demo, draft, eye, live, panels, seal
from fita.config import Config
from fita.db import DB
from fita.service import Service
from fita.static import Static

W, H = 1920, 1080
n_ = iter(range(1, 10 ** 6))
MID = [round(W / 2 + k * cards.PITCH * H) for k in (-1, 0, 1)]


class Banco(dict):
    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))

    def close(self):
        pass


def closed(*_):
    raise RuntimeError("cliente fechado")


def shop(get=demo.fake_cards):
    """O pedaço do app que cuida da Arena, com os dados do modo demo."""
    db = Banco()
    st = Static(db, demo.static)
    st.refresh()
    svc = SimpleNamespace(db=db, st=st, client=SimpleNamespace(get=closed), cfg={"hud_cards": "sempre"})
    svc.arena, svc.cards = arena.Arena(svc), cards.Cards(svc)
    svc.cards.get = get
    svc.cards.pull()
    return svc


# as cartas que o próprio jogo tem ligadas na Arena, lidas dos arquivos dele na versão 16.24
POOL = """1-7 9-30 32-39 41-54 56-58 60-70 72-82 84-90 92-94 96-98 102-105 107-110 112-113 115-116 118 120 123 125 129 133-136 138 141 149-152 154 156 165 171-172 174-175 177 180-181 192-195 198 200
204-208 211 214-229 231-234 236-241 243 251 301-305 308-314 316-319 321-324 327 330 333 335-336 338 340-351 354-359 361-362 364-381 383-384 387-394 396-397 404-405 1001 1005 1034 1320 1322 1324-1325
1328 1332-1333 1344 1358 1373 1379 1386 1401 1405 1413 1416 1418 1420 2008-2010 2016 2018 2024 2026 2032 2043 2087 2099 2107 2132 2134"""


def at(text, x, y, h=H):
    half = len(text) * .0052 * h
    return [text, x - half, x + half, y]


class Conta(unittest.TestCase):
    def test_sistema_de_equacoes(self):
        a, b = [[2., 1., 0.], [1., 3., 1.], [0., 1., 4.]], [5., 10., 14.]
        x = arena.solve([list(r) for r in a], list(b))
        for row, want in zip(a, b):
            self.assertAlmostEqual(sum(k * v for k, v in zip(row, x)), want, 9)
        self.assertEqual([round(v, 9) for v in arena.solve([[0., 1.], [1., 0.]], [3., 7.])], [7., 3.])         # zero na diagonal: troca as linhas

    def test_aprende_o_que_cada_etiqueta_vale(self):
        rows = [({"ap": a, "as": b}, 1 + 2 * a - 3 * b, 1.) for a in (0, 1, 2) for b in (0, 1, 2)] * 20
        told = arena.lesson(rows, .001)
        self.assertAlmostEqual(told[""], 1, 2)
        self.assertAlmostEqual(told["ap"], 2, 2)
        self.assertAlmostEqual(told["as"], -3, 2)
        self.assertAlmostEqual(arena.guess(told, {"ap": 1, "nunca vista": 5}), 3, 2)                       # etiqueta que ele não conhece não opina
        shy = arena.lesson([({"ap": 1.}, 10., 1.), ({}, 0., 1.)])
        self.assertLess(shy["ap"], 2)                                                                      # um exemplo só não vira certeza

    def test_etiquetas(self):
        self.assertEqual(arena.tags("as:1.5 ad me:0.3"), {"as": 1.5, "ad": 1., "me": .3})
        self.assertEqual(arena.tags(""), {})


class Folha(unittest.TestCase):
    """arena.json, que é feito à mão."""
    def setUp(self):
        self.s = json.loads(arena.SHEET.read_text("utf-8"))

    def test_nada_ficou_solto(self):
        for i, (name, twin, rate, text) in self.s["cards"].items():
            self.assertTrue(name and i.isdigit() and -2 <= rate <= 2, i)
            self.assertTrue(str(twin) in self.s["tags"] or not twin or not text, (i, name))
            arena.tags(text)
        known = {k for _, t in self.s["tags"].values() for k in arena.tags(t)}
        for i, (name, twin, _, text) in self.s["cards"].items():
            self.assertLessEqual(set(arena.tags(text)), known | {"st", "mi"}, name)                         # etiqueta que nenhuma carta do Desordem tem não ensina nada
        self.assertTrue(all(len(x) == 3 for x in self.s["prismatic"].values()))

    def test_toda_carta_que_o_jogo_oferece_esta_na_folha(self):
        """Do Lixo ao Luxo faltava, e na tela dele aparecia um ponto de interrogação."""
        pool = {i for a, _, b in (x.partition("-") for x in POOL.split()) for i in range(int(a), int(b or a) + 1)}
        rated, event, quiet = {int(i) for i in self.s["cards"]}, {int(i) for i in self.s["event"]}, set(self.s["quiet"])
        self.assertEqual((len(pool), sorted(pool ^ (rated | event | quiet))), (279, []))
        self.assertFalse(rated & event or rated & quiet or event & quiet)
        for name, twin, rate, text in self.s["event"].values():
            self.assertTrue(name and not twin and text and -2 <= rate <= 2, name)

    def test_sem_taxa_de_vitoria(self):
        self.assertNotIn("%", json.dumps(self.s))


class Cartas(unittest.TestCase):
    def found(self, lift, champs=6):
        """O que grades.study devolveria: `lift(campeão, etiquetas)` é o quanto cada carta rende a mais nele."""
        a = shop().arena
        return a, {str(c): {i: (lift(c, t), 0., 50_000, 0.) for i, t in a.known.items()} for c in range(1, champs + 1)}

    def test_carta_que_so_a_arena_tem_segue_o_gosto_do_campeao(self):
        a, found = self.found(lambda c, t: .03 * t.get("as", 0) - .02 * t.get("ap", 0) if c == 1 else .03 * t.get("ap", 0) - .02 * t.get("as", 0))
        got = a.fits(found)
        fast, magic = "52", "156"                                                      # Golpes Velozes, que é ataque básico, e a missão do Chapéu do Wooglet, que é poder
        self.assertGreater(got["1"][fast][0], got["1"][magic][0] + .03)
        self.assertGreater(got["2"][magic][0], got["2"][fast][0] + .02)
        self.assertTrue(got["1"][fast][1])                                             # e é a cara dele

    def test_carta_que_existe_nos_dois_vale_o_resultado_dela(self):
        a, found = self.found(lambda c, t: 0.)
        i, (twin, rate, _) = next((i, x) for i, x in a.cards.items() if x[0] and x[1] == 0)
        found["1"][str(twin)] = (.06, 0., 80_000, 0.)
        found["2"][str(twin)] = (.06, 0., 300, 0.)
        got = a.fits(found)
        self.assertGreater(got["1"][i][0], .05)
        self.assertLess(got["2"][i][0], .02)                                           # quase sem jogo, quem manda é a previsão

    def test_item_de_convidado_de_honra_so_se_compara_com_os_outros(self):
        svc = shop()
        t, sheet = svc.arena, json.loads(arena.SHEET.read_text("utf-8"))
        svc.cards._arena = dict(svc.cards.arena, **{i: [r[0], r[0], "", ""] for i, r in sheet["event"].items()})             # o jogo não dá cor para eles
        self.assertEqual({svc.cards.arena_colors()[i] for i in t.event}, {"evento"})
        found = {"1": {i: (.03 * x.get("as", 0) - .03 * x.get("sv", 0), 0., 50_000, 0.) for i, x in t.known.items()}}
        got = [(str(i), l) for i, l, _ in arena.letters(t.fits(found)["1"], svc.cards.arena_colors(), 1.) if str(i) in t.event]
        self.assertEqual(({i for i, _ in got}, got[0][0]), (t.event, "348"))                    # quem vive de ataque básico quer a Navalha Sangrenta
        self.assertGreater("DCBAS".index(got[0][1][0]), "DCBAS".index(got[-1][1][0]))

    def test_campeao_sem_dados_fica_sem_letra(self):
        a, found = self.found(lambda c, t: 0.)
        found["9"] = {i: found["1"][i] for i in list(found["1"])[:5]}
        self.assertNotIn("9", a.fits(found))


class Guardado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = shop()

    def test_so_letra_e_ordem(self):
        self.assertIsNone(self.svc.cards.error)
        kept, seen = json.dumps(self.svc.db["arena"]), json.dumps(self.svc.arena.view(222))
        for word in ("win", "wins", "games", "rate", "wr", "%"):
            self.assertNotIn(f'"{word}"', kept)
            self.assertNotIn(f'"{word}"', seen)

    def test_tela_inteira(self):
        v = self.svc.arena.view(222)
        self.assertEqual([g["color"] for g in v["groups"]], ["prisma", "ouro", "prata"])
        self.assertTrue(all(c["name"] and c["tier"] for g in v["groups"] for c in g["list"]))
        self.assertEqual({x["id"] for x in v["prisma"]}, {i for i, _, _ in demo.PRISMATIC})
        b = v["build"]
        self.assertEqual(len(b["items"]), arena.SLOTS)
        self.assertTrue(all(self.svc.st.items[i]["maps"] == {"30": True} for i in (*b["boots"], *b["items"], *b["late"])))
        self.assertEqual(self.svc.arena.view(99999)["build"], None)

    def test_atirador_e_mago_querem_coisas_diferentes(self):
        top = lambda c: [x["id"] for x in self.svc.arena.view(c)["prisma"][:5]]
        self.assertTrue({443060, 446671, 443069} & set(top(222)), top(222))            # Jinx: crítico
        self.assertTrue({444636, 446656, 447113} & set(top(103)), top(103))            # Ahri: poder de habilidade
        self.assertFalse({443083, 443193} & set(top(103)))

    def test_nao_repete_familia_nem_mistura_jeito_de_jogar(self):
        a = self.svc.arena
        for c in demo.CHAMPS:
            b = a.build(c)
            for l in (b["items"], *b["other"]):
                fams = [f for i in l for f in a.family(i)]
                self.assertEqual(len(fams), len(set(fams)), (c, l))
                self.assertEqual(len(l), len(set(l)))
        with mock.patch.object(a, "family", lambda i: set()):
            ap, tank = next(i for i in a.sold(arena.FULL) if a.style(i) == {"ap"}), next(i for i in a.sold(arena.FULL) if a.style(i) == {"tanque"})
            self.assertNotIn(tank, a.fill([ap], [tank, *a.sold(arena.FULL)])[0])

    def test_nao_mistura_dano_fisico_com_magico(self):
        """O trio de ataque rápido da Kai'Sa não termina com item de mago só porque o Guinsoo dá um pouco dos dois. Quem mistura de verdade, como o Jax, continua podendo."""
        a, st = self.svc.arena, self.svc.st
        new = {223124: {"ad": 30., "ap": 30., "as": 25.}, 223302: {"ad": 30., "as": 35., "arpen": 30.}, 222510: {"hp": 300., "ap": 60., "as": 20.}, 223146: {"ap": 80., "ad": 40.}, 226333: {"ad": 60., "ar": 50.}}
        fast, mage, both = [226672, 223124, 223302], [222510, 224645, 223089], [222510, 223146, 226333]
        with mock.patch.dict(st.items, {i: {"name": str(i), "st": x} for i, x in new.items()}), mock.patch.object(a, "family", lambda i: set()):
            self.assertEqual([a.goes(l) for l in (fast, mage, both)], [{"ad"}, {"ap"}, {"ap", "ad"}])
            self.assertEqual(a.style(222510), {"ap"})                                                          # a velocidade de ataque dela não faz dela um item de atirador
            self.assertEqual(a.fill(fast, [224645, 226655, 223153, 223085])[0][3:], [223153, 223085])
            self.assertEqual(a.fill(mage, [223153, 223031, 223102, 223157])[0][3:], [223102, 223157])
            self.assertEqual(a.fill(both, [223153, 224645])[0][3:], [223153, 224645])
            self.assertEqual(a.goes([223084, 223068]), {"tanque"})

    def test_prismatico_e_o_que_esta_na_lista_do_jogo(self):
        """A Armadura Sangrenta do Suserano é prismática com preço de lendário, e o app mandava comprar. A Espátula Dourada nem sai de bigorna."""
        a, st = self.svc.arena, self.svc.st
        new = lambda n, price=2500, **k: dict({"name": n, "en": n, "gold": {"total": price, "purchasable": True}, "maps": {"30": True}, "tags": [], "st": {"ad": 40.}}, **k)
        more = {447111: new("Armadura Sangrenta do Suserano"), arena.SPATULA: new("Espátula Dourada"), 223003: new("Cajado do Arcanjo"), 223119: new("Aproximação Invernal"),
                223040: new("Abraço de Seraph", gold={"total": 2500, "purchasable": False}, specialRecipe=223003), 223121: new("Fimbulwinter", gold={"total": 2500, "purchasable": False}, specialRecipe=3119)}
        with mock.patch.dict(st.items, more):
            full, dear = a.sold(arena.FULL), a.sold(arena.DEAR)
            self.assertEqual((447111 in dear, 447111 in full, arena.SPATULA in (*full, *dear), 223003 in full, 223040 in full), (True, False, False, True, False))
            self.assertEqual(a.grown(), {223040: 223003, 223121: 223119})
            a._table = {"cards": {"1": []}, "prisma": {}, "legend": {"1": [[223031, "S"], [223003, "A"]]}}
            try:
                self.assertEqual((a.places(1)[-223003], a.places(1)[-223040], -223121 in a.places(1)), (("A", 2, 2), ("A", 2, 2), False))              # cresceu, e vale o mesmo
            finally:
                a._table = None
            self.assertLess({223040, 223121, 447111}, {i for i, _, _ in a.names()})

    def test_loja_da_bravura(self):
        """Enquanto ninguém sabe quem caiu, vai o que cada tipo de campeão mais usa."""
        a, st = self.svc.arena, self.svc.st
        got = a.blocks(arena.BRAVE)
        self.assertGreaterEqual(len(got), 4)
        self.assertTrue(all(t.startswith("Se cair um ") and len(l) == arena.SLOTS + 1 and len({i for i, _ in l}) == len(l) for t, l in got), got)
        real = [a.build(c)["boots"][:1] + a.build(c)["items"] for c in a.table["legend"]]
        self.assertTrue(all([i for i, _ in l] in real for _, l in got))                          # cada uma é a build de um campeão de verdade, e não uma mistura
        mage = [i for i, _ in dict(got)["Se cair um mago"]]
        self.assertGreater(sum("ap" in (st.items[i].get("st") or {}) for i in mage), 2)
        self.assertTrue(all(st.items[i]["maps"] == {"30": True} for _, l in got for i, _ in l))

    def test_loja(self):
        blocks = dict(self.svc.arena.blocks(222))
        self.assertEqual([n for _, n in blocks["Sua build na Arena"]], [1] * arena.SLOTS)
        self.assertIn("Prismáticos, do melhor para o pior", blocks)
        self.assertEqual(self.svc.arena.blocks(99999), [])

    def test_so_refaz_quando_muda(self):
        svc, asked = shop(), []
        svc.cards.get = lambda url, *a: (asked.append(url.rsplit("/", 1)[-1]), demo.fake_cards(url))[1]
        svc.cards.pull()
        self.assertNotIn("hero_item_holdings.json", asked)
        svc.db["arena"]["v"], svc.arena._table = 0, None                               # o app mudou a conta da Arena, e a tabela do Desordem é a mesma
        svc.cards.pull()
        self.assertIn("hero_item_holdings.json", asked)
        self.assertEqual(svc.arena.table["v"], arena.VERSION)

    def test_itens_fora_do_ar_nao_apagam_o_que_havia(self):
        def torn(url, *a):
            if url.endswith("hero_item_holdings.json"):
                raise OSError("fora do ar")
            return demo.fake_cards(url)
        svc = shop()
        before = json.dumps(svc.db["arena"])
        svc.db["arena"]["v"], svc.arena._table, svc.cards.get = 0, None, torn
        svc.cards.pull()
        self.assertIn("fora do ar", svc.cards.error)
        self.assertEqual(len(json.dumps(svc.db["arena"])), len(before))
        self.assertTrue(svc.cards.tiers(103))                                          # e as do Desordem seguem de pé


class Olho(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = shop()

    def test_le_carta_e_item_da_arena(self):
        c, a = self.svc.cards, self.svc.arena
        n = c.look([at("Espada do Divino", MID[0], 440), at("Força do Vendava1", MID[1], 440), at("Crueldade", MID[2], 440)], [0, 0, W, H], 222, True)
        self.assertEqual(n, 3)
        got = c.now()
        self.assertEqual([x["name"] for x in got], ["Espada do Divino", "Força do Vendaval", "Crueldade"])
        self.assertEqual([x["id"] for x in got], [-443060, -446671, -447109])
        self.assertTrue(all(x["of"] == len(demo.PRISMATIC) and x["tier"] for x in got))
        self.assertLess(got[0]["place"], got[2]["place"])                              # na Jinx, o de crítico vem antes do de prender
        c.clear()

    def test_item_com_nome_de_carta_de_outro_modo(self):
        """Crueldade é prismático na Arena e carta no Desordem. O app olhava a carta, que não tem tier na Arena, e punha um ponto de interrogação em cima do item."""
        c, a = self.svc.cards, self.svc.arena
        self.assertEqual((c.find("Crueldade"), c.find("Crueldade", True)), ((1323, 1.), (-447109, 1.)))
        for name, i, there in ("Promessa Empírea", 447105, 1331), ("Dança da Morte", 226333, 3079):
            with mock.patch.dict(self.svc.st.items, {i: {"name": name, "en": name}}), mock.patch.object(a, "names", lambda i=i, name=name: [(i, name, name)]), \
                    mock.patch.object(c, "_named", dict(c.named, **{str(there): [name, name, "", "prisma"]})), mock.patch.object(c, "book", {}):
                self.assertEqual((c.find(name)[0], c.find(name, True)[0]), (there, -i))

    def test_sem_tier_nao_tem_selo(self):
        """Trocar uma carta ou pegar ouro não depende do campeão, e carta nova demais ainda não tem conta. Nenhuma das duas ganha um selo de interrogação."""
        c = self.svc.cards
        odd = {"364": ["Substituir Aprimoramento", "Replace Augment", "", ""], "999": ["Carta Que Acabou de Sair", "Brand New", "", "ouro"]}
        with mock.patch.object(c, "_arena", dict(c.arena, **odd)), mock.patch.object(c, "book", {}):
            self.assertEqual((c.find("Substituir Aprimoramento", True), c.find("Superextensão"), c.find("Superextensão", True)), ((364, 1.), (2119, 1.), None))            # e a que só o Desordem tem nem entra na conta
            c.look([at("Espada do Divino", MID[0], 440), at("Carta Que Acabou de Sair", MID[1], 440), at("Crueldade", MID[2], 440)], [0, 0, W, H], 222, True)
            self.assertEqual([x["name"] for x in c.now()], ["Espada do Divino", "Crueldade"])
        c.clear()

    def test_o_selo_no_lugar_certo(self):
        """Medido na gravação de uma partida de verdade em 1920 por 1080: títulos em 432, cartas com o meio em 605, 959 e 1314, o alto em 181 e 321 de largura."""
        c, x = self.svc.cards, (605, 959, 1314)
        for zoom in (1, 4 / 3):
            c.look([at(n, k * zoom, 432 * zoom, H * zoom) for n, k in zip(("Espada do Divino", "Força do Vendaval", "Crueldade"), x)], [0, 0, W * zoom, H * zoom], 222, True)
            for got, k in zip(c.now(), x):
                self.assertTrue(abs(got["x"] - k * zoom) <= 2 * zoom and abs(got["y"] - 181 * zoom) <= 2 * zoom and abs(got["w"] - 321 * zoom) <= 3 * zoom, got)
                self.assertEqual(got["lift"], 20)                                                  # sobe para não tampar as estrelas do nível
            c.clear()
        two = [at("Espada do", x[0], 407), at("Divino", x[0], 432), at("Força do", x[1], 407), at("Vendaval", x[1], 432), at("Crueldade", x[2], 432)]      # nome em duas linhas cresce para cima
        self.assertEqual([k["y"] for k in c.read(two, W, H, True)], [432] * 3)
        self.assertEqual([k["x"] for k in c.read([at("Crueldade", x[2], 432)], W, H, True)], [1314])
        s = seal.Seals()
        (w, h, _, mx, my), (w2, h2, _, mx2, my2) = s.picture("S", "losango", 1080, 321, 1, 48, True), s.picture("S", "losango", 1080, 321, 1, 48, True, 20)
        self.assertEqual((w2, h2, mx2, my2), (w, h + 20, mx, my + 20))

    def test_no_desordem_item_nao_e_carta(self):
        c = self.svc.cards
        self.assertIsNone(c.find("Espada do Divino"))
        self.assertEqual(c.find("Espada do Divino", True), (-443060, 1.))

    def test_a_da_arena_ganha_da_xara_do_desordem(self):
        c, sheet = self.svc.cards, json.loads(arena.SHEET.read_text("utf-8"))["cards"]
        name = c.card(1134)["name"]                                                    # Saque sua Espada
        mine = next(int(i) for i, x in sheet.items() if x[1] == 1134)
        self.assertEqual((c.find(name)[0], c.find(name, True)[0]), (1134, mine))

    def test_abre_nos_modos_com_escolha(self):
        svc = SimpleNamespace(cfg={"hud_cards": "sempre"}, hud=SimpleNamespace(key=lambda p: 222), cards=SimpleNamespace(refresh=mock.Mock(), clear=lambda: None))
        e = eye.Eye(svc)
        feed = lambda mode, gold=500, dead=False: e.feed({"gameData": {"gameMode": mode}, "activePlayer": {"currentGold": gold}}, {"me": {"isDead": dead}, "s": {"t": 900}})
        for mode, looks in (("CHERRY", True), ("KIWI", True), ("KIWI_JADE", True), ("ARAM", False), ("CLASSIC", False)):
            e.last = 0
            feed(mode)
            self.assertEqual(e.last > 0, looks, mode)
        feed("CHERRY", 500)
        e.stir = time.time() - 60
        feed("CHERRY", 620)
        self.assertEqual((e.arena, e.hot), (True, False))                              # ouro pingando não é rodada nova
        feed("CHERRY", 2100)
        self.assertTrue(e.hot)                                                         # o ouro da rodada caiu: as escolhas vêm agora
        feed("KIWI", 100, True)
        self.assertEqual((e.arena, e.hot), (False, True))


class Partida(unittest.TestCase):
    """O app inteiro, da seleção ao fim da partida, com o cliente e o jogo de mentira."""
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"arena-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.s.cards.pull()
        self.s.client.arena = True

    def wait(self, fn, sec=20):
        end = time.time() + sec
        while time.time() < end and not fn():
            time.sleep(.02)
        return fn()

    def read(self, t=600, **now):
        g = demo.arena_packet(t)
        g["activePlayer"].update(now)
        self.s.on_read(g, live.sample(g))
        return g

    def test_da_selecao_ate_a_loja(self):
        sent, pages = [], len(self.s.client.pages)
        with mock.patch.object(self.s.client, "send_items", lambda title, champ, blocks, backup, where: sent.append((title, champ, where, dict(blocks)))):
            self.s.draft.step()
            now = self.s.draft.view()["draft"]
            self.assertEqual((now["arena"], now["champ"], now["sheet"]), (True, 0, None))       # ninguém escolhido ainda
            self.s.client.hover = 222
            self.s.draft.step()
            now = self.s.draft.view()["draft"]
            self.assertEqual((now["champ"], len(now["sheet"]["build"]["items"]), sent), (222, arena.SLOTS, []))         # só mostrou: a tela muda, a loja espera
            self.s.client.locked = 103
            self.s.draft.step()
            self.assertTrue(self.wait(lambda: sent))
            title, champ, where, blocks = sent[0]
            self.assertEqual((champ, where, title.endswith("na Arena"), "Sua build na Arena" in blocks), (103, 30, True, True))
            for _ in range(5):
                self.s.draft.step()
            time.sleep(.2)
            self.assertEqual((len(sent), len(self.s.client.pages)), (1, pages))               # uma vez basta, e as runas ficam em paz

    def test_bravura(self):
        """O cliente só conta quem caiu quando a partida carrega. Antes disso vai uma lista por tipo de campeão, e a build de verdade entra no lugar dela."""
        c, d = self.s.client, self.s.draft
        ours = lambda: [x for x in c.sets["itemSets"] if x["title"].startswith("Nome Banido")]
        c.hover = arena.BRAVE
        d.step()
        now = d.view()["draft"]
        self.assertEqual((now["champ"], now["brave"], now["sheet"], ours()), (0, 1, None, []))        # só mostrou
        c.locked = arena.BRAVE
        d.step()
        self.assertTrue(self.wait(ours))
        self.assertEqual([(x["title"], x["associatedChampions"], x["associatedMaps"]) for x in ours()], [("Nome Banido: Bravura", [], [30])])
        self.assertTrue(self.wait(lambda: d.view()["sent"]))
        self.assertEqual((d.view()["draft"]["brave"], d.view()["draft"]["champ"], d.view()["sent"]["champ"]), (2, 0, arena.BRAVE))
        c.stage = "GameStart"
        self.assertLess(d.step(), .5)                                                                  # ainda não contou: olha de novo já
        v = d.view()
        self.assertEqual((v["draft"], v["waits"]["champ"], v["waits"]["brave"]), (None, 0, 2))
        c.stage, c.fell = "InProgress", 103
        d.step()
        self.assertTrue(self.wait(lambda: ours()[0]["associatedChampions"] == [103]))
        self.assertEqual(([x["title"] for x in ours()], ours()[0]["associatedMaps"]), (["Nome Banido: Ahri na Arena"], [30]))                       # uma só, no lugar da outra
        self.assertTrue(any(x["title"] == "meu conjunto" for x in c.sets["itemSets"]))
        v = d.view()
        self.assertEqual((v["waits"]["champ"], len(v["waits"]["sheet"]["build"]["items"]), v["sent"]["champ"]), (103, arena.SLOTS, 103))
        with mock.patch.object(c, "send_items") as again:
            for _ in range(4):
                d.step()
            time.sleep(.2)
            self.assertFalse(again.called)
            c.fell = 222                                                                               # o cliente tinha contado errado, e se corrigiu
            d.step()
            self.assertTrue(self.wait(lambda: again.called))
            self.assertEqual(again.call_args.args[1], 222)
        c.stage = "Lobby"
        d.step()
        self.assertIsNone(d.view()["waits"])

    def test_bravura_que_so_o_jogo_conta(self):
        """Se o cliente não disser quem caiu, vale o que a partida mostra quando abre."""
        c, d = self.s.client, self.s.draft
        c.locked = arena.BRAVE
        d.step()
        c.stage = "InProgress"
        d.step()
        self.assertEqual(d.view()["waits"]["champ"], 0)
        self.read(20)
        d.step()
        me = self.s.hud.mine()
        self.assertTrue(me > 0)
        self.assertTrue(self.wait(lambda: (d.view()["sent"] or {}).get("champ") == me))

    def test_quem_e_voce_no_carregamento(self):
        c = self.s.client
        ask = lambda **g: mock.patch.object(c, "get", lambda p: {"gameData": g} if "gameflow" in p else demo.FakeClient.get(c, p))
        for rows, want in ((dict(playerChampionSelections=[{"puuid": "x", "championId": 5}, {"puuid": "eu", "championId": 51}]), 51), (dict(playerChampionSelections=[{"puuid": "eu", "championId": -3}], teamTwo=[{"summonerId": 77, "championId": 22}]), 22),
                           (dict(teamOne=[{"championId": 9}]), 0), (dict(playerChampionSelections=None, teamOne=[None, {"puuid": "eu", "championId": 0}]), 0), ({}, 0)):
            with ask(**rows):
                self.assertEqual(c.drawn(), want, rows)
        with mock.patch.object(c, "get", side_effect=draft.ClientError("não")):
            self.assertEqual(c.drawn(), 0)

    def test_bravura_do_colega_nao_vira_campeao(self):
        s = self.s.client.session()
        s["myTeam"][0]["championId"], s["myTeam"][2]["championPickIntent"] = -3, -3
        r = draft.read(s)
        self.assertEqual((r["allies"], r["firm"], r["taken"], r["brave"]), ([], [], [], False))
        s["myTeam"][1].update(championId=-3, championPickIntent=103)                                   # tinha mostrado a Ahri, e na hora foi de Bravura
        r = draft.read(s)
        self.assertEqual((r["hover"], r["locked"], r["brave"]), (0, 0, 1))
        s["myTeam"][1].update(championId=0)
        self.assertEqual((draft.read(s)["hover"], draft.read(s)["brave"]), (103, False))

    def test_conjunto_so_aparece_no_mapa_da_arena(self):
        self.s.client.locked = 222
        self.s.draft.step()
        self.assertTrue(self.wait(lambda: len(self.s.client.sets["itemSets"]) > 1))
        mine = self.s.client.sets["itemSets"]
        self.assertEqual([x["associatedMaps"] for x in mine if x["title"].startswith("Nome Banido")], [[30]])
        self.assertTrue(any(x["title"] == "meu conjunto" for x in mine))                      # o que já era seu continua lá

    def test_paineis(self):
        self.read()
        self.assertTrue(self.wait(lambda: (self.s.game.info or {}).get("arena")))
        self.read(602)
        v = panels.view(self.s, False)
        self.assertEqual([v[k] for k in ("gold", "farm", "objs", "foes", "dmg", "tilt")], [None] * 6)          # são vários times: nada de placar entre dois
        self.assertTrue(v["chaos"] and v["playing"])
        self.assertGreater(v["plan"]["item"]["list"][0]["id"], 100_000)
        self.assertEqual(len(v["kit"]["items"]), arena.SLOTS)
        self.assertTrue(self.s.game.info["arena"]["prisma"] and self.s.hud.view()["arena"])
        self.assertEqual(self.s.hud.view()["foes"], [])

    def test_desordem_raiz_tambem_abre(self):
        g = demo.live_packet(600, True)
        g["gameData"]["gameMode"] = cards.ROOTS
        self.s.on_read(g, live.sample(g))
        self.assertTrue(panels.view(self.s, False)["chaos"])
        self.assertTrue(self.wait(lambda: (self.s.game.info or {}).get("aram")))

    def test_figurante_da_arena(self):
        """Os campeões que só fazem figuração entram na lista de jogadores, e no lugar dos itens e do placar deles o jogo manda um erro. O formato é o de uma partida de verdade."""
        g, gone = demo.arena_packet(600), {"error": "Unable to find player"}
        n = len(g["allPlayers"])
        g["allPlayers"] = [{"championName": "Thresh", "rawChampionName": "game_character_displayname_Thresh", "isBot": True, "isDead": False, "level": 11, "position": "", "summonerName": "Thresh Bot",
                            "riotIdGameName": "Thresh Bot", "team": "CHAOS", "respawnTimer": 0.0, "items": gone, "scores": gone, "summonerSpells": gone}] * 5 + g["allPlayers"]
        g["events"]["Events"].append({"EventID": 1, "EventName": "ChampionKill", "EventTime": 1090.3, "KillerName": "a", "VictimName": "b", "Assisters": []})          # sobra da partida anterior
        seen = []
        rec = live.Recorder(self.s.db, lambda: None, on_read=lambda g, x: (seen.append(g), self.s.on_read(g, x)))
        rec.feed(g)
        self.assertEqual((len(seen[0]["allPlayers"]), [e["EventName"] for e in seen[0]["events"]["Events"]], rec.other), (n, ["GameStart"], "CHERRY"))
        self.assertTrue(self.wait(lambda: (self.s.game.info or {}).get("arena")))
        self.assertTrue(panels.view(self.s, False)["playing"])
        odd = live.clean({"gameData": {"gameTime": 5}, "allPlayers": [{"championName": "Ahri", "items": None, "scores": {"kills": 1}, "summonerSpells": gone}], "events": None, "activePlayer": None})
        self.assertEqual((odd["allPlayers"][0], odd["events"], odd["activePlayer"]), ({"championName": "Ahri", "items": [], "scores": {"kills": 1}, "summonerSpells": {}}, {"Events": []}, {}))

    def turn(self, t, champ="Viego", items=(3153, 6672), who="Demo", name=None, packet=demo.arena_packet):
        """Uma leitura com `who` aparecendo como `champ`, com os itens dele. `name`: o nome que o jogo mostra."""
        g = packet(t)
        p = next(p for p in g["allPlayers"] if p["riotIdGameName"] == who)
        p.update(championName=champ, rawChampionName=f"game_character_displayname_{champ}", skinName=f"skin de {champ}", items=[{"itemID": i, "count": 1} for i in items])
        if name:
            p.update(riotIdGameName=name, summonerName=name, riotId=name)
        if who == "Demo":
            g["activePlayer"]["abilities"] = {k: {"abilityLevel": n} for k, n in zip("QWER", (5, 3, 1, 1) if champ == "Viego" else (1, 1, 1, 1))}
        return g

    def test_viego_possuindo_alguem_segue_sendo_o_viego(self):
        """Foi assim numa partida de verdade: aos 420 segundos ele possuiu um Kennen, e por oito segundos o jogo disse que o jogador era o Kennen. O app achou que era outra partida."""
        film, seen, born = self.s.film, [], []

        def begin(started, champ, t=0, who=None, mode="CLASSIC"):
            born.append(champ)
            film.now = {"started": started, "champ": champ, "who": who, "mode": mode, "parts": [], "marks": []}

        def read(g, x):
            self.s.on_read(g, x)
            seen.append((x["me"]["championName"], x["me"]["skinName"], [i["itemID"] for i in x["me"]["items"]], g["activePlayer"]["abilities"]["Q"]["abilityLevel"], self.s.hud.data["champ"], self.s.game.key, self.s.scout.key[1]))
        rec = live.Recorder(self.s.db, lambda: None, on_read=read)
        with mock.patch.object(film, "begin", begin), mock.patch.object(film, "save"), mock.patch.object(type(film), "able", True), mock.patch.object(self.s.game, "start") as start:
            for t in (416, 418, 420):
                rec.feed(self.turn(t))
            for t in (422, 424, 426, 428):
                rec.feed(self.turn(t, "Kennen", (3157,)))
            rec.feed(self.turn(430))
            film.now = None
        self.assertEqual({repr(x) for x in seen}, {repr(seen[0])})                             # nada mudou, da primeira leitura à última
        self.assertEqual((seen[0][:5], born, start.call_count), (("Viego", "skin de Viego", [3153, 6672], 5, 234), ["viego"], 1))

    def test_viego_do_outro_time_e_de_nome_escondido(self):
        got = lambda rec, g: next(p["championName"] for p in rec.steady(live.clean(g))["allPlayers"] if "skinName" in p)
        for name in (None, "Viego"):                                                             # quem esconde o nome aparece com o do campeão
            rec = live.Recorder(self.s.db, lambda: None)
            self.assertEqual(got(rec, self.turn(600, who="Fulano10", name=name)), "Viego")
            for shown in {name, name and "Kennen"}:                                              # e não se sabe se o nome escondido acompanha a posse
                self.assertEqual(got(rec, self.turn(604, "Kennen", who="Fulano10", name=shown)), "Viego")

    def test_quem_mudou_de_campeao_de_verdade(self):
        """Outra partida, com outro campeão, vale na hora. No meio da mesma, só depois de três minutos."""
        rec, who = live.Recorder(self.s.db, lambda: None), lambda g: live.mine(rec.steady(live.clean(g)))["championName"]
        self.assertEqual([who(self.turn(t, c)) for t, c in ((900, "Viego"), (5, "Kennen"), (7, "Ahri"), (120, "Ahri"), (190, "Ahri"), (192, "Ahri"))], ["Viego", "Kennen", "Kennen", "Kennen", "Ahri", "Ahri"])
        self.assertEqual([who(self.turn(t, c)) for t, c in ((0, ""), (2, "Ahri"))], ["", "Ahri"])       # carregando: quem ainda veio sem campeão não fica preso no vazio
        stop = SimpleNamespace(n=0)

        def wait(_):
            stop.n += 1
            return stop.n > 6
        with mock.patch.object(live, "call", side_effect=OSError("acabou")):                     # o jogo fechou
            rec.run(SimpleNamespace(wait=wait))
        self.assertEqual(who(self.turn(400, "Kennen")), "Kennen")

    def test_posse_no_rift_nao_encerra_a_analise(self):
        ended = []
        rec = live.Recorder(self.s.db, lambda: ended.append(1))
        for t, c in ((900, "Viego"), (902, "Viego"), (904, "Kennen"), (908, "Kennen"), (912, "Viego")):
            rec.feed(self.turn(t, c, packet=demo.live_packet))
        self.assertEqual((ended, rec.session["champ"], [x["t"] for x in rec.session["samples"]]), ([], "viego", [900, 902, 904, 908, 912]))

    def test_uma_leitura_estranha_nao_derruba_o_resto(self):
        """Um painel que se perde não leva junto os outros nem a gravação, e quem lê a partida continua lendo."""
        got, stop, packs = [], threading.Event(), iter([1, 2, 3])

        def read(g, x):
            got.append(x["s"]["t"])
            if len(got) == 1:
                raise AttributeError("'str' object has no attribute 'get'")
            stop.set()
        rec = live.Recorder(self.s.db, lambda: None, idle=.01, step=.01, on_read=read)
        with mock.patch.object(live, "call", side_effect=lambda *a, **k: demo.arena_packet(600 + next(packs))), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rec.run(stop)
        self.assertEqual(got, [601, 602])
        g = demo.arena_packet(600)
        out = io.StringIO()
        with mock.patch.object(self.s.hud, "feed", side_effect=AttributeError("x")), mock.patch.object(self.s.film, "feed") as film, redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.s.on_read(g, live.sample(g))
            self.s.on_read(g, live.sample(g))
        self.assertEqual((film.call_count, out.getvalue().count("Hud")), (2, 1))              # o aviso vai para o fita.log uma vez só

    def test_partida_da_arena_nao_vai_para_o_coach(self):
        ended = []
        rec = live.Recorder(self.s.db, lambda: ended.append(1), on_read=self.s.on_read)
        rec.feed(demo.arena_packet(600))
        self.assertEqual((rec.other, rec.session), ("CHERRY", None))
        self.assertIsNone(self.s.db.one("SELECT 1 FROM live"))

    def test_carta_no_placar(self):
        mine = next(int(i) for i, x in self.s.arena.cards.items() if x[0] == 1134)
        got = self.s.cards.hand(222, [mine], False, True)
        self.assertEqual((got[0]["name"], bool(got[0]["tier"])), ("Saque sua Espada", True))
        self.assertIsNone(self.s.cards.hand(222, [mine], False)[0]["tier"])                   # fora da Arena, sem letra


class PelaTela(unittest.TestCase):
    setUpClass, call = old.Servidor.__dict__["setUpClass"], old.Servidor.call

    def setUp(self):
        self.app.svc.st.refresh()
        self.app.svc.cards.get = demo.fake_cards
        self.app.svc.cards.pull()

    def test_aba(self):
        for path, champ, groups in (("/api/arena?champ=222", 222, 3), ("/api/arena", None, None), ("/api/arena?champ=x", None, None)):
            code, raw = self.call(path)
            v = json.loads(raw)
            self.assertEqual(code, 200, path)
            if groups:
                self.assertEqual((len(v["groups"]), v["champ"]), (groups, champ))

    def test_mandar_de_novo(self):
        sent = []
        with mock.patch.object(self.app.svc.client, "send_items", lambda *a: sent.append(a)):
            code, raw = self.call("/api/send", {"champ": 222, "role": "ARENA", "items": True}, **{"X-Fita": "1"})
        self.assertEqual((code, len(sent)), (200, 1), raw[:200])
        self.assertEqual((sent[0][1], sent[0][4]), (222, 30))


if __name__ == "__main__":
    unittest.main()
