"""Quem joga em qual rota, com a partida aberta: o palpite da seleção precisa se corrigir quando o jogo mostra a verdade.

Veio de uma partida de verdade: Ekko e Sylas no mesmo time, os dois vão ao meio e à selva, o app chutou o Sylas na selva e não percebeu o Golpear do Ekko.
"""
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import config, demo, live
from fita.client import Client, ClientError
from fita.config import Config
from fita.db import DB
from fita.extract import ROLES
from fita.seats import proofs
from fita.service import Service

n_ = iter(range(1, 10 ** 6))
TOP, JG, MID, BOT, SUP = ROLES


def packet(t=5., smite=None, said=False, bags=None, mode="CLASSIC"):
    """O pacote do jogo com a rota escrita ou não. `smite`: quem tem Golpear no time deles."""
    g = demo.live_packet(t)
    g["gameData"]["gameMode"] = mode
    for p in g["allPlayers"]:
        c = next(i for i, v in demo.CHAMPS.items() if v[0] == p["rawChampionName"].rsplit("_", 1)[-1])
        p["position"] = p["position"] if said else ""
        p["items"] = [{"itemID": i, "count": 1, "price": 0, "slot": k} for k, i in enumerate((bags or {}).get(c, ()))]
        if smite is not None and p["team"] == "CHAOS":
            word = "SummonerSmite" if c in smite else "SummonerDot"
            p["summonerSpells"]["summonerSpellTwo"] = {"displayName": word, "rawDisplayName": f"GeneratedTip_SummonerSpell_{word}_DisplayName"}
    return g


class Prova(unittest.TestCase):
    def go(self, *rows):
        return proofs([(c, r, smite, set(bag)) for c, r, smite, bag in rows])

    def test_golpear_diz_quem_e_o_cacador(self):
        self.assertEqual(self.go((98, None, False, ()), (245, None, True, ()), (517, None, False, ()), (21, None, False, ()), (412, None, False, ())), {245: JG})
        self.assertEqual(self.go((98, "", False, ()), (245, "NONE", True, ())), {245: JG})

    def test_item_de_suporte_e_filhote(self):
        self.assertEqual(self.go((412, None, False, (3865, 2003)), (245, None, False, (1102,)), (21, None, False, (1055,))), {412: SUP, 245: JG})
        self.assertEqual(self.go((412, None, False, (3869,)), (21, None, False, (3865,))), {})                                # dois com o item: não prova nada

    def test_rota_escrita_perde_para_a_prova(self):
        """Trocaram de lugar na seleção: a rota que vem escrita é a da fila."""
        self.assertEqual(self.go((1, TOP, False, ()), (2, MID, True, ()), (3, JG, False, ()), (4, BOT, False, ()), (5, SUP, False, ())), {1: TOP, 2: JG, 3: MID, 4: BOT, 5: SUP})
        self.assertEqual(self.go((1, SUP, False, ()), (2, JG, False, ()), (3, MID, True, ()), (4, BOT, False, ()), (5, TOP, False, (3865,))), {3: JG, 5: SUP, 1: TOP, 2: MID, 4: BOT})

    def test_dois_com_golpear(self):
        five = lambda bag: ((1, TOP, True, ()), (2, JG, True, bag), (3, MID, False, ()), (4, BOT, False, ()), (5, SUP, False, ()))
        self.assertEqual(self.go(*five(())), {1: TOP, 2: JG, 3: MID, 4: BOT, 5: SUP})
        self.assertEqual(self.go((1, None, True, (1101,)), (2, None, True, ())), {1: JG})                                        # sem rota escrita, vale quem comprou o filhote
        self.assertEqual(self.go((1, None, True, ()), (2, None, True, ())), {})

    def test_ninguem_fica_em_dois_lugares(self):
        import itertools
        for said in itertools.islice(itertools.product((None, *ROLES), repeat=5), 0, None, 7):
            for hunter in range(5):
                got = self.go(*((c, r, c == hunter, ()) for c, r in enumerate(said)))
                self.assertEqual((len(set(got.values())), got[hunter]), (len(got), JG), said)


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, queues=[420, 440], weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"quem-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.ours, self.theirs = demo.LIVE
        self.foes = list(self.theirs)
        self.jg, self.mid = self.foes[1], self.foes[2]
        real = self.s.engine.role_odds
        # os dois vão ao meio e à selva, e a dedução escolhe errado por pouco
        self.odds = {self.jg: {**dict.fromkeys(ROLES, 0.), JG: .45, MID: .55}, self.mid: {**dict.fromkeys(ROLES, 0.), JG: .42, MID: .44}}
        mock.patch.object(self.s.engine, "role_odds", side_effect=lambda c: self.odds.get(c) or real(c)).start()
        self.addCleanup(mock.patch.stopall)
        self.s.ai.watch = mock.Mock()

    def read(self, g):
        self.s.on_read(g, live.sample(g))

    def wait(self, fn, sec=20):
        end = time.time() + sec
        while time.time() < end and not fn():
            time.sleep(.02)
        return fn()

    def info(self):
        return self.s.game.info or {}


