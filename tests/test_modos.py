"""Todos os modos de jogo: o que o app reconhece, o que ele mostra em cada um e o que ele não pode mandar para o modo errado."""
import json
import re
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import config, demo, drill, fight, live, modes, panels
from fita.client import Client
from fita.config import Config
from fita.db import DB
from fita.service import Service

n_ = iter(range(1, 10 ** 6))
AHRI, VI, DARIUS, JINX, LULU = 103, 254, 122, 222, 117                     # demo.LIVE: os nossos
GAREN, LEE, ZED, CAIT, SORAKA = 86, 64, 238, 51, 16                       # e os deles


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"modos-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.c = self.s.client

    def wait(self, fn, sec=25):
        end = time.time() + sec
        while time.time() < end and not fn():
            time.sleep(.02)
        return fn()

    def packet(self, mode, t=600, place=11, keep=None, **me):
        g = demo.live_packet(t, mode.startswith(("ARAM", "KIWI")))
        g["gameData"].update(gameMode=mode, mapNumber=place)
        if keep is not None:
            g["allPlayers"] = [p for p in g["allPlayers"] if self.s.hud.key(p) in keep]
        next(p for p in g["allPlayers"] if p["riotIdGameName"] == "Demo").update(me)
        return g

    def read(self, g):
        self.s.on_read(g, live.sample(g))
        return self.s.hud.view()

    def info(self, key):
        self.assertTrue(self.wait(lambda: key in (self.s.game.info or {})), (key, self.s.game.info and list(self.s.game.info)))
        return self.s.game.info


class Tabela(unittest.TestCase):
    def test_os_modos_do_cliente(self):
        for key, place, kind, shop, clock in (("CLASSIC", 11, "rift", 11, "rift"), ("SWIFTPLAY", 11, "rift", 11, "dinamico"), ("PRACTICETOOL", 11, "rift", 11, "rift"), ("RUBY_TRIAL_3", 11, "rift", 11, None),
                                              ("URF", 11, "solto", 11, None), ("ONEFORALL", 11, "solto", 11, None), ("ULTBOOK", 11, "rift", 11, None), ("NEXUSBLITZ", 21, "solto", 21, None), ("ARAM", 12, "aram", 12, "ponte"),
                                              ("KIWI", 12, "aram", 12, "ponte"), ("KIWI_JADE", 12, "aram", 12, "ponte"), ("CHERRY", 30, "arena", 30, None), ("JADE", 453, "antigo", 453, None), ("TFT", 22, "fora", 22, None),
                                              ("STRAWBERRY", 33, "fora", 33, None)):
            m = modes.of(key, place)
            self.assertEqual((m.key, m.kind, m.shop, m.clock), (key, kind, shop, clock), key)
            self.assertNotIn("Este modo", m.name)
        self.assertEqual([k for k, m in modes.TABLE.items() if m.drill], ["PRACTICETOOL", "TUTORIAL"])

    def test_modo_que_a_riot_ainda_vai_lancar(self):
        for place, kind in ((11, "solto"), (12, "aram"), (30, "arena"), (453, "antigo"), (99, "solto"), (None, "solto")):
            m = modes.of("NOVIDADE", place, "Festa do Poro")
            self.assertEqual((m.name, m.kind, m.shop), ("Festa do Poro", kind, place or 11))
        self.assertEqual((modes.of(None, 11).key, modes.of("", 12).kind), ("CLASSIC", "aram"))                # o cliente só disse o mapa

    def test_o_que_o_cliente_diz(self):
        c = Client()
        for s, key, name in (({"gameData": {"queue": {"gameMode": "URF", "description": "Ultra Rápido e Furioso"}}, "map": {"id": 11}}, "URF", "URF"),
                             ({"gameData": {"queue": {"gameMode": "SURPRESA", "description": "Fila nova"}}, "map": {"id": 77}}, "SURPRESA", "Fila nova"), ({"map": {"id": 12, "gameMode": "KIWI"}}, "KIWI", "ARAM: Desordem"),
                             ({}, None, None), ({"map": None, "gameData": None}, None, None)):
            with mock.patch.object(c, "get", lambda p, s=s: s):
                m = c.mode()
                self.assertEqual((m and m.key, m and m.name), (key, name))

    def test_so_outro_jogo_fica_de_fora(self):
        g = demo.live_packet(300)
        for mode, place, ok in (("CLASSIC", 11, True), ("PRACTICETOOL", 11, True), ("URF", 11, True), ("QUALQUER", 50, True), ("KIWI", 12, True), ("JADE", 453, True), ("TFT", 22, False), ("STRAWBERRY", 33, False)):
            g["gameData"].update(gameMode=mode, mapNumber=place)
            self.assertEqual(bool(live.sample(g)), ok, mode)


