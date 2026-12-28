"""O que veio na 1.1.2: a conta em ouro de cada erro, as respostas prontas, a análise que abre sozinha, o treino na tela, o tamanho dos painéis,
o freio de tilt, o caderno de confrontos e a conferência da previsão."""
import json
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fita as base  # noqa: E402
import test_mapa as mapa  # noqa: E402
import test_mesa as mesa  # noqa: E402
from fita import config, demo, diary, ledger, live, macro, panels, review, window
from fita.config import Config
from fita.db import pack
from fita.ledger import CS, KILL, Due, Ledger
from fita.service import Service

try:
    from fita import overlay                 # precisa do tkinter, que nem todo Python tem
except ImportError:
    overlay = None

TOP, JG, MID, ADC, SUP = range(1, 6)
LONE = (12000, 12000)                    # fundo da selva deles: ninguém do time por perto


def book(*ev, **kw):
    return Ledger(*mapa.tray(list(ev), **kw)[:2])


class ContaEmOuro(unittest.TestCase):
    """Cada erro vale o ouro que custou, e o mesmo ouro não é cobrado duas vezes."""
    def note(self, code, due, **kw):
        return {"code": code, "due": due, **kw}

    def test_quanto_paga_um_abate(self):
        one, help_, tower = (book(mapa.kill(400, k, MID, a)).falls[MID][0]["paid"] for k, a in ((8, ()), (8, (7,)), (0, ())))
        self.assertEqual((one, help_, tower), (300, 450, 0))                         # torre não ganha ouro
        l = [f["paid"] for f in book(*(mapa.kill(400 + 90 * n, 8, MID) for n in range(8))).falls[MID]]
        self.assertEqual(l, [300, 274, 220, 176, 140, 112, 100, 100])                 # quem só morre vale cada vez menos
        self.assertEqual([f["paid"] for f in book(mapa.kill(400, 8, MID), mapa.kill(450, MID, 9), mapa.kill(500, 8, MID)).falls[MID]], [300, 300])      # um abate no meio zera o desconto

    def test_sequencia_vale_mais(self):
        hot = lambda n: book(*(mapa.kill(400 + 60 * k, MID, 8) for k in range(n)), mapa.kill(1300, 8, MID)).falls[MID][0]["hot"]
        self.assertEqual([hot(n) for n in (0, 2, 3, 4, 7, 8, 12)], [0, 0, 150, 300, 600, 700, 700])

    def test_conta_de_uma_morte(self):
        led = book(mapa.kill(1210, 8, MID, (7,)))
        d = led.death(MID, 1210)
        self.assertEqual((d["sequencia"], d["depois"]), (0, 0))
        self.assertGreater(d["morte"], 450 + 60)                                     # o abate e o que deixou de farmar fora do jogo
        self.assertLess(d["morte"], 900)
        self.assertGreater(d["morte"], book(mapa.kill(310, 8, MID, (7,))).death(MID, 310)["morte"])       # mais tarde, o tempo fora é maior
        self.assertEqual(led.death(MID, 700), {"morte": 0, "sequencia": 0, "depois": 0})                  # não morreu nessa hora

    def test_o_que_eles_levaram_depois(self):
        after = lambda *ev, i=MID: round(book(mapa.kill(1210, 8, MID), *ev).death(i, 1210)["depois"])
        self.assertEqual(after(mapa.epic(1225, "DRAGON", 7)), 700)
        self.assertEqual(after(mapa.epic(1225, "BARON_NASHOR", 7)), 2000)
        self.assertEqual(after(mapa.epic(1225, "DRAGON", JG)), 0)                     # foi nosso
        self.assertEqual(after(mapa.epic(1290, "DRAGON", 7)), 0)                      # longe demais no tempo
        self.assertEqual(after(mapa.epic(1225, "DRAGON", 7), mapa.kill(1212, 8, JG)), 350)                # dois fora do jogo: metade para cada um
        self.assertEqual(after(mapa.tower(1230, 100, "MIDDLE")), 500)
        self.assertEqual(after(mapa.tower(1230, 200, "MIDDLE")), 0)
        soul = [mapa.epic(400 + 300 * n, "DRAGON", 7) for n in range(3)]
        self.assertEqual(round(book(*soul, mapa.kill(1290, 8, MID), mapa.epic(1300, "DRAGON", 7)).death(MID, 1290)["depois"]), 2000)       # o quarto é a Alma

    def test_o_mesmo_ouro_entra_uma_vez(self):
        led = book(mapa.kill(400, 8, MID), mapa.kill(700, 8, MID), mapa.epic(720, "DRAGON", 7))
        base_, more = led.death(MID, 400)["morte"], led.death(MID, 700)
        l = {n["code"]: n for n in led.bill(MID, [self.note("de_graca", Due(dies=[400, 700], parts=("morte", "sequencia", "depois"))), self.note("gank", Due(dies=[400])), self.note("objetivo", Due(dies=[700], parts=("depois",)))])}
        self.assertEqual((l["gank"]["shared"], l["objetivo"]["cost"], l["de_graca"]["shared"]), (0, 700, 1))
        self.assertAlmostEqual(l["gank"]["weight"], base_ / KILL, 1)
        self.assertAlmostEqual(l["de_graca"]["weight"], more["morte"] / KILL, 1)                         # sobrou só a morte que ninguém tinha cobrado
        total = base_ + more["morte"] + more["depois"]
        self.assertAlmostEqual(sum(n["cost"] for n in l.values()), total, delta=80)
        both = led.bill(MID, [self.note("gank", Due(dies=[400, 700])), self.note("de_graca", Due(dies=[400, 700]))])
        self.assertEqual([(n["code"], n["shared"], n["cost"] > 0) for n in both], [("gank", 0, True), ("de_graca", 2, False)])             # tudo já cobrado: aparece, sem preço
        self.assertEqual(led.bill(MID, both), both)                                    # fechar de novo dá o mesmo

    def test_rota_perdida_nao_soma_o_que_ja_foi_cobrado(self):
        led = book(mapa.kill(400, 8, MID))
        cost = lambda *more: next(n["cost"] for n in led.bill(MID, [self.note("rota", Due(1500, inside=[400])), *more]) if n["code"] == "rota")
        self.assertEqual(cost(), 1500)
        self.assertAlmostEqual(cost(self.note("gank", Due(dies=[400]))), 1500 - led.death(MID, 400)["morte"], delta=30)
        self.assertEqual(cost(self.note("cs10", Due(400))), 1100)

    def test_sem_conta_fica_sem_preco(self):
        l = book().bill(MID, [self.note("visao", 1.9), self.note("farm", Due(630)), self.note("risco", .3), self.note("bolso", Due(100))])
        self.assertEqual([(n["code"], n["cost"], n["weight"]) for n in l], [("farm", 650, 2.1), ("visao", None, 1.9)])         # e o que é pequeno demais some

    def test_na_analise_inteira(self):
        """Pego três vezes sozinho na selva deles: o achado vem com preço, em ordem, e a soma não passa da conta das mortes mais o resto."""
        ev = [mapa.kill(t, 8, MID, (7,), LONE) for t in (960, 1110, 1290)] + [mapa.epic(1310, "BARON_NASHOR", 7, (8,))]
        m, tl, me = mapa.tray(ev, mins=26, win=False)
        rep = review.analyze(m, tl, me, base.fresh("conta")[1], {})
        by = {f["code"]: f for f in rep["findings"]}
        self.assertTrue({"pego", "objetivo"} <= set(by))
        self.assertEqual([f["weight"] for f in rep["findings"]], sorted((f["weight"] for f in rep["findings"]), reverse=True))
        self.assertEqual(by["objetivo"]["cost"], 2000)
        led = Ledger(m, tl)
        deaths = sum(sum(led.death(me, t).values()) for t in (960, 1110, 1290))
        mine = sum(f["cost"] or 0 for f in rep["findings"] if f["code"] in ledger.OWNER)
        self.assertLessEqual(mine, deaths + 100)
        for f in rep["findings"]:
            self.assertEqual(set(f) - {"clips", "lvl"}, {"code", "weight", "cost", "shared", "title", "text", "drill", "moments"})
        json.dumps(rep)                                                              # nada de classe solta: isto vai para o banco

    def test_quem_faltou_no_objetivo(self):
        r = mapa.read([mapa.epic(700, "DRAGON", 7, (8,))], me=ADC)
        n = mapa.note(r, JG, "ausente")
        self.assertTrue(150 <= n["cost"] <= 700, n["cost"])
        self.assertGreater(mapa.note(mapa.read([mapa.epic(1290, "BARON_NASHOR", 7, (8,))], me=TOP), ADC, "ausente")["cost"], n["cost"])       # Barão pesa mais que Dragão

    def test_texto_para_a_ia(self):
        self.assertEqual(Ledger.tell({"cost": None}), "")
        self.assertEqual(Ledger.tell({"cost": 900, "shared": 0}), " Custou uns 900 de ouro.")
        self.assertIn("fora o que já está", Ledger.tell({"cost": 900, "shared": 1}))
        self.assertIn("já está na conta", Ledger.tell({"cost": 0, "shared": 2}))

    def test_habitos_em_ordem_de_preco(self):
        s = Service(Config(demo=True), base.fresh("habitos")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        f = lambda code, w, c: {"code": code, "title": code, "drill": "", "weight": w, "cost": c}
        reps = [{"role": "TOP", "findings": [f("a", 1, 300), f("b", 5, 1500)]}, {"role": "TOP", "findings": [f("a", 1, 300), f("b", 4, 1200)]}, {"role": "TOP", "findings": [f("a", 1, 300), f("c", 9, None)]}]
        for n in range(3):
            s.db.run("INSERT INTO mine(match_id,pid,ts,raw,tl) VALUES(?,1,?,x'',x'')", f"M{n}", n)
        with mock.patch.object(s, "report", side_effect=lambda mid: reps[2 - int(mid[1])]):
            _, l = s.repeats()
        self.assertEqual([(e["code"], len(e["hits"]), e["cost"]) for e in l], [("b", 2, 2700), ("a", 3, 900), ("c", 1, 0)])        # o que se repete, do mais caro para o mais barato


class RespostasProntas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = mesa.big("respostas")

    def ask(self, champ, role, theirs):
        l = mesa.team(theirs)
        return self.s.tailor.spare(mesa.IDS[champ], role, l[mesa.ROLES.index(role)], tuple(l))

    def test_duas_ou_tres_e_com_motivo(self):
        for champ, role in (("Ornn", "TOP"), ("Darius", "TOP"), ("Ahri", "MIDDLE"), ("Jinx", "BOTTOM"), ("Leona", "UTILITY")):
            for k in mesa.TEAMS:
                if mesa.IDS[champ] in mesa.team(k):
                    continue
                l = self.ask(champ, role, k)
                self.assertTrue(2 <= len(l) <= 3, (champ, k, l))
                self.assertEqual(len({x["item"] for x in l}), len(l))                          # nunca o mesmo item duas vezes
                for x in l:
                    self.assertTrue(x["champs"] and set(x["champs"]) <= set(mesa.team(k)) and x["item"] in self.s.st.legendary, (champ, k, x))
                    self.assertTrue(x["why"] and "  " not in x["why"])

    def test_responde_ao_tipo_de_dano(self):
        st = self.s.st
        for x in self.ask("Ornn", "TOP", "ad"):
            self.assertFalse(st.stat(x["item"], "mr") >= 20 and st.stat(x["item"], "ar") < 20, x)          # contra time físico, nada de resistência mágica
        for x in self.ask("Ornn", "TOP", "ap"):
            self.assertFalse(st.stat(x["item"], "ar") >= 20 and st.stat(x["item"], "mr") < 20, x)

    def test_time_pela_metade_nao_tem_resposta(self):
        self.assertEqual(self.s.tailor.spare(mesa.IDS["Ornn"], "TOP", mesa.IDS["Darius"], (mesa.IDS["Darius"],)), [])

    def test_painel_da_build(self):
        hud, st = self.s.hud, self.s.st
        full = self.s.tailor.build(mesa.IDS["Ornn"], "TOP", mesa.team("ad")[0], mesa.team("ad"))["full"]
        hud.build, hud.spare = {"full": full, "boots": 3047}, [{"champs": [238, 51], "item": full[3], "why": "x", "plan": 4}]
        k = hud.kit([{"itemID": full[0]}, {"itemID": 3047}])
        self.assertEqual((k["items"][:2], k["boots"]), ([[full[0], True], [full[1], False]], [3047, True]))
        p = panels.kit(st, k)
        self.assertEqual(p["spare"][0]["who"], f"Se {st.champ_name(238)} ou {st.champ_name(51)} ficarem fortes")
        self.assertEqual(panels.say_fed(st, [238]), f"Se {st.champ_name(238)} ficar forte")
        hud.build = None
        self.assertIsNone(hud.kit([]))

    def test_nao_muda_com_a_partida(self):
        """As respostas saem da composição. Nenhum caminho do painel ao vivo mexe nelas."""
        src = Path(config.__file__).with_name("hud.py").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"self\.spare\b", src)), 2)                          # nasce vazia e é lida: quem preenche é a preparação da partida


