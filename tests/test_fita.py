"""Testes sem internet. Roda com: python -m unittest discover tests"""
import json
import os
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = tempfile.mkdtemp()
os.environ["FITA_DATA"] = TMP
os.environ.pop("ANTHROPIC_API_KEY", None)

from fita import ai, aram, builds, cards, client, coach, config, demo, draft, extract, hud, kits, lab, live, macro, opgg, panels, picks, pix, pros, review, scout, stats, window  # noqa: E402
from fita.config import Config  # noqa: E402
from fita.db import DB, unpack  # noqa: E402
from fita.extract import ROLES  # noqa: E402
from fita.service import Service  # noqa: E402
from fita.static import Static, plain  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
import mesa  # noqa: E402
import real  # noqa: E402

REFRESH, cards.Cards.refresh = cards.Cards.refresh, lambda self, wait=False: None        # nenhum teste baixa a tabela das cartas sem querer
config.ROOT = Path(TMP) / "sem" / "dados" / "antigos"        # rodando na pasta do app, os testes não leem o histórico de verdade


def here(fn, *a):
    """No lugar de rodar à parte: roda na hora, para o teste ver o resultado logo depois."""
    fn(*a)
    return mock.Mock()


def serve(fn, tls=None):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def go(self):
            n = int(self.headers.get("Content-Length") or 0)
            code, body, head = fn(self, self.rfile.read(n))
            self.send_response(code)
            for k, v in head.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = go
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    if tls:
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain(*tls)
        s.socket = c.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, s.server_address[1]


def fresh(name):
    db = DB(Path(TMP) / f"{name}.db")
    st = Static(db, demo.static)
    st.refresh()
    return db, st


def tls():
    k, c = Path(TMP) / "k.pem", Path(TMP) / "c.pem"
    if not k.exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", k, "-out", c, "-days", "1", "-subj", "/CN=x"],
                       check=True, capture_output=True)
    return c, k