class Paineis(Base):
    def test_jogo_dinamico_tem_outros_horarios(self):
        g = self.packet("SWIFTPLAY", 600)
        g["events"]["Events"] = []
        o = self.read(g)["objs"]
        self.assertEqual(([(x["key"], x["at"]) for x in o["next"]], o["soul"], o["down"]), ([("barao", 720), ("anciao", 900)], 2, []))            # sem Vastilarvas, sem Arauto, e o dragão comum a Riot não diz a hora
        t = 1000
        g = self.packet("SWIFTPLAY", t)
        who = [p["riotIdGameName"] for p in g["allPlayers"] if p["team"] == "ORDER"]
        g["events"]["Events"] = [{"EventID": 1, "EventName": "BaronKill", "EventTime": 930, "KillerName": who[1], "Assisters": []}, {"EventID": 2, "EventName": "DragonKill", "EventTime": 910, "KillerName": who[1], "DragonType": "Elder", "Assisters": []},
                                 {"EventID": 3, "EventName": "ChampionKill", "EventTime": 950, "KillerName": "x", "VictimName": who[0], "Assisters": []}]
        o = self.read(g)["objs"]
        self.assertEqual([(x["key"], x["at"]) for x in o["next"]], [("anciao", 1270), ("barao", 1290)])
        self.assertEqual((o["buff"]["key"], o["buff"]["holders"], o["drakes"]), ("anciao", 4, [0, 0]))                                    # quem morre perde o do Ancião
        g["events"]["Events"].pop(1)
        o = self.read(g)["objs"]
        self.assertEqual((o["buff"]["key"], o["buff"]["holders"]), ("barao", 5))                                                          # e não perde o do Barão, que lá sobrevive à morte

    def test_na_ponte_so_o_inibidor_volta(self):
        self.assertIsNone(self.read(self.packet("ARAM", 60, 12))["objs"])
        o = self.read(self.packet("KIWI", 1360, 12))["objs"]
        self.assertEqual(([x["at"] for x in o["down"]], o["next"], o["drakes"], o["buff"]), ([1645], [], None, None))

    def test_rift_continua_igual(self):
        h = self.read(self.packet("CLASSIC", 100))
        self.assertEqual([x["key"] for x in h["objs"]["next"]], ["dragao", "larvas", "arauto"])
        self.assertTrue(h["farm"] and h["rows"] and h["gold"] and h["rift"] and h["wide"] and not h["drill"])

    def test_treino_sozinho(self):
        h = self.read(demo.drill_packet(600))
        self.assertTrue(h["farm"] and h["objs"] and h["drill"] and h["wide"])                          # o farm tem meta também no treino, e o minimapa pisca, que é hábito
        self.assertEqual((h["gold"], h["duel"], h["damage"], h["foes"], h["rows"]), (None, None, None, [], []))
        dead = demo.drill_packet(700)
        dead["allPlayers"][0].update(isDead=True, scores={"kills": 0, "deaths": 9, "assists": 0, "creepScore": 10})
        self.assertIsNone(self.read(dead)["tilt"])                                                      # morrer no treino é de graça
        self.s.draft.phase = "Lobby"
        self.assertIsNone(self.s.rest.view())

    def test_urf_nao_tem_rota(self):
        h = self.read(self.packet("URF", 600))
        self.assertEqual((h["farm"], h["rows"], h["duel"], h["objs"], h["rift"], h["wide"], h["name"]), (None, [], None, None, False, True, "URF"))
        self.assertTrue(h["gold"] and h["damage"] and len(h["foes"]) == 5)

    def test_classico_so_tem_os_numeros(self):
        h = self.read(self.packet("JADE", 600, 453))
        self.assertTrue(h["farm"] and h["rows"] and h["gold"])
        self.assertIsNone(h["objs"])                                                                    # os horários de lá ninguém confirmou
        self.assertEqual(self.info("mode")["mode"], "antigo")
        self.assertIsNone(self.s.hud.build)                                                             # item de hoje não existe lá
        v = panels.view(self.s)
        self.assertEqual((v["kit"], v["plan"]), (None, None))

    def test_um_contra_um(self):
        """Partida personalizada com um amigo: quem está do outro lado é o rival, mesmo que ele seja de outra rota."""
        for foe in (GAREN, SORAKA):
            g = self.packet("PRACTICETOOL", 600, keep=(AHRI, foe), position="")
            for p in g["allPlayers"]:
                p["position"] = ""
            h = self.read(g)
            self.assertEqual((h["duel"]["foe"], h["gold"]["foe"], len(h["rows"])), (foe, foe, 1))
        self.assertTrue(self.wait(lambda: (self.s.game.info or {}).get("foe") == SORAKA))
        self.assertEqual(self.s.game.info["brief"]["foe"][0], SORAKA)
        got = self.s.seats.loading([{AHRI: ("MIDDLE", set())}, {SORAKA: ("UTILITY", set())}], AHRI)
        self.assertEqual(got[2], {got[0]: SORAKA})


