"""O coach que lê o mapa, os highlights e os clipes. Partidas montadas na mão, com gabarito conhecido, e um LoL de mentira para o replay."""
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fita as base  # noqa: E402
from fita import clips, coach, demo, highlights, live, reader, review, stage
from fita.client import ClientClosed, ClientError
from fita.config import Config
from fita.db import pack, unpack
from fita.reader import ROLES, Reader, grade, readable
from fita.service import Service
from fita.tracks import BARON, DRAGON, FOUNTAIN, Tracks, gap, place

TOP, JG, MID, ADC, SUP = 1, 2, 3, 4, 5                 # o time azul; o vermelho é o mesmo + 5
SPOT = {"TOP": (1700, 11900), "JUNGLE": (3700, 6500), "MIDDLE": (7400, 7400), "BOTTOM": (12000, 1700), "UTILITY": (11700, 1500)}
CHAMPS = [86, 254, 103, 222, 117, 122, 64, 238, 51, 89]


def tray(events=(), me=MID, where=None, mins=24, win=True, gold=None, cs=None, **kw):
    """Uma partida: `where` é {(jogador, minuto): (x, y)} para tirar alguém do lugar, `gold` e `cs` somam por minuto."""
    where, gold, cs = where or {}, gold or {}, cs or {}
    parts = [{"participantId": i, "teamId": 100 if i < 6 else 200, "teamPosition": ROLES[(i - 1) % 5], "championId": CHAMPS[i - 1], "win": (i < 6) == win, "kills": 0, "deaths": 0, "assists": 0, "summoner1Id": 4,
              "summoner2Id": {1: 12, 2: 11}.get((i - 1) % 5 + 1, 14), "totalMinionsKilled": 150, "neutralMinionsKilled": 0, "totalDamageDealtToChampions": 15000, "visionScore": 25, "visionWardsBoughtInGame": 3, "totalDamageTaken": 1,
              "goldEarned": 11000, **kw.get("stats", {}).get(i, {})} for i in range(1, 11)]
    def at(i, m):
        if (i, m) in where:
            return where[i, m]
        x, y = SPOT[ROLES[(i - 1) % 5]]
        return (x, y) if i < 6 else (14850 - x, 14850 - y) if ROLES[i - 6] == "JUNGLE" else (x + 500, y + 300)
    frames = []
    for m in range(mins + 1):
        t, pf = m * 60000, {}
        for i in range(1, 11):
            x, y = FOUNTAIN[100 if i < 6 else 200] if m == 0 else at(i, m)
            farm = m * (1 if (i - 1) % 5 == 4 else 6) + cs.get(i, 0) * m
            pf[str(i)] = {"position": {"x": x, "y": y}, "totalGold": 500 + round(m * (380 + gold.get(i, 0))), "currentGold": kw.get("bag", {}).get(i, 300), "level": min(18, 1 + m // 2), "xp": 0,
                          "minionsKilled": 0 if (i - 1) % 5 == 1 else round(farm), "jungleMinionsKilled": round(farm) if (i - 1) % 5 == 1 else 0}
        frames.append({"timestamp": t, "participantFrames": pf, "events": sorted((e for e in events if (m - 1) * 60000 < e["timestamp"] <= t), key=lambda e: e["timestamp"])})
    for e in events:
        if e["type"] == "CHAMPION_KILL":
            parts[e["victimId"] - 1]["deaths"] += 1
            if e["killerId"]:
                parts[e["killerId"] - 1]["kills"] += 1
            for i in e["assistingParticipantIds"]:
                parts[i - 1]["assists"] += 1
    info = {"mapId": 11, "gameDuration": mins * 60, "gameEndTimestamp": 1, "gameVersion": "16.24.1.1", "participants": parts, "queueId": 420, "gameCreation": 1}
    return {"metadata": {"matchId": "T_1"}, "info": info}, {"info": {"frames": frames}}, me


def kill(t, k, v, helpers=(), pos=(7400, 7400)):
    return {"type": "CHAMPION_KILL", "timestamp": round(t * 1000), "killerId": k, "victimId": v, "assistingParticipantIds": list(helpers), "position": {"x": pos[0], "y": pos[1]}}


def epic(t, kind, k, helpers=(), sub=""):
    p = DRAGON if kind == "DRAGON" else BARON
    return {"type": "ELITE_MONSTER_KILL", "timestamp": round(t * 1000), "killerId": k, "killerTeamId": 100 if k < 6 else 200, "monsterType": kind, "monsterSubType": sub, "assistingParticipantIds": list(helpers), "position": {"x": p[0], "y": p[1]}}


def tower(t, owner, lane, n=0, k=None, kind="OUTER_TURRET"):
    x, y = reader.TURRETS[owner][lane][n]
    return {"type": "BUILDING_KILL", "timestamp": round(t * 1000), "killerId": k or 0, "teamId": owner, "buildingType": "TOWER_BUILDING", "towerType": kind, "laneType": {"TOP": "TOP_LANE", "MIDDLE": "MID_LANE", "BOTTOM": "BOT_LANE"}[lane],
            "assistingParticipantIds": [], "position": {"x": x, "y": y}}


def nexus(t, k, n=0):
    x, y = ((12611, 13084), (13052, 12612))[n]
    return dict(tower(t, 200, "MIDDLE", 0, k, "NEXUS_TURRET"), position={"x": x, "y": y})


class St:
    champ_name = staticmethod(lambda i: demo.CHAMPS[i][1])


def read(*a, **kw):
    m, tl, me = tray(*a, **kw)
    return Reader(m, tl, me, St).read()


def codes(r, i):
    return {n["code"] for n in r.notes if n["pid"] == i and not n["team"]}


def note(r, i, code):
    return next(n for n in r.notes if n["pid"] == i and n["code"] == code)


class Caminho(unittest.TestCase):
    def test_onde_cada_um_estava(self):
        m, tl, _ = tray([kill(605, 7, MID, (), (7400, 7400)), epic(620, "DRAGON", 7, (8,))], where={(TOP, 10): (9000, 4000), (TOP, 11): (9000, 4000), (SUP, 10): (9000, 7600), (SUP, 11): (9000, 7600)})
        t = Tracks(m, tl)
        self.assertEqual([t.state(i, 619.5, DRAGON, {7, 8}) for i in (7, 8, TOP, MID, JG, SUP)], ["la", "la", "perto", "morto", "longe", "talvez"])
        self.assertTrue(t.sure(JG, 600, DRAGON))
        back = t.deaths[MID][0][1]
        self.assertEqual((t.at(MID, back), t.state(MID, back + 5, DRAGON)), (FOUNTAIN[100], "voltando"))
        self.assertEqual(t.at(TOP, 600), (9000, 4000))

    def test_abate_a_distancia_nao_teleporta_ninguem(self):
        m, tl, _ = tray([kill(603, 9, TOP, (), (1700, 11900))])            # Ezreal, do outro lado do mapa
        m["info"]["participants"][8]["championId"] = 81
        t = Tracks(m, tl)
        self.assertGreater(gap(t.at(9, 603), (1700, 11900)), 9000)

    def test_nome_do_lugar(self):
        self.assertEqual([place(p, 100) for p in ((500, 500), (14000, 14000), (1100, 9000), (7400, 7400), DRAGON, BARON, (3700, 7900), (11100, 7000))],
                         ["na sua base", "na base inimiga", "na rota do topo", "na rota do meio", "no rio de baixo", "no rio de cima", "na sua selva de cima", "na selva inimiga de baixo"])
        self.assertEqual(place((3700, 7900), 200), "na selva inimiga de cima")

    def test_sem_posicao_o_mapa_fica_de_fora(self):
        m, tl, _ = tray()
        self.assertTrue(readable(m, tl))
        for f in tl["info"]["frames"]:
            del f["participantFrames"]["3"]["position"]
        self.assertFalse(readable(m, tl))
        m, tl, _ = tray()
        m["info"]["participants"][0]["teamPosition"] = "JUNGLE"
        self.assertFalse(readable(m, tl))


class Leitura(unittest.TestCase):
    """Os exemplos que a pessoa pediu, um por um, e o mesmo rigor nas cinco posições."""
    def test_cacador_longe_do_dragao(self):
        for me in (JG, SUP):
            r = read([epic(700, "DRAGON", 7, (8,))], me=me, where={(JG, m): (3500, 8200) for m in (11, 12)})
            n = note(r, JG, "ausente")
            self.assertIn("Dragão aos 11:40", n["text"])
            self.assertIn("na sua selva de cima", n["text"])
            self.assertEqual(n["text"].startswith("Você"), me == JG)
            self.assertEqual("na sua mão" in n["drill"], me != JG)              # erro de colega vira o que dá para você fazer

    def test_topo_que_foi_ao_bot_e_perdeu_a_torre(self):
        r = read([tower(590, 100, "TOP", 0, 6)], me=TOP, where={(TOP, m): (11800, 2300) for m in (9, 10)})
        n = note(r, TOP, "viagem")
        self.assertEqual(n["title"], "Saiu da rota e perdeu a torre")
        self.assertIn("na rota inferior", n["text"])
        self.assertIn("de Teleporte", n["text"])
        paid = read([tower(590, 100, "TOP", 0, 6), kill(560, TOP, 9, (ADC,), (11900, 2100))], me=TOP, where={(TOP, m): (11800, 2300) for m in (9, 10)})
        self.assertNotIn("viagem", codes(paid, TOP))                         # foi e rendeu: não é erro
        self.assertTrue(any("rendeu uma vez" in g for g in paid.good[TOP]))

    def test_meio_que_nunca_sai(self):
        ev = [kill(300, 8, TOP, (6,), (1700, 11800)), kill(420, 8, ADC, (9,), (12000, 1800)), kill(560, 8, SUP, (9,), (12000, 1800))]
        r = read(ev, me=ADC, where={(8, m): (3000, 10000) for m in (5, 7, 9)})
        self.assertEqual(note(r, MID, "preso")["title"], "Meio que não sai do meio")
        self.assertIn("apareceu em 3", note(r, MID, "preso")["text"])
        self.assertNotIn("preso", codes(read([kill(300, MID, 6, (TOP,), (1700, 11800)), kill(420, MID, 9, (ADC,), (12000, 1800))] + ev[2:], me=ADC), MID))

    def test_suporte_que_nao_ajuda_no_lado_de_cima(self):
        r = read([epic(1000, "RIFTHERALD", 7, (6,))], me=TOP)
        self.assertIn("Arauto", note(r, SUP, "ausente")["text"])
        self.assertIn("lado de cima", note(read([epic(1000, "RIFTHERALD", 7, (6,))], me=SUP), SUP, "ausente")["drill"])

    def test_objetivo_trocado_nao_e_erro(self):
        r = read([epic(700, "DRAGON", 7, (8,)), tower(690, 200, "TOP", 0, TOP)], me=JG, where={(JG, m): (3500, 8200) for m in (11, 12)})
        self.assertEqual((r.objs[0]["verdict"], codes(r, JG) & {"ausente"}), ("trocado", set()))
        self.assertIn("Trocado: vocês levaram torre do topo", r.line(r.objs[0]))

    def test_mesmo_rigor_nas_cinco(self):
        """Sumir de duas lutas perdidas depois das rotas vira achado em qualquer posição, sua ou de um colega."""
        for i in range(1, 6):
            others = [x for x in range(1, 6) if x != i]
            pos, ev = (8600, 9300), []
            where = {(x, m): (8500 + 40 * x, 9200) for x in others for m in (18, 19, 21, 22)}
            where.update({(x, m): (8900, 9500 + 30 * x) for x in range(6, 11) for m in (18, 19, 21, 22)})
            where.update({(i, m): ((1500, 11000) if i > 2 else (12600, 2400)) for m in (17, 18, 19, 20, 21, 22)})
            for t in (1100, 1280):
                ev += [kill(t + n * 3, 6 + n, others[n], [7, 8], pos) for n in range(3)]
            for me in (i, others[0]):
                r = read(ev, me=me, where=where)
                self.assertIn("fora_luta", codes(r, i), (i, me))
                self.assertGreater(note(r, i, "fora_luta")["weight"], 1.5)
            for code, book in reader.OWN.items():
                if i not in {"preso": (JG, ADC), "rota": (JG,)}.get(code, ()):      # caçador não tem rota própria, e atirador não tem que sair da dele
                    self.assertTrue(book.get(ROLES[i - 1]) or book.get("*"), (code, ROLES[i - 1]))
        for code in ("ausente", "fora_luta", "converter"):
            self.assertEqual(set(ROLES), set(reader.OWN[code]))

    def test_luta_ganha_que_nao_virou_nada(self):
        ev = [kill(1260 + n * 4, (JG, MID, ADC)[n], 6 + n, (), (6500, 9000)) for n in range(3)]
        where = {(x, 21): (6400, 9000 + 60 * x) for x in range(1, 11)}
        self.assertIn("o Barão", note(read(ev, me=JG, where=where), JG, "converter")["text"])
        r = read(ev + [epic(1320, "BARON_NASHOR", JG, (MID,))], me=JG, where=where)
        self.assertNotIn("converter", codes(r, JG))

    def test_entrar_com_menos_gente(self):
        where = {**{(x, 15): (9000, 5000) for x in (JG, MID, 6, 7, 8, 9)}, **{(x, 15): (1500, 11000) for x in (TOP, ADC, SUP)}}
        r = read([kill(902, 6, JG, (7, 8), (9000, 5000)), kill(905, 7, MID, (6, 9), (9000, 5000))], me=JG, where=where)
        self.assertIn("2 contra 4", note(r, JG, "em_menor")["text"])

    def test_vantagem_que_ninguem_fechou(self):
        m, tl, me = tray([kill(1500 + n * 3, 7, x, (8,), (8000, 8000)) for n, x in enumerate((MID, ADC, SUP))], me=JG, mins=32, win=False, gold={i: 80 for i in range(1, 6)})
        for f in tl["info"]["frames"][26:]:
            for i in range(6, 11):
                f["participantFrames"][str(i)]["totalGold"] += 1400 * (f["timestamp"] // 60000 - 25)
        n = next(n for n in Reader(m, tl, me, St).read().notes if n["code"] == "fechar")
        self.assertTrue(n["team"] and "na frente" in n["text"])

    def test_vastilarvas_contam_como_um_objetivo(self):
        r = read([epic(500, "HORDE", JG), epic(510, "HORDE", 7), epic(520, "HORDE", JG)], me=JG)
        self.assertEqual([(o["name"], o["ours"]) for o in r.objs], [("2 Vastilarvas (de 3)", True)])

    def test_niveis_so_acrescentam(self):
        l = grade([{"code": c, "weight": w} for c, w in (("tilt", 5), ("pego", 4.5), ("ouro", 4), ("ausente", 3.5), ("viagem", 2), ("solo", 1.9), ("preso", 1.2), ("risco", .6))])
        by = {n: [x["code"] for x in l if x["lvl"] <= n] for n in (1, 2, 3, 4)}
        self.assertEqual(by[1], ["tilt", "ausente"])                          # morte não ocupa a lista toda
        self.assertEqual(len(by[4]), len(l))
        for n in (1, 2, 3):
            self.assertLess(set(by[n]), set(by[n + 1]))
        self.assertEqual(grade([{"code": "farm", "weight": 1.3}])[0]["lvl"], 1)

    def test_partida_estranha_nao_derruba_a_analise(self):
        m, tl, me = tray([kill(300, 0, MID)])
        st = base.fresh("estranha")[1]
        with mock.patch.object(Reader, "read", side_effect=KeyError("x")), mock.patch("traceback.print_exc"):
            rep = review.analyze(m, tl, me, st, {})
        self.assertEqual((rep["map"], rep["high"]), (None, []))
        self.assertTrue(all(f["clips"] == [] for f in rep["findings"]))

    def test_demo_inteiro_faz_sentido(self):
        """Todas as partidas de mentira, nas cinco posições: nada quebra, texto limpo e clipe dentro da partida."""
        st, c = base.fresh("todas")[1], demo.FakeClient()
        for n, gid in enumerate(list(c.games)[:10]):
            m, tl = c.game(gid)
            for me in range(1 + n % 2 * 5, 6 + n % 2 * 5):
                rep = review.analyze(m, tl, me, st, {})
                v, dur = rep["map"], rep["duration"]
                notes = rep["findings"] + v["team"] + [f for r in v["roles"] for f in r["notes"]]
                texts = [t for f in notes for t in (f["title"], f["text"], f["drill"])] + [v["verdict"]] + [p["text"] for p in v["story"]] + [o["text"] for o in v["objs"]] + [f["text"] for f in v["fights"]] + [h["text"] for h in rep["high"]]
                for t in texts:
                    self.assertFalse(re.search(r"None|nan|\{|\}|  | ,| \.|\.\.|;\.|\(\)", t), t)
                for f in notes:
                    self.assertEqual(len(f["clips"]), len(f["moments"]), f["code"])
                    self.assertTrue(all(0 <= a < b <= dur + 1 for a, b, *_ in f["clips"]), f)
                self.assertEqual([r["role"] for r in v["roles"]], list(ROLES))
                self.assertTrue(all(0 <= a < b <= dur + 1 for h in rep["high"] for a, b in h["cuts"]))
                self.assertLess(len(json.dumps(rep, separators=(",", ":"))), 90_000)


class Destaques(unittest.TestCase):
    def find(self, ev, events=(), **kw):
        m, tl, me = tray(ev, **kw)
        return highlights.find(Reader(m, tl, me, St), events)

    def test_sequencia_de_abates(self):
        l = self.find([kill(900 + t, MID, v, (), (8300, 8300)) for t, v in ((0, 6), (4, 7), (9, 8), (15, 9), (38, 10))], where={(x, 15): (8300, 8300) for x in (MID, 6, 7, 8, 9, 10)})
        self.assertEqual((l[0]["title"] == "Penta kill" or "Penta kill" in l[0]["tags"], l[0]["tier"], l[0]["group"] in ("abates", "lutas")), (True, "S", True))
        self.assertEqual(len(l[0]["victims"]), 5)
        two = self.find([kill(900, MID, 6), kill(909, MID, 7), kill(925, MID, 8)])
        self.assertIn("Abate duplo", [two[0]["title"], *two[0]["tags"]])         # o terceiro veio tarde demais: não é triplo
        self.assertNotIn("Abate triplo", [x for h in two for x in (h["title"], *h["tags"])])

    def test_roubo_de_objetivo(self):
        where = {(x, 21): (9700, 4500) for x in (6, 7, 8)}
        ev = [epic(1262, "DRAGON", JG)]
        guess = self.find(ev, me=JG, where=where)[0]
        self.assertEqual((guess["title"], "Pelo mapa" in guess["text"]), ("Roubou o Dragão", True))
        sure = self.find(ev, [{"n": "DragonKill", "t": 1262.4, "me": True, "stolen": True}], me=JG, where=where)[0]
        self.assertEqual((sure["title"], "Pelo mapa" in sure["text"]), ("Roubou o Dragão", False))
        no = self.find(ev, [{"n": "DragonKill", "t": 1262.4, "me": True, "stolen": False}], me=JG, where=where)[0]
        self.assertEqual(no["title"], "Ganhou a disputa do Dragão")          # o jogo disse que não foi roubo

    def test_backdoor(self):
        far = {(x, m): (3000, 3000) for x in (JG, MID, ADC, SUP, 6, 7, 8, 9, 10) for m in (22, 23, 24)}
        l = self.find([nexus(1422, TOP), nexus(1430, TOP, 1)], me=TOP, where={**far, (TOP, 23): (12000, 12000), (TOP, 24): (12800, 12800)})
        self.assertEqual((l[0]["title"], l[0]["tier"], l[0]["group"]), ("Backdoor", "S", "torres"))
        self.assertIn("a partida acabou nisso", l[0]["text"])
        near = {**far, (TOP, 23): (12000, 12000), (TOP, 24): (12800, 12800), **{(x, m): (12500, 12700) for x in (JG, MID, ADC) for m in (23, 24)}}
        self.assertFalse([h for h in self.find([nexus(1422, TOP)], me=TOP, where=near) if h["title"] == "Backdoor"])      # com o time junto é só terminar o jogo

    def test_suporte_tambem_aparece(self):
        ev = [kill(1200 + n * 3, ADC, 6 + n, (SUP,), (8000, 8000)) for n in range(4)]
        l = self.find(ev, me=SUP, where={(x, 20): (8000, 8000 + x * 30) for x in range(1, 11)})
        self.assertTrue([h for h in l if "todos os 4 abates" in h["title"] or any("todos os 4" in t for t in h["tags"])], l)

    def test_fim_de_sequencia_e_solo(self):
        ev = [kill(300 + n * 60, 8, TOP if n % 2 else ADC, (), SPOT["TOP" if n % 2 else "BOTTOM"]) for n in range(5)] + [kill(700, MID, 8)]
        l = self.find(ev, me=MID, where={(JG, m): (2000, 8600) for m in (11, 12)})
        self.assertEqual(l[0]["title"], "Acabou com a sequência")
        self.assertIn("5 abates sem morrer", l[0]["text"])
        self.assertIn("Abate solo", l[0]["tags"])

    def test_recorte_para_a_tela(self):
        m, tl, me = tray([kill(900, MID, 8), kill(1300, MID, 8)])
        v = Reader(m, tl, me, St).read().view()
        c = stage.cut(v, [[880, 905]])
        self.assertEqual([k[0] for k in c["kills"]], [900])
        self.assertTrue(all(p["p"][0][0] <= 880 and p["p"][-1][0] >= 905 for p in c["tracks"].values()))
        self.assertLess(len(json.dumps(c)), len(json.dumps(v)) / 3)

    def test_aviso_de_roubo_fica_na_gravacao(self):
        g = demo.live_packet(1400)
        g["events"]["Events"].append({"EventName": "BaronKill", "EventTime": 1395.2, "KillerName": "Demo", "Stolen": "True", "Assisters": []})
        x = live.sample(g)
        got = live.calls(g, x["me"])
        self.assertEqual((got[-1], got[0]["me"]), ({"n": "BaronKill", "t": 1395.2, "me": True, "stolen": True}, False))
        self.assertNotIn("Demo", json.dumps(got))                              # nome de ninguém vai para o banco


class FakeLol:
    """Um cliente e um replay de mentira: o replay responde no formato da Replay API e o gravador escreve um arquivo que cresce."""
    def __init__(self, state="download", length=1500):
        self.state, self.length, self.open, self.calls, self.posts = state, length, False, [], []
        self.time, self.rec, self.polls, self.where, self.hang = 0., {"recording": False}, 0, None, False
        self.srv, port = base.serve(self.http)
        self.srv.handle_error = lambda *a: None                             # conexão recusada de propósito não vira texto no teste
        self.base = f"http://127.0.0.1:{port}"

    # --- o cliente (LCU)
    def me(self):
        return {"puuid": "eu"}

    def phase(self):
        return "None"

    def get(self, path):
        self.polls += 1
        if self.state == "novo":
            raise ClientError("not-found")
        if self.state == "downloading" and self.polls > 4:
            self.state = "watch"
        return {"state": self.state, "downloadProgress": 40}

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.endswith("/create"):
            self.state = "download"
        elif path.endswith("/download"):
            self.state = "downloading"
        elif path.endswith("/watch"):
            self.open, self.dead = True, False

    # --- o jogo (Replay API)
    def http(self, h, raw):
        body, path, js = json.loads(raw or b"null"), h.path, {"Content-Type": "application/json"}
        if not self.open or getattr(self, "dead", False):
            raise ConnectionAbortedError                                     # jogo fechado: ninguém atende nessa porta
        out = {}
        if path == "/replay/playback":
            if body:
                self.posts.append((path, body))
                self.time = body["time"]
            self.time += .1
            out = {"time": self.time, "length": self.length, "seeking": False, "paused": False}
        elif path == "/replay/recording":
            if body:
                self.posts.append((path, body))
                self.rec, self.where = dict(body, currentTime=body["startTime"]), Path(body["path"])
            elif self.rec["recording"]:
                f = self.where / "x.webm"
                f.write_bytes(b"\x1aE\xdf\xa3" + b"0" * (3000 if not f.exists() else f.stat().st_size + 500))
                self.rec["currentTime"] += 9
                self.rec["recording"] = self.rec["currentTime"] < self.rec["endTime"]
                self.dead = self.hang and not self.rec["recording"]                # o gravador terminou e levou a API junto
            out = self.rec
        elif path == "/replay/game":
            out = {"processID": 0}
        elif path.startswith("/replay/"):
            self.posts.append((path, body))
        else:
            return 404, b"{}", js
        return 200, json.dumps(out).encode(), js


class Clipes(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=base.TMP))
        self.env = mock.patch.dict(os.environ, {"FITA_VIDEOS": str(self.dir / "Vídeos" / "Nome Banido"), "FITA_LOLVIDEOS": str(self.dir / "Highlights")})
        self.env.start(); self.addCleanup(self.env.stop)
        cfg = Config()
        lol = self.dir / "LoL"
        (lol / "Config").mkdir(parents=True)
        self.cfg_file = lol / "Config" / "game.cfg"
        self.cfg_file.write_bytes(b"[General]\r\nWindowMode=2\r\n\r\n[HUD]\r\nMinimapScale=1.0\r\n")
        db, st = base.fresh("clipes" + self._testMethodName)
        self.s = Service(cfg, db, demo.FakeClient(), demo.fake_opgg, demo.static)
        self.assertIsNone(self.s.run_now("sync"))
        cfg.values["lol_dir"] = str(lol)
        self.addCleanup(cfg.values.update, lol_dir="")
        self.mid = db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")["match_id"]
        self.rep = self.s.report(self.mid)
        self.c = self.s.clips
        self.c.patience = .01
        self.lol(FakeLol(length=self.rep["duration"] + 4))

    def lol(self, fake):
        self.fake = self.s.client = fake
        p = mock.patch.object(live, "BASE", fake.base)
        p.start(); self.addCleanup(p.stop); self.addCleanup(fake.srv.shutdown)

    def wait(self):
        for _ in range(1500):
            if not self.c.busy:
                return self.c.job
            time.sleep(.01)
        self.fail("não terminou: " + str(self.c.job))

    def test_grava_do_replay(self):
        self.assertIs(self.c.ready(), False)
        with self.assertRaisesRegex(RuntimeError, "EnableReplayApi"):
            self.c.record(self.mid, [{"a": 600, "b": 620}])
        self.c.enable()
        self.c.record(self.mid, [{"a": 900, "b": 921, "x": 9866, "y": 4414, "title": "Roubou o Dragão / <x>"}, {"a": 600, "b": 620, "title": "Penta kill"}])
        with self.assertRaisesRegex(RuntimeError, "em andamento"):
            self.c.record(self.mid, [{"a": 1, "b": 9}])
        j = self.wait()
        self.assertEqual((j["error"], j["made"], j["done"]), (None, 2, 2))
        self.assertEqual([p.rsplit("/", 1)[1] for _, p, _ in self.fake.calls], ["download", "watch"])
        l = self.c.list()
        self.assertEqual([(v["match"], v["a"], v["b"], v["own"]) for v in l], [(self.mid, 900, 921, False), (self.mid, 600, 620, False)])
        files = sorted(p.name for p in clips.videos().iterdir())
        self.assertEqual(len(files), 2, files)                                    # sem sobra de pasta temporária
        self.assertRegex(files[1], r"^[\w .-]+\.webm$")
        self.assertIn("Roubou o Dragão x", files[1])
        rec = [b for p, b in self.fake.posts if p == "/replay/recording"][0]
        self.assertEqual((rec["codec"], rec["startTime"], rec["endTime"], rec["enforceFrameRate"]), ("webm", 600, 620, False))
        seq = [b for p, b in self.fake.posts if p == "/replay/sequence"][1]["cameraPosition"]
        self.assertTrue(all(1000 < k["value"]["y"] < 4000 for k in seq) and [k["time"] for k in seq] == sorted(k["time"] for k in seq))
        self.assertLess(abs(seq[0]["value"]["x"] - 9866), 6600)
        f = self.c.file(l[0]["url"].rsplit("/", 1)[1])
        f.unlink()
        self.assertEqual(len(self.c.list()), 1)                                   # apagou na pasta, sai da lista

    def test_replay_que_trava_depois_de_um_clipe(self):
        """O gravador do jogo às vezes deixa o replay mudo: os clipes que faltam saem de um replay novo."""
        self.c.enable()
        self.fake.hang = True
        self.c.record(self.mid, [{"a": 300 * n, "b": 300 * n + 12} for n in (1, 2, 3)])
        j = self.wait()
        self.assertEqual((j["error"], j["made"]), (None, 3))
        self.assertEqual(sum(p.endswith("/watch") for _, p, _ in self.fake.calls), 3)
        self.assertEqual(sum(p.endswith("/download") for _, p, _ in self.fake.calls), 1)

    def test_camera_mostra_a_chegada(self):
        view = {"tracks": {"3": {"p": [[540, 200, 200], [600, 700, 700], [621, 987, 441], [660, 987, 441]], "d": []}}, "kills": [[621, 987, 441, 3, 8, []]], "takes": []}
        with mock.patch.object(self.c, "ask") as ask:
            self.c.aim(view, {"a": 607, "b": 627, "x": 9870, "y": 4410, "who": "3"}, 627)
        keys = [c.args[1]["cameraPosition"] for c in ask.call_args_list if c.args[0] == "sequence"][0]
        end = keys[-1]["value"]
        self.assertTrue(300 < gap((keys[0]["value"]["x"], keys[0]["value"]["z"]), (end["x"], end["z"])) <= clips.LEAD + 1)
        self.assertLess(keys[1]["time"], 621)
        self.assertEqual([c.args[1]["cameraMode"] for c in ask.call_args_list if "cameraMode" in (c.args[1] or {})], ["top", "path"])

    def test_estados_do_download(self):
        self.c.enable()
        for state, say in (("incompatible", "patch"), ("missingOrExpired", "não guarda mais"), ("unsupported", "tipo de partida")):
            self.lol(FakeLol(state, self.rep["duration"]))
            self.c.record(self.mid, [{"a": 600, "b": 620}])
            self.assertIn(say, self.wait()["error"])
            self.assertFalse(self.fake.open)
        self.lol(FakeLol("novo", self.rep["duration"]))
        self.c.watch(self.mid, 812)
        self.assertIsNone(self.wait()["error"])
        self.assertTrue(self.fake.calls[0][1].endswith("/create"))
        self.assertEqual([b["time"] for p, b in self.fake.posts if p == "/replay/playback"], [812])
        self.lol(FakeLol("watch", 4000))                                          # outro replay já aberto
        self.fake.open = True
        self.c.record(self.mid, [{"a": 600, "b": 620}])
        self.assertIn("outro replay", self.wait()["error"])
        self.lol(FakeLol("download"))
        self.fake.phase = lambda: "InProgress"
        self.c.record(self.mid, [{"a": 600, "b": 620}])
        self.assertIn("Termine a partida", self.wait()["error"])
        with mock.patch.object(self.fake, "me", side_effect=ClientClosed()):
            self.c.watch(self.mid, 1)
            self.assertIn("cliente do LoL está fechado", self.wait()["error"])

    def test_parar_no_meio(self):
        self.c.enable()
        self.c.patience = 1
        self.fake.state = "checking"
        self.c.record(self.mid, [{"a": 600, "b": 620}])
        time.sleep(.1)
        self.c.halt.set()
        self.assertEqual(self.wait()["error"], "Parei a gravação.")

    def test_pedido_errado(self):
        self.c.enable()
        for bad in ([], [{"a": 10, "b": 10.5}], [{"a": 0, "b": 900}]):
            with self.assertRaises(ValueError):
                self.c.record(self.mid, bad)
        with self.assertRaises(KeyError):
            self.c.record("BR1_1", [{"a": 1, "b": 9}])
        self.assertFalse(self.c.busy)

    def test_liga_a_opcao_sem_estragar_o_arquivo(self):
        keep = config_dir() / "game-antes-do-app.cfg"
        keep.unlink(missing_ok=True)
        before = self.cfg_file.read_bytes()
        self.c.enable()
        self.assertEqual(self.cfg_file.read_bytes(), before.replace(b"[General]\r\n", b"[General]\r\nEnableReplayApi=1\r\n"))
        self.assertEqual((keep.read_bytes(), self.c.ready()), (before, True))
        self.c.enable()                                                          # de novo: não duplica
        self.assertEqual(self.cfg_file.read_bytes().count(b"EnableReplayApi"), 1)
        for text, want in ((b"[General]\nEnableReplayApi=0\nX=1\n", b"[General]\nEnableReplayApi=1\nX=1\n"), (b"[HUD]\r\nY=2\r\n", b"[General]\r\nEnableReplayApi=1\r\n[HUD]\r\nY=2\r\n"), (b"[General]", b"[General]\nEnableReplayApi=1\n")):
            self.cfg_file.write_bytes(text)
            self.c.enable()
            self.assertEqual(self.cfg_file.read_bytes(), want)
        self.cfg_file.write_bytes(before)
        with mock.patch.object(self.c, "_playing", lambda: True), self.assertRaisesRegex(RuntimeError, "aberto"):
            self.c.enable()
        self.assertEqual(self.cfg_file.read_bytes(), before)
        self.cfg_file.unlink()
        self.assertIsNone(self.c.ready())
        with self.assertRaisesRegex(RuntimeError, "game.cfg"):
            self.c.enable()

    def test_videos_do_proprio_lol(self):
        d = self.dir / "Highlights"
        d.mkdir()
        (d / f"16-24_BR1-{self.mid.split('_')[1]}_01.webm").write_bytes(b"a" * 5000)
        (d / "velho.webm").write_bytes(b"b" * 10)
        own = [v for v in self.c.list() if v["own"]]
        self.assertEqual({v["match"] for v in own}, {self.mid, None})
        self.assertIsNone(self.c.file("../../segredo"))
        self.assertIsNone(self.c.file("l99.webm"))

    def test_video_sai_em_pedacos(self):
        import app
        a = mock.Mock(svc=self.s, db=self.s.db)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), app.handler(a, False))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        d = self.dir / "Highlights"
        d.mkdir()
        (d / "x.webm").write_bytes(bytes(range(200)) * 5)
        def get(rng=None, key="l0.webm"):
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/clip/{key}", headers={"Range": rng} if rng else {})
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as r:
                    return r.status, r.headers.get("Content-Range"), r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.headers.get("Content-Range"), b""
        self.assertEqual(get()[::2], (200, bytes(range(200)) * 5))
        self.assertEqual(get("bytes=10-19"), (206, "bytes 10-19/1000", bytes(range(10, 20))))
        self.assertEqual(get("bytes=990-"), (206, "bytes 990-999/1000", bytes(range(190, 200))))
        self.assertEqual(get("bytes=-5")[1], "bytes 995-999/1000")
        self.assertEqual(get("bytes=2000-")[:2], (416, "bytes */1000"))
        self.assertEqual(get(key="c1.webm")[0], 404)