class NaPartida(Base):
    def test_o_palpite_errado_se_corrige(self):
        """O jogo não escreve a rota de ninguém. O primeiro pacote ainda não tem feitiço, e o seguinte tem."""
        g = packet(1)
        for p in g["allPlayers"]:
            if p["team"] == "CHAOS":
                p["summonerSpells"] = {}
        self.read(g)
        self.assertTrue(self.wait(lambda: self.info().get("theirs")))
        self.assertEqual((self.info()["theirs"][JG], self.info()["theirs"][MID]), (self.mid, self.jg))                       # o chute, errado
        turn = self.s.game.turn
        self.read(packet(3, smite={self.jg}))
        self.assertTrue(self.wait(lambda: self.info().get("theirs", {}).get(JG) == self.jg))
        self.assertEqual((self.info()["theirs"][MID], self.s.game.turn), (self.mid, turn + 1))
        self.assertEqual(self.info()["foe"], self.info()["theirs"][self.info()["role"]])
        for call in (self.s.ai.watch.call_args,):
            self.assertEqual(call[0][2], self.info()["foe"])                                                                  # a IA foi chamada de novo, com o rival certo
        self.read(packet(5, smite={self.jg}))
        time.sleep(.05)
        self.assertEqual(self.s.game.turn, turn + 1)                                                                          # nada mudou: não refaz à toa

    def test_com_golpear_no_primeiro_pacote_ja_nasce_certo(self):
        self.read(packet(1, smite={self.jg}))
        self.assertTrue(self.wait(lambda: self.info().get("theirs")))
        self.assertEqual((self.info()["theirs"][JG], self.info()["theirs"][MID], self.s.game.turn), (self.jg, self.mid, 1))
        self.assertEqual((self.s.seats.now["theirs"][JG], self.info()["seats"]["theirs"][JG]), (self.jg, self.jg))
        self.assertNotIn("doubt", self.info()["brief"] or {})

    def test_troca_feita_na_selecao_perde_para_a_prova_e_a_da_partida_fica(self):
        self.s.seats.now = {"me": MID, "ours": {}, "theirs": {JG: self.mid, MID: self.jg}}
        self.s.seats.fix["theirs"] = {self.mid: JG, self.jg: MID}                                                             # você confirmou o palpite na seleção
        self.read(packet(1, smite={self.jg}))
        self.assertTrue(self.wait(lambda: self.info().get("theirs")))
        self.assertEqual(self.info()["theirs"][JG], self.jg)
        self.s.seats.swap("theirs", JG, MID)                                                                                  # agora, com a partida aberta, você insiste
        self.s.game.redo()
        self.read(packet(3, smite={self.jg}))
        self.assertTrue(self.wait(lambda: self.info()["theirs"][JG] == self.mid))
        self.read(packet(5, smite={self.jg}))
        time.sleep(.1)
        self.assertEqual(self.info()["theirs"][JG], self.mid)                                                                 # e o app não desfaz

    def test_item_de_suporte_acerta_a_rota_de_baixo(self):
        sup, bot = self.foes[4], self.foes[3]
        self.odds.update({sup: {**dict.fromkeys(ROLES, 0.), BOT: .55, SUP: .45}, bot: {**dict.fromkeys(ROLES, 0.), BOT: .5, SUP: .5}})
        self.read(packet(1, smite={self.jg}))
        self.assertTrue(self.wait(lambda: self.info().get("theirs")))
        self.assertEqual(self.info()["theirs"][SUP], bot)
        self.read(packet(20, smite={self.jg}, bags={sup: (3865,)}))
        self.assertTrue(self.wait(lambda: self.info()["theirs"][SUP] == sup))

    def test_sua_rota_tambem_segue_o_golpear(self):
        g = packet(1, smite={self.jg})
        mine = next(p for p in g["allPlayers"] if p["riotIdGameName"] == "Demo")
        hunter = next(p for p in g["allPlayers"] if p["team"] == mine["team"] and "Smite" in str(p["summonerSpells"]))
        mine["summonerSpells"], hunter["summonerSpells"] = hunter["summonerSpells"], mine["summonerSpells"]
        self.s.hud.hint = MID                                                                                                  # na seleção você era o meio, e trocou com o caçador
        self.read(g)
        self.assertTrue(self.wait(lambda: self.info().get("role")))
        self.assertEqual((self.info()["role"], self.s.seats.now["me"], self.info()["foe"]), (JG, JG, self.jg))


