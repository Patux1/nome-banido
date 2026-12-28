"""O que pensa sobre a mesa da partida: sob medida, picks, rotas trocadas na mão, painéis e a IA que entra sozinha.

Roda junto com os outros: python -m unittest discover tests
"""
import json
import struct
import threading
import time
import unittest
import urllib.parse
import zlib
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import ai, config, demo, hud, live, opgg, panels, picks, pix, pros
from fita.config import Config
from fita.db import DB
from fita.service import Service

import mesa

TMP = old.TMP
IDS = {c["id"]: int(c["key"]) for c in mesa.champs().values()}
TEAMS = {"ad": "Aatrox LeeSin Zed Caitlyn Pyke", "ap": "Mordekaiser Amumu Ahri Ziggs Morgana", "tanques": "Ornn Sejuani Ahri Jinx Leona", "moles": "Garen Evelynn Lux Lucian Lulu",
         "cura": "DrMundo Olaf Vladimir Draven Soraka", "critico": "Tryndamere Viego Yasuo Jinx Leona"}
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
team = lambda k: [IDS[x] for x in TEAMS[k].split()]


def big(name, **cfg):
    c = Config(demo=True)
    c.values = dict(c.values, pool={}, weights=dict(config.DEFAULTS["weights"]), min_pick=0, **cfg)
    s = Service(c, DB(Path(TMP) / f"{name}.db"), demo.FakeClient(), demo.fake_opgg, mesa.static)
    s.st.refresh()
    s.gg = s.engine.gg = s.engine.lab.gg = s.aram.gg = mesa.Gg()
    return s