def config_dir():
    from fita import config
    return config.DATA


class Dossie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = Config()
        cfg.values.update(gemini_key="x", coach_level=2)
        db, st = base.fresh("dossie")
        cls.s = Service(cfg, db, demo.FakeClient(), demo.fake_opgg, demo.static)
        assert cls.s.run_now("sync") is None
        cls.asked = []
        cls.s.ai.talk = lambda cfg, system, text, tokens=0, data=False: (cls.asked.append((system, text)) or "resposta", "x")
        cls.mid = db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")["match_id"]

    def test_dossie_leva_a_partida_inteira(self):
        t = self.s.recap(self.mid)
        for part in ("PLACAR", "O PARECER DO APP", "OBJETIVOS", "LEITURA POSIÇÃO POR POSIÇÃO", "- TOPO", "- CAÇADOR", "- MEIO", "- ATIRADOR", "- SUPORTE", "MEUS ERROS", "NÚMEROS"):
            self.assertIn(part, t)
        self.assertNotRegex(t, r"None|Fulano|puuid|#BAN|Demo")                    # nada da conta de ninguém
        size = []
        for lv in (1, 2, 3, 4):
            self.s.cfg.values["coach_level"] = lv
            size.append(len(self.s.recap(self.mid)))
        self.s.cfg.values["coach_level"] = 2
        self.assertEqual(size, sorted(size))

    def test_nivel_muda_o_pedido(self):
        self.assertEqual(len({coach.system(n) for n in (1, 2, 3, 4)}), 4)
        for n in (1, 4):
            self.s.cfg.values["coach_level"] = n
            self.s.write_coach(self.mid)
            self.assertIn(coach.SHAPE[n], self.asked[-1][0])
        self.s.cfg.values["coach_level"] = 2
        for role in ("Topo:", "Caçador:", "Meio:", "Atirador:", "Suporte:"):
            self.assertIn(role, coach.system(2))

    def test_pergunta_livre(self):
        self.assertEqual(self.s.ask(self.mid, "  Por que perdi?  ", [{"q": "antes?", "a": "foi assim"}]), "resposta")
        system, text = self.asked[-1]
        self.assertIn("começando pela resposta", system)
        self.assertTrue(text.endswith("PERGUNTA: Por que perdi?") and "foi assim" in text and "MEUS ERROS" in text)
        self.s.ask("", "E no geral?", names={"visao": "Pouca visão"})
        self.assertIn("ÚLTIMAS 20 PARTIDAS", self.asked[-1][1])
        self.assertIn("OBJETIVOS QUE ELES LEVARAM", self.asked[-1][1])
        for bad in ("", "   "):
            with self.assertRaises(ValueError):
                self.s.ask(self.mid, bad)
        with mock.patch.dict(self.s.cfg.values, gemini_key=""), mock.patch.object(type(self.s.ai), "who", None), self.assertRaisesRegex(ValueError, "chave"):
            self.s.ask(self.mid, "oi")

    def test_coach_da_temporada_le_o_mapa(self):
        r = self.s.coach()
        self.assertEqual(r["presence"]["games"], 20)
        self.assertGreater(sum(r["presence"]["lost"].values()), 20)
        self.assertTrue(r["mates"] and all(x["n"] >= 3 and x["title"] for x in r["mates"]))
        codes_ = [e["code"] for e in self.s.repeats()[1][:6]]
        self.assertLessEqual(sum(c in reader.DYING for c in codes_), 3)

    def test_quadro_de_highlights(self):
        l = self.s.highlights()
        self.assertGreater(len(l), 10)
        self.assertEqual([h["score"] for h in l], sorted((h["score"] for h in l), reverse=True))
        self.assertTrue({"Backdoor", "Roubou o Dragão", "Quadra kill"} & {x for h in l for x in (h["title"], *h["tags"])})
        for h in l:
            self.assertEqual(len(h["stage"]["seats"]), 10)
            self.assertIn(h["tier"], "SABC")
        self.assertLess(len(json.dumps(l)) / len(l), 4000)

    def test_regulagem_salva(self):
        c = Config()
        c.update({"coach_level": 4})
        self.assertEqual(Config()["coach_level"], 4)
        c.update({"coach_level": 99})
        self.assertEqual(c["coach_level"], 4)
        c.update({"coach_level": 0})
        self.assertEqual(c["coach_level"], 1)
        c.update({"coach_level": 2})


if __name__ == "__main__":
    unittest.main()