class Luta(Base):
    def kind(self, *names):
        """Ids do modo demo pelo nome interno."""
        return [self.s.st.by_id[n.lower()] for n in names]

    def test_resumo(self):
        v = self.s.fight.view(AHRI, [DARIUS, VI, JINX, LULU], [GAREN, LEE, ZED, CAIT, SORAKA])
        self.assertEqual((v["fight"], v["me"], v["foe"], v["cells"]), (True, [AHRI], [GAREN, LEE, ZED, CAIT, SORAKA], []))
        self.assertEqual(sum(v["mix"]), 100)
        self.assertIn("físico: armadura", v["late"])
        self.assertIn("Soraka cura muito", v["late"])
        self.assertIn("Fique atrás de Darius", v["do"])
        self.assertTrue(1 <= len(v["watch"]) <= 3 and all(w["text"][0].isupper() and w["text"].endswith(".") for w in v["watch"]))
        self.assertIsNone(self.s.fight.view(AHRI, [], [ZED]))                                           # com um só do outro lado não há luta para resumir

    def test_ninguem_fala_de_rota_onde_nao_ha_rota(self):
        everyone = list(self.s.st.champs)
        for c in everyone:
            for w in self.s.fight.watch(AHRI, [c, ZED]):
                self.assertFalse(fight.LANE.search(w["text"]), (c, w["text"]))
            self.assertTrue(self.s.fight.role(c, [x for x in (DARIUS, JINX) if x != c], [LEE, CAIT]).endswith("."))

    def test_postura_segue_quem_entra_e_quem_fica_longe(self):
        f = self.s.fight
        ids = lambda *cids: [SimpleNamespace(id=c) for c in cids]
        champs = {n: {"id": cid, "tags": [tag], "name": cid, "ap": .5} for n, (cid, tag) in enumerate((("Malphite", "Tank"), ("Leona", "Support"), ("Amumu", "Tank"), ("Ziggs", "Mage"), ("Xerath", "Mage"), ("Lux", "Mage"), ("Garen", "Fighter"), ("Ahri", "Mage")), 1)}
        with mock.patch.object(f.st, "champs", champs):
            self.assertEqual(f.stance([1, 7, 8], [4, 5, 6])[1], "Entrem cedo")                          # contra quem desgasta, quem demora perde
            self.assertEqual(f.stance([7, 8], [1, 2, 3])[1], "Deixem eles virem")
            self.assertEqual(f.stance([4, 5, 6], [7, 8])[1], "Desgastem antes de lutar")
            self.assertEqual(f.stance([1, 2, 3], [7, 8])[1], "A luta é de vocês")
            self.assertEqual(f.stance([7], [8])[1], "Luta parelha")
            champs.update({n: {"id": cid, "tags": ["Assassin"], "name": cid, "ap": 0} for n, cid in ((9, "Zed"), (10, "Talon"), (11, "Khazix"))})
            self.assertEqual(f.stance([1, 2, 3], [9, 10, 11, 4, 5])[1], "Fiquem juntos")                # três que pulam valem mais que qualquer desgaste
            self.assertEqual(f.stance([9, 10, 11], [7, 8])[1], "Um alvo por vez")
            self.assertEqual([f.seat(n) for n in (1, 2, 4, 6, 7, 8)], ["entra", "entra", "longe", "longe", "segue", "longe"])

    def test_aram_ganha_a_sob_medida(self):
        self.read(self.packet("KIWI", 60, 12))
        info = self.info("spare")
        self.assertEqual((info["mode"], info["name"]), ("aram", "ARAM: Desordem"))
        made, core = info["made"], info["aram"]["builds"][0]["items"]
        self.assertEqual((made["full"][:3], made["core"], len(set(made["full"]))), (core, core, len(made["full"])))        # começa pelo que mais se joga no ARAM
        self.assertTrue(all(self.s.aram.on_map(i) and made["why"][i] for i in made["full"]))
        self.assertIn("Morellonomicon", [self.s.st.item_name(i) for i in made["full"]])                 # a Soraka deles cura, e a conta viu
        self.assertEqual((self.s.hud.build["full"], self.s.hud.build["order"][:1]), (made["full"], info["aram"]["order"][:1]))
        self.assertTrue(info["teams"]["theirs"]["mix"] and info["needs"])
        self.read(self.packet("KIWI", 62, 12))
        v = panels.view(self.s)
        self.assertEqual((v["brief"]["fight"], len(v["kit"]["items"])), (True, len(made["full"])))

    def test_o_jeito_de_jogar_e_o_do_aram(self):
        """Malphite no topo do Rift é tanque, e no ARAM as pessoas montam mago. O resto da build não pode misturar os dois."""
        tank = self.s.tailor.faces(GAREN)([3068, 3075, 3143])
        base = {"builds": [{"items": [6655, 4645, 3089], "from": "aram"}]}
        with mock.patch.object(self.s.tailor, "build", wraps=self.s.tailor.build) as made:
            o = self.s.fight.made(AHRI, [DARIUS], [GAREN, LEE, ZED], modes.of("KIWI", 12), base)
        self.assertEqual((made.call_args[1]["how"], o["full"][:3], tank), ("mago", [6655, 4645, 3089], "tanque"))
        self.assertTrue(all(self.s.st.stat(i, "ap") for i in o["full"]))
        self.assertEqual(self.s.fight.made(AHRI, [DARIUS], [GAREN, LEE, ZED], modes.of("KIWI", 12), {"builds": [{"items": [6655, 4645, 3089], "from": "MIDDLE"}]})["core"], [])           # caminho que veio do Rift não é base do ARAM

    def test_so_o_que_a_loja_do_modo_vende(self):
        """Anjo Guardião, Húbris e Quebra-Bastião existem no Rift e não existem no ARAM."""
        st, aram, rift = self.s.st, modes.of("KIWI", 12), modes.of("URF", 11)
        foes = [GAREN, LEE, ZED, SORAKA, DARIUS]
        gone = self.s.fight.made(AHRI, [], foes, rift)["full"][:2]
        with mock.patch.dict(st.items, {i: dict(st.items[i], maps={"11": True, "12": False}) for i in gone}):
            ask = {"shop": 12}
            a, b = self.s.fight.made(AHRI, [], foes, aram)["full"], self.s.fight.made(AHRI, [], foes, rift)["full"]
            spare = {x["item"] for x in self.s.tailor.spare(AHRI, "MIDDLE", None, foes, a, **ask)}
            asks = {i for l in self.s.engine.lab.answers(AHRI, "MIDDLE", None, 12).values() for i in l}
        self.assertEqual((set(gone) & (set(a) | spare | asks), set(gone) <= set(b), len(a)), (set(), True, 6))

    def test_item_que_o_aram_vende_com_numero_proprio(self):
        """A Húbris do ARAM é a 126697, e a do Rift, 6697. Era por ela que Zed, Talon, Pyke e mais cinco ficavam sem build nenhuma no ARAM."""
        st, it = self.s.st, self.s.st.items[6697]
        dirk = {"name": "Adaga Serrilhada", "gold": {"total": 1000, "purchasable": True}, "tags": ["Damage"], "into": ["6697", "3142"]}
        with mock.patch.dict(st.items, {6697: dict(it, maps={"11": True, "12": False}), 126697: dict(it, maps={"11": False, "12": True}), 3134: dirk}):
            self.assertEqual([st.local(6697, 12), st.local(6697, 11), st.local(126697, 12), st.local(126697, 11), st.shop(6697, "12"), st.shop(126697, "12"), st.base(126697), st.base(6697)],
                             [126697, 6697, 126697, None, 126697, 126697, 6697, 6697])
            self.assertEqual((st.sold(6697, 12), st.final(126697), st.final(3134)), (True, True, False))
            g = {"core_items": {"ids": [3134, 126697, 6676, 6694], "play": 25, "win": 12}, "last_items": []}
            with mock.patch.object(self.s.aram, "raw", return_value=g):
                b = self.s.aram.build(ZED)
                m = self.s.fight.made(ZED, [], [GAREN, LEE, SORAKA, DARIUS, AHRI], modes.of("KIWI", 12), b)
                spare = self.s.tailor.spare(ZED, "MIDDLE", None, [GAREN, LEE, SORAKA, DARIUS, AHRI], [st.base(i) for i in m["full"]], **m["ask"])
            self.assertEqual((b["builds"][0]["items"], m["core"], m["full"][:3]), ([126697, 6676, 6694], [126697, 6676, 6694], [126697, 6676, 6694]))
            self.assertEqual((len(set(m["full"])), 6697 in m["full"], set(m["full"]) - set(m["why"])), (6, False, set()))
            self.assertNotIn(6697, [x["item"] for x in spare])

    def test_lagrima_nao_e_item_pronto(self):
        """O caminho mais jogado da Nami vem com a Lágrima da Deusa na frente."""
        tear = 3070
        self.s.st.items.setdefault(tear, {"name": "Lágrima", "gold": {"total": 400, "purchasable": True}, "tags": ["Mana"], "st": {"mana": 240}})
        g = {"core_items": {"ids": [tear, 6655, 4645, 3089], "play": 90, "win": 50}, "last_items": [], "fourth_items": [{"ids": [3135], "play": 40, "win": 20}]}
        with mock.patch.object(self.s.aram, "raw", return_value=g):
            self.assertEqual(self.s.aram.build(AHRI)["builds"][0]["items"], [6655, 4645, 3089])
            self.assertEqual({k: [x["ids"] for x in l] for k, l in self.s.aram.guide(AHRI).items()}, {"core_items": [[6655, 4645, 3089]], "last_items": [[3135]]})

    def test_desordem_raiz_nao_recebe_item_de_hoje(self):
        """A loja de lá é a do Clássico."""
        self.read(self.packet("KIWI_JADE", 60, 12))
        self.info("teams")
        self.assertTrue(self.s.game.info["old"] and self.s.game.info["brief"])
        self.assertEqual((self.s.hud.build["cores"], self.s.hud.build["fourth"], bool(self.s.hud.build["order"])), ([], [], True))
        self.c.special, self.c.aram = ("KIWI_JADE", 12, "x"), True
        self.s.draft.play(self.c.mode())
        with mock.patch.object(self.c, "send_items") as items, mock.patch.object(self.c, "send_runes") as runes:
            out = self.s.draft.send(AHRI, "ARAM")
        self.assertEqual((items.called, runes.called, out["errors"]), (False, True, []))

    def test_urf_usa_a_build_do_rift_contra_o_time_inteiro(self):
        self.read(self.packet("URF", 60))
        info = self.info("spare")
        self.assertEqual((info["mode"], info["aram"], info["made"]["core"], len(info["made"]["full"])), ("solto", None, [], 6))

    def test_todos_por_um(self):
        """Cinco Sorakas curam como cinco."""
        v = self.s.fight.view(AHRI, [AHRI] * 4, [SORAKA] * 5)
        self.assertEqual((v["foe"], v["mix"][1] > 60, len(v["watch"])), ([SORAKA], True, 1))
        self.assertNotIn("Soraka, Soraka", json.dumps(v, ensure_ascii=False))
        one, five = (self.s.tailor.build(AHRI, "MIDDLE", None, [SORAKA] * n, ours=[]) for n in (1, 5))
        self.assertGreater(five["threats"]["cura"], one["threats"]["cura"])
        self.assertEqual(five["against"], [SORAKA])
        self.read(self.packet("ONEFORALL", 60))
        self.assertEqual(self.info("spare")["name"], "Todos por Um")

    def test_carregando(self):
        """No carregamento o jogo ainda não responde, mas o cliente já diz quem são os dez."""
        self.c.aram = True
        self.s.draft.step()
        self.assertEqual(self.s.draft.kind, "aram")
        self.assertIsNone(self.s.matchup.last)
        self.c.stage = "GameStart"
        self.assertEqual(self.s.draft.step(), 1.5)
        v = panels.view(self.s)["brief"]
        self.assertEqual((v["fight"], v["foe"], v["fresh"]), (True, [GAREN, LEE, ZED, CAIT, SORAKA], True))
        self.assertEqual(self.s.draft.asked, 99)
        self.c.stage = "Lobby"
        self.s.draft.step()
        self.assertIsNone(panels.view(self.s)["brief"])