class NoCarregamento(Base):
    def lineup(self, smite, roles=None, mine=0):
        teams = [list(self.ours), list(self.theirs)]
        g = {"playerChampionSelections": [{"championId": c, "spell1Id": 4, "spell2Id": 11 if c in smite else 14} for t in teams for c in t]}
        for k, t in zip(("teamOne", "teamTwo") if not mine else ("teamTwo", "teamOne"), teams):
            g[k] = [{"championId": c, "puuid": "eu" if t is teams[0] and n == 2 else f"x{c}", "selectedPosition": (roles or {}).get(c, "")} for n, c in enumerate(t)]
        return {"gameData": g}

    def client(self, session):
        c = Client()
        c.seen = {"puuid": "eu"}
        c.get = lambda p: session
        return c

    def test_le_os_dois_times_com_o_seu_primeiro(self):
        for mine in (0, 1):
            a, b = self.client(self.lineup({self.jg}, {self.ours[0]: "TOP", self.ours[4]: "SUPPORT"}, mine)).lineup()
            self.assertEqual((set(a), set(b)), (set(self.ours), set(self.theirs)))
            self.assertEqual((b[self.jg], b[self.mid], a[self.ours[0]], a[self.ours[4]][0]), ((None, {4, 11}), (None, {4, 14}), (TOP, {4, 14}), SUP))

    def test_cliente_que_nao_diz_nada(self):
        for s in (None, {}, {"gameData": {}}, {"gameData": {"teamOne": [], "teamTwo": []}}, {"gameData": {"teamOne": [{"championId": 1}], "teamTwo": ["x"]}}):
            self.assertEqual(self.client(s).lineup(), [], s)
        c = self.client({})
        c.get = mock.Mock(side_effect=ClientError("x"))
        self.assertEqual(c.lineup(), [])

    def test_corrige_antes_de_a_partida_abrir(self):
        d, seats, me = self.s.draft, self.s.seats, self.ours[1]
        seats.now = {"me": JG, "ours": dict(zip(ROLES, self.ours)), "theirs": seats.place(self.theirs, "theirs")[0]}
        self.assertEqual(seats.now["theirs"][JG], self.mid)
        brief = self.s.matchup.keep(JG, seats.now["ours"], seats.now["theirs"])
        self.assertIn("também pode ser", brief["doubt"])
        self.assertIn("Confiro sozinho", brief["doubt"])
        d.now, d.kind, d.asked = {"locked": me}, "rift", 0
        self.s.client = SimpleNamespace(phase=lambda: "GameStart", lineup=lambda: self.client(self.lineup({self.jg, me})).lineup())
        d.step()
        self.assertTrue(self.wait(lambda: self.s.matchup.last["foe"] == [self.jg]))
        self.assertEqual((seats.now["theirs"][JG], seats.now["theirs"][MID], seats.now["me"], d.asked), (self.jg, self.mid, JG, 99))
        self.assertNotIn("doubt", self.s.matchup.last)
        self.assertTrue(self.wait(lambda: self.s.ai.watch.called))
        self.assertEqual(self.s.ai.watch.call_args[0][:3], (me, JG, self.jg))

    def test_nao_insiste_para_sempre(self):
        d = self.s.draft
        d.now, d.kind, d.asked = {"locked": self.ours[1]}, "rift", 0
        self.s.client = SimpleNamespace(phase=lambda: "InProgress", lineup=mock.Mock(return_value=[]), playing=lambda: 0, mode=lambda: None)
        for _ in range(30):
            d.step()
        self.assertEqual(self.s.client.lineup.call_count, 12)


class Palpite(Base):
    def test_a_chance_de_cada_um(self):
        lanes = self.s.seats.place(self.theirs, "theirs")[0]
        d = self.s.seats.rival(JG)
        self.assertEqual((d["champ"], d["other"], lanes[JG]), (self.mid, self.jg, self.mid))
        self.assertTrue(.5 < d["p"] < .6 and .4 < d["q"] < .5, d)
        self.assertIsNone(self.s.seats.rival(BOT))                                                                             # esse é certo
        self.s.seats.prove("theirs", [(c, None, c == self.jg, set()) for c in self.theirs])
        self.s.seats.place(self.theirs, "theirs")
        self.assertIsNone(self.s.seats.rival(JG))

    def test_soma_um_em_cada_rota(self):
        guess = self.s.engine.guess_lanes(self.theirs, ROLES, sure=0)
        for r, l in self.s.engine.doubts(self.theirs, ROLES, guess).items():
            self.assertAlmostEqual(sum(p for _, p in l), 1, 6)
            self.assertEqual(l[0][0], guess[r])


if __name__ == "__main__":
    unittest.main()
