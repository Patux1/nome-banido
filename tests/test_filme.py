"""A gravação da partida, os clipes cortados dela e a trajetória do elo."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fita as base  # noqa: E402
from fita import demo, film, ladder, opgg, sound
from fita.config import Config
from fita.service import Service

FFMPEG = shutil.which("ffmpeg")
SCENE = "-f lavfi -i testsrc2=s=320x180:r=15"


def service(name, **env):
    db, st = base.fresh(name)
    return Service(Config(), db, demo.FakeClient(), demo.fake_opgg, demo.static)


class Relogio(unittest.TestCase):
    def test_pausa_nao_desloca_o_lance(self):
        # partida de 0 a 600, pausada 90 segundos aos 300
        marks = [[1000 + t, t] for t in range(0, 301, 2)] + [[1090 + t, t] for t in range(302, 601, 2)]
        self.assertAlmostEqual(film.warp(marks, 100), 1100)
        self.assertAlmostEqual(film.warp(marks, 450), 1540)
        self.assertAlmostEqual(film.warp(marks, 700), 1790)         # depois da última leitura, segue no mesmo passo
        self.assertAlmostEqual(film.warp(marks, -5), 995)
        for t in (12.5, 299, 480):
            self.assertAlmostEqual(film.Film.game_time(marks, film.warp(marks, t)), t, 1)

    def test_poucas_leituras(self):
        self.assertIsNone(film.warp([], 10))
        self.assertEqual(film.warp([[1000, 50]], 60), 1010)

    def test_tamanho_do_video(self):
        self.assertEqual(film.fit(1920, 1080, 1080), (1920, 1080))
        self.assertEqual(film.fit(2560, 1440, 1080), (1920, 1080))
        self.assertEqual(film.fit(1280, 720, 1080), (1280, 720))    # não estica janela pequena
        for w, h in ((1365, 767), (3440, 1440), (1, 1)):
            a, b = film.fit(w, h, 720)
            self.assertFalse(a % 2 or b % 2)

    def test_pedaco_certo_da_gravacao(self):
        f = film.Film.where
        reel = {"marks": [[100, 0], [1300, 1200]], "parts": [{"file": "a", "zero": 100, "len": 300, "done": True}, {"file": "b", "zero": 410, "len": 90}, {"file": "c", "zero": 700, "len": 600, "done": True}]}
        self.assertEqual(f(None, reel, 50, 70), ("a", 50, 70))
        self.assertEqual(f(None, reel, 290, 320), ("a", 290, 300))       # a câmera caiu no meio do lance: fica o que deu
        self.assertEqual(f(None, reel, 500, 520), ("b", 190, 210))       # o app caiu no segundo pedaço, então o tamanho anotado dele não vale
        self.assertEqual(f(None, reel, 640, 660), ("c", 40, 60))
        self.assertIsNone(f(None, reel, 302, 308))                       # sem câmera nesse trecho


    def test_o_que_vira_video(self):
        rep = {"high": [{"title": "Abate solo", "cuts": [[100, 114]], "score": 20}], "findings": [
            {"title": "Farm abaixo da média", "clips": [[300, 360, 0, 0, 0], [420, 480, 0, 0, 0], [540, 600, 0, 0, 0]]},
            {"title": "Pego longe do time", "clips": [[700, 720, 1, 0, 0], [800, 820, 1, 0, 0], [900, 920, 1, 0, 0], [1000, 1020, 1, 0, 0]]},
            {"title": "Jogou no escuro", "clips": [[702, 722, 1, 0, 0]]}, {"title": "Sem momento", "clips": None}]}
        got = [(w["title"], w["cuts"][0][0]) for w in film.Film.wanted(rep)]
        self.assertEqual(got, [("Abate solo", 100), ("Farm abaixo da média", 300), ("Pego longe do time", 700), ("Pego longe do time", 800), ("Pego longe do time", 900)])
        self.assertEqual(film.Film.wanted({}), [])


class Receitas(unittest.TestCase):
    def test_ordem_por_windows(self):
        with mock.patch.object(film, "old_windows", lambda: False):
            self.assertEqual(film.recipes(30, 7)[0][0], "janela/nvenc")
        with mock.patch.object(film, "old_windows", lambda: True):       # no 10, gravar a janela pinta uma borda amarela
            self.assertEqual(film.recipes(30, 7)[0][0], "tela/nvenc")
        keys = [r[0] for r in film.recipes(30, 7)]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual({k.split("/")[0] for k in keys}, {"janela", "tela", "gdi"})

    def test_linha_de_comando(self):
        s = service("linha")
        win = (4242, 2560, 1440, 777, 10, 20, True)              # 777 é o monitor, que para o FFmpeg é o segundo
        with mock.patch.object(film, "engine", lambda: Path("ffmpeg")), mock.patch.object(film, "outputs", lambda: [555, 777]):
            a = " ".join(s.film.command("janela/nvenc", win, "x.mkv", 60))
            self.assertIn("gfxcapture=hwnd=4242:width=1920:height=1080:", a)
            self.assertIn("-t 60", a)
            b = " ".join(s.film.command("tela/amf", win, "x.mkv"))
            self.assertIn("ddagrab=output_idx=1:framerate=30:video_size=2560x1440:offset_x=10:offset_y=20", b)
            self.assertIn("monitor_idx=0", " ".join(s.film.command("janela/qsv", None, "x.mkv")))
            self.assertIn(":width=1280:height=720:", " ".join(s.film.command("janela/cpu", win, "x.mkv")))      # sem a placa de vídeo, só o leve
            for key, _, _ in film.recipes(30, 7):
                if not key.startswith("gdi"):
                    self.assertIn("-an", s.film.command(key, win, "x.mkv"))                # o som é gravado à parte


@unittest.skipUnless(FFMPEG, "precisa do ffmpeg")
class Gravacao(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="filme")
        self.env = mock.patch.dict(os.environ, {"FITA_FILM": SCENE, "FITA_VIDEOS": self.dir + "/videos", "FITA_FFMPEG": FFMPEG})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def make(self, name):
        s = service(name)
        s.film.home, s.film.how, s.film.sure = Path(self.dir) / "gravando", "", False
        s.cfg.values.update(film=True, film_space=10, film_sound="jogo")
        return s

    def test_tela_preta_nao_serve(self):
        s = self.make("preta")
        self.assertTrue(s.film.works("gdi/cpu", None))
        os.environ["FITA_FILM"] = "-f lavfi -i color=black:s=320x180:r=15"
        self.assertFalse(s.film.works("gdi/cpu", None))
        self.assertIsNone(s.film.choose())
        self.assertEqual(s.film.how, "")

    def test_ajustes_estranhos(self):
        c = Config()
        for v, fica in (("tela/nvenc-m", "tela/nvenc-m"), (99, ""), (None, ""), ("calc.exe", ""), ("tela/x; rm", "")):
            c.update({"film_how": v})
            self.assertEqual(c["film_how"], fica)
        for v, fica in ((0, 1), (9999, 500), ("20", 20)):
            c.update({"film_space": v})
            self.assertEqual(c["film_space"], fica)
        with self.assertRaises(ValueError):
            c.update({"film_quality": "8k"})
        c.update({"film_space": 10, "film_how": ""})

    def test_o_que_o_teste_achou_fica_guardado(self):
        s = self.make("guardado")
        self.assertEqual(s.film.choose(), "gdi/cpu")
        self.assertFalse(s.film.sure)                             # sem o LoL aberto, falta conferir com a janela do jogo
        with mock.patch.object(s.film, "works", side_effect=AssertionError("não devia testar de novo")):
            self.assertEqual(s.film.choose(), "gdi/cpu")
        self.assertEqual(s.film.choose((1, 640, 360, 0, 0, 0, True)), "gdi/cpu")
        self.assertTrue(s.film.sure)
        self.assertEqual(s.cfg["film_how"], "gdi/cpu")

    def test_botao_de_testar(self):
        s = self.make("botao")
        r = s.film.test()
        self.assertRegex(r["url"], r"^/clip/teste\.mp4\?\d+$")
        self.assertEqual((r["how"], r["window"]), ("o processador", False))
        self.assertGreater(film.length(s.clips.file("teste.mp4")), 3)

    def test_so_filma_ranqueada_e_normal(self):
        s = self.make("modos")
        x = {"s": {"t": 10}, "me": {"rawChampionName": "game_character_displayname_Ahri"}}
        s.film.feed({"gameData": {"gameMode": "ARAM"}}, x)
        self.assertIsNone(s.film.now)
        s.cfg.values["film"] = False
        s.film.feed({"gameData": {"gameMode": "CLASSIC"}}, x)
        self.assertIsNone(s.film.now)

    def test_outra_partida_e_disco_cheio(self):
        s, calls = self.make("outra"), []
        with mock.patch.object(film.Film, "follow", lambda self, reel: calls.append(reel["champ"])):
            f = s.film
            f._feed(100, "ahri", 5000)
            f._feed(102, "ahri", 5002)
            self.assertEqual(calls, ["ahri"])
            f._feed(104, "ahri", 5300)                            # pausa comprida: o relógio do jogo não volta, então é a mesma
            self.assertEqual(calls, ["ahri"])
            f._feed(3, "ahri", 6000)
            self.assertEqual(calls, ["ahri", "ahri"])
            f._feed(5, "zed", 6002)
            self.assertEqual(calls, ["ahri", "ahri", "zed"])
            f.now = None
            with mock.patch.object(film.shutil, "disk_usage", lambda p: mock.Mock(free=1 << 30)):
                f._feed(20, "lux", 7000)
                self.assertIn("4 GB", f.why)
                f._feed(22, "lux", 7002)
            self.assertIsNone(f.now)
            f._feed(24, "lux", 7004)                              # desistiu desta: só volta a tentar na próxima
            self.assertEqual(len(calls), 3)
            f._feed(1, "lux", 9000)
            self.assertEqual(calls[-1], "lux")

    def test_monitor_em_outra_placa(self):
        s, tried = self.make("placa"), []
        with mock.patch.object(film, "WIN", True), mock.patch.object(film, "outputs", lambda: [555]), mock.patch.object(film, "old_windows", lambda: True), \
                mock.patch.object(film.Film, "works", lambda self, k, win: tried.append(k)):
            self.assertIsNone(s.film.choose((1, 1920, 1080, 777, 0, 0, True)))
            self.assertFalse([k for k in tried if k.startswith("tela")])          # gravaria o monitor errado
            tried.clear()
            s.film.choose((1, 1920, 1080, 555, 0, 0, True))
            self.assertEqual(tried[0], "tela/nvenc")

    def test_fila_que_o_app_nao_analisa(self):
        s = self.make("fila")
        s.cfg.values["queues"] = [420, 440]
        for q, want in ((420, True), (490, False), (-1, False), (None, True)):
            with mock.patch.object(s.client, "get", lambda path, q=q: {"gameData": {"queue": {"id": q}}}):
                self.assertEqual(s.film.asked(), want, q)
        with mock.patch.object(s.client, "get", side_effect=RuntimeError("fechado")):
            self.assertTrue(s.film.asked())
        with mock.patch.object(film.Film, "asked", lambda self: False):
            s.film._feed(500, "ahri", time.time())
            s.film.worker.join(3)
            self.assertIsNone(s.film.now)
            s.film._feed(502, "ahri", time.time())                    # a mesma partida: nem tenta de novo
            self.assertIsNone(s.film.now)
            self.assertEqual((s.film.reels(), s.film.why), ([], ""))

    def test_jogo_ainda_abrindo(self):
        """Tela preta no começo não pode fazer ele desistir da partida inteira."""
        s, naps = self.make("abrindo"), []
        os.environ["FITA_FILM"] = "-f lavfi -i color=black:s=320x180:r=15"

        def nap(sec):
            if sec == 12:
                naps.append(sec)
                os.environ["FITA_FILM"] = "-re " + SCENE
            else:
                real(min(sec, .4))
        real = time.sleep
        with mock.patch.object(film.time, "sleep", nap):
            s.film._feed(500, "ahri", time.time())
            for _ in range(60):
                real(.25)
                s.film.seen = time.time()
                if s.film.view()["recording"] and s.film.now and s.film.now["parts"]:
                    break
            self.assertTrue(s.film.view()["recording"])
            s.film.close()
        self.assertEqual(naps, [12])

    def test_corta_os_clipes_da_analise(self):
        s = self.make("corte")
        self.assertIsNone(s.run_now("sync"))
        row = s.db.one("SELECT match_id, champ, ts, duration FROM mine ORDER BY ts DESC LIMIT 1")
        rep = {"high": [{"title": "Abate duplo", "cuts": [[30, 38]], "score": 40}, {"title": "5 abates sem morrer", "cuts": [[30, 36], [60, 66]], "score": 20}],
               "findings": [{"title": "Morreu sozinho", "clips": [[45, 53, 0, 0, 0], [31, 37, 0, 0, 0]]}],
               "map": {"story": [{"key": "rotas", "title": "Fase de rotas", "t": 20}, {"key": "objetivos", "title": "Objetivos", "t": 70}, {"key": "decisao", "title": "A luta que mais pesou", "t": 47}], "objs": [{"name": "Dragão", "t": 70.4}]}}
        f = s.film
        f.home.mkdir(parents=True)
        t0 = row["ts"] / 1000 + 40
        subprocess.run([FFMPEG, "-loglevel", "error", *SCENE.split(), "-t", "80", "-c:v", "libx264", "-preset", "ultrafast", "-g", "15", str(f.home / f"{int(t0)}-1.mkv")], check=True)
        (f.home / "999-1.mkv").write_bytes(b"resto de uma queda de luz")
        key = next(k for k, v in s.st.by_id.items() if v == row["champ"])
        reel = {"started": int(t0), "champ": key, "marks": [[t0 + t, t] for t in range(0, 81, 2)], "parts": [{"file": str(f.home / f"{int(t0)}-1.mkv"), "zero": t0, "len": 80, "done": True, "how": "gdi/cpu"}]}
        (f.home / f"{int(t0)}.json").write_text(json.dumps(reel))
        with mock.patch.object(s, "report", lambda mid: rep):
            f.harvest()
            while f.cutting:
                time.sleep(.1)
        rows = s.db.all("SELECT * FROM clips ORDER BY id")
        self.assertEqual([(r["kind"], r["title"]) for r in rows], [("high", "Abate duplo"), ("high", "5 abates sem morrer"), ("erro", "Morreu sozinho"), ("lance", "Dragão para eles"), ("lance", "A luta que mais pesou")])     # o segundo momento do erro já está no abate duplo
        self.assertEqual(f.made["clips"], 5)
        self.assertEqual(list(f.home.iterdir()), [])                       # a gravação inteira foi embora, e o resto da queda de luz também
        for r in rows:
            cuts = json.loads(r["cuts"])
            self.assertTrue(Path(r["file"]).is_file())
            self.assertAlmostEqual(film.length(r["file"]), sum(b - a for a, b, _ in cuts), delta=.6)
        a, b, _ = json.loads(rows[0]["cuts"])[0]
        self.assertTrue(27 < a <= 28.6 and 39.4 <= b < 40.5, (a, b))        # o lance, com folga dos dois lados
        self.assertEqual(len(json.loads(rows[1]["cuts"])), 2)
        self.assertIn("Highlights", rows[0]["file"])
        self.assertIn("Erros", rows[2]["file"])
        seen = s.clips.list()
        self.assertEqual({c["kind"] for c in seen}, {"high", "erro", "lance"})
        self.assertTrue(all(c["url"].endswith(".mp4") and s.clips.file(c["url"].split("/")[-1]) for c in seen))
        # aperta o espaço: sai o erro, depois o highlight mais fraco
        s.db.run("INSERT INTO clips(match_id,a,b,file,title,made,kind) VALUES('x',0,1,?,'gravado na mão',0,'replay')", rows[0]["file"])
        s.cfg.values["film_space"] = (os.path.getsize(rows[0]["file"]) + 1000) / 1e9
        f.trim()
        self.assertEqual([r["title"] for r in s.db.all("SELECT title FROM clips ORDER BY id")], ["Abate duplo", "gravado na mão"])

    def test_gravacao_espera_a_conta_dela(self):
        """Você jogou, trocou de conta antes de os clipes saírem, e voltou depois."""
        s = self.make("contas")
        self.assertIsNone(s.run_now("sync"))
        row = s.db.one("SELECT match_id, champ, ts FROM mine ORDER BY ts DESC LIMIT 1")
        f, t0, key = s.film, row["ts"] / 1000 + 40, next(k for k, v in s.st.by_id.items() if v == row["champ"])
        f.home.mkdir(parents=True)
        subprocess.run([FFMPEG, "-loglevel", "error", *SCENE.split(), "-t", "20", "-c:v", "libx264", "-preset", "ultrafast", "-g", "15", str(f.home / f"{int(t0)}-1.mkv")], check=True)
        reel = {"started": int(t0), "champ": key, "who": "Demo#BAN", "marks": [[t0 + t, t] for t in range(0, 21, 2)], "parts": [{"file": str(f.home / f"{int(t0)}-1.mkv"), "zero": t0, "len": 20, "done": True}]}
        (f.home / f"{int(t0)}.json").write_text(json.dumps(reel))
        rep = {"high": [{"title": "Abate duplo", "cuts": [[5, 9]], "score": 40}]}

        def harvest(who, puuid):
            s.db.set("riot_id", who)
            s.db.set("owner", puuid)
            with mock.patch.object(s, "report", lambda mid: rep):
                f.harvest()
                while f.cutting:
                    time.sleep(.05)
            return len(f.reels()), len(s.clips.list())
        with mock.patch.object(film, "OLD", -10 ** 9):                          # mesmo velha, ela não é desta conta: fica
            self.assertEqual(harvest("Smurf#BAN", "outra"), (1, 0))
        self.assertEqual(harvest("demo#ban", "eu"), (0, 1))                     # voltou: sai o clipe, e ele é dela
        self.assertEqual(s.db.one("SELECT who FROM clips")["who"], "eu")
        self.assertEqual(harvest("Smurf#BAN", "outra"), (0, 0))
        f.sized = (0, 0, 0)
        self.assertEqual(f.used(True), 0)                                       # e não conta no espaço da outra
        s.cfg.values["film_space"] = 0
        f.trim()
        self.assertTrue(Path(s.db.one("SELECT file FROM clips")["file"]).is_file())
        (f.home / "5-1.mkv").write_bytes(b"x")
        (f.home / "5.json").write_text(json.dumps({"started": 5, "champ": key, "who": "Demo#BAN", "marks": [[5, 0]], "parts": [{"file": str(f.home / "5-1.mkv"), "zero": 5}]}))
        self.assertEqual(harvest("Smurf#BAN", "outra")[0], 0)                   # uma semana esperando: libera o espaço

    def test_liga_e_desliga_com_a_partida(self):
        os.environ["FITA_FILM"] = "-re " + SCENE
        s = self.make("ligar")
        f = s.film
        f.how, f.sure = "gdi/cpu", True
        with mock.patch.object(film, "SHORT", 2):
            for t in range(6):
                f._feed(400 + t, "ahri", time.time())
                time.sleep(.5)
            self.assertTrue(f.view()["recording"])
            f.close()
            self.assertFalse(f.view()["recording"])
            reel, = f.reels()
            self.assertGreater(reel["parts"][0]["len"], 1.5)
            # abriu de novo no meio da mesma partida: continua, em outro pedaço
            f._feed(410, "ahri", time.time() + 4)
            time.sleep(1.6)
            self.assertEqual(f.now["started"], reel["started"])
            f.close()
            self.assertEqual(len(f.reels()), 1)
            self.assertEqual(len(f.reels()[0]["parts"]), 2)


class Fita(unittest.TestCase):
    """O som no ritmo do relógio: o segundo N do arquivo é sempre N segundos depois do começo."""
    def play(self, *steps):
        """steps: (hora em que chegou, quantos segundos vieram). Devolve os trechos com som, em segundos."""
        out = io.BytesIO()
        t = sound.Tape(out, 0)
        for now, long in steps:
            n = round(long * sound.RATE)
            t.put(b"\1" * n * sound.FRAME, now) if n else t.tick(now)
        raw, on, runs = out.getvalue()[::sound.FRAME], False, []
        for i in range(0, len(raw), 48):
            if bool(raw[i]) != on:
                on = not on
                runs.append(i / sound.RATE)
        self.size = len(raw) / sound.RATE
        return runs + ([self.size] if on else [])

    def near(self, got, want):
        self.assertEqual(len(got), len(want), got)
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, delta=.0021)

    def test_sem_buraco_sai_igual(self):
        self.near(self.play(*[(.3 + .02 * n + (.015 if n % 7 == 0 else 0), .02) for n in range(200)]), [.28 + .015, 4.295])          # entrega tremida não corta o som

    def test_silencio_vira_silencio(self):
        beat = [(n / 50, .02 if n % 100 < 25 else 0) for n in range(1, 300)]                       # meio segundo de som a cada dois
        self.near(self.play(*beat), [0, .48, 1.98, 2.48, 3.98, 4.48])
        self.assertAlmostEqual(self.size, 6, delta=.2)

    def test_pc_engasgou_e_o_som_chegou_todo_junto(self):
        self.near(self.play((1, .02), (1.02, .02), (2, .98), (2.02, .02)), [.98, 2.02])

    def test_relogio_do_som_mais_rapido_que_o_do_pc(self):
        self.play(*[(.02 * n, .0202) for n in range(1, 3001)])                                     # um por cento: em um minuto seriam 0,6 s de atraso
        self.assertAlmostEqual(self.size, 60, delta=.1)

    def test_trecho_tirado_de_duas_fitas(self):
        d = Path(tempfile.mkdtemp(prefix="fitas"))
        self.addCleanup(shutil.rmtree, d, True)
        for name, zero, long, v in (("a", 1000, 10, b"\1"), ("b", 1012, 10, b"\2")):
            (d / f"{name}.pcm").write_bytes(v * long * sound.RATE * sound.FRAME)
            (d / f"{name}.som").write_text(json.dumps({"zero": zero, "mode": "jogo"}))
        (d / "c.pcm").write_bytes(b"\3" * 999999)                                                 # sem a hora em que começou, não serve
        got = sound.tapes([d / "a.pcm", d / "b.pcm", d / "c.pcm", d / "nada.pcm"])
        self.assertEqual([x[1:] for x in got], [(1000, 10, "jogo"), (1012, 10, "jogo")])
        raw = sound.piece(got, 1008, 6)
        at = lambda s: raw[round(s * sound.RATE) * sound.FRAME]
        self.assertEqual((len(raw), at(1), at(3), at(5)), (6 * sound.RATE * sound.FRAME, 1, 0, 2))
        self.assertIsNone(sound.piece(got, 2000, 5))
        self.assertEqual((sound.loud(b"\0" * 8), round(sound.loud(b"\0\x40" * 4), 2)), (0, .5))


@unittest.skipUnless(FFMPEG, "precisa do ffmpeg")
class SomDoClipe(Gravacao):
    """A imagem pisca e o som apita na mesma hora. No clipe pronto, os dois têm que continuar juntos."""
    BLINK = r"-f lavfi -i color=0x303030:s=320x180:r=30,realtime,drawbox=c=white:t=fill:enable=lt(mod(time(0)\,1)\,0.25)"

    def setUp(self):
        super().setUp()
        os.environ["FITA_FILM"] = self.BLINK
        self.pid = 7
        for name, new in (("able", lambda: True), ("command", lambda f, pid, mode: [sys.executable, str(Path(__file__).with_name("bipe.py")), str(f), str(self.pid if mode == "jogo" else 0), mode])):
            p = mock.patch.object(sound, name, new)
            p.start()
            self.addCleanup(p.stop)

    def film(self, name, seconds=9):
        """Grava uma partida de verdade e corta um clipe dela. Devolve o serviço e o arquivo."""
        s = self.make(name)
        f, w0 = s.film, time.time()
        f.how, f.sure = "gdi/cpu", True
        self.assertIsNone(s.run_now("sync"))
        row = s.db.one("SELECT match_id, champ, ts, duration FROM mine ORDER BY ts DESC LIMIT 1")
        key = next(k for k, v in s.st.by_id.items() if v == row["champ"])
        with mock.patch.object(film, "SHORT", 2):
            w0 = time.time()
            while time.time() - w0 < seconds:
                f._feed(400 + time.time() - w0, key, time.time())
                time.sleep(.4)
            f.close()
        reel, = f.reels()
        rep = {"high": [{"title": "Abate duplo", "cuts": [[403, 406]], "score": 40}]}
        with mock.patch.object(s, "report", lambda mid: rep):
            self.assertEqual(f.cut(reel, row, rep), 1)
        f.drop(reel)
        self.assertEqual(list(f.home.iterdir()), [])                                               # nem vídeo, nem som, nem anotação sobrando
        return s, s.db.one("SELECT file FROM clips")["file"]

    @staticmethod
    def edges(file):
        """Quando a imagem acende e quando o som começa, em segundos."""
        run = lambda *a: subprocess.run([FFMPEG, "-loglevel", "error", "-i", file, *a, "-"], capture_output=True, check=True).stdout
        see, hear = run("-vf", "fps=100,scale=1:1,format=gray", "-f", "rawvideo"), run("-map", "0:a:0", "-ar", "8000", "-ac", "1", "-f", "s8")
        env = [max(min(b, 256 - b) for b in hear[i:i + 80]) for i in range(0, len(hear) - 80, 80)]
        up = lambda v, top: [i / 100 for i in range(1, len(v)) if v[i] > top >= v[i - 1] and max(v[max(0, i - 20):i]) <= top]
        return up(see, 120), up(env, 20)

    def together(self, file, least):
        see, hear = self.edges(file)
        see = [a for a in see if .3 < a < film.length(file) - .3]                                  # na beirada do clipe, um dos dois pode ter começado antes
        off = [round(min((b - a for b in hear), key=abs), 3) for a in see]
        self.assertTrue(len(off) >= least and all(abs(x) <= .055 for x in off), (off, see, hear))

    def test_som_e_imagem_juntos(self):
        s, file = self.film("junto")
        self.together(file, 4)
        self.assertEqual(s.film.view()["sound"], "jogo")

    def test_windows_que_nao_separa_o_jogo(self):
        self.pid = 13
        s, file = self.film("tudo", 7)
        self.assertGreater(len(self.edges(file)[1]), 2)
        self.assertEqual(s.film.view()["sound"], "tudo")

    def test_sem_som_o_clipe_sai_igual(self):
        self.pid = 66                                                                              # o processo do som cai sempre
        s, file = self.film("mudo", 7)
        with self.assertRaises(subprocess.CalledProcessError):
            self.edges(file)
        self.assertGreater(film.length(file), 4)
        self.assertIsNone(s.film.view()["sound"])

    def test_botao_de_testar_diz_se_ouviu(self):
        s = self.make("ouviu")
        r = s.film.test()
        self.assertEqual((r["sound"], r["loud"]), ("tudo", True))
        self.together(str(s.film.home / "teste.mp4"), 2)
        s.cfg.values["film_sound"] = "nao"
        self.assertEqual((lambda r: (r["sound"], r["loud"]))(s.film.test()), (None, False))

    def test_opcao_estranha(self):
        c = Config()
        with self.assertRaises(ValueError):
            c.update({"film_sound": "microfone"})


for _name in [n for n in dir(Gravacao) if n.startswith("test_")]:                                   # herda só a montagem, não os testes
    setattr(SomDoClipe, _name, None)


ANSWER = """class LolGetSummonerProfile: data
class Data: summoner
class Summoner: lp_histories,previous_season_tiers,current_season_high_tiers
class LpHistorie: created_at,tier_info,elo_point
class TierInfo: tier,division,lp,level,tier_image_url,border_image_url
class PreviousSeasonTier: season_id,rank_entries
class RankEntrie: game_type,rank_info,high_rank_info
class RankInfo: tier,division,lp,created_at
class RankEntrie1: game_type
class RankEntrie2: game_type,rank_info
class RankEntrie3: game_type,high_rank_info
class HighRankInfo: tier,division,lp,win,lose,created_at