class SobMedida(unittest.TestCase):
    """Campeão por campeão, contra times que pedem coisas diferentes."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("medida")

    def made(self, champ, role, theirs, foe=None, **kw):
        l = team(theirs) if isinstance(theirs, str) else [IDS[x] for x in theirs]
        return self.s.tailor.build(IDS[champ], role, foe if foe is not None else l[ROLES.index(role)], l, **kw)

    only = lambda self, o, a, b: [i for i in o["full"] if self.s.st.stat(i, a) >= 20 and self.s.st.stat(i, b) < 20]

    def test_tanque_nao_compra_resistencia_magica_contra_time_so_fisico(self):
        o = self.made("Ornn", "TOP", "ad")
        self.assertEqual(self.only(o, "mr", "ar"), [])
        self.assertGreaterEqual(len([i for i in o["full"] if self.s.st.stat(i, "ar") >= 20]), 4)
        self.assertEqual(o["boots"], 3047)
        self.assertTrue(any("físico" in w for w in o["why"].values()))
        self.assertIn("físico", o["sub"])

    def test_build_inteira_do_painel_sem_dois_da_mesma_familia(self):
        """Faltou item para fechar os seis: a segunda opção de cada posição entra, mas não a que repete família."""
        dom, kill, ie = 3036, 3033, 3031
        self.assertTrue(self.s.st.clash(dom, [kill]))
        o = {"id": "popular", "title": "x", "items": [6672, ie, 3046], "full": [6672, ie, 3046, dom], "boots": 3006, "later": [[{"id": dom}, {"id": kill}], [{"id": kill}, {"id": 3072}]]}
        b = self.s.builds.follow(o)
        self.assertEqual(b["full"], [6672, ie, 3046, dom, 3072])
        self.assertEqual([x["id"] for x in b["fourth"]], [dom, kill, 3072])                                    # como opção do próximo item, as duas continuam na lista

    def test_tanque_nao_compra_armadura_contra_time_so_magico(self):
        o = self.made("Ornn", "TOP", "ap")
        self.assertEqual(self.only(o, "ar", "mr"), [])
        self.assertGreaterEqual(len(self.only(o, "mr", "ar")), 2)
        self.assertEqual(o["boots"], 3111)

    def test_carry_contra_tanque_leva_item_contra_tanque(self):
        st, cut = self.s.st, lambda o: sum(self.s.st.stat(i, "arpen") >= 25 or self.s.st.does(i, "vida") for i in o["full"])
        tank, soft = self.made("Jinx", "BOTTOM", ["Ornn", "Sejuani", "Ahri", "Caitlyn", "Leona"]), self.made("Jinx", "BOTTOM", "moles")
        self.assertGreater(cut(tank), cut(soft))
        pen = next(i for i in tank["full"] if st.stat(i, "arpen") >= 25)
        self.assertIn("Ornn", tank["why"][pen])
        kog = self.made("KogMaw", "BOTTOM", ["Ornn", "Sejuani", "Ahri", "Caitlyn", "Leona"])
        self.assertGreaterEqual(cut(kog), 2)

    def test_primeiro_item_responde_ao_rival_da_rota(self):
        """Mesmo time deles, rivais trocados: o que muda é o começo da build, não o fim."""
        l = [IDS[x] for x in "Darius Amumu Ahri Ziggs Morgana".split()]                       # só o rival bate no físico
        o = self.s.tailor.build(IDS["Ornn"], "TOP", IDS["Darius"], l)
        first = o["full"][0]
        self.assertGreaterEqual(self.s.st.stat(first, "ar"), 20)
        self.assertIn("Darius", o["why"][first])
        self.assertGreaterEqual(sum(self.s.st.stat(i, "mr") >= 20 for i in o["full"][2:]), 3)   # e do terceiro em diante vale o time
        w = self.s.tailor.table(IDS["Ornn"], "TOP", IDS["Darius"], l)
        self.assertEqual([self.s.tailor.lane(w, first, n) > 0 for n in (1, 2, 3, 4)], [True, True, False, False])

    def test_ficha_de_cada_inimigo(self):
        o = self.made("Ornn", "TOP", "cura")
        self.assertEqual([f["champ"] for f in o["foes"]], team("cura"))
        self.assertEqual([f["champ"] for f in o["foes"] if f["lane"]], [IDS["DrMundo"]])
        self.assertTrue(all(f["says"] and f["hp"] > 1500 and set(f["answer"]) <= {*o["full"], o["boots"]} for f in o["foes"]))
        self.assertIn("cura muito", next(f for f in o["foes"] if f["champ"] == IDS["Soraka"])["says"])

    def test_popular_que_ficou_de_fora_tem_motivo(self):
        seen = 0
        for me, role in (("Ornn", "TOP"), ("Jinx", "BOTTOM"), ("Ahri", "MIDDLE"), ("Leona", "UTILITY"), ("Darius", "TOP")):
            for k in TEAMS:
                if IDS[me] in team(k):
                    continue
                o = self.made(me, role, k)
                seen += len(o["out"])
                for x in o["out"]:
                    self.assertTrue(x["why"] and x["id"] not in o["full"])
                self.assertFalse([w for w in o["why"].values() if "  " in w or not w or w.endswith((" e", ","))])
        self.assertGreater(seen, 10)

    def test_jeito_pedido_na_mao(self):
        a = self.made("Malphite", "TOP", "ad")
        ways = [k for k, _ in a["ways"]]
        self.assertGreaterEqual(len(ways), 2)                                                    # tanque e mago
        for k in ways:
            o = self.made("Malphite", "TOP", "ad", how=k)
            self.assertEqual((o["how"], len(o["full"])), (k, 6))
        self.assertNotEqual(*[set(self.made("Malphite", "TOP", "ad", how=k)["full"]) for k in ways[:2]])
        self.assertEqual(self.made("Malphite", "TOP", "ad", how="nada disso")["how"], a["how"])

    def test_pouca_gente_na_mesa_nao_exagera(self):
        """Com um inimigo só à mostra não dá para concluir que o time é todo físico."""
        o = self.made("Ornn", "TOP", ["Darius"], IDS["Darius"])
        self.assertTrue(any(self.s.st.stat(i, "mr") >= 20 for i in o["full"]))
        self.assertFalse(any("ninguém do time deles" in x["why"] for x in o["out"]))


class Escolhas(unittest.TestCase):
    """Os picks com a mesma lógica."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("escolhas")

    def by(self, role, theirs, allies=None, foe=None, **kw):
        th = dict(zip(ROLES, team(theirs) if isinstance(theirs, str) else [IDS[x] if x else 0 for x in theirs]))
        res = self.s.picks.best(role, foe or th[role], allies or {}, th, set(th.values()), anyone=True, limit=40, **kw)
        return {c["champ"]: c for c in res["list"]}

    def test_quem_derrete_tanque_sobe_contra_tanque(self):
        a, b = self.by("BOTTOM", ["Ornn", "Sejuani", "Ahri", "Caitlyn", "Leona"]), self.by("BOTTOM", ["Riven", "Evelynn", "Lux", "Caitlyn", "Lulu"])
        rank = lambda r, c: sorted(r, key=lambda k: -r[k]["score"]).index(IDS[c])
        self.assertGreater(a[IDS["Vayne"]]["rules"], b[IDS["Vayne"]]["rules"] + 2)
        self.assertLessEqual(rank(a, "Vayne"), 1)
        self.assertTrue(any("derrete" in w and "Ornn" in w for w in a[IDS["Vayne"]]["why"]))
        self.assertGreater(a[IDS["Vayne"]]["score"], a[IDS["Ezreal"]]["score"])

    def test_tanque_sobe_quando_eles_batem_num_tipo_so(self):
        a, b = self.by("TOP", ["Riven", "LeeSin", "Zed", "Caitlyn", "Pyke"]), self.by("TOP", ["Riven", "Amumu", "Ahri", "Ziggs", "Morgana"])
        self.assertGreater(a[IDS["Malphite"]]["rules"], b[IDS["Malphite"]]["rules"])
        self.assertTrue(any("armadura segura todos" in w for w in a[IDS["Malphite"]]["why"]), a[IDS["Malphite"]]["why"])

    def test_time_so_fisico_pede_magia(self):
        ours = {"TOP": IDS["Darius"], "JUNGLE": IDS["LeeSin"], "BOTTOM": IDS["Jinx"], "UTILITY": IDS["Pyke"]}
        r = self.by("MIDDLE", ["Garen", "Viego", "Yasuo", "Caitlyn", "Lulu"], ours)
        self.assertTrue(any("equilibra" in w for w in r[IDS["Ahri"]]["why"]))
        self.assertTrue(any("só com dano físico" in w for w in r[IDS["Zed"]]["but"]) if IDS["Zed"] in r else True)
        self.assertGreater(r[IDS["Ahri"]]["rules"], r[IDS["Talon"]]["rules"])

    def test_cada_inimigo_aparece_uma_vez_e_o_rival_usa_numero(self):
        r = self.by("MIDDLE", "tanques")
        for c in r.values():
            self.assertEqual(sorted(v["champ"] for v in c["versus"]), sorted(team("tanques")))
            self.assertEqual([v["champ"] for v in c["versus"] if v["lane"]], [IDS["Ahri"]])
            self.assertTrue(0 <= c["score"] <= 100 and abs(c["rules"]) <= picks.CLASH + picks.NEED + 16)
            self.assertFalse([w for w in (*c["why"], *c["but"]) if not w or "  " in w])

    def test_qualquer_campeao_ignora_a_sua_mao(self):
        mine = IDS["Garen"]
        rows = lambda: self.s.picks.best("TOP", None, {}, {}, set(), anyone=True, limit=40)
        a = rows()
        self.s.db.set("mastery", {str(mine): 900_000})
        self.addCleanup(self.s.db.set, "mastery", {})
        b = rows()
        score = lambda r: {c["champ"]: round(c["score"], 6) for c in r["list"]}
        self.assertGreater(len(a["list"]), 15)
        self.assertEqual(score(a), score(b))                                                             # maestria não muda a nota aqui
        self.assertEqual([c["champ"] for c in b["list"] if not c["new"]], [mine])
        self.assertEqual((a["from_pool"], self.s.picks.best("TOP")["from_pool"]), (False, True))         # na lista dos seus, só entra ele
        self.assertEqual([c["champ"] for c in self.s.picks.best("TOP")["list"]], [mine])

    def test_junta_motivos_iguais(self):
        m = self.s.picks.merge
        self.assertEqual(m([(3, "derrete Ornn"), (2.5, "derrete Sejuani"), (2, "derrete Leona")], 3), ["derrete Ornn, Sejuani e Leona"])
        self.assertEqual(m([(2, "elimina Lux em um combo"), (1.9, "elimina Jinx em um combo"), (1, "derrete Ornn")], 3), ["elimina Lux e Jinx em um combo", "derrete Ornn"])
        self.assertEqual(m([(2, "a"), (1, "b"), (3, "c")], 2), ["c", "a"])
        go, dive = "{} não tem fuga quando você entra", "{} pula em você, que não tem fuga"
        self.assertEqual(m([(3, go.format("Jhin")), (2.5, go.format("Lux")), (2, go.format("Jinx"))], 3), ["Jhin, Lux e Jinx não têm fuga quando você entra"])
        self.assertEqual(m([(3, dive.format("Zed")), (2, dive.format("Kha'Zix"))], 2), ["Zed e Kha'Zix pulam em você, que não tem fuga"])
        self.assertEqual(m([(3, "derrete Nunu e Willump"), (2, "derrete Ornn"), (1, "derrete Leona")], 2), ["derrete Nunu e Willump, Ornn e Leona"])
        self.assertEqual(m([(4 - n, "derrete " + c) for n, c in enumerate("ABCD")], 3), ["derrete A, B e C", "derrete D"])      # quatro nomes na mesma frase já é lista demais


