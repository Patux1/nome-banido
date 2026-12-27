"""Atualização do app: o que ele aceita, o que ele recusa, quando ele troca e o que sobra depois. O executável de verdade é testado à parte, no Windows."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fita as base  # noqa: E402
from fita import __version__, update, window


def after(n=1):
    a, b, *_ = update.number(__version__)
    return f"{a}.{b + n}.0"


class Loja(unittest.TestCase):
    """Uma pasta instalada de mentira, e um servidor no lugar das Releases."""
    def setUp(self):
        self.home, self.files, self.asked = Path(tempfile.mkdtemp(prefix="instalado")), {}, []
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / "runtime").mkdir()
        (self.home / "runtime" / "base.txt").write_text("base1")
        (self.home / "app").mkdir()

        def fn(h, body):
            self.asked.append(h.path)
            f = self.files.get(h.path.strip("/"))
            return (200, f, {}) if f is not None else (404, b"nada", {})
        s, port = base.serve(fn)
        self.addCleanup(s.shutdown)
        data = self.home / "dados"
        data.mkdir()
        for p in (mock.patch.dict(os.environ, {"FITA_UPDATE": f"http://127.0.0.1:{port}"}), mock.patch.object(update, "DATA", data)):
            p.start()
            self.addCleanup(p.stop)
        self.why, self.left = None, 0
        self.u = self.make()

    def make(self, mode="avisar"):
        return update.Update({"update": mode}, lambda: self.why, lambda: setattr(self, "left", self.left + 1), self.home)

    def publish(self, v, base1="base1", inside=None, **change):
        """Põe uma versão no ar. `change` estraga o anúncio."""
        z = self.home / "p.zip"
        with zipfile.ZipFile(z, "w") as f:
            for name, text in (inside or {"fita/__init__.py": f'__version__ = "{v}"\n', "NomeBanido.pyw": "x", "web/index.html": "<p>"}).items():
                f.writestr(name, text)
        raw, big = z.read_bytes(), b"instalador" * 50
        part = lambda n, b: {"arquivo": n, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
        self.files = {"app.zip": raw, "tudo.exe": big, "versao.json": json.dumps(dict({"versao": v, "novidades": ["Uma.", "Duas."], "base": base1, "app": part("app.zip", raw), "completo": part("tudo.exe", big)}, **change)).encode()}
        return part

    def beside(self):
        return sorted(p.name for p in self.home.iterdir() if p.name.startswith("app"))

    def test_nada_de_novo(self):
        self.assertTrue(self.u.able)
        self.assertFalse(self.u.check())                                        # repositório ainda sem versão
        self.assertEqual((self.u.state, self.u.error), ("em dia", None))
        for v in (__version__, "0.9.0", "1.0", "", None, "9.9.9; rm", [9, 9]):
            self.publish(str(v or ""), versao=v)
            self.assertFalse(self.u.check(), v)
            self.assertEqual((self.u.state, self.beside()), ("em dia", ["app"]))

    def test_ordem_das_versoes(self):
        self.assertGreater(update.number("1.10.0"), update.number("1.9.9"))
        self.assertIsNone(update.number("1.x"))

    def test_baixa_avisa_e_so_troca_no_clique(self):
        v = after()
        self.publish(v)
        self.assertTrue(self.u.check())
        w = self.u.view()
        self.assertEqual((w["state"], w["version"], w["notes"], w["error"]), ("pronta", v, ["Uma.", "Duas."], None))
        self.assertEqual(self.beside(), ["app", "app.nova"])
        self.assertEqual((self.home / "app.nova" / "web" / "index.html").read_text(), "<p>")
        n = len(self.asked)
        self.assertTrue(self.u.check())                                         # de novo: não baixa outra vez
        self.assertEqual(self.asked[n:], ["/versao.json"])
        self.assertEqual((self.left, self.u.next), (0, None))

    def test_internet_cai_e_a_baixada_fica(self):
        """Já baixou a nova, e a procura seguinte falhou: o aviso não pode sumir, nem o botão baixar tudo de novo."""
        self.publish(after())
        self.assertTrue(self.u.check())
        for bad in (b"<html>fora do ar", None):
            with mock.patch.object(self.u, "fetch", side_effect=OSError("sem rede")) if bad is None else mock.patch.dict(self.files, {"versao.json": bad}):
                self.assertTrue(self.u.check())
            w = self.u.view()
            self.assertEqual((w["state"], w["version"], w["error"], self.beside()), ("pronta", after(), None, ["app", "app.nova"]))
        self.publish(after(2))                                                  # mas se a seguinte vier estragada, a que estava pronta já foi trocada por ela
        self.files["app.zip"] = b"cortado"
        self.assertFalse(self.u.check())
        self.assertEqual((self.u.view()["state"], self.u.ready, self.u.new), ("em dia", None, None))
        self.assertIn("diferente", self.u.error)

    def run_it(self, u, until, sec=6):
        stop = threading.Event()
        u.awake.set()
        with mock.patch.object(update, "FIRST", 0):
            t = threading.Thread(target=u.run, args=(stop,), daemon=True)
            t.start()
            end = time.time() + sec
            while time.time() < end and not until():
                time.sleep(.05)
            stop.set()
            u.poke.set()
            t.join(5)

    def test_espera_a_partida_acabar(self):
        self.publish(after())
        u, self.why = self.u, "partida"
        u.spot = lambda: "4321:8422"
        u.check()
        self.assertEqual(u.go()["why"], "partida")
        self.run_it(u, lambda: self.left, 1.5)
        self.assertEqual((u.state, self.left), ("marcada", 0))                  # clicou no meio da partida: fica combinado
        self.why = None
        self.run_it(u, lambda: self.left)
        self.assertEqual((u.state, self.left), ("trocando", 1))
        self.assertEqual(u.next, f'"{self.home / "NomeBanido.exe"}" --depois {os.getpid()} --janela 4321:8422')
        self.assertEqual((self.home / "app.troca").read_text(), after())
        self.assertTrue((self.home / "app.nova").is_dir())

    def test_sozinho_e_desligado(self):
        self.publish(after())
        auto = self.make("sozinho")
        self.run_it(auto, lambda: self.left)
        self.assertEqual((auto.state, self.left), ("trocando", 1))
        n, off = len(self.asked), self.make("nao")
        self.run_it(off, lambda: False, 1)
        self.assertEqual((len(self.asked), self.left), (n, 1))

    def test_mudou_o_que_vem_junto(self):
        """Python ou FFmpeg novos: aí é o instalador que roda, e ele não ganha pasta do lado do app."""
        self.publish(after(), "base2")
        self.u.spot = lambda: "77:8420"
        self.assertTrue(self.u.check())
        self.assertEqual((self.u.ready["kind"], self.beside()), ("completo", ["app"]))
        self.u.swap()
        cmd = self.u.next
        self.assertTrue(cmd.startswith('"') and "tudo.exe" in cmd and cmd.endswith(f" /S /PORTATIL /ESPERA={os.getpid()} /VOLTA=77:8420 /D={self.home}"), cmd)
        (self.home / "Desinstalar.exe").write_text("x")
        self.u.swap()
        self.assertNotIn("/PORTATIL", self.u.next)

    def test_recusa_o_que_nao_bate(self):
        v = after()
        ok = lambda: self.publish(v)
        part = ok()
        for text, change in (("diferente", {"app": dict(part("app.zip", b"x"), bytes=len(self.files["app.zip"]))}), ("maior", {"app": part("app.zip", b"x")}), ("estranho", {"app": dict(part("app.zip", b"x"), arquivo="../../x.exe")}),
                             ("estranho", {"app": dict(part("app.zip", b"x"), sha256="abc")}), ("estranho", {"app": dict(part("app.zip", b"x"), bytes=10 ** 12)}), ("procurar", {"app": None}), ("procurar", {"app": part("sumiu.zip", b"x")})):
            self.publish(v, **change)
            self.assertFalse(self.u.check())
            self.assertIn(text, self.u.error)
            self.assertEqual((self.u.state, self.beside()), ("em dia", ["app"]))
        self.publish(v, inside={"fita/__init__.py": '__version__ = "0.1"'})     # pacote de outra versão
        self.assertFalse(self.u.check())
        self.assertIn("incompleto", self.u.error)
        self.files["app.zip"] = b"isto nem zip e"
        self.assertFalse(self.u.check())
        ok()
        self.assertTrue(self.u.check())                                         # e quando vem certo, entra
        self.assertIsNone(self.u.error)

    def test_zip_malicioso_nao_sai_da_pasta(self):
        v = after()
        self.publish(v, inside={"fita/__init__.py": f'__version__ = "{v}"\n', "NomeBanido.pyw": "x", "../../fora.txt": "x", "/raiz.txt": "x"})
        self.u.check()
        self.assertFalse((self.home.parent / "fora.txt").exists() or (self.home / "fora.txt").exists() or Path("/raiz.txt").exists())

    def test_chegou_e_aviso_some_quando_voce_fecha(self):
        (update.DATA / "atualizacao.json").write_text(json.dumps({"de": "1.0.0", "para": __version__, "novidades": ["Uma."]}))
        for d in ("app.velha", "app.nova"):
            (self.home / d).mkdir()
        (self.home / "app.prova").write_text("1")
        u = self.make()
        self.assertEqual(u.note, {"kind": "chegou", "version": __version__, "notes": ["Uma."]})
        u.settle()
        self.assertEqual(self.beside(), ["app"])                                # aprovada: a anterior vai embora
        u.seen()
        self.assertIsNone(self.make().note)

    def test_nova_que_nao_abre_nao_e_oferecida_de_novo(self):
        bad = after()
        (update.DATA / "atualizacao.json").write_text(json.dumps({"de": __version__, "para": bad}))
        (self.home / "app.ruim" / "fita").mkdir(parents=True)
        (self.home / "app.ruim" / "fita" / "__init__.py").write_text(f'__version__ = "{bad}"\n')
        (self.home / "app.caiu").write_text("Traceback")
        u = self.make()
        self.assertEqual((u.note["kind"], u.note["version"], self.beside()), ("voltou", bad, ["app"]))
        self.publish(bad)
        self.assertFalse(u.check())
        u.seen()
        self.assertEqual((self.make().note, self.make().check()), (None, False))
        self.publish(after(2))                                                  # a próxima, sim
        self.assertTrue(self.make().check())

    def test_pelo_codigo_nao_procura(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("FITA_UPDATE")
            self.assertFalse(self.make().able)
            root = self.home / "raiz"
            (root / "fita").mkdir(parents=True)
            with mock.patch.object(update, "ROOT", root):
                for text, url in (("Fulano/nome-banido", "https://github.com/Fulano/nome-banido/releases/{where}/{name}"), ("http://mal.com/x", ""), ("", "")):
                    (root / "fita" / "origem.txt").write_text(text)
                    self.assertEqual(update.origin(), url)
                (root / "fita" / "origem.txt").write_text("Fulano/nome-banido")
                got = []
                with mock.patch.object(update.urllib.request, "urlopen", lambda r, timeout: got.append(r.full_url) or (_ for _ in ()).throw(OSError("sem rede"))):
                    u = self.make()
                    self.assertFalse(u.check())
                    with self.assertRaises(OSError):
                        u.fetch("app-9.zip", "9.0.0", self.home / "x")
                self.assertEqual(got, ["https://github.com/Fulano/nome-banido/releases/latest/download/versao.json", "https://github.com/Fulano/nome-banido/releases/download/v9.0.0/app-9.zip"])
                self.assertIn("sem rede", u.error)

    def test_janela_herdada(self):
        w = window.Window("http://127.0.0.1:1")
        w.adopt(os.getpid())
        w.seen = w.born = time.time() - 60
        self.assertFalse(w.closed())                                            # quem abriu a janela saiu, mas ela segue aberta
        w.adopt(2 ** 22 + 7)
        w.seen = w.born = time.time() - 60
        self.assertTrue(w.closed())


if __name__ == "__main__":
    unittest.main()
