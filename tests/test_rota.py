"""Tudo que muda com a rota: quem é campeão dela, a build que sai só de jogos dela e a busca por campeão e rota.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import time
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária
import test_mesa as table

from fita import builds, config, demo, foes, opgg
from fita.config import Config
from fita.db import DB
from fita.service import Service

import mesa

ROLES, IDS, big = table.ROLES, table.IDS, table.big
MALPHITE, DARIUS, VIKTOR, JINX, AHRI, LEE = 54, 122, 112, 222, 103, 64

# jogos de cada um em cada rota, na proporção de um dia de verdade do OP.GG: o que cada um soma decide quem é da rota
PLAYS = {"TOP": {"Darius": 90000, "Garen": 85000, "Ornn": 60000, "Malphite": 45000, "Yasuo": 16000, "Warwick": 8000, "Swain": 2600, "Riven": 400000},
         "JUNGLE": {"LeeSin": 200000, "Viego": 150000, "Sejuani": 60000, "Amumu": 9000, "Warwick": 15000, "Darius": 5000},
         "MIDDLE": {"Ahri": 200000, "Zed": 160000, "Syndra": 90000, "Yasuo": 50000, "Swain": 4000, "Malphite": 4200},
         "BOTTOM": {"Jinx": 200000, "Caitlyn": 190000, "Ezreal": 100000, "Swain": 5000},
         "UTILITY": {"Leona": 200000, "Lulu": 180000, "Thresh": 100000, "Swain": 16000, "Amumu": 3500, "Pyke": 30000}}
IDS = {**IDS, "Warwick": 19, "Swain": 50}


class Lista(mesa.Gg):
    """O OP.GG com as rotas de PLAYS. Quem joga fora da rota principal vence mais, como o Warwick que abria a lista do topo."""
    LANES = {r: [{"champ": IDS[c], "name": c, "play": n, "win": round(n * (.53 if n < 10000 else .5)), "pick": round(2 * n / sum(l.values()), 2), "ban": .03, "tier": 2, "rank": k + 1, "prev": k + 1} for k, (c, n) in enumerate(l.items())] for r, l in PLAYS.items()}

    def lanes(self):
        return self.LANES

    BEATS = {}                                        # {(rota, campeão): {rival: (jogos, vitórias dele)}}

    def matchup(self, role, me, foe):
        rows = self.BEATS.get((role, me), {})
        self.guides[(role, me)] = [foe]
        return {"counters": [{"champion_id": IDS[c], "play": n, "win": w} for c, (n, w) in rows.items()]}

    def overall(self, role, champ, tier=None):
        return super().overall(role, champ, tier) if champ in self.back else None


def service(name, pool=None, games=(), mastery=None):
    """`games`: as suas partidas, em (campeão, rota, venceu)."""
    c = Config(demo=True)
    c.values = dict(c.values, pool=pool or {}, weights=dict(config.DEFAULTS["weights"]), min_pick=0)
    s = Service(c, DB(Path(table.TMP) / f"rota-{name}.db"), demo.FakeClient(), demo.fake_opgg, mesa.static)
    s.st.refresh()
    s.st.champs.setdefault(IDS["Warwick"], {"id": "Warwick", "name": "Warwick", "tags": ["Fighter", "Tank"], "ap": .5, "st": None})
    s.gg = s.engine.gg = s.engine.lab.gg = s.aram.gg = Lista()
    s.db.set("mastery", {str(IDS[k]): v for k, v in (mastery or {}).items()})
    own = {}
    for champ, role, win in games:
        a = own.setdefault(IDS[champ], {}).setdefault(role, [0, 0])
        a[0] += 1
        a[1] += win
    data = dict(s.engine.data(), own=own)
    s.engine.data = lambda: data
    return s


class Dono(unittest.TestCase):
    """Quem é campeão da rota, e quem só vai lá de vez em quando."""
    def test_quem_e_da_rota(self):
        e = service("dono").engine
        yes = lambda c, r: e.belongs(IDS[c], r)
        self.assertEqual([(c, r) for c, r in (("Swain", "BOTTOM"), ("Swain", "TOP"), ("Swain", "MIDDLE"), ("Darius", "JUNGLE"), ("Malphite", "MIDDLE"), ("Amumu", "UTILITY"), ("Ahri", "TOP")) if yes(c, r)], [])
        self.assertEqual([(c, r) for c, r in (("Swain", "UTILITY"), ("Yasuo", "TOP"), ("Yasuo", "MIDDLE"), ("Warwick", "JUNGLE"), ("Warwick", "TOP"), ("Darius", "TOP"), ("Amumu", "JUNGLE"), ("Pyke", "UTILITY")) if not yes(c, r)], [])

    def test_quem_voce_joga_la_ou_pos_no_conjunto_entra(self):
        e = service("dono2", {"MIDDLE": [MALPHITE]}, [("Swain", "BOTTOM", 1)] * 3 + [("Darius", "JUNGLE", 1)] * 2).engine
        self.assertTrue(e.belongs(MALPHITE, "MIDDLE") and e.belongs(IDS["Swain"], "BOTTOM"))
        self.assertFalse(e.belongs(DARIUS, "JUNGLE"))                                     # duas partidas ainda não fazem dele um campeão seu da selva
        self.assertEqual((e.guest(MALPHITE, "MIDDLE"), e.guest(IDS["Swain"], "BOTTOM")), (0, 0))

    def test_a_lista_so_tem_gente_da_rota(self):
        s = service("lista")
        for role in ROLES:
            for mode in ("equilibrado", "elo", "novo", "meta", "partida", "todos"):
                got = {c["champ"] for c in s.engine.recommend(role, None, mode)["list"]}
                self.assertTrue(got and all(s.engine.belongs(c, role) for c in got), (role, mode))
                self.assertNotIn(DARIUS, got if role == "JUNGLE" else ())
            for anyone in (False, True):
                got = [c["champ"] for c in s.picks.best(role, anyone=anyone, limit=40)["list"]]
                self.assertTrue(got and all(s.engine.belongs(c, role) for c in got), role)
            self.assertTrue(all(s.engine.belongs(c["champ"], role) for c in s.engine.lab.tiers()["roles"][role]))
            self.assertEqual(len(s.engine.lab.everyone(role)), len(PLAYS[role]))          # a Tabela segue com todo mundo

    def test_quem_e_de_outra_rota_na_maioria_dos_jogos_nao_abre_a_lista(self):
        s = service("visita")
        self.assertEqual([round(s.engine.guest(IDS[c], r), 1) for c, r in (("Warwick", "TOP"), ("Warwick", "JUNGLE"), ("Yasuo", "TOP"), ("Darius", "TOP"))], [6.8, 0, 0, 0])     # o Yasuo é visita no topo, mas é comum lá
        l = s.picks.best("TOP", anyone=True, limit=40)["list"]
        ww = next(c for c in l if c["champ"] == IDS["Warwick"])
        self.assertIn("só 35% dos jogos dele são no topo", ww["but"])
        self.assertAlmostEqual(ww["score"], .08 * ww["fit"] + .92 * ww["strength"] - ww["guest"] + ww["rules"], 1)

    def test_a_maestria_vale_onde_voce_joga(self):
        s = service("maos", games=[("Warwick", "JUNGLE", k % 2) for k in range(20)], mastery={"Warwick": 200_000, "Garen": 200_000})
        here = lambda c, r: s.engine.here(IDS[c], r, 200_000)
        self.assertGreater(here("Warwick", "JUNGLE"), 180_000)
        self.assertLess(here("Warwick", "TOP"), 15_000)                                    # os pontos dele são todos da selva
        self.assertEqual(here("Garen", "TOP"), 200_000)                                    # sem partida sua guardada, vale onde todo mundo joga com ele
        mine = s.picks.best("TOP", limit=40)
        self.assertEqual((mine["from_pool"], mine["list"][0]["champ"]), (True, IDS["Garen"]))
        ww = next((c for c in mine["list"] if c["champ"] == IDS["Warwick"]), None)
        self.assertTrue(ww is None or "você joga com ele na selva, não no topo" in ww["but"])

    def test_motivos_da_sua_experiencia(self):
        s = service("motivos", games=[("Garen", "TOP", 1)] * 3 + [("Garen", "TOP", 0)] + [("Darius", "TOP", 1)] + [("Darius", "TOP", 0)] * 4 + [("Ornn", "TOP", 0)], mastery={"Riven": 90_000})
        r = {c["champ"]: c for c in s.picks.best("TOP", limit=40)["list"]}
        self.assertIn("você venceu 3 de 4 partidas com ele no topo", r[IDS["Garen"]]["why"])
        self.assertIn("você venceu só 1 de 5 partidas com ele no topo", r[DARIUS]["but"])
        self.assertFalse([w for w in r[DARIUS]["why"] if "venceu" in w])
        self.assertFalse([w for w in (*r[IDS["Ornn"]]["why"], *r[IDS["Ornn"]]["but"]) if "venceu" in w])         # uma partida não prova nada
        self.assertIn("90 mil pontos de maestria", r[IDS["Riven"]]["why"])
        for c in s.picks.best("TOP", anyone=True, limit=40)["list"]:
            self.assertFalse([w for w in (*c["why"], *c["but"]) if "você venceu" in w or "maestria" in w or "você joga" in w], c)

    def test_a_rota_quando_ninguem_diz(self):
        e = service("palpite", games=[("Swain", "BOTTOM", 1)] * 3).engine
        self.assertEqual([e.spot(IDS[c]) for c in ("Warwick", "Yasuo", "Swain", "Jinx")], ["JUNGLE", "MIDDLE", "BOTTOM", "BOTTOM"])      # o Swain é o seu, de atirador
        self.assertEqual(e.spot(IDS["Yasuo"], (4, 11)), "JUNGLE")                          # com Golpear, só pode ser a selva
        self.assertEqual((e.spot(), e.spot(999999)), (e.main_role(),) * 2)

    def test_as_rotas_de_um_campeao(self):
        l = service("rotas", games=[("Swain", "MIDDLE", 1)]).engine.spots(IDS["Swain"])
        self.assertEqual([x["role"] for x in l], ["UTILITY", "BOTTOM", "MIDDLE", "TOP", "JUNGLE"])
        self.assertAlmostEqual(sum(x["share"] for x in l), 1, 3)
        self.assertEqual([(x["fits"], x["mine"]) for x in l], [(True, [0, 0]), (False, [0, 0]), (False, [1, 1]), (False, [0, 0]), (False, [0, 0])])
        self.assertEqual((l[-1]["n"], l[-1]["share"]), (0, 0))


class Situacao(unittest.TestCase):
    """O mesmo campeão em outra rota é outro inimigo, e outro aliado."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("situacao")

    def test_malphite_de_mago_nao_e_tanque(self):
        ap, ad = [6655, 4645, 3157, 3089], [3068, 3075, 3110, 4401]
        f = self.s.foes
        self.assertEqual((f.nature("Tank", ap), f.nature("Tank", ad), f.nature("Mage", ad), f.nature("Fighter", ad), f.nature("Tank", [])), ("Mage", "Tank", "Tank", "Tank", "Tank"))
        with mock.patch.object(type(f), "usual", lambda self, c, role=None: (ap, 3020) if role == "MIDDLE" else (ad, 3047)):
            top, mid = f.read(MALPHITE, "TOP"), f.read(MALPHITE, "MIDDLE")
        self.assertEqual([(x.cls, x.tank, x.tough) for x in (top, mid)], [("Tank", True, True), ("Mage", False, False)])
        self.assertTrue(mid.burst and not top.burst)
        self.assertGreater(top.ar, mid.ar + 100)
        light = f.read(MALPHITE, "MIDDLE", light=True)                                    # sem perguntar nada, no meio ele já conta como mago
        self.assertEqual((light.cls, light.tank, f.read(MALPHITE, "TOP", light=True).tank), ("Mage" if "Mage" in self.s.st.champs[MALPHITE]["tags"] else "Tank", "Mage" not in self.s.st.champs[MALPHITE]["tags"], True))

    def test_o_pick_muda_com_a_rota_do_inimigo(self):
        ap, ad = ([6655, 4645, 3157, 3089], 3020), ([3068, 3075, 3110, 4401], 3047)
        normal = type(self.s.foes).usual
        def usual(me, c, role=None):
            return (ap if role == "MIDDLE" else ad) if c == MALPHITE else normal(me, c, role)
        def vayne(where):
            l = self.s.picks.best("BOTTOM", JINX, {}, {"BOTTOM": JINX, where: MALPHITE}, {JINX, MALPHITE}, anyone=True, limit=40)["list"]
            return next(c for c in l if c["champ"] == IDS["Vayne"])
        with mock.patch.object(type(self.s.foes), "usual", usual):
            top, mid = vayne("TOP"), vayne("MIDDLE")
        self.assertTrue(any("derrete Malphite" in w for w in top["why"]), top["why"])
        self.assertFalse(any("derrete" in w for w in mid["why"]), mid["why"])
        self.assertGreater(top["rules"], mid["rules"])

    def test_o_aliado_tambem(self):
        me, th = self.s.foes.read(IDS["Ornn"], "TOP", light=True), {"team": [], "n": 0, "magico": .5}
        ally = lambda c, r, tough, magic: SimpleNamespace(champ=c, role=r, tough=tough, front=tough, magic=magic, phys=1 - magic)
        rest = [ally(JINX, "BOTTOM", False, 0), ally(LEE, "JUNGLE", False, 0)]
        need = lambda malph: [t for _, t in self.s.picks.needs(me, [*rest, malph], th)]
        self.assertIn("falta uma linha de frente no seu time", need(ally(MALPHITE, "MIDDLE", False, 1)))         # ele foi de mago: ainda falta quem aguente
        self.assertNotIn("falta uma linha de frente no seu time", need(ally(MALPHITE, "TOP", True, 1)))