class Selecao(Base):
    def test_urf(self):
        self.c.special = ("URF", 11, "Ultra Rápido e Furioso")
        with mock.patch.object(self.c, "send_items") as items, mock.patch.object(self.c, "send_runes") as runes:
            self.s.draft.step()
            now = self.s.draft.view()["draft"]
            self.assertEqual((now["loose"], now["champ"], now["sure"]), ("URF", 0, False))
            self.c.hover = JINX
            self.s.draft.step()
            self.assertEqual((self.s.draft.view()["draft"]["role"], items.called), ("BOTTOM", False))   # só mostrou
            self.c.locked = JINX
            self.s.draft.step()
            self.assertTrue(self.wait(lambda: items.called and runes.called))
            self.assertEqual((items.call_args[0][1], items.call_args[0][4]), (JINX, 11))
            self.assertIsNone(self.s.draft.view()["draft"].get("picks"))                                # nada de pick por rota onde não há rota

    def test_campeao_sorteado_espera_a_troca_assentar(self):
        self.c.special = ("SNOWURF", 11, "URF na Neve")
        s = self.c._session()
        s["actions"], s["benchEnabled"] = [], True
        next(p for p in s["myTeam"] if p["cellId"] == s["localPlayerCellId"])["championId"] = JINX
        with mock.patch.object(self.c, "session", lambda: s), mock.patch.object(self.s.draft, "go") as go:
            self.s.draft.step()
            self.assertEqual((self.s.draft.view()["draft"]["sure"], go.called), (True, False))
            self.s.draft._since -= 5
            self.s.draft.step()
            self.assertTrue(go.called)

    def test_modo_que_nao_e_deste_jogo(self):
        for special, says in ((("JADE", 453, "5v5 Clássico"), {"other": True, "mode": "Clássico", "old": True}), (("TFT", 22, "TFT"), {"other": True, "mode": "TFT", "old": False})):
            self.c.special, self.c.stage = special, "Lobby"
            self.s.draft.step()
            self.c.stage, self.c.locked = "ChampSelect", AHRI
            with mock.patch.object(self.c, "request") as write:
                self.s.draft.step()
                self.assertEqual((self.s.draft.view()["draft"], write.called), (says, False))

    def test_treino_e_como_o_rift(self):
        self.c.special, self.c.locked = ("PRACTICETOOL", 11, "Modo de Treino"), AHRI
        self.s.draft.step()
        self.assertEqual((self.s.draft.kind, self.s.draft.mode.drill, self.s.draft.view()["draft"]["locked"]), ("rift", True, AHRI))


