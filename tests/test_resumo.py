"""O que aparece em volta da partida: o resumo da rota, o minimapa que pisca, o aviso de tilt e a pausa no fim.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária
import test_mesa as table

from fita import ai, config, demo, hud, matchup, panels, radar, rest
from fita.config import Config

try:
    from fita import overlay                 # precisa do tkinter, que nem todo Python tem
except ImportError:
    overlay = None

ROLES, IDS = table.ROLES, table.IDS


class Mesa:
    """O mínimo que o resumo consulta: campeões, o confronto do OP.GG e a vitória por duração."""
    def __init__(self, guide=None, spans=None, wr=.5):
        names = sorted(matchup.CARDS)
        self.ids = {n: i for i, n in enumerate(names, 1)}
        near = {"Garen", "Darius", "Leona", "Nautilus", "Fiora", "Nasus", "Malphite", "LeeSin", "Sejuani", "Elise", "Zed", "Alistar", "Braum"}
        self.st = SimpleNamespace(champs={i: {"id": n, "name": n, "range": 175 if n in near else 600} for n, i in self.ids.items()}, champ_name=lambda c: {v: k for k, v in self.ids.items()}[c])
        lane = {i: {"name": n.upper()} for n, i in self.ids.items()}
        self.gg = SimpleNamespace(matchup=lambda role, a, b: (guide or {}).get((a, b)))
        self.engine = SimpleNamespace(lab=SimpleNamespace(lane=lambda role: lane, duel=lambda role, a, b: (wr, 0), spans=lambda role, c: (spans or {}).get(self.st.champs[c]["id"]) if c else None))

    def view(self, role, ours, theirs):
        side = lambda s: {r: self.ids[c] for r, c in zip(ROLES, s.split()) if c != "-"}
        return matchup.Matchup(self).view(role, side(ours), side(theirs))


DUO, FOES = "Garen LeeSin Ahri Graves Leona", "Darius Sejuani Zed Jinx Lulu"


class Resumo(unittest.TestCase):
    def test_folha_inteira(self):
        """Uma linha por campeão, com oito notas de 0 a 9, e nada de repetir campeão."""
        lines = matchup.SHEET.strip().splitlines()
        self.assertEqual(len(lines), len(matchup.CARDS))
        for line in lines:
            head, watch, *tip = line.split("|")
            cid, digits = head.split()
            self.assertRegex(digits, r"^\d{8}$", cid)
            self.assertLessEqual(len(tip), 1, cid)
            for text in (watch, *tip):
                self.assertFalse(text.endswith((".", " ")) or text[:1].isupper(), (cid, text))          # o ponto e a maiúscula quem põe é o app
        for group in (matchup.ENTER, matchup.GUARD, matchup.WEAR, matchup.STRIKE, matchup.CARE):
            self.assertLessEqual(group, set(matchup.CARDS))

    def test_conta_o_suporte_e_diz_os_niveis(self):
        v = Mesa().view("BOTTOM", DUO, FOES)
        self.assertEqual((v["stance"], v["title"], len(v["cells"])), ("avancado", "Jogue avançado", 11))
        self.assertTrue(v["say"].startswith("Você e Leona são mais fortes "), v["say"])
        self.assertIn("nível 2", v["do"])
        self.assertIn("Com Leona, ", v["do"])
        self.assertTrue(v["do"].startswith(v["short"]))
        sup = Mesa().view("UTILITY", DUO, FOES)
        self.assertIn("Você e Graves", sup["say"])
        self.assertEqual(sup["cells"], v["cells"])                       # a rota é a mesma, vista pelos dois
        self.assertEqual(sup["me"][::-1], v["me"])

    def test_o_outro_lado_e_o_espelho(self):
        a, b = Mesa().view("BOTTOM", DUO, FOES), Mesa().view("BOTTOM", FOES, DUO)
        self.assertEqual([-x for x in a["cells"]], b["cells"])
        self.assertEqual(b["stance"], "recuado")
        self.assertTrue(b["say"].startswith("Eles são mais fortes "), b["say"])

    def test_sem_rival_nao_inventa(self):
        self.assertIsNone(Mesa().view("TOP", DUO, "- Sejuani Zed Jinx Lulu"))
        self.assertIsNone(Mesa().view("ARAM", DUO, FOES))
        v = Mesa().view("BOTTOM", DUO, "Darius Sejuani Zed Jinx -")         # o suporte deles ainda não apareceu
        self.assertEqual(len(v["foe"]), 1)
        self.assertTrue(v["say"])

    def test_o_confronto_do_opgg_vale_mais_que_a_folha(self):
        g = {"lane_advantage_champion": "MALPHITE", "lane_solo_kill_advantage_champion": "MALPHITE", "recommended_play_style": "aggressive"}
        plain, known = Mesa().view("TOP", "Malphite - - - -", "Fiora - - - -"), Mesa({("MALPHITE", "FIORA"): g}, wr=.54).view("TOP", "Malphite - - - -", "Fiora - - - -")
        self.assertGreater(sum(known["cells"]), sum(plain["cells"]))
        self.assertEqual(known["stance"], "avancado")
        g = {"lane_advantage_champion": "FIORA", "lane_solo_kill_advantage_champion": "FIORA", "recommended_play_style": "defensive"}
        self.assertEqual(Mesa({("MALPHITE", "FIORA"): g}, wr=.46).view("TOP", "Malphite - - - -", "Fiora - - - -")["stance"], "recuado")

    def test_a_postura_nunca_contradiz_o_estilo(self):
        """Com o OP.GG dizendo agressivo, o app não manda recuar, e o contrário também não."""
        for style, sign, never in (("aggressive", 1, "recuado"), ("defensive", -1, "avancado")):
            for foe in ("Fiora", "Nasus", "Darius", "Teemo", "Jax"):
                who = "GAREN" if sign > 0 else foe.upper()
                g = {("GAREN", foe.upper()): {"lane_advantage_champion": who, "lane_solo_kill_advantage_champion": who, "recommended_play_style": style}}
                self.assertNotEqual(Mesa(g, wr=.5 + .02 * sign).view("TOP", "Garen - - - -", f"{foe} - - - -")["stance"], never, (style, foe))

    def test_frase_dos_niveis(self):
        s = matchup.spans
        self.assertEqual([s([2, 3, 4, 5]), s([2, 3]), s([6]), s([7, 8, 9, 10, 11]), s([11])], ["do nível 2 ao 5", "nos níveis 2 e 3", "no nível 6", "do nível 7 em diante", "do nível 11 em diante"])
        self.assertEqual(s([1, 4, 5]), "nos níveis 4 e 5")                    # um nível solto no meio é ruído
        self.assertEqual(s([1]), "no nível 1")                                # a não ser que seja só ele
        self.assertEqual(s([2, 11]), "no nível 2 e do 11 em diante")
        say = matchup.Matchup.levels
        self.assertEqual(say("Você", "Zed", False, [6], [1, 2, 3]), "Zed é mais forte do nível 1 ao 3; você, no nível 6.")
        self.assertEqual(say("Você e Leona", "Eles", True, [2, 3, 5], [9, 10, 11]), "Você e Leona são mais fortes do nível 2 ao 5; eles, do nível 9 em diante.")       # o 4, igual, não quebra a frase
        self.assertEqual(say("Você", "Zed", False, [], []), "Nenhum nível decide sozinho: ganha quem trocar melhor.")
        self.assertIn("em todos os níveis", say("Você", "Zed", False, list(range(1, 12)), []))
        self.assertIn("evite o encontro", say("Você", "Elise", False, [], list(range(1, 12)), True))

    def test_cacador_recebe_a_rota_mais_facil(self):
        v = Mesa().view("JUNGLE", DUO, FOES)
        self.assertEqual(v["short"], "A rota mais fácil de visitar é a de baixo: Leona prende e Jinx não tem fuga.")
        self.assertIn(v["title"], matchup.JUNGLE.values())
        self.assertEqual(Mesa().view("JUNGLE", "- LeeSin - - -", "- Sejuani - - -")["me"], [Mesa().ids["LeeSin"]])

    def test_todo_campeao_em_toda_rota_sem_quebrar(self):
        """Nenhuma frase vazia, com vírgula sobrando ou sem ponto, para qualquer campeão contra qualquer outro."""
        m = Mesa()
        names = sorted(matchup.CARDS)
        for n, a in enumerate(names):
            b, c, d = names[(n * 7 + 3) % len(names)], names[(n * 5 + 11) % len(names)], names[(n * 3 + 29) % len(names)]
            if len({a, b, c, d}) < 4:
                continue
            for role, ours, theirs in (("TOP", f"{a} - - - -", f"{b} - - - -"), ("JUNGLE", f"{c} {a} - - -", f"{d} {b} - - -"), ("MIDDLE", f"- - {a} - -", f"- - {b} - -"), ("BOTTOM", f"- - - {a} {c}", f"- - - {b} {d}"), ("UTILITY", f"- - - {c} {a}", f"- - - {d} {b}")):
                v = m.view(role, ours, theirs)
                for t in (v["say"], v["do"], v["late"], v["short"], *(w["text"] for w in v["watch"])):
                    if t:
                        self.assertRegex(t, r"^[A-ZÀ-Ú].*[.]$", (role, a, b))
                        for ugly in ("..", " ,", "  ", ",,", "None", ";;", " .", ": .", "Você e Você"):
                            self.assertNotIn(ugly, t, (role, a, b))
                self.assertTrue(v["say"])
                self.assertEqual(len(v["cells"]), 11)

    def test_vitoria_por_duracao_decide_o_fim(self):
        early, late = [.53, .51, .50, .48, .46], [.46, .49, .50, .52, .54]
        a = Mesa(spans={"Garen": early, "Nasus": late}).view("TOP", "Garen - - - -", "Nasus - - - -")
        self.assertIn("Nasus", a["late"])
        b = Mesa(spans={"Garen": late, "Nasus": early}).view("TOP", "Garen - - - -", "Nasus - - - -")
        self.assertNotIn("Nasus", b["late"])
        self.assertTrue(b["late"])
        self.assertEqual(Mesa(spans={"Garen": early, "Nasus": early}).view("TOP", "Garen - - - -", "Nasus - - - -")["late"], "")


class NoApp(unittest.TestCase):
    """Do banco até o painel, com o serviço de verdade e o OP.GG de mentira."""
    @classmethod
    def setUpClass(cls):
        cls.s = table.big("resumo")
        cls.ours, cls.theirs = (dict(zip(ROLES, table.team(k))) for k in ("moles", "tanques"))

    def test_faixa_sem_taxa_nao_derruba_o_plano(self):
        """O OP.GG manda a taxa vazia quando a faixa tem jogos de menos. Isso derrubava o plano inteiro da partida."""
        lab, real = self.s.engine.lab, self.s.gg.matchup
        rows = [{"game_length": m, "rate": r} for m, r in ((0, .52), (25, None), (30, .5), (35, .49), (40, .47))]
        with mock.patch.object(self.s.gg, "matchup", lambda *a: dict(real(*a) or {}, game_lengths=rows)):
            c = lab.curve(self.ours, self.theirs)
            self.assertNotIn(25, [r.get("m") for r in c["rows"]] if c else [])
            self.assertEqual(sorted(lab.lengths("TOP", self.ours["TOP"])), [0, 30, 35, 40])
            self.assertIsNone(lab.spans("TOP", self.ours["TOP"]))
        rows[1]["rate"] = .51
        with mock.patch.object(self.s.gg, "matchup", lambda *a: dict(real(*a) or {}, game_lengths=rows)):
            self.assertEqual(lab.spans("TOP", self.ours["TOP"]), [.52, .51, .5, .49, .47])
        self.assertIsNone(lab.spans("TOP", 999_999))

    def test_chega_no_painel_antes_e_durante(self):
        s, ours, theirs = self.s, self.ours, self.theirs
        s.matchup.keep("BOTTOM", ours, theirs)
        for phase, there in (("ChampSelect", False), ("GameStart", True), ("InProgress", True), ("Lobby", False)):
            s.draft.phase = phase
            with mock.patch.object(s.draft, "view", lambda: {"draft": None}):
                self.assertEqual(bool(panels.view(s)["brief"]), there, phase)                 # na tela de carregamento o jogo ainda não responde
        b = s.matchup.last
        self.assertTrue(panels.brief(b, 1, 40)["fresh"])
        self.assertFalse(panels.brief(b, 6, 400)["fresh"])
        self.assertEqual(panels.brief(b, 6, 400)["level"], 6)
        s.draft.phase = ""

    def test_sai_mesmo_com_o_opgg_fora_do_ar(self):
        s = self.s
        with mock.patch.object(s.gg, "matchup", mock.Mock(side_effect=RuntimeError("caiu"))):
            v = s.matchup.view("BOTTOM", self.ours, self.theirs)
        self.assertEqual(len(v["cells"]), 11)
        self.assertTrue(v["say"] and v["do"])

    def test_a_ia_recebe_a_leitura_da_rota(self):
        self.assertIn("LEITURA DO APP PARA A ROTA", ai.SYSTEM)
        s, seen = self.s, []
        s.ai.talk = lambda cfg, system, text, *a, **k: (seen.append(text), ("{}", "teste"))[1]
        try:
            s.ai.build(self.ours["BOTTOM"], "BOTTOM", self.theirs["BOTTOM"], list(self.theirs.values()), self.ours)
        finally:
            s.ai.talk = ai.chat
        line = next(x for x in seen[0].splitlines() if x.startswith("LEITURA DO APP PARA A ROTA"))
        self.assertIn(s.st.champ_name(self.ours["UTILITY"]), line)


class Opcoes(unittest.TestCase):
    def setUp(self):
        self.c = Config(demo=True)
        self.c.values = dict(config.DEFAULTS)

    def test_intervalos_e_paineis_novos(self):
        c = self.c
        self.assertEqual((c["map_blink"], c["hud_brief"], c["hud_tilt"], c["rest"], c["map_place"]), (30, "auto", "auto", "sempre", None))
        c.update({"map_blink": "45", "hud_brief": "tab", "hud_tilt": "nao", "rest": "ruim", "map_place": [.02, .02, .3]})
        self.assertEqual((c["map_blink"], c["hud_brief"], c["hud_tilt"], c["rest"], c["map_place"]), (45, "tab", "nao", "ruim", [.02, .02, .3]))
        c.update({"map_blink": -45})
        self.assertEqual(c["map_blink"], -45)                               # desligado pelo menu, mas lembrando o intervalo
        for bad in ({"map_blink": 7}, {"hud_tilt": "sempre"}, {"hud_tilt": "tab"}, {"rest": "x"}, {"hud_brief": "x"}):
            with self.assertRaises(ValueError):
                c.update(bad)
        for odd in ("abc", [1], [.02, .02, 9], [.02, None, .3], {"a": 1}):
            c.update({"map_place": odd})
            self.assertIsNone(c["map_place"], odd)


class Minimapa(unittest.TestCase):
    def test_o_lugar_bate_com_o_que_foi_medido(self):
        """507 de lado, 25 da direita e 27 de baixo em 1440p com a escala em 3, e 0,334 da altura contando a folga com a escala em 2,31."""
        x, y, s = radar.spot(2560, 1440, 3.)
        self.assertAlmostEqual(s, 507, delta=1)
        self.assertAlmostEqual(2560 - x - s, 25, delta=1)
        self.assertAlmostEqual(1440 - y - s, 27, delta=1)
        x, y, s = radar.spot(1920, 1080, 2.31)
        self.assertAlmostEqual((1920 - x) / 1080, .334, delta=.004)
        self.assertAlmostEqual(radar.spot(1920, 1080, 1., True)[0], 1920 - sum(radar.spot(1920, 1080, 1.)[::2]), delta=1)         # do outro lado, a mesma folga

    def test_na_mao_e_guardado_em_partes_da_tela(self):
        for flip in (False, True):
            v = radar.place(1920, 1080, 1500, 700, 340, flip)
            self.assertEqual(radar.spot(1920, 1080, 1., flip, v), [1500, 700, 340])
            self.assertEqual(radar.sane(json.loads(json.dumps(v))), v)
        x, y, s = radar.spot(2560, 1440, 1., False, radar.place(1920, 1080, 1500, 700, 340))       # trocou a resolução: continua no mesmo canto
        self.assertAlmostEqual(s, 340 * 4 / 3, delta=1)

    def test_le_as_opcoes_do_jogo(self):
        svc = SimpleNamespace(cfg={"map_blink": 30, "map_place": None}, client=SimpleNamespace(get=lambda p: {"HUD": {"MinimapScale": 1.5, "FlipMiniMap": True}}), clips=SimpleNamespace(config=lambda: None))
        r = radar.Radar(svc)
        r.read()
        self.assertEqual((r.scale, r.flip), (1.5, True))
        svc.clips.config = lambda: SimpleNamespace(read_bytes=lambda: b"[HUD]\r\nMinimapScale=2.3100\r\nFlipMiniMap=0\r\n")
        r.read()
        self.assertEqual((r.scale, r.flip), (2.31, False))                # o arquivo do jogo vale mais: muda na hora em que você mexe
        svc.clips.config, svc.client.get = (lambda: None), mock.Mock(side_effect=RuntimeError)
        r.read()
        self.assertEqual((r.scale, r.flip), (2.31, False))                # sem ninguém para perguntar, fica o que já se sabia
        self.assertEqual((r.view()["every"], r.view(False)["every"]), (30, 0))
        svc.cfg["map_blink"] = -30
        self.assertEqual(r.view()["every"], 0)

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_pisca_no_relogio_da_partida(self):
        r = overlay.Ring.__new__(overlay.Ring)
        r.__dict__.update(app=SimpleNamespace(loose=False, edit=False), turn=None, lit=-9., settled=0, grab=None, box=None, area=None, flip=False, last=None, w=200, shown=False)
        r.show, r.draw, m, screen = mock.Mock(), mock.Mock(), {"every": 30, "scale": 1.}, [0, 0, 1920, 1080]
        on = lambda t, area=screen, m=m, ok=True: (r.beat(area, m, t, ok), r.show.call_args[0][0])[1]
        self.assertFalse(on(29))
        self.assertTrue(on(30.4))
        self.assertTrue(on(31))
        r.lit -= 9
        self.assertFalse(on(40))                                          # um pisca por vez, e curto
        self.assertFalse(on(125))                                         # o relógio pulou: você acabou de reconectar
        self.assertTrue(on(150))
        r.lit -= 9
        self.assertFalse(on(181, None))                                   # o jogo não está na tela
        self.assertFalse(on(211, screen, {"every": 0}))                   # desligado, ou fora do Rift
        self.assertFalse(on(241, screen, m, False))
        r.app.loose = True
        self.assertTrue(on(245))                                          # com o Tab, fica acesa para dar para ajeitar
        self.assertEqual(r.box, radar.spot(1920, 1080, 1.))

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_nunca_pisca_rapido_demais(self):
        """Mais de três clarões por segundo faz mal para quem tem fotossensibilidade."""
        self.assertLess(1 / (2 * overlay.Ring.BEAT), 3)
        self.assertLessEqual(overlay.Ring.LONG, 2)


class Tilt(unittest.TestCase):
    def test_quando_e_1_todos(self):
        yes = ((1, 7, 2), (1, 5, 1), (0, 6, 3), (3, 8, 4), (1, 12, 9))
        no = ((1, 4, 0), (0, 6, 12), (5, 7, 1), (2, 7, 6), (10, 9, 3), (0, 0, 0), (0, 5, 5))
        self.assertEqual(([rest.feeding(*x) for x in yes], [rest.feeding(*x) for x in no]), ([True] * len(yes), [False] * len(no)))
        self.assertFalse(rest.feeding(1, 7, 2, rift=False))              # no ARAM se morre muito mais
        self.assertTrue(rest.feeding(1, 10, 4, rift=False))

    def test_aparece_morto_e_repete_a_cada_tres(self):
        h = hud.Hud.__new__(hud.Hud)
        h.sore = None
        at = lambda k, d, a, dead=True: h.mood({"scores": {"kills": k, "deaths": d, "assists": a}, "isDead": dead}, True)
        self.assertIsNone(at(1, 4, 0))
        first = at(1, 5, 0)
        self.assertEqual((first["kda"], first["title"]), ("1/5/0", hud.CALM[0][0]))
        self.assertEqual(at(1, 5, 0), first)                             # fica até você voltar
        self.assertIsNone(at(1, 5, 0, dead=False))
        self.assertIsNone(at(1, 6, 0))                                   # a morte seguinte passa em silêncio
        self.assertIsNone(at(1, 7, 0))
        self.assertEqual(at(1, 8, 0)["title"], hud.CALM[1][0])
        self.assertIsNone(at(9, 11, 4))                                  # se recuperou: não tem mais o que avisar
        for n in range(12):
            h.mood({"scores": {"kills": 0, "deaths": 11 + 3 * n}, "isDead": True}, True)
        self.assertIsNone(h.mood({}, True))

    def test_nada_de_ordem_sobre_o_mapa(self):
        """A Riot não quer app dizendo o que fazer no meio do jogo. O conselho é para a cabeça."""
        for title, text in hud.CALM:
            for word in ("dragão", "barão", "torre", "flash", "ultimate", "ulti", "gank", "bot", "mid", "top"):
                self.assertNotIn(word, f"{title} {text}".lower().split(), (word, text))


class Pausa(unittest.TestCase):
    def setUp(self):
        self.svc = SimpleNamespace(cfg={"rest": "sempre"}, draft=SimpleNamespace(phase="InProgress"), db=SimpleNamespace(one=lambda q: self.row))
        self.row, self.r = None, rest.Rest(self.svc)

    def play(self, kda=(6, 3, 8), t=1800, end=None, mode="CLASSIC", ago=0):
        g = {"gameData": {"gameMode": mode}, "events": {"Events": [{"EventName": "GameEnd", "Result": end}] if end else []}}
        self.r.feed(g, {"me": {"scores": dict(zip(("kills", "deaths", "assists"), kda))}, "s": {"t": t}})
        self.r.game["at"] -= ago
        return self.r

    def test_so_depois_que_acaba(self):
        r = self.play(end="Win")
        for phase in ("InProgress", "Reconnect", "GameStart", "ChampSelect"):
            self.svc.draft.phase = phase
            self.assertIsNone(r.view(), phase)
        self.svc.draft.phase = "EndOfGame"
        v = r.view()
        self.assertEqual((v["long"], v["bad"], v["early"]), (300, False, False))
        self.assertAlmostEqual(v["left"], 300, delta=2)
        self.assertIn("vitória", v["title"])
        r.close()
        self.assertIsNone(r.view())
        self.play(end="Win", ago=2)                                      # partida nova: avisa de novo
        self.assertTrue(r.view())

    def test_partida_ruim_pede_mais_tempo(self):
        self.svc.draft.phase = "EndOfGame"
        self.assertEqual(self.play(end="Lose").view()["long"], 900)
        v = self.play((1, 9, 2), end="Win").view()                       # venceu, mas carregado: também pede pausa
        self.assertEqual((v["long"], v["title"]), (900, "1/9/2. Não entre em outra agora."))
        self.svc.cfg["rest"] = "ruim"
        self.assertTrue(self.play((1, 9, 2)).view())
        self.assertIsNone(self.play(end="Win").view())
        self.svc.cfg["rest"] = "nao"
        self.assertIsNone(self.play((1, 9, 2)).view())

    def test_acaba_sozinha_e_ignora_remake(self):
        self.svc.draft.phase = "Lobby"
        self.assertIsNone(self.play(ago=301).view())
        self.assertAlmostEqual(self.play(ago=240).view()["left"], 60, delta=2)
        self.assertIsNone(self.play(t=200).view())
        self.assertIsNone(rest.Rest(self.svc).view())

    def test_entrou_na_fila_antes(self):
        r = self.play(end="Lose")
        self.svc.draft.phase = "Matchmaking"
        v = r.view()
        self.assertEqual((v["early"], v["title"]), (True, "Você entrou na fila antes da hora."))
        self.assertIn("cancelar", v["text"])
        self.svc.draft.phase = "ReadyCheck"
        self.assertNotIn("cancelar", r.view()["text"])                   # recusar partida tem punição: isso o app não sugere

    def test_sem_o_aviso_do_jogo_vale_o_historico(self):
        self.svc.draft.phase = "EndOfGame"
        r = self.play()
        self.assertEqual(r.view()["long"], 300)
        self.row = {"win": 0, "ts": (time.time() - 1900) * 1000, "duration": 1800}
        self.assertEqual(r.view()["long"], 900)
        self.row = {"win": 1, "ts": 0, "duration": 1800}
        self.assertEqual(r.view()["long"], 900)                          # já sabe: não pergunta de novo
        self.row = {"win": 0, "ts": (time.time() - 90000) * 1000, "duration": 1800}
        self.assertEqual(self.play().view()["long"], 300)                # derrota de ontem não é a de agora


class PelaTela(unittest.TestCase):
    setUpClass, call = old.Servidor.__dict__["setUpClass"], old.Servidor.call

    def go(self, path, body=None):
        code, raw = self.call(path, body, **{"X-Fita": "1"})
        return code, json.loads(raw)

    def test_liga_desliga_e_ajeita(self):
        c = self.app.cfg
        c.update({"map_blink": 45})
        self.go("/api/hud", {"show": {"map": False}})
        self.assertEqual((c["map_blink"], self.go("/api/overlay")[1]["opts"]["map"], self.go("/api/overlay")[1]["map"]["every"]), (-45, "nao", 0))
        self.go("/api/hud", {"show": {"map": True}})
        self.assertEqual((c["map_blink"], self.go("/api/overlay")[1]["map"]["every"]), (45, 45))
        self.go("/api/hud", {"map": [.02, .03, .3]})
        self.assertEqual(self.go("/api/overlay")[1]["map"]["place"], [.02, .03, .3])
        self.go("/api/hud", {"reset": True})
        self.assertIsNone(self.go("/api/overlay")[1]["map"]["place"])
        self.go("/api/hud", {"show": {"tilt": False}})
        self.assertEqual(c["hud_tilt"], "nao")
        self.go("/api/hud", {"show": {"tilt": True}})
        self.assertEqual(c["hud_tilt"], "auto")
        self.go("/api/hud", {"pos": {"rest": [10, 20]}})
        self.assertEqual(self.go("/api/overlay")[1]["pos"], {"rest": [10, 20]})
        self.go("/api/hud", {"reset": True})
        c.update({"map_blink": 30})

    def test_dispensar_a_pausa(self):
        r = self.app.svc.rest
        r.game = {"at": time.time(), "t": 1800, "kda": [1, 9, 2], "rift": True, "won": False}
        self.app.svc.draft.phase = "EndOfGame"
        self.assertEqual(self.go("/api/state")[1]["rest"]["title"], "1/9/2. Não entre em outra agora.")
        self.assertTrue(self.go("/api/overlay")[1]["rest"])
        self.assertEqual(self.go("/api/rest", {}), (200, {"ok": True}))
        self.assertIsNone(self.go("/api/state")[1]["rest"])
        r.game, self.app.svc.draft.phase = None, ""


@unittest.skipUnless(overlay, "precisa de tkinter")
class Desenho(unittest.TestCase):
    """O texto dos painéis novos, sem abrir janela: uma régua de mentira com 6 de largura por letra."""
    def setUp(self):
        self.o = overlay.Overlay.__new__(overlay.Overlay)
        self.o.k, self.o.wide = 1., lambda s, font: 6 * len(s)
        self.o.ruler = lambda font: SimpleNamespace(measure=lambda s: 6 * len(s))

    def test_quebra_de_linha(self):
        rows = self.o.wrap("Empurrem a primeira onda e subam ao nível 2 antes deles: a luta é de vocês.", "small", 180)
        self.assertEqual(" ".join(rows), "Empurrem a primeira onda e subam ao nível 2 antes deles: a luta é de vocês.")
        self.assertTrue(all(6 * len(r) <= 180 for r in rows))
        cut = self.o.wrap("uma frase comprida demais para caber em duas linhas curtas deste tamanho", "small", 120, 2)
        self.assertEqual((len(cut), cut[-1][-1]), (2, "…"))
        self.assertEqual(self.o.wrap("", "small", 100), [])

    def test_resumo_curto_na_partida_e_inteiro_no_carregamento(self):
        d = overlay.SAMPLE["brief"]
        short, whole = self.o.lines_brief(d, False), self.o.lines_brief(d, True)
        self.assertEqual([c for c, _ in short], [None, None])
        self.assertIn(117, [c for c, _ in whole])
        self.assertLess(self.o.tall_brief(d, False), self.o.tall_brief(d, True))
        self.assertLessEqual(self.o.tall_brief(d, False), 165)             # com o Tab apertado, não pode cobrir o painel de baixo

    def test_pausa_fica_em_cima_do_botao_do_cliente(self):
        self.o.panels = {"rest": SimpleNamespace(w=372, h=100)}
        self.o.ground = lambda title: [320, 180, 1280, 720]
        x, y = self.o.by_button(1920, 1080)
        self.assertTrue(320 < x < x + 372 < 320 + 1280 and 180 < y < y + 100 < 180 + 720 * .9)


if __name__ == "__main__":
    unittest.main()
