"""O fim da partida: a chance minuto a minuto, a nota dos dez, o mapa das mortes e o Me xinga. Tudo sai depois que ela acaba.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import re
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária
from test_mapa import ADC, JG, MID, SUP, TOP, epic, kill, tower, tray

from fita import ai, board, config, demo, graves, odds, review, roast, tens
from fita.config import Config
from fita.db import DB, pack
from fita.service import Service

n_ = iter(range(1, 10 ** 6))
ROOT = Path(__file__).resolve().parents[1]


class Chance(unittest.TestCase):
    def test_igual_e_metade_e_os_dois_lados_somam_cem(self):
        self.assertEqual(odds.chance(900, 25000, 25000), .5)
        for t, a, b, d, n, i in ((200, 6000, 5500, 0, 0, 0), (900, 26000, 24000, 1, 0, 0), (1700, 50000, 58000, -2, -1, 1), (2400, 80000, 60000, 4, 1, 3)):
            self.assertAlmostEqual(odds.chance(t, a, b, d, n, i) + odds.chance(t, b, a, -d, -n, -i), 1)

    def test_cada_coisa_empurra_para_o_lado_certo(self):
        base_ = odds.chance(1500, 45000, 45000)
        for more in ({"dragons": 1}, {"baron": 1}, {"inhibs": 1}):
            self.assertGreater(odds.chance(1500, 45000, 45000, **more), base_)
            self.assertLess(odds.chance(1500, 45000, 45000, **{k: -v for k, v in more.items()}), base_)
        l = [odds.chance(1200, 36000 + d, 36000 - d) for d in range(-4000, 4001, 500)]
        self.assertEqual(l, sorted(l))

    def test_vantagem_de_comeco_vale_menos(self):
        """O mesmo quinhão do ouro aos 3 minutos ainda não decide nada: medido nas partidas comuns."""
        early, later = odds.chance(180, 5500, 5000), odds.chance(840, 26400, 24000)
        self.assertLess(early, .6)
        self.assertGreater(later, early + .12)

    def test_a_linha_fecha_no_resultado(self):
        for win, last in ((True, 100), (False, 0)):
            m, tl, _ = tray([epic(700, "DRAGON", JG)], win=win)
            v = odds.view(m, tl, 100)
            self.assertEqual((v["line"][-1][1], v["line"][0]), (last, [0, 50.0]))
            self.assertTrue(all(0 <= p <= 100 for _, p in v["line"]) and [t for t, _ in v["line"]] == sorted(t for t, _ in v["line"]))

    def test_vista_do_outro_time_e_o_espelho(self):
        m, tl, _ = tray([epic(700, "DRAGON", JG), kill(720, MID, 8, (JG,)), tower(900, 200, "MIDDLE")], gold={MID: 60, 8: -40})
        a, b = odds.view(m, tl, 100), odds.view(m, tl, 200)
        self.assertTrue(all(abs(p[1] + q[1] - 100) < .11 for p, q in zip(a["line"], b["line"])))
        self.assertEqual([(x["t"], x["d"]) for x in a["marks"]], [(x["t"], -x["d"]) for x in b["marks"]])

    def test_diz_o_que_mudou_a_partida(self):
        """Três abates e o Dragão perto dos 11 minutos: é a maior mudança, e a frase diz quem fez."""
        ev = [kill(690, 8, MID, pos=(9800, 4400)), kill(695, 8, JG), kill(700, 8, ADC), epic(720, "DRAGON", 7)]
        m, tl, _ = tray(ev, win=False)
        for f in tl["info"]["frames"]:                                  # o ouro dos abates, que o molde não paga sozinho
            if f["timestamp"] >= 720000:
                f["participantFrames"]["8"]["totalGold"] += 2600
        v = odds.view(m, tl, 100)
        big = min(v["marks"], key=lambda x: x["d"])
        self.assertLessEqual(big["d"], -odds.REAL)
        self.assertEqual(big["text"], "3 abates e o dragão")
        self.assertTrue(600 <= big["t"] <= 720)
        self.assertLessEqual(len(v["marks"]), odds.MOST)
        self.assertRegex(v["say"], r"^A partida foi embora de vez aos 1[12]:\d\d\.$")

    def test_virada(self):
        """O time que vence esteve lá embaixo: a frase conta o buraco e a volta."""
        m, tl, _ = tray(win=True, mins=30)
        for f in tl["info"]["frames"]:
            mins = f["timestamp"] / 60000
            f["participantFrames"]["6"]["totalGold"] += round(7000 * min(1, mins / 15) if mins < 20 else 0)
            f["participantFrames"]["1"]["totalGold"] += round(9000 if mins >= 24 else 0)
        say = odds.view(m, tl, 100)["say"]
        self.assertRegex(say, r"^Vocês chegaram a \d+% aos \d+:\d\d e viraram\. Passaram na frente de vez aos 2\d:\d\d\.$")
        lost = odds.view(m, tl, 200)["say"]                             # e quem perdeu é o time 200 da mesma partida
        self.assertRegex(lost, r"^Vocês chegaram a \d+% aos \d+:\d\d\. A partida virou aos 2\d:\d\d\.$")

    def test_partida_curta_nao_tem_grafico(self):
        m, tl, _ = tray(mins=4)
        self.assertIsNone(odds.view(m, tl, 100))

    def test_so_depois_que_acaba(self):
        """A Riot não quer conta de vitória durante o jogo, e o app também não: nada que desenha na partida conhece este módulo."""
        for f in ("hud", "overlay", "panels", "live", "xray", "pace", "ai", "service"):
            self.assertNotRegex((ROOT / "fita" / f"{f}.py").read_text(encoding="utf-8"), r"\bodds\b", f)


class Nota(unittest.TestCase):
    def match(self, **stats):
        """Dez jogadores iguais, menos o que `stats` mudar: {número do jogador: {campo: valor}}."""
        m, tl, me = tray(stats={int(k[1:]): v for k, v in stats.items()})
        return m

    def of(self, l, champ):
        return next(p for p in l if p["champ"] == champ)

    def test_ordem_lugar_e_coroas(self):
        m = demo.simulate("X_1", 1)[0]
        l = tens.ten(m, 1)
        self.assertEqual([p["place"] for p in l], list(range(1, 11)))
        self.assertEqual([p["note"] for p in l], sorted((p["note"] for p in l), reverse=True))
        self.assertTrue(all(.5 <= p["note"] <= 10 for p in l))
        self.assertEqual([p["best"] for p in l].count("campo"), 1)
        self.assertEqual([p["best"] for p in l].count("time"), 1)
        self.assertEqual(l[0]["best"], "campo")
        first = next(p for p in l if p["ours"] != l[0]["ours"])
        self.assertEqual(first["best"], "time")
        self.assertEqual([p["me"] for p in l].count(True), 1)
        self.assertEqual(sum(p["ours"] for p in l), 5)

    def test_morrer_custa_e_dano_vale(self):
        same = self.match(p3={"kills": 5, "deaths": 4, "assists": 5}, p8={"kills": 5, "deaths": 4, "assists": 5})
        die = self.match(p3={"kills": 5, "deaths": 12, "assists": 5}, p8={"kills": 5, "deaths": 4, "assists": 5})
        hit = self.match(p3={"kills": 5, "deaths": 4, "assists": 5, "totalDamageDealtToChampions": 30000}, p8={"kills": 5, "deaths": 4, "assists": 5})
        champ = same["info"]["participants"][MID - 1]["championId"]
        note = lambda m: self.of(tens.ten(m, MID), champ)["note"]
        self.assertLess(note(die), note(same))
        self.assertGreater(note(hit), note(same))
        self.assertEqual(self.of(tens.ten(die, MID), champ)["down"], "mortes")

    def test_suporte_concorre_com_suporte(self):
        """Farm e dano baixos são o costume da rota: o suporte médio tira a nota do jogador médio."""
        sup = {"kills": 2, "deaths": 5, "assists": 10, "totalDamageDealtToChampions": 9500, "visionScore": 50, "goldEarned": 8600, "totalMinionsKilled": 25, "damageDealtToObjectives": 1500, "timeCCingOthers": 34,
               "damageSelfMitigated": 11000}
        stats = {i: {"kills": 5, "deaths": 5, "assists": 5} for i in range(1, 11)}
        m, *_ = tray(stats={**stats, SUP: sup, SUP + 5: sup})
        champ = m["info"]["participants"][SUP - 1]["championId"]
        self.assertTrue(4.7 <= self.of(tens.ten(m, 1), champ)["note"] <= 6.3, self.of(tens.ten(m, 1), champ))
        self.assertNotEqual(self.of(tens.ten(m, 1), champ)["down"], "dano no time")
        m, *_ = tray(stats={**stats, TOP: sup, TOP + 5: sup})                                       # os mesmos números no topo: falta dano
        self.assertEqual(self.of(tens.ten(m, 1), m["info"]["participants"][TOP - 1]["championId"])["down"], "dano no time")

    def test_sem_rota_ou_curta_nao_tem_nota(self):
        m = self.match()
        m["info"]["participants"][2]["teamPosition"] = ""
        self.assertEqual(tens.ten(m, 1), [])
        m, *_ = tray(mins=4)
        self.assertEqual(tens.ten(m, 1), [])

    def test_pelo_placar(self):
        row = lambda ours, k, d, a, dmg=20000, gold=11000: {"ours": ours, "k": k, "d": d, "a": a, "dmg": dmg, "gold": gold}
        l = [row(True, 20, 5, 15, 45000), row(True, 5, 10, 12), row(True, 4, 12, 10), row(False, 3, 14, 6, 9000, 8000), row(False, 10, 8, 14, 30000), row(False, 6, 9, 9)]
        got = tens.plain(l)
        self.assertEqual((got[0][1], got[0][2], got[3][1]), (1, "campo", 6))
        self.assertEqual([g[2] for g in got].count("time"), 1)
        self.assertEqual(sorted(g[1] for g in got), [1, 2, 3, 4, 5, 6])
        back = tens.plain([dict(p, ours=not p["ours"]) for p in reversed(l)])                      # a ordem e o lado não mudam a nota de ninguém
        self.assertEqual([g[0] for g in got], [g[0] for g in reversed(back)])
        for bad in (l[:3], l[3:], [dict(p, k=0, a=0) for p in l], []):
            self.assertEqual(tens.plain(bad), [])


class Mortes(unittest.TestCase):
    def test_o_pedaco_do_mapa(self):
        for x, y, want in ((9866, 4414, "rio de baixo"), (5007, 10471, "rio de cima"), (7400, 7400, "meio"), (1500, 12000, "topo"), (12500, 1500, "baixo"), (600, 700, "sua base"), (14300, 14200, "base deles"),
                           (3800, 7900, "sua selva"), (11000, 7000, "selva deles")):
            self.assertEqual(graves.spot(x, y, True), want, (x, y))
        self.assertEqual((graves.spot(3800, 7900, False), graves.spot(11000, 7000, False), graves.spot(600, 700, False)), ("selva deles", "sua selva", "base deles"))

    def rep(self, spots, team=100, t=900):
        return {"team": team, "role": "MIDDLE", "deaths": [{"x": x, "y": y, "t": t} for x, y in spots], "map": None}

    def test_o_lado_vermelho_dobra_no_rio(self):
        """A sua base troca de canto, mas o topo continua no topo e o Dragão continua no Dragão."""
        v = graves.view([self.rep([(1500, 12500), (9866, 4414), (14300, 14300), (11000, 7000)], 200)])
        where = [graves.spot(x, y, True) for x, y, *_ in v["dots"]]
        self.assertEqual(where, ["topo", "rio de baixo", "sua base", "sua selva"])
        self.assertEqual(graves.view([self.rep([(1500, 12500)])])["dots"], [[1500, 12500, 900, 0]])

    def test_so_as_ultimas(self):
        v = graves.view([self.rep([(7400, 7400)]) for _ in range(30)])
        self.assertEqual((v["games"], v["n"], len(v["dots"])), (graves.LAST, graves.LAST, graves.LAST))
        self.assertEqual({d[3] for d in v["dots"]}, set(range(graves.LAST)))

    def test_a_frase(self):
        self.assertIn("Nenhuma morte", graves.view([self.rep([])])["say"])
        self.assertEqual(graves.view([self.rep([(7400, 7400)] * 3)])["say"], "3 mortes por enquanto. Com mais partidas aparece onde elas se juntam.")
        l = [self.rep([(5007, 10471)], t=1300) for _ in range(9)] + [self.rep([(7400, 7400), (12500, 1500)]) for _ in range(3)]
        self.assertEqual(graves.view(l)["say"], "9 das suas 15 mortes foram no rio de cima, perto do Barão, quase todas entre os 14 e os 25 minutos.")

    def test_compara_com_os_outros_da_rota(self):
        """Quem morre na selva deles três vezes mais do que os outros do meio ouve isso, com o número."""
        kills = [[600 + n, 740, 740, 3 if n % 4 == 0 else 8, 1, []] for n in range(60)]
        rep = dict(self.rep([(11000, 7000)] * 12 + [(7400, 7400)] * 6), map={"me": 3, "seats": {"3": [103, "MIDDLE", True], "8": [238, "MIDDLE", False]}, "kills": kills})
        self.assertRegex(graves.view([rep])["say"], r"^12 das suas 18 mortes foram na selva deles, .* Os outros da sua rota quase não morrem ali\.$")
        for n in range(1, 16, 2):
            kills[n][1:3] = 380, 790                                    # o time deles começa em cima: a selva "deles", para ele, é a sua
        self.assertRegex(graves.view([rep])["say"], r"^12 das suas 18 mortes foram na selva deles, .* É \d,\d vezes o que os outros da sua rota morrem ali\.$")


class Base(unittest.TestCase):
    def setUp(self):
        c = Config(demo=True)
        c.values = dict(c.values, queues=[420, 440], weights=dict(config.DEFAULTS["weights"]))
        self.s = Service(c, DB(Path(old.TMP) / f"fim-{next(n_)}.db"), demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.st.refresh()
        self.s.cards.get = demo.fake_cards
        self.s.db.set("owner", "eu")

    def add(self, mid="BR1_1", role="MIDDLE", champ=103):
        """Uma partida inventada, guardada como o app guarda as dele."""
        m, tl = demo.simulate(mid, 1_700_000_000_000 + next(n_), champ, role)
        me = next(p for p in m["info"]["participants"] if p["championId"] == champ and p["teamId"] == 100)
        me["puuid"] = "eu"
        self.s.db.run("INSERT OR REPLACE INTO mine(match_id,ts,pid,champ,role,win,queue,duration,raw,tl) VALUES(?,?,?,?,?,?,?,?,?,?)", mid, m["info"]["gameCreation"], me["participantId"], champ, role,
                      int(me["win"]), 420, round(m["info"]["gameDuration"]), pack(m), pack(tl))
        return m


class Xinga(Base):
    def test_o_texto_do_app_serve_para_qualquer_partida(self):
        """Quarenta partidas inventadas, dos dois jeitos, pedindo de novo três vezes: nada quebrado, nada pesado, sempre com número de verdade."""
        name = self.s.st.champ_name
        for n in range(40):
            mid = f"BR1_{100 + n}"
            self.add(mid)
            rep = self.s.report(mid)
            for how in roast.KINDS:
                texts = [roast.local(rep, how, name, t) for t in range(4)]
                for t in texts:
                    self.assertTrue(60 < len(t) < 900 and t[-1] in ".!?", t)
                    self.assertNotRegex(t, r"None|nan|[{}\[\]*_—]|  |\.\.|, \.| ,", t)
                    self.assertIsNone(roast.BARRED.search(t), t)
                    self.assertIn("/".join(map(str, rep["kda"])) if "Ganhou, mas" not in t and "Melhor em campo" not in t else str(name(rep["champ"])) if "Melhor" in t else "º dos dez", t)
                self.assertGreater(len(set(texts)), 1, texts[0])
                self.assertEqual(texts[0], roast.local(rep, how, name, 0))

    def test_uma_morte_rende_uma_piada(self):
        self.add()
        rep = dict(self.s.report("BR1_1"), win=False, kda=[1, 3, 1], findings=[], deaths=[
            {"t": 900, "gold": 2100, "cost": ["Dragão aos 15:20"], "chain": False, "zone": "no rio", "killer": 64}, {"t": 1500, "gold": 200, "cost": [], "chain": False, "zone": "no rio", "killer": 64}])
        for turn in range(6):
            self.assertLessEqual(roast.local(rep, "xinga", self.s.st.champ_name, turn).count("15:00"), 1)

    def test_os_fatos_nao_levam_nome_de_ninguem(self):
        m = self.add()
        facts = roast.facts(self.s.report("BR1_1"), self.s.st.champ_name)
        for p in m["info"]["participants"]:
            for k in ("riotIdGameName", "summonerName", "puuid"):
                if len(p.get(k) or "") > 3:
                    self.assertNotIn(p[k], facts)
        self.assertRegex(facts, r"^FATOS\n- (Vitória|Derrota) em \d+ minutos, de ")
        self.assertIn("Nota ", facts)

    def test_com_chave_quem_escreve_e_a_ia(self):
        self.add()
        self.s.cfg.values["gemini_key"] = "x"
        asked = []

        def talk(cfg, system, text, tokens=0, data=False, wait=None):
            asked.append((system, text, wait))
            return "**Jhin** 8/1/4 —\n e perdeu. " + "Que fase, parceiro, que fase.", "modelo"
        self.s.ai.talk = talk
        out = roast.write(self.s, "BR1_1", "xinga")
        self.assertEqual(out, {"text": "Jhin 8/1/4, e perdeu. Que fase, parceiro, que fase.", "ai": True, "how": "xinga"})
        self.assertEqual((asked[0][0], asked[0][2]), (roast.SYSTEM["xinga"], roast.WAIT))
        self.assertEqual(self.s.db.get("roast:BR1_1")["last"], "xinga")
        roast.write(self.s, "BR1_1", "elogia")
        kept = self.s.db.get("roast:BR1_1")
        self.assertEqual((kept["last"], set(kept)), ("elogia", {"xinga", "elogia", "last"}))

    def test_ia_que_passa_do_ponto_ou_falha_da_lugar_ao_app(self):
        self.add()
        self.s.cfg.values["claude_key"] = "x"
        for bad in ("Depois dessa partida, se mata logo e desinstala o jogo, vai por mim.", "Seu gordo, 2/13/4 é placar de quem joga dormindo na cadeira.", "", "curto"):
            self.s.ai.talk = lambda *a, bad=bad, **k: (bad, "modelo")
            out = roast.write(self.s, "BR1_1", "xinga")
            self.assertFalse(out["ai"])
            self.assertIsNone(roast.BARRED.search(out["text"]))
        for err in (ai.AiError("lotado"), OSError("rede"), ValueError("chave")):
            self.s.ai.talk = mock.Mock(side_effect=err)
            self.assertFalse(roast.write(self.s, "BR1_1", "elogia")["ai"])

    def test_texto_comprido_acaba_numa_frase(self):
        long = "Primeira frase com 10 mortes. " * 60
        got = roast.clean(long)
        self.assertTrue(len(got) <= 901 and got.endswith("10 mortes."), got[-40:])
        self.assertEqual(roast.clean("Um texto normal, com 3 mortes e 2 abates."), "Um texto normal, com 3 mortes e 2 abates.")

    def test_sem_chave_nem_pergunta(self):
        self.add()
        self.s.ai.talk = mock.Mock(side_effect=AssertionError("não era para perguntar"))
        a, b = roast.write(self.s, "BR1_1", "xinga"), roast.write(self.s, "BR1_1", "xinga")
        self.assertFalse(a["ai"] or b["ai"])
        self.assertNotEqual(a["text"], b["text"])

    def test_pedido_errado(self):
        self.add()
        with self.assertRaises(ValueError):
            roast.write(self.s, "BR1_1", "ameaça")
        with self.assertRaises(KeyError):
            roast.write(self.s, "BR1_nada", "xinga")

    def test_a_piada_tem_pressa(self):
        """Texto curto pensa menos e espera menos: com a IA lenta, a piada do app sai em segundos."""
        got = []
        with mock.patch.object(ai, "_gemini", lambda key, body, extra=None, wait=0: got.append((extra, wait)) or ({"candidates": [{"content": {"parts": [{"text": "oi"}]}}]}, "m")):
            ai.chat({"claude_key": "", "gemini_key": "k"}, "s", "t", 1200, False, roast.WAIT)
            ai.chat({"claude_key": "", "gemini_key": "k"}, "s", "t")
        self.assertEqual(got, [(ai.LIGHT, roast.WAIT), (None, ai.LONG)])


class Tela(Base):
    def test_a_analise_guarda_tudo(self):
        self.add()
        rep = self.s.report("BR1_1")
        self.assertEqual((len(rep["ten"]), rep["odds"]["line"][-1][1]), (10, 100.0 if rep["win"] else 0.0))
        self.assertEqual(json.loads(json.dumps([rep["ten"], rep["odds"]])), [rep["ten"], rep["odds"]])
        self.assertEqual(self.s.report("BR1_1")["ten"], rep["ten"])                               # e a segunda vez vem do banco

    def test_conta_que_quebra_nao_derruba_a_analise(self):
        m, tl, me = tray()
        with mock.patch.object(odds, "view", side_effect=KeyError("x")), mock.patch("traceback.print_exc"):
            rep = review.analyze(m, tl, me, self.s.st, self.s.engine.data()["base"])
        self.assertEqual((rep["odds"], rep["ten"]), (None, []))

    def test_mapa_so_da_mesma_rota(self):
        for n in range(6):
            self.add(f"BR1_{n + 1}", *(("MIDDLE", 103) if n % 2 else ("BOTTOM", 51)))
        self.assertEqual(self.s.graves("MIDDLE")["games"], 0)                                    # ainda não lidas: a tela não fica esperando
        for n in range(6):
            self.s.report(f"BR1_{n + 1}")
        g = self.s.graves("MIDDLE")
        self.assertEqual((g["games"], sorted(g["ids"]), g["role"]), (3, ["BR1_2", "BR1_4", "BR1_6"], "MIDDLE"))

    def test_nota_no_placar_dos_outros_modos(self):
        def seen(queue, mode, **kw):
            g = demo.scoreboard(7000 + next(n_), queue, mode, 1_700_000_000_000, 103, True)
            brief = dict(g, participants=g["participants"][:1], participantIdentities=g["participantIdentities"][:1])
            board.keep(self.s.db, "eu", [brief])
            with mock.patch.object(self.s.client, "get", lambda path, *a, **k: g):
                return board.game(self.s, f"{g.get('platformId', 'BR1')}_{g['gameId']}")
        g = seen(450, "ARAM")
        notes = [p["note"] for t in g["teams"] for p in t["players"]]
        self.assertEqual(sorted(n[1] for n in notes), list(range(1, 11)))
        self.assertEqual([n[2] for n in notes].count("campo"), 1)
        self.assertTrue(all(p["note"] is None for t in seen(1700, "CHERRY")["teams"] for p in t["players"]))

    def test_nota_da_analisada_e_a_mesma_nos_dois_lugares(self):
        self.add()
        rep, g = self.s.report("BR1_1"), board.game(self.s, "BR1_1")
        self.assertEqual({(p["champ"], p["note"][0]) for t in g["teams"] for p in t["players"]}, {(p["champ"], p["note"]) for p in rep["ten"]})


class Servidor(unittest.TestCase):
    def test_o_pedido_e_a_pagina(self):
        import app
        a = app.App(True)
        a._demo()
        self.addCleanup(a.stop.set)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), app.handler(a, False))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)

        def call(path, body=None, **head):
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", json.dumps(body).encode() if body is not None else None, head)
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read() or b"{}")
        mid = a.svc.db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")["match_id"]
        code, g = call(f"/api/match?id={mid}")
        self.assertEqual((code, len(g["ten"]), g["roast"], mid in g["graves"]["ids"]), (200, 10, None, True))
        self.assertEqual(call("/api/roast", {"id": mid, "how": "xinga"})[0], 403)                 # sem a marca do app, não
        code, r = call("/api/roast", {"id": mid, "how": "xinga"}, **{"X-Fita": "1"})
        self.assertEqual((code, r["how"], r["ai"]), (200, "xinga", False))
        self.assertEqual(call(f"/api/match?id={mid}")[1]["roast"]["xinga"]["text"], r["text"])
        self.assertNotEqual(call("/api/roast", {"id": mid, "how": "x"}, **{"X-Fita": "1"})[0], 200)

    def test_a_pagina_carrega_o_arquivo_novo(self):
        page, js = (ROOT / "web" / "index.html").read_text(encoding="utf-8"), (ROOT / "web" / "after.js").read_text(encoding="utf-8")
        self.assertLess(page.index("/match.js"), page.index("/after.js"))
        self.assertLess(page.index("/after.js"), page.index("/app.js"))
        self.assertNotRegex(js, re.compile(r"\bchance de (?:MMR|elo)\b", re.I))


if __name__ == "__main__":
    unittest.main()
