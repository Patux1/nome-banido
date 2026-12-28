"""O ano no Início: o calendário, a hora em que você joga melhor, com quem você ganha e a busca de quem jogou com você.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import random
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import board, config, demo, year
from fita.client import ClientClosed, ClientError
from fita.config import Config
from fita.db import DB, pack, unpack
from fita.service import Service

n_ = iter(range(1, 10 ** 6))
ROOT = Path(__file__).resolve().parents[1]
ms = lambda d: int(d.timestamp() * 1000)


class Dias(unittest.TestCase):
    def test_a_grade(self):
        for today in (date(2026, 12, 27), date(2026, 12, 26), date(2027, 1, 1), date(2028, 2, 29)):          # domingo, sábado, sexta e ano bissexto
            at = lambda back, hour=12: ms(datetime(today.year, today.month, today.day, hour) - timedelta(days=back))
            v = year.days([{"ts": at(0), "win": 1}, {"ts": at(0, 23), "win": 0}, {"ts": at(0, 0), "win": 1}, {"ts": at(9), "win": 0}, {"ts": at(400), "win": 1}], today)
            start = date.fromisoformat(v["from"])
            self.assertEqual((start.weekday(), v["to"]), (6, today.isoformat()))
            self.assertTrue(25 * 7 <= (today - start).days < 26 * 7)
            self.assertEqual(v["days"], [[(today - timedelta(days=9)).isoformat(), 0, 1], [today.isoformat(), 2, 1]])

    def test_o_primeiro_dia_da_grade_entra(self):
        today = date(2026, 12, 23)
        start = date.fromisoformat(year.days([], today)["from"])
        inside, out = datetime(start.year, start.month, start.day, 0, 5), datetime(start.year, start.month, start.day, 0, 5) - timedelta(minutes=10)
        self.assertEqual(year.days([{"ts": ms(inside), "win": 1}, {"ts": ms(out), "win": 1}], today)["days"], [[start.isoformat(), 1, 0]])


def played(n, chance, seed, hours=(0, 1, 14, 18, 19, 20, 21, 22, 23)):
    """Um histórico inventado: `chance(hora)` é a chance de vencer nela."""
    r, out = random.Random(seed), []
    for i in range(n):
        h = r.choice(hours)
        out.append({"ts": ms(datetime(2026, 11, 1 + i % 28, h, r.randrange(60))), "win": r.random() < chance(h)})
    return out


class Horas(unittest.TestCase):
    def test_pouca_partida_nao_diz_nada(self):
        v = year.hours(played(year.FEW - 1, lambda h: h > 19, 1))
        self.assertEqual((v["few"], v["best"], v["worst"]), (True, None, None))

    def test_acha_a_hora_boa_e_a_ruim(self):
        v = year.hours(played(300, lambda h: .72 if 20 <= h <= 22 else .25 if h <= 1 else .5, 3))
        self.assertIsNotNone(v["best"])
        self.assertIsNotNone(v["worst"])
        self.assertTrue(18 <= v["best"]["from"] <= 20 and v["best"]["w"] / v["best"]["n"] > .6, v["best"])
        self.assertTrue(v["worst"]["from"] in (23, 0) and v["worst"]["to"] == 2 and v["worst"]["w"] / v["worst"]["n"] < .4, v["worst"])      # das 2h em diante não tem partida: a frase para ali

    def test_sorte_nao_vira_conselho(self):
        """Oitenta jogadores que vencem metade em qualquer hora: quase ninguém pode ouvir que joga melhor num horário."""
        got = [year.hours(played(200, lambda h: .5, 1000 + s)) for s in range(80)]
        self.assertLessEqual(sum(v["best"] is not None for v in got), 9)
        self.assertLessEqual(sum(v["worst"] is not None for v in got), 9)

    def test_a_mesma_conta_da_a_mesma_resposta(self):
        l = played(150, lambda h: .6 if h > 19 else .45, 9)
        self.assertEqual(year.hours(l), year.hours(l))

    def test_as_palavras(self):
        self.assertEqual([f"{year._start(a)} {year._end(b)}" for a, b in ((20, 23), (22, 1), (0, 3), (1, 4), (12, 15), (9, 12), (21, 0))],
                         ["das 20h às 23h", "das 22h à 1h", "da meia-noite às 3h", "da 1h às 4h", "do meio-dia às 15h", "das 9h ao meio-dia", "das 21h à meia-noite"])

    def test_so_vitorias_ou_so_derrotas(self):
        for win in (True, False):
            v = year.hours([dict(r, win=win) for r in played(60, lambda h: 1, 5)])
            self.assertEqual((v["best"], v["worst"], v["few"]), (None, None, False))
        self.assertEqual(sum(p["n"] for p in v["parts"]), 60)


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, queues=[420, 440], weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"ano-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.db = self.s.db
        self.db.set("owner", "eu")

    def add(self, win=True, ago=1., queue=420, mode="CLASSIC", friends=(), foes=(), full=True, **more):
        """Guarda uma partida. `friends` entram no seu time, no lugar de quem estava: (nome, id)."""
        g = demo.scoreboard(80000 + next(n_), queue, mode, round((time.time() - ago * 86400) * 1000), 103, win)
        g.update(more)
        ids = g["participantIdentities"]
        for n, (name, i) in enumerate(friends):
            ids[n + 1]["player"].update(gameName=name, puuid=i)
        for n, (name, i) in enumerate(foes):
            ids[n + 6]["player"].update(gameName=name, puuid=i)
        board.keep(self.db, "eu", [dict(g, participants=g["participants"][:1], participantIdentities=ids[:1])])
        mid = f"BR1_{g['gameId']}"
        if full:
            with mock.patch.object(self.s.client, "get", lambda path: g):
                self.db.run("UPDATE board SET more=? WHERE match_id=?", pack(board.whole(self.s.client, mid, "eu")), mid)
        return mid

    def mates(self):
        return year.mates(self.s, year.rows(self.s))


class Duplas(Base):
    def test_quem_se_repete_e_quem_e_so_a_fila(self):
        for n in range(8):
            self.add(win=n < 6, ago=n + 1, friends=[("Capivara", "c1")])
        for n in range(6):
            self.add(win=n < 2, ago=n + 20)
        self.add(win=True, ago=40, friends=[("Visita", "v1")])
        m = self.mates()
        self.assertEqual([(r["name"], r["n"], r["w"]) for r in m["rows"]], [("Capivara", 8, 6)])
        self.assertEqual((m["alone"], m["read"]), ({"n": 7, "w": 3}, [15, 15]))

    def test_rival_que_se_repete_nao_e_dupla(self):
        for n in range(6):
            self.add(ago=n + 1, foes=[("Sempre Contra", "z9")])
        self.assertEqual(self.mates()["rows"], [])

    def test_trocou_de_nome_continua_a_mesma_pessoa(self):
        for n in range(6):
            self.add(ago=n + 1, friends=[("Nome Novo" if n < 2 else "Nome Velho", "c1")])
        self.assertEqual([(r["name"], r["n"]) for r in self.mates()["rows"]], [("Nome Novo", 6)])

    def test_placar_guardado_por_versao_antiga_nao_tem_numero(self):
        """Até a 1.1.26 o placar guardado só tinha o nome: ele se junta com o resto pelo nome."""
        for n in range(6):
            mid = self.add(ago=n + 1, friends=[("Capivara", "c1")])
            if n % 2:
                l = [{k: v for k, v in p.items() if k != "id"} for p in unpack(self.db.one("SELECT more FROM board WHERE match_id=?", mid)["more"])]
                self.db.run("UPDATE board SET more=? WHERE match_id=?", pack(l), mid)
        self.assertEqual([(r["name"], r["n"]) for r in self.mates()["rows"]], [("Capivara", 6)])

    def test_nome_escondido_fica_de_fora(self):
        for n in range(6):
            self.add(ago=n + 1, friends=[("", "h1")])
        self.assertEqual(self.mates()["rows"], [])

    def test_na_arena_so_conta_a_dupla(self):
        for n in range(5):
            self.add(ago=n + 1, queue=1700, mode="CHERRY", friends=[("Minha Dupla", "d1"), ("Outro Time", "o1")])
        m = self.mates()
        self.assertEqual([(r["name"], r["say"]) for r in m["rows"]], [("Minha Dupla", "quase sempre no modo Arena")])

    def test_o_que_nao_conta(self):
        for n, kw in enumerate(({"queue": 890}, {"queue": 3140, "mode": "PRACTICETOOL"}, {"queue": 0}, {"gameDuration": 90})):
            for k in range(5):
                self.add(ago=n * 6 + k + 1, friends=[("Capivara", "c1")], **kw)
        self.assertEqual((year.rows(self.s), self.mates()["rows"]), ([], []))

    def test_diz_as_rotas_dos_dois(self):
        for n in range(5):
            mid = self.add(ago=n + 1, friends=[("Capivara", "c1")])
            l = unpack(self.db.one("SELECT more FROM board WHERE match_id=?", mid)["more"])
            ten = [{"champ": l[0]["champ"], "role": "MIDDLE", "ours": True}, {"champ": l[1]["champ"], "role": "JUNGLE", "ours": True}]
            self.db.run("INSERT INTO mine(match_id,ts,pid,champ,role,win,queue,duration,report) VALUES(?,?,?,?,?,?,?,?,?)", mid, 1, 1, 103, "MIDDLE", 1, 420, 1800, json.dumps({"ten": ten}))
        self.assertEqual(self.mates()["rows"][0]["say"], "você no meio, a dupla na selva")

    def test_no_maximo_quatro_e_o_melhor_primeiro(self):
        for k in range(6):
            for n in range(5 + k):
                self.add(win=n < k + 1, ago=k * 12 + n + 1, friends=[(f"Amigo {k}", f"a{k}")])
        l = self.mates()["rows"]
        self.assertEqual(len(l), year.MOST)
        self.assertEqual([r["name"] for r in l], ["Amigo 5", "Amigo 4", "Amigo 3", "Amigo 2"])


class Busca(Base):
    def job(self):
        from fita.service import Job
        return Job()

    def test_busca_o_que_falta_da_mais_nova_para_a_mais_velha(self):
        ids = [self.add(ago=a, full=False) for a in (9, 2, 30)]
        self.add(ago=3)
        self.add(ago=4, queue=3140, mode="PRACTICETOOL", full=False)
        self.add(ago=5, queue=0, full=False)
        self.add(ago=300, full=False)
        self.add(ago=6, full=False, gameDuration=80)
        want = [ids[1], ids[0], ids[2]]
        self.assertEqual(year.missing(self.db, "eu"), want)
        asked = []

        def get(path):
            asked.append(path)
            gid = int(path.rsplit("/", 1)[1])
            return demo.scoreboard(gid, 420, "CLASSIC", 1, 103, True)
        with mock.patch.object(self.s.client, "get", get), mock.patch.object(self.s, "free", lambda: True):
            board.fill(self.s, self.job(), want, 0)
        self.assertEqual([p.rsplit("/", 1)[1] for p in asked], [i.split("_")[1] for i in want])
        self.assertEqual(year.missing(self.db, "eu"), [])
        l = unpack(self.db.one("SELECT more FROM board WHERE match_id=?", ids[0])["more"])
        self.assertEqual((len(l), sum(p["me"] for p in l), all(p["id"] for p in l)), (10, 1, True))

    def test_para_quando_voce_entra_na_fila(self):
        ids = [self.add(ago=a, full=False) for a in (1, 2, 3)]
        go = iter((True, False))
        with mock.patch.object(self.s.client, "get", lambda path: demo.scoreboard(1, 420, "CLASSIC", 1, 103, True)), mock.patch.object(self.s, "free", lambda: next(go)):
            board.fill(self.s, self.job(), ids, 0)
        self.assertEqual(len(year.missing(self.db, "eu")), 2)

    def fill(self, answer, ids=None):
        """Roda uma busca em que `answer(número da partida)` devolve a partida ou levanta o erro."""
        job = self.job()
        with mock.patch.object(self.s.client, "get", lambda path: answer(int(path.rsplit("/", 1)[1]))), mock.patch.object(self.s, "free", lambda: True), mock.patch("builtins.print"):
            board.fill(self.s, job, ids or year.missing(self.db, "eu"), 0)
        return job

    def test_cliente_fechado_deixa_o_resto_para_depois(self):
        ids = [self.add(ago=a, full=False) for a in (1, 2, 3)]
        seen = []

        def answer(gid):
            seen.append(gid)
            if len(seen) > 1:
                raise ClientClosed
            return demo.scoreboard(gid, 420, "CLASSIC", 1, 103, True)
        self.assertIsNone(self.fill(answer).error)
        self.assertEqual((len(seen), year.missing(self.db, "eu")), (2, ids[1:]))

    def test_partida_que_nunca_vem_sai_da_fila_na_segunda_vez(self):
        ids = [self.add(ago=a, full=False) for a in (1, 2, 3)]

        def answer(gid):
            if gid == int(ids[1].split("_")[1]):
                raise ClientError("404")
            return demo.scoreboard(gid, 420, "CLASSIC", 1, 103, True)
        self.fill(answer)
        self.assertEqual(year.missing(self.db, "eu"), [ids[1]])
        self.add(ago=9, full=False)
        self.fill(answer)
        self.assertEqual(year.missing(self.db, "eu"), [])
        self.assertEqual((self.db.get("crew_bad"), self.mates()["read"]), ({}, [3, 4]))

    def test_riot_fora_do_ar_nao_apaga_nada(self):
        """O histórico da Riot cai de vez em quando. Nenhuma partida pode ser dada como perdida por causa disso, nem se cair no meio."""
        ids = [self.add(ago=a, full=False) for a in range(1, 9)]

        def off(gid):
            raise ClientError("erro 500")
        for _ in range(5):
            self.assertIn("não está respondendo", self.fill(off).error)
        self.assertEqual(year.missing(self.db, "eu"), ids)
        seen = []

        def half(gid):
            seen.append(gid)
            return demo.scoreboard(gid, 420, "CLASSIC", 1, 103, True) if len(seen) < 3 else off(gid)
        for _ in range(4):
            self.fill(half)
        self.assertEqual(year.missing(self.db, "eu"), ids[2:])

    def test_dali_para_tras_o_cliente_nao_entrega(self):
        """As mais velhas nunca vêm. Ele para na terceira, e um dia depois desiste do resto de uma vez, sem perguntar uma por uma."""
        ids = [self.add(ago=a, full=False) for a in range(1, 13)]
        asked = []

        def answer(gid):
            asked.append(gid)
            if gid in [int(i.split("_")[1]) for i in ids[:4]]:
                return demo.scoreboard(gid, 420, "CLASSIC", 1, 103, True)
            raise ClientError("404")
        self.fill(answer)
        self.assertEqual((len(asked), year.missing(self.db, "eu")), (7, ids[4:]))
        for _ in range(3):
            self.fill(answer)
        self.assertEqual((len(asked), year.missing(self.db, "eu")), (16, ids[4:]))
        later = time.time() + 90000
        with mock.patch.object(board.time, "time", lambda: later):
            self.fill(answer)
        self.assertEqual((len(asked), year.missing(self.db, "eu"), self.db.get("crew_bad")), (19, [], {}))

    def test_uma_resposta_torta_nao_derruba(self):
        ids = [self.add(ago=a, full=False) for a in (1, 2)]
        odd = iter(({"participants": [None]}, {}, {"participants": [], "participantIdentities": []}, {"participants": [{"participantId": 1}]}))
        for _ in range(2):                                                    # nenhuma veio: pode ser a Riot, então espera mais antes da próxima
            self.assertIn("não está respondendo", self.fill(lambda gid: next(odd)).error)
        self.assertEqual(year.missing(self.db, "eu"), ids)
        for _ in range(4):
            self.fill(lambda gid: {})
        self.assertEqual((year.missing(self.db, "eu"), self.db.get("crew_bad")), ([], {}))      # mas ele não fica perguntando para sempre

    def test_o_que_a_versao_anterior_deixou_vazio_volta(self):
        ids = [self.add(ago=a) for a in (1, 2)]
        self.db.run("UPDATE board SET more=? WHERE match_id=?", pack([]), ids[0])
        with mock.patch.object(self.s.client, "get", lambda path: demo.scoreboard(int(path.rsplit("/", 1)[1]), 420, "CLASSIC", 1, 103, True)), mock.patch.object(self.s, "free", lambda: True), \
                mock.patch.object(board.time, "sleep"):
            self.assertIsNone(self.s.run_now("crew"))
        self.assertEqual((year.missing(self.db, "eu"), self.mates()["read"], self.db.get("crew_ver")), ([], [2, 2], 2))


class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app.App(True)
        cls.app._demo()

    def test_o_inicio_recebe_tudo(self):
        v = self.app.get("/api/year", {})
        self.assertEqual(set(v), {"from", "to", "days", "n", "hours", "mates"})
        self.assertEqual({r["name"] for r in v["mates"]["rows"]} & {p[0] for p in demo.PALS}, {p[0] for p in demo.PALS})
        self.assertEqual(sum(w + l for _, w, l in v["days"]), v["n"] - sum(datetime.fromtimestamp(r["ts"] / 1000).date().isoformat() < v["from"] for r in year.rows(self.app.svc)))
        self.assertIs(self.app.get("/api/year", {}), v)                                              # pedir de novo não refaz a conta
        json.dumps(v)

    def test_a_nota_chega_nas_listas(self):
        l = self.app.get("/api/matches", {})
        self.assertTrue(all(.5 <= m["note"] <= 10 and 1 <= m["place"] <= 10 for m in l))
        rows = self.app.get("/api/board", {"n": ["500"]})["rows"]
        other = [r for r in rows if not r["deep"]]
        self.assertTrue(all("note" in r and r["of"] == 10 for r in other if r["kind"] in ("aram", "caos", "normal", "solo") and not r["early"]))
        self.assertFalse(any("note" in r for r in other if r["kind"] == "arena" or r["early"]))
        r = next(r for r in other if r["kind"] == "aram" and not r["early"])                       # e é a mesma do placar aberto
        g = self.app.get("/api/board/game", {"id": [r["id"]]})
        self.assertEqual([r["note"], r["rank"], r["best"]], list(next(p["note"] for t in g["teams"] for p in t["players"] if p["me"])))

    def test_a_pagina_carrega_o_arquivo_novo(self):
        page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("/after.js"), page.index("/year.js"))
        self.assertLess(page.index("/year.js"), page.index("/app.js"))


if __name__ == "__main__":
    unittest.main()
