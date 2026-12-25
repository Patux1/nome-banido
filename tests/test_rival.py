"""O rival da rota manda no começo da build. E o que o seu time muda nela, os picks que contam quem ainda pode cair e a opinião da IA sobre o campeão.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import math
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária
import test_mesa as table
import test_rota as lane

from fita import ai, builds, demo, foes, opgg, picks
from fita.config import Config
from fita.service import Service
from fita.tailor import Tailor

import mesa
import real

ROLES, IDS, big = table.ROLES, lane.IDS, table.big
DARIUS, VLADIMIR, GAREN, MALPHITE, ORNN = (IDS[c] for c in ("Darius", "Vladimir", "Garen", "Malphite", "Ornn"))

# contra o Vladimir o Darius abre de outro jeito: outra runa, outro primeiro item, outra bota, outro começo, outro feitiço e outra ordem de habilidades
CONTRA = """P 8000+8400=400/200 8000+8300=1600/800
R 8000:8010,9111,9105,8299+8400:8473,8451|5005,5008,5001=400/200 8000:8005,9111,9104,8014+8300:8304,8347|5005,5005,5001=1600/800
C 3053,6631,6333=900/465 6631,3053,6333=400/204 3078,3053,6333=100/49
S1 6631=1400/710 3078=400/196 3071=200/100
S2 3053=1200/610 6333=300/150 3742=20/10
S3 6333=700/360 3053=300/150
S4 3065=200/104
B 3111=1500/765 3047=300/148
L 6631=1400/710 3053=1200/600
T 1086,2003=160/82 1055,2003=20/10
F 4,12=1500/760 4,6=300/148
K W,Q,E=1500/760 Q,E,W=300/148"""


class Duelo(mesa.Gg):
    """O OP.GG em que a build muda contra um rival só."""
    VS = {("Darius", "Vladimir"): CONTRA}

    def matchup(self, role, mine, foe):
        t = self.VS.get((mine, foe)) or (mesa.MINE[self.back[mine]][1] if self.back[mine] in mesa.MINE and mesa.MINE[self.back[mine]][0] == role else None)
        return real.guide(t, [(GAREN, 3000), (ORNN, 2000)]) if t else super().matchup(role, mine, foe)


def service(name, gg=Duelo, **cfg):
    s = big(name, **cfg)
    s.gg = s.engine.gg = s.engine.lab.gg = s.aram.gg = gg()
    return s


class Soma(unittest.TestCase):
    """A conta que separa o que fazem contra ele do que fazem contra os outros."""
    def test_sem_rival_nada_muda(self):
        rows = builds.merge({1: [600, 300], 2: [400, 200]})
        self.assertEqual([(r["there"], r["usual"], r["turn"]) for r in rows.values()], [(.6, .6, 0), (.4, .4, 0)])

    def test_a_comparacao_e_com_os_outros_rivais(self):
        r = builds.merge({1: [1000, 500], 2: [400, 200]}, {1: [100, 50], 2: [300, 150]})           # contra os outros, 900 e 100
        self.assertAlmostEqual(r[2]["usual"], .1)
        self.assertAlmostEqual(r[2]["there"], (120 * .1 + 300) / 520)
        self.assertGreater(r[2]["turn"], 1.4)
        self.assertLess(r[1]["turn"], -.7)
        self.assertAlmostEqual(r[2]["share"], 400 / 1400)

    def test_meia_duzia_de_jogos_nao_vira_a_mesa(self):
        r = builds.merge({1: [905, 450], 2: [110, 55]}, {1: [5, 2], 2: [10, 5]})
        self.assertLess(r[2]["there"], .2)
        self.assertLess(r[2]["turn"], .4)

    def test_o_comeco_tem_poucos_jogos_guardados_e_vale_assim_mesmo(self):
        general, duel = {1: [100, 50], 2: [100, 50]}, {1: [5, 2], 2: [45, 22]}
        few, many = (builds.merge(general, duel, k)[2]["there"] for k in ("slots", "start"))
        self.assertGreater(many, few + .05)


class MaisJogadas(unittest.TestCase):
    """As primeiras da lista são as do confronto. As outras continuam lá, sem se misturar com ele."""
    @classmethod
    def setUpClass(cls):
        cls.s = service("mais-jogadas")

    def look(self, foe=None):
        return self.s.builds.stats(DARIUS, "TOP", foe)

    def test_a_do_confronto_abre_a_lista(self):
        a, b, *rest = self.look(VLADIMIR)
        self.assertEqual((a["id"], a["title"], b["id"], b["title"]), ("popular", "Mais jogada contra Vladimir", "vence", "Maior vitória contra Vladimir"))
        self.assertEqual((a["page"][0][1], a["items"][0], a["boots"], a["start"], sorted(a["spells"]), a["skills"]), (8005, 3053, 3111, [1086, 2003], [4, 12], ["W", "Q", "E"]))
        self.assertEqual(a["items"], [3053, 6631, 6333])                                    # na ordem em que compram contra ele
        self.assertEqual(a["shards"], [5005, 5005, 5001])

    def test_a_geral_nao_leva_nada_do_rival(self):
        """Ela se apresenta como a da rota, sem olhar o rival: bota, começo e feitiços também têm que ser os da rota."""
        o = next(o for o in self.look(VLADIMIR) if o["id"] == "geral")
        plain = self.look()[0]
        self.assertEqual((o["title"], plain["title"]), ("Mais popular na rota", "Mais popular"))
        self.assertEqual((o["items"], o["boots"], o["start"], sorted(o["spells"]), o["skills"], o["page"][0][1]), ([3078, 3053, 6333], 3047, [1055, 2003], [4, 6], ["Q", "E", "W"], 8010))
        for k in ("items", "boots", "start", "spells", "skills", "page", "shards"):
            self.assertEqual(o[k], plain[k], k)

    def test_contra_quem_nao_muda_nada_as_duas_viram_uma(self):
        l = self.look(GAREN)
        self.assertEqual((l[0]["title"], l[0]["items"], l[0]["boots"]), ("Mais jogada contra Garen", [3078, 3053, 6333], 3047))
        self.assertIn("mais popular na rota", l[0]["tags"])
        self.assertNotIn("geral", [o["id"] for o in l])

    def test_confronto_com_poucos_jogos_nao_abre_a_lista(self):
        few = CONTRA.replace("1600/800", "50/25").replace("400/200", "30/15")
        with mock.patch.dict(Duelo.VS, {("Darius", "Vladimir"): few}):
            self.s.builds.memo.clear()
            self.addCleanup(self.s.builds.memo.clear)
            v = self.s.builds.view(DARIUS, "TOP", VLADIMIR, [VLADIMIR])
        self.assertEqual((v["duel"], v["shift"]), (80, []))
        self.assertEqual(next(o for o in v["options"] if o["group"] == "numeros")["title"], "Mais popular")

    def test_nenhum_id_nem_build_repetidos(self):
        for foe in (None, VLADIMIR, GAREN):
            l = self.look(foe)
            self.assertEqual(len({o["id"] for o in l}), len(l))
            self.assertLessEqual(len(l), 9)
            for o in l:
                self.assertTrue(len(o["items"]) == 3 and len(set(o["full"])) == len(o["full"]) and o["runes"]["n"], o["title"])

    def test_o_que_muda(self):
        v = self.s.builds.view(DARIUS, "TOP", VLADIMIR, [VLADIMIR])
        rows = {(x["what"], x["slot"], tuple(x["ids"])): x for x in v["shift"]}
        self.assertEqual(v["duel"], 2000)
        self.assertIn(("bota", 0, (3111,)), rows)
        self.assertIn(("item", 1, (6631,)), rows)
        self.assertIn(("runa", 0, (8005,)), rows)
        self.assertTrue(rows[("runa", 0, (8005,))]["key"] and not rows[("runa", 0, (8014,))]["key"])
        self.assertIn(("feitico", 0, (4, 12)), rows)
        b = rows[("bota", 0, (3111,))]
        self.assertAlmostEqual(b["here"], 1500 / 1800, 3)
        self.assertAlmostEqual(b["usual"], 2700 / 7000, 3)
        self.assertGreater(rows[("feitico", 0, (4, 12))]["here"], rows[("feitico", 0, (4, 12))]["usual"])      # um só, e é o que passam a fazer
        self.assertEqual(len([k for k in rows if k[0] in ("feitico", "inicio")]), 2)
        self.assertEqual(self.s.builds.view(IDS["Mordekaiser"], "TOP", GAREN, [GAREN])["shift"], [])      # quem faz a mesma build contra todo mundo não tem o que mostrar
        self.assertEqual(self.s.builds.view(DARIUS, "TOP")["shift"], [])
        force = [abs(math.log((x["here"] + .02) / (x["usual"] + .02))) * math.sqrt(max(x["here"], x["usual"])) for x in v["shift"]]
        self.assertEqual(force, sorted(force, reverse=True))

    def test_os_recortes_de_elo_so_tem_o_elo(self):
        """"Só com jogos desse elo" vale para a bota, o começo, os feitiços e as habilidades."""
        o = lane.summary(5000, 8010, (3078, 3742, 3053), (4, 14), (1086, 2003))
        with mock.patch.object(self.s.gg, "overall", lambda role, champ, tier=None: o if tier == "master_plus" else None):
            self.s.builds.memo.clear()
            self.addCleanup(self.s.builds.memo.clear)
            top = next(x for x in self.s.builds.stats(DARIUS, "TOP", VLADIMIR) if x["id"] == "mestre")
        self.assertEqual((top["items"], top["boots"], top["start"], top["spells"], top["skills"]), ([3078, 3742, 3053], 3047, [1086, 2003], [4, 14], ["Q", "E", "W"]))
        self.assertEqual(top["order"], list("QWEQQRQEQEREEWW"))

    def test_so_os_itens_de_alguem(self):
        """A leitura de um inimigo usa a mesma função, sem mesa nenhuma. A ordem do resumo aqui não bate com a de maximizar."""
        o = dict(lane.summary(5000), skill_masteries={"ids": ["E", "Q", "W"], "play": 5000, "win": 2500, "pick_rate": .5})
        self.assertEqual(self.s.builds.from_overall(None, o)[2]["items"], [3078, 3071, 6333])


class SobMedida(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = service("rival-medida")

    def made(self, foe=VLADIMIR, theirs=(), **kw):
        return self.s.tailor.build(DARIUS, "TOP", foe, [foe, *theirs], **kw)

    def test_o_comeco_segue_o_confronto(self):
        a, b = self.made(), self.made(GAREN)
        self.assertEqual((a["boots"], b["boots"], a["page"][0][1], b["page"][0][1]), (3111, 3047, 8005, 8010))
        self.assertIn(a["items"][0], (6631, 3053))
        self.assertEqual((b["items"][0], a["start"], sorted(a["spells"]), a["skills"]), (3078, [1086, 2003], [4, 12], ["W", "Q", "E"]))
        self.assertIn("contra Vladimir (contra os outros rivais, ", a["rune_why"])
        self.assertIn("fazem contra Vladimir (contra os outros rivais, ", a["why"][3111])
        self.assertTrue(any("como 1º item contra Vladimir" in w or "como 2º item contra Vladimir" in w for w in a["why"].values()), a["why"])
        self.assertFalse(any("contra os outros rivais" in w for w in (*b["why"].values(), b["rune_why"])))

    def test_o_fim_da_build_e_do_time_inteiro(self):
        """Do quarto item em diante o rival é um inimigo como os outros: contra dois times diferentes, a parte de trás muda mais que a da frente."""
        ad, ap = ([IDS[c] for c in l.split()] for l in ("Viego Yasuo Jinx Leona", "Amumu Ahri Ziggs Morgana"))
        a, b = self.made(theirs=ad), self.made(theirs=ap)
        self.assertEqual(a["boots"], b["boots"])
        self.assertEqual((a["page"][0][1], b["page"][0][1]), (8005, 8005))
        stat = lambda o, k: sum(self.s.st.stat(i, k) >= 20 for i in o["full"][2:])
        self.assertGreater(stat(a, "ar"), stat(b, "ar"))
        self.assertGreater(stat(b, "mr"), stat(a, "mr"))

    def test_item_que_quase_ninguem_faz_cedo_perde_pontos(self):
        rows = {1: {"n": 5000, "share": .5, "there": .5}, 2: {"n": 20, "share": .002, "there": .002}, 3: {"n": 1500, "share": .15, "there": .15}}
        self.assertEqual((Tailor.odd(rows, 1, 1), Tailor.odd(rows, 3, 1)), (0, 0))
        self.assertGreater(Tailor.odd(rows, 2, 1), 3)
        self.assertGreater(Tailor.odd(rows, 99, 1), 3)                                      # nem aparece na lista
        self.assertEqual((Tailor.odd(rows, 2, 4), Tailor.odd({1: {"n": 100, "share": 1., "there": 1.}}, 2, 1)), (0, 0))      # tarde pode, e amostra pequena não prova nada

    def test_o_habito_perde_forca_ao_longo_da_build(self):
        rows = {1: {"turn": .7}, 2: {"turn": -.7}, 3: {"turn": 9.}}
        got = [Tailor.habit(rows, 1, n) for n in range(1, 7)]
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertAlmostEqual(Tailor.habit(rows, 2, 1), -got[0])
        self.assertAlmostEqual(Tailor.habit(rows, 3, 1), 3.2)                               # tem teto
        self.assertEqual((got[5], Tailor.habit(rows, 7, 1)), (0, 0))

    def test_quanto_o_rival_pesa_em_cada_rota(self):
        """No topo e no meio ele é quase tudo no primeiro item. Na selva não, e embaixo são dois."""
        foe = lambda role, l, me: {f.role: f.near for f in self.s.foes.team([IDS[c] for c in l.split()], 1, IDS[me], role=role)}
        five = "Garen LeeSin Ahri Jinx Leona"
        self.assertEqual(foe("TOP", five, "Garen"), {"TOP": 6., "JUNGLE": 1., "MIDDLE": 1., "BOTTOM": 1., "UTILITY": 1.})
        self.assertEqual(foe("JUNGLE", five, "LeeSin")["JUNGLE"], 1.4)
        self.assertEqual([foe("BOTTOM", five, "Jinx")[r] for r in ("BOTTOM", "UTILITY", "TOP")], [2.5, 2., 1.])
        self.assertEqual([foe("UTILITY", five, "Leona")[r] for r in ("BOTTOM", "UTILITY", "MIDDLE")], [2., 2.5, 1.])
        late = {f.role: f.near for f in self.s.foes.team([IDS[c] for c in five.split()], 4, GAREN, role="TOP")}
        self.assertEqual(set(late.values()), {1.})


class QuemAguenta(unittest.TestCase):
    """A classe da ficha engana: quem aguenta é medido pela build."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("aguenta")

    def read(self, champ, role, items, boots=3047):
        with mock.patch.object(type(self.s.foes), "usual", lambda me, c, r=None: (items, boots)):
            f = self.s.foes.read(IDS[champ], role)
        return f.tough, f.front

    def test_pela_build(self):
        self.assertEqual(self.read("Kayn", "JUNGLE", [6698, 3142, 6694], 3158), (False, False))       # lutador na ficha, assassino na partida
        self.assertEqual(self.read("Yasuo", "MIDDLE", [3153, 3031, 3046], 3006), (False, False))
        self.assertEqual(self.read("Thresh", "UTILITY", [3190, 3109, 3050]), (True, True))             # suporte na ficha, e é ele que fica na frente
        self.assertEqual(self.read("Ornn", "TOP", [3068, 3075, 6665]), (True, True))
        self.assertEqual(self.read("Lulu", "UTILITY", [3504, 6616, 3107], 3158), (False, False))

    def test_sem_build_vale_a_classe(self):
        light = lambda c, r: (lambda f: (f.tough, f.front))(self.s.foes.read(IDS[c], r, light=True))
        self.assertEqual([light(c, r) for c, r in (("Ornn", "TOP"), ("Garen", "TOP"), ("Jinx", "BOTTOM"))], [(True, True), (True, True), (False, False)])


