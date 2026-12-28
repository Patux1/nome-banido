"""Todas as partidas da conta, de qualquer modo: o que entra na lista, em que filtro, e o que não pode vazar para o coach.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import board, cards, config, demo, ladder
from fita.client import ClientClosed, ClientError
from fita.config import Config
from fita.db import DB
from fita.service import Service

DAY, NOW = 86400, int(time.time())
n_ = iter(range(1, 10 ** 6))


def whole(queue, mode="CLASSIC", ago=1.0, champ=103, win=True, gid=None, **stats):
    """A partida inteira, com todo mundo, como o cliente manda quando se pede uma só."""
    g = demo.scoreboard(gid or 5000 + next(n_), queue, mode, round((NOW - ago * DAY) * 1000), champ, win)
    g["participants"][0]["stats"].update(stats)
    return g


def brief(g):
    """A mesma partida na lista do histórico, onde só vem a linha de quem está na conta."""
    me = next((i["participantId"] for i in g["participantIdentities"] if i["player"]["puuid"] == "eu"), 1)
    return dict(g, **{k: [x for x in g[k] if x["participantId"] == me] for k in ("participants", "participantIdentities")})


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, queues=[420, 440], weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"mural-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.db = self.s.db
        self.db.set("owner", "eu")

    def keep(self, *games, who="eu"):
        board.keep(self.db, who, [brief(g) for g in games])

    def ids(self, kind="", **kw):
        return [r["id"] for r in board.view(self.s, kind, **kw)["rows"]]


class Lista(Base):
    def test_cada_fila_no_seu_filtro(self):
        for queue, mode, kind, name in ((420, "CLASSIC", "solo", "Solo/duo"), (440, "CLASSIC", "flex", "Flex"), (400, "CLASSIC", "normal", "Normal"), (430, "CLASSIC", "normal", "Escolha às Cegas"),
                                        (480, "SWIFTPLAY", "normal", "Jogo Dinâmico"), (490, "CLASSIC", "normal", "Jogo Rápido"), (700, "CLASSIC", "clash", "Clash"), (450, "ARAM", "aram", "ARAM"), (100, "ARAM", "aram", "ARAM"),
                                        (2400, "KIWI", "caos", "ARAM: Desordem"), (1700, "CHERRY", "arena", "Arena"), (900, "URF", "urf", "URF"), (890, "CLASSIC", "bots", "Contra bots"), (0, "CLASSIC", "outros", "Personalizada"),
                                        (1300, "NEXUSBLITZ", "outros", "Blitz do Nexus"),
                                        (3140, "PRACTICETOOL", "treino", "Modo de Treino"), (3100, "CLASSIC", "outros", "Outro modo"), (9999, "INVENTADO", "outros", "Outro modo")):
            self.assertEqual((board.kind(queue, mode), board.title(queue, mode)), (kind, name), queue)
        self.assertEqual(board.title(9999, "INVENTADO", {"9999": "Festa do Poro"}), "Festa do Poro")            # o nome que o cliente dá vale mais que nada

    def test_campeao_do_classico_e_o_mesmo_de_sempre(self):
        self.assertEqual([board.score({"championId": c, "stats": {}})["champ"] for c in (60103, 103, None)], [103, 103, 0])

    def test_o_que_a_riot_nao_quer_em_app_nao_aparece(self):
        """Treta e Clássico: partida nova não entra, e a que a versão anterior guardou segue no banco, sem aparecer na lista, no filtro, nas contas nem no placar."""
        a, b, c = whole(450, "ARAM", 1), whole(4300, "JADE", 2), whole(2300, "BRAWL", 3)
        self.keep(a, b, c)
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM board")["n"], 1)
        old = whole(2450, "KIWI_JADE", 4)
        with mock.patch.object(board.modes, "BARRED", ()):
            self.keep(old, b)
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM board")["n"], 3)
        v = board.view(self.s)
        self.assertEqual(([r["id"] for r in v["rows"]], v["total"], v["sum"]["n"], [k for k, _, _ in v["kinds"]]), ([f"BR1_{a['gameId']}"], 1, 1, ["aram"]))
        with self.assertRaises(KeyError):
            board.game(self.s, f"BR1_{old['gameId']}")
        tale = {"champ": 103, "kind": "outros", "name": "Treta", "win": True, "place": None, "kda": [9, 1, 3], "high": [{"score": 80, "at": [60], "t": 60, "title": "Abate triplo", "text": "", "grade": "S"}]}
        for n, (kind, name) in enumerate((("outros", "Treta"), ("classico", "5v5"), ("caos", "ARAM: Desordem Raiz"), ("caos", "ARAM: Desordem"))):
            self.db.run("INSERT INTO plays(who,match_id,ts,data) VALUES(?,?,?,?)", "eu", f"BR1_{n}", 1000 + n, json.dumps(dict(tale, kind=kind, name=name)))
        self.assertEqual([h["match"] for h in self.s.highlights()], ["BR1_3"])

    def test_o_modo_do_desordem(self):
        self.assertEqual(cards.MODE, "KIWI")

    def test_filtro_contagem_e_ordem(self):
        a, b, c, d, e = whole(450, "ARAM", 1), whole(420, ago=2), whole(400, ago=3), whole(450, "ARAM", 4), whole(2400, "KIWI", 5)
        self.keep(c, a, e, d, b)
        v = board.view(self.s)
        self.assertEqual([r["id"] for r in v["rows"]], [f"BR1_{g['gameId']}" for g in (a, b, c, d, e)])            # da mais nova para a mais velha
        self.assertEqual((v["kinds"], v["total"], v["of"]), ([["solo", "Solo/duo", 1], ["normal", "Normal", 1], ["aram", "ARAM", 2], ["caos", "ARAM: Desordem", 1]], 5, 5))
        self.assertEqual(self.ids("aram"), [f"BR1_{a['gameId']}", f"BR1_{d['gameId']}"])
        v = board.view(self.s, "aram", 1)
        self.assertEqual((v["kind"], v["total"], v["of"], len(v["rows"])), ("aram", 5, 2, 1))
        self.assertEqual((board.view(self.s, "urf")["kind"], board.view(self.s, "xyz")["of"]), ("", 5))                 # filtro que ficou sem partida volta para todas

    def test_a_linha_traz_o_placar(self):
        g = whole(450, "ARAM", 1, champ=222, win=False, kills=7, deaths=9, assists=21, totalMinionsKilled=40, neutralMinionsKilled=2, totalDamageDealtToChampions=31234)
        self.keep(g)
        r = board.view(self.s)["rows"][0]
        self.assertEqual((r["champ"], r["win"], r["kda"], r["cs"], r["dmg"], r["duration"], r["name"], r["deep"], r["early"], r["place"], len(r["items"])),
                         (222, False, [7, 9, 21], 42, 31234, g["gameDuration"], "ARAM", False, False, None, 7))

    def test_resumo_deixa_a_refeita_de_fora(self):
        self.keep(whole(450, "ARAM", 1, kills=10, deaths=4, assists=6), whole(450, "ARAM", 2, win=False, kills=2, deaths=6, assists=4), whole(450, "ARAM", 3, champ=61, kills=1, deaths=2, assists=3),
                  dict(whole(450, "ARAM", 4, kills=0), gameDuration=100), whole(450, "ARAM", 5, win=False, kills=0, gameEndedInEarlySurrender=True))
        v = board.view(self.s)
        self.assertEqual((v["total"], v["sum"]["n"], v["sum"]["wins"], v["sum"]["kda"], v["sum"]["champs"]), (5, 3, 2, [13, 12, 13], [[103, 2, 1], [61, 1, 1]]))
        self.assertEqual([r["early"] for r in v["rows"]], [False, False, False, True, True])
        self.db.run("DELETE FROM board WHERE early=0")
        self.assertIsNone(board.view(self.s)["sum"])                               # só sobrou refeita: não há média nenhuma

    def test_a_mesma_partida_entra_uma_vez_e_cada_conta_ve_a_sua(self):
        g, h = whole(450, "ARAM", 1), whole(420, ago=2)
        self.keep(g, h); self.keep(g)
        self.keep(whole(400, ago=1), who="amiga")
        self.assertEqual((board.view(self.s)["total"], board.newest(self.db, "eu")["queue"], board.newest(self.db, "amiga")["queue"], board.newest(self.db, "ninguém")), (2, 450, 400, None))
        self.db.set("owner", "amiga")
        self.assertEqual([k for k, *_ in board.view(self.s)["kinds"]], ["normal"])

    def test_linha_quebrada_nao_derruba_as_outras(self):
        g = whole(450, "ARAM", 1)
        board.keep(self.db, "eu", [{"gameId": 1}, {"gameId": 2, "gameCreation": 5, "participants": []}, {"gameId": 3, "gameCreation": 5, "participants": [{"participantId": 1, "stats": {}}]},
                                   dict(brief(whole(450, "ARAM", 1)), gameId=0), dict(brief(whole(450, "ARAM", 1)), participants=["x"]), dict(brief(whole(450, "ARAM", 1)), gameDuration="longa"),
                                   brief(g), whole(420, ago=3)])               # a última veio com os dez
        self.assertEqual(board.view(self.s)["total"], 2)
        self.assertEqual({r["champ"] for r in board.view(self.s)["rows"]}, {103})

    def test_arena_mostra_o_lugar(self):
        self.keep(whole(1700, "CHERRY", 1, subteamPlacement=3, win=True), whole(1700, "CHERRY", 2, win=False, subteamPlacement=7))
        self.assertEqual([(r["place"], r["win"]) for r in board.view(self.s)["rows"]], [(3, True), (7, False)])

    def test_normal_sem_analise_oferece_o_coach(self):
        self.keep(whole(480, "SWIFTPLAY", 1))
        self.assertFalse(board.view(self.s, "normal")["plain"])                     # o Jogo Dinâmico tem outras regras, e o coach não serve para ele
        self.keep(whole(400, ago=2))
        self.assertTrue(board.view(self.s, "normal")["plain"])
        self.assertFalse(board.view(self.s)["plain"])


class Cartas(Base):
    def test_cartas_do_caos_e_da_arena_com_o_tier_do_modo(self):
        self.s.cards.pull()
        l = [i for l in demo.CARDS.values() for i, _ in l][:3]
        self.keep(whole(2400, "KIWI", 1, playerAugment1=l[0], playerAugment2=l[1], playerAugment3=l[2], playerAugment4=99999))
        got = board.view(self.s)["rows"][0]["cards"]
        self.assertEqual(([c["id"] for c in got], all(c["name"] and c["tier"] in tuple("SABCD") for c in got)), (l, True))         # a que ninguém conhece fica de fora
        names, tiers = self.db.get("cartas_nomes"), {i: t for i, (t, _, _) in self.s.arena.places(103).items()}
        self.db.set("cartas_nomes", dict(names, arena=dict(names["arena"], **{"998": ["Carta nova", "New one", "x.png", "ouro"]})))
        self.s.cards._arena = None                                          # o app só relê os nomes quando baixa a tabela
        mine = next(i for i in tiers if 0 < i < 900)
        self.keep(whole(1700, "CHERRY", 2, playerAugment1=mine, playerAugment2=998, playerAugment3=999))
        got = board.view(self.s, "arena")["rows"][0]["cards"]
        self.assertEqual([(c["id"], c["tier"]) for c in got], [(mine, tiers[mine]), (998, None)])        # a que ninguém conhece fica de fora, e a que é nova vem sem letra

    def test_nome_da_arena_nao_confunde_o_olho(self):
        """A Arena tem cartas com o mesmo nome. Elas ficam guardadas à parte, fora do índice que lê a tela."""
        real = demo.fake_cards
        self.s.cards.get = lambda url: [*real(url), {"id": 45, "nameTRA": "Saque sua Espada", "rarity": "kGold", "augmentSmallIconPath": "/lol-game-data/assets/ASSETS/a.png"}] if "cherry" in url else real(url)
        self.s.cards.pull()
        self.assertEqual((self.db.get("cartas_nomes")["arena"]["45"][0], "45" in self.s.cards.named), ("Saque sua Espada", False))
        self.assertNotIn(45, [i for l in self.s.cards.index().values() for i in l])

    def test_sem_os_nomes_a_linha_sai_sem_cartas(self):
        self.keep(whole(2400, "KIWI", 1))
        self.assertEqual(board.view(self.s)["rows"][0]["cards"], [])


class Placar(Base):
    def client(self, *games, closed=False):
        by, self.asked = {g["gameId"]: g for g in games}, []

        def get(path):
            self.asked.append(path)
            if closed:
                raise ClientClosed()
            gid = int(path.rsplit("/", 1)[1])
            if gid not in by:
                raise ClientError("not-found")
            return by[gid]
        return SimpleNamespace(get=get, is_open=lambda: not closed)

    def test_os_dez_com_o_seu_time_na_frente(self):
        g = whole(450, "ARAM", 1, win=False)
        g["participants"][0]["teamId"], g["participants"][5]["teamId"] = 200, 100                       # você do lado vermelho
        self.keep(g)
        self.s.client = self.client(g)
        d = board.game(self.s, f"BR1_{g['gameId']}")
        self.assertEqual(([len(t["players"]) for t in d["teams"]], [t["ours"] for t in d["teams"]], d["why"], d["deep"]), ([5, 5], [True, False], None, False))
        self.assertEqual([p["who"] for t in d["teams"] for p in t["players"] if p["me"]], ["Demo"])
        self.assertEqual(d["teams"][0]["kills"], sum(p["kda"][0] for p in d["teams"][0]["players"]))
        board.game(self.s, f"BR1_{g['gameId']}")
        self.assertEqual(len(self.asked), 1)                                         # pede uma vez só, e depois sai do que ficou guardado
        self.s.client = self.client(closed=True)
        self.assertEqual(len(board.game(self.s, f"BR1_{g['gameId']}")["teams"]), 2)

    def test_arena_pela_colocacao(self):
        g = whole(1700, "CHERRY", 1, win=True)
        self.keep(g)
        self.s.client = self.client(g)
        d = board.game(self.s, f"BR1_{g['gameId']}")
        self.assertEqual(([t["place"] for t in d["teams"]], {len(t["players"]) for t in d["teams"]}, sum(t["ours"] for t in d["teams"])), (list(range(1, 9)), {2}, 1))
        self.assertEqual(next(t["place"] for t in d["teams"] if t["ours"]), d["place"])

    def test_cliente_fechado_ainda_mostra_a_sua_linha(self):
        g = whole(450, "ARAM", 1, kills=9)
        self.keep(g)
        self.s.client = self.client(closed=True)
        d = board.game(self.s, f"BR1_{g['gameId']}")
        self.assertEqual((d["teams"], d["kda"][0], d["name"]), ([], 9, "ARAM"))
        self.assertIn("Abra o cliente do LoL", d["why"])
        self.s.client = self.client()                                                # aberto, mas ele não tem mais essa
        self.assertIn("not-found", board.game(self.s, f"BR1_{g['gameId']}")["why"])
        self.s.client = self.client(g)
        self.assertEqual(len(board.game(self.s, f"BR1_{g['gameId']}")["teams"]), 2)   # a falha não ficou guardada

    def test_partida_de_ninguem(self):
        self.keep(whole(450, "ARAM", 1, gid=77), who="amiga")
        for mid in ("BR1_77", "BR1_1", "", "x"):
            with self.assertRaises(KeyError):
                board.game(self.s, mid)


class ComOCoach(Base):
    """Com partidas analisadas de verdade: a lista junta as duas coisas, e o coach continua vendo só as dele."""
    def setUp(self):
        super().setUp()
        self.assertIsNone(self.s.run_now("sync"))

    def test_analisadas_entram_mesmo_sem_placar_guardado(self):
        n = self.db.one("SELECT COUNT(*) n FROM mine")["n"]
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM board")["n"], 0)          # este cliente manda a lista sem os números
        v = board.view(self.s, size=500)
        self.assertEqual((v["total"], v["kinds"], all(r["deep"] for r in v["rows"])), (n, [["solo", "Solo/duo", n]], True))
        mid = v["rows"][0]["id"]
        rep = self.s.report(mid)
        self.assertEqual((v["rows"][0]["kda"], v["rows"][0]["cs"]), (list(rep["kda"]), rep["cs"]))
        full = self.s.client.get(f"/lol-match-history/v1/games/{mid[4:]}")
        self.keep(full)                                                               # e quando o placar chega, a partida não aparece duas vezes
        v = board.view(self.s, size=500)
        self.assertEqual((v["total"], v["rows"][0]["id"], v["rows"][0]["deep"], v["rows"][0]["kda"]), (n, mid, True, list(rep["kda"])))

    def test_placar_da_analisada_sem_o_cliente(self):
        mid = board.view(self.s)["rows"][0]["id"]
        d = board.game(self.s, mid)
        self.assertEqual((d["deep"], [len(t["players"]) for t in d["teams"]], d["teams"][0]["ours"], d["dmg"] > 0), (True, [5, 5], True, True))
        with mock.patch.object(self.s, "client", SimpleNamespace(get=mock.Mock(side_effect=ClientClosed()), is_open=lambda: False)):
            e = board.game(self.s, mid)
        self.assertEqual(([[(p["champ"], p["kda"], p["dmg"]) for p in t["players"]] for t in e["teams"]], e["why"]), ([[(p["champ"], p["kda"], p["dmg"]) for p in t["players"]] for t in d["teams"]], None))


class Historico(Base):
    def feed(self, games, size=20):
        l = sorted(games, key=lambda g: -g["gameCreation"])
        for i in range(0, len(l), size):
            yield [brief(g) for g in l[i:i + size]]

    def test_ranqueada_vai_para_os_dois_lados(self):
        ladder.keep(self.db, "eu", [brief(g) for g in (whole(420, ago=1), whole(450, "ARAM", 2), whole(2400, "KIWI", 3), whole(440, ago=4))])
        self.assertEqual((self.db.one("SELECT COUNT(*) n FROM games")["n"], self.db.one("SELECT COUNT(*) n FROM board")["n"]), (2, 4))

    def test_le_ate_um_ano_antes_sem_misturar_temporadas(self):
        since = ladder.floor()
        at = lambda ts, q=420, m="CLASSIC": dict(whole(q, m), gameCreation=ts * 1000)
        now, last, older = [at(NOW - k * 3600) for k in range(1, 21)], [at(since - k * 5 * DAY, *((450, "ARAM") if k % 2 else (420, "CLASSIC"))) for k in range(1, 61)], [at(since - 366 * DAY - k * DAY) for k in range(1, 41)]
        read = []

        def blocks(most):
            for b in self.feed([*now, *last, *older]):
                read.append(len(b))
                yield b
        with mock.patch.object(self.s.client, "blocks", side_effect=blocks), mock.patch.object(self.s.gg, "near", return_value=[]):
            ladder.climb(self.s)
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM board")["n"], 100)          # as 20 de agora, as 60 da temporada passada e o bloco em que o ano acabou
        self.assertEqual(len(read), 5)
        n = self.db.one("SELECT COUNT(*) n FROM games WHERE ts<?", since)["n"]
        self.assertLessEqual(n, 20)                                                      # só o bloco da virada traz ranqueada da temporada passada, e o gráfico já corta por data
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM games WHERE ts>=?", since)["n"], 20)

    def test_reler_nao_perde_o_elo_de_antes_do_app(self):
        """O OP.GG só guarda as vinte últimas. Pedir de novo depois de uns dias apagaria os pontos de antes do app."""
        self.db.set("climb:eu", {"v": ladder.SCAN - 1, "since": ladder.floor(), "at": 1, "near": 12})
        self.db.run("INSERT INTO elo(who,queue,ts,src,tier,div,lp,wins,losses) VALUES('eu','RANKED_SOLO_5x5',1000,'jogo','GOLD','II',40,5,5)")
        with mock.patch.object(self.s.client, "blocks", side_effect=lambda most: iter(())), mock.patch.object(self.s.gg, "near") as asked:
            ladder.climb(self.s)
        self.assertEqual((asked.called, self.db.get("climb:eu")["near"], self.db.get("climb:eu")["v"], ladder.read(self.db, "eu", near=True)), (False, 12, ladder.SCAN, True))
        self.assertEqual(ladder.settle(self.db, "eu", [])[0], 0)
        self.assertEqual(self.db.one("SELECT COUNT(*) n FROM elo WHERE src='jogo'")["n"], 1)

    def test_nome_de_modo_novo_sai_do_cliente(self):
        self.keep(whole(1020, "ONEFORALL", 1), whole(4321, "RUBY", 2), whole(0, "CLASSIC", 3), whole(450, "ARAM", 4))
        for answer, name in (([{"id": 1020, "name": "ofa", "description": "Um por Todos"}, {"id": "4321", "shortName": " Modo Novo "}, {"id": 450, "name": "Nada"}], "Um por Todos"),
                             ({"1020": {"description": "", "shortName": "", "name": "Um por Todos"}, "4321": {"name": "Modo Novo"}}, "Um por Todos")):
            self.db.run("DELETE FROM kv WHERE k='queue_names'")
            with mock.patch.object(self.s.client, "get", return_value=answer) as get:
                board.learn(self.s); board.learn(self.s)
            self.assertEqual((get.call_count, self.db.get("queue_names")), (1, {"1020": name, "4321": "Modo Novo"}))
        self.assertEqual([r["name"] for r in board.view(self.s)["rows"]], ["Um por Todos", "Modo Novo", "Personalizada", "ARAM"])

    def test_cliente_que_nao_sabe_o_nome(self):
        self.keep(whole(4321, "INVENTADO", 1))
        with mock.patch.object(self.s.client, "get", side_effect=ClientError("not-found")) as get:
            board.learn(self.s)
        self.assertEqual((get.call_count, board.view(self.s)["rows"][0]["name"]), (2, "Outro modo"))


class DepoisDaPartida(Base):
    def after(self, arrive, skipped=()):
        """Roda a espera de verdade, sem o tempo. `arrive`: o que cada tentativa traz."""
        tries = []

        def sync(kind):
            tries.append(kind)
            if len(tries) <= len(arrive) and arrive[len(tries) - 1]:
                self.keep(arrive[len(tries) - 1])
                self.db.set("skipped", list(skipped))
        with mock.patch.object(self.s, "run_now", side_effect=sync), mock.patch("fita.service.time.sleep"):
            self.s.after_game()
            self.s.after.join(10)
        return len(tries)

    def test_aram_entra_e_a_espera_acaba(self):
        self.keep(whole(420, ago=1))
        self.assertEqual(self.after([None, whole(450, "ARAM", 0)]), 2)
        self.assertIsNone(self.s.done)                                                # nada para analisar: nenhuma tela abre sozinha

    def test_ranqueada_espera_a_analise(self):
        self.assertEqual(self.after([whole(420, ago=0)]), 8)                           # o placar chegou, mas a linha do tempo ainda não: continua tentando

    def test_ranqueada_refeita_nao_prende(self):
        self.assertEqual(self.after([whole(420, ago=0, gid=88)], ["BR1_88"]), 1)


class ListaParada(Base):
    """No PC dele, uma em cada cinco partidas só apareceu na lista do cliente quando a seguinte terminou: a análise e os clipes atrasavam de 31 a 46 minutos.
    Pelo número, a partida já está pronta."""
    NEW = 9000001

    def setUp(self):
        super().setUp()
        self.assertIsNone(self.s.run_now("sync"))
        self.c, self.n = self.s.client, self.db.one("SELECT COUNT(*) n FROM mine")["n"]
        real, self.asked, self.ready = self.c.get, [], True
        self.c.games[self.NEW] = (int(time.time() * 1000) - 2400_000, 103, "MIDDLE")

        def get(path):
            self.asked.append(path)
            if str(self.NEW) in path and not self.ready:
                raise ClientError("not-found")
            d = real(path)
            if "/matches?" in path:                                # a lista ficou parada
                d["games"]["games"] = [g for g in d["games"]["games"] if g["gameId"] != self.NEW]
            return d
        self.c.get = get
        self.play = lambda gid=self.NEW, ago=0: self.db.set("playing", [[gid, int(time.time()) - ago, "eu"]])
        self.have = lambda: self.db.one("SELECT 1 FROM mine WHERE match_id=?", f"BR1_{self.NEW}") is not None

    def test_vem_pelo_numero(self):
        self.s.run_now("sync")
        self.assertFalse(self.have() or any(str(self.NEW) in p for p in self.asked))           # sem saber o número, só resta esperar a lista
        self.play()
        self.ready = False
        self.assertIsNone(self.s.run_now("sync"))
        self.assertEqual((self.have(), self.s.unseen()), (False, [self.NEW]))                  # acabou agora: nem pelo número ainda
        self.ready = True
        self.assertIsNone(self.s.run_now("sync"))
        self.assertEqual((self.have(), self.s.unseen(), self.db.one("SELECT COUNT(*) n FROM mine")["n"]), (True, [], self.n + 1))
        r = self.db.one("SELECT who, champ, win, k FROM board WHERE match_id=?", f"BR1_{self.NEW}")
        self.assertEqual((r["who"], r["champ"], r["k"]), ("eu", 103, self.s.report(f"BR1_{self.NEW}")["kda"][0]))                 # a linha é a dele, e não a do primeiro dos dez
        self.asked.clear()
        self.s.run_now("sync")
        self.assertFalse([p for p in self.asked if str(self.NEW) in p])                        # e não pergunta de novo

    def test_o_que_ainda_falta(self):
        s = self.s
        self.assertEqual(s.unseen(), [])
        self.play(9000000)
        self.assertEqual(s.unseen(), [9000000])                                                  # analisada, mas sem o placar
        self.keep(whole(420, ago=1, gid=9000000))
        self.assertEqual(s.unseen(), [])
        self.play()
        self.keep(whole(420, ago=0, gid=self.NEW))
        self.assertEqual(s.unseen(), [self.NEW])                                                 # o placar chegou, a análise não
        self.db.set("skipped", [f"BR1_{self.NEW}"])
        self.assertEqual(s.unseen(), [])
        self.play(55, 5 * 3600)
        self.assertEqual(s.unseen(), [])                                                        # faz tempo demais
        self.play(56)
        self.keep(whole(450, "ARAM", 0, gid=56))
        self.assertEqual(s.unseen(), [])
        self.play(57)
        self.keep(whole(420, ago=0, gid=157), who="amiga")
        self.assertEqual(s.unseen(), [57])
        self.db.set("playing", [58, int(time.time())])
        self.assertEqual(s.unseen(), [58])                                                     # como a 1.1.21 guardava
        self.db.set("owner", "amiga")
        self.play(59)
        self.assertEqual(s.unseen(), [])                                                       # partida de uma conta não se procura na outra
        self.db.set("owner", "eu")

    def test_entrou_em_outra_antes_de_a_anterior_acabar(self):
        """Foi assim numa Arena de verdade: ele caiu aos 17 minutos, entrou em outra partida dois minutos depois, e a primeira ainda não tinha acabado para os outros."""
        real = self.c.get

        def get(path):
            if "9000002" in path:
                raise ClientError("not-found")
            return real(path)
        self.c.get = get
        for gid in (self.NEW, self.NEW, 9000002):
            with mock.patch.object(self.c, "playing", return_value=gid):
                self.assertTrue(self.s.note_game())
        self.ready = False
        self.assertIsNone(self.s.run_now("sync"))
        self.assertEqual((self.have(), self.s.unseen()), (False, [9000002, self.NEW]))
        self.ready = True
        self.assertIsNone(self.s.run_now("sync"))
        self.assertEqual((self.have(), self.s.unseen()), (True, [9000002]))
        for gid in range(1, 9):
            with mock.patch.object(self.c, "playing", return_value=gid):
                self.s.note_game()
        self.assertEqual([g for g, *_ in self.s.opened()], [8, 7, 6, 5, 4])

    def test_guarda_o_numero_da_partida(self):
        d, ids = self.s.draft, iter([0, 0, 4321, 5])
        with mock.patch.object(self.c, "playing", side_effect=lambda: next(ids)) as ask:
            self.c.stage = "InProgress"
            for _ in range(6):
                d.step()
            self.assertEqual((ask.call_count, self.db.get("playing")[0][0]), (3, 4321))           # pergunta até o cliente dizer, e para
            self.c.stage = "Lobby"
            d.step()
            self.c.stage = "InProgress"
            d.step()
            self.assertEqual(self.db.get("playing")[0][0], 5)
        with mock.patch.object(self.c, "playing", return_value=0) as ask:
            self.c.stage = "Lobby"
            d.step()
            self.c.stage = "InProgress"
            for _ in range(40):
                d.step()
            self.assertEqual((ask.call_count, self.db.get("playing")[0][0]), (21, 5))             # treino sem número: desiste
        for got, want in ({"gameData": {"gameId": 77}}, 77), ({"gameData": None}, 0), (None, 0), ({"gameData": {"gameId": "x"}}, 0):
            with mock.patch.object(self.c, "get", return_value=got):
                self.assertEqual(self.c.playing(), want)

    def test_app_fechado_logo_depois_da_partida(self):
        s, nap = self.s, time.sleep
        with mock.patch.object(s, "auto_coach", return_value=True) as ai, mock.patch("fita.service.time.sleep", side_effect=lambda t: nap(min(t, .01))):          # sem a soneca de verdade, a sincronização não teria vez
            s.resume()
            self.assertIsNone(s.after)                                                         # não havia partida nenhuma
            self.play()
            s.resume()
            s.after.join(60)
            self.assertEqual((self.have(), s.done and s.done["id"], ai.call_count), (True, f"BR1_{self.NEW}", 1))
            s.resume()                                                                         # a partida já está toda aqui: só falta o parecer
            s.after.join(20)
            self.assertEqual(ai.call_count, 2)


class PelaTela(unittest.TestCase):
    """O caminho inteiro no modo demo, do servidor ao que a tela recebe."""
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app.App(True)
        cls.app._demo()

    def get(self, path):
        from urllib.parse import parse_qs, urlparse
        u = urlparse(path)
        return self.app.get(u.path, parse_qs(u.query))

    def test_filtra_e_abre_cada_uma(self):
        d = self.get("/api/board?n=500")
        self.assertEqual(sum(n for *_, n in d["kinds"]), d["total"])
        self.assertTrue({"solo", "normal", "aram", "caos", "arena", "urf", "bots", "outros"} <= {k for k, *_ in d["kinds"]})
        self.assertEqual(self.get("/api/state")["board"], self.app.db.one("SELECT COUNT(*) n FROM board")["n"])
        for k, t, n in d["kinds"]:
            v = self.get(f"/api/board?kind={k}&n=500")
            self.assertEqual((v["kind"], len(v["rows"]), {r["kind"] for r in v["rows"]}), (k, n, {k}), t)
            for r in v["rows"]:
                g = self.get("/api/board/game?id=" + r["id"])
                self.assertTrue(len(g["teams"]) == (8 if k == "arena" else 2) and sum(p["me"] for t in g["teams"] for p in t["players"]) == 1, r["id"])
        self.assertEqual({r["name"] for r in self.get("/api/board?kind=outros")["rows"]}, {"Um por Todos", "Personalizada"})

    def test_nada_disso_chega_ao_coach(self):
        see = lambda: {p: json.dumps(self.get(p), sort_keys=True, default=str) for p in ("/api/style", "/api/macro", "/api/matches", "/api/sevens", "/api/elo", "/api/highlights?last=10")}
        was = see()
        board.keep(self.app.db, "eu", [brief(whole(q, m, .001 * k, champ=222, win=False, deaths=20, gid=600 + k)) for k, (q, m) in enumerate([(450, "ARAM"), (2400, "KIWI"), (400, "CLASSIC"), (1700, "CHERRY")] * 5)])
        try:
            self.assertEqual(self.get("/api/board?n=20")["rows"][0]["champ"], 222)
            self.assertEqual(see(), was)
        finally:
            self.app.db.run("DELETE FROM board WHERE match_id LIKE 'BR1_6__'")

    def test_quantidade_tem_limite(self):
        self.assertEqual([len(self.get("/api/board" + q)["rows"]) for q in ("", "?n=1", "?n=abc", "?n=12")], [40, 10, 40, 12])


if __name__ == "__main__":
    unittest.main()