class JogoDinamico(Base):
    """Os dois campeões são escolhidos no saguão, e não existe seleção."""
    def lobby(self, *rows, queue=480):
        real = demo.FakeClient.get
        got = {"gameConfig": {"queueId": queue, "gameMode": "SWIFTPLAY"}, "localMember": {"playerSlots": [{"championId": c, "positionPreference": r, "spell1": 4, "spell2": 14, "perks": "{}", "skinId": 0} for c, r in rows]}}
        self.c.get = lambda p: got if p == "/lol-lobby/v2/lobby" else real(self.c, p)

    def mine(self):
        return {x["associatedChampions"][0]: x for x in self.c.sets["itemSets"] if x["title"].startswith("Nome Banido")}

    def step(self, fn):
        self.s.draft.step()
        return self.wait(fn)

    def test_a_build_dos_dois_vai_para_a_loja(self):
        self.c.stage = "Lobby"
        self.lobby((AHRI, "MIDDLE"), (JINX, "bottom"))
        self.assertTrue(self.step(lambda: len(self.mine()) == 2))
        self.assertEqual((set(self.mine()), {tuple(x["associatedMaps"]) for x in self.mine().values()}, len(self.c.sets["itemSets"])), ({AHRI, JINX}, {(11,)}, 3))        # e o conjunto que já era seu continua lá
        self.assertTrue(self.wait(lambda: all(x.get("sent") for x in self.s.draft.view()["pair"])))
        self.assertEqual([(x["champ"], x["role"], len(x["full"]) > 3) for x in self.s.draft.view()["pair"]], [(AHRI, "MIDDLE", True), (JINX, "BOTTOM", True)])
        with mock.patch.object(self.s.draft, "go") as go:
            self.s.draft.step()
            self.assertFalse(go.called)                                                                # uma vez basta
            self.lobby((AHRI, "MIDDLE"), (GAREN, "TOP"))
            self.s.draft.step()
            self.assertTrue(go.called)                                                                 # trocou um deles: vai de novo
        self.c.stage = "ChampSelect"
        self.s.draft.step()
        self.assertEqual(self.s.draft.view()["pair"], [])

    def test_so_nas_filas_que_sao_assim(self):
        self.c.stage = "Lobby"
        self.lobby((AHRI, "MIDDLE"), queue=420)
        self.assertEqual(self.c.slots(), [])
        self.lobby((AHRI, "FILL"), (0, "TOP"))
        self.assertEqual(self.c.slots(), [(AHRI, None)])

    def test_com_o_envio_desligado_so_mostra(self):
        self.s.cfg.values["auto_build"] = False
        self.c.stage = "Lobby"
        self.lobby((AHRI, "MIDDLE"))
        self.assertTrue(self.step(lambda: self.s.draft.pair))
        self.assertEqual((self.mine(), self.s.draft.pair[0].get("sent")), ({}, None))


