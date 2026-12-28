"""O que se encaixa na tela do jogo: as medidas da barra, do placar e do carregamento, quem é quem nas cartas, o Raio-X em cima delas, o Seu ritmo e a Cura deles.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import config, demo, eye, live, pace, panels, spots, xray
from fita.config import Config
from fita.db import DB
from fita.extract import ROLES
from fita.service import Service

n_ = iter(range(1, 10 ** 6))
# os nomes nas cartas de uma partida de verdade em 1920 por 1080, com o meio de cada um. As skins vêm em português
CARDS = (("Teemo", "Teemo Florescer Espiritual"), ("Amumu", "Amumu Faraó"), ("Yone", "Yone Velho Oeste"), ("Jinx", "Jinx Duende Ambiciosa"), ("Karma", "Karma"),
         ("Volibear", "Volibear"), ("Warwick", "Warwick Cinzento"), ("Yasuo", "Yasuo Emissário da Escuridão"), ("Caitlyn", "Caitlyn Defensora de Arcane"), ("Yuumi", "Yuumi"))
AT = [(363 + 296 * (n % 5), 419 if n < 5 else 942) for n in range(10)]


def people(ours=range(5), roles=True):
    return [{"names": [skin, name], "ours": n in ours, "role": ROLES[n % 5] if roles else "NONE"} for n, (name, skin) in enumerate(CARDS)]


def read(*skip, wrong=(), h=1080):
    """As linhas que o leitor devolve: os nomes dos campeões e, junto, os dos jogadores e os títulos, que não interessam."""
    k, out = h / 1080, []
    for n, (x, y) in enumerate(AT):
        text = dict(wrong).get(n, CARDS[n][1])
        out += [] if n in skip else [[text, (x - 60) * k, (x + 60) * k, y * k]]
        out += [[f"Jogador {n}", (x - 40) * k, (x + 40) * k, (y + 79) * k], ["Sobrevivente", (x - 40) * k, (x + 40) * k, (y + 96) * k]]
    return out


class Medidas(unittest.TestCase):
    """Os números da direita foram medidos em quadros de uma partida de verdade, em 1920 por 1080, com a Escala da interface em zero."""
    def near(self, got, want, slack=2.5):
        self.assertTrue(all(abs(a - b) <= slack for a, b in zip(got, want)), (got, want))

    def test_botoes_de_subir_habilidade(self):
        for key, x in zip("QWER", (827, 871, 915, 959)):
            a, b, w, h = spots.raise_button(1920, 1080, key)
            self.near((a + w / 2, b + h / 2, w, h), (x, 975, 34, 33))

    def test_escala_da_interface(self):
        a, b, w, _ = spots.raise_button(1920, 1080, "Q", 1.)
        self.near((w, a + w / 2, b), (52.2, 960 - .9 * 224, 1080 - .9 * 205))                              # na escala cheia, a barra tem o tamanho do projeto
        self.assertEqual(spots.raise_button(1920, 1080, "R", 7), spots.raise_button(1920, 1080, "R", 1))

    def test_mochila_placar_e_cartas(self):
        self.near(spots.bag(1920, 1080), (1070, 1203, 983), 9)
        cx, first, step, _ = spots.board(1920, 1080)
        self.near([cx, *(first + n * step for n in range(5))], [960, 349, 425, 501, 577, 653])
        top, low = spots.cards(1920, 1080)
        self.near([c[0] for c in top] + [top[0][1], low[0][1], top[0][2], top[0][3]], [237, 533, 829, 1125, 1421, 69, 592, 252, 460])
        self.near(spots.names(1920, 1080).rows, (419, 942))

    def test_outras_telas(self):
        for w, h in ((2560, 1440), (1280, 720), (3440, 1440), (1920, 1200)):
            k = h / 1080
            cx, first, step, _ = spots.board(w, h)
            self.assertAlmostEqual((first - h / 2) / k, (349.2 - 540), delta=1)
            self.assertEqual((cx, round(step / k)), (w / 2, 76))
            row = spots.cards(w, h)[0]
            self.assertAlmostEqual(row[2][0] + row[2][2] / 2, w / 2, delta=6 * k)                            # a carta do meio fica no meio, em tela larga também


class QuemEQuem(unittest.TestCase):
    ALL = {(n // 5, n % 5): n for n in range(10)}

    def seat(self, lines, who=None, w=1920, h=1080):
        return xray.seat(lines, who or people(), w, h)

    def test_le_os_dez(self):
        self.assertEqual(self.seat(read()), self.ALL)
        self.assertEqual(self.seat(read(h=1440), w=2560, h=1440), self.ALL)

    def test_o_time_de_baixo_pode_ser_o_seu(self):
        who = people(range(5, 10))
        self.assertEqual(self.seat(read(), who), self.ALL)
        self.assertTrue(who[self.seat(read(), who)[1, 1]]["ours"])

    def test_leitura_com_falhas(self):
        self.assertEqual(self.seat(read(0, 3, 7)), self.ALL)                                               # com rota, a ordem é do topo ao suporte, e o resto se completa
        self.assertEqual(self.seat(read(wrong={0: "Teerno Florescer Espirilual", 8: "Caitlvn Defensora de Arcane", 4: "Karrna"})), self.ALL)

    def test_sem_rota_so_vale_o_que_leu(self):
        who = people(roles=False)
        self.assertEqual(self.seat(read(0), who), self.ALL)                                                # faltou um só: só sobra uma pessoa e um lugar
        got = self.seat(read(0, 3), who)
        self.assertEqual(set(self.ALL) - set(got), {(0, 0), (0, 3)})

    def test_ordem_que_nao_e_a_das_rotas(self):
        """Se o que foi lido desmente a ordem das rotas, ninguém é encaixado por ela."""
        lines = read(2, 3, wrong={0: CARDS[1][1], 1: CARDS[0][1]})
        self.assertEqual({c: n for c, n in self.seat(lines).items() if c[0] == 0}, {(0, 0): 1, (0, 1): 0, (0, 4): 4})

    def test_na_duvida_nao_poe_nada(self):
        self.assertEqual(self.seat([]), {})
        self.assertEqual(self.seat(read(*range(1, 10))), {})                                               # uma carta só não diz de que time é a fileira
        self.assertEqual(self.seat(read(wrong={1: CARDS[6][1], 6: CARDS[1][1]})), {})                      # gente dos dois times na mesma fileira
        self.assertEqual(self.seat([["Amumu", 600, 700, 700]]), {})                                        # texto solto no meio da tela


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, queues=[420, 440], weights=dict(config.DEFAULTS["weights"]), **{k: v for k, v in config.DEFAULTS.items() if k.startswith("hud_")}, scout=True)
        self.c = demo.FakeClient()
        self.s = Service(c, DB(Path(old.TMP) / f"tela-{next(n_)}.db"), self.c, demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.db = self.s.db
        self.db.set("owner", "eu")

    def wait(self, ok, secs=12):
        end = time.time() + secs
        while time.time() < end and not ok():
            time.sleep(.02)
        return ok()

    def feed(self, t=0, change=None, mode=None):
        g = demo.live_packet(t)
        g["gameData"]["gameTime"] = float(t)
        if mode:
            g["gameData"].update(gameMode=mode[0], mapNumber=mode[1])
        if change:
            change(g)
        self.s.on_read(g, live.sample(live.clean(g)))
        return g

    def lines(self, g, flip=False):
        """Os nomes dos dez onde o jogo escreve, na janela em (100, 50)."""
        ours = sorted(g["allPlayers"], key=lambda p: ((p["team"] != "ORDER") != flip, ROLES.index(p["position"])))
        return [[p["championName"], x + 100 - 50, x + 100 + 50, y + 50] for p, (x, y) in zip(ours, AT)]


class Carregamento(Base):
    def test_o_raio_x_vai_para_a_carta_de_cada_um(self):
        g = self.feed()
        self.assertTrue(self.s.xray.due())
        self.assertEqual((self.s.eye.what, self.s.hud.view()["load"], self.s.hud.view()["t"]), ("carga", True, 0.))
        self.assertIsNone(panels.view(self.s)["xray"])                                                     # ninguém leu a tela ainda: nada é escrito em carta nenhuma
        back = self.s.eye.hear({"lines": self.lines(g), "box": [100, 50, 1920, 1080], "what": "carga"})
        self.assertEqual((back["look"], self.s.xray.due()), ("nada", False))
        self.assertTrue(self.wait(lambda: self.s.scout.state == "pronto"))
        v = panels.view(self.s)
        cards = v["xray"]["cards"]
        self.assertEqual((len(cards), [c["me"] for c in cards].count(True), [c["foe"] for c in cards].count(True), v["load"], v["playing"]), (10, 1, 1, True, True))
        me, foe = next(c for c in cards if c["me"]), next(c for c in cards if c["foe"])
        self.assertEqual((me["col"], me["row"] != foe["row"]), (foe["col"], True))                          # o rival é quem está na mesma rota, na outra fileira
        self.assertTrue(all(c["mix"] and sum(c["mix"]) == 100 and c["on"][0] <= c["on"][1] <= c["n"] for c in cards))
        self.assertTrue(any(c["rank"] and c["n"] for c in cards))
        json.dumps(v)

    def test_quem_esconde_o_nome_fica_de_fora(self):
        def hide(g):
            p = next(p for p in g["allPlayers"] if p["team"] != "ORDER")
            p.update(riotIdGameName=p["championName"], summonerName=p["championName"], riotId=p["championName"])
            self.who = p["championName"]
        g = self.feed(0, hide)
        self.s.eye.hear({"lines": self.lines(g), "box": [100, 50, 1920, 1080], "what": "carga"})
        self.assertTrue(self.wait(lambda: self.s.scout.state == "pronto"))
        c = next(c for c in panels.view(self.s)["xray"]["cards"] if c["champ"] == self.who)
        self.assertEqual((c["hidden"], c["rank"], c["n"], c["on"], c["tag"]), (True, None, 0, [0, 0], None))

    def test_some_quando_o_jogo_comeca(self):
        g = self.feed()
        self.s.eye.hear({"lines": self.lines(g), "box": [100, 50, 1920, 1080], "what": "carga"})
        self.assertTrue(panels.view(self.s)["xray"])
        self.feed(3)
        v = panels.view(self.s)
        self.assertEqual((v["xray"], v["load"], self.s.xray.due(), self.s.eye.what), (None, False, False, "nada"))

    def test_onde_nao_vale(self):
        self.feed(0, mode=("CHERRY", 30))
        self.assertFalse(self.s.xray.due())
        self.feed(0, lambda g: g["allPlayers"].pop())                                                      # menos de dez: treino, ou alguém que ainda não entrou
        self.assertFalse(self.s.xray.due())
        for k in ("hud_xray", "scout"):
            self.s.cfg.values[k] = "nao" if k == "hud_xray" else False
            self.feed()
            self.assertFalse(self.s.xray.due(), k)
            self.s.cfg.values[k] = "sempre" if k == "hud_xray" else True

    def test_leitura_pior_nao_apaga_a_melhor(self):
        g = self.feed()
        box = [100, 50, 1920, 1080]
        self.s.eye.hear({"lines": self.lines(g), "box": box, "what": "carga"})
        self.s.eye.hear({"lines": [], "box": box, "what": "carga"})
        self.assertEqual(len(self.s.xray.seats), 10)

    def test_o_olho_troca_do_carregamento_para_as_cartas(self):
        """No ARAM: Desordem, o mesmo processo lê os nomes enquanto carrega e as cartas depois."""
        asked = []
        reader = SimpleNamespace(most=4000, read=lambda px, w, h: asked.append((w, h)) or [])
        answers = iter([{"look": "carga"}, {"look": "nada"}, {"look": "nada"}, {"look": "cartas"}, {"look": "cartas"}])
        stop = SimpleNamespace(n=0, is_set=lambda: False, wait=lambda s: None)
        said = []

        def say(url, body):
            said.append(body["what"])
            try:
                return next(answers)
            except StopIteration:
                stop.is_set = lambda: True
                return {"look": "nada"}
        eye.watch("x", stop, lambda: reader, lambda: [0, 0, 1920, 1080], lambda x, y, w, h, z: (b"", w, h), say)
        self.assertEqual(said, ["nada", "carga", "nada", "nada", "cartas", "cartas"])
        self.assertEqual(len(asked), 3)
        x, y, w, h, zoom = eye.band(1920, 1080, 4000, "carga")
        at = spots.names(1920, 1080)
        self.assertTrue(x < 238 and x + w > 1674 and y < at.rows[0] - at.slack and y + h > at.rows[1] + at.slack and w * zoom <= 4000)


class Encaixe(Base):
    def test_o_que_cada_peca_recebe(self):
        self.feed(900)
        self.assertTrue(self.wait(lambda: self.s.hud.build))
        self.feed(902)
        v = panels.view(self.s)
        self.assertTrue(0 <= v["goal"]["share"] <= 1 and v["goal"]["name"])
        rows = {r["role"]: r["d"] for r in self.s.hud.view()["rows"]}
        self.assertEqual((v["board"]["rows"], v["board"]["team"]), ([rows[r] for r in ROLES], v["gold"]["team"]))
        self.assertEqual({k: v["opts"][k] for k in config.DOCKS}, dict.fromkeys(config.DOCKS, "sempre"))

    def test_o_placar_segue_a_rota_do_jogo_e_nao_a_troca_feita_a_mao(self):
        self.feed(900)
        want = panels.view(self.s)["board"]["rows"]
        g = demo.live_packet(900)
        top, mid = (next(p for p in g["allPlayers"] if p["team"] == "CHAOS" and p["position"] == r) for r in ("TOP", "MIDDLE"))
        self.s.seats.fix["theirs"] = {self.s.hud.key(top): "MIDDLE", self.s.hud.key(mid): "TOP"}
        self.feed(900)
        self.assertEqual(panels.view(self.s)["board"]["rows"], want)

    def test_do_lado_vermelho_o_sinal_continua_sendo_o_seu(self):
        self.feed(900)
        a = panels.view(self.s)["board"]

        def swap(g):
            for p in g["allPlayers"]:
                p["team"] = "CHAOS" if p["team"] == "ORDER" else "ORDER"
        self.feed(900, swap)
        b = panels.view(self.s)["board"]
        self.assertEqual((a["rows"], a["blue"], b["blue"]), (b["rows"], True, False))

    def test_ponto_sobrando(self):
        self.assertEqual([panels.up(x) for x in (None, {"key": "E", "free": False}, {"key": "E", "free": True})], [None, None, "E"])
        self.assertIsNone(panels.goal(None))
        self.assertEqual(panels.goal({"list": [{"name": "Gume", "miss": 0, "cost": 3400}]}), {"name": "Gume", "miss": 0, "share": 1})

    def test_ajustes_de_versao_antiga(self):
        """A próxima habilidade, o próximo item e o ouro por rota foram para a tela do jogo. Quem deixou os painéis como vieram ganha a troca, e quem mexeu fica com a escolha dele."""
        new = Config.renew({"ver": 4, "hud_plan": "sempre", "hud_rows": "tab"})
        self.assertEqual((new["hud_plan"], new["hud_rows"], new["ver"]), ("tab", "nao", 5))
        mine = Config.renew({"ver": 4, "hud_plan": "nao", "hud_rows": "sempre"})
        self.assertEqual((mine["hud_plan"], mine["hud_rows"]), ("nao", "sempre"))
        again = Config.renew({"ver": 5, "hud_plan": "sempre", "hud_rows": "tab"})
        self.assertEqual((again["hud_plan"], again["hud_rows"]), ("sempre", "tab"))
        self.assertEqual((config.usual("rows"), config.usual("gold")), ("tab", "auto"))                    # põe de volta pelo menu, mesmo sem nunca ter ligado
        with self.assertRaises(ValueError):
            self.s.cfg.update({"hud_up": "tab"})

    def test_escala_da_interface_do_jogo(self):
        f = Path(old.TMP) / "game.cfg"
        f.write_text("[HUD]\nMinimapScale=2.3100\nFlipMiniMap=0\nGlobalScale=0.4500\n[General]\nX=1\n")
        with mock.patch.object(self.s.clips, "config", return_value=f):
            self.s.radar.read()
        self.assertEqual((self.s.radar.hud, self.s.radar.scale, self.s.radar.flip), (.45, 2.31, False))
        f.write_text("[HUD]\nMinimapScale=1\nFlipMiniMap=0\n")
        with mock.patch.object(self.s.clips, "config", return_value=f):
            self.s.radar.read()
        self.assertEqual(self.s.radar.hud, 0)


class Ritmo(Base):
    def row(self, n, role="JUNGLE", me=False, long=30, **q):
        mid = f"BR1_{n}"
        if long:
            self.db.run("INSERT OR REPLACE INTO mine(match_id, ts, duration) VALUES(?,?,?)", mid, n, long * 60)
        return {"match_id": mid, "role": role, "me": me, "data": {"q": {"1_cs": 5., "1_gpm": 300., "2_cs": 7., "2_gpm": 400., **q}, "m": {"kp": .5, "vspm": .02 * long}}}

    def test_a_media_nesta_altura_da_partida(self):
        rows = [self.row(n, long=20 + n % 21) for n in range(70)] + [self.row(200 + n, me=True, **{"1_cs": 99.}) for n in range(5)]
        n = self.s.pace.learn(rows, "JUNGLE")
        self.assertEqual((n["n"], n["cs"], n["kp"]), (70, [5., 7., 7., 7., 7.], 50.))                       # você não entra na média, e pedaço que ninguém jogou segue o ritmo do anterior
        self.assertAlmostEqual(pace.Pace.by_now(n["cs"], 10), 5 * 7 + 7 * 3)
        a, grow = n["vis"]
        self.assertAlmostEqual(grow, 2, places=2)                                                           # aqui a visão por minuto dobra com o dobro do tempo
        self.assertAlmostEqual(a * 10 ** (grow - 1), .2, places=2)
        with mock.patch.object(self.s.pace, "norm", return_value=n):
            v = self.s.pace.view("JUNGLE", 600, 56, 3500, {"kills": 2, "assists": 3, "wardScore": 4.}, 8)
        self.assertEqual(v, [["Farm por minuto", 5.6, 5.6, 1, False], ["Ouro por minuto", 350, 330, 0, False], ["Participação", 62, 50, 0, True], ["Visão por minuto", .4, .2, 1, False]])

    def test_sem_partida_que_chegue_mostra_so_o_seu(self):
        self.assertIsNone(self.s.pace.learn([self.row(n) for n in range(5)], "JUNGLE"))
        with mock.patch.object(self.s.pace, "norm", return_value=None):
            v = self.s.pace.view("UTILITY", 600, 12, 2400, {"kills": 0, "assists": 1, "wardScore": 9.}, 2)
        self.assertEqual(v, [["Ouro por minuto", 240, None, 0, False], ["Visão por minuto", .9, None, 1, False]])          # suporte não tem meta de farm, e com dois abates a participação não diz nada
        self.assertIsNone(self.s.pace.view("JUNGLE", 100, 10, 500, {}, 0))

    def test_ouro_que_entrou(self):
        h, price = self.s.hud, lambda i: self.s.st.items[i]["gold"]["total"]
        sword, big = next(i for i in self.s.st.items if 100 < price(i) <= 450), next(i for i in self.s.st.items if price(i) > 2500)
        h.purse = None
        self.assertEqual(h.earned([], 500), 0)
        self.assertEqual(h.earned([{"itemID": sword, "count": 1}], 500 - price(sword)), 0)                  # comprar não é ganhar
        self.assertEqual(h.earned([{"itemID": sword, "count": 1}], 600 - price(sword)), 100)
        have = 600 - price(sword)
        self.assertEqual(h.earned([{"itemID": sword, "count": 2}], have - price(sword) + 40), 140)          # ganhou 40 no mesmo instante da compra
        now = have - price(sword) + 40
        self.assertEqual(h.earned([{"itemID": sword, "count": 1}], now + round(.7 * price(sword))), 140)    # nem vender
        h.purse = None
        self.assertEqual(h.earned([{"itemID": big, "count": 1}], 200), price(big) + 200 - 500)              # o app abriu no meio da partida

    def test_no_jogo(self):
        self.feed(900)
        v = panels.view(self.s)["pace"]
        self.assertTrue(v and {r[0] for r in v} <= {"Farm por minuto", "Ouro por minuto", "Participação", "Visão por minuto"}, v)
        self.feed(900, mode=("ARAM", 12))
        self.assertIsNone(panels.view(self.s)["pace"])


class CuraDeles(Base):
    def test_quem_se_cura_e_quem_corta(self):
        st, vamp, cut = self.s.st, next(i for i in self.s.st.items if self.s.st.stat(i, "vamp") >= 8), next(i for i in self.s.st.items if self.s.st.does(i, "cura"))
        by = st.by_id
        p = lambda c, *items: {"championName": c, "rawChampionName": f"game_character_displayname_{c}", "items": [{"itemID": i, "count": 1} for i in items]}
        heals, plain_ = [c for c in ("Soraka", "Warwick", "Aatrox", "Vladimir", "Swain", "Sylas") if c.lower() in by], [c for c in ("Ahri", "Jinx", "Garen", "Zed", "Ashe", "Thresh") if c.lower() in by]
        self.assertTrue(heals and len(plain_) > 2)
        h = self.s.hud.healing([p(plain_[0]), p(plain_[1])], [p(heals[0]), p(plain_[2], vamp)])
        self.assertEqual([st.champs[r["champ"]]["id"] for r in h["rows"]], [heals[0], plain_[2]])
        v = panels.heal(h, st.champ_name)
        self.assertEqual((v["cut"], v["ok"], v["rows"][1]["items"]), ("Ninguém do seu time tem corta-cura.", False, [vamp]))
        self.assertIn("de roubo de vida", v["rows"][1]["text"])
        one = panels.heal(self.s.hud.healing([p(plain_[0], cut)], [p(heals[0])]), st.champ_name)
        self.assertEqual((one["cut"], one["ok"]), (f"{st.champ_name(by[plain_[0].lower()])} já tem corta-cura.", True))
        two = panels.heal(self.s.hud.healing([p(plain_[0], cut), p(plain_[1], cut)], [p(heals[0])]), st.champ_name)
        self.assertIn(" e ", two["cut"])
        self.assertIn("já têm corta-cura.", two["cut"])
        self.assertIsNone(self.s.hud.healing([p(plain_[0])], [p(plain_[1]), p(plain_[2])]))



class NaTela(unittest.TestCase):
    """Que peça aparece, e em que lugar da tela. Não abre janela nenhuma."""
    def setUp(self):
        try:
            from fita import overlay
        except ImportError:
            self.skipTest("sem tkinter")
        o = self.o = overlay.Overlay.__new__(overlay.Overlay)
        o.k, o.edit, o.docks = 1, False, {k: mock.Mock() for k in overlay.DOCKS}
        o.ground = lambda title=None: [100, 50, 1920, 1080]
        self.on = dict.fromkeys(overlay.DOCKS, "sempre")
        self.data = {"up": "E", "goal": {"name": "Gume", "miss": 300, "share": .9}, "board": {"rows": [0] * 5, "team": 0, "blue": True}, "xray": {"cards": []}, "hud": 0.}

    def fasten(self, play=True, load=False, tab=False, opts=None, **data):
        self.o.fasten(dict(self.data, **data), dict(self.on, **(opts or {})), play, load, tab)
        return {k: d.show.call_args[0][0] for k, d in self.o.docks.items() if d.show.call_args[0][0]}

    def test_cada_uma_na_sua_hora(self):
        self.assertEqual(set(self.fasten()), {"up", "goal"})
        self.assertEqual(set(self.fasten(tab=True)), {"up", "goal", "board"})
        self.assertEqual(set(self.fasten(play=False, load=True, tab=True)), {"xray"})                      # no carregamento, só o raio-x
        self.assertEqual(set(self.fasten(play=False)), set())
        self.assertEqual(set(self.fasten(tab=True, opts={"goal": "nao", "board": "nao"})), {"up"})
        self.assertEqual(set(self.fasten(up=None, goal=None)), set())
        self.o.ground = lambda title=None: None                                                            # o jogo saiu da tela
        self.assertEqual(self.fasten(tab=True), {})

    def test_em_cima_do_que_o_jogo_desenha(self):
        at = self.fasten(tab=True)
        x, y, w, h = at["up"]
        self.assertTrue(x < 100 + 810 and x + w > 100 + 976 + 60 and y < 50 + 959 and y + h > 50 + 991)     # os quatro botões e o texto do lado
        x, y, w, h = at["goal"]
        self.assertTrue(abs(x - 1172) < 4 and y + h < 50 + 984 and w >= 140)                               # logo acima da mochila, sem tampar item
        x, y, w, h = at["board"]
        self.assertTrue(x + w / 2 == 100 + 960 and y < 50 + 285 and y + h > 50 + 653)
        x, y, w, h = self.fasten(play=False, load=True)["xray"]
        self.assertTrue(abs(x - 338) < 3 and abs(y - 119) < 3 and abs(x + w - 1774) < 4 and abs(y + h - 1102) < 4)



@unittest.skipUnless(eye.WIN, "o leitor de texto é do Windows")
class NoWindows(unittest.TestCase):
    def test_le_os_dez_nomes_de_verdade(self):
        """O leitor do Windows, nos nomes das dez cartas, com o nome e o título de cada jogador embaixo, do tamanho em que o jogo escreve."""
        from test_cartas import paint
        try:
            reader = eye.Reader()
        except OSError as e:
            self.skipTest(f"este Windows não tem leitor de texto: {e}")
        x, y, w, h, zoom = eye.band(1920, 1080, reader.most, "carga")
        size, spots_ = (round(w * zoom), round(h * zoom)), []
        for (_, skin), (cx, cy) in zip(CARDS, AT):
            spots_ += [(skin, (cx - x) * zoom, (cy - y) * zoom), ("Jogador", (cx - x) * zoom, (cy + 79 - y) * zoom), ("Sobrevivente", (cx - x) * zoom, (cy + 96 - y) * zoom)]
        t = time.perf_counter()
        lines = eye.glance(reader, [0, 0, 1920, 1080], lambda *a: (paint(spots_, *size, round(16 * zoom)), *size), "carga")
        print(f"carregamento, leitor {reader.lang}: {round(1000 * (time.perf_counter() - t))} ms, {[line[0] for line in lines]}")
        self.assertEqual(xray.seat(lines, people(roles=False), 1920, 1080), QuemEQuem.ALL)


if __name__ == "__main__":
    unittest.main()