class Rotas(unittest.TestCase):
    """Quem joga em cada rota, e a troca na mão."""
    @classmethod
    def setUpClass(cls):
        cls.s = big("rotas")

    def setUp(self):
        self.x = self.s.seats
        self.x.clear()

    def test_deducao_pelas_rotas_de_costume(self):
        got, maybe = self.x.place(team("tanques"), "theirs")
        self.assertEqual((got, maybe), (dict(zip(ROLES, team("tanques"))), set()))
        got, _ = self.x.place([IDS["Leona"], IDS["Jinx"]], "theirs")
        self.assertEqual(got, {"UTILITY": IDS["Leona"], "BOTTOM": IDS["Jinx"]})

    def test_troca_na_mao_vence_tudo(self):
        l = team("tanques")
        self.x.now["theirs"], _ = self.x.place(l, "theirs")
        self.x.swap("theirs", "TOP", "MIDDLE")
        got, maybe = self.x.place(l, "theirs", {IDS["Ornn"]: "TOP", IDS["Ahri"]: "MIDDLE"})             # até do que o jogo diz
        self.assertEqual((got["TOP"], got["MIDDLE"], maybe), (IDS["Ahri"], IDS["Ornn"], set()))
        self.assertEqual({got[r] for r in ("JUNGLE", "BOTTOM", "UTILITY")}, {IDS["Sejuani"], IDS["Jinx"], IDS["Leona"]})
        self.assertEqual(self.s.foes.lanes(l)[IDS["Ornn"]], "MIDDLE")                                    # a build e os picks enxergam a troca
        self.assertTrue(self.x.touched)
        self.x.auto()
        self.assertEqual(self.x.place(l, "theirs")[0]["TOP"], IDS["Ornn"])

    def test_troca_com_lugar_vazio_e_duas_vezes(self):
        self.x.now.update(me="MIDDLE", ours={"TOP": IDS["Darius"]})
        self.x.swap("ours", "TOP", "MIDDLE")
        self.assertEqual((self.x.fix["me"], self.x.fix["ours"]), ("TOP", {IDS["Darius"]: "MIDDLE"}))
        self.x.now.update(me="TOP", ours={"MIDDLE": IDS["Darius"]})
        self.x.swap("ours", "TOP", "MIDDLE")                                                             # troca de volta
        self.assertEqual((self.x.fix["me"], self.x.fix["ours"]), ("MIDDLE", {IDS["Darius"]: "TOP"}))
        for bad in (("ours", "TOP", "LUA"), ("eles", "TOP", "MIDDLE"), ("theirs", "TOP", "MIDDLE")):
            with self.assertRaises(ValueError):
                self.x.swap(*bad)

    def test_placar_do_jogo(self):
        key = lambda p: p["c"]
        def players(theirs):
            side = lambda t, l: [{"team": t, "c": c, "position": r} for r, c in zip(ROLES, l)]
            return side("ORDER", [IDS[x] for x in "Darius Viego Syndra Lucian Lulu".split()]) + side("CHAOS", theirs)
        ps = players(team("tanques"))
        spot = self.x.spots(ps, ps[2], key)
        self.assertEqual([spot[id(p)] for p in ps], list(ROLES) * 2)
        self.x.swap("theirs", "BOTTOM", "UTILITY")
        spot = self.x.spots(ps, ps[2], key)
        self.assertEqual((spot[id(ps[8])], spot[id(ps[9])]), ("UTILITY", "BOTTOM"))
        for p in ps:                                                                                     # o jogo às vezes não diz rota nenhuma
            p["position"] = ""
        spot = self.x.spots(ps, ps[2], key, "MIDDLE")
        self.assertEqual(len(set(spot.values())), 5)
        self.assertEqual(spot[id(ps[2])], "MIDDLE")

    def test_seu_proprio_lugar(self):
        ps = [{"team": "ORDER", "c": IDS[x], "position": r} for r, x in zip(ROLES, "Darius Viego Syndra Lucian Lulu".split())]
        self.x.spots(ps, ps[2], lambda p: p["c"])
        self.x.swap("ours", "MIDDLE", "TOP")
        spot = self.x.spots(ps, ps[2], lambda p: p["c"])
        self.assertEqual((spot[id(ps[2])], spot[id(ps[0])], self.x.now["me"]), ("TOP", "MIDDLE", "TOP"))


