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

from fita import arena, cards, config, demo, eye, live, panels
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
        self.assertGreater(len(self.s["cards"]), 200)
        self.assertTrue(all(len(x) == 3 for x in self.s["prismatic"].values()))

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