class Treino(Base):
    def test_nomes_viram_teclas(self):
        for name, keys in (("E + Flash", ["E", "Flash"]), ("QWAEQ", ["Q", "W", "ataque", "E", "Q"]), ("E+Tiamet+Q+W+AA+Q2", ["E", "Tiamat", "Q", "W", "ataque", "Q2"]), ("RRF", ["R", "R", "Flash"]), ("QF 2", ["Q", "Flash"]),
                           ("Q + Q + ward + W + R", ["Q", "Q", "sentinela", "W", "R"]), ("EW + HEXTECH ROCKETBELT + AQ", ["E", "W", "Cinto", "ataque", "Q"]), ("W(QA)(QA)QEA", ["W", "Q", "ataque", "Q", "ataque", "Q", "E", "ataque"]), ("E Flash3", ["E", "Flash"])):
            self.assertEqual(drill.steps(name), (keys, ""), name)
        self.assertEqual(drill.steps("R+E+Q+W+A+E+A(Solo)"), (["R", "E", "Q", "W", "ataque", "E", "ataque"], "Em um alvo só"))
        for name, text in (("Full Damage Dealing Combo", "Dano total"), ("Insec Combo", "Insec"), ("Dragon, Baron Steal Trick", "Roubar o Dragão e o Barão"), ("Wall Dash (W + E)", "Atravessar parede (W + E)"), ("Q Tips", "Dica do Q"),
                           ("Flash Ult Full Combo", "Combo completo com Flash e R"), ("Fake W Spot", "Fingir o W")):
            self.assertEqual((drill.steps(name)[0], drill.said(name)), (None, text), name)

    def test_combos_do_campeao(self):
        got = self.s.drill.combos(AHRI, "MIDDLE")
        self.assertEqual([len(c["steps"] or ()) for c in got], [2, 2, 3, 4, 0, 9])                     # do mais curto para o mais comprido, e o de item que saiu do jogo fica de fora
        self.assertTrue(all(re.match(r"https://www\.youtube\.com/watch\?v=", c["video"]) for c in got))
        with mock.patch.object(self.s.gg, "combos", side_effect=RuntimeError("fora do ar")):
            self.assertEqual(self.s.drill.combos(AHRI, "MIDDLE"), [])
        with mock.patch.object(self.s.gg, "combos", return_value=[["E + Q", "https://outro.exemplo/x"]]):
            self.assertEqual(self.s.drill.combos(AHRI, "MIDDLE"), [])

    def test_partida_de_treino(self):
        with mock.patch.object(self.s.ai, "watch") as ai:
            self.read(demo.drill_packet(200))
            info = self.info("combos")
            self.assertEqual((info["mode"], info["drill"], info["chance"], info["brief"], ai.called), ("rift", True, None, None, False))
        self.assertTrue(self.s.hud.build["cores"][0]["items"])
        self.read(demo.drill_packet(1500))
        b = panels.view(self.s)["brief"]
        self.assertEqual((b["title"], b["fresh"], b["combos"][0]), ("Combos com Ahri", True, "Q + Flash"))            # ficam na tela o treino inteiro
        self.assertIsNone(self.s.db.one("SELECT 1 FROM guesses"))                                      # não suja a conferência da previsão

    def test_treino_sozinho_nao_procura_partida_no_historico(self):
        for g, want in ((demo.drill_packet(600), 0), (self.packet("PRACTICETOOL", 600), 1), (self.packet("URF", 600), 1)):
            ended, stop = [], SimpleNamespace(n=0)
            rec = live.Recorder(self.s.db, lambda: ended.append(1))
            rec.feed(g)
            def wait(_):
                stop.n += 1
                return stop.n > 6
            with mock.patch.object(live, "call", side_effect=OSError("acabou")):
                rec.run(SimpleNamespace(wait=wait))
            self.assertEqual((len(ended), rec.session), (want, None), g["gameData"])