class PaineisDoJogo(unittest.TestCase):
    def setUp(self):
        self.s = Service(Config(demo=True), old.fresh("paineis7")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.cfg.values = dict(config.DEFAULTS)
        self.s.st.refresh()

    def feed(self, t=1330, **kw):
        g = demo.live_packet(t)
        g.update(kw)
        self.s.hud.feed(g, live.sample(g))
        return panels.view(self.s)

    def test_fora_da_partida_nao_tem_nada(self):
        v = panels.view(self.s)
        self.assertEqual((v["playing"], [v[k] for k in ("farm", "gold", "lane", "plan", "objs", "rows", "dmg", "foes", "picks", "builds")]), (False, [None] * 10))

    def test_o_que_cada_painel_recebe(self):
        v = self.feed()
        f, g, l = v["farm"], v["gold"], v["lane"]
        self.assertTrue(v["playing"] and f["goal"] > 100 and f["diff"] == f["cs"] - f["goal"])
        self.assertEqual((g["foe"], l["name"], [r[0] for r in l["rows"]]), ("Zed", "Zed", ["Farm", "Ouro em itens", "Nível", "Abates"]))
        self.assertEqual((len(v["rows"]), len(v["foes"])), (5, 5))
        self.assertTrue(all(len(x["spells"]) == 2 and all(cd >= 60 for _, cd in x["spells"]) for x in v["foes"]))
        self.assertEqual(v["opts"], {"brief": "auto", "tilt": "auto", "cards": "sempre", "map": "sempre", "farm": "auto", "gold": "auto", "lane": "tab", "plan": "tab", "kit": "tab", "objs": "sempre", "rows": "nao", "dmg": "tab", "foes": "tab", "focus": "tab", "pace": "tab", "heal": "tab",
                                     "up": "sempre", "goal": "sempre", "board": "sempre", "xray": "sempre", "picks": "sempre", "builds": "sempre"})

    def test_nada_que_o_jogo_nao_mostra(self):
        """A Riot proíbe contar recarga de feitiço ou ultimate do inimigo, até na mão. Só a tabela, que é a mesma antes da partida."""
        a, b = self.feed(1330)["foes"], self.feed(1500)["foes"]
        self.assertEqual(a, b)                                                                           # não anda com o relógio
        v = self.feed()
        self.assertEqual([r[0] for r in v.pop("pace")][-1], "Visão por minuto")                           # a única visão que aparece é a sua
        text = json.dumps(v, ensure_ascii=False).lower()
        for word in ("vision", "ward", "visão", "cooldown", "posição"):
            self.assertNotIn(word, text)

    def test_config_antiga_vira_a_nova(self):
        up = Config.renew
        self.assertEqual(up({"hud_farm": True, "hud_gold": "sempre", "auto_pick": "popular"}), {"hud_farm": "auto", "hud_gold": "auto", "auto_pick": "medida", "film_told": False, "ver": 5})
        self.assertEqual(up({"hud_farm": False, "hud_gold": "nao", "auto_pick": "vence"}), {"hud_farm": "nao", "hud_gold": "nao", "auto_pick": "vence", "film_told": False, "ver": 5})
        self.assertEqual(up({"hud_farm": "sempre", "auto_pick": "popular", "ver": 2}), {"hud_farm": "sempre", "auto_pick": "popular", "film_told": False, "ver": 5})      # os painéis já são da nova: ficam como estão
        self.assertEqual(up({"film_told": True, "ver": 3}), {"film_told": False, "ver": 5})                   # topou filmar o Rift, e agora são todos os modos: o aviso volta
        self.assertEqual(up({"film_told": True, "ver": 5}), {"film_told": True, "ver": 5})

    def test_config_recusa_o_que_nao_existe(self):
        c = Config(demo=True)
        for bad in ({"hud_farm": True}, {"hud_objs": "auto"}, {"hud_gold": "x"}, {"auto_pick": "x"}):
            with self.assertRaises(ValueError):
                c.update(bad)
        c.update({"hud_farm": "auto", "hud_was": {"farm": "auto", "nada": "tab", "rows": 7}, "ver": 99, "hud_pos": {"farm": [10.7, "20"], "menu": [7, 8], "x": [1, 2]}})
        self.assertEqual((c["hud_farm"], c["hud_was"], c["ver"], c["hud_pos"]), ("auto", {"farm": "auto"}, config.DEFAULTS["ver"], {"farm": [10, 20], "menu": [7, 8]}))
        c.path.unlink()

    def test_feitico_pelo_nome_interno(self):
        g = demo.live_packet(600)
        p = g["allPlayers"][0]
        name = lambda a, b: dict(p, summonerSpells={"summonerSpellOne": {"rawDisplayName": a}, "summonerSpellTwo": {"rawDisplayName": b}})
        self.assertEqual(self.s.hud.spells(name("GeneratedTip_SummonerSpell_SummonerFlash_DisplayName", "GeneratedTip_SummonerSpell_SummonerTeleportUpgrade_DisplayName")), [4, 12])
        self.assertEqual(self.s.hud.spells(name("coisa nova", "")), [])


class Icones(unittest.TestCase):
    @staticmethod
    def png(w, h, color, rows, extra=b""):
        """PNG com todos os filtros de linha, um por linha, para conferir o leitor."""
        step, last, out = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color], bytes(w * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]), b""
        for y, row in enumerate(rows):
            f, line = y % 5, bytearray()
            for i, v in enumerate(row):
                a, b, c = row[i - step] if i >= step else 0, last[i], last[i - step] if i >= step else 0
                p = a + b - c
                near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
                line.append((v - (0, a, b, (a + b) // 2, near)[f]) & 255)
            out += bytes([f]) + bytes(line)
            last = row
        part = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
        return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, color, 0, 0, 0)) + extra + part(b"IDAT", zlib.compress(out)) + part(b"IEND", b"")

    def test_le_todo_tipo_de_png_que_o_jogo_usa(self):
        import random
        r = random.Random(3)
        for color, step in ((6, 4), (2, 3), (4, 2), (0, 1)):
            rows = [bytes(r.randrange(256) for _ in range(7 * step)) for _ in range(11)]
            w, h, px = pix.decode(self.png(7, 11, color, rows))
            self.assertEqual((w, h, len(px)), (7, 11, 7 * 11 * 4))
            if color == 6:
                self.assertEqual(px, b"".join(rows))
            elif color == 2:
                self.assertEqual(px[4 * 3:4 * 3 + 4], rows[0][9:12] + b"\xff")
        part = lambda k, b: struct.pack(">I", len(b)) + k + b + b"\0\0\0\0"
        w, h, px = pix.decode(self.png(2, 1, 3, [bytes([1, 0])], part(b"PLTE", bytes([9, 8, 7, 1, 2, 3])) + part(b"tRNS", bytes([0]))))
        self.assertEqual(px, bytes([1, 2, 3, 255, 9, 8, 7, 0]))
        self.assertEqual(pix.decode(pix.encode(2, 1, px)), (2, 1, px))                                    # vai e volta igual
        for bad in (b"GIF89a", b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 16, 6, 0, 0, 0))):
            with self.assertRaises(ValueError):
                pix.decode(bad)

    def test_encolhe_com_canto_redondo(self):
        px = bytes([200, 100, 50, 255]) * (40 * 40)
        w, h, out = pix.decode(pix.shrink(40, 40, px, 20))
        self.assertEqual((w, h, out[3], out[4 * (10 * 20 + 10):4 * (10 * 20 + 10) + 4]), (20, 20, 0, bytes([200, 100, 50, 255])))
        self.assertEqual(pix.decode(pix.shrink(40, 40, px, 20, 0))[2][:4], bytes([200, 100, 50, 255]))

    def test_guarda_e_recusa_o_que_nao_existe(self):
        _, st = old.fresh("icones")
        asked = []
        box = pix.Icons(st, lambda *a: (asked.append(a), pix.encode(8, 8, bytes([1, 2, 3, 255]) * 64))[1])
        a = box.get("champ", 103, 30)
        self.assertEqual((box.get("champ", 103, 30), len(asked)), (a, 1))
        for bad in (("champ", 99999), ("item", 1), ("nada", 103)):
            with self.assertRaises(KeyError):
                box.get(*bad, 30)
        self.assertEqual(pix.decode(box.get("rune", 8112, 5000))[0], 96)                                  # tamanho absurdo é cortado