class SeuTime(unittest.TestCase):
    """O seu time também muda a build: quem fica na frente, de que tipo é o dano de vocês, quem já corta cura."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("seu-time")

    def me(self, champ, role, how, ours):
        return self.s.tailor.company(self.s.tailor.me(IDS[champ], role, how), [self.s.foes.read(IDS[c], r) for r, c in ours.items()])

    def test_ninguem_na_frente(self):
        soft = {"JUNGLE": "Khazix", "MIDDLE": "Ahri", "BOTTOM": "Jinx", "UTILITY": "Lulu"}
        hard = {"JUNGLE": "Sejuani", "MIDDLE": "Ahri", "BOTTOM": "Jinx", "UTILITY": "Leona"}
        a, b, plain = self.me("Darius", "TOP", "lutador", soft), self.me("Darius", "TOP", "lutador", hard), self.s.tailor.me(DARIUS, "TOP", "lutador")
        self.assertEqual((a.alone, b.alone, sorted(b.front)), (True, False, sorted([IDS["Sejuani"], IDS["Leona"]])))
        self.assertGreater(a.body, plain.body)
        self.assertLess(b.body, plain.body)
        self.assertLess(a.off, plain.off)
        carry = self.me("Jinx", "BOTTOM", "critico", {"TOP": "Fiora", "JUNGLE": "Khazix", "MIDDLE": "Ahri", "UTILITY": "Lulu"})
        self.assertEqual((carry.alone, carry.body), (False, self.s.tailor.me(IDS["Jinx"], "BOTTOM", "critico").body))      # atirador não vira tanque por causa disso

    def test_dano_de_um_tipo_so(self):
        ad = self.me("Jinx", "BOTTOM", "critico", {"TOP": "Darius", "JUNGLE": "LeeSin", "MIDDLE": "Zed", "UTILITY": "Pyke"})
        mix = self.me("Jinx", "BOTTOM", "critico", {"TOP": "Mordekaiser", "JUNGLE": "Amumu", "MIDDLE": "Ahri", "UTILITY": "Morgana"})
        self.assertGreater(ad.same, .9)
        self.assertLess(mix.same, .5)
        theirs = [IDS[c] for c in "Garen Viego Ahri Caitlyn Leona".split()]
        ours = lambda l: dict(zip(("TOP", "JUNGLE", "MIDDLE", "UTILITY"), (IDS[c] for c in l.split())))
        a, b = (self.s.tailor.build(IDS["Jinx"], "BOTTOM", IDS["Caitlyn"], theirs, ours=ours(l)) for l in ("Darius LeeSin Zed Pyke", "Mordekaiser Amumu Ahri Morgana"))
        pen = lambda o: next((n for n, i in enumerate(o["full"]) if self.s.st.stat(i, "arpen") >= 25), 9)
        self.assertLessEqual(pen(a), pen(b))
        self.assertTrue(any("o seu time só causa dano físico, e eles vão comprar armadura" in w for w in a["why"].values()), a["why"])
        self.assertFalse(any("o seu time só causa dano" in w for w in b["why"].values()))

    def test_quem_ja_corta_cura(self):
        th = self.s.tailor.threats([IDS[c] for c in "DrMundo Olaf Vladimir Draven Soraka".split()])
        cut = lambda ours: next(p for p, t, _ in self.s.tailor.replies(3033, th, self.me("Jinx", "BOTTOM", "critico", ours)) if "cura" in t)
        with mock.patch.object(type(self.s.foes), "usual", lambda me, c, r=None: ([3165, 6653, 3157], 3020) if c == IDS["Ahri"] else ([], None)):
            has = cut({"MIDDLE": "Ahri", "UTILITY": "Lulu"})
        self.assertLess(has, cut({"MIDDLE": "Syndra", "UTILITY": "Lulu"}))

    def test_com_um_so_na_mesa_nao_diz_nada(self):
        a, b = self.me("Darius", "TOP", "lutador", {"MIDDLE": "Ahri"}), self.s.tailor.me(DARIUS, "TOP", "lutador")
        self.assertEqual((a.body, a.off, a.alone, a.front), (b.body, b.off, False, None))

    def test_o_jeito_de_jogar_completa_o_time(self):
        """Malphite no topo joga de tanque e de mago. Sem ninguém na frente vai de tanque; com a frente cheia e só dano físico, de mago."""
        t = self.s.tailor
        d = t.svc.builds.data(MALPHITE, "TOP")
        rows = t.svc.builds.tables(d)
        ways, pick = t.styles(rows, MALPHITE), lambda ours: t.way(MALPHITE, "TOP", rows, t.styles(rows, MALPHITE), [self.s.foes.read(IDS[c], r) for r, c in ours.items()])
        self.assertEqual({k for k, x in ways if x >= .12}, {"tanque", "mago"})
        self.assertEqual(pick({}), ("tanque", None))                                       # sem time, vale o mais jogado
        self.assertEqual(pick({"JUNGLE": "Khazix", "MIDDLE": "Zed", "BOTTOM": "Jinx", "UTILITY": "Lulu"})[0], "tanque")
        how, why = pick({"JUNGLE": "Sejuani", "MIDDLE": "Zed", "BOTTOM": "Jinx", "UTILITY": "Thresh"})
        heavy = {"JUNGLE": "JarvanIV", "MIDDLE": "Zed", "BOTTOM": "Jinx", "UTILITY": "Pyke"}
        with mock.patch.object(type(self.s.foes), "usual", lambda me, c, r=None: ([], None)):
            how, why = pick(dict(heavy, UTILITY="Leona")) if how == "tanque" else (how, why)
        self.assertIn(how, ("mago", "tanque"))
        o = t.build(MALPHITE, "TOP", DARIUS, [DARIUS], how="mago")
        self.assertEqual((o["how"], o["turn"]), ("mago", None))                            # quando é você que pede, não precisa de motivo

    def test_so_conta_o_time_da_partida_aberta(self):
        """A aba Builds abre com qualquer campeão: o time da seleção só vale para o que você está escolhendo, e só com quem já confirmou."""
        x, t = self.s.seats, self.s.tailor
        self.addCleanup(x.now.update, me=None, ours={}, theirs={}, firm=[])
        self.addCleanup(x.now.pop, "firm", None)
        x.now.update(me="TOP", ours={"TOP": DARIUS, "MIDDLE": IDS["Ahri"], "BOTTOM": IDS["Jinx"]}, firm=[IDS["Ahri"]])
        self.assertEqual(t.mates(DARIUS), {"MIDDLE": IDS["Ahri"]})
        self.assertEqual(t.mates(GAREN), {})
        x.now.pop("firm")                                                                  # com o jogo aberto, todos já confirmaram
        self.assertEqual(t.mates(DARIUS), {"MIDDLE": IDS["Ahri"], "BOTTOM": IDS["Jinx"]})


class QuemAindaPodeCair(unittest.TestCase):
    """Sem o rival na mesa: ban e pick tiram gente dela."""
    BEATS = {("TOP", "Garen"): {"Darius": (9000, 4950), "Ornn": (3000, 1500), "Malphite": (3000, 1530)},      # o que o Garen faz contra cada um
             ("TOP", "Darius"): {"Garen": (9000, 4050), "Ornn": (6000, 3300), "Malphite": (4000, 2120), "Riven": (5000, 2500)}}

    def setUp(self):
        self.s = lane.service(f"cair-{self._testMethodName}")
        self.enterContext = None
        p = mock.patch.object(lane.Lista, "BEATS", self.BEATS)
        p.start()
        self.addCleanup(p.stop)
        self.lab = self.s.engine.lab

    def test_quem_sobrou_na_mesa(self):
        left, away, out = self.lab.field("TOP", {IDS["Riven"], DARIUS})
        self.assertNotIn(DARIUS, [c for c, _ in left])
        self.assertEqual([c for c, _ in away], [IDS["Riven"], DARIUS])
        tot = sum(self.lab.pick("TOP", IDS[c]) for c in lane.PLAYS["TOP"])
        self.assertAlmostEqual(out, sum(self.lab.pick("TOP", c) for c in (IDS["Riven"], DARIUS)) / tot)
        self.assertAlmostEqual(sum(p for _, p in left), 1)                                 # a rota de mentira cabe inteira nos oito
        self.assertEqual([p for _, p in left], sorted((p for _, p in left), reverse=True))

    def test_sem_ban_nada_muda(self):
        """A taxa geral já é a média contra todo mundo: contar os confrontos de novo por cima dela seria contar duas vezes."""
        for c in (GAREN, DARIUS, ORNN):
            o = self.lab.open("TOP", c, self.lab.field("TOP"))
            self.assertAlmostEqual(o["p"], o["base"], 9)
            self.assertEqual(o["freed"], [])

    def test_o_pior_confronto_saiu(self):
        free, shut = (self.lab.open("TOP", DARIUS, self.lab.field("TOP", gone)) for gone in ({DARIUS}, {DARIUS, GAREN}))
        self.assertEqual((free["worst"][0], shut["freed"]), (GAREN, [GAREN]))
        self.assertGreater(shut["p"], shut["base"] + .004)
        self.assertNotEqual(shut["worst"] and shut["worst"][0], GAREN)

    def test_o_aviso_e_o_motivo_na_lista(self):
        look = lambda taken: next(c for c in self.s.picks.best("TOP", None, {}, {}, taken, anyone=True, limit=40)["list"] if c["champ"] == DARIUS)
        a, b = look(set()), look({GAREN})
        self.assertTrue(any(w.startswith("Garen ainda pode cair contra você, e vence 5") for w in a["but"]), a["but"])
        self.assertIn("Garen, que bate nele, já saiu da mesa", b["why"])
        self.assertFalse(any("ainda pode cair" in w for w in b["but"]))
        self.assertGreater(b["rules"], a["rules"] + 1)

    def test_com_o_rival_na_mesa_isso_nao_entra(self):
        l = self.s.picks.best("TOP", ORNN, {}, {"TOP": ORNN}, {ORNN}, anyone=True, limit=40)["list"]
        self.assertFalse([w for c in l for w in (*c["why"], *c["but"]) if "ainda pode cair" in w or "saiu da mesa" in w])

    def test_a_lista_rapida_nao_pergunta(self):
        asked = []
        real_, self.lab.table = self.lab.table, lambda role, c: asked.append(c) or {}
        try:
            self.s.picks.best("TOP", None, {}, {}, {GAREN}, anyone=True, deep=False)
            self.assertEqual(asked, [])
            self.s.picks.best("TOP", None, {}, {}, {GAREN}, anyone=True)
            self.assertTrue(asked)
        finally:
            self.lab.table = real_

    def test_a_rapida_e_a_inteira(self):
        p, how = self.s.picks, []
        whole = p.best
        @contextmanager
        def rush(mode="ja"):
            how.append(mode)
            yield
        def best(*a, deep=True, **kw):
            if how[-1] == "cache" and self.cold:
                raise opgg.Cold
            return dict(whole(*a, deep=deep, **kw), deep=deep)
        with mock.patch.object(self.s.gg, "rush", rush), mock.patch.object(p, "best", best):
            self.cold = False
            self.assertEqual([(r["deep"], w) for r, w in [p.fast("TOP")]], [(True, True)])
            self.cold = True
            self.assertEqual([(r["deep"], w) for r, w in [p.fast("TOP", anyone=True)]], [(False, False)])
        self.assertEqual(how, ["cache", "cache", "ja"])


class PicksDoTime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = big("picks-time")

    def ally(self, c, r, **kw):
        return SimpleNamespace(**{**dict(champ=IDS[c], role=r, tough=False, front=False, magic=0., phys=1.), **kw})

    def test_com_dois_ja_da_para_ver_a_tendencia(self):
        th, me = {"team": [], "n": 0, "magico": .5}, self.s.foes.read(IDS["Ahri"], "MIDDLE", light=True)
        l = [self.ally("Darius", "TOP"), self.ally("LeeSin", "JUNGLE"), self.ally("Jinx", "BOTTOM"), self.ally("Pyke", "UTILITY")]
        got = [sum(p for p, t in self.s.picks.needs(me, l[:n], th) if "equilibra" in t) for n in range(5)]
        self.assertEqual(got[:2], [0, 0])
        self.assertTrue(0 < got[2] < got[3] < got[4], got)
        l[0] = self.ally("Mordekaiser", "TOP", magic=1., phys=0.)
        self.assertFalse([t for _, t in self.s.picks.needs(me, l, th) if "só tem dano" in t])

    def test_embaixo_o_parceiro_do_rival_pesa_mais(self):
        """O suporte deles está na sua rota: o que ele faz com você conta uma vez e meia."""
        p = self.s.picks
        jinx, naut = IDS["Jinx"], IDS["Nautilus"]
        def hit(where):
            l = p.best("BOTTOM", jinx, {}, {"BOTTOM": jinx, where: naut}, {jinx, naut}, anyone=True, limit=40, deep=False)["list"]
            return {c["champ"]: next(v["x"] for v in c["versus"] if v["champ"] == naut) for c in l}
        with mock.patch.object(type(p), "clash", lambda me, a, b: [(-2., "x")]):
            near, far = hit("UTILITY"), hit("TOP")
        self.assertEqual({round(near[c] / far[c], 2) for c in near}, {1.5})

    def test_os_da_frente_sao_relidos_pela_build(self):
        asked = []
        normal = type(self.s.foes).usual
        def usual(me, c, role=None):
            asked.append((c, role))
            return normal(me, c, role)
        with mock.patch.object(type(self.s.foes), "usual", usual):
            l = self.s.picks.best("MIDDLE", IDS["Zed"], {}, {"MIDDLE": IDS["Zed"]}, {IDS["Zed"]}, anyone=True, limit=3)["list"]
        self.assertTrue({c["champ"] for c in l} <= {c for c, r in asked if r == "MIDDLE"})
        self.assertLessEqual(len({c for c, r in asked if r == "MIDDLE" and c != IDS["Zed"]}), 3 + 6)


class Opiniao(unittest.TestCase):
    """A IA opina sobre o campeão, e só sobre quem está na lista."""
    def setUp(self):
        self.s = big(f"opiniao-{self._testMethodName}")
        self.a, self.b, self.c, self.d = [c["champ"] for c in self.list(True)][:4]
        self.good = {"escolhas": [{"id": self.a, "porque": "segura o Zed e completa o dano"}, {"id": 999999, "porque": "inventado"}, {"id": "abc", "porque": "x"}, {"id": self.a, "porque": "repetido"}, {"id": self.b, "porque": "empurra a rota"},
                                  {"id": self.c, "porque": "  "}], "evite": {"id": self.d, "porque": "sofre com o controle deles"}, "plano": "Lute perto do seu atirador."}
        self.asked, self.said = [], self.good
        def talk(cfg, system, text, tokens=6000, data=False):
            self.asked.append((system, text))
            if isinstance(self.said, Exception):
                raise self.said
            return self.said if isinstance(self.said, str) else json.dumps(self.said), "gemini-3-flash"
        self.s.ai.talk = talk
        self.s.cfg.values["ai_auto"] = True
        self.mine = self.list(False)

    def list(self, anyone):
        return self.s.picks.best("MIDDLE", IDS["Zed"], {}, {"MIDDLE": IDS["Zed"]}, {IDS["Zed"]}, anyone=anyone, limit=8)["list"]

    def ask(self, **kw):
        return self.s.ai.advise(kw.get("role", "MIDDLE"), kw.get("foe", IDS["Zed"]), kw.get("ours", {"TOP": DARIUS}), kw.get("theirs", {"MIDDLE": IDS["Zed"], "BOTTOM": IDS["Caitlyn"]}), kw.get("bans", [IDS["Yone"]] if "Yone" in IDS else []), self.mine, self.list(True))

    def test_so_sai_quem_estava_na_lista(self):
        r = self.ask()
        self.assertEqual([x["champ"] for x in r["list"]], [self.a, self.b])
        self.assertEqual((r["plan"], r["avoid"], r["by"]), ("Lute perto do seu atirador.", {"champ": self.d, "why": "sofre com o controle deles"}, "A IA do modo demo"))
        self.said = dict(self.good, evite={"id": self.a, "porque": "contradição"})
        self.assertIsNone(self.ask()["avoid"])                                             # não dá para indicar e evitar o mesmo
        for bad in (None, "nada", {"id": None}, []):
            self.said = dict(self.good, evite=bad)
            self.assertIsNone(self.ask()["avoid"])

    def test_o_que_ela_recebe(self):
        self.ask()
        system, text = self.asked[-1]
        self.assertIs(system, ai.PICK)
        self.assertIn("MINHA ROTA: meio.", text)
        self.assertRegex(text, r"- Zed \(meio\).*\(MEU RIVAL DE ROTA\)")
        self.assertIn("CANDIDATOS", text)
        self.assertNotIn("AINDA NÃO ESCOLHEU", text)
        self.assertNotRegex(text, r"recarga|cooldown")
        self.ask(foe=None, theirs={"BOTTOM": IDS["Caitlyn"]}, ours={})
        self.assertIn("MEU RIVAL AINDA NÃO ESCOLHEU. Os mais prováveis: ", self.asked[-1][1])
        self.assertIn("- ninguém confirmou ainda", self.asked[-1][1])

    def test_resposta_torta(self):
        for bad in ("não sei", "[]", '{"escolhas": "Ahri"}', '{"escolhas": []}', '{"escolhas": [{"id": 1}]}', "{", '{"escolhas": [7, null]}'):
            self.said = bad
            with self.assertRaisesRegex(ai.AiError, "fora do formato"):
                self.ask()
        self.s.ai.talk = ai.chat                                                           # sem chave
        with self.assertRaisesRegex(ValueError, "Falta uma chave"):
            self.ask()

    # --- quando ela opina sozinha
    def now(self, enemies=(), firm=(), turn=False, **kw):
        l = {"role": "MIDDLE", "foe": None, "picks": self.mine, "any": self.mine, "enemies": [IDS[c] for c in enemies], "mates": {"TOP": DARIUS}, "lanes": {}, "bans": [], "busy": False, "whole": True, "to_ban": False, "turn": {"now": turn}}
        return dict(l, **kw), [IDS[c] for c in firm]

    def eye(self, *a, ask=False, **kw):
        n = len(self.asked)
        got = self.s.ai.eye(*self.now(*a, **kw), ask=ask)
        for _ in range(200):
            if not (self.s.ai.tip or {}).get("busy"):
                break
            time.sleep(.01)
        self.assertEqual(len(self.asked) - n, int(got))
        return got

    def test_espera_ter_o_que_dizer(self):
        self.assertFalse(self.eye())
        self.assertFalse(self.eye(["Zed"], ["Darius"]))
        self.assertTrue(self.eye(["Zed"], ["Darius", "Jinx"]))
        self.assertFalse(self.eye(["Zed"], ["Darius", "Jinx"]))                            # a mesma mesa não pergunta de novo
        self.assertEqual([x["champ"] for x in self.s.ai.view()["pick"]["list"]], [self.a, self.b])
        self.assertNotIn("key", self.s.ai.view()["pick"])

    def test_na_sua_vez_um_basta(self):
        self.assertTrue(self.eye(["Zed"], turn=True))

    def test_nao_opina_na_hora_do_ban_nem_com_a_lista_pela_metade(self):
        five = (["Zed", "Caitlyn"], ["Darius", "Jinx"])
        self.assertFalse(self.eye(*five, to_ban=True))
        self.assertFalse(self.eye(*five, whole=False))                                     # só a lista rápida: espera a que conta os bans
        self.assertFalse(self.eye(*five, picks=[], any=[]))
        self.s.cfg.values["ai_auto"] = False
        self.assertFalse(self.eye(*five))
        self.assertTrue(self.eye(*five, ask=True))                                         # você pediu
        self.s.ai.talk = ai.chat
        self.assertFalse(self.s.ai.eye(*self.now(*five), ask=True))                        # sem chave

    def test_a_ultima_fica_para_a_sua_vez(self):
        mates = ["Darius", "Jinx", "Leona"]
        foes_ = ["Zed", "Caitlyn", "Garen", "Lulu", "Viego"]
        got = [self.eye(foes_[:n], mates) for n in range(1, 6)]
        self.assertEqual(got, [True] * (ai.TIPS - 1) + [False] * (5 - ai.TIPS + 1))
        self.assertTrue(self.eye(foes_, mates, turn=True))
        self.assertFalse(self.eye(foes_[:4], mates, turn=True))
        self.s.ai.new_game()
        self.assertEqual((self.s.ai.tips, self.s.ai.view()["pick"]), (0, None))

    def test_erro_nao_vira_enxurrada(self):
        self.said = ai.AiError("O Gemini está lotado agora.")
        five = (["Zed", "Caitlyn"], ["Darius", "Jinx"])
        self.assertTrue(self.eye(*five))
        self.assertEqual(self.s.ai.view()["pick"]["error"], "O Gemini está lotado agora.")
        self.assertFalse(self.eye(*five))
        self.s.ai.tip["at"] -= 30
        self.said = self.good
        self.assertTrue(self.eye(*five))
        self.assertIsNone(self.s.ai.view()["pick"]["error"])

    def test_a_opiniao_de_antes_fica_na_tela_e_a_velha_nao_volta(self):
        self.eye(["Zed", "Caitlyn"], ["Darius", "Jinx"])
        slow, fast = self.s.ai.talk, []
        def wait(*a, **k):
            for _ in range(300):
                if fast:
                    break
                time.sleep(.01)
            return slow(*a, **k)
        self.s.ai.talk = wait
        self.assertTrue(self.s.ai.eye(*self.now(["Zed", "Caitlyn", "Garen"], ["Darius", "Jinx"])))
        v = self.s.ai.view()["pick"]
        self.assertTrue(v["busy"] and v["list"])                                           # enquanto a nova não chega
        self.s.ai.new_game()                                                               # e a seleção acabou no meio do caminho
        fast.append(1)
        time.sleep(.2)
        self.assertIsNone(self.s.ai.tip)

    def test_a_build_nao_espera_a_opiniao(self):
        self.assertIsNot(self.s.ai.lock, self.s.ai.hint)
        with self.s.ai.hint:
            self.said = "{}"
            try:
                self.s.ai.build(IDS["Ahri"], "MIDDLE", IDS["Zed"], [IDS["Zed"]])
            except ai.AiError:
                pass
        self.assertIs(self.asked[-1][0], ai.SYSTEM)

    def test_a_build_dela_recebe_o_que_muda_e_o_time(self):
        s = service("brief")
        s.ai.talk = self.s.ai.talk
        try:
            s.ai.build(DARIUS, "TOP", VLADIMIR, [VLADIMIR], {"JUNGLE": IDS["Khazix"], "MIDDLE": IDS["Ahri"], "BOTTOM": IDS["Jinx"], "UTILITY": IDS["Lulu"]})
        except ai.AiError:
            pass
        text = self.asked[-1][1]
        self.assertIn("O QUE MUDA CONTRA VLADIMIR (parcela de quem faz cada coisa, em 2000 jogos):", text)
        self.assertRegex(text, r"- bota .+: 83% contra ele, 39% contra os outros rivais")
        self.assertIn("- Ninguém além de mim aguenta na frente.", text)


class NaSelecao(unittest.TestCase):
    """Quem já confirmou e quem só está mostrando."""
    def setUp(self):
        self.fake = demo.FakeClient()
        c = Config(demo=True)
        self.s = Service(c, old.fresh(f"firme-{self._testMethodName}")[0], self.fake, demo.fake_opgg, demo.static)
        self.s.st.refresh()

    def test_so_quem_confirmou(self):
        good = self.fake.champ_select()
        me = good["localPlayerCellId"]
        cells = [p["cellId"] for p in good["myTeam"] if p["cellId"] != me]
        champs = dict(zip(cells, (IDS["Darius"], 64, 222, 89)))
        team = [dict(p, championId=champs.get(p["cellId"], 0), championPickIntent=0) for p in good["myTeam"]]
        act = lambda c, done: {"actorCellId": c, "type": "pick", "championId": champs[c], "completed": done, "isInProgress": not done, "id": c + 10}
        s = dict(good, myTeam=team, actions=[[act(cells[0], True), act(cells[1], False)]], theirTeam=[])
        self.s.draft.update(s)
        self.assertEqual((self.s.draft.now["firm"], self.s.seats.now["firm"]), ([DARIUS], [DARIUS]))
        key = self.s.draft._key
        self.s.draft.update(dict(s, actions=[[act(cells[0], True), act(cells[1], True)]]))
        self.assertEqual(self.s.draft.now["firm"], sorted([DARIUS, 64]))
        self.assertNotEqual(key, self.s.draft._key)                                        # confirmar muda a mesa


    def dig(self, best):
        """O que chega na tela, parte por parte, com a lista completa ainda por fazer."""
        d = {"mates": {"TOP": DARIUS}, "allies": [DARIUS], "enemies": [238], "taken": [DARIUS, 238], "to_ban": False, "locked": 0, "hover": 0}
        with mock.patch.object(self.s.picks, "fast", lambda *a, anyone=False: ({"list": [{"champ": 1, "any": anyone}], "from_pool": True}, False)), mock.patch.object(self.s.picks, "best", best):
            out = []
            for part in self.s.draft.deeper(d, "MIDDLE", {"MIDDLE": 238}):
                out.append(part)
                if part.get("whole"):
                    break
        return out

    def test_a_rapida_entra_antes_e_a_inteira_por_cima(self):
        out = self.dig(lambda *a, anyone=False: {"list": [{"champ": 2, "any": anyone}], "from_pool": True})
        self.assertEqual([(k, v[0]["champ"]) for p in out for k, v in p.items() if k in ("picks", "any")], [("picks", 1), ("any", 1), ("picks", 2), ("any", 2)])
        self.assertEqual([p["whole"] for p in out if "whole" in p], [False, True])
        self.assertEqual([p["busy"] for p in out if "busy" in p], [False])

    def test_opgg_cai_no_meio_e_fica_a_rapida(self):
        def fall(*a, **k):
            raise opgg.OpggError("caiu")
        out = self.dig(fall)
        self.assertEqual((out[-1]["whole"], out[-1]["any"][0]["champ"]), (True, 1))


class Servidor(unittest.TestCase):
    """As rotas novas do app, no modo demo."""
    setUpClass, tearDownClass = classmethod(table.ServidorNovo.setUpClass.__func__), classmethod(table.ServidorNovo.tearDownClass.__func__)
    call, go, scene = old.Servidor.call, table.ServidorNovo.go, table.ServidorNovo.scene

    def test_a_lista_diz_se_e_a_inteira(self):
        body = {"role": "MIDDLE", "foe": 238, "theirs": [238], "ours": [], "limit": 6}
        a, b = self.go("/api/picks", body)[1], self.go("/api/picks", dict(body, fast=True))[1]
        self.assertTrue(a["whole"] and len(a["list"]) == 6)
        self.assertIn(b["whole"], (True, False))
        self.assertTrue(b["list"])

    def test_o_simulador_tambem(self):
        body = {"role": "MIDDLE", "ours": {"TOP": 122}, "theirs": {"MIDDLE": 238}, "bans": [103]}
        a, b = self.go("/api/sim", dict(body, fast=True))[1], self.go("/api/sim", body)[1]
        self.assertTrue(b["whole"] and a["picks"] and b["picks"])
        self.assertFalse({103, 238, 122} & {c["champ"] for r in (a, b) for c in r["picks"]})

    def test_a_opiniao_em_uma_mesa_montada_na_mao(self):
        code, r = self.go("/api/advise", {"role": "MIDDLE", "foe": 238, "theirs": [238, 64], "ours": [222]})
        self.assertEqual((code, bool(r["list"]), len(r["list"]) <= 3, bool(r["plan"])), (200, True, True, True))
        shown = {c["champ"] for any_ in (True, False) for c in self.go("/api/picks", {"role": "MIDDLE", "foe": 238, "theirs": [238, 64], "ours": [222], "anyone": any_, "limit": 8})[1]["list"]}
        self.assertTrue({x["champ"] for x in r["list"]} <= shown)

    def test_a_opiniao_na_selecao(self):
        d = self.scene("picks", lambda d: (d["ai"].get("pick") or {}).get("list") and not d["ai"]["pick"]["busy"])
        self.assertTrue(d["ai"]["pick"]["by"] and "key" not in d["ai"]["pick"])
        self.assertTrue(self.go("/api/advise", {"here": True})[1]["ok"])

    def test_a_build_na_tela_traz_o_confronto(self):
        r = self.go("/api/builds?champ=103&role=MIDDLE&enemy=238")[1]
        first = next(o for o in r["options"] if o["group"] == "numeros")
        self.assertEqual((first["id"], first["title"]), ("popular", "Mais jogada contra Zed"))
        self.assertTrue(r["duel"] >= builds.DUEL and isinstance(r["shift"], list))


if __name__ == "__main__":
    unittest.main()
