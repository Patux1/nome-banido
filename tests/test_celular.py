"""O celular: a porta separada, quem pode entrar, o que ele pode ver e fazer, e os comandos novos do cliente, que só saem no seu toque.

Roda junto com os outros: python -m unittest discover tests
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

import app
from fita import demo, phone
from fita.client import ClientClosed, ClientError
from fita.db import DB
from fita.draft import my_ban, read

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"


class NoCliente(unittest.TestCase):
    """O cliente do LoL de mentira, com https e senha, para conferir cada pedido que sai do app."""
    setUp, lock, service = old.ClienteDoLol.setUp, old.ClienteDoLol.lock, old.ClienteDoLol.service

    def wrote(self):
        return [(m, p) for m, p in self.paths if m != "GET"]

    def start(self, name, **cfg):
        s = self.service(name, auto_build=False, **cfg)
        s.st.refresh()
        return s

    # --- a fila ---------------------------------------------------------------------
    def test_nada_e_aceito_sozinho(self):
        s = self.start("fila1")
        self.fake.stage = "ReadyCheck"
        self.fake.since = time.time() + 60                                                   # a partida de mentira não passa
        for _ in range(6):
            self.assertEqual(s.draft.step(), 1)                                              # olha de segundo em segundo: ela só espera uns doze
            self.assertEqual(s.lobby.view(s.draft.phase)["state"], "ReadyCheck")
        self.assertEqual(self.wrote(), [])

    def test_aceitar_recusar_entrar_e_sair(self):
        s, f = self.start("fila2"), self.fake
        f.stage = "Lobby"
        v = s.lobby.view("Lobby")
        self.assertEqual((v["state"], v["able"], v["leader"], v["queue"]), ("Lobby", True, True, "Ranqueada Solo/Duo"))
        s.lobby.act("entrar")
        self.assertEqual((self.wrote(), f.stage), ([("POST", "/lol-lobby/v2/lobby/matchmaking/search")], "Matchmaking"))
        s.lobby.act("sair")
        self.assertEqual((self.wrote()[1:], f.stage), ([("DELETE", "/lol-lobby/v2/lobby/matchmaking/search")], "Lobby"))
        for what, path, answer in (("aceitar", "accept", "sim"), ("recusar", "decline", "nao")):
            f.stage, f.said, f.since, s.lobby.last = "ReadyCheck", None, time.time(), (0., None)
            self.assertIsNone(s.lobby.view("ReadyCheck")["answer"])
            s.lobby.act(what)
            self.assertEqual(self.wrote()[-1], ("POST", "/lol-matchmaking/v1/ready-check/" + path))
            f.stage = "ReadyCheck"
            with mock.patch.object(f, "line", lambda: "ReadyCheck"):
                self.assertEqual(s.lobby.view("ReadyCheck")["answer"], answer)

    def test_toque_atrasado_diz_o_que_houve(self):
        s = self.start("fila3")
        self.fake.stage = "ChampSelect"
        for what, text in (("aceitar", "já passou"), ("sair", "não está mais na fila"), ("entrar", "saguão")):
            with self.assertRaisesRegex(ClientError, text):
                s.lobby.act(what)
        with self.assertRaises(ValueError):
            s.lobby.act("banir todo mundo")
        self.assertEqual(self.wrote(), [])
        self.assertIsNone(s.lobby.view("ChampSelect"))
        (self.dir / "lockfile").unlink()
        with self.assertRaises(ClientClosed):
            s.lobby.act("aceitar")

    def test_dono_do_grupo_e_personalizada(self):
        s = self.start("fila4")
        self.fake.stage = "Lobby"
        room = {"gameConfig": {"queueId": 0, "isCustom": True}, "localMember": {"isLeader": True}, "members": [{}, {}], "canStartActivity": True}
        good = self.fake.get
        self.fake.get = lambda p: room if p.endswith("/lol-lobby/v2/lobby") else good(p)
        v = s.lobby.view("Lobby")
        self.assertEqual((v["able"], v["custom"], v["n"]), (False, True, 2))
        room.update(gameConfig={"queueId": 420}, localMember={"isLeader": False})
        s.lobby.last = (0., None)
        self.assertEqual((s.lobby.view("Lobby")["able"], s.lobby.view("Lobby")["leader"]), (False, False))

    def test_a_fase_vem_do_cliente_e_nao_da_ultima_volta(self):
        s = self.start("fila5")
        self.fake.stage, self.fake.since = "ReadyCheck", time.time()
        self.assertEqual(s.lobby.view("Matchmaking")["state"], "ReadyCheck")                 # o app ainda achava que era a fila
        self.assertTrue(s.draft.poke.is_set())
        self.fake.stage = "ChampSelect"
        s.lobby.last = (0., None)
        self.assertIsNone(s.lobby.view("ReadyCheck"))

    # --- banir -----------------------------------------------------------------------
    def test_ban_so_no_toque(self):
        s = self.start("ban1")
        self.fake.to_ban = True
        for _ in range(3):
            s.draft.step()
        d = s.draft.now
        self.assertEqual((d["to_ban"], d["ban"], self.wrote()), (True, {"now": True, "champ": 0}, []))
        s.draft.veto(238)
        self.assertEqual((self.wrote(), self.fake.marked, self.fake.to_ban), ([("PATCH", "/lol-champ-select/v1/session/actions/12")], 238, True))        # só mostrou
        s.draft.step()
        self.assertEqual(s.draft.now["ban"], {"now": True, "champ": 238})
        s.draft.veto(238, True)
        self.assertEqual((self.fake.banned, self.fake.to_ban), (238, False))
        s.draft.step()
        self.assertEqual((s.draft.now["ban"], s.draft.now["to_ban"]), (None, False))
        self.assertIn(238, s.draft.now["bans"])
        with self.assertRaisesRegex(ClientError, "Não há banimento"):
            s.draft.veto(103, True)

    def test_ban_fora_de_hora_repetido_e_inventado(self):
        s = self.start("ban2")
        self.fake.to_ban = True
        good = self.fake._session

        def later():
            v = good()
            v["actions"][0][2]["isInProgress"] = False
            return v
        with self.assertRaisesRegex(ClientError, "já foi banido"):
            s.draft.veto(90, True)
        with self.assertRaisesRegex(ClientError, "Não conheço"):
            s.draft.veto(99999)
        self.fake._session = later
        with self.assertRaisesRegex(ClientError, "sua vez de banir"):
            s.draft.veto(238, True)
        self.assertEqual(self.wrote(), [])

    def test_o_ban_dos_outros_nao_e_seu(self):
        self.fake.to_ban = True
        v = self.fake._session()
        self.assertEqual(my_ban(v)["id"], 12)
        v["actions"][0] = [a for a in v["actions"][0] if a["actorCellId"] != 2]
        self.assertIsNone(my_ban(v))
        self.assertEqual((read(v)["ban"], read(v)["to_ban"]), (None, False))

    # --- o banco do ARAM ---------------------------------------------------------------
    def test_banco_e_sorteio(self):
        s = self.start("aram1")
        self.fake.aram = True
        for _ in range(2):
            s.draft.step()
        self.assertEqual((s.draft.now["rolls"], len(s.draft.now["bench"]), self.wrote()), (1, 5, []))
        s.draft.grab(412)
        self.assertEqual((self.wrote(), self.fake.one), ([("POST", "/lol-champ-select/v1/session/bench/swap/412")], 412))
        s.draft.step()
        self.assertEqual((s.draft.now["hover"], 103 in s.draft.now["bench"], 412 in s.draft.now["bench"]), (412, True, False))
        with self.assertRaisesRegex(ClientError, "não está mais no banco"):
            s.draft.grab(412)
        s.draft.reroll()
        self.assertEqual(self.wrote()[-1], ("POST", "/lol-champ-select/v1/session/my-selection/reroll"))
        with self.assertRaisesRegex(ClientError, "sorteio"):
            s.draft.reroll()

    def test_banco_no_rift_nao_existe(self):
        s = self.start("aram2")
        with self.assertRaisesRegex(ClientError, "Não há banco"):
            s.draft.grab(103)

    def test_cartas_de_campeao(self):
        s = self.start("aram3")
        self.fake.aram, self.fake.given = True, [202, 22, 134]
        for _ in range(2):
            s.draft.step()
        d = s.draft.now
        self.assertEqual((sorted(c["champ"] for c in d["given"]), d["turn"]), ([22, 134, 202], {"now": True}))
        self.assertEqual([c["wr"] for c in d["given"]], sorted((c["wr"] for c in d["given"]), key=lambda x: -(x or 0)))
        with self.assertRaisesRegex(ClientError, "entre os que o ARAM te deu"):
            s.draft.take(103)
        s.draft.take(22, True)
        self.assertEqual((self.fake.one, sorted(self.fake.bench)), (22, [134, 202]))
        s.draft.step()
        self.assertEqual((s.draft.now["given"], s.draft.now["hover"]), ([], 22))

    def test_cliente_que_nao_conhece_as_cartas(self):
        good = self.fake.get
        for answer in ({"x": 1}, None, "oi"):
            self.fake.get = lambda p: answer if "subset" in p else good(p)
            self.assertEqual(self.c.subset(), [])

        def no(p):
            raise ClientError("not-found")
        self.fake.get = no
        self.assertEqual(self.c.subset(), [])


class Convite(unittest.TestCase):
    def setUp(self):
        self.db = DB(Path(tempfile.mkdtemp(dir=old.TMP)) / "fone.db")
        self.addCleanup(self.db.close)
        self.cfg = SimpleNamespace(demo=False, v={"phone": False, "phone_port": 8430}, update=lambda x: self.cfg.v.update(x))
        self.cfg = type("C", (), {"demo": False, "__getitem__": lambda s, k: self.v[k], "update": lambda s, x: self.v.update(x)})()
        self.v = {"phone": False, "phone_port": 8430}
        self.busy, self.open = set(), []

        def serve(port):
            if port in self.busy:
                raise OSError("ocupada")
            self.open.append(port)
            return SimpleNamespace(serve_forever=lambda **k: None, shutdown=lambda: None, server_close=lambda: self.open.remove(port))
        self.p = phone.Phone(SimpleNamespace(cfg=self.cfg, db=self.db, stop=threading.Event()), serve)

    def test_desligado_nao_abre_nada(self):
        self.p.begin()
        self.assertEqual((self.p.on, self.open, self.p.view()["ips"]), (False, [], []))
        with self.assertRaises(ValueError):
            self.p.invite()
        with self.assertRaisesRegex(ValueError, "venceu"):
            self.p.enter({"pin": "000000"})

    def test_liga_guarda_e_desliga(self):
        self.p.turn(True)
        self.assertEqual((self.p.on, self.p.port, self.v["phone"], self.v["phone_port"]), (True, 8430, True, 8430))
        self.p.turn(True)
        self.assertEqual(self.open, [8430])                                                   # ligar de novo não abre outra
        self.p.turn(False)
        self.assertEqual((self.p.on, self.open, self.v["phone"]), (False, [], False))

    def test_porta_ocupada(self):
        self.busy = {8430, 8431}
        self.p.turn(True)
        self.assertEqual((self.p.port, self.v["phone_port"]), (8432, 8432))                    # ninguém conectado ainda: pode ir para a próxima
        self.p.invite()
        self.p.enter({"code": self.p.door["code"]}, IPHONE)
        self.p.close()
        self.busy.add(8432)
        with mock.patch.object(self.p.app.stop, "wait", lambda s: False):
            self.p.turn(True)
        self.assertFalse(self.p.on)                                                           # com celular na lista ela não muda sozinha: o ícone dele aponta para lá
        self.assertIn("8432", self.p.why)
        self.p.turn(True, True)
        self.assertEqual((self.p.on, self.p.port), (True, 8433))

    def test_abre_junto_com_o_app_e_espera_a_versao_que_sai(self):
        self.v.update(phone=True, phone_port=8435)
        self.busy = {8435}
        threading.Timer(.8, self.busy.clear).start()
        self.p.begin()
        for _ in range(60):
            if self.p.on:
                break
            time.sleep(.1)
        self.assertEqual((self.p.on, self.p.port), (True, 8435))

    def invited(self):
        if not self.p.on:
            self.p.turn(True)
        self.p.invite()
        return self.p.door

    def test_entra_uma_vez_so(self):
        d = self.invited()
        self.assertRegex(d["pin"], r"^\d{6}$")
        t = self.p.enter({"code": d["code"]}, IPHONE)
        self.assertEqual((self.p.known(t)["name"], self.p.view()["joined"], self.p.view()["door"]), ("iPhone", "iPhone", None))
        with self.assertRaises(ValueError):
            self.p.enter({"code": d["code"]}, IPHONE)
        self.assertNotIn(t, json.dumps(self.db.get("phones")))                                # o código do celular não fica guardado em lugar nenhum
        self.assertEqual(self.db.get("phones")[0]["key"], hashlib.sha256(t.encode()).hexdigest())
        self.assertGreater(len(t), 20)
        self.assertNotIn("key", json.dumps(self.p.view()))

    def test_os_seis_numeros(self):
        d = self.invited()
        t = self.p.enter({"pin": f"{d['pin'][:3]} {d['pin'][3:]}"})
        self.assertTrue(self.p.known(t))

    def test_cinco_erros_fecham_a_porta(self):
        d = self.invited()
        wrong = "111111" if d["pin"] != "111111" else "222222"
        for _ in range(4):
            with self.assertRaisesRegex(ValueError, "Não é esse"):
                self.p.enter({"pin": wrong})
        with self.assertRaisesRegex(ValueError, "cinco tentativas"):
            self.p.enter({"pin": wrong})
        with self.assertRaises(ValueError):
            self.p.enter({"pin": d["pin"]})
        self.assertEqual(self.p.devices(), [])
        d = self.invited()
        for bad in ({}, {"code": ""}, {"code": None}, {"pin": []}):                            # vazio também é errado, e conta
            with self.assertRaises(ValueError):
                self.p.enter(bad)
        self.assertEqual(d["tries"], 4)

    def test_vence_em_cinco_minutos(self):
        d = self.invited()
        with mock.patch.object(phone.time, "time", lambda: d["until"] + 1):
            self.assertIsNone(self.p.view()["door"])
            with self.assertRaisesRegex(ValueError, "venceu"):
                self.p.enter({"code": d["code"]})

    def test_lista(self):
        tokens = [self.p.enter({"code": self.invited()["code"]}, IPHONE) for _ in range(3)]
        self.assertEqual([x["name"] for x in self.p.devices()], ["iPhone", "iPhone (2)", "iPhone (3)"])
        again = self.p.enter({"code": self.invited()["code"], "old": tokens[1]}, IPHONE)       # o mesmo aparelho lendo de novo não vira outro
        self.assertEqual((len(self.p.devices()), self.p.known(tokens[1])), (3, None))
        self.p.forget(self.p.known(again)["id"])
        self.assertIsNone(self.p.known(again))
        self.p.leave(tokens[0])
        self.assertEqual([bool(self.p.known(t)) for t in tokens], [False, False, True])
        many = [self.p.enter({"code": self.invited()["code"]}, "x") for _ in range(9)]
        self.assertEqual((len(self.p.devices()), self.p.known(tokens[2]), bool(self.p.known(many[-1]))), (phone.MOST, None, True))
        fresh = phone.Phone(self.p.app, self.p.serve)                                         # o app fechou e abriu: quem estava na lista continua
        self.assertTrue(fresh.known(many[-1]))
        self.assertIsNone(fresh.known(""))
        self.assertIsNone(fresh.known("a" * 24))

    def test_desligar_fecha_o_convite(self):
        d = self.invited()
        self.p.turn(False)
        with self.assertRaises(ValueError):
            self.p.enter({"code": d["code"]})

    def test_nomes_e_enderecos(self):
        for agent, name in ((IPHONE, "iPhone"), ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/142.0.0.0 Mobile Safari/537.36", "Android"),
                            ("Mozilla/5.0 (Linux; Android 14; SM-S918B Build/UP1A) AppleWebKit Mobile", "SM-S918B"), ("Mozilla/5.0 (iPad; CPU OS 18_0)", "iPad"), ("curl/8", "Outro aparelho"), ("", "Outro aparelho")):
            self.assertEqual(phone.named(agent), name)
        for ip, ok in (("192.168.0.10", True), ("10.0.0.3", True), ("172.20.1.1", True), ("127.0.0.1", True), ("8.8.8.8", False), ("172.40.0.1", False), ("meu-site.com", False), ("", False), ("::1", False)):
            self.assertEqual(phone.home(ip), ok, ip)
        with mock.patch.object(phone.socket, "getaddrinfo", lambda *a: [(0, 0, 0, "", (ip, 0)) for ip in ("172.17.0.1", "169.254.3.3", "192.168.1.7", "127.0.0.1", "200.1.2.3")]):
            l = phone.addresses()
        self.assertEqual([ip for ip in l if ip in ("172.17.0.1", "192.168.1.7")], ["192.168.1.7", "172.17.0.1"])
        self.assertFalse({"169.254.3.3", "127.0.0.1", "200.1.2.3"} & set(l))


class Porta(unittest.TestCase):
    """As duas portas de verdade: a de sempre, que é só do PC, e a do celular."""
    @classmethod
    def setUpClass(cls):
        cls.app = a = app.App(False)
        a.svc.gg.send, a.svc.st.source, a.svc.client = demo.fake_opgg, demo.static, demo.FakeClient()
        a.cfg.values.update(claude_key="chave-SEGREDO-1", gemini_key="chave-SEGREDO-2", lol_dir="D:\\Jogos\\fulano\\LoL")
        a.svc.st.refresh()
        a.db.set("owner", "eu")
        cls.srv = old.ThreadingHTTPServer(("127.0.0.1", 0), app.phone_handler(a))
        cls.pc = old.ThreadingHTTPServer(("127.0.0.1", 0), app.handler(a))
        for s in (cls.srv, cls.pc):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        a.phone.srv, a.phone.port = SimpleNamespace(shutdown=lambda: 0, server_close=lambda: 0), 8430
        cls.token = cls.enter()

    @classmethod
    def tearDownClass(cls):
        cls.app.phone.srv = None
        for s in (cls.srv, cls.pc):
            s.shutdown()
            s.server_close()

    @classmethod
    def enter(cls):
        cls.app.phone.invite()
        return json.loads(cls.ask("/entrar", {"code": cls.app.phone.door["code"]}, agent=IPHONE)[1])["token"]

    @classmethod
    def ask(cls, path, body=None, srv=None, host=None, agent="", mark="1"):
        port = (srv or cls.srv).server_address[1]
        head = {"User-Agent": agent, **({"X-Fita": mark} if mark else {}), **({"Host": host} if host else {})}
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body is not None else None, head)

        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a):
                return None
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), Stay).open(req, timeout=20) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def me(self, path, body=None, **k):
        code, raw, _ = self.ask(f"/c/{self.token}{path}", body, **k)
        return code, json.loads(raw)

    def test_sem_codigo_nao_sai_nada(self):
        for path in ("/api/state", "/api/now", "/clip/c1.mp4", "/c/abcdefghijklmnop/api/state", "/c/abcdefghijklmnop/clip/c1.mp4"):
            code, raw, _ = self.ask(path)
            self.assertEqual((code, json.loads(raw)["out"]), (401, True), path)
        for path in ("/api/pick", "/api/queue", "/c/abcdefghijklmnop/api/pick", "/sair"):
            self.assertEqual(self.ask(path, {"champ": 103})[0], 401, path)
        self.assertEqual(self.ask(f"/c/{self.token}/api/pick", {"champ": 103}, mark="")[0], 403)          # outro site não consegue mandar comando
        self.assertEqual(self.ask("/entrar", {"code": "x"}, mark="")[0], 403)

    def test_so_a_rede_de_casa(self):
        for host in ("meu-site.com", "meu-site.com:8430", "8.8.8.8:8430", ""):
            self.assertEqual(self.ask("/", host=host or "x")[0], 403, host)
        self.assertEqual(self.ask("/", host="192.168.0.10:8430")[0], 200)
        H = app.phone_handler(self.app)
        far = SimpleNamespace(client_address=("200.10.20.30", 5), headers={"Host": "192.168.0.10:8430"})
        near = SimpleNamespace(client_address=("192.168.0.55", 5), headers={"Host": "192.168.0.10:8430"})
        self.assertEqual((H.allowed(far), H.allowed(near)), (False, True))

    def test_a_porta_do_pc_continua_so_do_pc(self):
        self.assertEqual(self.ask("/api/state", srv=self.pc)[0], 200)
        for host in ("192.168.0.10:8420", "meu-site.com"):
            self.assertEqual(self.ask("/api/state", srv=self.pc, host=host)[0], 403)
        self.assertEqual(self.ask(f"/c/{self.token}/api/state", srv=self.pc)[0], 404)
        self.assertNotIn("--lan", (ROOT / "app.py").read_text("utf-8"))                         # o jeito antigo abria tudo, sem senha

    def test_so_o_que_esta_na_lista(self):
        for path in ("/api/phone", "/api/overlay", "/api/film", "/api/nada", "/api/quit"):
            self.assertEqual(self.me(path)[0], 404, path)
        for path in ("/api/phone", "/api/quit", "/api/show", "/api/hud", "/api/update", "/api/together", "/api/shortcut", "/api/film/test", "/api/clips", "/api/clips/folder", "/api/replay", "/api/olho", "/api/bye", "/api/front"):
            self.assertEqual(self.me(path, {})[0], 404, path)
        self.assertFalse({"/api/phone", "/api/quit", "/api/update"} & (phone.READ | phone.WRITE))

    def test_ajustes_so_os_das_telas_dele(self):
        for body in ({"gemini_key": "x"}, {"claude_key": None}, {"lol_dir": ""}, {"phone": False}, {"film": False}, {"elo": "", "update": "nao"}):
            self.assertEqual(self.me("/api/settings", body)[0], 403, body)
        self.assertEqual(self.me("/api/settings", {"coach_level": 3}), (200, {"ok": True}))
        self.assertEqual((self.app.cfg["coach_level"], self.app.cfg["gemini_key"]), (3, "chave-SEGREDO-2"))
        self.assertEqual(self.me("/api/settings", {"coach_level": "x"})[0], 400)

    def test_segredo_nenhum_sai(self):
        self.app.db.set("away:outro", {"riot_id": "Outra#CONTA"})
        for path in ("/api/state", "/api/now", "/api/clips", "/api/static", "/api/duels", "/api/matches", "/api/board"):
            code, raw, _ = self.ask(f"/c/{self.token}{path}")
            text = raw.decode()
            self.assertEqual(code, 200, path)
            for secret in ("SEGREDO", "fulano", "Outra#CONTA", old.TMP.replace("\\", "\\\\"), self.token):
                self.assertNotIn(secret, text, path)
        s = self.me("/api/state")[1]
        self.assertEqual(set(s["config"]), set(phone.SHOWN))
        self.assertTrue(s["config"]["has_gemini_key"])
        self.assertEqual((s["windowed"], s["update"]["state"], "together" in s, "overlay" in s), (False, "", False, False))
        self.assertEqual(set(self.app.get("/api/state", {})["config"]) - set(s["config"]) - {"lol_dir"} != set(), True)

    def test_celular_olhando_nao_segura_a_janela_do_pc(self):
        self.app.window = SimpleNamespace(seen=0)
        try:
            self.me("/api/state")
            self.me("/api/now")
            self.assertEqual(self.app.window.seen, 0)
            self.ask("/api/now", srv=self.pc)
            self.assertGreater(self.app.window.seen, 0)
        finally:
            self.app.window = None

    def test_a_pagina_e_os_arquivos(self):
        for path in ("/", "/p/abc123", f"/c/{self.token}/"):
            code, raw, head = self.ask(path)
            self.assertEqual((code, head["Content-Type"], b"celular.js" in raw), (200, "text/html; charset=utf-8", True), path)
            self.assertEqual((head["Referrer-Policy"], head["X-Frame-Options"], head["Cache-Control"]), ("no-referrer", "DENY", "no-store"))
        code, _, head = self.ask(f"/c/{self.token}")
        self.assertEqual((code, head["Location"]), (302, f"/c/{self.token}/"))
        for f, kind in (("app.js", "text/javascript"), ("celular.css", "text/css"), ("fonts/marcellus-latin-400-normal.woff2", "font/woff2"), ("aceso.mp4", "video/mp4"), ("icone-celular.png", "image/png")):
            code, _, head = self.ask("/" + f)
            self.assertEqual((code, head["Content-Type"].split(";")[0]), (200, kind), f)
        for path in ("/../app.py", "/..%2fapp.py", "/fita/config.py", "/nada", f"/c/{self.token}/../../app.py"):
            self.assertEqual(self.ask(path)[0], 404, path)

    def test_o_agora_do_celular(self):
        code, n = self.me("/api/now")
        self.assertEqual((code, abs(n["at"] - time.time()) < 5), (200, True))
        self.assertEqual({"at", "lobby", "load", "draft", "phase"} - set(n), set())
        self.assertNotIn("at", json.loads(self.ask("/api/now", srv=self.pc)[1]))                  # a janela do PC compara um com o outro para saber se mudou
        self.app.svc.client.stage, self.app.svc.draft.phase = "Lobby", "Lobby"
        self.app.svc.lobby.last = (0., None)
        n = self.me("/api/now")[1]
        self.assertEqual((n["phase"], n["lobby"]["able"]), ("Lobby", True))
        self.app.svc.client.stage, self.app.svc.client.since, self.app.svc.lobby.last = "ReadyCheck", time.time(), (0., None)
        n = self.me("/api/now")[1]
        self.assertEqual((n["phase"], n["lobby"]["state"], n["lobby"]["answer"]), ("ReadyCheck", "ReadyCheck", None))
        self.assertEqual(self.me("/api/queue", {"do": "aceitar"}), (200, {"ok": True}))
        self.assertEqual(self.app.svc.client.said, "Accepted")
        self.app.svc.client.stage, self.app.svc.draft.phase = "ChampSelect", None

    def test_a_anotacao_vai_para_o_caderno(self):
        self.assertEqual(self.me("/api/duels", {"champ": 238, "text": "guardar o charme"})[0], 200)
        self.assertEqual(self.app.svc.diary.against(238)["text"], "guardar o charme")
        self.assertIn("guardar o charme", json.dumps(self.me("/api/duels")[1], ensure_ascii=False))

    def test_clipe_em_pedacos(self):
        f = Path(old.TMP) / "c.mp4"
        f.write_bytes(bytes(range(256)) * 4)
        with mock.patch.object(self.app.svc.clips, "file", lambda k: f if k == "c1.mp4" else None):
            port = self.srv.server_address[1]
            r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(f"http://127.0.0.1:{port}/c/{self.token}/clip/c1.mp4", headers={"Range": "bytes=10-19"}), timeout=5)
            self.assertEqual((r.status, r.read(), r.headers["Content-Range"]), (206, bytes(range(10, 20)), "bytes 10-19/1024"))
            self.assertEqual(self.ask(f"/c/{self.token}/clip/c9.mp4")[0], 404)

    def test_o_video_da_tela_acesa_vem_em_pedacos(self):
        """O iPhone pede os dois primeiros bytes antes de tocar. Se vier o arquivo inteiro no lugar, ele não toca, e a tela apaga no meio da partida."""
        port = self.srv.server_address[1]
        for f in ("aceso.mp4", "aceso-som.mp4"):
            r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(f"http://127.0.0.1:{port}/{f}", headers={"Range": "bytes=0-1"}), timeout=5)
            size = (WEB / f).stat().st_size
            self.assertEqual((r.status, len(r.read()), r.headers["Content-Range"], r.headers["Content-Type"]), (206, 2, f"bytes 0-1/{size}", "video/mp4"))
            self.assertLess(size, 20_000)
        self.assertIn(b"mp4a", (WEB / "aceso-som.mp4").read_bytes())                              # com faixa de som, que é o que o iPhone exige
        self.assertNotIn(b"mp4a", (WEB / "aceso.mp4").read_bytes())                               # sem, para o Android não cortar a música

    def test_sair_e_ser_tirado(self):
        t = self.enter()
        self.assertEqual(self.ask(f"/c/{t}/api/now")[0], 200)
        self.assertEqual(self.ask(f"/c/{t}/sair", {})[0], 200)
        self.assertEqual(self.ask(f"/c/{t}/api/now")[0], 401)
        t = self.enter()
        i = self.app.phone.known(t)["id"]
        v = json.loads(self.ask("/api/phone", {"forget": i}, srv=self.pc)[1])
        self.assertNotIn(i, [x["id"] for x in v["list"]])
        self.assertEqual(self.ask(f"/c/{t}/api/state")[0], 401)

    def test_ajustes_do_pc(self):
        v = json.loads(self.ask("/api/phone", {"invite": True}, srv=self.pc)[1])
        self.assertEqual((v["on"], len(v["door"]["pin"]), v["door"]["left"] > 290), (True, 6, True))
        t = json.loads(self.ask("/entrar", {"pin": v["door"]["pin"]}, agent=IPHONE)[1])["token"]
        v = json.loads(self.ask("/api/phone", srv=self.pc)[1])
        self.assertEqual((v["door"], v["joined"][:6], v["list"][-1]["here"]), (None, "iPhone", True))
        self.app.phone.leave(t)


class LigaEDesliga(unittest.TestCase):
    """Com portas de verdade, inclusive no Windows, que não devolve uma porta enquanto alguém ainda está nela."""
    def test_quem_estava_conectado_cai_e_a_porta_volta(self):
        import http.client
        a = Porta.app if hasattr(Porta, "app") else app.App(True)
        port = old.ThreadingHTTPServer(("127.0.0.1", 0), None)
        free = port.server_address[1]
        port.server_close()
        p = phone.Phone(a, lambda n: app.Server(("0.0.0.0", n), app.phone_handler(a)))
        before, a.phone = a.phone, p
        self.addCleanup(lambda: (p.close(), setattr(a, "phone", before)))
        p.list = []
        p.save = lambda rows: setattr(p, "list", rows)
        self.assertTrue(p.open([free]))
        p.invite()
        t = p.enter({"code": p.door["code"]}, IPHONE)
        c = http.client.HTTPConnection("127.0.0.1", free, timeout=10)
        self.addCleanup(c.close)
        c.request("GET", f"/c/{t}/api/now")
        r = c.getresponse()
        r.read()
        self.assertEqual((r.status, len(p.lines)), (200, 1))                                    # a conexão ficou aberta, como o navegador deixa
        p.close()
        with self.assertRaises((OSError, http.client.HTTPException)):
            c.request("GET", f"/c/{t}/api/now")
            c.getresponse().read()
        self.assertTrue(p.open([free], 8))
        self.assertEqual((p.port, p.why), (free, None))
        self.assertTrue(p.known(t))                                                             # e o celular continua na lista


class Carregando(unittest.TestCase):
    def test_a_hora_de_ler(self):
        duel = {"text": "x"}
        svc = SimpleNamespace(draft=SimpleNamespace(phase="GameStart", kind="rift", now={"locked": 103}), seats=SimpleNamespace(now={"me": "MIDDLE", "ours": {"MIDDLE": 103}, "theirs": {"MIDDLE": 238, "TOP": 86}}),
                              matchup=SimpleNamespace(last={"title": "Jogue recuado"}), diary=SimpleNamespace(against=lambda c: duel if c == 238 else None))
        v = phone.loading(svc, None)
        self.assertEqual((v["champ"], v["foe"], v["duel"], v["brief"]["title"], sorted(v["theirs"])), (103, 238, duel, "Jogue recuado", [86, 238]))
        self.assertIsNone(phone.loading(svc, {"t": 3}))                                         # a partida abriu: daí em diante é a tela da partida
        svc.draft.kind, svc.draft.now = "aram", {"hover": 103}
        self.assertEqual((phone.loading(svc, None)["foe"], phone.loading(svc, None)["theirs"]), (None, []))
        svc.draft.now = {"arena": True, "champ": 103}
        self.assertIsNone(phone.loading(svc, None))                                             # a Arena já tem a tela dela
        svc.draft.now, svc.draft.phase = {"locked": 103}, "ChampSelect"
        self.assertIsNone(phone.loading(svc, None))


class Pagina(unittest.TestCase):
    tags = staticmethod(lambda f: re.findall(r'<script src="/([\w.-]+)"', (WEB / f).read_text("utf-8")))

    def test_as_mesmas_pecas_do_pc(self):
        pc, cel = self.tags("index.html"), self.tags("celular.html")
        self.assertEqual(cel[0], "celular.js")                                                  # antes das outras: o app.js pergunta por ela ao abrir
        self.assertEqual(set(pc) - set(cel), {"qr.js", "aparelho.js"})
        self.assertEqual(cel[-1], "app.js")
        self.assertEqual(set(cel) - set(pc), {"celular.js"})
        ids = lambda f: set(re.findall(r'id="(\w+)"', (WEB / f).read_text("utf-8")))
        self.assertEqual(ids("index.html") - ids("celular.html"), set())                         # as peças procuram estes lugares na página

    def test_tudo_que_as_telas_pedem_ele_pode_pedir(self):
        """Rota nova que uma tela use e que não esteja na lista abriria vazia no celular. O que é só do PC está escrito aqui, de propósito."""
        only = {"/api/phone", "/api/update", "/api/front", "/api/bye", "/api/hud", "/api/shortcut", "/api/together", "/api/meta", "/api/film/test", "/api/clips/enable", "/api/clips/stop", "/api/clips/folder", "/api/replay"}
        used = {m.rstrip("/") for f in WEB.glob("*.js") for m in re.findall(r"""["'`](/api/[a-z/]+)""", f.read_text("utf-8"))}
        self.assertEqual(used - phone.READ - phone.WRITE - only, set())
        self.assertEqual((phone.READ | phone.WRITE) - used - {"/api/pros", "/api/mains"}, set())       # e nada sobra na lista

    def test_a_cor_diz_o_que_o_toque_faz(self):
        """Avermelhada para banir, azulada para escolher, no celular e no PC. Quem decide é uma função só, e as duas telas passam por ela."""
        css, pc, cel = ((WEB / f).read_text("utf-8") for f in ("style.css", "app.js", "celular.js"))
        tone = lambda k: re.search(r"\[data-mood=%s\]\{([^}]+)\}" % k, css).group(1)
        rgb = lambda k, v: tuple(int(re.search(rf"--{v}:#(\w{{6}})", tone(k)).group(1)[i:i + 2], 16) for i in (0, 2, 4))
        for v in ("bg", "raise", "gold"):
            (r, _, b), (r2, _, b2) = rgb("ban", v), rgb("pick", v)
            self.assertTrue(r > b and b2 > r2, v)
        self.assertEqual((pc.count("skyNow("), cel.count("skyNow(")), (3, 1))
        self.assertIn('if (v !== "agora") skyNow();', pc)                                       # saiu da seleção, a cor sai junto

    def test_nenhum_endereco_de_fora_novo(self):
        for f in ("celular.html", "celular.js", "celular.css", "qr.js", "aparelho.js"):
            self.assertFalse(re.findall(r"https?://(?!\$\{)[\w.]+", (WEB / f).read_text("utf-8")), f)

    @unittest.skipUnless(shutil.which("node"), "sem node aqui")
    def test_o_codigo_qr(self):
        """O desenho destes três foi conferido com dois leitores e com outro gerador em 30/12/2026. Mudou um ponto, o celular pode não ler."""
        js = (WEB / "qr.js").read_text("utf-8") + "\nfor (const t of JSON.parse(process.argv[1])) console.log(qr(t));"
        texts = ["http://192.168.0.10:8430/p/abcdefghijklmnop", "http://10.0.0.2:8439/p/Zz09-_Zz09-_Zz09", "a"]
        out = subprocess.run([shutil.which("node"), "-e", js, json.dumps(texts)], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip().split("\n")
        self.assertEqual([hashlib.sha256("".join(re.findall(r"M\d+ \d+", x)).encode()).hexdigest()[:16] for x in out], QR)


QR = ["72a3cfc96558f887", "aacbb7d0132b36b9", "36e51b8eeb6e3c0c"]


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class Firewall(unittest.TestCase):
    def test_libera_e_confere(self):
        p = phone.Phone(SimpleNamespace(cfg=None, db=None, stop=threading.Event()), None)
        p.port = 8437
        drop = ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={phone.RULE}"]
        subprocess.run(drop, capture_output=True)
        self.addCleanup(subprocess.run, drop, capture_output=True)
        self.assertIs(p.wall(), False)
        got = []
        t = threading.Thread(target=lambda: got.append(p.release()), daemon=True)
        t.start()
        t.join(40)
        self.assertEqual(got, [True])
        p.port = 8438
        self.assertIs(p.wall(), False)                                                          # a regra é da outra porta


class ForaDoWindows(unittest.TestCase):
    def test_as_regras(self):
        p = phone.Phone(SimpleNamespace(cfg=None, db=None, stop=threading.Event()), None)
        p.port = 8430
        self.assertEqual(len(p.rules()), 2 if not phone.EXE else 3)
        self.assertIn("remoteip=localsubnet", p.rules()[-1])                                     # nunca para a internet inteira
        self.assertIn("localport=8430", p.rules()[-1])
        with mock.patch.object(phone, "EXE", Path("C:/x/NomeBanido.exe")):
            self.assertIn("program=", p.rules()[0])
        if sys.platform != "win32":
            self.assertIsNone(p.wall())
            with self.assertRaises(ValueError):
                p.release()


if __name__ == "__main__":
    unittest.main()