def games(s, *l, champ=103, opp=238):
    """Partidas guardadas: cada item é (horas atrás em que começou, venceu)."""
    now = time.time()
    for n, (ago, win) in enumerate(l):
        s.db.run("INSERT OR REPLACE INTO mine(match_id,pid,ts,duration,champ,role,win,raw,tl) VALUES(?,?,?,?,?,?,?,?,?)", f"J{n}_{ago}", 1, int((now - ago * 3600) * 1000), 1800, champ, "MIDDLE", int(win), pack({}), pack({}))


class Diario(unittest.TestCase):
    def setUp(self):
        self.s = Service(Config(demo=True), base.fresh("diario" + self._testMethodName)[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.cfg.values = dict(config.DEFAULTS)
        self.s.st.refresh()
        self.d = self.s.diary

    # --- freio de tilt
    def test_tres_seguidas_na_mesma_sessao(self):
        games(self.s, (3, 1), (2.2, 0), (1.5, 0))
        self.assertIsNone(self.d.tilt())
        games(self.s, (3, 1), (2.2, 0), (1.5, 0), (.8, 0))
        t = self.d.tilt()
        self.assertEqual((t["n"], t["hot"]), (3, True))
        self.assertAlmostEqual(t["long"], 1.4 * 3600 + 1800, delta=5)

    def test_sessao_que_acabou_nao_avisa(self):
        games(self.s, (9, 0), (8.2, 0), (7.4, 0))
        self.assertIsNone(self.d.tilt())                                          # faz mais de três horas
        last = self.s.db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")["match_id"]
        self.assertEqual((self.d.tilt(last)["n"], self.d.tilt(last)["hot"]), (3, False))       # mas a análise daquela partida ainda conta
        first = self.s.db.one("SELECT match_id FROM mine ORDER BY ts LIMIT 1")["match_id"]
        self.assertIsNone(self.d.tilt(first))                                     # até a primeira, era só uma

    def test_pausa_no_meio_quebra_a_sequencia(self):
        games(self.s, (6, 0), (5.2, 0), (1, 0))                                    # quatro horas parado entre a segunda e a terceira
        self.assertIsNone(self.d.tilt())

    def test_vitoria_zera(self):
        games(self.s, (3.2, 0), (2.5, 0), (1.7, 1), (.9, 0))
        self.assertIsNone(self.d.tilt())

    def test_o_que_aconteceu_das_outras_vezes(self):
        games(self.s, *((40 - n * .7, w) for n, w in enumerate((0, 0, 0, 0, 1))), (2.6, 0), (1.8, 0), (1, 0))
        self.assertEqual(self.d.tilt()["after"], [2, 1])                           # jogou duas depois de três seguidas, e venceu uma

    # --- caderno
    def test_anotacao(self):
        self.assertIsNone(self.d.against(238))
        self.d.write(238, "  segurar o salto  ")
        self.assertEqual((self.d.against(238)["text"], self.d.against(238)["n"]), ("segurar o salto", 0))
        self.d.write(238, "x" * 5000)
        self.assertEqual(len(self.d.against(238)["text"]), diary.TEXT)
        self.d.write(238, "")
        self.assertIsNone(self.d.against(238))
        with self.assertRaises(ValueError):
            self.d.write(999999, "x")

    def test_historico_contra_cada_um(self):
        part = lambda n, opp, win, gd: self.s.db.run("INSERT INTO parts(match_id,pid,source,me,ts,patch,role,champ,win,opp,data) VALUES(?,1,'mine',1,?,'16.24','MIDDLE',103,?,?,?)", f"P{n}", n * 1000, win, opp, json.dumps({"p": {"e_gd": gd}}))
        for n, (opp, win, gd) in enumerate(((238, 1, 400), (238, 0, -200), (238, 1, None), (64, 0, 100))):
            part(n, opp, win, gd)
        a = self.d.against(238)
        self.assertEqual((a["n"], a["w"], a["gd"], [g["win"] for g in a["games"]]), (3, 2, 100, [True, False, True]))
        self.d.write(51, "cuidado com a armadilha")
        self.assertEqual([x["champ"] for x in self.d.book()], [238, 64, 51])        # de quem mais apareceu para quem só tem anotação
        part(9, 64, 1, 0)
        self.assertEqual(self.d.against(64)["n"], 2)                               # a memória se refaz quando chega partida nova

    # --- previsão
    def test_guarda_e_casa_com_o_resultado(self):
        self.s.db.set("owner", "eu")
        now = time.time()
        self.d.guess(now - 2 * 3600, 103, "MIDDLE", 238, {"p": .56, "margin": .05, "known": 4})
        self.assertEqual(self.d.trust(), {"n": 0, "waiting": 0})                    # com nove na conta não é previsão
        self.d.guess(now - 2 * 3600, 103, "MIDDLE", 238, {"p": .56, "margin": .05, "known": 5})
        self.d.guess(now - 2 * 3600 + 3, 103, "MIDDLE", 64, {"p": .53, "margin": .05, "known": 5})           # trocou de rota na tela: vale a última
        self.assertEqual(self.d.trust(), {"n": 0, "waiting": 1})
        games(self.s, (2, 1))
        self.d.settle()
        t = self.d.trust()
        self.assertEqual((t["n"], t["got"], t["waiting"], t["want"]), (1, 1, 0, .5))
        self.assertIn("Ainda é pouco", t["say"])
        self.assertEqual(self.d.said("J0_2"), .53)
        self.assertIsNone(self.d.said("outra"))

    def test_partida_de_outro_campeao_nao_casa(self):
        now = time.time()
        self.d.guess(now - 2 * 3600, 99, "MIDDLE", 238, {"p": .5, "margin": .05, "known": 5})
        self.d.guess(now - 6 * 86400, 99, "MIDDLE", 238, {"p": .5, "margin": .05, "known": 5})
        games(self.s, (2, 1))
        self.d.settle()
        self.assertEqual([r["match_id"] for r in self.s.db.all("SELECT match_id FROM guesses")], [None])        # a velha sumiu, a de hoje espera

    def test_veredito_nao_finge_certeza(self):
        b = lambda n, won: [{"n": n, "won": w} for w in won]
        say = diary.Diary.verdict
        self.assertIn("pouco para julgar", say(5, 2.5, 5, 2, b(0, (0, 0, 0))))
        self.assertIn("pessimista", say(40, 20, 30, 6, b(0, (0, 0, 0))))
        self.assertIn("otimista", say(40, 20, 10, 6, b(0, (0, 0, 0))))
        self.assertIn("separa bem", say(40, 20, 21, 6, b(12, (.4, .5, .6))))
        self.assertIn("não separa", say(40, 20, 21, 6, b(12, (.5, .5, .5))))
        self.assertIn("sorte explica", say(40, 20, 21, 6, b(2, (.5, .5, .5))))

    # --- fim da partida e foco
    def test_so_abre_quando_esta_livre(self):
        self.assertTrue(self.s.free())
        for p in Service.BUSY:
            with mock.patch.object(self.s.draft, "phase", p):
                self.assertFalse(self.s.free(), p)
        for p in ("EndOfGame", "Lobby", None):
            with mock.patch.object(self.s.draft, "phase", p):
                self.assertTrue(self.s.free(), p)

    def test_avisa_que_a_analise_ficou_pronta(self):
        games(self.s, (30, 1))
        made = []
        def sync(kind):
            if len(made) == 1:
                games(self.s, (30, 1), (.6, 0))                                    # a partida só aparece na segunda tentativa
            made.append(kind)
        with mock.patch.object(self.s, "run_now", side_effect=sync), mock.patch.object(self.s, "report") as rep, mock.patch.object(self.s, "auto_coach", return_value=True), mock.patch("fita.service.time.sleep"):
            self.s.after_game()
            for _ in range(200):
                if self.s.done:
                    break
                threading.Event().wait(.01)
        self.assertEqual((made, self.s.done["id"], self.s.done["win"]), (["sync", "sync"], "J1_0.6", False))
        rep.assert_called_with("J1_0.6")                                          # a análise já está feita quando a tela abre

    def test_treino_em_uma_linha(self):
        self.assertIsNone(self.s.focus())
        for key, s in macro.STATS.items():
            if not s.act:
                continue
            self.s.cfg.values["focus"] = {"key": key, "goal": 40 if s.pct else 6.25, "since": 0}
            f = self.s.focus()
            self.assertTrue(f["title"] == s.act and f["aim"].startswith("pelo menos" if s.up else "no máximo") and "." not in f["aim"], f)
        self.s.cfg.values["focus"] = {"key": "sumiu", "goal": 1}
        self.assertIsNone(self.s.focus())

    def test_treino_no_painel(self):
        self.s.cfg.values["focus"] = {"key": "e_cs", "goal": 7.5, "since": 0}
        g = demo.live_packet(1330)
        self.assertIsNone(panels.view(self.s)["focus"])                            # fora da partida, nada
        self.s.hud.feed(g, live.sample(g))
        self.assertEqual(panels.view(self.s)["focus"]["aim"], "pelo menos 7,5 por minuto")

    def test_janela_na_frente_so_no_windows(self):
        self.assertFalse(window.Window.front(mock.Mock(proc=None)))


class TamanhoDosPaineis(unittest.TestCase):
    def test_limites(self):
        c = Config(demo=True)
        for asked, got in ((100, 100), (70, 70), (150, 150), (20, 70), (400, 150)):
            c.update({"hud_size": asked})
            self.assertEqual(c["hud_size"], got)
        self.assertEqual(config.DEFAULTS["hud_size"], 100)

    def panel(self, **kw):
        """Um painel de 300 por 100 sem abrir janela, em um monitor de 1920 por 1080."""
        p = overlay.Panel.__new__(overlay.Panel)
        p.__dict__.update(dict(w=300, h=100, grab=None, shown=False, asked=None, settled=0, tries=0, pos=None, panes=[], default=lambda w, h: (1700, 1300), win=mock.Mock(winfo_screenwidth=lambda: 1920, winfo_screenheight=lambda: 1080)), **kw)
        return p

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_nunca_passa_da_beirada(self):
        p = self.panel()
        with mock.patch.object(overlay, "WIN", True):
            for asked, got in ((None, [1620, 980]), ([1900, 1060], [1620, 980]), ([0, 0], [0, 0]), ([2500, 300], [2500, 300]), ([-900, 40], [-900, 40])):         # nos outros monitores, fica onde você pôs
                p.settle(asked)
                self.assertEqual(p.pos, got, asked)

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_janela_que_volta_para_o_lugar_antigo(self):
        """Quando o tamanho muda, o Windows às vezes perde a posição. O painel confere e põe de novo, sem teimar para sempre."""
        real, calls, lose = [10, 20], [], [2]

        def geometry(g):
            calls.append(g)
            if lose[0]:
                lose[0] -= 1
            else:
                real[:] = [int(x) for x in re.findall(r"[+](-?\d+)", g)]
        p = self.panel(panes=[mock.Mock(geometry=geometry, winfo_x=lambda: real[0], winfo_y=lambda: real[1])], pos=[500, 400])
        p.at(500, 400)
        for _ in range(6):
            p.hold()
        self.assertEqual((real, len(calls)), ([500, 400], 3))
        lose[0], p.pos = 999, [600, 400]
        p.at(600, 400)
        for _ in range(60):
            p.hold()
        self.assertEqual(len(calls), 3 + 1 + 8)

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_menu_cabe_todo_mundo(self):
        self.assertEqual(set(overlay.NAMES) - {"map"}, set(config.IN_GAME))         # o pisca do minimapa tem o próprio relógio
        self.assertGreaterEqual(overlay.Menu.LIST, 30 * -(-len(overlay.NAMES) // 2))
        self.assertGreater(overlay.Menu.TALL, overlay.Menu.HEAD + overlay.Menu.LIST)
        self.assertEqual(overlay.DOCKS, config.DOCKS)
        for k in set(config.IN_GAME) - set(config.DOCKS):                           # as peças encaixadas precisam da tela do jogo: fora dela não há o que mostrar
            self.assertIn(k, overlay.SAMPLE)


class PelaTela(unittest.TestCase):
    setUpClass, tearDownClass, call = base.Servidor.__dict__["setUpClass"], base.Servidor.__dict__.get("tearDownClass") or classmethod(lambda c: None), base.Servidor.call

    def setUp(self):
        self.app.svc.st.refresh()

    def get(self, path):
        code, raw = self.call(path)[:2]
        self.assertEqual(code, 200, path)
        return json.loads(raw)

    def test_caderno(self):
        post = lambda b: self.call("/api/duels", b, **{"X-Fita": "1"})
        self.assertEqual(self.get("/api/duels"), [])
        self.assertEqual(json.loads(post({"champ": 238, "text": "<b>oi</b>"})[1])["text"], "<b>oi</b>")
        self.assertEqual([x["champ"] for x in self.get("/api/duels")], [238])
        self.assertEqual(post({"champ": 1234567, "text": "x"})[0], 400)
        self.assertEqual(self.call("/api/duels", {"champ": 238, "text": "x"})[0], 403)            # outra página não escreve aqui
        self.assertEqual(post({"champ": 238, "text": ""})[0], 200)
        self.assertEqual(self.get("/api/duels"), [])

    def test_estado_e_previsao(self):
        s = self.get("/api/state")
        self.assertEqual((s["tilt"], s["done"], s["config"]["open_review"], s["config"]["hud_size"]), (None, None, True, 100))
        self.assertEqual(self.get("/api/trust")["n"], 0)
        self.assertIn("focus", self.get("/api/now"))
        self.assertEqual(json.loads(self.call("/api/front", {}, **{"X-Fita": "1"})[1]), {"ok": False})             # sem janela própria não há o que trazer
        self.assertEqual(self.call("/api/settings", {"open_review": False, "hud_size": 130}, **{"X-Fita": "1"})[0], 200)
        self.assertEqual((self.get("/api/state")["config"]["open_review"], self.get("/api/overlay")["size"]), (False, 130))
        self.call("/api/settings", {"open_review": True, "hud_size": 100}, **{"X-Fita": "1"})


if __name__ == "__main__":
    unittest.main()
