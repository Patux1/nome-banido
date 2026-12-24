"""O Coach fase a fase, os dois times lado a lado (tipo de dano, sinergias) e a temporada de antes do app."""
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
from fita import client, demo, hud, ladder, live, macro, opgg, panels, sevens, teams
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


DAY = 86400


class Temporada(unittest.TestCase):
    """As ranqueadas de antes do app: o resultado de cada uma vem do cliente do LoL, e o elo das últimas, do OP.GG."""
    def setUp(self):
        self.db, _ = base.fresh(f"temporada{self.id()}")
        self.db.set("owner", "eu")
        self.db.set("riot_id", "Alguém#BR1")
        self.t0, self.now = ladder.floor() + 9 * DAY, time.time()

    @staticmethod
    def raw(gid, ts, win, champ=103, queue=420, long=1800, **stats):
        """Uma partida do jeito que o cliente do LoL lista: só com a linha de quem está na conta."""
        return {"gameId": gid, "platformId": "BR1", "queueId": queue, "mapId": 11, "gameCreation": int(ts * 1000), "gameDuration": long,
                "participantIdentities": [{"participantId": 4, "player": {"puuid": "eu"}}],
                "participants": [{"participantId": 4, "championId": champ, "stats": dict({"win": win, "kills": 3, "deaths": 2, "assists": 9, "gameEndedInEarlySurrender": False}, **stats)}]}

    def season(self, n, start=None, end=None, first=1):
        """n partidas espalhadas, três vitórias para cada duas derrotas."""
        start, end = start or self.t0, end or self.now - 2 * DAY
        return [self.raw(first + i, start + (end - start) * i / n, i % 5 in (0, 2, 3)) for i in range(n)]

    def lol(self, games, cap=200, refuse=0, last=None):
        """Um cliente do LoL que solta até `cap` por vez, recusa pedido maior que `refuse` e só lembra das `last` mais novas."""
        l, c, self.asked = sorted(games, key=lambda g: -g["gameCreation"])[:last], client.Client(), []

        def get(path):
            if path.endswith("current-summoner"):
                return {"puuid": "eu", "gameName": "Alguém", "tagLine": "BR1"}
            a, b = (int(x.split("=")[1]) for x in path.split("?")[1].split("&"))
            self.asked.append((a, b))
            if refuse and b - a + 1 > refuse:
                raise client.ClientError("O cliente do LoL respondeu com erro 400.")
            return {"games": {"games": l[a:min(b + 1, a + cap)]}}
        c.get, c.pause = get, 0
        return c

    def count(self, w, l, ago=DAY, v=1471, queue="RANKED_SOLO_5x5"):
        tier, div, lp = ladder.named(v)
        ladder.note(self.db, "eu", [{"queueType": queue, "tier": tier, "rank": div, "leaguePoints": lp, "wins": w, "losses": l}], self.now - ago)

    def svc(self, lol=None, send=None):
        return SimpleNamespace(db=self.db, client=lol, gg=opgg.Opgg(self.db, lambda: 6, send or mock.Mock(side_effect=opgg.OpggError("sem-dado"))))

    def tally(self, games):
        won = sum(g["participants"][0]["stats"]["win"] for g in games)
        return won, len(games) - won

    def test_a_temporada_inteira_de_qualquer_jeito_que_o_cliente_solte(self):
        season = self.season(298)
        aram = [self.raw(1000 + i, self.t0 + i * DAY, True, queue=450) for i in range(150)]
        before = self.season(90, ladder.floor() - 80 * DAY, ladder.floor() - 20 * DAY, 5000)
        w, l = self.tally(season)
        self.count(w, l)
        for how in ({}, {"cap": 100}, {"cap": 20}, {"cap": 20, "refuse": 20}):
            with self.subTest(how):
                self.db.run("DELETE FROM games")
                self.db.run("DELETE FROM kv WHERE k LIKE 'climb:%'")
                job, s = SimpleNamespace(done=0), self.svc(self.lol([*season, *aram, *before], **how))
                ladder.climb(s, job)
                d = ladder.path(s)
                r = d["run"]
                self.assertEqual((len(r), job.done, d["read"]), (298, 298, True))
                self.assertEqual((r[0]["w"] + r[0]["l"], r[0]["new"], r[-1]["w"], r[-1]["l"], r[-1]["v"]), (1, True, w, l, w - l))
                self.assertTrue(all(abs(b["v"] - a["v"]) == 1 and (b["v"] > a["v"]) == bool(b["win"]) for a, b in zip(r, r[1:])))
                self.assertEqual((r[-1]["kda"], r[-1]["match"], r[-1]["at"]), ([3, 2, 9], None, ("GOLD", "II", 71)))
                self.assertTrue(all(a < b for (a, _), (b, _) in zip(self.asked[how.get("refuse", 0) > 0:], self.asked[1 + (how.get("refuse", 0) > 0):])))        # nunca pede o mesmo pedaço duas vezes
        n = len(self.asked)
        ladder.climb(s)
        self.assertEqual(len(self.asked), n)                                  # é uma vez por conta

    def test_cliente_que_so_guarda_ate_um_ponto(self):
        season = self.season(298)
        w, l = self.tally(season)
        self.count(w, l)
        s = self.svc(self.lol(season, last=182))
        ladder.climb(s)
        r = ladder.path(s)["run"]
        a, b = self.tally(season[:117])
        self.assertEqual((len(r), r[0]["w"], r[0]["l"], r[0]["new"], r[-1]["v"]), (182, a, b, False, w - l))        # a conta certa mesmo sem ver o começo

    def test_remake_e_outras_filas_nao_contam(self):
        g = self.season(10)
        w, l = self.tally(g)
        self.count(w, l)
        ladder.keep(self.db, "eu", [*g, self.raw(50, self.now - 3 * DAY, False, long=190), self.raw(51, self.now - 3 * DAY, True, long=400, gameEndedInEarlySurrender=True),
                                    self.raw(52, self.now - 3 * DAY, True, queue=400), dict(self.raw(53, self.now - 3 * DAY, True), participants=[]), self.raw(54, self.now - 3 * DAY, True, queue=440)])
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM games")["n"], 11)
        s = self.svc()
        self.assertEqual(len(ladder.path(s)["run"]), 10)
        self.count(1, 0, queue="RANKED_FLEX_SR")
        d = ladder.path(s, "RANKED_FLEX_SR")
        self.assertEqual((d["queues"], len(d["run"]), d["run"][0]["w"]), (["RANKED_SOLO_5x5", "RANKED_FLEX_SR"], 1, 1))

    def test_partida_completa_acha_quem_e_voce(self):
        g = self.raw(1, self.now - DAY, True)
        g["participants"].insert(0, {"participantId": 9, "championId": 1, "stats": {"win": False}})
        ladder.keep(self.db, "eu", [g])
        self.assertEqual(tuple(self.db.one("SELECT champ,win FROM games")), (103, 1))
        ladder.keep(self.db, "outra", [g])                                     # sem ninguém com esse nome, e com mais de uma linha, não chuta
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM games")["n"], 1)

    def test_a_virada_da_temporada_recomeca_a_conta(self):
        old, new = self.season(40, self.now - 120 * DAY, self.now - 60 * DAY), self.season(12, self.now - 30 * DAY, self.now - 3 * DAY, 100)
        ladder.keep(self.db, "eu", [*old, *new, self.raw(200, self.now - 3600 * 5, True)])
        self.count(100, 90, 59 * DAY)
        self.count(*self.tally(new), 2 * DAY)
        r = ladder.path(self.svc())["run"]
        self.assertEqual([k for k, g in enumerate(r) if g["new"]], [40])
        self.assertEqual((r[39]["w"], r[39]["l"]), (100, 90))
        w, l = self.tally(new)
        self.assertEqual((r[40]["w"] + r[40]["l"], r[51]["w"], r[52]["w"], r[52]["l"]), (1, w, w + 1, l))        # a última ainda não estava na contagem do cliente
        self.db.run("DELETE FROM elo WHERE wins=100")
        r = ladder.path(self.svc())["run"]
        self.assertEqual((len(r), r[0]["new"], r[0]["w"] + r[0]["l"]), (13, True, 1))                         # ninguém contou aquela temporada, então ela não entra
        self.db.run("DELETE FROM elo")
        self.db.run("INSERT INTO elo(who,queue,ts,src,tier,div,lp) VALUES('eu','RANKED_SOLO_5x5',?,'opgg','GOLD','II',20)", int(self.now))
        r = ladder.path(self.svc())["run"]
        self.assertEqual((len(r), r[-1]["w"], r[39]["v"]), (53, None, 24 - 16))                               # sem contagem nenhuma, o saldo sai da primeira conhecida

    def test_o_que_o_app_ja_tinha_aparece_com_o_lol_fechado(self):
        for i in range(6):
            self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration) VALUES(?,?,1,104,'JUNGLE',?,420,1800)", f"BR1_{i}", int((self.now - (9 - i) * DAY) * 1000), i % 2)
        self.count(150, 148)
        d = ladder.path(self.svc())
        self.assertEqual((len(d["run"]), d["read"], d["run"][-1]["match"], d["run"][-1]["w"], d["run"][0]["w"] + d["run"][0]["l"]), (6, False, "BR1_5", 150, 293))
        self.assertIsNone(d["run"][0]["kda"])

    def test_a_sincronizacao_mantem_em_dia(self):
        s = service("temporada_sync", sync=False)
        good = s.client.get

        def get(path):
            out = good(path)
            if "/matches?" in path:
                for g in out["games"]["games"]:
                    g.update(self.raw(g["gameId"], g["gameCreation"] / 1000, True))
            return out
        with mock.patch.object(s.client, "get", side_effect=get):
            self.assertIsNone(s.run_now("sync"))
        self.assertEqual(s.db.one("SELECT COUNT(*) n FROM games WHERE who='eu'")["n"], s.db.one("SELECT COUNT(*) n FROM mine")["n"])
        with mock.patch.object(s.gg, "near", return_value=[]) as asked:
            self.assertIsNone(s.run_now("climb"))
        self.assertEqual((asked.call_args.args, ladder.read(s.db, "eu", near=True)), (("BR", "Demo", "BAN"), True))
        s.db.set("climb:eu", dict(s.db.get("climb:eu"), v=ladder.SCAN - 1))
        self.assertFalse(ladder.read(s.db, "eu"))

    # --- o elo das últimas, que o OP.GG anotou ---
    TAKES = {"game_id": {"type": "string"}, "created_at": {"type": "string"}, "region": {}, "lang": {}, "client_app": {},
             "desired_output_fields": {"description": "Select ONLY from fields below.\n\nAvailable fields:\n- data.game_detail.id\n- data.game_detail.participants\n\nServer-injected fields:\n- data.nada"}}

    def deles(self, games, tier=True, takes=None, broken=()):
        """O servidor deles: a lista sem elo, e o detalhe de cada partida com os dez."""
        self.asked, iso = [], lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+09:00", time.gmtime(t + 9 * 3600))

        def send(tool, args):
            self.asked.append((tool, args))
            if tool == "tools/list":
                return json.dumps(self.TAKES if takes is None else takes)
            if tool == "lol_list_summoner_matches":
                return json.dumps({"data": {"game_history": [{"id": f"x{i}", "created_at": iso(ts), "game_length_second": 1700, "game_type": "SOLORANKED", "participants": [
                    {"champion_id": c, "stats": {"result": "WIN" if won else "LOSE"}}]} for i, (ts, c, won, _) in enumerate(reversed(games))][:20]}})
            i = int(args["game_id"][1:])
            if i in broken:
                raise opgg.OpggError("Sem conexão com o OP.GG: caiu")
            _, c, _, v = list(reversed(games))[i]
            t, d, lp = ladder.named(v)
            return json.dumps({"data": {"game_detail": {"participants": [{"champion_id": 900 + k, "tier_info": {"tier": "IRON", "division": 4, "lp": 1}} for k in range(9)]
                                                        + [{"champion_id": c, "tier_info": {"tier": t, "division": 4 - ladder.DIVS.index(d), "lp": lp} if tier else {"tier": None}}]}}})
        return send

    def climbing(self, n, start=1210, late=True):
        """n partidas e o elo anotado em cada uma: [(quando, campeão, venceu, elo)], e onde a conta termina."""
        v, out = start, []
        for i in range(n):
            win = i % 5 < 3
            old, v = v, max(0, v + (21 if win else -19))
            out.append((int(self.now - (n - i) * DAY / 2 - DAY), 100 + i % 7, win, v if late else old))
        return out, v

    def rows(self, games):
        return [[ts, 1700, c, int(won), *ladder.named(v)] for ts, c, won, v in games]

    def test_o_elo_das_ultimas_entra_na_linha_de_pdl(self):
        games, v = self.climbing(30)
        self.count(18, 12, ago=DAY / 2, v=v)
        self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration) VALUES('BR1_1',?,1,103,'MIDDLE',1,400,1800)", int(self.now * 1000))
        s = self.svc(self.lol([]), self.deles(games))
        ladder.climb(s)
        p = ladder.path(s)["points"]
        self.assertEqual([x["v"] for x in p], [g[3] for g in games[-20:]])      # a lista deles vai até a vigésima
        self.assertEqual(self.db.get("climb:eu")["near"], 20)
        detail = [a for t, a in self.asked if t == opgg.DETAIL]
        self.assertEqual((len(detail), detail[0]["game_id"], detail[0]["desired_output_fields"], set(detail[0])), (20, "x0", ["data.game_detail.participants"], {"game_id", "created_at", "region", "lang", "desired_output_fields"}))
        n = len(self.asked)
        ladder.climb(s)
        self.assertEqual(len(self.asked), n)

    def test_so_pergunta_do_que_o_cliente_nao_mostrou(self):
        games, v = self.climbing(20)
        self.count(9, 6, ago=self.now - games[14][0] - 1700 - 60, v=games[14][3])
        self.count(12, 8, ago=.5, v=v)
        self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration) VALUES('BR1_1',?,1,103,'MIDDLE',1,400,1800)", int(self.now * 1000))
        ladder.near(self.svc(None, self.deles(games)))
        self.assertEqual(sum(t == opgg.DETAIL for t, _ in self.asked), 15)

    def test_detalhe_sem_elo_nao_insiste_e_servidor_fora_do_ar_tenta_depois(self):
        games, _ = self.climbing(20)
        self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration) VALUES('BR1_1',?,1,103,'MIDDLE',1,400,1800)", int(self.now * 1000))
        s = self.svc(self.lol([]), self.deles(games, tier=False))
        ladder.climb(s)
        self.assertEqual((sum(t == opgg.DETAIL for t, _ in self.asked), self.db.get("climb:eu")["near"]), (1, 0))
        self.db.run("DELETE FROM cache")
        self.db.run("DELETE FROM kv WHERE k='climb:eu'")
        s = self.svc(self.lol([]), self.deles(games, broken=(6,)))
        for n in range(1, 4):
            ladder.climb(s)
            self.assertEqual((self.db.get("climb:eu")["tries"], ladder.read(self.db, "eu"), ladder.read(self.db, "eu", near=True)), (n, True, n == 3))
        self.assertEqual(sum(t == opgg.DETAIL for t, _ in self.asked), 6 + 3)              # o que já tinha vindo ficou guardado
        self.db.set("riot_id", None)
        self.assertEqual(ladder.near(s), 0)

    def test_elo_anotado_antes_da_partida(self):
        games, v = self.climbing(60, late=False)
        self.count(36, 24, v=v, ago=.5)
        kept, way = ladder.settle(self.db, "eu", self.rows(games))
        self.assertTrue(kept == 60 and way[1] > .95 > way[0])
        p = ladder.path(self.svc())["points"]
        self.assertEqual([x["v"] for x in p], [*(g[3] for g in games), v])
        self.assertTrue(all(x["win"] == (x["delta"] > 0) for x in p[1:-1]))             # a vitória fica com quem ganhou os pontos
        self.assertEqual([x["champ"] for x in p[1:-1]], [g[1] for g in games[:-1]])

    def test_lidas_de_uma_vez_viram_um_ponto(self):
        games, v = self.climbing(40)
        games = [(t, c, w, games[19][3] if 10 <= i <= 19 else x) for i, (t, c, w, x) in enumerate(games)]
        self.count(24, 16, v=v, ago=.5)
        self.assertEqual(ladder.settle(self.db, "eu", self.rows(games))[0], 31)
        p = next(x for x in ladder.path(self.svc())["points"] if x["won"] + x["lost"] > 1)
        self.assertEqual((p["won"], p["lost"], p["champ"]), (6, 4, None))               # dez partidas em um ponto: o saldo está certo e nenhum campeão leva a culpa

    def test_anotacao_de_outra_hora_fica_de_fora(self):
        games, v = self.climbing(50)
        games[21] = (*games[21][:3], games[21][3] - 300)                                 # uma vitória que teria derrubado três divisões
        self.count(30, 20, v=v, ago=.5)
        ladder.settle(self.db, "eu", self.rows(games))
        p = ladder.path(self.svc())["points"]
        self.assertNotIn(games[21][3], [x["v"] for x in p])
        self.assertEqual(sum(x["won"] + x["lost"] for x in p[1:]), 49)

    def test_nao_bate_com_nada(self):
        games, _ = self.climbing(60)
        games = [(t, c, (i * 7) % 11 < 5, 1200 + (i * 37) % 190) for i, (t, c, _, _) in enumerate(games)]
        self.assertEqual(ladder.settle(self.db, "eu", self.rows(games))[0], 0)          # elo que não conversa com os resultados não vai para o gráfico

    def test_pergunta_o_que_a_ferramenta_aceita(self):
        """A lista de ferramentas pode vir em mais de uma parte."""
        gg, asked = opgg.Opgg(self.db, lambda: 6), []

        def post(data, head):
            b = json.loads(data)
            asked.append(b)
            return json.dumps({"result": {"tools": [{"name": "outra"}], "nextCursor": "2"} if not b["params"].get("cursor") else
                               {"tools": [{"name": opgg.DETAIL, "inputSchema": {"properties": {"game_id": {"type": "string"}}}}]}}).encode()
        with mock.patch.object(gg, "_post", side_effect=post):
            self.assertEqual(gg.call("tools/list", {"name": opgg.DETAIL}, 24), {"game_id": {"type": "string"}})
        self.assertEqual([b["method"] for b in asked], ["tools/list"] * 2)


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