class IaSozinha(unittest.TestCase):
    """Quando ela entra, quantas vezes, e o que acontece com o que ela montou."""
    def setUp(self):
        self.s = Service(Config(demo=True), old.fresh("ia7")[0], demo.FakeClient(), demo.fake_opgg, demo.static)
        self.s.cfg.values = dict(config.DEFAULTS, gemini_key="k")
        self.s.st.refresh()
        self.asked = []

        def talk(cfg, system, text, *a):
            self.asked.append(text)
            return '{"pagina": 0, "caminho": [], "depois": [], "plano": {"rota": "x"}}', "gemini-3.8-flash"
        self.s.ai.talk = talk

    def wait(self):
        for _ in range(200):
            if not self.s.ai.job or not self.s.ai.job["busy"]:
                return
            time.sleep(.02)

    def watch(self, enemy, theirs):
        out = self.s.ai.watch(103, "MIDDLE", enemy, theirs, {"TOP": 122})
        self.wait()
        return out

    def test_entra_quando_da_para_pensar(self):
        self.assertFalse(self.watch(None, [64]))                                # um inimigo que nem é o rival: cedo demais
        self.assertTrue(self.watch(238, [238]))
        self.assertFalse(self.watch(238, [238]))                                # mesma mesa: não gasta outro pedido
        self.assertFalse(self.watch(238, [238, 64, 51]))                        # só apareceu mais gente: espera fechar
        self.assertTrue(self.watch(238, [238, 64, 51, 16, 86]))
        self.assertTrue(self.watch(64, [238, 64, 51, 16, 86]))                  # rival corrigido
        self.assertFalse(self.watch(86, [238, 64, 51, 16, 86]))                 # três por partida é o teto
        self.assertEqual(len(self.asked), ai.TIMES)
        self.s.ai.new_game()
        self.assertTrue(self.watch(238, [238]))

    def test_so_com_chave_e_o_claude_so_se_pedir(self):
        a, v = self.s.ai, self.s.cfg.values
        with mock.patch.object(a, "talk", ai.chat):
            self.assertTrue(a.auto)
            v.update(claude_key="c")
            self.assertFalse(a.auto)                                            # Claude é cobrado: só entra sozinho se você ligar
            v.update(ai_auto=True)
            self.assertTrue(a.auto)
            v.update(claude_key="", ai_auto=False)
            self.assertFalse(a.auto)
            v.update(gemini_key="", ai_auto=True)
            self.assertFalse(a.auto)
            self.assertFalse(a.watch(103, "MIDDLE", 238, [238]))

    def test_o_que_ela_montou_vale_enquanto_a_mesa_for_a_mesma(self):
        self.watch(238, [238, 64])
        a = self.s.ai
        self.assertEqual(a.last(103, "MIDDLE", 238, [238, 64])["tags"], [])
        self.assertEqual(a.last(103, "MIDDLE", 238, [238, 64, 51])["tags"], ["antes de Caitlyn aparecer"])
        self.assertIsNone(a.last(103, "MIDDLE", 134, [134, 64]))
        self.assertIsNone(a.last(103, "TOP", 238, [238, 64]))
        self.assertEqual([o["id"] for o in self.s.builds.view(103, "MIDDLE", 238, [238, 64])["options"]][:3], ["medida", "ia", "popular"])
        text = self.asked[0]
        self.assertIn("RIVAL DA ROTA", text)
        self.assertIn("MEU TIME", text)
        self.assertNotIn("Demo#", text)                                         # nome da conta não vai para lá

    def test_erro_nao_trava_e_tenta_de_novo_depois(self):
        good, self.s.ai.talk = self.s.ai.talk, lambda *a: (_ for _ in ()).throw(ai.AiError("lotado"))
        self.assertTrue(self.watch(238, [238]))
        self.assertEqual(self.s.ai.view()["error"], "lotado")
        self.s.ai.talk = good
        self.assertFalse(self.watch(238, [238]))                                # acabou de falhar: dá um tempo
        self.s.ai.job["at"] -= 60
        self.assertTrue(self.watch(238, [238]))
        self.assertIsNone(self.s.ai.view()["error"])

    def test_coach_automatico(self):
        s = self.s
        s.cfg.values["my_matches"] = 5
        s.run_now("sync")
        s.ai.talk = lambda *a: ("Você jogou bem.", "x")
        r = s.db.one("SELECT match_id, ts FROM mine ORDER BY ts DESC LIMIT 1")
        s.db.run("UPDATE mine SET ts=? WHERE match_id=?", int((time.time() - 10 * 3600) * 1000), r["match_id"])
        first = s.db.one("SELECT match_id FROM mine ORDER BY ts DESC LIMIT 1")["match_id"]
        s.db.run("UPDATE mine SET ts=?, duration=1500 WHERE match_id=?", int((time.time() - 9 * 3600) * 1000), first)
        self.assertFalse(s.auto_coach())                                        # partida de horas atrás: não gasta a cota com ela
        s.db.run("UPDATE mine SET ts=? WHERE match_id=?", int((time.time() - 1800) * 1000), first)
        self.assertTrue(s.auto_coach())
        self.assertFalse(s.auto_coach())                                        # uma vez só
        self.assertEqual(s.db.one("SELECT coach FROM mine WHERE match_id=?", first)["coach"], "Você jogou bem.")

    def test_extras_do_gemini_caem_fora_se_ele_nao_aceita(self):
        bad = 400, b'{"error": {"code": 400, "message": "Unknown name \\"thinkingLevel\\"", "status": "INVALID_ARGUMENT"}}'
        got, left = [], [old.Conversa.LIST, bad, old.Conversa.OI, old.Conversa.OI]

        def fn(h, body):
            got.append(json.loads(body) if body else None)
            return (*left.pop(0), {})
        srv, port = old.serve(fn)
        self.addCleanup(srv.shutdown)
        with mock.patch.multiple(ai, GEMINI=f"http://127.0.0.1:{port}/v1beta/models", PAUSE=0, _models={}, _busy={}, _plain=set()):
            cfg = {"claude_key": "", "gemini_key": "k", "claude_model": "x"}
            self.assertEqual(ai.chat(cfg, "s", "p", 100, True)[0], "oi")
            self.assertEqual(ai.chat(cfg, "s", "p", 100, True)[0], "oi")
        kinds = ["responseMimeType" in b["generationConfig"] for b in got if b]
        self.assertEqual(kinds, [True, False, False])                           # tentou uma vez, aprendeu, e não insiste