class PelaTela(unittest.TestCase):
    """As cenas do modo demo passam pelo caminho de verdade."""
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app.App(True)
        cls.app.svc.st.refresh()
        cls.app.svc.cards.get = demo.fake_cards

    def go(self, scene, ready):
        self.app.post("/api/demo", {"scene": scene})
        end = time.time() + 25
        while time.time() < end:
            if not scene.endswith("jogo"):
                self.app.svc.draft.step()
            now = json.loads(json.dumps(self.app.get("/api/now", {}), default=str))
            if ready(now):
                return now
            time.sleep(.05)
        self.fail(scene)

    def tearDown(self):
        self.app.post("/api/demo", {"scene": "picks"})

    def test_cenas(self):
        n = self.go("aramjogo", lambda n: (n["game"] or {}).get("spare"))
        self.assertTrue(n["game"]["brief"]["fight"] and n["game"]["made"]["full"] and n["game"]["aram"]["cards"])
        n = self.go("treinojogo", lambda n: (n["game"] or {}).get("combos"))
        self.assertEqual((n["hud"]["name"], n["hud"]["gold"]), ("Modo de Treino", None))
        n = self.go("urf", lambda n: (n["draft"] or {}).get("sure"))
        self.assertEqual(n["draft"]["loose"], "URF")


if __name__ == "__main__":
    unittest.main()