class BuildDaRota(unittest.TestCase):
    """A build sai só de jogos daquela rota."""
    @classmethod
    def setUpClass(cls):
        c = Config(demo=True)
        c.values = dict(c.values, elo="")
        cls.s = Service(c, old.fresh("builds-rota")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        cls.s.st.refresh()

    def test_malphite_e_tanque_no_topo_e_mago_no_meio(self):
        st, tank = self.s.st, self.s.engine.tankiness
        top, mid = (self.s.builds.view(MALPHITE, r) for r in ("TOP", "MIDDLE"))
        self.assertTrue(top["options"] and mid["options"])
        self.assertGreater(min(tank(o["full"][:3]) for o in top["options"]), max(tank(o["full"][:3]) for o in mid["options"]))
        self.assertTrue(all("SpellDamage" in st.items[i]["tags"] for o in mid["options"] for i in o["items"]))
        self.assertEqual((top["rare"], mid["rare"], top["home"], mid["home"]), (0, 0, "TOP", "TOP"))
        self.assertNotEqual({tuple(o["page"][0]) for o in top["options"]}, {tuple(o["page"][0]) for o in mid["options"]})
        quick = {r: self.s.builds.quick(MALPHITE, r) for r in ROLES}                      # a que vai no segundo da confirmação também
        self.assertGreater(tank(quick["TOP"]["full"][:3]), tank(quick["MIDDLE"]["full"][:3]))
        self.assertEqual([quick[r] for r in ("JUNGLE", "BOTTOM", "UTILITY")], [None] * 3)

    def test_rota_em_que_ninguem_joga_fica_vazia(self):
        """Antes o app pegava emprestada a build da rota mais comum."""
        for champ, role in ((MALPHITE, "JUNGLE"), (JINX, "TOP"), (AHRI, "UTILITY"), (999999, "TOP")):
            v = self.s.builds.view(champ, role, DARIUS, [DARIUS])
            self.assertEqual((v["options"], v["goes"], v["from"], v["rare"]), ([], None, None, 0), (champ, role))
        self.assertEqual(self.s.builds.view(JINX, "TOP")["home"], "BOTTOM")
        with self.assertRaisesRegex(RuntimeError, "Ninguém joga com Jinx no topo no OP.GG"):
            self.s.draft.send(JINX, "TOP")

    def test_so_conta_a_partida_sua_daquela_rota(self):
        full = self.s.builds.view(MALPHITE, "TOP")["options"][0]["items"]
        rows = [{"champ": MALPHITE, "role": r, "win": w, "data": {"items": full}} for r, w in (("TOP", 1), ("TOP", 0), ("MIDDLE", 1), ("MIDDLE", 1))]
        with mock.patch.object(self.s.engine, "data", lambda d=self.s.engine.data(): dict(d, me=rows)), mock.patch.object(self.s.engine, "my_vector", lambda role=None: {"vec": [0.] * 9, "games": 0}):
            got = [self.s.builds.flavor([{"items": full, "full": full, "path": None, "tags": []}], MALPHITE, r)[0]["mine"] for r in ("TOP", "MIDDLE", "JUNGLE")]
        self.assertEqual(got, [[2, 1], [2, 2], None])


def summary(play=400, rune=8010, items=(3078, 3071, 6333), spells=(4, 12), start=(1055, 2003)):
    """O resumo de um campeão em uma rota, como o OP.GG manda."""
    x = lambda ids: {"ids": list(ids), "play": play, "win": play // 2, "pick_rate": .5}
    return {"core_items": x(items), "boots": x([3047]), "starter_items": x(start), "summoner_spells": x(spells), "skill_masteries": x("QEW"), "fourth_items": [x([3053])], "fifth_items": [], "sixth_items": [],
            "skills": {"order": list("QWEQQRQEQEREEWW"), "play": play, "win": play // 2},
            "runes": {"primary_page_id": 8000, "primary_rune_ids": [rune, 9111, 9105, 8299], "secondary_page_id": 8400, "secondary_rune_ids": [8473, 8451], "stat_mod_ids": [5008, 5008, 5001], "play": play, "win": play // 2}}


class QuaseNinguem(unittest.TestCase):
    """O campeão que o OP.GG não lista na rota: vale perguntar por ele, e desconfiar da resposta."""
    def setUp(self):
        self.s = big(f"raro-{self._testMethodName}")
        self.answers = {}
        self.s.gg.overall = lambda role, champ, tier=None: self.answers.get((role, tier))
        self.s.aram.name = lambda c: "Jinx"
        self.home = next(r for r in ROLES if any(c["champ"] == JINX for c in self.s.gg.base()[r]))

    def look(self, role):
        self.s.builds.memo.clear()
        return self.s.builds.view(JINX, role)

    def test_poucos_jogos_valem_com_aviso(self):
        self.answers = {("TOP", None): summary(34), (self.home, None): summary(9000, 8008, (3031, 3094, 3036), (4, 7))}
        v = self.look("TOP")
        self.assertEqual((v["rare"], v["home"], v["options"][0]["items"]), (34, self.home, [3078, 3071, 6333]))
        self.assertEqual((v["options"][0]["runes"]["n"], v["options"][0]["spells"]), (34, [4, 12]))

    def test_com_quase_nada_abre_para_todos_os_elos(self):
        self.answers = {("TOP", None): summary(builds.FEW - 1), ("TOP", "all"): summary(210)}
        self.assertEqual(self.look("TOP")["rare"], 210)
        self.answers.pop(("TOP", "all"))
        v = self.look("TOP")
        self.assertEqual((v["rare"], v["options"]), (0, []))

    def test_resposta_de_outra_rota_nao_entra(self):
        home = summary(9000, 8008, (3031, 3094, 3036), (4, 7))
        cases = {"igual à da rota principal": ("TOP", home), "com Golpear fora da selva": ("TOP", summary(spells=(4, 11))), "sem Golpear na selva": ("JUNGLE", summary()),
                 "começo de suporte no topo": ("TOP", summary(start=(2003, 2003))), "começo comum no suporte": ("UTILITY", summary())}
        for why, (role, o) in cases.items():
            self.answers = {(self.home, None): home, (role, None): o, (role, "all"): o}
            v = self.look(role)
            self.assertEqual((v["options"], v["rare"]), ([], 0), why)
        for role, o in (("JUNGLE", summary(spells=(4, 11))), ("UTILITY", summary(start=(3865, 2003, 2003)))):
            self.answers = {(self.home, None): home, (role, None): o}
            self.assertEqual(self.look(role)["rare"], 400, role)

    def test_guia_de_outra_rota_e_recusado(self):
        for said, want in (("top", True), (None, True), ("mid", False)):
            gg = opgg.Opgg(DB(Path(table.TMP) / f"guia-{said}.db"), 12, send=lambda tool, args: json.dumps({"data": {"rune_pages": []}, "counters": [], **({"position": said} if said else {})}))
            self.assertEqual(gg.matchup("TOP", "Darius", "Garen") is not None, want, said)


class ForaDoAr(unittest.TestCase):
    """O OP.GG caiu e o que está guardado já venceu: a lista sai do guardado, sem insistir a cada campeão."""
    def setUp(self):
        c = Config(demo=True)
        self.s = Service(c, old.fresh(f"foradoar-{self._testMethodName}")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.ask = lambda: [self.s.picks.best(r, foe, {}, {r: foe}, {foe}, anyone=True)["list"] for r, foe in (("TOP", DARIUS), ("MIDDLE", 238))]
        self.first = self.ask()
        self.s.db.run("UPDATE cache SET ts=ts-?", 30 * 3600)
        self.s.gg.mem.clear()
        self.tries = Counter()
        self.s.gg.send = self.fall

    def fall(self, tool, args):
        self.tries[tool + json.dumps(args, sort_keys=True)] += 1
        raise opgg.OpggError("Sem conexão com o OP.GG: caiu")

    def test_uma_tentativa_por_pergunta(self):
        self.assertEqual([[c["champ"] for c in l] for l in self.ask()], [[c["champ"] for c in l] for l in self.first])
        self.assertTrue(self.tries)
        self.assertEqual(set(self.tries.values()), {1})
        self.ask()
        self.assertEqual(set(self.tries.values()), {1})
        with mock.patch.object(opgg, "DOWN", 0):                                           # passado um minuto, tenta de novo
            self.s.gg.lanes()
        self.assertEqual(max(self.tries.values()), 2)

    def test_na_selecao_tambem(self):
        with self.s.gg.rush("ja"):
            self.assertTrue(all(self.ask()))
        for _ in range(100):
            if not self.s.gg.busy:
                break
            time.sleep(.02)
        self.assertLessEqual(max(self.tries.values()), 1)

    def test_pedir_agora_insiste(self):
        self.ask()
        self.s.gg.fresh_after = time.time() + 1                                            # o botão Atualizar agora
        self.s.gg.lanes()
        self.assertEqual(max(self.tries.values()), 2)


class SemRota(unittest.TestCase):
    """Fila em que o cliente não diz a rota: quem diz é o campeão confirmado, e o Golpear."""
    def setUp(self):
        self.fake = demo.FakeClient()
        c = Config(demo=True)
        self.s = Service(c, old.fresh(f"semrota-{self._testMethodName}")[0], self.fake, demo.fake_opgg, demo.static)
        self.s.st.refresh()

    def seat(self, champ, spells):
        good = self.fake.champ_select()
        me = good["localPlayerCellId"]
        mine = [dict(p, assignedPosition="", championId=champ if p["cellId"] == me else 0, championPickIntent=0, spell1Id=spells[0], spell2Id=spells[1]) if p["cellId"] == me else dict(p, assignedPosition="", championId=0, championPickIntent=0) for p in good["myTeam"]]
        acts = [[{"actorCellId": me, "type": "pick", "championId": champ, "completed": True, "isInProgress": False, "id": 1}]]
        return dict(good, myTeam=mine, actions=acts, theirTeam=[])

    def test_a_rota_vem_do_campeao(self):
        for champ, spells, want in ((JINX, (4, 7), "BOTTOM"), (MALPHITE, (4, 12), "TOP"), (MALPHITE, (4, 11), "JUNGLE")):
            s = self.seat(champ, spells)
            self.s.draft._key = None
            self.s.draft.update(s)
            self.assertEqual((self.s.draft.now["role"], self.s.draft.now["guessed_role"]), (want, True), (champ, spells))


class Busca(unittest.TestCase):
    """O que a aba Builds pergunta ao app."""
    setUpClass, tearDownClass = classmethod(table.ServidorNovo.setUpClass.__func__), classmethod(table.ServidorNovo.tearDownClass.__func__)
    call, go = old.Servidor.call, table.ServidorNovo.go

    def test_rotas_do_campeao(self):
        code, r = self.go(f"/api/spots?champ={MALPHITE}")
        self.assertEqual((code, [x["role"] for x in r["spots"][:2]], [x["n"] > 0 for x in r["spots"]]), (200, ["TOP", "MIDDLE"], [True, True, False, False, False]))
        self.assertGreater(r["spots"][0]["share"], .9)

    def test_os_que_voce_mais_joga(self):
        l = self.go("/api/spots")[1]["mine"]
        self.assertTrue(l and len(l) <= 8 and all(x["n"] >= x["w"] >= 0 and x["role"] in ROLES for x in l))
        self.assertEqual([x["n"] for x in l], sorted((x["n"] for x in l), reverse=True))

    def test_a_build_segue_a_rota_pedida(self):
        got = {r: self.go(f"/api/builds?champ={MALPHITE}&role={r}")[1] for r in ("TOP", "MIDDLE", "JUNGLE")}
        self.assertEqual([len(got[r]["options"]) > 0 for r in got], [True, True, False])
        self.assertNotEqual(got["TOP"]["options"][0]["items"], got["MIDDLE"]["options"][0]["items"])
        self.assertEqual(self.go(f"/api/builds?champ={MALPHITE}")[1]["role"], "TOP")       # sem rota, vale a mais comum dele, e não a que você mais joga
        self.assertEqual(self.go(f"/api/card?champ={MALPHITE}&role=JUNGLE")[0], 200)


if __name__ == "__main__":
    unittest.main()
