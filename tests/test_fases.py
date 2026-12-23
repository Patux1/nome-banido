"""O que veio na 1.1.4: o Coach fase a fase e os dois times lado a lado (tipo de dano, sinergias)."""
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fita as base  # noqa: E402
import test_mapa as mapa  # noqa: E402
from fita import demo, hud, live, macro, panels, sevens, teams
from fita.config import Config
from fita.service import Service

TOP, JG, MID, ADC, SUP = range(1, 6)


def service(name, sync=True):
    s = Service(Config(demo=True), base.fresh(name)[0], demo.FakeClient(), demo.fake_opgg, demo.static)
    s.cfg.values = dict(s.cfg.values, focus={})
    if sync:
        s.run_now("sync")
    return s


class Pedacos(unittest.TestCase):
    """Os números de cada fase, conferidos em partidas montadas na mão."""
    def cut(self, *ev, **kw):
        return sevens.cut(*mapa.tray(list(ev), **kw)[:2])

    def test_cada_morte_na_sua_fase(self):
        g = self.cut(mapa.kill(100, 8, MID), mapa.kill(500, 8, MID), mapa.kill(900, 8, MID), mapa.kill(1000, 8, MID, (7,)), mins=24)[MID]
        self.assertEqual([g[f"{t}_deaths"] for t in "1234"], [1, 1, 2, 0])
        self.assertNotIn("5_deaths", g)                                                # a partida acabou aos 24
        self.assertEqual([g[f"{t}_loss"] > 300 for t in "1234"], [True, True, True, False])
        self.assertGreater(g["3_loss"], g["1_loss"])
        self.assertTrue(0 < g["3_dead"] < 60 and g["4_dead"] == 0)

    def test_fase_curta_fica_de_fora(self):
        self.assertNotIn("4_deaths", self.cut(mins=23)[MID])                           # dois minutos não dizem nada
        g = self.cut(mins=24, cs={MID: 1})[MID]
        self.assertAlmostEqual(g["4_cs"], g["2_cs"])                                   # e por minuto conta só os três que houve

    def test_farm_ouro_e_rival(self):
        g = self.cut(gold={MID: 100}, mins=32)
        self.assertEqual((g[MID]["2_gpm"], g[8]["2_gpm"]), (480, 380))
        self.assertEqual((g[MID]["2_gd"], g[8]["2_gd"]), (700, -700))                  # o que um abre, o outro perde
        self.assertEqual(g[MID]["5_gd"], 400)                                          # quatro minutos depois dos 28
        self.assertNotIn("2_cs", g[SUP])                                               # suporte não é cobrado por farm
        self.assertEqual(g[MID]["2_bag"], 300)

    def test_abates_e_quem_participou(self):
        g = self.cut(mapa.kill(500, MID, 8, (JG,)), mapa.kill(600, TOP, 6), mapa.epic(540, "DRAGON", JG, (MID,)), mapa.tower(700, 200, "MIDDLE", k=MID))
        self.assertEqual((g[MID]["2_ka"], g[JG]["2_ka"], g[TOP]["2_ka"], g[ADC]["2_ka"]), (1, 1, 1, 0))
        self.assertEqual((g[MID]["2_kp"], g[ADC]["2_kp"]), (50, 0))
        self.assertAlmostEqual(g[MID]["2_gain"], g[JG]["2_gain"])                      # o ouro do abate se divide entre os dois
        self.assertEqual((g[MID]["2_obj"], g[ADC]["2_obj"]), (100, 0))
        self.assertNotIn("2_obj", g[8])                                                # o time deles não levou nenhum
        self.assertEqual((g[MID]["2_tow"], g[JG]["2_tow"]), (1, 0))

    def test_soma_bate_com_a_partida(self):
        m, tl = demo.simulate("BR1_78", int(time.time() * 1000), 103, "MIDDLE")
        got, old = sevens.cut(m, tl), macro.phases(m, tl)
        for p in m["info"]["participants"]:
            g = got[p["participantId"]]
            self.assertEqual(sum(v for k, v in g.items() if k.endswith("_deaths")), p["deaths"])
            self.assertEqual(sum(v for k, v in g.items() if k.endswith("_ka")), p["kills"] + p["assists"])
            self.assertEqual(sum(v for k, v in g.items() if k.endswith("_alone")), old[p["participantId"]]["w_alone"])