def card(nick, real, account, team=None):
    """Uma ficha de pro no formato que o OP.GG devolve de verdade."""
    name, tag = account.split("#")
    return json.dumps({"data": {"player": {"nickname": nick, "real_name": real, "region": "kr", "team": {"id": 9, "name": team, "short_name": "X", "image_url": "https://x/y.png"} if team else None,
                                           "riot_id": {"game_name": name, "tagline": tag, "full": account}, "aliases": [nick, real]}}, "suggestions": []})


class EloDosPros(unittest.TestCase):
    P = {"nick": "Faker", "name": "Lee Sang-hyeok", "native": "이상혁", "team": "T1", "accounts": {}, "servers": ["KR"]}

    def service(self, name, send=demo.fake_opgg):
        s = Service(Config(demo=True), old.fresh(name)[0], demo.FakeClient(), send, demo.static)
        s.st.refresh()
        s.pros.source = demo.fake_wiki
        return s

    def test_le_a_ficha_do_pro(self):
        self.assertEqual(opgg.pro_card(json.loads(card("Faker", "Lee Sang-hyeok (이상혁)", "Hide on bush#KR1", "T1"))),
                         {"nick": "Faker", "real": "Lee Sang-hyeok (이상혁)", "name": "Hide on bush", "tag": "KR1", "team": "T1"})
        for empty in (None, {}, [], {"data": {}}, {"data": {"player": None}}, {"data": {"player": {"nickname": "A", "riot_id": None}}}, {"data": {"player": {"riot_id": {"game_name": "A"}}}}, "texto", 7):
            self.assertIsNone(opgg.pro_card(empty))
        self.assertEqual(opgg.dig({"data": [{"x": 1}, {"summoner": {"league_stats": [3]}}]}, "league_stats"), [3])
        self.assertIsNone(opgg.dig({"data": [1, None, "a"]}, "league_stats"))

    def test_mesmo_time_com_outro_nome(self):
        same = pros.same_team
        for a, b in (("T1", "T1 Esports"), ("Hanwha Life Esports", "HLE"), ("Gen.G", "Gen.G Esports"), ("G2 Esports", "G2"), ("Dplus KIA", "Dplus Kia")):
            self.assertTrue(same(a, b), (a, b))
        for a, b in (("T1", "KT Rolster"), (None, "T1"), ("T1", ""), (None, None)):
            self.assertFalse(same(a, b), (a, b))

    def test_so_vale_se_for_a_mesma_pessoa(self):
        same = lambda got, real, at=None, **p: pros.same_person({**self.P, **p}, {"nick": got, "real": real, "team": at})
        self.assertTrue(same("faker", "Lee Sang-hyeok (이상혁)"))
        self.assertTrue(same("Oner", "Moon Hyeon-joon (문현준)", nick="Oner", name="Mun Hyeon-jun", native="문현준"))                 # romanização diferente, mesmo nome em coreano
        self.assertTrue(same("Razork", "Iván Martín Díaz", nick="Razork", name="Ivan Martin Diaz", native=""))
        self.assertTrue(same("Grevthar", "Daniel Xavier", "RED Canids", nick="Grevthar", name="Daniel Xavier Ferreira", native="", team="KaBuM! Ilha das Lendas"))      # trocou de time: continua sendo ele
        self.assertTrue(same("Nguyen", "Nguyen Hoang Dat", nick="Nguyen", name="Nguyễn Hoàng Đạt", native=""))
        self.assertTrue(same("Fulano", "", "paiN Gaming", nick="Fulano", name="", native="", team="paiN Gaming"))                      # sem nome para comparar, vale o time
        self.assertFalse(same("Fulano", "", "LOUD", nick="Fulano", name="", native="", team="paiN Gaming"))
        self.assertFalse(same("Fulano", "", None, nick="Fulano", name="", native="", team="paiN Gaming"))
        self.assertFalse(same("Outro", "Lee Sang-hyeok (이상혁)", "T1"))                                                               # mesmo nome de batismo, outro apelido: é outra pessoa
        self.assertFalse(same("Faker", "Fulano de Tal", "Progamer"))
        self.assertFalse(same("", "", "T1", nick="名前"))

    def test_contas_da_leaguepedia(self):
        f = pros.wiki_accounts
        self.assertEqual(f("'''KR:''' Hide on bush#KR1<br>'''EUW:''' Hide on bush#61151<br>'''CN:''' dakjshdkj<br>'''BR:''' 19960507"), {"KR": [["Hide on bush", "KR1"]], "EUW": [["Hide on bush", "61151"]]})
        self.assertEqual(f("'''EUW''': VJBYYTF0AO#EUW <br> 2001 05 09 #2001"), {"EUW": [["VJBYYTF0AO", "EUW"], ["2001 05 09", "2001"]]})
        self.assertEqual(f("'''KR:''' suis#kr7; Kiruru#kr7 <br> '''EUW:''' Dkdldb#516"), {"KR": [["suis", "kr7"], ["Kiruru", "kr7"]], "EUW": [["Dkdldb", "516"]]})
        self.assertEqual(f("'''KR:''' 강 철#샤 넬, 허거덩#0303"), {"KR": [["강 철", "샤 넬"], ["허거덩", "0303"]]})
        self.assertEqual(f("'''CN:''' alguém#1234<br>'''BR''': Namiru#peace"), {"BR": [["Namiru", "peace"]]})      # o servidor da China não está no OP.GG
        for empty in ("", "ruanxiu (KR)", "'''KR:'''", "Sem servidor#BR1", "'''KR:''' #KR1"):
            self.assertEqual(f(empty), {}, empty)

    def test_procura_pelo_nome_se_o_apelido_leva_a_outra_pessoa(self):
        asked = []

        def send(tool, args):
            asked.append((tool, args.get("player_name") or args.get("game_name"), args["region"]))
            if tool == "lol_get_pro_player_riot_id":
                return {"Faker": card("Outro", "Fulano de Tal", "Faker#0000", "Progamer"), "이상혁": card("Faker", "Lee Sang-hyeok (이상혁)", "Hide on bush#KR1", "T1")}[args["player_name"]]
            return demo.fake_opgg(tool, args)
        s = self.service("elo1", send)
        r = s.pros.rank_of(self.P)
        self.assertEqual((r["region"], r["tier"] in pros.ORDER), ("KR", True))
        self.assertEqual([a[1] for a in asked], ["Faker", "이상혁", "Hide on bush"])
        self.assertEqual(s.pros.rank_of(self.P), r)
        self.assertEqual(len(asked), 3)                                          # na segunda vez sai tudo do cache

    def test_usa_a_leaguepedia_se_o_opgg_nao_conhece(self):
        def send(tool, args):
            if tool == "lol_get_pro_player_riot_id":
                raise opgg.OpggError("sem-dado")
            if args["game_name"] == "velha":                                     # conta que mudou de nome: o OP.GG não acha
                raise opgg.OpggError("sem-dado")
            return demo.fake_opgg(tool, args)
        s = self.service("elo2", send)
        self.assertEqual(s.pros.rank_of({**self.P, "servers": ["EUW", "KR"], "accounts": {"KR": [["velha", "KR1"], ["nova", "KR1"]]}})["region"], "KR")
        self.assertIsNone(s.pros.rank_of(self.P))

    def test_conta_parada_nao_esconde_a_boa(self):
        tiers, asked = {"parada": "EMERALD", "boa": "CHALLENGER", "outra": "GRANDMASTER"}, []

        def send(tool, args):
            if tool == "lol_get_pro_player_riot_id":
                raise opgg.OpggError("sem-dado")
            asked.append(args["game_name"])
            return json.dumps({"data": {"summoner": {"league_stats": [{"game_type": "FLEXRANKED", "tier_info": {"tier": "IRON", "division": 4, "lp": 1}},
                                                                      {"game_type": "SOLORANKED", "tier_info": {"tier": tiers.get(args["game_name"]), "division": 1, "lp": 75}}]}}})
        s = self.service("elo8", send)
        r = s.pros.rank_of({**self.P, "servers": ["EUW"], "accounts": {"EUW": [["parada", "EUW"]], "NA": [["boa", "NA1"], ["nem olha", "NA1"]], "KR": [["outra", "KR1"]]}})
        self.assertEqual((r["tier"], r["region"], asked), ("CHALLENGER", "NA", ["parada", "boa"]))               # achou Desafiante: não precisa olhar a Coreia
        self.assertEqual(s.pros.rank_of({**self.P, "servers": ["EUW"], "accounts": {"EUW": [["parada", "EUW"]], "BR": [["sem elo", "BR1"]]}})["tier"], "EMERALD")     # só tem essa: é ela mesmo

    def test_servidor_da_liga_primeiro(self):
        s = self.service("elo5")
        rows = {o["title"]: o["who"]["ident"] for o in s.pros.pros(103, "MIDDLE")["list"]}
        self.assertEqual({t: p["servers"] for t, p in rows.items()}, {"Jaguatirica": ["BR"], "Onça": ["KR"], "Quati": ["EUW"], "Lontra": ["BR"]})
        base = demo.fake_wiki(103, "MIDDLE")[0]
        for league, home, want in (("LoL EMEA Championship", "Korea", ["EUW", "KR"]), ("League of Legends Championship Pacific", "Asia Pacific", ["TW", "KR"]), ("World Championship", "", ["KR"]), ("World Championship", "China", ["KR"])):
            got = s.pros.read(103, "MIDDLE", [{**base, "League": league, "Residency": home}])[0]["who"]["ident"]["servers"]
            self.assertEqual(got, want, (league, home))

    def test_ranks_do_demo_e_em_levas(self):
        s = self.service("elo3")
        rows, got = {o["title"]: o["id"] for o in s.pros.pros(103, "MIDDLE")["list"]}, s.pros.ranks(103, "MIDDLE")
        self.assertFalse(got["more"])
        self.assertEqual({t: got["ranks"][i]["region"] for t, i in rows.items() if i in got["ranks"]}, {"Jaguatirica": "BR", "Onça": "KR", "Quati": "EUW"})      # a Lontra ninguém conhece
        self.assertTrue(all(r["tier"] in pros.ORDER for r in got["ranks"].values()))
        s, n, seen = self.service("elo4"), 0, []
        real_one = s.pros.rank_of
        with mock.patch.object(s.pros, "rank_of", lambda p: seen.append(p["nick"]) or time.sleep(.02) or real_one(p)):
            first = s.pros.ranks(103, "MIDDLE", secs=.01)
            self.assertTrue(first["more"] and len(seen) == 1)                    # passou do tempo: devolve o que já tem
            self.assertEqual(s.pros.ranks(103, "MIDDLE"), got)
        with mock.patch.object(s.gg, "pro", mock.Mock(side_effect=opgg.OpggError("sem internet"))):
            self.assertEqual(s.pros.ranks(103, "MIDDLE"), {"ranks": {}, "more": False})

    def test_consulta_que_a_leaguepedia_aceita(self):
        url = self.service("elo7").pros.query(103, "MIDDLE")
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        names = [f.split("=")[1] for f in q["fields"].split(",")]
        self.assertEqual(sorted(names), sorted(pros.FIELDS.values()))
        self.assertFalse({n.upper() for n in names} & {"FROM", "WHERE", "ORDER", "GROUP", "SELECT", "BY", "AS", "ON", "IN", "KEY", "LIMIT", "TO"})      # palavra do SQL como apelido de coluna derruba tudo
        self.assertEqual({t.split("=")[1] for t in q["tables"].split(",")}, {f.split(".")[0] for f in q["join_on"].replace("=", ",").split(",")})        # toda tabela tem com quem se juntar

    def test_linhas_com_codigo_de_html(self):
        s = self.service("elo6")
        s.pros.source = None
        row = {**demo.fake_wiki(103, "MIDDLE")[0], "Name": "Nicholas&nbsp;Antonio &quot;Nick&quot; Abbott", "Accounts": "'''BR''': A &amp; B#BR1"}
        p = s.pros.take(103, "MIDDLE", [row])["list"][0]["who"]["ident"]
        self.assertEqual((p["name"], p["accounts"]), ('Nicholas Antonio "Nick" Abbott', {"BR": [["A & B", "BR1"]]}))
        old_row = {k: v for k, v in row.items() if k not in ("Name", "Native", "Residency", "Accounts")}
        self.assertEqual(s.pros.take(103, "MIDDLE", [old_row])["list"][0]["who"]["ident"]["name"], "")            # linha sem os campos novos não quebra


