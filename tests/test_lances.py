"""Highlights dos modos que o coach não analisa: o caderno que o jogo dita ao vivo, as jogadas que saem dele, o que é filmado e o que vira clipe."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import board, config, demo, film, live, modes, moments
from fita.config import Config
from fita.db import DB
from fita.service import Service

FFMPEG = shutil.which("ffmpeg")
SCENE = "-f lavfi -i testsrc2=s=320x180:r=15"
n_ = iter(range(1, 10 ** 6))
NAMES = {i: n for i, n in enumerate("Ahri Vi Darius Jinx Lulu Garen Lee Zed Caitlyn Soraka".split())}
ALL = {5, 6, 7, 8, 9}


def book(kills, mode="KIWI", place=12, me=0, end=1200, pulse=(), people=None, **kw):
    """Um caderno à mão: os cinco primeiros são seus. kills: (hora, quem, em quem, ajudantes)."""
    return dict({"mode": mode, "place": place, "me": me, "win": True, "people": people or [[i, i < 5, False] for i in range(10)], "kda": [0, 0, 0], "kills": [list(k) for k in kills], "takes": [], "downs": [], "aces": [],
                 "pulse": [list(p) for p in pulse], "end": end}, **kw)


def found(log, place=None):
    return moments.find(log, NAMES.get, place)


def titles(log, place=None):
    return [h["title"] for h in found(log, place)]


class Caderno(unittest.TestCase):
    """O pacote é o da API ao vivo do LoL, com os nomes de evento que o jogo manda de verdade."""
    champ = staticmethod(lambda p: {"Ahri": 103, "Garen": 86, "Karthus": 30}.get(p["championName"]))

    def packet(self, events, t=600, mode="KIWI"):
        p = lambda name, champ, team, bot=False: {"championName": champ, "riotIdGameName": "" if bot else name, "summonerName": name, "riotId": "" if bot else name + "#BR1", "team": team, "isBot": bot, "scores": {"kills": 7, "deaths": 2, "assists": 9}}
        g = {"gameData": {"gameMode": mode, "gameTime": t, "mapNumber": 12}, "allPlayers": [p("Amigo", "Garen", "ORDER"), p("Eu Mesmo", "Ahri", "ORDER"), p("Karthus Bot", "Karthus", "CHAOS", True)],
             "events": {"Events": [dict(e, EventID=i) for i, e in enumerate(events)]}}
        return g, {"me": g["allPlayers"][1], "s": {"t": t, "hp": 300, "hpm": 2000, "aa": 2, "ea": 1, "dead": False}}

    def test_passa_a_limpo(self):
        k = lambda t, who, whom, *a: {"EventName": "ChampionKill", "EventTime": t, "KillerName": who, "VictimName": whom, "Assisters": list(a)}
        g, x = self.packet([{"EventName": "GameStart", "EventTime": .02}, k(88.06, "Eu Mesmo", "Karthus Bot", "Amigo"), k(120, "Turret_TChaos_L1_P3_671196429_0", "Amigo"), k(150, "Minion_T200L1S10N0062", "Eu Mesmo"),
                            {"EventName": "Ace", "EventTime": 88.06, "Acer": "Eu Mesmo", "AcingTeam": "ORDER"}, {"EventName": "BaronKill", "EventTime": 300, "KillerName": "Eu Mesmo", "Stolen": "True", "Assisters": []},
                            {"EventName": "DragonKill", "EventTime": 310, "KillerName": "Amigo", "DragonType": "Elder", "Stolen": "False", "Assisters": []}, {"EventName": "HeraldKill", "EventTime": 116, "Stolen": "False", "Assisters": []},
                            {"EventName": "TurretKilled", "EventTime": 314, "KillerName": "Amigo", "TurretKilled": "Turret_TChaos_L1_P3_1_0", "Assisters": []}, {"EventName": "InhibKilled", "EventTime": 400, "KillerName": "Karthus Bot", "InhibKilled": "Barracks_T1_C1", "Assisters": []},
                            {"EventName": "GameEnd", "EventTime": 599, "Result": "Win"}])
        log = moments.note(None, g, x, self.champ)
        self.assertEqual(log["people"], [[86, True, False], [103, True, False], [30, False, True]])
        self.assertEqual(log["kills"], [[88.1, 1, 2, [0]], [120, -1, 0, []], [150, -1, 1, []]])
        self.assertEqual(log["takes"], [[300, 1, "BaronKill", True, False], [310, 0, "DragonKill", False, True], [116, -1, "HeraldKill", False, False]])
        self.assertEqual((log["downs"], log["aces"], log["win"], log["kda"], log["me"]), ([[314, "torre", False], [400, "inibidor", True]], [[88.1, True]], True, [7, 2, 9], 1))
        self.assertEqual(log["pulse"], [[600, 15, 2, 1, 0]])
        text = json.dumps(log, ensure_ascii=False)
        self.assertFalse([n for n in ("Eu Mesmo", "Amigo", "Karthus Bot") if n in text])                    # nome de ninguém vai para o disco

    def test_uma_leitura_depois_da_outra(self):
        g, x = self.packet([{"EventName": "GameEnd", "EventTime": 599, "Result": "Lose"}])
        a = moments.note(None, g, x, self.champ)
        g2, x2 = self.packet([], 602)
        b = moments.note(a, g2, x2, self.champ)
        c = moments.note(b, g2, x2, self.champ)                                                       # a mesma leitura duas vezes não conta em dobro
        self.assertEqual((len(b["pulse"]), len(c["pulse"]), c["win"], c["end"]), (2, 2, False, 602))
        json.dumps(c)

    def test_treino_de_verdade(self):
        """Sozinho contra um bot, cada abate vem com um Ace: não é um Ace de verdade."""
        k = lambda t: {"EventName": "ChampionKill", "EventTime": t, "KillerName": "Eu Mesmo", "VictimName": "Karthus Bot", "Assisters": []}
        ev = [e for t in (274, 339, 384) for e in (k(t), {"EventName": "Ace", "EventTime": t, "Acer": "Eu Mesmo", "AcingTeam": "ORDER"})]
        g, x = self.packet(ev, 700, "PRACTICETOOL")
        g["gameData"]["mapNumber"], g["allPlayers"] = 11, g["allPlayers"][1:]
        self.assertEqual(moments.find(moments.note(None, g, x, self.champ), str), [])


class Jogadas(unittest.TestCase):
    def test_sequencia_vale_menos_na_ponte(self):
        run = lambda n: [(100 + 4 * i, 0, 5 + i, []) for i in range(n)]
        self.assertEqual([[(h["title"], h["tier"]) for h in found(book(run(n)))] for n in (2, 3, 4, 5)], [[], [("Abate triplo", "B")], [("Quadra kill", "A")], [("Penta kill", "S")]])
        self.assertEqual([(h["title"], h["tier"]) for h in found(book(run(2), "SWIFTPLAY", 11))], [("Abate duplo", "C")])           # no Rift, duplo já é jogada
        h = found(book(run(3)))[0]
        self.assertEqual((h["text"], h["victims"], h["cuts"], h["at"], h["t"], h["group"], h["x"]), ("Aos 1:40. Derrubou Garen, Lee e Zed em 8 segundos.", [5, 6, 7], [[91, 113]], [100, 104, 108], 100, "abates", None))

    def test_ritmo_do_jogo(self):
        """Dez segundos entre um abate e outro, e trinta para o quinto."""
        self.assertEqual([len(r) for r in moments.runs([[t] for t in (0, 10, 21, 30, 39, 48, 77, 80)])], [2, 5, 1])

    def test_ultimo_de_pe(self):
        kills = [(300, 7, 1, []), (302, 7, 2, []), (303, 8, 3, []), (305, 8, 4, []), (309, 0, 7, []), (316, 0, 8, [])]
        pulse = [(t, 60, max(1, 5 - sum(k[0] <= t and k[2] < 5 for k in kills)), 5 - sum(k[0] <= t and k[2] >= 5 for k in kills), 0) for t in range(290, 340, 2)]
        h, = found(book(kills, pulse=pulse))
        self.assertEqual((h["title"], h["tier"], "Abate duplo" in h["tags"]), ("Sozinho contra 5", "A", True))
        self.assertIn("Só sobrava você contra 5, e ainda deu para derrubar Zed e Caitlyn e sair vivo.", h["text"])
        self.assertEqual(titles(book(kills, pulse=[(*p[:2], 5, *p[3:]) for p in pulse])), [])                  # com o time de pé, é só um duplo na ponte
        dead = kills + [(318, 9, 0, [])]
        self.assertNotIn("sair vivo", found(book(dead, pulse=pulse))[0]["text"])

    def test_luta_com_menos_gente(self):
        kills = [(400, 0, 5, [1]), (403, 1, 6, [0]), (405, 0, 7, []), (408, 8, 1, [])]
        pulse = [(398, 90, 3, 5, 0), (402, 80, 3, 4, 0), (410, 70, 2, 2, 0)]
        h = found(book(kills, pulse=pulse))[0]
        self.assertEqual(h["title"], "Luta ganha em 3 contra 5")
        self.assertIn("Eram 3 de vocês vivos contra 5, e a luta terminou 3 a 1, com você em 3 abates.", h["text"])
        self.assertNotIn("Luta ganha em 3 contra 5", titles(book(kills, "URF", 11, pulse=pulse)))              # no Rift, vivo não quer dizer que estava na luta

    def test_por_um_fio(self):
        one = [(200, 0, 5, [])]
        hurt = [(198, 40, 5, 5, 0), (202, 4, 5, 4, 0), (206, 5, 5, 4, 0)]
        self.assertEqual([(h["title"], h["tier"]) for h in found(book(one, pulse=hurt))], [("Virou com 4% de vida", "C")])
        self.assertEqual(titles(book([(200, 0, 5, [1])], pulse=hurt)), [])                                        # com ajuda, e um abate só, não
        self.assertEqual(titles(book(one + [(205, 6, 0, [])], pulse=hurt)), [])                                 # morreu logo depois
        self.assertEqual(titles(book(one, pulse=[(200, 0, 5, 5, 1), (202, 60, 5, 5, 0)])), [])                    # morto aparece com zero de vida: isso não é virada

    def test_arena(self):
        """Lá a lista de times não diz quem é a dupla: sai de quem divide abate com você."""
        people = [[i, i % 2 == 0, False] for i in range(16)]
        kills = [(100, 0, 6, [1]), (300, 7, 1, [6]), (309, 0, 7, []), (315, 0, 6, []), (500, 1, 8, [0])]
        log = book(kills, "CHERRY", 30, people=people)
        self.assertEqual(moments.friends(log), {0, 1})
        h = found(log)[0]
        self.assertEqual((h["title"], h["tags"]), ("Virada depois de perder a dupla", ["Abate duplo"]))
        self.assertEqual([s[2] for s in h["stage"]["seats"].values()], [True, True, False, False])
        self.assertEqual(titles(log, 1)[1:], ["O lance do título"])
        self.assertNotIn("Virada depois de perder a dupla", titles(book(kills[:4] + [(317, 8, 0, [])] + kills[4:], "CHERRY", 30, people=people)))      # derrubou, mas caiu dois segundos depois
        self.assertNotIn("O lance do título", titles(book(kills[:-1] + [(500, 9, 8, [])], "CHERRY", 30, people=people), 1))        # o último abate não teve a sua mão
        self.assertNotIn("Virada depois de perder a dupla", titles(book(kills[:2] + [(360, 0, 7, [])], "CHERRY", 30, people=people)))      # outra rodada

    def test_objetivo_torre_e_sequencia(self):
        log = book([], "URF", 11, takes=[[700, 0, "BaronKill", True, False], [800, 0, "DragonKill", False, False], [900, 0, "DragonKill", True, True], [950, 3, "BaronKill", True, False]])
        self.assertEqual([(h["title"], h["group"]) for h in found(log)], [("Roubou o Dragão Ancião", "objetivos"), ("Roubou o Barão", "objetivos")])
        many = [(100 + 40 * i, 0, 5 + i % 5, []) for i in range(9)]
        h = next(h for h in found(book(many)) if h["kind"] == "spree")
        self.assertEqual((h["title"], len(h["cuts"])), ("9 abates sem morrer", 9))
        self.assertIn("Garen 2 vezes", h["text"])
        self.assertEqual(titles(book(many[:7])), [])
        shut = [(100 + 20 * i, 7, i % 4 + 1, []) for i in range(8)] + [(400, 0, 7, [1])]
        self.assertEqual(titles(book(shut)), ["Acabou com a sequência"])

    def test_um_contra_um_e_bots(self):
        duel = book([(300, 0, 1, [])], "CLASSIC", 11, people=[[103, True, False], [238, False, False]])
        self.assertEqual([(h["title"], h["tier"]) for h in moments.find(duel, str)], [("Ganhou o mano a mano", "B")])
        run = [(100 + 4 * i, 0, 5 + i, []) for i in range(5)]
        bots = [[i, i < 5, i >= 5] for i in range(10)]
        self.assertEqual([(h["title"], h["score"]) for h in found(book(run, "CLASSIC", 11, people=bots))], [("Penta kill", 60)])
        self.assertEqual([(h["title"], h["tier"]) for h in found(book([(300, 0, 5, [])], "SWIFTPLAY", 11))], [("Abate solo", "C")])

    def test_todos_por_um_repete_o_nome(self):
        people = [[1, i < 5, False] for i in range(10)]
        h = moments.find(book([(100 + 3 * i, 0, 5 + i, []) for i in range(3)], "ONEFORALL", 11, people=people), {1: "Lux"}.get)[0]
        self.assertEqual(h["text"], "Aos 1:40. Derrubou Lux 3 vezes em 6 segundos.")

    def test_no_maximo_oito(self):
        many = [(100 + 60 * n + 3 * i, 0, 5 + i, []) for n in range(14) for i in range(3)]
        dies = [(130 + 60 * n, 5, 0, []) for n in range(14)]
        l = found(book(many + dies, end=2000))
        self.assertEqual((len(l), sorted(l, key=lambda h: -h["score"]) == l), (moments.MOST, True))

    def test_vazio_e_torto(self):
        self.assertEqual(found(book([])), [])
        self.assertEqual(found(book([(5, -1, 0, []), (9, 0, -1, []), (11, 3, 5, [0])])), [])

    def test_a_lista_ao_lado_do_video(self):
        kills = [(100, 0, 5, [1]), (104, 0, 6, []), (108, 0, 7, []), (400, 9, 2, [])]
        s = found(book(kills, downs=[[112, "torre", False], [500, "torre", True]]))[0]["stage"]
        self.assertEqual((s["flat"], s["me"], [k[0] for k in s["kills"]], [d[0] for d in s["downs"]]), (True, 1, [100, 104, 108], [112]))
        self.assertTrue({str(k[3]) for k in s["kills"]} | {str(k[4]) for k in s["kills"]} | {str(i) for k in s["kills"] for i in k[5]} <= set(s["seats"]))


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="lances")
        env = mock.patch.dict(os.environ, {"FITA_FILM": SCENE, "FITA_VIDEOS": self.dir + "/videos", **({"FITA_FFMPEG": FFMPEG} if FFMPEG else {})})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)
        c = Config()
        c.values = dict(c.values, weights=dict(config.DEFAULTS["weights"]), film=True, film_off=[], film_space=10, film_sound="nao", queues=[420, 440])
        self.s = Service(c, DB(Path(old.TMP) / f"lances-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.db.set("owner", "eu")
        self.f = self.s.film
        self.f.home, self.f.how, self.f.sure = Path(self.dir) / "gravando", "gdi/cpu", False

    def queue(self, q):
        self.s.client.get = lambda path, q=q: {"gameData": {"queue": {"id": q}}}


class Escolha(Base):
    def test_todos_menos_os_desmarcados(self):
        asked = lambda q, mode: (self.queue(q), self.f.asked({"mode": mode}))[1]
        for q, mode in ((420, "CLASSIC"), (400, "CLASSIC"), (480, "SWIFTPLAY"), (450, "ARAM"), (2400, "KIWI"), (1700, "CHERRY"), (900, "ARURF"), (3140, "PRACTICETOOL"), (0, "CLASSIC"), (890, "CLASSIC"), (9999, "MODO_NOVO")):
            self.assertTrue(asked(q, mode), (q, mode))
        self.s.cfg.update({"film_off": ["caos", "treino", "bots", "nada disso", 7]})
        self.assertEqual(self.s.cfg["film_off"], ["caos", "treino", "bots"])
        self.assertEqual([asked(q, m) for q, m in ((2400, "KIWI"), (3140, "PRACTICETOOL"), (890, "CLASSIC"), (450, "ARAM"), (420, "CLASSIC"))], [False, False, False, True, True])
        self.s.cfg.update({"film_off": ["outros"]})
        self.assertEqual([asked(None, "CLASSIC"), asked(0, "CLASSIC"), asked(None, "KIWI")], [True, False, True])          # o cliente não disse a fila: na dúvida, filma
        self.s.client.get = mock.Mock(side_effect=RuntimeError("fechado"))
        self.assertTrue(self.f.asked({"mode": "CLASSIC"}))
        self.s.cfg.update({"film_off": []})
        self.assertEqual([m[2] for m in self.f.view()["modes"]], [True] * len(modes.KINDS))

    def test_a_partida_ao_vivo_enche_o_caderno(self):
        g = demo.live_packet(1400, True)
        with mock.patch.object(film.Film, "able", True), mock.patch.object(film.Film, "follow", lambda self, reel: None):
            self.f.feed(g, live.sample(g))
            self.assertEqual((self.f.now["mode"], self.f.now["log"]["people"][2][0], len(self.f.now["log"]["kills"])), ("KIWI", 103, 1))
            a = self.f.now
            g2 = demo.live_packet(1402, True)
            self.f.feed(g2, live.sample(g2))
            self.assertIs(self.f.now, a)
            self.assertEqual(len(a["log"]["pulse"]), 2)
            g3 = demo.live_packet(1404)
            self.f.feed(g3, live.sample(g3))                                 # outro modo é outra partida
            self.assertIsNot(self.f.now, a)
            self.s.cfg.values["film"], self.f.now = False, None
            self.f.feed(g3, live.sample(g3))
            self.assertIsNone(self.f.now)


@unittest.skipUnless(FFMPEG, "precisa do ffmpeg")
class Corte(Base):
    KILLS = [(20, 0, 5, []), (24, 0, 6, []), (28, 0, 7, [])]

    def reel(self, mode="KIWI", place=12, queue=2400, ago=3600, champ=103, ended=60, kills=None, **kw):
        """Uma gravação de um minuto pronta no disco."""
        t0 = int(time.time() - ago)
        self.f.home.mkdir(parents=True, exist_ok=True)
        src = self.f.home / f"{t0}-1.mkv"
        subprocess.run([FFMPEG, "-loglevel", "error", *SCENE.split(), "-t", "60", "-c:v", "libx264", "-preset", "ultrafast", "-g", "15", str(src)], check=True)
        log = book(self.KILLS if kills is None else kills, mode, place, end=60, people=[[champ, True, False], *([i, i < 5, False] for i in range(1, 10))])
        r = dict({"started": t0, "champ": "ahri", "who": None, "mode": mode, "queue": queue, "marks": [[t0 + t, t] for t in range(0, 61, 2)], "ended": time.time() - ended, "log": log,
                  "parts": [{"file": str(src), "zero": t0, "len": 60, "done": True, "how": "gdi/cpu"}]}, **kw)
        (self.f.home / f"{t0}.json").write_text(json.dumps(r))
        return r

    def row(self, r, mid="BR1_77", queue=2400, mode="KIWI", champ=103, who="eu", place=0):
        self.s.db.run(f"INSERT OR REPLACE INTO board({board.COLS}) VALUES({','.join('?' * 20)})", who, mid, queue, mode, (r["started"] - 70) * 1000, 1100, champ, 0, 0, 9, 3, 12, 40, 9000, 21000, 17, place, "[]", "[4, 32]", "[]")

    def harvest(self):
        self.f.harvest()
        end = time.time() + 30
        while self.f.cutting and time.time() < end:
            time.sleep(.05)

    clips = lambda self: [dict(r) for r in self.s.db.all("SELECT match_id, kind, title, file, who FROM clips ORDER BY id")]

    def test_aram_com_a_partida_no_historico(self):
        self.row(self.reel())
        with mock.patch.object(self.s, "report", side_effect=AssertionError("não tem análise")):
            self.harvest()
            l = self.s.highlights()
        c, = self.clips()
        self.assertEqual((c["match_id"], c["kind"], c["title"], c["who"], self.f.reels(), list(self.f.home.iterdir())), ("BR1_77", "high", "Abate triplo", "eu", [], []))
        self.assertIn("ARAM Desordem", Path(c["file"]).name)
        self.assertAlmostEqual(film.length(c["file"]), 25, delta=1.5)                                   # do 11 ao 33, com folga
        self.assertEqual([(h["title"], h["mode"], h["mode_name"], h["deep"], h["win"], h["kda"], h["champ"], h["match"], h["stage"]["flat"]) for h in l], [("Abate triplo", "caos", "ARAM: Desordem", False, False, [9, 3, 12], 103, "BR1_77", True)])
        self.assertEqual(self.f.made["clips"], 1)
        r = next(r for r in board.view(self.s)["rows"] if r["id"] == "BR1_77")
        self.assertEqual((r["high"], r["deep"]), (1, False))
        self.assertEqual([h["title"] for h in board.game(self.s, "BR1_77")["high"]], ["Abate triplo"])
        self.s.db.set("owner", "outra")
        self.assertEqual(self.s.highlights(), [])                                                         # é da conta que jogou

    def test_partida_sem_jogada_nenhuma(self):
        self.row(self.reel(kills=[]))
        self.harvest()
        self.assertEqual((self.clips(), self.s.highlights(), self.f.reels()), ([], [], []))                    # a gravação vai embora do mesmo jeito

    def test_antes_de_chegar_ao_historico(self):
        r = self.reel(ended=60)
        self.harvest()
        self.assertEqual((self.clips(), len(self.f.reels()), self.f.ripe()), ([], 1, False))                # acabou agora há pouco: espera
        r["ended"] = time.time() - film.LATE - 5
        (self.f.home / f"{r['started']}.json").write_text(json.dumps(r))
        self.assertTrue(self.f.ripe())
        self.harvest()
        c, = self.clips()
        self.assertEqual((c["match_id"], self.s.highlights()[0]["kda"]), (f"vivo_{r['started']}", [0, 0, 0]))
        self.row(r, "BR1_90")                                                                              # a partida apareceu: o clipe passa a ser dela
        self.harvest()
        self.assertEqual(([c["match_id"] for c in self.clips()], [(h["match"], h["kda"]) for h in self.s.highlights()]), (["BR1_90"], [("BR1_90", [9, 3, 12])]))

    def test_pedaco_do_viego_no_nome_do_possuido(self):
        """Até a 1.1.22, cada posse do Viego gravava outro arquivo da mesma partida, no nome de quem ele possuiu. Isso não pode ficar no quadro como jogada repetida."""
        r = self.reel("CHERRY", 30, 1750, champ=85, ended=film.LATE + 5)
        self.harvest()
        self.assertEqual([h["champ"] for h in self.s.highlights()], [85])                                  # sem a partida na lista, não dá para saber
        file = Path(self.clips()[0]["file"])
        self.row(r, "BR1_91", 1750, "CHERRY", 234, place=1)
        self.harvest()
        self.assertEqual((self.s.highlights(), self.clips(), file.exists()), ([], [], False))
        self.reel("CHERRY", 30, 1750, champ=85)
        self.harvest()                                                                                     # com ela na lista, nem chega a virar clipe
        self.assertEqual((self.s.highlights(), self.clips(), self.f.reels()), ([], [], []))

    def test_outra_partida_no_mesmo_horario_nao_e_pedaco(self):
        for mode, place, queue, champ in (("PRACTICETOOL", 11, 3140, 103), ("CHERRY", 30, 1750, 0)):        # treino antes da partida, e campeão que o app ainda não conhece
            r = self.reel(mode, place, queue, champ=champ, ended=film.LATE + 5)
            self.row(r, "BR1_92", 1750, "CHERRY", 234, place=1)
            self.harvest()
            self.harvest()
            self.assertEqual([h["match"] for h in self.s.highlights()], [f"vivo_{r['started']}"], mode)
            self.s.db.run("DELETE FROM plays")

    def test_treino_sozinho_nao_espera(self):
        self.reel("PRACTICETOOL", 11, 3140, ended=8)
        self.assertTrue(self.f.ripe())
        self.harvest()
        self.assertEqual([(h["title"], h["mode_name"]) for h in self.s.highlights()], [("Abate triplo", "Modo de Treino")])

    def test_ranqueada_espera_a_analise(self):
        r = self.reel("CLASSIC", 11, 420, ended=film.LATE + 60)
        self.row(r, "BR1_5", 420, "CLASSIC")
        self.harvest()
        self.assertEqual((self.clips(), len(self.f.reels()), self.f.ripe()), ([], 1, False))
        self.s.db.set("skipped", ["BR1_5"])                                                                # o coach desistiu dela: o que o jogo contou ainda vale
        self.harvest()
        self.assertEqual([c["match_id"] for c in self.clips()], ["BR1_5"])

    def test_ranqueada_que_nunca_apareceu(self):
        self.reel("CLASSIC", 11, 420, ago=film.OLD + 600, ended=film.OLD)
        self.harvest()
        self.assertEqual(([c["title"] for c in self.clips()], self.f.reels()), (["Abate triplo"], []))          # antes, ela ia para o lixo inteira

    def test_normal_que_o_coach_nao_analisa(self):
        self.row(self.reel("CLASSIC", 11, 400), "BR1_6", 400, "CLASSIC")
        self.harvest()
        self.assertEqual([(h["mode"], h["title"]) for h in self.s.highlights()], [("normal", "Abate triplo")])

    def test_gravacao_da_versao_antiga(self):
        r = self.reel()
        del r["log"]
        (self.f.home / f"{r['started']}.json").write_text(json.dumps(r))
        self.row(r)
        self.harvest()
        self.assertEqual((self.clips(), len(self.f.reels()), self.f.ripe()), ([], 1, False))

    def test_corte_que_falha_nao_repete_para_sempre(self):
        self.row(self.reel())
        with mock.patch.object(film.Film, "cut", side_effect=OSError("disco")), mock.patch.object(film.traceback, "print_exc"):
            for left in (1, 1, 0):
                self.harvest()
                self.assertEqual(len(self.f.reels()), left)
                self.assertFalse(self.f.ripe())
        self.assertIn("fita.log", self.f.why)


if __name__ == "__main__":
    unittest.main()