LolGetSummonerProfile(Data(Summoner([LpHistorie("2026-12-23T01:39:22+09:00",TierInfo("DIAMOND",1,64,null,"a","b"),2475),LpHistorie("2026-12-19T03:23:15+09:00",TierInfo("MASTER",1,77,null,"a","b"),2483)],[PreviousSeasonTier(31,[RankEntrie("SOLORANKED",RankInfo("GOLD",3,28,"2026-01-08T07:56:22+09:00"),RankInfo("PLATINUM",4,12,"2025-06-11T22:48:23+09:00")),RankEntrie1("FLEXRANKED")]),PreviousSeasonTier(27,[RankEntrie2("SOLORANKED",RankInfo("SILVER",1,6,"2024-09-25T01:30:42+09:00")),RankEntrie1("FLEXRANKED")]),PreviousSeasonTier(4,[RankEntrie2("SOLORANKED",RankInfo("BRONZE",1,null,null)),RankEntrie1("FLEXRANKED")])],PreviousSeasonTier(33,[RankEntrie3("SOLORANKED",HighRankInfo("MASTER",1,120,null,null,"2026-11-09T02:35:47+09:00"))]))))"""


class Trajetoria(unittest.TestCase):
    def setUp(self):
        self.db, _ = base.fresh(f"elo{self.id()}")
        self.db.set("owner", "eu")
        self.svc = mock.Mock(db=self.db)

    def game(self, n, ts, win, queue=420):
        self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration) VALUES(?,?,1,103,'MIDDLE',?,?,1800)", f"BR1_{n}", (ts - 1800) * 1000, win, queue)

    def elo(self, ts, tier, div, lp, w, l):
        ladder.note(self.db, "eu", [{"queueType": "RANKED_SOLO_5x5", "tier": tier, "rank": div, "leaguePoints": lp, "wins": w, "losses": l}], ts)

    def test_escala(self):
        for tier in ladder.TIERS:
            for div in ladder.DIVS:
                self.assertEqual(ladder.named(ladder.total(tier, div, 37)), (tier, div, 37))
        self.assertEqual(ladder.total("DIAMOND", "I", 100), ladder.total("MASTER", None, 0))
        self.assertEqual(ladder.named(-30), ("IRON", "IV", 0))

    def test_so_anota_quando_muda(self):
        for ts in (100, 200, 300):
            self.elo(ts, "GOLD", "II", 40, 10, 10)
        self.elo(400, "GOLD", "II", 61, 11, 10)
        ladder.note(self.db, "eu", [{"queueType": "RANKED_SOLO_5x5", "tier": "NONE", "rank": "NA", "leaguePoints": 0}, {"queueType": "RANKED_TFT", "tier": "GOLD", "rank": "I", "leaguePoints": 5}], 500)
        self.assertEqual([r["ts"] for r in self.db.all("SELECT ts FROM elo ORDER BY ts")], [100, 400])

    def test_so_ponto_oficial(self):
        self.game(1, 1000, 1)
        self.game(2, 2000, 0)
        self.elo(2100, "GOLD", "IV", 50, 10, 11)               # primeiro elo conhecido
        self.game(3, 3000, 1)
        self.elo(3100, "GOLD", "IV", 72, 11, 11)               # exatamente uma partida depois
        self.game(4, 4000, 1)
        self.game(5, 5000, 0)
        self.game(6, 6000, 1)
        self.elo(6100, "GOLD", "III", 8, 13, 12)
        self.game(7, 7000, 1)                                  # acabou agora, o cliente ainda não mostrou
        p = ladder.path(self.svc)["points"]
        self.assertEqual([x["v"] for x in p], [1250, 1272, 1308])             # só o que o LoL mostrou: nada antes, nada no meio e nada depois
        self.assertEqual([(x["match"], x["delta"]) for x in p], [("BR1_2", None), ("BR1_3", 22), (None, 36)])
        self.assertEqual([(x["won"], x["lost"]) for x in p], [(0, 1), (1, 0), (2, 1)])
        self.assertFalse(any(x["new"] for x in p))

    def test_partida_que_o_app_nao_viu_entra_na_conta(self):
        self.elo(1000, "GOLD", "IV", 50, 10, 10)
        self.game(1, 2000, 1)
        self.elo(2100, "GOLD", "IV", 60, 12, 11)               # o cliente contou três, o app só viu uma
        p = ladder.path(self.svc)["points"][1]
        self.assertEqual((p["won"], p["lost"], p["match"], p["delta"]), (2, 1, None, 10))

    def test_virada_de_temporada_nao_vira_derrota(self):
        self.elo(1000, "PLATINUM", "II", 30, 80, 70)
        self.game(1, 2000, 1)
        self.elo(2100, "GOLD", "IV", 0, 1, 0)
        self.game(2, 3000, 1)
        self.elo(3100, "GOLD", "IV", 40, 2, 0)
        p = ladder.path(self.svc)["points"]
        self.assertEqual([x["new"] for x in p], [False, True, False])
        self.assertEqual([(x["v"], x["delta"], x["won"], x["lost"]) for x in p[1:]], [(1200, None, 1, 0), (1240, 40, 1, 0)])

    def test_todo_mundo_no_ferro_em_2027(self):
        """O OP.GG não conta partidas: a virada aparece pelo tombo na troca do ano. Cair no mesmo ano é só cair."""
        day = lambda y, m, d: int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))
        put = lambda ts, tier, div, lp: self.db.run("INSERT INTO elo(who,queue,ts,src,tier,div,lp) VALUES('eu','RANKED_SOLO_5x5',?,'opgg',?,?,?)", ts, tier, div, lp)
        put(day(2026, 11, 3), "EMERALD", "II", 10)
        put(day(2026, 12, 20), "PLATINUM", "II", 40)
        put(day(2027, 1, 8), "IRON", "IV", 30)
        put(day(2027, 1, 9), "BRONZE", "IV", 0)
        p = ladder.path(self.svc)["points"]
        self.assertEqual([x["new"] for x in p], [False, False, True, False])
        self.assertEqual([x["delta"] for x in p], [None, -370, None, 370])

    def test_sem_elo_nenhum(self):
        self.game(1, 1000, 1)
        d = ladder.path(self.svc)
        self.assertEqual((d["points"], d["now"]), ([], None))

    def test_quem_ja_usava_o_app(self):
        self.game(1, 1000, 1)
        self.game(2, 2000, 0)
        self.db.set("rank", [{"queueType": "RANKED_SOLO_5x5", "tier": "GOLD", "rank": "II", "leaguePoints": 50, "wins": 145, "losses": 144}])
        p = ladder.path(self.svc)["points"]
        self.assertEqual([(x["v"], x["match"]) for x in p], [(1450, "BR1_2")])
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM elo")["n"], 1)

    def test_le_o_perfil_do_opgg(self):
        gg = opgg.Opgg(self.db, lambda: 12, lambda tool, args: ANSWER)
        d = gg.ladder("BR", "Alguém", "BR1")
        self.assertEqual([m[1:] for m in d["marks"]], [["MASTER", None, 77], ["DIAMOND", "I", 64]])         # em ordem de data
        self.assertLess(d["marks"][0][0], d["marks"][1][0])
        self.assertEqual([p["id"] for p in d["past"]], [27, 31])                                            # a que não tem data fica de fora
        self.assertEqual((d["past"][1]["end"][1:], d["past"][1]["high"][1:]), (["GOLD", "III", 28], ["PLATINUM", "IV", 12]))
        self.assertIsNone(d["past"][0]["high"])
        self.assertEqual(d["peak"][1:], ["MASTER", None, 120])

    def test_pontos_do_opgg_nao_repetem_os_do_lol(self):
        self.db.set("riot_id", "Alguém#BR1")
        self.game(1, 1000, 1)
        self.svc.gg = opgg.Opgg(self.db, lambda: 12, lambda tool, args: ANSWER)
        ts = self.svc.gg.ladder("BR", "Alguém", "BR1")["marks"][1][0]
        self.elo(ts + 600, "DIAMOND", "I", 64, 50, 40)
        for _ in range(2):
            d = ladder.fetch(self.svc)
        self.assertEqual(len(d["past"]), 2)
        self.assertEqual([r["src"] for r in self.db.all("SELECT src FROM elo ORDER BY ts")], ["opgg", "lol"])
        self.db.set("riot_id", "")
        self.assertEqual(ladder.fetch(self.svc), {"past": [], "peak": None, "link": None})

    def test_perfil_que_o_opgg_nao_conhece(self):
        asked = []

        def send(tool, args):
            asked.append(tool)
            if len(asked) == 1:
                raise opgg.OpggError("sem-dado")
            return ANSWER
        self.db.set("riot_id", "Fulano de Tal#BR1")
        self.game(1, 1000, 1)
        self.svc.gg = opgg.Opgg(self.db, lambda: 12, send)
        self.assertEqual(ladder.fetch(self.svc)["link"], "https://op.gg/lol/summoners/br/Fulano%20de%20Tal-BR1")
        ladder.fetch(self.svc)
        self.assertEqual(len(asked), 1)                        # não fica insistindo a cada tela
        self.db.run("UPDATE cache SET ts=ts-900")
        self.svc.gg.mem.clear()
        d = ladder.fetch(self.svc)
        self.assertEqual((len(asked), d["link"], len(d["past"])), (2, None, 2))

    def test_demo_tem_trajetoria(self):
        s = service("elodemo")
        self.assertIsNone(s.run_now("sync"))
        demo.fake_elo(s.db, s.db.get("owner"))
        past, d = ladder.fetch(s), ladder.path(s)
        self.assertGreater(len(d["points"]), 15)
        self.assertEqual((d["now"]["tier"], d["now"]["div"], d["now"]["lp"]), ("GOLD", "II", 47))
        self.assertEqual(len(past["past"]), 5)
        self.assertTrue(all(p["match"] and p["won"] + p["lost"] == 1 for p in d["points"][1:]))


if __name__ == "__main__":
    unittest.main()