class TierList(unittest.TestCase):
    def test_todas_as_rotas_na_ordem_do_opgg(self):
        s = big("tiers")
        t = s.engine.lab.tiers()
        self.assertEqual(set(t["roles"]), set(ROLES))
        for r, l in t["roles"].items():
            self.assertTrue(l and all(c["grade"] in ("S+", "S", "A", "B", "C", "D") for c in l), r)
            self.assertEqual(len({c["champ"] for c in l}), len(l))
            order = ["S+", "S", "A", "B", "C", "D"]
            self.assertEqual([order.index(c["grade"]) for c in l], sorted(order.index(c["grade"]) for c in l))


class ServidorNovo(unittest.TestCase):
    """As rotas novas, com o app inteiro no modo demo."""
    @classmethod
    def setUpClass(cls):
        import app
        demo.OFFLINE = True                                                                              # os ícones de verdade viriam da internet
        cls.app = app.App(True)
        cls.app.begin()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.handler(cls.app, False))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.app.stop.set()
        cls.srv.shutdown()

    call = old.Servidor.call

    def go(self, path, body=None):
        code, raw = self.call(path, body, **({"X-Fita": "1"} if body is not None else {}))
        return code, json.loads(raw)

    def scene(self, name, test):
        self.go("/api/demo", {"scene": name})
        for _ in range(150):
            d = self.go("/api/now")[1]
            if test(d):
                return d
            time.sleep(.05)
        self.fail(f"a cena {name} não ficou pronta: {json.dumps(d)[:400]}")

    def test_troca_de_rota_na_selecao(self):
        d = self.scene("picks", lambda d: (d["draft"] or {}).get("seats") and d["draft"]["picks"])["draft"]
        self.assertEqual((d["role"], d["foe"], d["seats"]["touched"]), ("MIDDLE", 238, False))
        self.assertEqual(self.go("/api/lanes", {"side": "theirs", "a": "MIDDLE", "b": "JUNGLE"})[0], 200)
        for _ in range(100):
            n = self.go("/api/now")[1]["draft"]
            if n["seats"]["touched"] and n["picks"] and not n["busy"]:       # os picks da mesa anterior ficam na tela até os novos chegarem
                break
            time.sleep(.05)
        self.assertEqual((n["foe"], n["seats"]["theirs"]["JUNGLE"]), (64, 238))
        self.assertTrue(any("Lee Sin" in w for c in n["picks"] for w in c["why"]))
        self.assertEqual(self.go("/api/lanes", {"side": "theirs", "a": "x", "b": "y"})[0], 400)
        self.go("/api/lanes", {"reset": True})
        for _ in range(100):
            n = self.go("/api/now")[1]["draft"]
            if not n["seats"]["touched"]:
                break
            time.sleep(.05)
        self.assertEqual(n["foe"], 238)

    def test_troca_de_rota_na_partida(self):
        d = self.scene("jogo", lambda d: d["hud"] and (d["game"] or {}).get("plan"))
        self.assertEqual(d["game"]["foe"], 238)
        self.go("/api/lanes", {"side": "theirs", "a": "MIDDLE", "b": "TOP"})
        for _ in range(120):
            n = self.go("/api/now")[1]
            if (n["game"] or {}).get("foe") not in (None, 238) and n["hud"]["duel"]["foe"] != 238:
                break
            time.sleep(.05)
        self.assertEqual((n["game"]["foe"], n["hud"]["duel"]["foe"]), (d["game"]["theirs"]["TOP"],) * 2)
        self.go("/api/lanes", {"reset": True})

    def test_raio_x_acompanha_a_troca_de_rota(self):
        self.scene("jogo", lambda d: (d["scout"] or {}).get("state") == "pronto" and d["hud"])
        self.go("/api/lanes", {"reset": True})
        x = self.app.svc.scout
        row = next(r for r in x.list if r["name"] and not r["ours"])
        with mock.patch.dict(row, games=[{"champ": 1, "win": n % 2 == 0, "d": 5, "ka": .5, "ka_n": 9, "cs": 6, "fb": False, "smite": True} for n in range(20)]):
            words = lambda lanes: (setattr(self.app.svc.seats, "now", {"me": "MIDDLE", "ours": {}, "theirs": lanes}), [t for r in x.view()["list"] if r["champ"] == row["champ"] and not r["ours"] for t, _ in r["tags"]])[1]
            self.assertIn("Costuma jogar na selva, não nesta rota", words({"TOP": row["champ"]}))
            self.assertNotIn("Costuma jogar na selva, não nesta rota", words({"JUNGLE": row["champ"]}))

    def test_picks_de_uma_mesa_montada(self):
        code, r = self.go("/api/picks", {"role": "MIDDLE", "foe": 238, "theirs": [238, 86], "ours": [122], "limit": 5})
        self.assertEqual((code, r["role"]), (200, "MIDDLE"))
        self.assertTrue(r["list"] and not {238, 86, 122} & {c["champ"] for c in r["list"]})
        self.assertEqual(self.go("/api/picks", {})[0], 200)

    def test_tirar_e_por_painel(self):
        show = lambda k, on: (self.go("/api/hud", {"show": {k: on}}), self.app.cfg["hud_" + k])[1]
        self.assertEqual([show("rows", False), show("rows", True)], ["nao", "tab"])                        # volta como estava, não ligado para sempre
        self.assertEqual([show("farm", False), show("farm", False), show("farm", True)], ["nao", "nao", "auto"])
        self.assertEqual(self.go("/api/hud", {"show": {"nada": True}, "pos": {"farm": [5, 6]}})[0], 200)
        self.assertEqual(self.go("/api/overlay")[1]["pos"], {"farm": [5, 6]})
        self.go("/api/hud", {"reset": True})
        self.assertEqual(self.go("/api/overlay")[1]["pos"], {})

    def test_demo_de_versao_antiga_e_refeito(self):
        """Quem abriu o modo demo numa versão anterior tem um banco pronto no formato de lá."""
        n = lambda: [self.app.db.one(f"SELECT COUNT(*) c FROM {t}")["c"] for t in ("mine", "live")]
        before = n()
        self.app.db.set("rows_version", 1)
        self.app._demo()
        self.assertEqual((n(), before[1]), (before, 1))

    def test_o_resto(self):
        self.assertEqual({len(v) > 0 for v in self.go("/api/tiers")[1]["roles"].values()}, {True})
        self.assertTrue(self.go("/api/ranks?champ=103&role=MIDDLE")[1])
        code, raw = self.call("/img/champ/103/40.png")
        self.assertEqual((code, pix.decode(raw)[:2]), (200, (40, 40)))
        self.assertEqual([self.call(p)[0] for p in ("/img/champ/99999/40.png", "/img/x/1/40.png", "/img/champ/abc/40.png", "/img/champ/1")], [404] * 4)


if __name__ == "__main__":
    unittest.main()