@unittest.skipUnless(shutil.which("openssl"), "precisa de openssl")
class ClienteDoLol(unittest.TestCase):
    """Cliente do LoL simulado: https local, certificado próprio, senha no lockfile."""
    def setUp(self):
        self.fake, self.paths, self.auth = demo.FakeClient(), [], "Basic " + __import__("base64").b64encode(b"riot:segredo").decode()

        def fn(h, body):
            self.paths.append((h.command, h.path))
            if h.headers["Authorization"] != self.auth:
                return 401, b"{}", {}
            try:
                if h.command != "GET":
                    self.fake.request(h.command, h.path, json.loads(body) if body else None)
                    return 204, b"", {}
                return 200, json.dumps(self.fake.get(h.path)).encode(), {}
            except client.ClientError:
                return 404, b"{}", {}
        self.srv, self.port = serve(fn, tls())
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.lock(self.port)
        self.c = client.Client(lambda: str(self.dir))
        self.c.pause = 0

    def lock(self, port, pw="segredo"):
        (self.dir / "lockfile").write_text(f"LeagueClient:4242:{port}:{pw}:https")

    def service(self, name, **cfg):
        c = Config()
        c.values.update(my_matches=5, **cfg)
        db = DB(Path(TMP) / f"{name}.db")
        self.addCleanup(db.close)
        s = Service(c, db, self.c, demo.fake_opgg, demo.static)
        s.draft.go = here
        return s

    def test_sincroniza_sem_chave_e_so_le(self):
        s = self.service("lcu")
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual(s.db.one("SELECT COUNT(*) c FROM mine")["c"], 5)
        self.assertEqual(s.db.get("riot_id"), "Demo#BAN")
        self.assertEqual([r["queueType"] for r in s.db.get("rank")], ["RANKED_SOLO_5x5"])
        self.assertEqual({m for m, _ in self.paths}, {"GET"})      # sincronizar só lê
        n = len(self.paths)
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual(s.jobs["sync"].text, "Tudo em dia")
        self.assertFalse([p for _, p in self.paths[n:] if "/games/" in p])     # não baixa de novo o que já tem

    def test_historico_grande_e_historico_travado_em_20(self):
        self.assertEqual(len(self.c.history(24, [420])), 24)
        good = self.fake.get
        self.fake.get = lambda p: good("/matches?begIndex=0&endIndex=19") if "/matches?" in p else good(p)
        self.assertEqual(len(self.c.history(24, [420])), 20)

    def test_escolhe_e_confirma_o_campeao_so_no_clique(self):
        s = self.service("escolha", auto_build=True)
        s.st.refresh()
        writes = lambda: [(m, p.split("/v1/")[1]) for m, p in self.paths if "/actions/" in p]
        for _ in range(3):
            s.draft.step()
        d = s.draft.now
        self.assertEqual((writes(), d["turn"], d["hover"], d["locked"]), ([], {"now": True}, 0, 0))       # sozinho, nunca
        self.assertTrue(0 < d["ends"] - time.time() <= 27 and 103 in d["free"] and 157 not in d["free"])
        self.assertEqual(s.draft.take(61), {"champ": 61, "locked": False})
        s.draft.step()
        self.assertEqual((writes(), s.draft.now["hover"], s.draft.now["locked"], s.draft.sent), ([("PATCH", "session/actions/22")], 61, 0, None))
        for champ, why in ((90, "já foi banido"), (238, "já foi banido ou escolhido"), (157, "não está liberado")):
            with self.assertRaisesRegex(client.ClientError, why):
                s.draft.take(champ, True)
        s.draft.take(103, True)
        self.assertEqual(writes()[1:], [("PATCH", "session/actions/22")])
        s.draft.step()
        self.assertEqual((s.draft.now["locked"], s.draft.now["turn"], s.draft.sent["champ"]), (103, None, 103))        # confirmou, a build já foi
        with self.assertRaisesRegex(client.ClientError, "já confirmou"):
            s.draft.take(61, True)
        self.assertEqual(len(writes()), 2)

    def test_confirmar_espera_a_vez_e_tem_plano_b(self):
        s = self.service("vez")
        s.st.refresh()
        self.fake.to_ban = True
        s.draft.take(103)                                                      # antes da vez dá para mostrar, não para confirmar
        self.assertEqual(self.fake.hover, 103)
        with self.assertRaisesRegex(client.ClientError, "não é a sua vez"):
            s.draft.take(103, True)
        self.fake.to_ban, good, sent = False, self.fake.request, []

        def deaf(method, path, body=None):                                     # um cliente que mostra o campeão mas ignora o "confirmado" do primeiro pedido
            sent.append((method, path.rsplit("/", 1)[1]))
            return good(method, path, {"championId": body["championId"]} if method == "PATCH" else body)
        self.fake.request = deaf
        s.draft.take(103, True)
        self.assertEqual((sent, self.fake.locked), ([("PATCH", "22"), ("POST", "complete")], 103))
        self.fake.locked, self.fake.aram = 0, True
        with self.assertRaisesRegex(client.ClientError, "Não há escolha"):
            s.draft.take(103, True)

    def test_cliente_fechado(self):
        self.lock(1)                                  # lockfile velho, ninguém na porta
        self.assertFalse(self.c.is_open())
        self.assertIn("fechado", self.service("off").run_now("sync"))
        (self.dir / "lockfile").unlink()
        with self.assertRaises(client.ClientClosed):
            self.c.me()

    def login(self, who, name, shift=0):
        """Outra conta entra no cliente, com as partidas dela."""
        good = self.fake.__class__.get

        def get(path):
            m = re.search(r"/(?:games|game-timelines)/(\d+)$", path)
            out = json.dumps(good(self.fake, path[:m.start(1)] + str(int(m.group(1)) - shift) if m else path))
            out = re.sub(r'"gameId": (\d+)', lambda m: f'"gameId": {int(m.group(1)) + shift}', out)
            return json.loads(out.replace('"eu"', f'"{who}"').replace('"Demo"', f'"{name}"').replace('"leaguePoints": 47', f'"leaguePoints": {47 - shift % 40}'))
        self.fake.get = get
        self.addCleanup((config.DATA / "config.json").unlink, missing_ok=True)          # a troca grava os ajustes, e eles não podem passar para o próximo teste

    def test_trocar_de_conta_guarda_a_que_sai(self):
        s, ids = self.service("conta"), lambda: [r["match_id"] for r in s.db.all("SELECT match_id FROM mine ORDER BY ts DESC")]
        count = lambda t: s.db.one(f"SELECT COUNT(*) c FROM {t}")["c"]
        self.login("eu", "Demo")
        self.assertIsNone(s.run_now("sync"))
        first, parts = ids(), count("parts")
        s.db.run("UPDATE mine SET coach='texto da IA' WHERE match_id=?", first[2])
        s.db.run("INSERT INTO live(id,started,riot_id,champ_key,match_id) VALUES(1,1,'Demo#BAN','ahri',?)", first[0])
        s.db.run("INSERT INTO live(id,started,riot_id,champ_key) VALUES(2,2,'Smurf#BAN','zed')")       # a outra já jogou com o app aberto, antes de ele perceber a troca
        s.db.set("skipped", ["BR1_1"])
        s.cfg.update({"focus": {"key": "cs10", "since": 5, "base": 60, "goal": 70}})
        reports, mastery = [s.report(m) for m in first], s.db.get("mastery")

        self.login("outra", "Smurf", 501)
        self.assertIsNone(s.run_now("sync"))
        second = ids()
        self.assertEqual((len(second), set(first) & set(second), s.db.get("riot_id"), s.db.get("skipped"), s.cfg["focus"]), (5, set(), "Smurf#BAN", None, {}))
        self.assertEqual([r["id"] for r in s.db.all("SELECT id FROM live")], [2])
        self.assertEqual(s.db.away(), [("Demo#BAN", 5)])
        self.assertEqual({r["match_id"] for r in s.engine.data()["rows"]}, set(second))                    # nenhuma conta mistura com a outra
        self.assertEqual(s.db.get("rank")[0]["leaguePoints"], 26)

        n = len(self.paths)
        self.login("eu", "Demo")
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual((ids(), count("parts"), s.db.get("skipped"), s.db.get("mastery")), (first, parts, ["BR1_1"], mastery))
        self.assertEqual(s.db.one("SELECT coach FROM mine WHERE match_id=?", first[2])["coach"], "texto da IA")
        self.assertEqual((s.cfg["focus"]["key"], s.db.away(), [r["id"] for r in s.db.all("SELECT id FROM live")]), ("cs10", [("Smurf#BAN", 5)], [1]))
        self.assertFalse([p for _, p in self.paths[n:] if "/games/" in p])                                 # voltou tudo do disco, sem baixar de novo
        self.assertEqual([s.report(m)["match_id"] if "match_id" in s.report(m) else s.report(m)["kda"] for m in first], [r["match_id"] if "match_id" in r else r["kda"] for r in reports])
        for t in ("mine", "parts", "live"):
            self.assertEqual({r["owner"] for r in s.db.all(f"SELECT DISTINCT owner FROM away_{t}")}, {"outra"})

        self.login("nova", "Terceira", 9002)                                                               # e a terceira não apaga a segunda
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual(sorted(s.db.away()), [("Demo#BAN", 5), ("Smurf#BAN", 5)])

    def test_icone_da_conta(self):
        """O ícone vem do cliente, é de cada conta e muda na tela pouco depois de você trocar."""
        good, face = self.fake.__class__.get, {"eu": 588, "outra": 4568}
        who = ["eu"]
        self.fake.get = lambda path: {"puuid": who[0], "gameName": who[0], "tagLine": "BAN", "profileIconId": face[who[0]]} if path.endswith("current-summoner") else good(self.fake, path)
        s = self.service("icone")
        self.assertIsNone(s.db.get("icon"))                                                                # antes do primeiro login, a tela mostra as iniciais
        s.run_now("sync")
        self.assertEqual(s.db.get("icon"), 588)

        def look():                                                                                        # uma volta do agendador
            stop = mock.Mock(wait=mock.Mock(side_effect=[False, True]))
            with mock.patch.object(s, "start"):
                s.scheduler(stop)
            return s.db.get("icon")
        face["eu"] = 29
        self.assertEqual(look(), 29)
        who[0] = "outra"
        self.assertEqual(look(), 29)                                                                       # outra conta: quem troca é a leitura do histórico, tudo junto
        with mock.patch.object(s.client, "history", return_value=[]):
            s.run_now("sync")
            self.assertEqual((s.db.get("icon"), look()), (4568, 4568))
            who[0] = "eu"
            s.run_now("sync")
        self.assertEqual(s.db.get("icon"), 29)
        for odd in (-1, None, "7"):
            face["eu"] = odd
            self.assertIsNone(look())                                                                      # conta sem ícone
        face["eu"] = 0
        self.assertEqual(look(), 0)                                                                        # o zero é um ícone de verdade

    def test_troca_de_conta_que_falha_nao_perde_nada(self):
        s = self.service("falha")
        s.run_now("sync")
        before = [tuple(r) for r in s.db.all("SELECT match_id, ts FROM mine")]
        with self.assertRaises(TypeError):
            s.db.change("eu", "outra", "X#Y", {"focus": object()})                                         # não dá para guardar: desfaz a troca inteira
        self.assertEqual(([tuple(r) for r in s.db.all("SELECT match_id, ts FROM mine")], s.db.get("owner"), s.db.away()), (before, "eu", []))
        s.db.run("INSERT INTO live(id,started,riot_id) VALUES(9,9,'A#B')")                                 # e o banco segue aceitando escrita

    def test_banco_antigo_ganha_as_tabelas_e_os_clipes_ganham_dona(self):
        f = Path(TMP) / "conta-velha.db"
        c = sqlite3.connect(f)
        c.executescript("""CREATE TABLE clips(id INTEGER PRIMARY KEY, match_id TEXT, a REAL, b REAL, file TEXT, title TEXT, made INTEGER);
            INSERT INTO clips(match_id,file) VALUES('BR1_9000000','x.mp4'),('BR1_777','y.mp4');""")
        c.commit()
        c.close()
        cfg = Config()
        cfg.values.update(my_matches=5)
        db = DB(f)
        self.addCleanup(db.close)
        s = Service(cfg, db, self.c, demo.fake_opgg, demo.static)
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual([r["who"] for r in db.all("SELECT who FROM clips ORDER BY id")], ["eu", None])
        db.run("ALTER TABLE mine ADD COLUMN extra TEXT")                                                    # coluna nova em versão futura: a tabela das guardadas acompanha
        db.close()
        self.assertIn("extra", DB(f).cols("away_mine"))

    def test_partida_quebrada_nao_derruba_as_outras(self):
        good = self.fake.get
        first = list(self.fake.games)[0]
        self.fake.get = lambda p: {"gameId": 1} if p.endswith(f"/games/{first}") else good(p)
        s = self.service("quebrada")
        self.assertIsNone(s.run_now("sync"))
        self.assertEqual(s.db.one("SELECT COUNT(*) c FROM mine")["c"], 4)


    # --- mandar a build ---------------------------------------------------------
    def test_manda_build_sem_tocar_no_que_e_teu(self):
        s = self.service("envio")
        s.st.refresh()
        out = s.draft.send(103, "MIDDLE", 238)
        self.assertEqual((out["runas"], out["itens"], out["errors"]), (True, True, []))
        s.draft.send(61, "MIDDLE")                       # segunda vez troca a do app, não acumula
        self.assertEqual([p["name"] for p in self.fake.pages], ["minha página", "Nome Banido: Orianna"])
        self.assertEqual([x["title"] for x in self.fake.sets["itemSets"]], ["meu conjunto", "Nome Banido: Orianna"])
        page = self.fake.pages[-1]
        self.assertEqual((len(page["selectedPerkIds"]), page["current"]), (9, True))
        kept = json.loads((config.DATA / "itens-antes-do-fita.json").read_text("utf-8"))
        self.assertEqual([x["title"] for x in kept["itemSets"]], ["meu conjunto"])

    def test_troca_o_que_ficou_com_o_nome_antigo(self):
        self.fake.pages += [{"id": 8, "name": "Fita: Ahri contra Zed", "isDeletable": True}, {"id": 9, "name": "Fitando o mid", "isDeletable": True}]
        self.fake.sets["itemSets"] += [{"title": "Fita: Ahri"}, {"title": "Fita métrica"}]
        s = self.service("nome")
        s.st.refresh()
        s.draft.send(103, "MIDDLE")
        self.assertEqual([p["name"] for p in self.fake.pages], ["minha página", "Fitando o mid", "Nome Banido: Ahri"])       # só sai o que era nosso
        self.assertEqual([x["title"] for x in self.fake.sets["itemSets"]], ["meu conjunto", "Fita métrica", "Nome Banido: Ahri"])

    def test_nome_comprido_nao_corta_no_meio(self):
        self.c.send_runes("Nome Banido: Aurelion Sol contra Heimerdinger", [[8100, 1, 2, 3, 4], [8200, 5, 6]], [5008, 5008, 5001])
        self.assertEqual(self.fake.pages[-1]["name"], "Nome Banido: Aurelion Sol")
        self.c.send_runes("Nome Banido: Shyvana contra Cho'Gath", [[8100, 1, 2, 3, 4], [8200, 5, 6]], [5008, 5008, 5001])
        self.assertEqual(self.fake.pages[-1]["name"], "Nome Banido: Shyvana contra Cho'Gath")

    def test_paginas_cheias_avisa_e_manda_os_itens(self):
        good = self.fake.get
        self.fake.get = lambda p: {"canAddCustomPage": False} if "inventory" in p else good(p)
        s = self.service("cheia")
        s.st.refresh()
        out = s.draft.send(103, "MIDDLE")
        self.assertEqual((out["runas"], out["itens"]), (False, True))
        self.assertIn("cheias", out["errors"][0])
        self.assertEqual([p["name"] for p in self.fake.pages], ["minha página"])

    def test_selecao_inteira(self):
        s = self.service("selecao", auto_build=True, auto_pick="popular")
        s.run_now("sync")
        d = s.draft
        d.step()
        v = d.view()["draft"]
        self.assertEqual((v["role"], v["foe"], v["locked"]), ("MIDDLE", 238, 0))
        ids = [c["champ"] for c in v["picks"]]
        self.assertTrue(len(ids) > 1 and not set(ids) & {90, 238, 122, 254, 222})     # banido, inimigo e aliados fora
        self.assertIsNone(d.sent)
        self.fake.locked = 103
        d.step()
        self.assertEqual((d.sent["champ"], d.sent["enemy"], d.sent["errors"]), (103, 238, []))
        n = len([1 for m, _ in self.paths if m != "GET"])
        d.step()
        self.assertEqual(len([1 for m, _ in self.paths if m != "GET"]), n)              # não fica mandando de novo
        self.assertFalse([p for m, p in self.paths if m != "GET" and "champ-select" in p])    # nunca escolhe nem bane
        self.fake.stage = "InProgress"
        d.step()
        self.assertIsNone(d.view()["draft"])

    def test_fase_de_ban(self):
        s = self.service("ban", auto_build=True)
        s.run_now("sync")
        self.fake.to_ban = True
        s.draft.step()
        s.draft.deep.join(20)
        v = s.draft.view()["draft"]
        self.assertTrue(v["to_ban"] and v["ban_ideas"])
        self.assertFalse({b["champ"] for b in v["ban_ideas"]} & {90, 122, 254, 222})       # nem o já banido nem o que o time mostrou
        self.assertFalse([p for m, p in self.paths if m != "GET"])                         # só sugere: não bane nada
        self.fake.to_ban = False
        s.draft.step()
        self.assertFalse(s.draft.view()["draft"]["to_ban"])

    def test_no_classico_o_app_fica_quieto(self):
        good = self.fake.get
        self.fake.get = lambda p: {"map": {"id": 453, "gameMode": "JADE"}} if "gameflow/v1/session" in p else good(p)
        s = self.service("especial", auto_build=True)
        s.st.refresh()
        self.fake.locked = 103
        s.draft.step()
        self.assertEqual(s.draft.view()["draft"], {"other": True, "mode": "Clássico", "barred": True})
        self.assertFalse([p for m, p in self.paths if m != "GET"])                         # nem build, nem runa, nem feitiço

    def test_modo_da_partida(self):
        c, good = self.fake, self.fake.get
        for s, want in (({"map": {"id": 11, "gameMode": "CLASSIC"}}, "rift"), ({"map": {"id": 11}, "gameData": {"queue": {"gameMode": "SWIFTPLAY"}}}, "rift"),
                        ({"map": {"id": 12, "gameMode": "ARAM"}}, "aram"), ({"map": {"id": 12, "gameMode": "KIWI"}}, "aram"),
                        ({"map": {"id": 11, "gameMode": "ARURF"}}, "solto"), ({"map": {"id": 21}}, "solto"), ({"map": {"id": 30, "gameMode": "CHERRY"}}, "arena"), ({"map": {"id": 30}}, "arena"), ({"map": {"id": 12, "gameMode": "KIWI_JADE"}}, "fora"), ({"map": {"id": 453}}, "fora"), ({"map": {"id": 35, "gameMode": "BRAWL"}}, "fora"),
                        ({"map": {"id": 11}}, "rift"), ({"map": {"id": 12}}, "aram"), ({"map": None}, None), (None, None)):
            c.get = lambda p, s=s: s if "gameflow/v1/session" in p else good(p)
            self.assertEqual(c.mode() and c.mode().kind, want, s)

    def test_urf_com_banco_nao_vira_aram(self):
        good, self.fake.aram = self.fake.get, True
        self.fake.get = lambda p: {"map": {"id": 11, "gameMode": "ARURF"}} if "gameflow/v1/session" in p else good(p)
        s = self.service("urf", auto_build=True)
        s.st.refresh()
        for _ in range(2):
            s.draft.step()
            s.draft._since = 0
        self.assertEqual(s.draft.view()["draft"]["loose"], "URF")
        end = time.time() + 20
        while time.time() < end and len(self.fake.sets["itemSets"]) < 2:
            time.sleep(.05)
        new = self.fake.sets["itemSets"][-1]
        self.assertEqual((new["associatedMaps"], "ARAM" in new["title"]), ([11], False))

    def test_conta_da_partida_chega_depois_dos_picks(self):
        s = self.service("fundo")
        s.run_now("sync")
        s.draft.step()
        self.assertTrue(s.draft.view()["draft"]["picks"])
        s.draft.deep.join(20)
        v = s.draft.view()["draft"]
        self.assertTrue(0 < v["chance"]["p"] < 1 and all(0 < c["chance"] < 1 for c in v["picks"]))
        self.assertIsNone(v["plan"])
        self.fake.locked = 103
        s.draft.step()
        s.draft.deep.join(20)
        v = s.draft.view()["draft"]
        self.assertEqual((v["plan"]["champ"], v["plan"]["foe"]), (103, 238))
        self.assertIn("mao", {p["kind"] for p in v["chance"]["parts"]})

    def test_aram_ordena_o_banco_e_manda_so_depois_de_assentar(self):
        self.fake.aram = True
        s = self.service("aram", auto_build=True)
        s.st.refresh()
        s.draft.step()
        v = s.draft.view()["draft"]
        rates = [b["wr"] for b in v["bench_power"]]
        self.assertEqual((len(rates), rates), (6, sorted(rates, reverse=True)))
        self.assertEqual([b["champ"] for b in v["bench_power"] if b["mine"]], [103])
        self.assertIsNone(s.draft.sent)                                                    # acabou de cair o campeão: ainda pode trocar
        s.draft._since -= 10
        s.draft.step()
        self.assertEqual((s.draft.sent["champ"], s.draft.sent["role"], s.draft.sent["errors"]), (103, "ARAM", []))
        got = self.fake.sets["itemSets"][-1]
        self.assertEqual((got["associatedMaps"], got["title"]), ([12], "Nome Banido: Ahri no ARAM"))


    # --- a build tem que chegar na seleção ------------------------------------------------
    def slow(self, s, wait):
        """OP.GG demorado como o de verdade, e tudo rodando à parte como no app."""
        asked, real_send = [], s.gg.send
        def send(tool, args):
            asked.append((time.time(), tool, dict(args)))
            time.sleep(wait)
            return real_send(tool, args)
        s.gg.send = send
        del s.draft.go                                                       # volta a rodar à parte
        stop = threading.Event()
        t = threading.Thread(target=s.draft.run, args=(stop,), daemon=True)
        self.addCleanup(lambda: (stop.set(), s.draft.hurry(), t.is_alive() and t.join(10)))
        return asked, t

    def until(self, fn, limit=12):
        t0 = time.time()
        while time.time() - t0 < limit:
            if fn():
                return time.time() - t0
            time.sleep(.02)
        self.fail("não aconteceu a tempo")

    def test_confirmou_a_build_chega_em_segundos(self):
        """Era o defeito da 1.0: com o OP.GG frio, a build só saía depois que a partida abria."""
        s = self.service("rapida", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        s.gg.base()                                                          # a lista de rotas já veio ao abrir o app; do campeão, nada
        asked, t = self.slow(s, .4)
        self.fake.locked = 103
        t0 = time.time()
        t.start()
        first = self.until(lambda: s.draft.sent and s.draft.sent.get("runas") and s.draft.sent.get("itens"))
        self.assertLess(first, 3, "a primeira build demorou")
        self.assertEqual((self.fake.stage, s.draft.sent["champ"]), ("ChampSelect", 103))
        self.until(lambda: s.draft.sent["option"]["id"] == "medida")
        self.assertLess(time.time() - t0, 6, "a sob medida demorou")
        self.assertEqual(s.draft.sent["errors"], [])
        self.assertEqual({x["id"] for x in s.draft.view()["sent"]["inside"].values()}, {"medida"})        # a rápida não fica marcada como se ainda estivesse lá
        title = self.fake.sets["itemSets"][-1]["title"]
        self.assertEqual(title, "Nome Banido: Ahri contra Zed")
        self.assertGreater(max(sum(a <= x < a + .4 for x, _, _ in asked) for a, _, _ in asked), 3)      # vários pedidos ao mesmo tempo

    def test_picks_demorados_nao_escondem_a_confirmacao(self):
        s = self.service("travada", auto_build=True, auto_pick="popular")
        s.run_now("sync")
        s.gg.base()
        self.slow(s, .5)
        s.draft.step()
        t0 = time.time()
        for _ in range(3):
            s.draft.step()
        self.assertLess(time.time() - t0, .6)                                # olhar o cliente não espera o OP.GG
        self.assertTrue(s.draft.now["busy"])
        self.fake.locked = 103
        s.draft.step()
        self.assertEqual(s.draft.now["locked"], 103)
        self.until(lambda: s.draft.sent and s.draft.sent["champ"] == 103)

    def test_campeao_mostrado_ja_vai_sendo_preparado(self):
        s = self.service("mostrado", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        s.gg.base()
        asked, _ = self.slow(s, .05)
        good = self.fake._session
        self.fake._session = lambda: (lambda x: (x["myTeam"][2].update(championPickIntent=103) if not self.fake.locked else None, x)[1])(good())
        s.draft.step()
        s.draft.step()
        self.until(lambda: s.builds.memo and any(k[0] == 103 for k in s.builds.memo))
        time.sleep(.6)
        self.fake.locked, n = 103, len(asked)
        s.draft.step()
        took = self.until(lambda: s.draft.sent and s.draft.sent["option"]["id"] == "medida")
        self.assertLess(took, 1.5)

    def test_desistiu_no_meio_nao_escreve_no_cliente(self):
        s = self.service("saiu", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        s.gg.base()
        self.slow(s, .3)
        self.fake.locked = 103
        s.draft.step()
        self.fake.stage = "Lobby"                                            # alguém saiu da seleção
        s.draft.step()
        time.sleep(2.5)
        self.assertFalse([p for m, p in self.paths if m != "GET"])

    # --- filtro de elo ---------------------------------------------------------------------------
    def test_filtro_de_elo_muda_picks_e_builds(self):
        s = self.service("filtro")
        s.run_now("sync")
        base = s.picks.best("MIDDLE", 238, {}, {"MIDDLE": 238}, anyone=True, limit=30)["list"]
        wide = s.engine.lab.tiers()
        with self.assertRaises(ValueError):
            s.cfg.update({"elo": "madeira"})
        s.cfg.values["elo"] = "platinum"
        self.assertEqual(s.gg.on, "")                                        # ainda não baixou: valem os números de sempre
        self.assertIs(s.gg.lanes(), s.gg.base())
        self.assertIsNone(s.run_now("elo"))
        self.assertEqual((s.gg.on, set(s.gg.lanes())), ("platinum", set(ROLES)))
        now = s.picks.best("MIDDLE", 238, {}, {"MIDDLE": 238}, anyone=True, limit=30)["list"]
        self.assertEqual({c["champ"] for c in now}, {c["champ"] for c in base})
        self.assertNotEqual([round(c["vs"]["wr"], 4) for c in now], [round(c["vs"]["wr"], 4) for c in base])
        ahri = lambda l: next(c for c in l if c["champ"] == 103)
        lab_, up = s.engine.lab, lambda c: s.engine.lab.tilt("MIDDLE", c)
        want = lab.sig(lab.logit(ahri(base)["vs"]["wr"]) + up(103) - up(238))                 # o confronto de Esmeralda para cima, com a força de cada um no elo
        self.assertAlmostEqual(ahri(now)["vs"]["wr"], want, places=6)
        self.assertTrue(any("na Platina" in v["why"] for v in ahri(now)["versus"]))
        t = lab_.tiers()
        self.assertEqual((t["elo"], wide["elo"]), ("platinum", ""))
        self.assertNotEqual([c["wr"] for c in t["roles"]["MIDDLE"]], [c["wr"] for c in wide["roles"]["MIDDLE"]])
        for lane in s.gg.lanes().values():
            self.assertAlmostEqual(sum(c["pick"] for c in lane), 2, delta=.02)                # dois de cada rota por partida
        v = s.builds.view(103, "MIDDLE", 238, [238, 64])
        first = next(o for o in v["options"] if o["group"] == "numeros")
        self.assertEqual((first["id"], first["title"], v["elo"], v["thin"]), ("popular", "Mais jogada contra Zed", "platinum", False))      # a rota vem antes do elo
        self.assertEqual(next(o for o in v["options"] if o["id"] == "elo")["title"], "Mais popular na Platina")
        self.assertIn("mais popular de Esmeralda para cima", [x.lower().replace("esmeralda", "Esmeralda") for o in v["options"] for x in (o["title"], *o["tags"])])      # cartão próprio, ou etiqueta quando é a mesma build
        self.assertEqual(next(o for o in s.builds.view(103, "MIDDLE")["options"] if o["group"] == "numeros")["title"], "Mais popular na Platina")       # sem rival na mesa, a do elo abre
        self.assertEqual(len({o["id"] for o in v["options"]}), len(v["options"]))
        out = s.draft.send(103, "MIDDLE", 238, "elo", by_hand=True)
        self.assertEqual(out["option"]["title"], "Mais popular na Platina")
        self.assertEqual(s.builds.quick(103, "MIDDLE")["title"], "Mais popular na Platina")
        s.cfg.values["elo"] = ""
        self.assertEqual([c["wr"] for c in lab_.tiers()["roles"]["MIDDLE"]], [c["wr"] for c in wide["roles"]["MIDDLE"]])
        self.assertEqual(next(o for o in s.builds.view(103, "MIDDLE")["options"] if o["group"] == "numeros")["title"], "Mais popular")

    def test_elo_no_formato_de_verdade(self):
        """Respostas do OP.GG de 22/12/2026 para o Ouro. A taxa vem arredondada, e a conta tem que usar as vitórias."""
        head = ("class LolGetChampionAnalysis: data\nclass Data: summary,counters_meta\nclass Summary: positions\nclass Position: name,stats,roles\nclass Stats: play,win_rate,ban_rate,tier_data\n"
                "class TierData: tier,rank,rank_prev_patch\nclass Role: stats\nclass Stats1: play,win\nclass CountersMeta: message\n\nLolGetChampionAnalysis(Data(Summary([")
        tail = ']),CountersMeta("Insufficient matchup sample. See data.summary.positions[].counters[] for raw matchup data (smaller sample).")))'
        real_ = {"AMUMU": (32, "JUNGLE", 'Position("JUNGLE",Stats(63697,0.52,0.02,TierData(2,13,11)),[Role(Stats1(56418,29502)),Role(Stats1(6622,3212))]),Position("SUPPORT",Stats(13025,0.52,0.02,TierData(4,32,32)),[Role(Stats1(8185,4352)),Role(Stats1(3100,1568)),Role(Stats1(1623,826))])'),
                 "KAISA": (145, "BOTTOM", 'Position("ADC",Stats(268604,0.49,0.04,TierData(2,9,5)),[Role(Stats1(220074,106302)),Role(Stats1(45430,24159))])'),
                 "WUKONG": (62, "JUNGLE", 'Position("JUNGLE",Stats(85754,0.52,0.04,TierData(1,9,1)),[Role(Stats1(82554,42946)),Role(Stats1(1556,740))]),Position("TOP",Stats(10544,0.49,0.04,TierData(5,53,41)),[Role(Stats1(9781,4845)),Role(Stats1(275,146))])'),
                 "NUNU_WILLUMP": (20, "JUNGLE", 'Position("JUNGLE",Stats(34903,0.49,0,TierData(null,null,null)),[Role(Stats1(22922,11221)),Role(Stats1(11526,5732))])'),
                 "AHRI": (103, "MIDDLE", 'Position("MID",Stats(179893,0.51,0.05,TierData(1,3,2)),[Role(Stats1(178260,91203))])')}
        names = {"AMUMU": "Amumu", "KAISA": "Kai'Sa", "WUKONG": "Wukong", "NUNU_WILLUMP": "Nunu & Willump", "AHRI": "Ahri"}
        asked = []
        def send(tool, args):
            asked.append(args)
            return head + real_[args["champion"]][2] + tail
        gg = opgg.Opgg(fresh("ouro")[0], lambda: 12, send, lambda: "gold")
        gg.base = lambda: {r: [{"champ": c, "name": names[k], "play": 1000} for k, (c, x, _) in real_.items() if x == r] for r in ROLES}
        seen = []
        out = gg.load("gold", lambda n, t: seen.append((n, t)))
        self.assertEqual((seen[-1], {a["tier"] for a in asked}, len(asked)), ((5, 5), {"gold"}, 5))
        self.assertEqual({r: [c["name"] for c in l] for r, l in out.items()}, {"TOP": ["Wukong"], "JUNGLE": ["Wukong", "Amumu", "Nunu & Willump"], "MIDDLE": ["Ahri"], "BOTTOM": ["Kai'Sa"], "UTILITY": ["Amumu"]})
        amumu = out["JUNGLE"][1]
        self.assertAlmostEqual(amumu["win"] / amumu["play"], (29502 + 3212) / (56418 + 6622), places=4)
        self.assertEqual((amumu["tier"], amumu["rank"], amumu["prev"], amumu["ban"]), (2, 13, 11, .02))
        self.assertEqual((out["JUNGLE"][2]["rank"], gg.on, gg.at("gold") is out), (3, "gold", True))
        gg._at = (None, 0, None)
        self.assertEqual(gg.lanes(), out)                                    # volta igual do banco

    def test_pedidos_iguais_viram_um_e_vencido_serve_na_selecao(self):
        n = []
        def send(tool, args):
            n.append(1)
            time.sleep(.15)
            return '{"data":{"x":%d}}' % len(n)
        db = fresh("vencido")[0]
        gg = opgg.Opgg(db, lambda: 1, send)
        got = []
        def ask():
            got.append(gg.matchup("MIDDLE", "Ahri", "Zed"))
            db.close()
        ts = [threading.Thread(target=ask) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual((len(n), got), (1, [{"x": 1}] * 6))
        db.run("UPDATE cache SET ts=ts-7300")
        with gg.rush("ja"):
            t0 = time.time()
            self.assertEqual(gg.matchup("MIDDLE", "Ahri", "Zed"), {"x": 1})           # venceu, mas na seleção vale mais agora do que certinho depois
            self.assertLess(time.time() - t0, .1)
        for _ in range(100):
            if gg.turn:
                break
            time.sleep(.02)
        self.assertEqual((gg.matchup("MIDDLE", "Ahri", "Zed"), len(n)), ({"x": 2}, 2))      # e a nova veio por trás
        db.run("UPDATE cache SET ts=ts-900000")
        with gg.rush("cache"), self.assertRaises(opgg.Cold):
            gg.matchup("MIDDLE", "Ahri", "Zed")
        with gg.rush("cache"), self.assertRaises(opgg.Cold):
            gg.matchup("MIDDLE", "Ahri", "Yone")

    def test_filtro_com_poucos_jogos_avisa_e_nao_some_com_a_build(self):
        s = self.service("poucos", elo="diamond")
        s.st.refresh()
        good = s.gg.overall
        s.gg.overall = lambda role, champ, tier=None: None if tier == "diamond" else good(role, champ, tier)
        v = s.builds.view(103, "MIDDLE", 238, [238])
        self.assertTrue(v["thin"])
        self.assertEqual(next(o for o in v["options"] if o["group"] == "numeros")["title"], "Mais jogada contra Zed")
        self.assertEqual(next(o for o in s.builds.view(103, "MIDDLE")["options"] if o["group"] == "numeros")["title"], "Mais popular")
        self.assertEqual(s.builds.quick(103, "MIDDLE")["title"], "Mais popular")

    def test_filtro_que_nao_baixa_diz_por_que_e_segue_com_os_de_sempre(self):
        s = self.service("semrede", elo="gold")
        s.st.refresh()
        s.gg.base()
        def down(tool, args):
            raise opgg.OpggError("Sem conexão com o OP.GG: teste")
        s.gg.send = down
        self.assertIn("no Ouro", s.run_now("elo"))
        self.assertIs(s.gg.lanes(), s.gg.base())
        self.assertTrue(s.engine.recommend("MIDDLE")["list"])

    def test_trocar_o_filtro_refaz_a_selecao_aberta(self):
        s = self.service("aberta", auto_build=True, auto_pick="elo")
        s.run_now("sync")
        s.draft.step()
        before = [c["wr"] for c in s.draft.now["any"]]
        s.cfg.values["elo"] = "platinum"
        s.filter()
        self.until(lambda: not s.jobs["elo"].running)
        s.draft.step()
        self.assertNotEqual([c["wr"] for c in s.draft.now["any"]], before)
        self.fake.locked = 103
        s.draft.step()
        self.assertEqual(s.draft.sent["option"]["title"], "Mais popular na Platina")

    def test_temporada_nova_sem_ninguem_no_topo(self):
        """Todo mundo voltou para o Ferro: de Esmeralda para cima não tem jogo, e o app passa a usar todos os elos até encher."""
        few, asked = [True], []

        def gg(tool, args):
            asked.append((tool, args.get("tier")))
            out = demo.fake_opgg(tool, args)
            if tool == "lol_list_lane_meta_champions" and few[0]:
                rows = re.findall(r'Top\("[^"]*",false,(\d+),(\d+)', out)
                self.assertGreater(len(rows), 20)
                out = re.sub(r'(Top\("[^"]*",false,)(\d+),(\d+)', lambda m: f"{m.group(1)}{int(m.group(2)) // 1000},{int(m.group(3)) // 1000}", out)
            return out
        s = self.service("comeco", auto_build=True, auto_pick="popular")
        s.gg.send = gg
        s.db.run("DELETE FROM cache")
        few[0] = False
        self.assertIsNone(s.run_now("meta"))
        self.assertEqual((s.elo(), len(s.db.get("spots")) > 20), ("", True))
        few[0], old = True, lambda: (s.db.run("UPDATE cache SET ts=ts-90000"), s.gg.mem.clear())
        old()
        self.assertIsNone(s.run_now("meta"))
        self.assertEqual((s.elo(), s.gg.on, s.cfg["elo"]), ("all", "", ""))              # escolheu sozinho, e enquanto não baixa vale o de antes
        self.assertTrue(s.stale_elo())
        self.assertIsNone(s.run_now("elo"))
        self.assertEqual((s.gg.on, s.stale_elo()), ("all", False))
        self.assertIn(("lol_get_champion_analysis", "all"), asked)
        self.assertGreater(min(c["play"] for c in s.gg.lanes()["MIDDLE"]), 1000)
        s.cfg.values["elo"] = "gold"                                                       # o seu filtro manda sempre
        self.assertEqual(s.elo(), "gold")
        s.cfg.values["elo"], few[0] = "", False
        old()
        self.assertIsNone(s.run_now("meta"))
        self.assertEqual((s.elo(), s.gg.on), ("", ""))                                     # encheu: volta para o padrão

    def test_rota_dos_inimigos_que_o_cliente_mostra(self):
        """A partir da temporada de 2027 o cliente diz a rota deles nos últimos segundos."""
        s = self.service("rotas", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        self.fake.locked, good, says = 103, self.fake._session, {}
        them = (238, 64, 51, 516, 111)

        def session():
            x = good()
            return dict(x, timer=dict(x["timer"], phase=says.get("phase", "BAN_PICK")), theirTeam=[{"cellId": 5 + i, "championId": c, "assignedPosition": says.get(c, "")} for i, c in enumerate(them)])
        self.fake._session = session
        s.draft.step()
        d = s.draft.view()["draft"]
        self.assertEqual((d["foe"], d["seats"]["told"], d["seats"]["theirs"]["MIDDLE"]), (238, False, 238))
        s.seats.swap("theirs", "MIDDLE", "TOP")                                            # troca feita no palpite
        s.draft.step()
        self.assertEqual(s.draft.now["foe"], 516)
        said = {238: "bottom", 64: "jungle", 51: "middle", 516: "top", 111: "utility"}     # escolha flexível: o Zed desceu, e a atiradora foi para o meio
        says.update(said)
        s.draft.step()
        self.assertEqual((s.draft.now["foe"], s.seats.said), (516, {}))                    # o cliente ainda não mostra na tela, então o app também não usa
        says["phase"] = "FINALIZATION"
        s.draft.step()
        d = s.draft.view()["draft"]
        self.assertEqual((d["foe"], d["seats"]["told"], d["seats"]["touched"], d["seats"]["maybe"]), (51, True, False, []))
        self.assertEqual({c: r.lower() for r, c in d["seats"]["theirs"].items()}, said)
        self.assertEqual((s.draft._want[2], s.draft.sent["key"], s.draft.sent["errors"]), (51, s.draft._want, []))     # a build foi refeita contra a rival de verdade
        self.assertEqual(s.foes.lanes(them)[51], "MIDDLE")                                 # e a partida segue com ela
        s.seats.swap("theirs", "MIDDLE", "BOTTOM")                                         # depois de mostrar, a sua troca volta a mandar
        s.draft.step()
        self.assertEqual(s.draft.now["foe"], 238)
        s.seats.auto()                                                                     # voltar ao automático é voltar ao que o cliente disse
        s.draft.step()
        self.assertEqual(s.draft.now["foe"], 51)
        self.fake.stage = "Lobby"
        s.draft.step()
        self.assertEqual(s.seats.said, {})

    # --- escolher a build e trocar feitiços -----------------------------------------
    def test_escolher_uma_opcao_e_misturar(self):
        s = self.service("escolha")
        s.st.refresh()
        v = s.builds.view(103, "MIDDLE", 238, [238, 64])
        alt = next(o for o in v["options"] if o["id"] == "vence")
        out = s.draft.send(103, "MIDDLE", 238, "vence", ["itens", "runas"], by_hand=True)
        page = self.fake.pages[-1]
        self.assertEqual((out["option"]["id"], page["selectedPerkIds"]), ("vence", alt["page"][0][1:] + alt["page"][1][1:] + alt["shards"]))
        path = self.fake.sets["itemSets"][-1]["blocks"]
        self.assertEqual([int(i["id"]) for i in path[1]["items"]], alt["items"])
        s.draft.send(103, "MIDDLE", 238, "popular", ["runas"], by_hand=True)                # só as runas de outra: os itens ficam
        self.assertEqual({k: x["id"] for k, x in s.draft.view()["sent"]["inside"].items()}, {"itens": "vence", "runas": "popular"})
        self.assertEqual(self.fake.sets["itemSets"][-1]["blocks"], path)
        with self.assertRaises(client.ClientError):
            s.draft.send(103, "MIDDLE", 238, "naoexiste", by_hand=True)

    def test_escolha_na_mao_vence_o_envio_sozinho(self):
        s = self.service("mao", auto_build=True, auto_pick="popular")
        s.run_now("sync")
        self.fake.locked = 103
        s.draft.step()
        self.assertEqual(s.draft.sent["option"]["id"], "popular")
        s.draft.send(103, "MIDDLE", 238, "vence", None, [238], by_hand=True)
        n = len(self.paths)
        good = self.fake._session
        self.fake._session = lambda: dict(good(), theirTeam=[{"cellId": 5 + i, "championId": c, "assignedPosition": ""} for i, c in enumerate((134, 64, 51, 0, 0))])      # o rival mudou
        s.draft.step()
        self.assertEqual((s.draft.view()["draft"]["foe"], s.draft.sent["option"]["id"]), (134, "vence"))
        self.assertFalse([p for m, p in self.paths[n:] if m != "GET"])

    def test_partida_nova_comeca_do_zero(self):
        s = self.service("denovo", auto_build=True, auto_pick="popular")
        s.run_now("sync")
        self.fake.locked = 103
        s.draft.step()
        s.draft.send(103, "MIDDLE", 238, "vence", ["itens"], by_hand=True)
        self.fake.stage = "InProgress"
        s.draft.step()
        self.assertEqual(s.draft.view()["sent"]["inside"]["itens"]["id"], "vence")          # durante a partida ainda mostra o que está no cliente
        self.fake.stage, n = "ChampSelect", len(self.paths)
        s.draft.step()                                                                      # mesmo campeão, mesmo rival: manda de novo, e a padrão
        v = s.draft.view()["sent"]
        self.assertEqual((v["option"]["id"], {x["id"] for x in v["inside"].values()}), ("popular", {"popular"}))
        self.assertTrue([p for m, p in self.paths[n:] if m != "GET"])

    def test_sob_medida_acompanha_os_inimigos(self):
        s = self.service("segue", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        self.fake.locked, good = 103, self.fake._session
        foes = lambda *l: setattr(self.fake, "_session", lambda: dict(good(), theirTeam=[{"cellId": 5 + i, "championId": c, "assignedPosition": ""} for i, c in enumerate(l)]))
        foes(238, 0, 0, 0, 0)
        s.draft.step()
        first = s.draft.used["option"]
        self.assertEqual((s.draft.sent["option"]["id"], first["against"]), ("medida", [238]))
        foes(238, 32, 16, 54, 89)
        s.draft.step()
        self.assertEqual(set(s.draft.used["option"]["against"]), {238, 32, 16, 54, 89})
        self.assertNotEqual(first["full"], s.draft.used["option"]["full"])
        n = len([1 for m, _ in self.paths if m != "GET"])
        s.draft._tried = s.draft._want = None
        s.draft.sent["key"] = None                                                          # mesma mesa, mesma build: não reescreve nada
        s.draft.step()
        self.assertEqual(len([1 for m, _ in self.paths if m != "GET"]), n)

    def test_inimigo_novo_so_reescreve_o_que_mudou(self):
        """Você mexeu na página de runas depois do envio: se só os itens mudam, ela fica do jeito que você deixou."""
        s = self.service("parcial", auto_build=True, auto_pick="medida")
        s.run_now("sync")
        self.fake.locked, good = 103, self.fake._session
        foes = lambda *l: setattr(self.fake, "_session", lambda: dict(good(), theirTeam=[{"cellId": 5 + i, "championId": c, "assignedPosition": ""} for i, c in enumerate(l)]))
        foes(238, 0, 0, 0, 0)
        s.draft.step()
        first = s.draft.used["option"]
        mine = self.fake.pages[-1]
        mine["selectedPerkIds"] = list(reversed(mine["selectedPerkIds"]))
        sets = json.dumps(self.fake.sets)
        with mock.patch.object(s.tailor, "build", lambda *a, **k: dict(first, full=first["full"][::-1])):
            foes(238, 32, 16, 54, 89)
            s.draft.step()
        self.assertIs(self.fake.pages[-1], mine)
        self.assertNotEqual(json.dumps(self.fake.sets), sets)
        v = s.draft.view()["sent"]
        self.assertEqual((v["runas"], v["itens"], v["errors"]), (True, True, []))

    def test_trocar_d_e_f(self):
        s = self.service("swap")
        self.assertEqual(self.fake.spells, [12, 4])
        self.assertEqual((s.draft.swap(), self.fake.spells), ({"spells": [4, 12]}, [4, 12]))
        self.assertEqual(self.paths[-1], ("PATCH", "/lol-champ-select/v1/session/my-selection"))
        self.assertEqual(s.db.get("flash_key"), "D")
        good = self.fake.get
        self.fake.get = lambda p: (_ for _ in ()).throw(client.ClientError("not-found")) if "champ-select" in p else good(p)
        with self.assertRaises(client.ClientError):                                         # fora da seleção não tem o que trocar
            s.draft.swap()

    def test_feiticos_da_build_deixam_o_flash_na_tecla_dele(self):
        s = self.service("flash")
        for have, want, end in (([12, 4], [4, 14], [14, 4]), ([4, 12], [4, 14], [4, 14]), ([14, 4], [4, 14], [14, 4]), ([12, 14], [4, 14], [4, 14]), ([4, 11], [6, 11], [6, 11]), ([11, 4], [6, 11], [11, 6])):
            self.fake.spells = list(have)
            s.draft.wear(want)
            self.assertEqual(self.fake.spells, end, (have, want))
        s.db.set("flash_key", "D")
        self.fake.spells = [6, 12]                                                           # sem Flash agora: vale a tecla da última vez
        s.draft.wear([4, 14])
        self.assertEqual(self.fake.spells, [4, 14])
        s.db.set("flash_key", "F")
        self.fake.spells = [6, 12]
        s.draft.wear([4, 14])
        self.assertEqual(self.fake.spells, [14, 4])

    def test_feiticos_so_vao_se_voce_deixar(self):
        s = self.service("feit", auto_pick="popular")
        s.st.refresh()
        s.draft.send(103, "MIDDLE", 238)
        self.assertEqual(self.fake.spells, [12, 4])
        s.cfg.values["send_spells"] = True
        out = s.draft.send(103, "MIDDLE", 238)
        self.assertEqual((out["feiticos"], self.fake.spells), (True, [14, 4]))

    # --- raio-x -------------------------------------------------------------------
    def test_raio_x(self):
        s = self.service("raiox")
        s.run_now("sync")
        g = demo.live_packet(60)
        s.scout.feed(g, live.sample(g))
        for _ in range(100):
            if s.scout.state != "lendo":
                break
            time.sleep(.05)
        v = s.scout.view()
        self.assertEqual((v["state"], len(v["list"])), ("pronto", 10))
        self.assertTrue(all(p["n"] == 20 and p["rank"] for p in v["list"] if p["name"] and not p["me"]))
        hidden = [p for p in v["list"] if not p["name"]]
        self.assertEqual([(p["champ"], p["n"], p["tags"]) for p in hidden], [(16, 0, [])])
        self.assertFalse([p for _, p in self.paths if "x-1-16" in p])                      # quem escondeu o nome nem é consultado
        n = len(self.paths)
        s.scout.feed(g, live.sample(g))
        time.sleep(.2)
        self.assertEqual(len(self.paths), n)                                               # uma vez por partida
        off = self.service("raiox2", scout=False)
        off.scout.feed(g, live.sample(g))
        self.assertIsNone(off.scout.state)

    def test_envio_desligado(self):
        s = self.service("desligado", auto_build=False)
        s.st.refresh()
        self.fake.locked = 103
        s.draft.step()
        self.assertIsNone(s.draft.sent)
        self.assertEqual({m for m, _ in self.paths}, {"GET"})


class Selecao(unittest.TestCase):
    def test_trava_so_conta_quando_completa(self):
        c = demo.FakeClient()
        c.locked = 103
        s = c.session()
        self.assertEqual(draft.read(s)["locked"], 103)
        s["actions"][2][2]["completed"] = False
        self.assertEqual((draft.read(s)["locked"], draft.read(s)["hover"]), (0, 103))
        s["localPlayerCellId"] = 9
        self.assertIsNone(draft.read(s))


class Paineis(unittest.TestCase):
    def setUp(self):
        self.st = fresh("hud")[1]
        self.cfg = Config(demo=True)

    def pack(self, t, cs, mine=(3157,), foe=(3089, 3020), pos="MIDDLE"):
        it = lambda ids: [{"itemID": i, "count": 1, "price": 1} for i in ids]
        me = {"team": "ORDER", "position": pos, "items": it(mine)}
        return {"allPlayers": [me, {"team": "ORDER", "position": "TOP", "items": it((2003, 3340))}, {"team": "CHAOS", "position": "MIDDLE", "items": it(foe)}]}, \
               {"me": me, "s": {"t": t, "cs": cs}}

    def test_ouro_em_itens(self):
        h = hud.Hud(self.st, self.cfg, lambda r: ("", []))
        h.feed(*self.pack(600, 60))
        self.assertEqual(h.view()["gold"], {"team": 3250 - 4700, "ours": 3250, "theirs": 4700, "lane": -1450, "foe": None})   # poção e sentinela não contam

    def test_farm_entre_os_degraus_de_dez(self):
        h = hud.Hud(self.st, self.cfg, lambda r: ("seus rivais", [7 * m for m in range(31)]))
        h.feed(*self.pack(600, 60))
        f = h.view()["farm"]
        self.assertEqual((f["cs"], f["exact"], f["goal"], f["diff"], f["source"]), (60, True, 70, -10, "seus rivais"))
        h.feed(*self.pack(660, 60))
        f = h.view()["farm"]
        self.assertEqual((f["cs"], f["exact"], f["diff"]), (66, False, -11))
        h.feed(*self.pack(900, 60))
        self.assertEqual(h.view()["farm"]["cs"], 69)                # nunca passa do próximo degrau
        self.cfg.values["farm_goal"] = 5
        h.feed(*self.pack(910, 70))
        self.assertEqual((h.view()["farm"]["cs"], h.view()["farm"]["source"]), (70, "sua meta"))

    def test_regua_do_farm_e_a_mais_exigente(self):
        eng = stats.Engine(None, self.st, self.cfg, None)
        rep = lambda me, foe: [{"series": [{"t": m * 60, "cs": me * m, "ocs": foe * m} for m in range(31)]}] * 3
        self.assertEqual((eng.farm_curve(rep(7, 6))[0], eng.farm_curve(rep(7, 6))[1][10]), ("seu ritmo normal", 70))
        self.assertEqual(eng.farm_curve(rep(5, 6))[0], "seus rivais")
        self.assertEqual(eng.farm_curve([])[1], [])

    def test_suporte_nao_tem_farm_e_partida_nova_zera(self):
        h = hud.Hud(self.st, self.cfg, lambda r: ("", []))
        h.feed(*self.pack(600, 10, pos="UTILITY"))
        self.assertIsNone(h.view()["farm"])
        h = hud.Hud(self.st, self.cfg, lambda r: ("", []))
        h.feed(*self.pack(1500, 200))
        h.feed(*self.pack(20, 0))
        self.assertEqual(h.view()["farm"]["cs"], 0)


class PaineisNovos(unittest.TestCase):
    def setUp(self):
        self.st = fresh("hud2")[1]
        self.h = hud.Hud(self.st, Config(demo=True), lambda r: ("", []))
        self.h.build = {"cores": [{"items": [6655, 3157, 3089]}, {"items": [3118, 4645, 3089]}], "fourth": [{"id": 3135}, {"id": 3102}],
                        "order": list("QEWQQRQEQEREEWW"), "skills": [{"id": ["Q", "E", "W"]}]}

    def ap(self, level, **lv):
        return {"level": level, "abilities": {k: {"abilityLevel": lv.get(k, 0)} for k in "QWER"}}

    def test_ordem_de_habilidade(self):
        go = lambda *a, **k: (lambda x: (x["key"], x["free"]))(self.h.skill(self.ap(*a, **k)))
        self.assertEqual(go(1), ("Q", True))
        self.assertEqual(go(3, Q=1, E=1, W=1), ("Q", False))
        self.assertEqual(go(6, Q=3, E=1, W=1), ("R", True))
        self.assertEqual(go(4, Q=1, E=1, W=1), ("Q", True))
        self.assertEqual(go(3, Q=2), ("E", True))                      # saiu da ordem: aponta o que ficou faltando
        self.assertEqual(go(16, Q=5, E=5, W=3, R=2), ("R", True))
        self.assertIsNone(self.h.skill(self.ap(18, Q=5, E=5, W=5, R=3)))
        self.h.build = None
        self.assertIsNone(self.h.skill(self.ap(1)))

    def test_habilidade_que_vai_ate_o_seis(self):
        """Yuumi leva o Q até o 6. Jayce e Udyr levam as básicas, e não têm ultimate de três pontos. Ordens reais do OP.GG."""
        go = lambda *a, **k: self.h.skill(self.ap(*a, **k))
        self.h.build = dict(self.h.build, order=list("QEQEQRQEQERQEWW"))
        self.assertEqual(go(12, Q=5, E=4, R=2)["key"], "Q")
        self.assertEqual(go(13, Q=6, E=4, R=2)["key"], "E")
        self.assertEqual(go(16, Q=6, E=5, W=2, R=2)["key"], "R")
        self.h.build = dict(self.h.build, order=list("QWEQQWQWQWQWWEE"))
        self.assertEqual(go(11, Q=5, W=4, E=1)["key"], "Q")
        self.assertEqual(go(13, Q=6, W=5, E=1)["key"], "W")
        self.assertEqual([go(n, Q=6, W=6, E=n - 13)["key"] for n in (16, 17, 18)], ["E"] * 3)
        self.assertIsNone(go(18, Q=6, W=6, E=6))
        self.h.build = dict(self.h.build, order=list("RWERRWRWRWRWWEE"))                 # Udyr de Fênix: a R dele é uma habilidade como as outras
        self.assertEqual(go(11, R=5, W=4, E=1)["key"], "R")
        self.assertEqual(go(16, R=6, W=6, E=3)["key"], "E")

    def test_ultimate_que_ja_vem_com_ponto(self):
        self.st.champs[43] = dict(self.st.champs[43], id="Karma")
        x = self.h.skill(self.ap(2, R=1, Q=1), 43)
        self.assertEqual((x["key"], x["free"]), ("E", True))

    def test_proximo_item(self):
        have = lambda *ids: [{"itemID": i, "count": 1} for i in ids]
        x = self.h.next_item(have(3802), 500)                          # peça do Luden na mochila desconta
        self.assertEqual((x["list"], x["done"]), ([{"id": 6655, "name": "Companheiro de Luden", "cost": 2900, "miss": 2900 - 1200 - 500}], 0))
        self.assertEqual(self.h.next_item(have(3118, 4645), 9000)["list"][0]["miss"], 0)
        self.assertEqual(self.h.next_item(have(3118), 0)["list"][0]["id"], 4645)       # segue o caminho que ele começou, não o primeiro da lista
        self.assertEqual([i["id"] for i in self.h.next_item(have(6655, 3157, 3089), 0)["list"]], [3135, 3102])
        self.st.items[3042] = {"name": "Muramana", "specialRecipe": 6655}
        self.assertEqual(self.h.next_item(have(3042), 0)["list"][0]["id"], 3157)       # item que evoluiu conta como o original

    def test_proximo_item_sem_dois_da_mesma_familia(self):
        """Você saiu da build e fez o Criptoflora: o Cajado do Vazio, que é da mesma família, não pode aparecer como o próximo."""
        have = lambda *ids: [{"itemID": i, "count": 1} for i in ids]
        self.assertTrue(self.st.clash(3135, [3137]))
        with mock.patch.object(self.st, "legendary", {*self.st.legendary, 3137}):
            self.assertEqual([i["id"] for i in self.h.next_item(have(6655, 3157, 3089, 3137), 0)["list"]], [3102])
            self.h.build = {"cores": [{"items": [3135, 3157, 3089]}], "fourth": []}
            x = self.h.next_item(have(3137), 0)
            self.assertEqual((x["list"][0]["id"], x["done"], x["of"]), (3157, 1, 3))         # vale por ele, e a build anda
        self.h.build = {"cores": [{"items": [3135, 3157, 3089]}], "fourth": []}
        self.assertEqual(self.h.next_item(have(4630), 0)["list"][0]["id"], 3135)                 # a peça não conta: é dela que o item sai

    def objs(self, t, **kw):
        g = demo.live_packet(t)
        g["events"]["Events"] += kw.get("more", [])
        return self.h.objectives(g, t, kw.get("side", "ORDER"))

    def test_relogio_de_objetivos(self):
        at = lambda o: {x["key"]: x["at"] for x in o["next"]}
        self.assertEqual(at(self.objs(100)), {"dragao": 300, "larvas": 480, "arauto": 900})
        self.assertEqual(at(self.objs(450))["dragao"], 712)                             # caiu aos 6:52, volta cinco minutos depois
        self.assertNotIn("larvas", at(self.objs(600)))
        self.assertNotIn("arauto", at(self.objs(1000)))
        self.assertEqual(self.objs(1000)["drakes"], [1, 1])
        self.assertEqual(self.objs(1000, side="CHAOS")["drakes"], [1, 1])
        four = [{"EventID": 50 + i, "EventName": "DragonKill", "EventTime": 1500 + i, "KillerName": "Demo", "DragonType": "Air"} for i in range(3)]
        o = next(x for x in self.objs(1600, more=four)["next"] if x["key"] == "anciao")
        self.assertEqual((o["name"], o["at"], o["wait"]), ("Dragão Ancião", 1502 + 360, 360))

    def test_quem_ainda_tem_o_barao(self):
        b = self.objs(1300)["buff"]
        self.assertEqual((b["name"], b["ours"], b["until"], b["holders"]), ("Barão", False, 1470, 5))
        self.assertEqual(self.objs(1330)["buff"]["holders"], 4)                         # um caiu e perdeu o bônus
        self.assertIsNone(self.objs(1471)["buff"])
        self.assertTrue(self.objs(1330, side="CHAOS")["buff"]["ours"])

    def test_inibidor_e_torre_do_nexus(self):
        o = self.objs(1400, more=[{"EventID": 70, "EventName": "TurretKilled", "EventTime": 1390, "TurretKilled": "Turret_TChaos_L1_P5_123"}])
        self.assertEqual([(x["name"], x["at"], x["ours"]) for x in o["down"]], [("Seu inibidor", 1645, True), ("Torre do nexus deles", 1570, False)])
        back = [{"EventID": 71, "EventName": "InhibRespawned", "EventTime": 1395, "InhibRespawned": "Inhib_TOrder_L0_P1_2971077479"}]
        self.assertEqual(self.objs(1400, more=back)["down"], [])

    def test_leitura_inteira_e_partida_rapida(self):
        g = demo.live_packet(1330)
        self.h.feed(g, live.sample(g))
        v = self.h.view()
        self.assertEqual([r["role"] for r in v["rows"]], list(extract.ROLES))
        self.assertEqual(sum(r["d"] for r in v["rows"]), v["gold"]["team"])
        self.assertTrue(v["skill"] and v["item"] and v["objs"])
        g["gameData"]["gameMode"] = "SWIFTPLAY"
        self.h.feed(g, live.sample(g))
        v = self.h.view()
        self.assertTrue(v["rows"])
        self.assertEqual([x["key"] for x in v["objs"]["next"]], ["anciao", "barao"])       # os horários lá são outros, e não há Arauto nem Vastilarvas
        g = demo.live_packet(1330, True)
        self.h.feed(g, live.sample(g))
        self.assertEqual((self.h.view()["rows"], self.h.view()["farm"], self.h.view()["rift"]), ([], None, False))


class PaineisNaTela(unittest.TestCase):
    """O que decide se os painéis aparecem: a janela da frente e o Tab. Não abre janela nenhuma."""
    def setUp(self):
        try:
            from fita import overlay
        except ImportError:
            self.skipTest("sem tkinter")
        self.mod, self.front, self.keys = overlay, (7, 111, overlay.GAME), set()

        class User32:
            def GetForegroundWindow(_):
                return self.front[0]

            def GetWindowThreadProcessId(_, hwnd, out):
                out._obj.value = self.front[1]

            def GetWindowTextW(_, hwnd, buf, size):
                buf.value = self.front[2]

            def GetAsyncKeyState(_, key):
                return -32768 if key in self.keys else 0
        for name, value in (("WIN", True), ("user32", User32())):
            patch = mock.patch.object(overlay, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        self.o, self.held = overlay.Overlay.__new__(overlay.Overlay), mock.Mock(grab=None)
        self.o.ahead, self.o.data, self.o.panels, self.o.ring = "", {}, {"farm": self.held}, mock.Mock(grab=None)

    def test_clicar_num_painel_nao_conta_como_sair_do_jogo(self):
        self.assertEqual(self.o.front(), self.mod.GAME)
        self.front = (9, os.getpid(), "")                          # o clique caiu num painel nosso
        self.assertEqual(self.o.front(), self.mod.GAME)
        self.front = (None, 0, "")                                 # no meio da troca de janela
        self.assertEqual(self.o.front(), self.mod.GAME)
        self.front, self.held.grab = (12, 222, "Discord"), (5, 5)   # e nada some enquanto você está arrastando
        self.assertEqual(self.o.front(), self.mod.GAME)
        self.held.grab = None
        self.assertEqual(self.o.front(), "Discord")

    def menu(self, spot=None):
        """O menu dos painéis num monitor de 1920x1080, sem abrir janela."""
        M, self.sent, self.opts = self.mod.Menu, [], {"farm": "auto", "foes": "nao"}
        o = self.o
        o.k, o.loose, o.mine, o.data = 1, True, {}, {"opts": self.opts, "usual": {}}
        o.send = lambda path, b: self.sent.append(b)
        m = M.__new__(M)
        m.app, m.name, m.w, m.h, m.default = o, "menu", M.SHUT, M.HEAD, lambda w, h: (int((w - M.SHUT) / 2), 12)
        m.win, m.cv, m.panes = mock.Mock(winfo_screenwidth=lambda: 1920, winfo_screenheight=lambda: 1080, winfo_x=lambda: m.pos[0], winfo_y=lambda: m.pos[1]), mock.Mock(), []
        m.grab, m.moved, m.pos, m.settled, m.shown, m.spot, m.open, m.up = None, False, None, 0, True, None, False, False
        m.settle(spot)
        return m

    def click(self, m, x, y, dx=0, dy=0):
        at = lambda a, b: mock.Mock(x=a, y=b)
        m.press(at(x, y))
        if dx or dy:
            m.drag(at(x + dx, y + dy))                              # o mouse anda, e a janela vai atrás dele
            m.drag(at(x, y))
        m.drop(at(x, y))

    def test_menu_abre_fecha_e_liga_paineis(self):
        m = self.menu()
        self.assertEqual((m.pos, m.w, m.h), ([901, 12], 118, 30))        # fechado, é só um botão no alto da tela
        self.click(m, 60, 15)
        self.assertEqual((self.sent[-1], self.o.unfolded()), ({"menu": True}, True))
        m.open = True
        m.settle(None)
        self.assertEqual((m.pos, m.w, m.h), ([804, 12], 312, 384))       # aberto, cresce em volta do botão
        self.click(m, 30, 30 + 20)
        self.assertEqual(self.sent[-1], {"show": {"brief": False}})
        self.click(m, 30, 30 + 8 + 180 + 12)                             # os feitiços deles estavam desligados
        self.assertEqual(self.sent[-1], {"show": {"foes": True}})
        self.click(m, 60, 15)
        self.assertEqual(self.sent[-1], {"menu": False})

    def test_menu_sai_do_lugar_e_nunca_some_da_tela(self):
        m = self.menu()
        self.click(m, 60, 15, 2, 1)                                      # tremer no clique não é arrastar
        self.assertEqual(self.sent, [{"menu": True}])
        m.open = True
        m.settle(None)
        self.click(m, 60, 15, -300, 400)
        self.assertEqual(self.sent[-1], {"pos": {"menu": [601, 412]}})   # guarda o lugar do botão, não o da lista
        self.assertEqual(m.pos, [504, 412])
        for spot, pos, up in (([900, 1040], [803, 686], True), ([1890, 500], [1608, 500], False), ([0, 0], [0, 0], False)):
            m.settled = 0
            m.settle(spot)
            self.assertEqual((m.pos, m.up), (pos, up))                   # no pé da tela abre para cima, na beirada chega para dentro
        self.click(m, 60, 384 - 15)                                      # e o cabeçalho segue onde o botão estava
        m.settled = 0
        m.settle([900, 1040])
        self.click(m, 30, 20)
        self.assertEqual(self.sent[-1], {"show": {"brief": False}})
        self.click(m, 60, 384 - 15)
        self.assertEqual(self.sent[-1], {"menu": False})
        m.settled = 0
        m.settle([2500, 300])                                            # segundo monitor: fica onde você pôs
        self.assertEqual(m.pos, [2403, 300])

    def test_alt_tab_nao_abre_o_menu_de_arrumar(self):
        self.assertFalse(self.o.held(9))
        self.keys = {9}
        self.assertTrue(self.o.held(9) and not self.o.held(18))
        self.keys = {9, 18}
        self.assertFalse(self.o.held(9) and not self.o.held(18))


class Atualizacao(unittest.TestCase):
    def test_traz_dados_da_versao_antiga(self):
        base = Path(tempfile.mkdtemp(dir=TMP))
        old, new = base / "fita-lol-v2" / "fita-lol" / "data", base / "casa"
        old.mkdir(parents=True)
        new.mkdir()
        db = DB(old / "fita.db")
        db.set("x", 1)                                   # ainda aberto, como se a versão velha estivesse rodando
        (old / "config.json").write_text('{"my_matches": 12}')
        self.addCleanup(setattr, config, "ROOT", config.ROOT)
        config.ROOT = base / "fita-lol-v3" / "fita-lol"
        self.assertEqual(config.adopt_old(new), old)
        self.assertEqual(DB(new / "fita.db").get("x"), 1)
        self.assertTrue((new / "config.json").exists())
        self.assertIsNone(config.adopt_old(new))         # só na primeira vez

    def test_versao_nova_assume_a_porta(self):
        run = lambda: subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--demo", "--no-browser", "--port", "8571"],
                                       env=dict(os.environ, PYTHONUNBUFFERED="1", FITA_DATA=str(Path(TMP) / "porta")), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        a = run()
        self.addCleanup(a.kill)
        for line in a.stdout:
            if "rodando" in line:
                break
        b = run()
        self.addCleanup(b.kill)
        for line in b.stdout:
            if "rodando" in line:
                break
        self.assertIn(":8571", line)
        self.assertEqual(a.wait(10), 0)


class Janela(unittest.TestCase):
    """Um 'motor' de mentira no lugar do Edge: um script que fica vivo até a gente matar."""
    def setUp(self):
        self.addCleanup(os.environ.pop, "FITA_ENGINE", None)

    def fake(self, body):
        f = Path(TMP) / f"motor{time.time_ns()}"
        f.write_text(f"#!{sys.executable}\n{body}")
        f.chmod(0o755)
        os.environ["FITA_ENGINE"] = str(f)
        return window.Window("http://127.0.0.1:1")

    @unittest.skipIf(sys.platform == "win32", "script com shebang")
    def test_abre_em_modo_aplicativo_e_percebe_que_fechou(self):
        out = Path(TMP) / "args.txt"
        w = self.fake(f"import sys,time; open({str(out)!r},'w').write('\\n'.join(sys.argv[1:])); time.sleep(30)")
        self.assertTrue(w.open())
        self.addCleanup(w.proc.kill)
        time.sleep(1)
        args = out.read_text().splitlines()
        self.assertIn("--app=http://127.0.0.1:1", args)
        self.assertTrue(any(a.startswith("--user-data-dir=" + str(config.DATA)) for a in args))
        self.assertFalse(w.closed())
        w.proc.kill()
        w.proc.wait()
        self.assertFalse(w.closed())                 # recém-aberta: pode ser só o motor passando o bastão
        w.born -= 60
        w.seen -= 60
        self.assertTrue(w.closed())

    def test_recarregar_a_pagina_nao_fecha_o_app(self):
        w = window.Window("x")
        w.bye = time.time() - 20
        w.seen = time.time()
        self.assertFalse(w.closed())
        w.seen = w.bye - 1
        self.assertTrue(w.closed())

    def test_no_meio_da_partida_espera_gravar(self):
        w = window.Window("x")
        w.closed = lambda: True
        playing, quits = [True], []
        stop = threading.Event()
        t = threading.Thread(target=w.watch, args=(stop, lambda: playing[0], lambda: quits.append(1)), daemon=True)
        t.start()
        time.sleep(2.4)
        self.assertEqual(quits, [])
        playing[0] = False
        t.join(4)
        self.assertEqual(quits, [1])

    def test_sem_motor_avisa_quem_chamou(self):
        os.environ["FITA_ENGINE"] = "/nao/existe"
        self.assertFalse(window.Window("x").open())


class PaineisDePe(unittest.TestCase):
    """O processo dos painéis cai de vez em quando, e o app fica dias aberto."""
    def lives(self, spans):
        """Quantas vezes ele foi aberto, se cada um durou o que está em `spans`, em segundos."""
        import app
        o, opened, now, left = app.Overlay(), [], [1000.], list(spans)
        o.ok = True

        def wait(_):
            now[0] += left.pop(0) if left else 0
            return not left
        with mock.patch.object(app.subprocess, "Popen", lambda *a, **k: opened.append(1) or mock.Mock(poll=lambda: 1)), mock.patch.object(app.time, "monotonic", lambda: now[0]):
            o.start("http://127.0.0.1:1")
            o.watch(mock.Mock(wait=wait))
        return len(opened)

    def test_reabre_mas_nao_insiste(self):
        self.assertEqual(self.lives([5] * 12), 4)                       # cai toda vez que abre: três tentativas e chega
        self.assertEqual(self.lives([3600] * 12), 12)                   # uma queda por hora não é defeito: volta sempre
        self.assertEqual(self.lives([5, 5, 3600, 5, 5, 5, 5, 5]), 6)    # e quem ficou de pé ganha as três de volta


class Executavel(unittest.TestCase):
    """No executável não existe pythonw nem script solto: o app chama a si mesmo."""
    def test_paineis_e_atalho_usam_o_exe(self):
        import app
        exe = Path(TMP) / "Nome Banido" / "NomeBanido.exe"
        with mock.patch.object(window, "EXE", exe), mock.patch.object(app.subprocess, "Popen") as go:
            app.Overlay().start("http://127.0.0.1:1")
        self.assertEqual(go.call_args[0][0], [str(exe), "--overlay", "http://127.0.0.1:1"])
        done = mock.Mock(returncode=0)
        with mock.patch.object(window, "EXE", exe), mock.patch.object(window.sys, "platform", "win32"), mock.patch.object(window.subprocess, "run", return_value=done) as go:
            window.make_shortcut()
        env = go.call_args[1]["env"]
        self.assertEqual((env["FITA_EXE"], env["FITA_ARGS"], env["FITA_DIR"]), (str(exe), "", str(exe.parent)))
        script = go.call_args[0][0][-1]
        self.assertIn("'Desktop', 'Programs'", script)                                      # no menu Iniciar, a busca do Windows acha ele pelo nome
        self.assertIn(r"+ '\Nome Banido.lnk'", script)
        with mock.patch.object(window.sys, "platform", "win32"), mock.patch.object(window.subprocess, "run", return_value=done) as go:
            window.make_shortcut()
        self.assertIn("NomeBanido.pyw", go.call_args[1]["env"]["FITA_ARGS"])

    def test_instalador_fecha_a_copia_aberta(self):
        a = subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--demo", "--no-browser", "--port", "8581"],
                             env=dict(os.environ, PYTHONUNBUFFERED="1", FITA_DATA=str(Path(TMP) / "fecha")), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(a.kill)
        for line in a.stdout:
            if "rodando" in line:
                break
        q = subprocess.run([sys.executable, str(ROOT / "app.py"), "--quit", "--port", "8581"], timeout=30)
        self.assertEqual((q.returncode, a.wait(10)), (0, 0))
        t = time.time()
        subprocess.run([sys.executable, str(ROOT / "app.py"), "--quit", "--port", "8581"], timeout=30, check=True)      # ninguém aberto: não fica esperando
        self.assertLess(time.time() - t, 6)


class Rotas(unittest.TestCase):
    def test_deduz_a_rota(self):
        for i in range(60):
            m, tl = demo.simulate(f"BR1_{i + 40}", int(time.time() * 1000))
            got = client.guess_roles(*demo.to_client(m, tl))
            self.assertEqual(got, {p["participantId"]: p["teamPosition"] for p in m["info"]["participants"]})

    def test_sem_golpear_e_com_dois(self):
        m, tl = demo.simulate("BR1_7", int(time.time() * 1000))
        g, t = demo.to_client(m, tl)
        for spells in ({}, {1: 11, 2: 11}):
            for p in g["participants"]:
                p["spell2Id"] = spells.get(p["participantId"], 14)
            self.assertEqual(sorted(list(client.guess_roles(g, t).values())[:5]), sorted(extract.ROLES))

    def test_traducao(self):
        m, tl = demo.simulate("BR1_9", int(time.time() * 1000))
        back, _ = client.convert(*demo.to_client(m, tl))
        a, b = m["info"]["participants"][3], back["info"]["participants"][3]
        for k in ("kills", "championId", "teamPosition", "item0", "summoner1Id", "damageDealtToBuildings", "damageDealtToEpicMonsters", "win", "puuid"):
            self.assertEqual(a[k], b[k], k)
        self.assertEqual([x["perk"] for x in b["perks"]["styles"][0]["selections"]], [x["perk"] for x in a["perks"]["styles"][0]["selections"]])
        self.assertEqual(extract.duration_s(back["info"]), extract.duration_s(m["info"]))


# respostas copiadas do servidor real do OP.GG em 21/12/2026, encurtadas
REAL_LANES = """class LolListLaneMetaChampions: data
class Data: positions
class Positions: mid
class Mid: champion,is_rip,play,win,win_rate,pick_rate,role_rate,ban_rate,kda,tier,rank

LolListLaneMetaChampions(Data(Positions([Mid("Ahri",false,232093,119108,0.51,0.11,0.96,0.04,2.57,0,1),Mid("Twisted Fate",false,133296,67795,0.51,0.06,0.89,0.03,2.53,1,6),Mid("Kai'Sa",true,10,5,0,0.06,0.89,0.03,2.53,1,7)])))"""
REAL_AHRI = """class LolGetChampionAnalysis: data
class Data: summary,damage_type,strong_counters,weak_counters,core_items,boots,starter_items,fourth_items,fifth_items,summoner_spells,runes,skill_masteries
class Summary: average_stats
class AverageStats: play,win_rate,pick_rate,kda,tier
class StrongCounter: champion_id,champion_name,play,win,my_win_rate
class CoreItems: ids,ids_names,play,win,pick_rate
class Boots: ids,play,win,pick_rate
class FifthItem: ids,play,win
class Runes: primary_page_id,primary_rune_ids,secondary_page_id,secondary_rune_ids,stat_mod_ids,play,win,pick_rate

LolGetChampionAnalysis(Data(Summary(AverageStats(242659,0.51,0.11,2.56,1)),"AP",[StrongCounter(14,"Sion",347,209,0.6)],[StrongCounter(55,"Katarina",3269,1580,0.48)],CoreItems([3118,4645,3157],["Malignance","Shadowflame","Zhonya's Hourglass"],7378,3851,0.12),Boots([3020],65114,33738,0.58),Boots([1056,2003,2003],2051,1012,0.98),[Boots([3089],18020,10428,0.32),Boots([3157],13618,8130,0.25)],[FifthItem([3089],3095,1947)],Boots([4,14],2038,1057,0.67),Runes(8100,[8112,8139,8140,8106],8200,[8210,8226],[5005,5008,5001],64371,32652,0.49),Boots(["Q","W","E"],2396,1408,0.93)))"""


class OpGG(unittest.TestCase):
    def test_le_formato_real(self):
        mid = opgg.parse(REAL_LANES)["data"]["positions"]["mid"]
        self.assertEqual((mid[0]["champion"], mid[0]["play"], mid[0]["is_rip"], mid[1]["champion"], mid[2]["champion"], mid[2]["is_rip"]),
                         ("Ahri", 232093, False, "Twisted Fate", "Kai'Sa", True))
        d = opgg.parse(REAL_AHRI)["data"]
        self.assertEqual((d["core_items"]["ids"], d["core_items"]["ids_names"][2]), ([3118, 4645, 3157], "Zhonya's Hourglass"))
        self.assertEqual((d["fourth_items"][1]["win"], d["runes"]["secondary_rune_ids"], d["skill_masteries"]["ids"]), (8130, [8210, 8226], ["Q", "W", "E"]))
        for broken in (REAL_AHRI[:-40], REAL_AHRI.replace("Data(Summary", "Data{Summary")):
            with self.assertRaises(opgg.OpggError):
                opgg.parse(broken)

    def test_nomes(self):
        for name, want in {"Kai'Sa": "KAISA", "Dr. Mundo": "DR_MUNDO", "Nunu & Willump": "NUNU_WILLUMP", "K'Sante": "KSANTE", "LeBlanc": "LEBLANC",
                           "Jarvan IV": "JARVAN_IV", "Renata Glasc": "RENATA_GLASC", "Wukong": "WUKONG"}.items():
            self.assertEqual(opgg.slug(name), want)

    def test_campeao_duplicado_de_modo_especial(self):
        self.assertEqual(opgg.Opgg(fresh("dup")[0], lambda: 1, demo.fake_opgg).champions()["Ahri"], 103)

    def test_http_cache_e_queda(self):
        hits, mode = [], ["ok"]

        def fn(h, body):
            hits.append(json.loads(body))
            if mode[0] == "ok":
                return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": '{"data":{"x":1}}'}]}}).encode(), {}
            if mode[0] == "vazio":
                return 200, b'{"jsonrpc":"2.0","id":1,"error":{"code":-32600,"message":"Invalid position or champion specified"}}', {}
            return 503, b"", {}
        s, port = serve(fn)
        self.addCleanup(s.shutdown)
        self.addCleanup(setattr, opgg, "URL", opgg.URL)
        opgg.URL = f"http://127.0.0.1:{port}/mcp"
        g = opgg.Opgg(fresh("http")[0], lambda: 1)
        self.assertEqual(g.matchup("MIDDLE", "Ahri", "Zed"), {"x": 1})
        self.assertEqual(g.matchup("MIDDLE", "Ahri", "Zed"), {"x": 1})
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["params"]["arguments"]["position"], "mid")
        mode[0], g.fresh_after = "fora", time.time() + 1       # venceu e o OP.GG caiu: serve o último bom
        self.assertEqual(g.matchup("MIDDLE", "Ahri", "Zed"), {"x": 1})
        with self.assertRaises(opgg.OpggError):
            g.matchup("MIDDLE", "Ahri", "Yone")
        mode[0] = "vazio"
        self.assertIsNone(g.matchup("MIDDLE", "Ahri", "Garen"))

    def test_taxa_de_escolha_exata(self):
        """O OP.GG arredonda a taxa de escolha para 1%. Os jogos de cada campeão não, e deles sai a casa que falta."""
        games, plays = 3_130_600, (231_943, 217_484, 159_080, 151_000, 112_096, 108_973, 95_400, 61_000, 47_300, 16_535, 16_058)
        lane = opgg.exact([{"champ": n, "play": x, "pick": round(x / games, 2)} for n, x in enumerate(plays)])
        self.assertTrue(all(abs(c["pick"] - c["play"] / games) < .001 for c in lane), lane)
        self.assertGreater(len({c["pick"] for c in lane}), 9)
        odd = [{"champ": 1, "play": 300_000, "pick": .05}, {"champ": 2, "play": 100_000, "pick": .09}]           # não tem total que sirva para os dois: fica o que veio
        self.assertEqual([c["pick"] for c in opgg.exact([dict(c) for c in odd])], [.05, .09])
        self.assertEqual(opgg.exact([]), [])


class Dados(unittest.TestCase):
    def test_itens_ornn_transformacao_e_bota(self):
        g = lambda t, buy=True: {"total": t, "purchasable": buy}
        raw = demo.static()
        raw["item"]["data"].update({
            "3004": {"name": "Manamune", "gold": g(2900), "tags": ["Damage"], "into": ["3042"], "maps": {"11": True}},
            "3042": {"name": "Muramana", "gold": g(2900, False), "tags": ["Damage"], "maps": {"11": True}},
            "3084": {"name": "Heartsteel", "gold": g(3000), "tags": ["Health"], "into": ["7025"], "maps": {"11": True}},
            "7025": {"name": "Ornn", "gold": g(3000), "tags": ["Health"], "requiredAlly": "Ornn", "maps": {"11": True}},
            "3175": {"name": "Bota 3", "gold": g(1600, False), "tags": ["Boots"], "from": ["3020"], "maps": {"11": True}},
            "2422": {"name": "Calçado mágico", "gold": g(300, False), "tags": ["Boots"], "maps": {"11": True}},
            "9999": {"name": "Só ARAM", "gold": g(3000), "tags": [], "maps": {"11": False, "12": True}}})
        st = Static(DB(Path(TMP) / "it.db"), lambda: Static._slim(raw))
        st.refresh()
        self.assertTrue({3004, 3084} <= st.legendary)
        self.assertFalse({3042, 7025, 9999, 3175} & st.legendary)
        self.assertEqual(st.boots[3175], 3020)
        self.assertNotIn(2422, st.boots)

    def test_atributos_saem_do_texto_em_ingles(self):
        """Trechos copiados do item.json de verdade, patch 16.24."""
        raw = demo.static()
        text = {"3157": ("Zhonya's Hourglass", "<mainText><stats><attention>105</attention> Ability Power<br><attention>50</attention> Armor</stats><br><br> <active>Time Stop</active><br>Enter <keyword>Stasis</keyword> for 2.5 seconds.</mainText>"),
                "3036": ("Lord Dominik's Regards", "<mainText><stats><attention>35</attention> Attack Damage<br><attention>35%</attention> Armor Penetration<br><attention>25%</attention> Critical Strike Chance</stats><br><br><passive>Giant Slayer</passive><br>Deal more damage based on their bonus Health.</mainText>"),
                "3078": ("Trinity Force", "<mainText><stats><attention>36</attention> Attack Damage</stats><br><br><passive>Spellblade</passive><br>x<br><br><passive>Quicken</passive></mainText>"),
                "3135": ("Void Staff", "<mainText><stats><attention>95</attention> Ability Power<br><attention>40%</attention> Magic Penetration</stats></mainText>")}
        raw.update(en={"item": {"data": {i: {"name": n, "description": d} for i, (n, d) in text.items()}}, "runes": [{"id": 8000, "slots": [{"runes": [{"id": 8008, "name": "Lethal Tempo"}]}]}]})
        st = Static(DB(Path(TMP) / "en.db"), lambda: Static._slim(raw))
        st.refresh()
        self.assertEqual((st.stat(3157, "ap"), st.stat(3157, "ar"), st.does(3157, "estase"), st.stat(3036, "arpen"), st.does(3036, "vida")), (105, 50, True, 35, True))
        self.assertEqual((st.family(3078), st.stat(3135, "mpenp"), st.stat(3135, "mpen")), ({"Spellblade"}, 40, 0))
        self.assertEqual((st.en_items["zhonyashourglass"], st.en_runes), (3157, {"lethaltempo": 8008}))

    def test_item_refeito_vale_pelo_patch(self):
        """Terminus e os outros refeitos do 27.1, com o texto do servidor de testes."""
        line = lambda *l: "<br>".join(f"<attention> {n}</attention> {k}" for n, k in l)
        old = {"3302": ("Terminus", 3000, ["Damage", "AttackSpeed", "OnHit"], f"<stats>{line((30, 'Attack Damage'), ('35%', 'Attack Speed'))}</stats><br><br><passive>Juxtaposition</passive><br>Attacks grant <scaleArmor>Armor</scaleArmor>", "Terminus"),
               "3153": ("Blade of The Ruined King", 3200, ["Damage", "AttackSpeed"], f"<stats>{line((40, 'Attack Damage'), ('25%', 'Attack Speed'), ('10%', 'Life Steal'))}</stats><br><passive>Mist's Edge</passive><br>Attacks deal a percentage of enemy's current Health", "Espada"),
               "6695": ("Serpent's Fang", 2500, ["Damage"], f"<stats>{line((55, 'Attack Damage'), (15, 'Lethality'))}</stats><br><passive>Shield Reaver</passive><br>Damaging an enemy champion reduces Shields they gain", "Causar dano reduz os Escudos dele")}
        new = {"3302": ("Terminus", 3200, ["Damage", "AttackSpeed", "OnHit"], f"<stats>{line((35, 'Attack Damage'), ('35%', 'Attack Speed'))}</stats><br><br><passive>Juxtaposition</passive><br><li><keywordMajor>Light</keywordMajor> Attacks grant <scaleArmor>Armor Penetration</scaleArmor> per hit.", "Terminus"),
               "3153": ("Blade of The Ruined King", 3100, ["Damage", "AttackSpeed"], f"<stats>{line((40, 'Attack Damage'), ('25%', 'Attack Speed'), ('12%', 'Life Steal'))}</stats><br><passive>Mist's Edge</passive><br>Attacks deal <physicalDamage>a percentage</physicalDamage> of enemy's current Health as bonus damage", "Espada"),
               "6695": ("Serpent's Fang", 2500, ["Damage"], f"<stats>{line((60, 'Attack Damage'), (15, 'Lethality'))}</stats><br><passive>Crack the Shell</passive><br>Deal  increased damage to shields. You heal for the extra damage dealt.", "Causa 0 a mais de dano a Escudos."),
               "9503": ("Fatetaker", 3200, ["Armor", "AttackSpeed", "OnHit"], f"<stats>{line(('40%', 'Attack Speed'), (50, 'Armor'))}</stats><br><passive>Spectral Severance</passive>", "Quebradestinos")}

        def at(version, items):
            raw = demo.static()
            raw["version"] = version
            for i, (name, gold, tags, text, pt) in items.items():
                raw["item"]["data"][i] = {"name": name, "description": pt, "gold": {"total": gold, "purchasable": True}, "tags": tags, "maps": {"11": True}}
            raw["en"] = {"item": {"data": {i: {"name": n, "description": f"<mainText>{t}</mainText>"} for i, (n, _, _, t, _) in items.items()}}, "runes": []}
            st = Static(DB(Path(TMP) / f"patch{version}.db"), lambda: Static._slim(raw))
            st.refresh()
            return st
        a, b = at("16.24.1", old), at("17.1.1", new)
        self.assertEqual((a.patch, b.patch), ((26, 24), (27, 1)))
        side = lambda st: {k: st.stat(3302, k) for k in ("ad", "arpen", "mpenp", "ar", "mr")}
        self.assertEqual((side(a), side(b)), ({"ad": 30, "arpen": 30, "mpenp": 30, "ar": 18, "mr": 18}, {"ad": 35, "arpen": 30, "mpenp": 30, "ar": 0, "mr": 0}))
        for st in (a, b):
            self.assertTrue(st.does(6695, "escudo") and st.does(3153, "vida") and st.clash(3302, [3036]) and st.clash(3302, [3135]))
            self.assertEqual(st.items[6695]["anti"], "escudo")
        self.assertEqual([(st.force(3153, "vida"), st.force(6695, "escudo"), st.force(3302, "vida")) for st in (a, b)], [(1, 1, 1), (1.14, .6, 1)])
        self.assertEqual((b.stat(9503, "as"), b.stat(9503, "ar"), 9503 in b.legendary), (40, 50, True))
        self.assertEqual((a.items[3302]["gold"]["total"], b.items[3302]["gold"]["total"], b.stat(3153, "vamp")), (3000, 3200, 12))

    def test_runas_da_temporada_2027_tem_jeito_de_jogar(self):
        styles = {"critico", "contato", "letal", "lutador", "mago", "magoduro", "tanque", "apoio"}
        for r in (8359, 8466):                                          # Cleptomancia e Titanato
            self.assertTrue(set(builds.FITS[r].split()) <= styles)
        self.assertNotIn("tanque", builds.FITS[8359].split())
        self.assertIn("tanque", builds.FITS[8466].split())

    def test_dado_de_versao_antiga_se_renova_sozinho(self):
        db = DB(Path(TMP) / "velho.db")
        old = demo.static()
        db.set("static", dict(old, v=3))
        st = Static(db)
        self.assertTrue(st.ready and st.outdated)                       # serve enquanto baixa o novo
        db.set("static", old)
        self.assertFalse(Static(db).outdated)

    def test_desfazer_compra(self):
        ev = [{"type": "ITEM_PURCHASED", "timestamp": 1, "participantId": 1, "itemId": 3157},
              {"type": "ITEM_UNDO", "timestamp": 2, "participantId": 1, "beforeId": 3157, "afterId": 0},
              {"type": "ITEM_PURCHASED", "timestamp": 3, "participantId": 1, "itemId": 3089}]
        self.assertEqual(extract.purchases({"info": {"frames": [{"events": ev}]}})[1], [(3, 3089)])

    def test_sem_compras_na_linha_do_tempo_usa_inventario(self):
        """O cliente de verdade só manda abates, torres e monstros."""
        st = fresh("semcompra")[1]
        m, tl = demo.simulate("BR1_3", int(time.time() * 1000))
        for f in tl["info"]["frames"]:
            f["events"] = [e for e in f["events"] if e["type"] in ("CHAMPION_KILL", "BUILDING_KILL", "ELITE_MONSTER_KILL")]
        row, p = extract.rows(m, tl, st)[3], m["info"]["participants"][3]
        self.assertEqual(row["data"]["items"], [p[f"item{i}"] for i in range(6) if p[f"item{i}"] in st.legendary])
        self.assertTrue(row["data"]["items"] and row["data"]["boots"])
        self.assertEqual((row["data"]["times"], row["data"]["m"]["first"]), ([], None))

    def test_remake_e_aram_ficam_de_fora(self):
        m, _ = demo.simulate("BR1_1", int(time.time() * 1000))
        self.assertTrue(extract.usable(m))
        m["info"]["gameDuration"] = 200
        self.assertFalse(extract.usable(m))
        m["info"].update(gameDuration=1500, mapId=12)
        self.assertFalse(extract.usable(m))

    def test_ordem_de_habilidade(self):
        self.assertEqual(extract.skill_order([1, 3, 2, 1, 1, 4, 1, 3, 1, 3, 4, 3, 3]), "QEW")
        self.assertEqual(extract.skill_order([3, 3, 1]), "EQW")


class Analise(unittest.TestCase):
    """Partida montada na mão, com gabarito conhecido."""
    def game(self, evs, role="MIDDLE", bag=0, mine_cs=7, opp_cs=7):
        roles = extract.ROLES
        ps = [{"participantId": i + 1, "teamId": 100 if i < 5 else 200, "teamPosition": roles[i % 5], "championId": [86, 64, 103, 222, 117, 122, 254, 238, 51, 89][i],
               "win": i < 5, "kills": 2, "deaths": 0, "assists": 2, "totalMinionsKilled": 30 * (mine_cs if i == roles.index(role) else opp_cs), "neutralMinionsKilled": 0, "totalDamageDealtToChampions": 15000,
               "visionScore": 20, "visionWardsBoughtInGame": 3, "summoner1Id": 4, "summoner2Id": 14, "totalDamageTaken": 1} for i in range(10)]
        pid = roles.index(role) + 1
        ps[pid - 1]["deaths"] = sum(e["type"] == "CHAMPION_KILL" and e["victimId"] == pid for e in evs)
        frames = [{"timestamp": m * 60000, "events": [e for e in evs if (m - 1) * 60000 < e["timestamp"] <= m * 60000], "participantFrames": {
            str(i): {"minionsKilled": int(m * (mine_cs if i == pid else opp_cs)), "jungleMinionsKilled": 0, "totalGold": 500 + m * 400, "currentGold": bag, "level": min(18, m + 1), "xp": 0}
            for i in range(1, 11)}} for m in range(31)]
        match = {"metadata": {"matchId": "T_1"}, "info": {"mapId": 11, "gameDuration": 1800, "gameEndTimestamp": 1, "gameVersion": "16.24.1.1", "participants": ps}}
        return match, {"info": {"frames": frames}}, pid

    def kill(self, m, killer, victim, helpers=(), pos=(7400, 7400), **kw):
        return dict({"type": "CHAMPION_KILL", "timestamp": int(m * 60000), "killerId": killer, "victimId": victim,
                     "assistingParticipantIds": list(helpers), "position": {"x": pos[0], "y": pos[1]}}, **kw)

    def run_it(self, evs, live_data=None, **kw):
        _, st = fresh("an")
        m, tl, pid = self.game(evs, **kw)
        return review.analyze(m, tl, pid, st, {}, live_data)

    def codes(self, rep):
        return {f["code"] for f in rep["findings"]}

    def test_tipos_de_morte(self):
        r = self.run_it([self.kill(4, 8, 3), self.kill(6, 7, 3, [8], (8200, 8200)), self.kill(20, 6, 3, [9, 10], (10500, 9000)),
                         self.kill(25, 6, 3, [9], (7000, 7000)), self.kill(25.05, 1, 9, [], (7200, 7300))])
        self.assertEqual([d["kind"] for d in r["deaths"]], ["1v1", "gank", "pego", "luta"])
        self.assertIn("pego", self.codes(r))
        self.assertTrue(r["deaths"][2]["deep"])

    def test_rota_de_baixo_2v2_nao_e_gank(self):
        r = self.run_it([self.kill(5, 9, 4, [10], (12800, 2000)), self.kill(8, 7, 4, [9, 10], (12800, 2000))], role="BOTTOM")
        self.assertEqual([d["kind"] for d in r["deaths"]], ["rota", "gank"])

    def test_morte_que_entregou_objetivo(self):
        drag = {"type": "ELITE_MONSTER_KILL", "timestamp": 20 * 60000 + 40000, "killerId": 7, "killerTeamId": 200, "monsterType": "DRAGON", "position": {"x": 1, "y": 1}}
        r = self.run_it([self.kill(20, 6, 3, [7], (10000, 6000)), drag])
        self.assertIn("objetivo", self.codes(r))
        self.assertIn("Dragão aos 20:40", r["deaths"][0]["cost"][0])
        ours = self.run_it([self.kill(20, 6, 3, [7]), dict(drag, killerId=2, killerTeamId=100)])
        self.assertNotIn("objetivo", self.codes(ours))

    def test_torre_perdida_e_a_do_teu_time(self):
        t = {"type": "BUILDING_KILL", "timestamp": 20 * 60000 + 20000, "teamId": 100, "buildingType": "TOWER_BUILDING"}
        self.assertEqual(len(self.run_it([self.kill(20, 6, 3), t])["deaths"][0]["cost"]), 1)
        self.assertEqual(len(self.run_it([self.kill(20, 6, 3), dict(t, teamId=200)])["deaths"][0]["cost"]), 0)

    def test_ouro_tilt_e_farm(self):
        r = self.run_it([self.kill(20, 6, 3), self.kill(21.5, 6, 3)], bag=1800, mine_cs=5)
        self.assertTrue({"ouro", "tilt", "cs10"} <= self.codes(r))

    def test_sequencia_de_abates_entregue(self):
        r = self.run_it([self.kill(15 + i, 3, 8) for i in range(4)] + [self.kill(20, 6, 3), self.kill(24, 6, 3)])
        self.assertEqual([d["streak"] for d in r["deaths"]], [4, 0])
        self.assertIn("recompensa", self.codes(r))

    def test_partida_limpa_nao_inventa_erro(self):
        self.assertEqual(self.run_it([])["findings"], [])

    def test_gravacao_ao_vivo_entra_na_analise(self):
        s = [{"t": t, "hp": 200 if t > 1170 else 900, "hpm": 1000, "g": 2100, "lv": 12, "cs": 1, "dead": False, "aa": 3, "ea": 5} for t in range(0, 1200, 2)]
        r = self.run_it([self.kill(20, 6, 3)], {"samples": s})
        self.assertTrue({"vida", "inferior", "ouro"} <= self.codes(r))
        d = r["deaths"][0]
        self.assertEqual((d["gold"], d["exact"], d["hp"], d["alive"]), (2100, True, 20, [3, 5]))
        self.assertAlmostEqual(d["low"], 28, delta=3)

    def test_zonas(self):
        z = lambda x, y, t=100: review.zone({"x": x, "y": y}, t)
        self.assertEqual([z(1000, 1000), z(14000, 14000), z(1200, 9000), z(13500, 5000), z(7400, 7400), z(9800, 4800), z(9500, 11000), z(9500, 11000, 200)],
                         ["na sua base", "na base inimiga", "na rota do topo", "na rota inferior", "na rota do meio", "no rio", "na selva inimiga", "na sua selva"])


class Recomendacao(unittest.TestCase):
    def test_amostra_pequena_nao_vira_100(self):
        self.assertLess(stats.shrink(3, 3), .56)
        self.assertGreater(stats.shrink(600, 1000), .59)

    def test_encaixe_e_forma_e_nao_nivel(self):
        a = [2, 0, 0, 0, 0, 0, 0, 0, -1]
        self.assertAlmostEqual(stats.cosine(a, [x * 3 + 5 for x in a]), 1)
        self.assertAlmostEqual(stats.cosine(a, [-x for x in a]), -1)

    def test_caminho_completo(self):
        db, _ = fresh("full")
        s = Service(Config(demo=True), db, demo.FakeClient(), demo.fake_opgg, demo.static)
        for j in ("sync", "meta"):
            self.assertIsNone(s.run_now(j))
        for mode in stats.MODES:
            r = s.engine.recommend("MIDDLE", 238, mode)
            self.assertTrue(r["list"] and all(0 <= c["score"] <= 100 for c in r["list"]))
            self.assertNotIn(238, [c["champ"] for c in r["list"]])
        self.assertNotIn(103, [c["champ"] for c in s.engine.recommend("MIDDLE", None, "novo")["list"]])
        # confronto visto dos dois lados tem que bater
        me, foe = s.engine.card(103, "MIDDLE", 238), next(c for c in s.engine.recommend("MIDDLE", 238)["list"] if c["champ"] == 103)
        self.assertAlmostEqual(me["vs"]["wr"], foe["vs"]["wr"], delta=.02)
        self.assertTrue(me["good"] or me["bad"])
        self.assertEqual((me["enemy"], s.engine.card(103, "MIDDLE")["enemy"], s.engine.card(103, "TOP")["n"]), (238, None, 0))
        mid = db.one("SELECT match_id FROM mine LIMIT 1")["match_id"]
        self.assertIn("MEUS ERROS", coach.summary(s.report(mid), s.st))
        # gravação ao vivo casa com a partida certa
        row = db.one("SELECT * FROM mine ORDER BY ts DESC LIMIT 1")
        db.run("INSERT INTO live(id,started,champ_key,data) VALUES(5,?,?,x'')", row["ts"] // 1000 + 70, s.st.champs[row["champ"]]["id"].lower())
        s.link_live()
        self.assertEqual(db.one("SELECT match_id FROM live WHERE id=5")["match_id"], row["match_id"])

    def test_preferencia_muda_o_encaixe(self):
        db, _ = fresh("pref")
        cfg = Config(demo=True)
        s = Service(cfg, db, demo.FakeClient(), demo.fake_opgg, demo.static)
        s.st.refresh()
        fit = lambda c: next(x["fit"] for x in s.engine.recommend("TOP")["list"] if x["champ"] == c)
        cfg.values["prefs"] = {"frente": 2, "utilidade": 1}
        tank = fit(516), fit(114)
        cfg.values["prefs"] = {"agressao": 2, "mapa": 2, "frente": -1}
        duel = fit(516), fit(114)
        self.assertTrue(tank[0] > tank[1] and duel[1] > duel[0])


class Laboratorio(unittest.TestCase):
    OURS = {"TOP": 122, "JUNGLE": 254, "MIDDLE": 103, "BOTTOM": 222, "UTILITY": 117}
    THEIRS = {"TOP": 86, "JUNGLE": 64, "MIDDLE": 238, "BOTTOM": 51, "UTILITY": 16}

    @classmethod
    def setUpClass(cls):
        cls.cfg = Config(demo=True)
        cls.cfg.values = dict(cls.cfg.values, pool={}, weights=dict(config.DEFAULTS["weights"]))
        cls.s = Service(cls.cfg, fresh("lab")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        cls.s.run_now("sync")
        cls.lab = cls.s.engine.lab

    def test_maestria_e_partidas_contam_pouco_cada_uma(self):
        self.assertEqual([round(stats.hand(p, 0, 0), 4) for p in (0, 9_000, 11_000, 12_000, 50_000, 900_000)], [.44, .44, .47, .5, .5177, .5177])
        self.assertLess(stats.hand(120_000, 11, 8), .55)
        self.assertGreater(stats.hand(120_000, 300, 180), .57)

    def test_chance_dos_dois_lados_fecha_em_100(self):
        a, b = self.lab.estimate(self.OURS, self.THEIRS), self.lab.estimate(self.THEIRS, self.OURS)
        self.assertAlmostEqual(a["p"] + b["p"], 1, delta=.03)
        self.assertEqual((a["known"], {p["kind"] for p in a["parts"]}), (5, {"rota", "dupla"}))
        self.assertEqual((self.lab.estimate({}, {})["p"], self.lab.estimate({}, {})["parts"]), (.5, []))
        me = self.lab.estimate(self.OURS, self.THEIRS, "MIDDLE")
        self.assertEqual([p["a"] for p in me["parts"] if p["kind"] == "mao"], [103])
        self.assertGreater(me["margin"], a["margin"])                    # a sua experiência tem poucas partidas: a dúvida cresce

    def test_bans(self):
        l = self.lab.bans("MIDDLE", [(103, 5), (61, 2)], skip={238}, limit=20)
        self.assertEqual([b["worth"] for b in l], sorted((b["worth"] for b in l), reverse=True))
        self.assertFalse({103, 61, 238} & {b["champ"] for b in l})
        self.assertTrue(all(b["worth"] > 0 and b["why"] for b in l) and len(l) > 3)

    def test_ban_pega_quem_atrapalha_o_seu_campeao(self):
        real = self.lab.table
        self.lab.table = lambda role, champ, against=None: {238: (5000, 2000), 134: (5000, 2700)} if role == "MIDDLE" else real(role, champ, against)
        try:
            first = self.lab.bans("MIDDLE", [(103, 1)])[0]
        finally:
            del self.lab.table
        self.assertEqual((first["champ"], first["mine"]), (238, True))

    def test_conjunto(self):
        r = self.lab.pool("MIDDLE", 3)
        self.assertEqual((len(r["list"]), sum(c["blind"] for c in r["list"]), r["list"][0]["blind"]), (3, 1, True))
        self.assertTrue(0 <= r["cover"] <= 1 and r["today"]["list"])
        r = self.lab.pool("MIDDLE", 2, keep=[777], avoid=[90])
        ids = [c["champ"] for c in r["list"]]
        self.assertTrue(777 in ids and 90 not in ids and len(ids) == 2)
        self.assertEqual(len(self.lab.pool("TOP", 6)["list"]), 6)

    def test_conjunto_salvo_manda_no_draft_e_nos_bans(self):
        self.cfg.values["pool"] = {"MIDDLE": [112]}
        try:
            self.assertEqual([c["champ"] for c in self.s.picks.best("MIDDLE", 238)["list"]], [112])
            self.assertEqual([c for c, _ in self.lab.usual("MIDDLE")], [112])
        finally:
            self.cfg.values["pool"] = {}
        self.assertEqual(self.lab.usual("MIDDLE")[0][0], 103)

    def test_pesos_mudam_a_ordem(self):
        order = lambda **w: [c["champ"] for c in (self.cfg.values.update(weights=w), self.s.picks.best("MIDDLE", limit=9, deep=False))[1]["list"]]
        a, b = order(estilo=0, forca=0, mao=100), order(estilo=0, forca=100, mao=0)
        self.cfg.values["weights"] = dict(config.DEFAULTS["weights"])
        self.assertEqual(b[0], 90)                                       # o mais forte da rota no meta de mentira
        self.assertNotEqual(a, b)

    def test_composicao_so_fisica_puxa_quem_equilibra(self):
        mates = {"TOP": 122, "JUNGLE": 254, "BOTTOM": 222}
        why = {c["champ"]: c["why"] for c in self.s.picks.best("MIDDLE", None, mates, anyone=True, limit=9)["list"]}
        self.assertTrue(any("equilibra" in w for w in why[103]))
        self.assertFalse(any("equilibra" in w for w in why[238]))

    def test_itens_que_respondem_a_partida(self):
        a = self.lab.answers(103, "MIDDLE")
        self.assertEqual((a["cura"], a["fisico"][0], "escudo" in a), ([3165], 3157, False))
        self.assertEqual(self.lab.answers(202, "BOTTOM")["escudo"], [6695])
        n = self.lab.needs(self.THEIRS.values())
        self.assertIn("Soraka", n["cura"])
        self.assertIn("4 de 5", n["fisico"])
        self.assertEqual(self.lab.needs([]), {})

    def test_plano(self):
        p = self.lab.plan("MIDDLE", self.OURS, self.THEIRS)
        self.assertEqual((p["champ"], p["foe"], len(p["curve"]["rows"])), (103, 238, 5))
        self.assertTrue(0 < p["lane"]["p"] < 1 and p["lane"]["stance"] in ("defensivo", "agressivo"))
        self.assertNotIn("lane", self.lab.plan("MIDDLE", {"MIDDLE": 103}, {}))

    def test_nao_repete_pedido_para_o_opgg(self):
        asked = []
        gg = opgg.Opgg(fresh("eco")[0], lambda: 1, lambda t, a: (asked.append((t, json.dumps(a))), demo.fake_opgg(t, a))[1])
        s = Service(self.cfg, fresh("eco2")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        s.st.refresh()
        s.engine.gg = s.engine.lab.gg = gg
        for _ in range(3):
            s.engine.lab.estimate(self.OURS, self.THEIRS, "MIDDLE")
            s.engine.lab.plan("MIDDLE", self.OURS, self.THEIRS)
        self.assertEqual(len(asked), len(set(asked)))
        self.assertLessEqual(len(asked), 30)

    def test_tabela(self):
        t = self.lab.everyone("MIDDLE")
        self.assertEqual((len(t), t[0]["rank"]), (8, 1))                        # sete do meio e o Malphite, que às vezes vai para lá
        self.assertEqual(next(c["own"][0] for c in t if c["champ"] == 103), 10)

    def test_listas_feitas_a_mao(self):
        self.assertEqual([kits.ap_share(c, {"magic": 9, "attack": 1}) for c in ("Ahri", "Belveth", "Shyvana")], [1, 0, .5])
        self.assertEqual(kits.ap_share("Vex", {}), 1)



class Escolha(unittest.TestCase):
    """As opções de build com itens e confrontos de verdade (tests/real.py)."""
    @classmethod
    def setUpClass(cls):
        def static():
            raw = demo.static()
            raw["item"], raw["champion"] = {"data": real.items()}, {"data": {k: dict(v, range=0) for k, v in real.champs().items()}}
            raw["en_runes"] = {plain(n): i for n, i in real.EN_RUNES.items()}
            return raw
        cls.s = s = Service(Config(demo=True), fresh("real")[0], demo.FakeClient(), demo.fake_opgg, static)
        s.st.refresh()
        s.engine.gg = s.engine.lab.gg = s.aram.gg = real.Gg()

    def every(self, role="JUNGLE", champ=102, foe=517, theirs=(517, 64, 157, 51, 16)):
        return self.s.builds.view(champ, role, foe, list(theirs))["options"]

    def test_item_de_outro_modo_nao_entra_em_ranqueada(self):
        st = self.s.st
        for i in real.FAKES:                                     # o Data Dragon jura que são do Rift
            self.assertTrue(st.items[i]["maps"]["11"])
            self.assertFalse(st.ranked(i) or i in st.legendary or st.shop(i), i)
        self.assertEqual({t: st.shop(t) for t in real.TURNS}, real.TURNS)
        self.assertEqual(len(st.legendary), 106)                 # os 106 lendários do patch 16.24, contados à parte
        for champ, (role, _, foe, _) in real.SETS.items():
            for o in self.every(role, champ, foe, (foe, 516, 113, 117, 266)):
                ids = [*o["full"], *(x["id"] for row in o["later"] for x in row), o["boots"]]
                self.assertTrue(all(st.ranked(i) for i in ids), o["id"])
            for l in self.s.engine.lab.answers(champ, role).values():
                self.assertTrue(all(st.ranked(i) for i in l))

    def test_jeito_de_jogar(self):
        """O que decide o jeito é o item, e não a etiqueta: a Faca de Statikk não faz da Kalista uma maga, nem o Cutelo Negro faz do Vi um atirador de ataque rápido."""
        st, jeito = self.s.st, lambda *i: aram.face(self.s.st, i)
        for items, want in (((3087, 3124, 3302), "contato"), ((3153, 3124, 3091), "contato"), ((3115, 3124, 3089), "mago"), ((3146, 3089, 4645), "mago"), ((3078, 3071, 3053), "lutador"),
                            ((3078, 3074, 3181), "lutador"), ((3748, 2510, 3075), "lutador"), ((3142, 6697, 6694), "letal"), ((3075, 3143, 3065), "tanque"), ((6676, 3031, 3036), "critico")):
            self.assertEqual(jeito(*items), want, [st.item_name(i) for i in items])
        with mock.patch.dict(st.champs, {81: {"id": "Ezreal", "range": 550}, 254: {"id": "Vi", "range": 125}}):
            self.assertEqual([aram.style(st, c, (3078, 3004, 6694)) for c in (81, 254)], ["contato", "lutador"])                       # quem bate de longe não vira lutador por causa da Trindade

    def test_fim_da_build_segue_o_campeao(self):
        """Shyvana abre de lutadora e as pessoas fecham de tanque: Jak'Sho, Sterak, Randuin. Do quarto item em diante a conta acompanha. Ahri fecha como começou."""
        w = self.s.tailor.table(102, "JUNGLE", 517, [517, 64, 157, 51, 16])
        self.assertEqual((w.how, w.me.lean[1:4]), ("lutador", [(w.me.off, w.me.body)] * 3))
        self.assertLess(w.me.lean[5][0], .5)
        self.assertGreater(w.me.lean[5][1], .85)
        self.assertIn(6665, w.pool)
        a = self.s.tailor.table(103, "MIDDLE", 238, [238, 516, 113, 117, 266])
        self.assertAlmostEqual(a.me.lean[6][0], a.me.off, delta=.05)
        self.assertAlmostEqual(a.me.lean[6][1], a.me.body, delta=.05)
        few = SimpleNamespace(best_shape=w.d["sum"].best_shape)                                                # sem jogo suficiente, vale o que se espera do jeito
        t = {"deep": {}, "slots": {n: {} for n in range(1, 7)}}
        self.assertEqual(self.s.tailor.lean(102, t, self.s.tailor.me(102, "JUNGLE", "lutador"), few, True).lean, [(.72, .72)] * 7)

    def test_opcoes_com_taxa(self):
        o = {x["id"]: x for x in self.every()}
        top = o["popular"]
        self.assertEqual((top["items"], top["page"]), ([3078, 3161, 6333], [[8000, 8005, 9111, 9105, 8299], [8300, 8304, 8347]]))
        self.assertEqual((top["runes"]["n"], top["runes"]["vs"]["n"]), (2348 + 536, 536))                        # o confronto entra na soma e aparece separado
        self.assertAlmostEqual(top["runes"]["vs"]["wr"], 257 / 536)
        self.assertEqual(top["path"]["n"], 3312 + 190 + 543 + 23)                                               # mesma compra em outra ordem é a mesma opção
        keys = [(tuple(x["page"][0]), tuple(sorted(x["items"]))) for x in o.values() if x["group"] == "numeros"]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertGreaterEqual(len({x["page"][0][1] for x in o.values()}), 2)                                   # mais de uma runa principal para escolher
        self.assertEqual((top["shards"], top["spells"], top["skills"], top["boots"]), ([5005, 5008, 5001], [4, 11], ["Q", "W", "E"], 3111))      # contra este rival a bota mais feita muda
        for x in o.values():
            self.assertTrue(self.s.st.page_ok(x["page"]) and len(set(x["full"])) == len(x["full"]) <= 6)

    def test_amostra_pequena_nao_vira_a_que_mais_vence(self):
        g = {"a": [4000, 2080], "b": [60, 40], "c": [900, 495]}
        m = builds.merge(g, None, "paths")
        self.assertEqual(max(m, key=lambda k: m[k]["edge"]), "c")
        self.assertLess(m["b"]["edge"], 1)
        v = builds.merge(g, {"a": [500, 300], "c": [500, 230]}, "paths")
        self.assertGreater(v["a"]["edge"], v["c"]["edge"])                                                       # contra esse rival a ordem vira

    def test_uma_familia_so(self):
        st = self.s.st
        for a, b in ((3033, 3036), (3135, 3137), (3078, 2510), (3053, 3156), (3074, 3748), (3003, 3004), (3102, 3814), (3033, 3075), (3068, 6664),
                     (3071, 6694), (3071, 3036), (3302, 3033), (3302, 3135), (3003, 3053), (3003, 3156), (3074, 6631)):
            self.assertTrue(st.clash(a, [b]), (a, b))
        self.assertFalse(st.clash(3078, [3161, 6333, 3053]))
        self.assertFalse(st.clash(3071, [3053, 6333, 3078, 3026]) or st.clash(3302, [3153, 3124, 3091]))
        for champ, (role, _, foe, _) in real.SETS.items():
            for o in self.every(role, champ, foe):
                self.assertFalse([i for n, i in enumerate(o["full"]) if st.clash(i, o["full"][:n])], o["id"])

    def made(self, champ, *theirs):
        role, _, foe, _ = real.SETS[champ]
        return self.s.tailor.build(champ, role, foe, [foe, *theirs])

    def test_sob_medida_responde_ao_time_deles(self):
        heal = self.made(222, 266, 64, 238, 16)                         # Aatrox e Soraka: a atiradora precisa cortar cura
        self.assertIn(3033, heal["full"])
        self.assertIn("Aatrox", heal["why"][3033])
        hard = self.made(222, 516, 113, 517, 117)                       # Ornn e Sejuani: fura a armadura
        self.assertIn(3036, hard["full"])
        self.assertIn("Ornn", hard["why"][3036])
        self.assertNotIn(3033, hard["full"])
        ap, ad = self.made(103, 113, 516, 222, 111), self.made(103, 64, 266, 51, 157)
        self.assertEqual((ad["boots"], 3157 in ad["full"][:3], 3137 in ap["full"] or 3135 in ap["full"]), (3047, True, True))
        self.assertIn("físico", ad["why"][3157])
        crit = self.made(102, 157, 51, 23, 16)
        self.assertTrue({3143, 3047} & {*crit["full"], crit["boots"]})
        for o in (heal, hard, ap, ad, crit):
            self.assertEqual((len(o["full"]), set(o["why"])), (6, {*o["full"], o["boots"]}))
            self.assertTrue(all(o["why"].values()))
            self.assertLessEqual(sum(self.s.st.stat(i, "crit") for i in o["full"]), 100)

    def test_sob_medida_precisa_de_inimigo(self):
        self.assertIsNone(self.s.tailor.build(102, "JUNGLE", None, []))
        self.assertIsNone(self.s.tailor.build(999, "JUNGLE", None, [517]))
        self.assertEqual([o["id"] for o in self.s.builds.view(102, "JUNGLE")["options"]][0], "popular")

    def test_no_meio_da_partida_respeita_a_mochila(self):
        o = self.s.tailor.build(102, "JUNGLE", 517, [517, 64, 157, 51, 16], live={517: 9000, 64: 3000, 157: 3000, 51: 3000, 16: 2000}, have=[6672, 3111, 1036])
        self.assertEqual(o["full"][0], 6672)
        self.assertIn("já está com você", o["why"][6672])
        base = self.s.tailor.threats([517, 64, 157, 51, 16], 517)
        fed = self.s.tailor.threats([517, 64, 157, 51, 16], 517, {517: 9000, 64: 3000, 157: 3000, 51: 3000, 16: 2000})
        self.assertGreater(fed["magico"], base["magico"])               # o mago está na frente: o dano mágico pesa mais

    def test_pros_no_formato_da_leaguepedia(self):
        p = self.s.pros
        got = p.take(145, "BOTTOM", real.WIKI)["list"]
        self.assertEqual({o["title"] for o in got}, {"Aomine", "Viper"})
        v = next(o for o in got if o["title"] == "Viper")
        self.assertEqual((v["sub"], v["who"]["foe"], v["who"]["win"], v["who"]["kda"], v["spells"]), ("Bilibili Gaming, Mundial", 202, False, [5, 5, 1], [1, 4]))
        self.assertEqual((v["page"], v["shards"]), ([[8000, 8008, 9111, 9103, 8017], [8300, 8321, 8347]], [5005, 5008, 5011]))
        self.assertEqual(set(v["full"]), {3157, 3302, 3124, 6672})
        self.assertIsNone(p.pros(145, "BOTTOM")["ask"])                  # guardado: não consulta de novo
        self.assertEqual(p.find(145, "BOTTOM", v["id"])["title"], "Viper")
        ask = p.pros(102, "JUNGLE")["ask"]
        self.assertEqual(len(ask), 2)
        self.assertTrue(ask[0].startswith("https://lol.fandom.com/api.php?") and "Shyvana" in ask[0] and "origin=%2A" in ask[0])
        p.slow_down()
        self.assertEqual((p.pros(102, "JUNGLE")["ask"], p.pros(102, "JUNGLE")["wait"]), (None, 30))              # pediu para esperar, espera
        self.assertEqual(p.take(102, "JUNGLE", [{"Link": "<b>x", "Runes": "a,b"}, "lixo", {}])["list"], [])
        self.s.db.set("wiki_wait", 0)

    def test_quem_vive_do_campeao(self):
        o, = self.s.pros.mains(102, "JUNGLE")
        self.assertEqual((o["title"], o["items"][:2], o["who"]["tier"], o["who"]["n"], o["who"]["w"]), ("Monkeyzera", [3078, 3161], "MASTER", 12, 8))
        self.assertEqual((o["page"][0][1], o["page"][1][0], o["boots"], o["spells"]), (8005, 8300, 3111, [4, 11]))
        self.assertIn("segunda árvore", o["note"])
        self.assertEqual(self.s.pros.mains(103, "MIDDLE"), [])

    # --- IA ---------------------------------------------------------------------------
    def talk(self, text):
        self.s.ai.talk = lambda *a: (text, "teste")
        self.addCleanup(setattr, self.s.ai, "talk", ai.chat)
        return self.s.ai.build(102, "JUNGLE", 517, [517, 64, 157, 51, 16])

    def test_ia_so_passa_o_que_existe(self):
        o = self.talk('Claro! {"pagina": 1, "caminho": [6672, 2510, 6333], "depois": [323075, 3078, "6665", 6665, 3075], "bota": 3111, "motivos": {"3075": "corta a <b>cura</b>", "999": "x"}, "plano": {"rota": "Bate e aguenta.", "outra": "x"}, "cuidado": "Sylas.", "runa_motivo": "combina", "feiticos": [11, 4], "reservas": [{"id": 3053, "quando": "se doer"}, {"id": 323075, "quando": "x"}, 7]} fim')
        self.assertEqual(o["full"][:5], [6672, 2510, 6333, 6665, 3075])                      # sem cópia de outro modo, repetido nem segundo Fulgor
        self.assertEqual((len(o["full"]), o["boots"], o["plan"], o["care"], o["rune_why"], o["spells"]), (6, 3111, {"rota": "Bate e aguenta."}, "Sylas.", "combina", [4, 11]))
        self.assertEqual((o["why"][3075], set(o["why"])), ("corta a <b>cura</b>", {*o["full"], 3111}))         # onde ela não explicou, vale o motivo da conta
        self.assertEqual([x["id"] for x in o["spare"]], [3053] if 3053 not in o["full"] else [])
        self.assertEqual({f["champ"] for f in o["foes"]}, {517, 64, 157, 51, 16})
        self.assertEqual((o["path"]["n"], o["page"][0][1]), (996 + 155, 8010))
        self.assertEqual(self.s.builds.find(102, "JUNGLE", 517, "ia", [517, 64, 157, 51, 16])["full"], o["full"])
        self.assertIsNone(self.s.builds.find(102, "JUNGLE", 238, "ia", [238, 64]))                             # montada contra outra gente: não serve mais

    def test_ia_diz_qual_modelo_respondeu(self):
        self.s.cfg.values["gemini_key"] = "k"
        self.addCleanup(self.s.cfg.values.__setitem__, "gemini_key", "")
        self.addCleanup(setattr, self.s.ai, "talk", ai.chat)
        for model, name in (("gemini-3.8-flash", "Gemini 3.8 Flash"), ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite")):
            self.s.ai.talk = lambda *a, model=model: ('{"pagina": 0}', model)
            self.assertTrue(self.s.ai.build(102, "JUNGLE", 517, [517])["sub"].startswith(name + " analisou"))

    def test_ia_que_responde_torto_nao_quebra(self):
        base = self.s.tailor.build(102, "JUNGLE", 517, [517, 64, 157, 51, 16])
        o = self.talk('{"pagina": "nada", "caminho": "x", "depois": null, "bota": [1], "motivos": 3}')
        self.assertEqual((o["full"], o["page"], o["boots"]), (base["full"], base["page"], base["boots"]))
        for bad in ("não sei", "[1, 2]", "{quebrado"):
            with self.assertRaises(ai.AiError):
                self.talk(bad)
        self.s.ai.talk = ai.chat
        with self.assertRaises(ValueError):                             # sem chave nenhuma
            self.s.ai.build(102, "JUNGLE", 517, [517])


class Conversa(unittest.TestCase):
    """Os dois provedores de IA, com servidor local no lugar deles."""
    LIST = 200, json.dumps({"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in (
        "gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash-tts", "gemini-4-pro", "gemini-3.9-flash-preview")]}).encode()
    OI = 200, json.dumps({"candidates": [{"content": {"parts": [{"text": "oi"}]}}]}).encode()
    FULL = 503, b'{"error": {"code": 503, "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.", "status": "UNAVAILABLE"}}'
    QUOTA = 429, b'{"error": {"code": 429, "message": "You exceeded your current quota", "status": "RESOURCE_EXHAUSTED"}}'
    ORDER = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

    def setUp(self):
        self.busy = {}

    models = staticmethod(lambda got: [p.split("/")[-1].split(":")[0] for p, _, body in got if body])

    def ask(self, cfg, *answers):
        got, left = [], list(answers)

        def fn(h, body):
            got.append((h.path, {k.lower(): v for k, v in h.headers.items()}, json.loads(body) if body else None))
            return (*left.pop(0), {})
        s, port = serve(fn)
        self.addCleanup(s.shutdown)
        with mock.patch.multiple(ai, CLAUDE=f"http://127.0.0.1:{port}/v1/messages", GEMINI=f"http://127.0.0.1:{port}/v1beta/models", PAUSE=0, _models={}, _busy=self.busy):
            try:
                return ai.chat(dict({"claude_key": "", "gemini_key": "", "claude_model": "claude-sonnet-5-6"}, **cfg), "sistema", "pergunta"), got
            except RuntimeError as e:
                return str(e), got

    def test_claude(self):
        out, got = self.ask({"claude_key": "k1", "gemini_key": "k2"}, (200, json.dumps({"content": [{"type": "thinking", "thinking": "x"}, {"type": "text", "text": " oi "}]}).encode()))
        self.assertEqual((out, got[0][1]["x-api-key"], got[0][2]["model"], got[0][2]["system"]), (("oi", "claude-sonnet-5-6"), "k1", "claude-sonnet-5-6", "sistema"))

    def test_analise_longa_tem_mais_tempo_e_a_demora_sai_em_portugues(self):
        """O registro de verdade mostrou a análise da partida caindo aos 60 segundos, com o aviso em inglês."""
        def fn(h, body):
            if h.command != "GET":
                time.sleep(.6)
            return (*(self.LIST if h.command == "GET" else self.OI), {})
        s, port = serve(fn)
        self.addCleanup(s.shutdown)
        with mock.patch.multiple(ai, GEMINI=f"http://127.0.0.1:{port}/v1beta/models", PAUSE=0, _models={}, _busy={}, SOON=.2, LONG=10):
            cfg = {"claude_key": "", "gemini_key": "k", "claude_model": "x"}
            self.assertEqual(ai.chat(cfg, "sistema", "conte a partida")[0], "oi")
            with self.assertRaises(ai.AiError) as e:
                ai.chat(cfg, "sistema", "monte a build", data=True)
        self.assertEqual(str(e.exception), "O Gemini demorou demais para responder. Peça de novo daqui a pouco.")

    def test_analise_que_nao_chega_passa_para_outro_modelo(self):
        """O registro de verdade mostrou a análise da IA caindo por demora em quase toda partida, sempre no mesmo modelo. Agora o seguinte entra, pensando menos."""
        slow, seen = set(self.ORDER[:1]), []

        def fn(h, body):
            if h.command == "GET":
                return (*self.LIST, {})
            model = h.path.split("/")[-1].split(":")[0]
            seen.append((model, (json.loads(body)["generationConfig"].get("thinkingConfig") or {}).get("thinkingLevel")))
            if model in slow:
                time.sleep(.7)
            return (*self.OI, {})
        s, port = serve(fn)
        self.addCleanup(s.shutdown)
        cfg = {"claude_key": "", "gemini_key": "k", "claude_model": "x"}
        with mock.patch.multiple(ai, GEMINI=f"http://127.0.0.1:{port}/v1beta/models", PAUSE=0, _models={}, _busy={}, _plain=set(), SOON=.1, LONG=.3):
            self.assertEqual(ai.chat(cfg, "sistema", "conte a partida"), ("oi", self.ORDER[1]))
            self.assertEqual(seen, [(self.ORDER[0], None), (self.ORDER[1], "low")])
            slow.update(self.ORDER)                                                     # todos parados: desiste no terceiro, e explica
            seen.clear()
            with self.assertRaises(ai.AiError) as e:
                ai.chat(cfg, "sistema", "conte a partida")
            self.assertEqual((len(seen), str(e.exception)), (3, "O Gemini demorou demais para responder. Peça de novo daqui a pouco."))

    def test_gemini_escolhe_o_flash_mais_novo(self):
        models = {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in ("gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.10-flash-lite", "gemini-4-pro", "gemini-3.9-flash-preview")]}
        out, got = self.ask({"gemini_key": "k2"}, (200, json.dumps(models).encode()), (200, json.dumps({"candidates": [{"content": {"parts": [{"text": "pensando", "thought": True}, {"text": "oi"}]}}]}).encode()))
        self.assertEqual((out, got[1][0], got[1][1]["x-goog-api-key"]), (("oi", "gemini-3.8-flash"), "/v1beta/models/gemini-3.8-flash:generateContent", "k2"))
        self.assertNotIn("k2", got[1][0])

    def test_gemini_lotado_passa_para_o_proximo_modelo(self):
        out, got = self.ask({"gemini_key": "k"}, self.LIST, self.FULL, self.QUOTA, self.OI)
        self.assertEqual((out, self.models(got)), (("oi", "gemini-3.5-flash-lite"), self.ORDER[:3]))
        out, got = self.ask({"gemini_key": "k"}, self.LIST, self.OI)                       # logo depois, nem insiste em quem engasgou
        self.assertEqual((out[1], self.models(got)), ("gemini-3.5-flash-lite", ["gemini-3.5-flash-lite"]))
        self.busy.update(dict.fromkeys(self.busy, time.time() - 600))                       # passou um tempo: volta para o melhor
        self.assertEqual(self.ask({"gemini_key": "k"}, self.LIST, self.OI)[0][1], "gemini-3.8-flash")

    def test_gemini_todo_lotado_tenta_duas_vezes_e_explica(self):
        out, got = self.ask({"gemini_key": "k"}, self.LIST, *[self.FULL] * 8)
        self.assertEqual(self.models(got), self.ORDER * 2)
        self.assertIn("lotado", out)
        self.assertNotIn("demand", out)                                                     # recado em português, não o do Google
        self.busy.clear()
        out, got = self.ask({"gemini_key": "k"}, self.LIST, *[self.FULL] * 5, self.OI)      # abriu vaga na segunda volta
        self.assertEqual((out, self.models(got)), (("oi", "gemini-3.6-flash"), self.ORDER + self.ORDER[:2]))

    def test_gemini_sem_cota_ou_com_chave_errada_nao_insiste(self):
        out, got = self.ask({"gemini_key": "k"}, self.LIST, *[self.QUOTA] * 4)
        self.assertEqual((len(self.models(got)), "cota" in out), (4, True))
        out, got = self.ask({"gemini_key": "k"}, (400, b'{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}'))
        self.assertEqual((len(got), "não aceitou a chave" in out), (1, True))

    def test_claude_lotado_insiste(self):
        full, ok = (529, b'{"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}'), (200, json.dumps({"content": [{"type": "text", "text": "oi"}]}).encode())
        out, got = self.ask({"claude_key": "k"}, full, full, ok)
        self.assertEqual((out[0], len(got)), ("oi", 3))
        self.assertIn("lotado", self.ask({"claude_key": "k"}, full, full, full)[0])
        self.assertIn("não aceitou a chave", self.ask({"claude_key": "k"}, (401, b'{"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}'))[0])

    def test_erro_vira_recado(self):
        self.assertIn("cota", self.ask({"claude_key": "k"}, (429, b"{}"))[0])
        self.assertIn("chave ruim", self.ask({"claude_key": "k"}, (401, b'{"error": {"message": "chave ruim"}}'))[0])
        self.assertIn("vazia", self.ask({"claude_key": "k"}, (200, b'{"content": []}'))[0])


class Macro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Service(Config(demo=True), fresh("macro")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        cls.s.cfg.values = dict(cls.s.cfg.values, focus={})
        cls.s.run_now("sync")

    def test_fases_batem_com_a_partida(self):
        m, tl = demo.simulate("BR1_77", int(time.time() * 1000), 103, "MIDDLE")
        got, ps = macro.phases(m, tl), m["info"]["participants"]
        for p in ps:
            g = got[p["participantId"]]
            self.assertAlmostEqual(g["w_kda"], (p["kills"] + p["assists"]) / max(1, p["deaths"]), places=2)
            self.assertEqual(sum(g.get(k, 0) for k in ("e_deaths", "m_deaths", "l_deaths")), p["deaths"])
            self.assertEqual("w_cs" in g, p["teamPosition"] != "UTILITY")
            self.assertEqual("w_steal" in g, p["teamPosition"] == "JUNGLE")
        a, b = (next(p["participantId"] for p in ps if p["teamPosition"] == "MIDDLE" and p["teamId"] == t) for t in (100, 200))
        self.assertEqual(got[a]["e_gd"], -got[b]["e_gd"])

    def test_partida_curta_nao_tem_fase_do_fim(self):
        t = Analise("run_it")
        m, tl, pid = t.game([t.kill(5, 8, 3)])
        for p in m["info"]["participants"]:
            p["visionScore"] = 10
        m["info"]["gameDuration"] = 1300
        g = macro.phases(m, tl)[pid]
        self.assertFalse([k for k in g if k.startswith("l_")])
        self.assertEqual((g["e_deaths"], g["w_alone"]), (1, 1))

    def test_relatorio(self):
        r = self.s.coach()
        keys = [t["key"] for t in r["top"]]
        self.assertTrue(0 < len(keys) <= 3 and len(set(k.split("_")[1] for k in keys)) == len(keys))
        self.assertFalse(set(keys) & set(r["good"]))
        self.assertTrue(all(5 <= g <= 95 for g in r["grades"].values()) and set(r["grades"]) == set(macro.PHASE))
        self.assertTrue(all(isinstance(t["goal"], int) for t in r["top"] if macro.STATS[t["key"]].whole))
        by = {x["key"]: x for x in r["stats"]}
        self.assertIsNone(by["e_gd"]["foe"])
        self.assertTrue(by["w_vis"]["gap"] < 0 and "w_vis" in keys)        # o jogador demo joga no escuro, e é para aparecer
        self.assertEqual(self.s.coach("TOP")["games"], 0)
        self.assertEqual(self.s.coach(champ=103)["games"], 10)
        self.assertTrue(r["talk"]["roast"] and r["talk"]["praise"])

    def test_numero_que_o_cliente_nao_preenche_some(self):
        rows = [{"match_id": i, "role": "TOP", "champ": 1, "me": me, "win": i % 2, "data": {"p": {"w_steal": 0, "w_vis": i + me}}} for i in range(6) for me in (1, 0)]
        self.assertEqual([x["key"] for x in macro.report(rows, [r for r in rows if r["me"]])["stats"]], ["w_vis"])

    def test_foco(self):
        f = {"key": "e_deaths", "goal": 1, "since": 0, "base": 3}
        self.assertEqual([macro.check({"e_deaths": v}, f)["ok"] for v in (0, 1, 2)], [True, True, False])
        self.assertEqual([macro.check({"w_vis": v}, dict(f, key="w_vis", goal=.8))["ok"] for v in (.7, .9)], [False, True])
        self.assertIsNone(macro.check({}, f))
        self.s.cfg.values["focus"] = dict(f, since=0)
        got = self.s.coach()["focus"]
        self.s.cfg.values["focus"] = {}
        self.assertEqual((len(got["games"]), got["title"]), (10, "Morrer menos até os 14 minutos"))

    def test_versao_nova_refaz_sem_o_cliente_aberto(self):
        db = self.s.db
        for r in db.all("SELECT match_id,pid,data FROM parts"):
            d = json.loads(r["data"])
            d.pop("p", None)
            db.run("UPDATE parts SET data=? WHERE match_id=? AND pid=?", json.dumps(d), r["match_id"], r["pid"])
        db.set("rows_version", 1)
        self.assertEqual(self.s.coach()["games"], 0)
        self.s.upgrade()
        for _ in range(200):
            if db.get("rows_version") != 1 and self.s.coach()["games"] == 24:
                break
            time.sleep(.05)
        self.assertEqual(self.s.coach()["games"], 24)


class Aram(unittest.TestCase):
    def setUp(self):
        self.s = Service(Config(demo=True), fresh("aram")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()

    def test_build_e_variacoes(self):
        b = self.s.aram.build(103)
        self.assertEqual((b["builds"][0]["from"], b["builds"][0]["title"]), ("aram", "Canhão de vidro"))
        self.assertEqual(len({tuple(x["items"]) for x in b["builds"]}), len(b["builds"]))
        self.assertGreater(len(b["builds"]), 1)
        self.assertTrue(b["pages"] and b["order"] and b["late"])
        self.assertEqual(self.s.aram.build(999)["builds"], [])

    def test_caminho_sem_jogo_da_lugar_aos_itens_mais_vistos(self):
        real, g = self.s.gg.aram, self.s.gg.aram("Ahri")
        self.s.gg.aram = lambda n: dict(g, core_items={"ids": [3089, 3135, 3102], "play": 8, "win": 5}, last_items=[{"ids": [i], "play": 700, "win": 350} for i in (6655, 4645, 3157)])
        b = self.s.aram.build(103)["builds"][0]
        self.s.gg.aram = real
        self.assertEqual((b["items"], b["exact"]), ([6655, 4645, 3157], False))

    def test_item_que_se_transforma_vira_o_da_loja(self):
        g, real_ = self.s.gg.aram("Ahri"), self.s.gg.aram
        self.s.st.items[3040] = dict(self.s.st.items[3089], specialRecipe=3089, gold={"total": 1, "purchasable": False})
        self.s.gg.aram = lambda n: dict(g, core_items={"ids": [6655, 3040, 4645], "play": 90, "win": 50})
        b = self.s.aram.build(103)["builds"][0]
        self.s.gg.aram = real_
        self.assertEqual(b["items"], [6655, 3089, 4645])

    def test_jeito_de_jogar(self):
        f = lambda *i: aram.face(self.s.st, i)
        self.assertEqual([f(6655, 4645, 3089), f(3084, 3068, 3075), f(3071, 3053, 6610), f(6676, 3031, 3036), f(6617, 3504, 3107)],
                         ["mago", "tanque", "lutador", "critico", "apoio"])
        new = {9001: {"name": "Coroa", "tags": ["Health", "Mana", "ManaRegen"], "st": {"hp": 200, "hsp": 8}}}           # item novo de encantadora, que o app nunca viu
        with mock.patch.dict(self.s.st.items, new):
            self.assertEqual([f(6617, 3068, 9001), f(9001, 3068, 3075)], ["apoio", "tanque"])


class RaioX(unittest.TestCase):
    def games(self, n, champ=1, **kw):
        return [dict({"ts": -i, "champ": champ, "win": True, "d": 5, "ka": .5, "ka_n": 10, "cs": 6.5, "fb": False, "smite": False}, **kw) for i in range(n)]

    def test_etiquetas(self):
        text = lambda *a: " | ".join(t for t, _ in scout.tags(*a))
        self.assertIn("Especialista: 20 das últimas 20", text(1, "TOP", self.games(20), 0))
        self.assertIn("20 vitórias seguidas", text(1, "TOP", self.games(20), 0))
        self.assertIn("Nenhuma das últimas 20", text(2, "TOP", self.games(20), 0))
        self.assertIn("maestria alta", text(2, "TOP", self.games(20), 300_000))
        self.assertIn("Morre bastante: 9,0", text(2, "TOP", self.games(20, d=9), 0))
        self.assertIn("Raramente vai de selva", text(1, "JUNGLE", self.games(20), 0))
        self.assertIn("Costuma jogar na selva", text(1, "TOP", self.games(20, smite=True), 0))
        self.assertEqual(scout.tags(1, "TOP", [], 0), [])
        self.assertLessEqual(len(scout.tags(1, "JUNGLE", self.games(20, d=9, fb=True), 0)), 4)

    def test_nome_escondido(self):
        p = {"championName": "Miss Fortune", "rawChampionName": "game_character_displayname_MissFortune"}
        self.assertEqual([scout.visible(dict(p, riotIdGameName=n)) for n in ("Fulano", "", "Miss Fortune", "MissFortune")], [True, False, False, False])
        self.assertFalse(scout.visible(dict(p, riotIdGameName="Robô", isBot=True)))


@unittest.skipUnless(shutil.which("openssl"), "precisa de openssl")
class AoVivo(unittest.TestCase):
    def setUp(self):
        self.t0, self.posts, self.mode = time.time() - 400, [], "CLASSIC"

        def player(n, team, dead=False):
            return {"riotId": f"P{n}#BR1", "summonerName": f"P{n}#BR1", "championName": "Ahri", "rawChampionName": "game_character_displayname_Ahri",
                    "team": team, "isDead": dead, "scores": {"creepScore": 9}}

        def fn(h, body):
            if h.path == "/replay/playback":
                self.posts.append(json.loads(body))
                return 200, b"{}", {}
            return 200, json.dumps({"activePlayer": {"riotId": "P1#BR1", "currentGold": 812.7, "level": 6, "championStats": {"currentHealth": 400.2, "maxHealth": 900}},
                                    "allPlayers": [player(i, "ORDER" if i < 6 else "CHAOS", i in (2, 7, 8)) for i in range(1, 11)],
                                    "gameData": {"gameMode": self.mode, "gameTime": time.time() - self.t0}}).encode(), {}
        self.srv, port = serve(fn, tls())
        self.old, live.BASE = live.BASE, f"https://127.0.0.1:{port}"

    def tearDown(self):
        live.BASE = self.old

    def record(self, seconds):
        db, _ = fresh("live" + self.mode)
        ended = []
        r, stop = live.Recorder(db, lambda: ended.append(1), idle=.05, step=.05), threading.Event()
        threading.Thread(target=r.run, args=(stop,), daemon=True).start()
        time.sleep(seconds)
        self.srv.shutdown(); self.srv.server_close()
        time.sleep(.8)
        stop.set()
        return db, ended

    def test_grava_e_fecha_quando_o_jogo_some(self):
        db, ended = self.record(.6)
        row = db.one("SELECT * FROM live")
        self.assertEqual((row["champ_key"], ended), ("ahri", [1]))
        s = unpack(row["data"])["samples"][0]
        self.assertEqual((s["hp"], s["hpm"], s["g"], s["aa"], s["ea"]), (400, 900, 813, 4, 3))

    def test_aram_nao_grava(self):
        for self.mode, calls in (("ARAM", [1]), ("PRACTICETOOL", [1]), ("TUTORIAL_MODULE_1", [1])):            # o fim dela só serve para buscar o placar. O treino com mais gente também vai para o histórico
            db, ended = self.record(.4)
            self.assertEqual((db.one("SELECT COUNT(*) c FROM live")["c"], ended), (0, calls), self.mode)
            live.BASE = self.old
            self.setUp()
        self.srv.shutdown(); self.srv.server_close()


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app.App(False)
        cls.app.svc.gg.send, cls.app.svc.st.source = demo.fake_opgg, demo.static
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.handler(cls.app, False))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    def call(self, path, body=None, **head):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode() if body is not None else None, head)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_protecoes(self):
        self.assertEqual(self.call("/api/settings", {"my_matches": 9})[0], 403)
        self.assertEqual(self.call("/api/state", Host="mau.exemplo")[0], 403)
        self.assertEqual(self.call("/../app.py")[0], 404)
        self.assertEqual(self.call("/%2e%2e/data/config.json")[0], 404)

    def test_arquivos_da_tela_saem_com_o_tipo_certo(self):
        with mock.patch("mimetypes.guess_type", lambda *a: ("text/plain", None)):           # registro do Windows bagunçado
            for path, kind in (("/logo.svg", "image/svg+xml"), ("/icon.png?leao", "image/png"), ("/icon-64.png?leao", "image/png"), ("/app.js", "text/javascript; charset=utf-8"),
                               ("/style.css", "text/css; charset=utf-8")):
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.url + path, timeout=5) as r:
                    self.assertEqual((r.status, r.headers["Content-Type"]), (200, kind))

    def test_chave_nunca_volta_para_a_tela(self):
        self.assertEqual(self.call("/api/settings", {"claude_key": "sk-segredo", "gemini_key": "AIza-segredo"}, **{"X-Fita": "1"})[0], 200)
        self.assertNotIn(b"segredo", self.call("/api/state")[1])
        self.assertIn(b'"has_claude_key": true, "has_gemini_key": true, "ai": "Claude"', self.call("/api/state")[1])
        self.app.cfg.values.update(claude_key="", gemini_key="")
        self.assertEqual(self.call("/api/settings", {"queues": []}, **{"X-Fita": "1"})[0], 400)

    def test_banco_vazio_nao_quebra(self):
        for p in ("/api/static", "/api/recommend?role=TOP", "/api/card?champ=1&role=TOP", "/api/builds?champ=1&role=TOP", "/api/builds?champ=103&role=MIDDLE&enemy=238&foes=86,64", "/api/mains?champ=103&role=MIDDLE", "/api/pros?champ=103&role=MIDDLE",
                  "/api/pros?champ=1&role=TOP", "/api/mains?champ=1&role=TOP", "/api/builds?champ=103&role=MIDDLE&foes=1,2,x&live=1", "/api/matches", "/api/style", "/api/macro", "/api/pool?role=TOP&size=2",
                  "/api/bans?role=TOP", "/api/table?role=TOP", "/api/aram?champ=103", "/api/aram", "/api/now", "/api/overlay"):
            self.assertEqual(self.call(p)[0], 200, p)
        self.assertEqual(self.call("/api/match?id=x")[0], 404)

    def test_escolha_de_build_pela_tela(self):
        post = lambda path, b: (lambda r: (r[0], json.loads(r[1])))(self.call(path, b, **{"X-Fita": "1"}))
        d = json.loads(self.call("/api/builds?champ=103&role=MIDDLE&enemy=238&foes=238,64,51")[1])
        self.assertEqual(([o["id"] for o in d["options"]][:3], d["auto"]), (["medida", "popular", "vence"], "medida"))
        self.assertTrue(all(o["runes"]["wr"] and o["path"]["wr"] for o in d["options"]))
        self.assertEqual(post("/api/settings", {"auto_pick": "medida", "send_spells": True})[1]["auto_pick"], "medida")
        self.assertEqual(post("/api/settings", {"auto_pick": "pro:Fulano"})[0], 400)
        post("/api/settings", {"auto_pick": "medida", "send_spells": False})
        rows = demo.fake_wiki(103, "MIDDLE")
        self.assertTrue(json.loads(self.call("/api/pros?champ=103&role=MIDDLE")[1])["ask"])
        self.assertEqual(len(post("/api/pros", {"champ": 103, "role": "MIDDLE", "rows": rows})[1]["list"]), 4)
        self.assertEqual(post("/api/ai", {"champ": 103, "role": "MIDDLE", "foes": [238]})[0], 400)              # sem chave
        self.assertEqual(post("/api/follow", {"champ": 103, "role": "MIDDLE", "enemy": 238, "id": "vence"})[0], 200)
        self.assertEqual(self.app.svc.hud.build["option"]["id"], "vence")
        self.assertEqual(post("/api/follow", {"champ": 103, "role": "MIDDLE", "id": "zzz"})[0], 400)
        self.assertEqual((post("/api/spells", {})[0], post("/api/send", {"champ": 103, "role": "MIDDLE", "id": "vence"})[0]), (400, 200))      # cliente fechado: avisa, não quebra

    def test_simulador(self):
        post = lambda path, b: (lambda r: (r[0], json.loads(r[1])))(self.call(path, b, **{"X-Fita": "1"}))
        code, r = post("/api/sim", {"role": "MIDDLE", "ours": {"TOP": 122, "MIDDLE": 103}, "theirs": {"MIDDLE": 238}, "bans": [134], "anyone": True})
        self.assertEqual((code, r["chance"]["known"]), (200, 2))
        self.assertFalse({134, 238, 122} & {c["champ"] for c in r["picks"]})
        self.assertIn(103, [c["champ"] for c in r["picks"]])             # o que já está na mesa continua na lista, para comparar
        self.assertEqual(post("/api/sim", {})[1]["chance"], None)
        self.assertEqual(post("/api/sim", {"role": "XX", "ours": {"TOP": 0, "OUTRA": 5}})[0], 200)

    def test_ajustes_novos(self):
        post = lambda b: self.call("/api/settings", b, **{"X-Fita": "1"})[0]
        self.assertEqual(post({"pool": {"TOP": [86, 122], "XX": [1]}, "weights": {"estilo": 500, "forca": 10}, "min_pick": "1,5", "hud_objs": "tab"}), 200)
        c = self.app.cfg
        self.assertEqual((c["pool"], c["weights"], c["min_pick"], c["hud_objs"]), ({"TOP": [86, 122]}, {"estilo": 100, "forca": 10, "mao": 0}, 1.5, "tab"))
        self.assertEqual((post({"weights": {}}), post({"hud_rows": "talvez"})), (400, 400))
        self.assertEqual(post({"pool": {}, "weights": config.DEFAULTS["weights"], "min_pick": 0.5, "hud_objs": "sempre"}), 200)
        self.assertEqual(self.call("/api/focus", {"key": "e_cs"}, **{"X-Fita": "1"})[0], 400)       # sem partida não tem o que treinar
        self.assertEqual(self.call("/api/focus", {}, **{"X-Fita": "1"})[0], 200)
        self.assertEqual(self.call("/api/demo", {"scene": "jogo"}, **{"X-Fita": "1"})[0], 404)      # só existe no modo demo


class VidroEAbertura(unittest.TestCase):
    """Transparência dos painéis e o vigia que abre o app junto com o LoL."""
    def test_transparencia_tem_limite(self):
        from fita.config import Config
        c = Config()
        self.assertEqual(c["hud_glass"], 34)
        for pedido, fica in ((60, 60), ("12", 12), (120, 90), (-5, 0)):
            c.update({"hud_glass": pedido})
            self.assertEqual(c["hud_glass"], fica)
        with self.assertRaises(ValueError):
            c.update({"hud_glass": "muito"})
        c.update({"hud_glass": 34})

    def test_painel_recebe_a_transparencia(self):
        import inspect
        from fita import panels
        self.assertIn('"glass": c["hud_glass"]', inspect.getsource(panels.view))

    def test_vigia_so_no_executavel(self):
        from fita import together
        self.assertIsNone(together.state())                    # rodando pelo Python, não tem o que vigiar
        with self.assertRaises(RuntimeError):
            together.enable()
        together.disable()
        together.wake()


if __name__ == "__main__":
    unittest.main()