class Relatorio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = service("fases")

    def tearDown(self):
        self.s.cfg.values["focus"] = {}

    def test_melhor_que(self):
        self.assertEqual(sevens.better([5, 5], [1, 2, 3, 9], True), 75)
        self.assertEqual(sevens.better([5, 5], [1, 2, 3, 9], False), 25)
        self.assertEqual(sevens.better([1], [1, 1], True), 50)                         # empate vale meio
        self.assertEqual(sevens.better([1, 2, 3], [1, 2, 3], True), 50)                # igual ao elo é 50

    def test_formato(self):
        r = self.s.sevens()
        self.assertEqual((r["role"], r["queue"], len(r["games"])), ("MIDDLE", 420, r["roles"]["MIDDLE"]))
        self.assertEqual([g["ts"] for g in r["games"]], sorted(g["ts"] for g in r["games"]))
        self.assertEqual(sum(w + l for _, w, l in r["last"]), min(10, len(r["games"])))
        self.assertEqual(r["wins"], sum(g["win"] for g in r["games"]))
        for p in r["phases"]:
            fams = lambda l: [sevens.STATS[k.split("_")[1]].fam for k in l]
            for l in (p["weak"], p["strong"]):
                self.assertTrue(0 < len(l) <= 3 and len(set(fams(l))) == len(l), l)     # uma aba por família
            self.assertTrue(2 <= p["grade"] <= 98)
            for x in p["stats"]:
                self.assertTrue(0 <= x["better"] <= 100 and len(x["values"]) == len(r["games"]) and x["key"][0] == p["key"], x)
                self.assertAlmostEqual(x["me"], sum(v for v in x["values"] if v is not None) / x["n"], places=2)
        weak = {p["key"]: p["grade"] for p in r["phases"] if not p["few"]}
        self.assertEqual(r["train"][0], min(weak, key=weak.get))
        self.assertEqual(r["best"][0], max(weak, key=weak.get))
        self.assertEqual(self.s.sevens("TOP")["role"], "MIDDLE")                       # rota sem partida cai na principal
        self.assertEqual(self.s.sevens("BOTTOM")["role"], "BOTTOM")
        self.assertEqual(self.s.sevens(queue=9999)["queue"], 420)

    def test_sem_partida_nao_quebra(self):
        r = service("fases_vazio", sync=False).sevens()
        self.assertEqual((r["games"], r["phases"], r["role"]), ([], [], None))

    def test_quem_comparado_e_da_mesma_rota(self):
        r, d = self.s.sevens(), self.s.engine.data()
        same = [x for x in d["rows"] if not x["me"] and x["role"] == "MIDDLE"]
        self.assertEqual(r["others"], len(same))
        x = next(x for p in r["phases"] for x in p["stats"] if x["key"] == "2_deaths")
        self.assertAlmostEqual(x["elo"], sum(o["data"]["q"]["2_deaths"] for o in same) / len(same), places=2)
        gd = next(x for p in r["phases"] for x in p["stats"] if x["key"] == "2_gd")
        self.assertEqual(gd["elo"], 0)                                                 # contra o rival, a média do elo é zero por definição

    def test_treino_de_uma_fase(self):
        key = "2_deaths"
        me, goal = sevens.aim(self.s.sevens(), key)
        self.assertTrue(isinstance(goal, int) and goal >= 1)
        self.s.cfg.values["focus"] = {"key": key, "since": 0, "goal": goal, "base": round(me, 2)}
        f = self.s.focus()
        self.assertEqual((f["title"], f["line"]), ("Morrer menos", f"Mortes dos 7 aos 14 min: no máximo {goal}"))
        got = self.s.coach()["focus"]                                                  # o Resumo mostra o mesmo treino
        self.assertEqual((len(got["games"]), got["when"]), (10, "dos 7 aos 14 min"))
        last = self.s.engine.data()["me"][0]
        d = self.s.deep(last["match_id"])["focus"]                                     # e a análise de cada partida também
        self.assertEqual((d["value"], d["ok"]), (last["data"]["q"][key], last["data"]["q"][key] <= goal))
        self.assertEqual(self.s.sevens()["focus"]["key"], key)
        self.assertIn("Morrer menos", self.s.recap(last["match_id"]))
        for bad in ("2_loss", "9_deaths", "2_nada"):                                    # só vira treino o que tem o que fazer
            with self.assertRaises(ValueError):
                sevens.aim(self.s.sevens(), bad)
        self.assertIsNone(sevens.check({"q": {}}, {"key": key, "goal": 1}))
        self.assertIsNone(sevens.spec("2_nada"))

    def test_todo_treino_tem_dica(self):
        for k, s in sevens.STATS.items():
            for role in ("JUNGLE", "TOP"):
                self.assertEqual(bool(sevens.tips(f"3_{k}", role)), bool(s.act), k)
            self.assertTrue(s.what.endswith(".") and s.fam in sevens.FAMS)
        self.assertNotEqual(sevens.tips("1_cs", "JUNGLE"), sevens.tips("1_cs", "TOP"))


class DoisTimes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = service("times")
        cls.t = cls.s.teams

    def test_soma_cem(self):
        for parts in ([1, 1, 1], [.333, .333, .334], [5, 0, 0], [.555, .445, 0], [0, 0, 0]):
            self.assertEqual(sum(teams.whole(parts)), 100 if sum(parts) else 0)
        self.assertEqual(teams.whole([.555, .445, 0]), [56, 44, 0])

    def test_tipo_de_dano(self):
        name = {v[0]: k for k, v in demo.CHAMPS.items()}
        ad, ap = [(name[n], r) for n, r in (("Garen", "TOP"), ("LeeSin", "JUNGLE"), ("Zed", "MIDDLE"), ("Jinx", "BOTTOM"))], [(name[n], r) for n, r in (("Ahri", "MIDDLE"), ("Syndra", "TOP"))]
        a, b = self.t.mix(ad), self.t.mix(ap)
        self.assertEqual((sum(a["mix"]), a["n"], b["n"]), (100, 4, 2))
        self.assertTrue(a["mix"][0] > 75 and b["mix"][1] > 70, (a["mix"], b["mix"]))
        self.assertIn(name["Ahri"], b["who"][1])
        self.assertNotIn(name["Ahri"], b["who"][0])
        self.assertIsNone(self.t.mix([]))
        self.assertIsNone(self.t.mix([(999999, "TOP")]))

    def test_o_que_a_partida_mostrou_pesa(self):
        name = {v[0]: k for k, v in demo.CHAMPS.items()}
        fake = {name["Zed"]: [(.1, .85, .05, .3)] * 20}                                 # um Zed que só causou dano mágico em 20 partidas
        before = self.t.mix([(name["Zed"], "MIDDLE")])["mix"]
        with mock.patch.object(self.t, "seen", return_value=fake):
            after = self.t.mix([(name["Zed"], "MIDDLE")])
        self.assertTrue(before[0] > 75 and after["mix"][1] > 70 and after["games"] == 20, (before, after))

    def test_so_pergunta_itens_de_quem_faz_os_dois_tipos(self):
        name, asked = {v[0]: k for k, v in demo.CHAMPS.items()}, []
        mixed = next(c for c, x in self.s.st.champs.items() if x["ap"] == .5)
        with mock.patch.object(self.s.foes, "usual", side_effect=lambda c, role=None: asked.append(c) or ([], None)):
            self.t.mix([(name["Zed"], "MIDDLE"), (name["Ahri"], "MIDDLE"), (mixed, "TOP")])
        self.assertEqual(asked, [mixed])
        with mock.patch.object(self.s.foes, "usual", side_effect=RuntimeError("fora do ar")):
            self.assertEqual(self.t.mix([(mixed, "TOP")])["n"], 1)

    def test_quem_esta_na_frente_pesa_mais(self):
        name = {v[0]: k for k, v in demo.CHAMPS.items()}
        z, a = name["Zed"], name["Ahri"]
        look = lambda gz, ga: {z: {"items": [], "level": 11, "gold": gz}, a: {"items": [], "level": 11, "gold": ga}}
        rich, poor = (self.t.mix([(z, "MIDDLE"), (a, "TOP")], look(*g))["mix"][0] for g in ((9000, 3000), (3000, 9000)))
        self.assertGreater(rich, poor + 15)

    def test_sinergias(self):
        ours, theirs = {"BOTTOM": 1, "UTILITY": 2, "JUNGLE": 3}, {"JUNGLE": 4, "MIDDLE": 5}
        seen = {(1, 2): (.10, 5000), (4, 5): (-.05, 40)}
        with mock.patch.object(self.s.engine.lab, "duo", side_effect=lambda ra, a, rb, b: seen[a, b]):
            l = self.t.pairs(ours, theirs)
        self.assertEqual([(p["ours"], p["a"], p["b"], p["level"]) for p in l], [(True, 1, 2, 0), (False, 4, 5, None)])     # com 40 jogos não dá para dizer nada
        self.assertEqual((l[0]["pts"], l[1]["pts"]), (2.5, None))
        with mock.patch.object(self.s.engine.lab, "duo", side_effect=RuntimeError("fora do ar")):
            v = self.t.view(ours, theirs)
        self.assertEqual(v["pairs"], [])                                               # sem OP.GG, o resto da comparação continua
        self.assertEqual(len(teams.LEVELS), len(v["levels"]))

    def test_na_partida(self):
        g = demo.live_packet(1330)
        self.s.hud.reset()
        self.s.hud.feed(g, live.sample(g))
        d = self.s.hud.view()["damage"]
        self.assertEqual((sum(d["ours"]["mix"]), sum(d["theirs"]["mix"]), d["hold"]), (100, 100, [43, 31]))
        self.assertEqual((d["ours"]["n"], d["theirs"]["n"]), (5, 5))
        self.assertEqual(panels.view(self.s)["dmg"], {"mix": d["theirs"]["mix"], "hold": [43, 31]})       # o painel mostra o mesmo número da tela
        alone = hud.Hud(self.s.st, self.s.cfg, self.s.farm_curve)
        alone.feed(g, live.sample(g))
        self.assertIsNone(alone.view()["damage"])                                      # sem quem estime, o quadro só não aparece

    def test_na_selecao_acompanha_o_campeao_que_voce_mostra(self):
        d, name = self.s.draft, {v[0]: k for k, v in demo.CHAMPS.items()}
        ses = lambda hover: {"gameId": 9, "localPlayerCellId": 2, "timer": {"phase": "BAN_PICK"}, "bans": {}, "benchChampions": [], "actions": [[{"type": "pick", "actorCellId": 2, "id": 5, "championId": hover, "completed": False, "isInProgress": True}]],
                             "myTeam": [{"cellId": 1, "championId": name["LeeSin"], "assignedPosition": "jungle"}, {"cellId": 2, "championId": hover, "assignedPosition": "middle"}],
                             "theirTeam": [{"cellId": 7, "championId": name["Zed"], "assignedPosition": ""}]}
        with mock.patch.object(d, "go", side_effect=base.here), mock.patch.object(d, "auto"):
            for _ in range(3):
                d.update(ses(name["Ahri"]))
            a = d.now["teams"]
            for _ in range(3):
                d.update(ses(name["Jinx"]))
            b = d.now["teams"]
        self.assertEqual((a["hover"], b["hover"], a["ours"]["n"], a["theirs"]["n"]), (name["Ahri"], name["Jinx"], 2, 1))
        self.assertGreater(a["ours"]["mix"][1], b["ours"]["mix"][1] + 20)
        self.assertEqual([p["roles"] for p in a["pairs"]], [["JUNGLE", "MIDDLE"]])


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.Servidor.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        base.Servidor.tearDownClass.__func__(cls)

    call = base.Servidor.call

    def test_rotas_novas(self):
        code, raw = self.call("/api/sevens")[:2]
        r = json.loads(raw)
        self.assertEqual((code, r["phases"]), (200, []))                               # sem partida nenhuma, a tela explica o que falta
        self.assertEqual(self.call("/api/focus", {"key": "2_deaths"}, **{"X-Fita": "1"})[0], 400)

    def test_simulador_traz_os_times(self):
        name = {v[0]: k for k, v in demo.CHAMPS.items()}
        code, raw = self.call("/api/sim", {"role": "MIDDLE", "ours": {"BOTTOM": name["Jinx"]}, "theirs": {}}, **{"X-Fita": "1"})[:2]
        r = json.loads(raw)
        self.assertEqual((code, r["chance"], r["teams"]["theirs"], r["teams"]["ours"]["n"]), (200, None, None, 1))      # um campeão já basta para o tipo de dano


if __name__ == "__main__":
    unittest.main()
