"""As cartas do ARAM: Desordem: o tier de cada uma, o nome lido na tela e o selo em cima dela.

Roda junto com os outros: python -m unittest discover tests. No Windows, também lê um texto de verdade com o leitor do sistema.
"""
import ctypes
import json
import struct
import sys
import threading
import time
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

import test_fita as old      # antes de qualquer coisa do app: é ele que aponta os dados para uma pasta temporária

from fita import cards, demo, eye, grades, panels, seal
from fita.config import Config

try:
    from fita import overlay                 # precisa do tkinter, que nem todo Python tem
except ImportError:
    overlay = None

WIN = sys.platform == "win32"
W, H = 1920, 1080
MID = [round(W / 2 + k * cards.PITCH * H) for k in (-1, 0, 1)]         # o meio de cada carta


class Banco(dict):
    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))

    def close(self):
        pass


def closed(*_):
    raise RuntimeError("cliente fechado")


def shelf(get=demo.fake_cards, client=closed):
    """As cartas com a tabela do modo demo já baixada."""
    c = cards.Cards(SimpleNamespace(db=Banco(), client=SimpleNamespace(get=client), cfg={"hud_cards": "sempre"}))
    c.get = get
    c.pull()
    return c


BY = {n: i for l in demo.CARDS.values() for i, n in l}


def at(text, x, y, h=H):
    """Uma linha com o meio em (x, y), da largura que o texto teria na tela."""
    half = len(text) * .0052 * h
    return [text, x - half, x + half, y]


def world(lift, games=lambda c, i: 50_000, champs=8, cards_=20, base=lambda c: .5):
    """Uma tabela de mentira no formato de quem publica: (campeões, pares). `lift(c, i)` é o ganho da carta i no campeão c."""
    heroes = {str(c): {"win_rate": base(c), "games": 1_000_000} for c in range(1, champs + 1)}
    pairs = {str(c): {str(i): {"games": games(c, i), "wins": round(games(c, i) * (base(c) + lift(c, i)))} for i in range(1, cards_ + 1) if games(c, i)} for c in range(1, champs + 1)}
    return heroes, pairs


def one(champ, *parts, color="ouro"):
    """[[carta, letra, é a cara dele]] de um campeão."""
    colors = {i: color for _, pairs, _ in parts for l in pairs.values() for i in l}
    return grades.letters(grades.measure(grades.study(parts, colors))[str(champ)], colors)


class Letras(unittest.TestCase):
    def test_da_melhor_para_a_pior_dentro_da_cor(self):
        got = one(1, (*world(lambda c, i: .08 - .008 * i), 1.))
        self.assertEqual([i for i, _, _ in got], list(range(1, 21)))
        order = [t for _, t, _ in got]
        self.assertEqual(order, sorted(order, key=["S+", "S", "A", "B", "C", "D"].index))
        self.assertEqual(set(order), {"S+", "S", "A", "B", "C", "D"})

    def test_o_campeao_vem_primeiro(self):
        """A carta 1 é ótima só no campeão 1. A 2 é boa em qualquer um, e nele rende a mesma coisa. Nele, a primeira fica na frente e é a cara dele."""
        lift = lambda c, i: (.05 if c == 1 else -.01) if i == 1 else .05 if i == 2 else .002 * (i % 5) - .004
        got = {i: (t, own) for i, t, own in one(1, (*world(lift), 1.))}
        self.assertEqual([i for i, _, _ in one(1, (*world(lift), 1.))][:2], [1, 2])
        self.assertEqual((got[1][1], got[2][1]), (1, 0))
        self.assertIn(dict((i, t) for i, t, _ in one(5, (*world(lift), 1.)))[1], "CD")          # nos outros, a mesma carta não presta

    def test_carta_popular_nao_e_carta_boa(self):
        lift = lambda c, i: -.03 if i == 1 else .001 * i
        got = dict((i, t) for i, t, _ in one(1, (*world(lift, lambda c, i: 400_000 if i == 1 else 20_000), 1.)))
        self.assertEqual(got[1], "D")

    def test_pouco_jogo(self):
        few = lambda n, wins: world(lambda c, i: wins if (c, i) == (1, 20) else .002 * (i % 6) - .005, lambda c, i: n if (c, i) == (1, 20) else 50_000)
        self.assertNotIn(20, [i for i, _, _ in one(1, (*few(150, .5), 1.))])                     # quase nunca oferecida a ele: sem letra
        self.assertNotIn(dict((i, t) for i, t, _ in one(1, (*few(400, .1), 1.)))[20], ("S+", "S"))      # 60% em 400 jogos, em carta que ninguém pega nele: não acredita
        self.assertEqual(dict((i, t) for i, t, _ in one(1, (*few(60_000, .1), 1.)))[20], "S+")          # com jogo de verdade, acredita
        heroes, pairs = world(lambda c, i: .01 * i, cards_=4)
        self.assertEqual(one(1, (heroes, pairs, 1.)), [])                                        # sem ter com o que comparar, melhor não dizer nada

    def test_quem_joga_melhor_nao_infla_a_carta(self):
        """Os bons jogadores vencem mais e adoram a carta 1, que não faz nada. Tudo junto ela pareceria ótima; faixa por faixa, não."""
        flat = lambda c, i: 0 if i == 1 else .002 * (i % 6) - .005
        low = world(flat, lambda c, i: 5_000 if i == 1 else 50_000, base=lambda c: .45)
        top = world(flat, lambda c, i: 90_000 if i == 1 else 50_000, base=lambda c: .60)
        got = dict((i, t) for i, t, _ in one(1, (*low, .5), (*top, 2.)))
        self.assertIn(got[1], ("B", "C"))
        both = {c: {i: {k: low[1][c][i][k] + top[1][c][i][k] for k in ("games", "wins")} for i in low[1][c]} for c in low[1]}
        mixed = dict((i, t) for i, t, _ in one(1, ({c: {"win_rate": .525, "games": 2_000_000} for c in low[0]}, both, 1.)))
        self.assertIn(mixed[1], ("S+", "S"))

    def test_uma_carta_absurda_nao_estica_a_regua(self):
        calm = dict((i, t) for i, t, _ in one(1, (*world(lambda c, i: .004 * (i - 10)), 1.)))
        wild = dict((i, t) for i, t, _ in one(1, (*world(lambda c, i: .3 if i == 20 else .004 * (i - 10)), 1.)))
        self.assertEqual(wild[20], "S+")
        self.assertLessEqual(sum(calm[i] != wild[i] for i in calm), 7)
        self.assertIn(wild[19], ("S+", "S", "A"))

    def test_o_gosto_e_uma_curva_que_so_sobe(self):
        l = [grades.taste(x / 4) for x in range(-40, 40)]
        self.assertEqual(l, sorted(l))
        self.assertEqual((grades.taste(0), grades.taste(-99), grades.taste(99)), (0., grades.TASTE[0][1], grades.TASTE[-1][1]))


class Tabela(unittest.TestCase):
    def test_taxa_de_vitoria_nunca_fica_guardada_nem_sai(self):
        """A Riot não deixa app mostrar taxa de vitória de aprimoramento. Ela entra na conta e some."""
        c = shelf()
        kept, shown = json.dumps(c.db["cartas"]), json.dumps(c.view(103))
        for word in ("win", "wins", "games", "rate", "wr", "%"):
            self.assertNotIn(f'"{word}"', kept)
            self.assertNotIn(f'"{word}"', shown)
        v = c.view(103)
        self.assertEqual([g["color"] for g in v["groups"]], ["prisma", "ouro", "prata"])
        self.assertEqual(sum(len(g["list"]) for g in v["groups"]), sum(map(len, demo.CARDS.values())))
        self.assertTrue(all(set(x) == {"id", "name", "icon", "color", "tier", "own"} for g in v["groups"] for x in g["list"]))
        self.assertIn("czgreat", v["credit"])

    def test_so_baixa_de_novo_quando_muda(self):
        asked = []
        c = shelf(lambda url, *a: (asked.append(url.rsplit("/", 1)[-1]), demo.fake_cards(url))[1])
        self.assertIn("hero_augments.json", asked)
        asked.clear()
        c.pull()
        self.assertNotIn("hero_augments.json", asked)                # a mesma tabela: só confere o número dela
        self.assertFalse(c.stale())
        c.table["at"] = 0
        self.assertTrue(c.stale())

    def test_conta_nova_refaz_a_tabela_guardada(self):
        asked = []
        c = shelf(lambda url, *a: (asked.append(url.rsplit("/", 1)[-1]), demo.fake_cards(url))[1])
        c.db["cartas"] = dict(c.db["cartas"], v=1, tiers={"103": [[1134, "A"], [1335, "B"]]})          # como a versão anterior do app deixou
        c._table = None
        self.assertEqual((c.tiers(103), c.places(103)[1335]), ({1134: "A", 1335: "B"}, ("B", 2, 2)))             # enquanto a nova não chega, vale ela
        self.assertTrue(c.stale())
        asked.clear()
        c.pull()
        self.assertIn("hero_augments.json", asked)
        self.assertEqual(c.table["v"], cards.VERSION)

    def test_faixas_de_habilidade(self):
        asked = []

        def get(url, *a):
            asked.append(url)
            return dict(demo.fake_cards(url), bands=True) if url.endswith("latest.json") else demo.fake_cards(url)
        whole, c = shelf(), shelf(get)
        self.assertEqual(sum("/bands/" in u for u in asked), 6)
        self.assertFalse(any(u.endswith("demo/heroes.json") for u in asked))               # com as faixas, a tabela inteira nem é baixada
        self.assertEqual(c.tiers(103), whole.tiers(103))                                   # faixas iguais dão o mesmo que a tabela junta

        def torn(url, *a):
            if "/bands/high/" in url:
                raise urllib.error.HTTPError(url, 404, "não tem", {}, None)
            return get(url)
        self.assertEqual(shelf(torn).tiers(103), whole.tiers(103))                         # faltou uma faixa: vai a tabela inteira

    def test_posicao_entre_as_da_mesma_cor(self):
        c = shelf()
        got = c.places(103)
        for color, l in demo.CARDS.items():
            self.assertEqual(sorted(got[i][1] for i, _ in l), list(range(1, len(l) + 1)))
            self.assertEqual({got[i][2] for i, _ in l}, {len(l)})
        self.assertEqual({i: t for i, (t, _, _) in got.items()}, c.tiers(103))
        self.assertEqual(c.places(99999), {})

    def test_procura_uma_vez_por_dia(self):
        c = shelf()
        with mock.patch.object(c, "pull") as go:
            old.REFRESH(c, wait=True)
            self.assertFalse(go.called)                              # acabou de baixar
            c.table["at"] -= 2 * cards.FRESH
            c.tried = 0
            old.REFRESH(c, wait=True)
            old.REFRESH(c, wait=True)                                # quem pergunta duas vezes por segundo não baixa duas vezes por segundo
            self.assertEqual(go.call_count, 1)

    def test_a_tela_nao_le_o_banco_toda_hora(self):
        c = shelf()
        c.view(103)
        with mock.patch.object(c.db, "get", side_effect=AssertionError("leu o banco"), create=True):
            c.view(103), c.find("Eureca"), c.card(1134), c.tiers(103)

    def test_sem_internet_fica_a_de_antes(self):
        c = shelf()
        old_ = json.dumps(c.db["cartas"]["tiers"])
        c.get = mock.Mock(side_effect=OSError("sem rede"))
        c.pull()
        self.assertIn("sem rede", c.error)
        self.assertEqual(json.dumps(c.db["cartas"]["tiers"]), old_)
        self.assertTrue(c.view(103)["groups"])
        empty = cards.Cards(SimpleNamespace(db=Banco(), client=SimpleNamespace(get=closed)))
        empty.get = c.get
        empty.pull()
        with mock.patch.object(empty, "refresh"):
            self.assertEqual((empty.view(103)["groups"], "sem rede" in empty.view(103)["error"]), ([], True))

    def test_servidor_lotado(self):
        """Lotado, tenta de novo. Fora do ar, vai para o espelho."""
        import gzip
        import io

        def answer(raw, **headers):
            r = io.BytesIO(raw)
            r.headers = {k.replace("_", "-"): v for k, v in headers.items()}
            return r
        busy = lambda: cards.urllib.error.HTTPError("x", 503, "lotado", {}, None)
        with mock.patch.object(cards.time, "sleep"), mock.patch.object(cards.urllib.request, "urlopen", side_effect=[busy(), busy(), answer(b'{"seq": 7}')]) as go:
            self.assertEqual((cards.download("https://x/latest.json"), go.call_count), ({"seq": 7}, 3))
        with mock.patch.object(cards.urllib.request, "urlopen", return_value=answer(gzip.compress(b'{"seq": 8}'), Content_Encoding="gzip")) as go:
            self.assertEqual(cards.download("https://x/latest.json"), {"seq": 8})          # compactada, a tabela desce em um quarto do tamanho
            self.assertEqual(go.call_args[0][0].get_header("Accept-encoding"), "gzip")
        gone = cards.urllib.error.HTTPError("x", 404, "sumiu", {}, None)
        with mock.patch.object(cards.urllib.request, "urlopen", side_effect=[gone]) as go:
            self.assertRaises(cards.urllib.error.HTTPError, cards.download, "https://x/latest.json")
            self.assertEqual(go.call_count, 1)
        asked = []
        def get(url, *a):
            asked.append(url)
            if url.startswith(cards.HOMES[0]):
                raise OSError("fora do ar")
            return demo.fake_cards(url)
        c = shelf(get)
        self.assertTrue(c.table["tiers"] and c.error is None)
        self.assertTrue(asked[2].startswith(cards.HOMES[1]), asked)

    def test_nome_vem_do_cliente(self):
        mine = [{"id": 1134, "nameTRA": "Saque sua Espada", "rarity": "kPrismatic", "augmentSmallIconPath": "/lol-game-data/assets/ASSETS/UX/Kiwi/Augments/Icons/Espada_small.png"},
                {"id": 134, "nameTRA": "A da Arena", "rarity": "kPrismatic"}]
        c = shelf(client=lambda p: mine)
        self.assertEqual(list(c.db["cartas_nomes"]["list"]), ["1134"])          # as de número baixo são da Arena
        x = c.card(1134)
        self.assertEqual((x["name"], x["color"]), ("Saque sua Espada", "prisma"))
        self.assertTrue(x["icon"].startswith("https://raw.communitydragon.org/") and x["icon"].endswith("/default/assets/ux/kiwi/augments/icons/espada_small.png"), x["icon"])
        self.assertEqual(c.card(9999)["name"], "Carta 9999")


class Leitura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = shelf()

    def names(self, lines, w=W, h=H):
        return [(x["slot"], self.c.card(x["id"])["name"]) for x in self.c.read([at(*l, h=h) for l in lines], w, h)]

    def test_nome_com_erro_de_leitura(self):
        f = lambda t: (self.c.find(t) or [None])[0]
        for read, name in (("Saque sua Espada", "Saque sua Espada"), ("SAQUE SUA ESPADA", "Saque sua Espada"), ("Saque sua Espacia", "Saque sua Espada"), ("Pao com Que1jo", "Pão com Queijo"),
                           ("Voltando ao Basico", "Voltando ao Básico"), ("Endureca seu Coracäo", "Endureça seu Coração"), ("Eureca", "Eureca"), ("ADAPte-se", "ADAPte-se")):
            self.assertEqual(f(read), BY[name], read)
        for junk in ("", "a", "Resistência", "Ganhe 217 de escudo depois de imobilizar", "Utilidade", "Atributos", "30% de Poder de Habilidade", "Escolha um aprimoramento"):
            self.assertIsNone(f(junk), junk)

    def test_tres_cartas_da_esquerda_para_a_direita(self):
        lines = [["Pão com Geleia", MID[2] + 3, 441], ["Mão do Barão", MID[0] - 2, 440], ["Eureca", MID[1], 440], ["Resistência", MID[0], 467], ["Ganhe aceleração de habilidade igual a", MID[1], 512], ["17", 800, 430]]
        self.assertEqual(self.names(lines), [(0, "Mão do Barão"), (1, "Eureca"), (2, "Pão com Geleia")])

    def test_nome_comprido_quebra_em_duas_linhas(self):
        """A segunda linha sozinha é outra carta. Vale a mais completa."""
        lines = [["Aprimorar", MID[0], 428], ["Dança da Morte", MID[0], 454], ["Dança da Morte", MID[1], 441], ["Engenho do", MID[2], 428], ["Encolhimento", MID[2], 454]]
        self.assertEqual(self.names(lines), [(0, "Aprimorar Dança da Morte"), (1, "Dança da Morte"), (2, "Engenho do Encolhimento")])

    def test_linha_partida_em_pedacos(self):
        """Aconteceu com uma carta de verdade: "First" e "-Aid Kit" vieram como duas linhas, lado a lado."""
        lines = [["Endureça", MID[0] - 62, 440], ["seu Coração", MID[0] + 40, 441], ["Eureca", MID[1], 440], ["Pão", MID[2] - 58, 439], ["com", MID[2] - 14, 440], ["Queijo", MID[2] + 40, 441]]
        self.assertEqual(self.names(lines), [(0, "Endureça seu Coração"), (1, "Eureca"), (2, "Pão com Queijo")])

    def test_palavra_da_descricao_que_tambem_e_carta(self):
        """"30% de Ability Power." tem o nome da carta POWER. Só o que está na altura dos títulos conta."""
        lines = [["Mao do Barao", MID[0], 440], ["Eurecca", MID[1], 440], ["Eureca", MID[1], 528], ["Omnialma", MID[2], 441], ["Possuído", MID[2], 530]]
        self.assertEqual(self.names(lines), [(0, "Mão do Barão"), (1, "Eureca"), (2, "Omnialma")])
        self.assertTrue(all(abs(x["y"] - 440) < 5 for x in self.c.read([at(*l) for l in lines], W, H)))

    def test_outras_telas_e_tamanhos(self):
        for w, h in ((2560, 1440), (3440, 1440), (1366, 768), (1280, 1024)):
            mid = [w / 2 + k * cards.PITCH * h for k in (-1, 0, 1)]
            self.assertEqual(self.names([["Eureca", mid[0], .41 * h], ["Omnialma", mid[1], .41 * h], ["Possuído", mid[2], .41 * h]], w, h), [(0, "Eureca"), (1, "Omnialma"), (2, "Possuído")], (w, h))

    def test_quatro_cartas(self):
        """O Maestro Jhin libera uma quarta opção, e aí nenhuma carta fica no meio da tela. Aconteceu: o app só procurava três, e não aparecia tier de nada."""
        four = ("Mão do Barão", "Eureca", "Pão com Geleia", "Omnialma")
        for w, h in ((1920, 1080), (2560, 1440), (3440, 1440), (1366, 768)):
            for p in (cards.PITCH, .3, .27):                                                # do tamanho de sempre, ou apertadas para caber
                mid = [w / 2 + k * p * h for k in (-1.5, -.5, .5, 1.5)]
                lines = [[n, x + d, (.41 + e) * h] for n, x, d, e in zip(four, mid, (3, -2, 0, 4), (0, .002, -.001, 0))]
                got = self.c.read([at(*l, h=h) for l in lines], w, h)
                self.assertEqual([self.c.card(x["id"])["name"] for x in got], list(four), (w, h, p))
                self.assertTrue(all(abs(x["x"] - m) <= .012 * h for x, m in zip(got, mid)), (w, h, p, got))
                self.assertEqual({x["of"] for x in got}, {4})
        self.assertEqual(self.names([[four[0], W / 2 - 1.5 * cards.PITCH * H, 440], [four[2], W / 2 + .5 * cards.PITCH * H, 440]]), [(0, four[0]), (2, four[2])])      # duas não deram para ler

    def test_quatro_cartas_com_nome_em_duas_linhas_e_descricao(self):
        x = [W / 2 + k * cards.PITCH * H for k in (-1.5, -.5, .5, 1.5)]
        lines = [["Aprimorar", x[0], 428], ["Dança da Morte", x[0], 454], ["Eureca", x[1], 440], ["Pão", x[2] - 40, 440], ["com Queijo", x[2] + 18, 440], ["Possuído", x[3], 441],
                 ["Ganhe 30% de Omnialma", x[1], 512], ["Omnialma", x[2], 512], ["a cada abate", x[3], 512], ["Mão do Barão", x[0], 540]]
        self.assertEqual(self.names(lines), [(0, "Aprimorar Dança da Morte"), (1, "Eureca"), (2, "Pão com Queijo"), (3, "Possuído")])

    def test_selo_em_cima_das_quatro(self):
        c, box = shelf(), [0, 0, W, H]
        x = [W / 2 + k * cards.PITCH * H for k in (-1.5, -.5, .5, 1.5)]
        four = [at(n, m, 440) for n, m in zip(("Mão do Barão", "Eureca", "Pão com Geleia", "Omnialma"), x)]
        self.assertEqual(c.look(four, box, 103), 4)
        self.assertEqual([y["x"] for y in c.now()], [round(m) for m in x])
        self.assertTrue(all(y["tier"] for y in c.now()))
        c.look(four[:1] + four[2:], box, 103)
        self.assertEqual(len(c.now()), 4)                                                    # uma escapou nesta leitura: fica até a próxima
        three = [at(n, m, 440) for n, m in zip(("Possuído", "Eureca", "Omnialma"), MID)]
        c.look(three, box, 103)
        self.assertEqual([y["name"] for y in c.now()], ["Possuído", "Eureca", "Omnialma"])     # veio outra escolha, com três: nada da anterior sobra

    def test_nome_fora_do_lugar_nao_e_carta(self):
        self.assertEqual(self.names([["Eureca", MID[0] + 120, 440], ["Omnialma", MID[1] + 100, 440]]), [])
        self.assertLess(len(self.names([["Eureca", MID[0], 380], ["Omnialma", MID[1], 520]])), 2)         # títulos em alturas diferentes: nunca são as duas

    def test_selo_em_cima_da_carta_certa(self):
        c, box = shelf(), [100, 50, W, H]
        three = [at("Eureca", MID[0], 440), at("Omnialma", MID[1], 440), at("Possuído", MID[2], 440)]
        self.assertEqual(c.look(three, box, 103), 3)
        got = c.now()
        self.assertEqual([x["name"] for x in got], ["Eureca", "Omnialma", "Possuído"])
        self.assertEqual([x["tier"] for x in got], [c.tiers(103)[BY[n]] for n in ("Eureca", "Omnialma", "Possuído")])
        self.assertEqual([x["x"] for x in got], [100 + m for m in MID])                      # já na posição da tela, com o jogo em janela
        self.assertTrue(all(50 + 180 < x["y"] < 50 + 210 for x in got))

    def test_aparece_com_duas_e_so_some_depois_de_duas_faltas(self):
        c, box = shelf(), [0, 0, W, H]
        one, mid, last = [at("Eureca", MID[0], 440)], at("Omnialma", MID[1], 440), at("Possuído", MID[2], 440)
        self.assertEqual((c.look(one, box, 103), c.now()), (0, None))                        # um nome solto na tela não é a escolha de cartas
        c.look([*one, mid, last], box, 103)
        self.assertEqual(c.look(one, box, 103), 3)                                           # o brilho atrapalhou uma leitura
        c.look([], box, 103)
        self.assertEqual(len(c.now()), 1)
        c.look([], box, 103)
        self.assertIsNone(c.now())
        c.look([*one, mid], box, 103)
        c.look([*one, at("Mão do Barão", MID[1], 440)], box, 103)                              # trocou uma carta: vale a nova
        self.assertEqual([x["name"] for x in c.now()], ["Eureca", "Mão do Barão"])
        c.at -= 5
        self.assertIsNone(c.now())                                                           # o olho parou: nada fica preso na tela
        self.assertEqual((c.look([*one, mid], box, 999_999), c.now()), (2, []))              # campeão sem tabela: as cartas foram vistas, mas nenhuma ganha selo sem letra


class Olho(unittest.TestCase):
    def test_dois_titulos_na_mesma_linha(self):
        """Com as cartas lado a lado, o leitor às vezes entrega dois títulos como uma linha só. O espaço entre as palavras diz onde cortar."""
        w = lambda text, x, n=60: (x, 100, x + n, 122, text)
        self.assertEqual(eye.split("Mão do Barão Eureca", [w("Mão", 100), w("do", 168, 30), w("Barão", 206), w("Eureca", 480)]), [["Mão do Barão", 100, 266, 111.], ["Eureca", 480, 540, 111.]])
        self.assertEqual(eye.split("Pão com Queijo", [w("Pão", 100), w("com", 170), w("Queijo", 240)]), [["Pão com Queijo", 100, 300, 111.]])
        self.assertEqual(eye.split("", []), [])

    def test_a_faixa_pega_quatro_cartas(self):
        for w, h in ((1920, 1080), (2560, 1440), (3440, 1440), (1280, 720), (3840, 2160)):
            x, y, bw, bh, zoom = eye.band(w, h)
            self.assertTrue(x <= w / 2 - (1.5 * cards.PITCH + .14) * h and bw * zoom <= eye.MOST + 2, (w, h, bw * zoom))
        self.assertLessEqual(eye.band(3840, 2160, 2600)[2] * eye.band(3840, 2160, 2600)[4], 2602)     # Windows antigo só aceita imagem pequena

    def test_a_faixa_pega_os_titulos(self):
        for w, h in ((1920, 1080), (2560, 1440), (3440, 1440), (1280, 720), (1280, 1024)):
            x, y, bw, bh, zoom = eye.band(w, h)
            self.assertTrue(0 <= x and x + bw <= w and 0 <= y and y + bh <= h, (w, h))
            self.assertTrue(x <= w / 2 - (cards.PITCH + .12) * h or x == 0, (w, h))         # a carta da ponta cabe inteira
            self.assertTrue(y < .4 * h and y + bh > .47 * h and 1 <= zoom <= 2.5)

    def test_posicao_volta_para_a_escala_do_jogo(self):
        x, y, w, h, zoom = eye.band(W, H)
        reader = SimpleNamespace(read=lambda pixels, a, b: [["Eureca", (MID[0] - 30 - x) * zoom, (MID[0] + 30 - x) * zoom, (440 - y) * zoom]])
        self.assertEqual(eye.glance(reader, [30, 20, W, H], lambda *a: (b"", 1, 1)), [["Eureca", MID[0] - 30, MID[0] + 30, 440]])

    def test_so_fala_com_o_app_e_para_quando_ele_some(self):
        said, stop = [], threading.Event()
        def say(url, body):
            said.append(body)
            if len(said) == 3:
                raise OSError("fechou")
            if len(said) > 3:
                stop.set()
            return {"found": 3}
        with mock.patch.multiple(eye, FAST=0, WARM=0, SLOW=0):
            eye.watch("http://x", stop, lambda: SimpleNamespace(read=lambda *a: []), lambda: [0, 0, W, H], lambda *a: (b"", 1, 1), say)
            self.assertEqual(len(said), 4)
            dead = mock.Mock(side_effect=OSError("fechou"))
            eye.watch("http://x", threading.Event(), lambda: SimpleNamespace(read=lambda *a: []), lambda: [0, 0, W, H], lambda *a: (b"", 1, 1), dead)
            self.assertEqual(dead.call_count, 10)                                            # desiste: o app não existe mais

    def test_windows_sem_leitor_avisa(self):
        say = mock.Mock()
        eye.watch("http://x", threading.Event(), mock.Mock(side_effect=OSError("este Windows não tem leitor")), say=say)
        self.assertEqual(say.call_args[0][1], {"error": "este Windows não tem leitor"})

    def eye(self, **cfg):
        svc = SimpleNamespace(cfg=dict({"hud_cards": "sempre"}, **cfg), cards=mock.Mock(), hud=SimpleNamespace(key=lambda p: 103), xray=SimpleNamespace(due=lambda: False))
        e = eye.Eye(svc)
        e.url = "http://127.0.0.1:1"
        return e

    def test_so_abre_onde_ha_carta_para_escolher(self):
        with mock.patch.object(eye, "WIN", True), mock.patch.object(eye.subprocess, "Popen") as go, mock.patch.object(eye.threading, "Thread"):
            go.return_value.poll.return_value = None
            e, x = self.eye(), {"me": {}, "s": {"t": 400}}
            for mode in ("CLASSIC", "ARAM", "SWIFTPLAY", "URF"):
                e.feed({"gameData": {"gameMode": mode}}, x)
            self.assertFalse(go.called)
            for _ in range(3):
                e.feed({"gameData": {"gameMode": "KIWI"}}, x)
            self.assertEqual((go.call_count, e.champ, e.hot), (1, 103, False))                # um só, e não um por leitura
            e.feed({"gameData": {"gameMode": "KIWI"}}, {"me": {"isDead": True}, "s": {"t": 400}})
            self.assertTrue(e.hot)                                                           # é morto que se escolhe carta: olha mais vezes
            off = self.eye(hud_cards="nao")
            off.feed({"gameData": {"gameMode": "KIWI"}}, x)
            self.assertEqual(go.call_count, 1)
            go.return_value.poll.return_value = 1                                             # se ele cair toda hora, para de insistir
            for _ in range(9):
                e.feed({"gameData": {"gameMode": "KIWI"}}, x)
            self.assertEqual(go.call_count, 3)

    def test_entra_pela_porta_que_o_lancador_conhece(self):
        """O lançador do Windows trata como abertura do app inteiro qualquer coisa que não seja --overlay, --sound ou --quit."""
        with mock.patch.object(eye, "EXE", "NomeBanido.exe"):
            self.assertEqual(self.eye().command()[1:3], ["--sound", "olho"])
        text = (old.ROOT / "NomeBanido.pyw").read_text("utf-8") if hasattr(old, "ROOT") else open(eye.Path(eye.__file__).parent.parent / "NomeBanido.pyw", encoding="utf-8").read()
        self.assertLess(text.index('["--sound", "olho"]'), text.index('["--sound"]'))


class NoExecutavel(unittest.TestCase):
    def test_so_usa_o_que_vai_junto(self):
        """O executável leva só um pedaço da biblioteca padrão. Quem importar o que ficou de fora derruba o app inteiro na abertura."""
        import ast
        root = eye.Path(eye.__file__).parent.parent
        maker = root / "windows" / "montar.py"
        if not maker.exists():
            self.skipTest("sem a pasta do executável")
        out = next(n for n in ast.walk(ast.parse(maker.read_text("utf-8"))) if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SKIP")
        gone = {x.split(".")[0] for x in out.value.args[0].func.value.value.split()}
        self.assertIn("statistics", gone)
        for f in [*(root / "fita").glob("*.py"), root / "app.py", root / "NomeBanido.pyw"]:
            for n in ast.walk(ast.parse(f.read_text("utf-8"))):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
                self.assertFalse({x.split(".")[0] for x in names} & gone, f.name)


class PelaTela(unittest.TestCase):
    setUpClass, call = old.Servidor.__dict__["setUpClass"], old.Servidor.call

    def go(self, path, body=None):
        code, raw = self.call(path, body, **{"X-Fita": "1"})
        return code, json.loads(raw)

    def test_do_olho_ate_o_painel(self):
        s = self.app.svc
        s.cards.get = demo.fake_cards
        s.cards.pull()
        s.eye.champ = 103
        seen = {"lines": [at("Eureca", MID[0], 440), at("Omnialma", MID[1], 440), at("Possuído", MID[2], 440)], "box": [0, 0, W, H]}
        self.assertEqual(self.call("/api/olho", seen)[0], 403)                               # sem a senha do app, ninguém fala por ele
        self.assertEqual(self.go("/api/olho", seen), (200, {"found": 3, "hot": False, "look": "nada"}))
        with mock.patch.object(s.hud, "view", lambda: {"t": 400, "mode": "KIWI", "rift": False}):
            v = self.go("/api/overlay")[1]
            self.assertEqual(([c["name"] for c in v["cards"]], v["chaos"], v["opts"]["cards"]), (["Eureca", "Omnialma", "Possuído"], True, "sempre"))
        self.assertIsNone(self.go("/api/overlay")[1]["cards"])                               # a partida acabou
        self.assertEqual(len(self.go("/api/aram?champ=103")[1]["cards"]["groups"]), 3)
        self.assertEqual(self.go("/api/olho", {"error": "sem leitor"}), (200, {"found": 0}))
        self.assertEqual(s.eye.why, "sem leitor")
        s.eye.why = None

    def test_opcao(self):
        c = Config(demo=True)
        c.update({"hud_cards": "nao"})
        self.assertEqual(c["hud_cards"], "nao")
        with self.assertRaises(ValueError):
            c.update({"hud_cards": "tab"})

    def test_desenho_do_tier(self):
        c = self.app.svc.cfg
        self.assertEqual(c["tier_look"], "misto")
        for look, on_card in (("losango", "losango"), ("anel", "anel"), ("misto", "losango")):
            c.update({"tier_look": look})
            self.assertEqual(self.go("/api/overlay")[1]["look"], on_card)
        with self.assertRaises(ValueError):
            c.update({"tier_look": "estrela"})


class Desenho(unittest.TestCase):
    """O selo em si: emblema, linha e posição, com transparência por ponto."""
    @classmethod
    def setUpClass(cls):
        cls.s = seal.Seals()

    def at(self, pic, dx, dy):
        w, _, px, cx, cy = pic
        i = ((cy + dy) * w + cx + dx) * 4
        return tuple(px[i:i + 4])

    def test_acompanha_o_tamanho_do_jogo(self):
        small, big = self.s.picture("S", height=1080), self.s.picture("S", height=2160)
        self.assertEqual((small[0], small[1]), (316, 96))
        self.assertEqual((big[0], big[1]), (632, 192))
        self.assertEqual(self.s.picture("S", height=400)[:2], self.s.picture("S", height=810)[:2])         # tela pequena não vira um pontinho
        for w, h, px, cx, cy in (small, big):
            self.assertEqual(len(px), w * h * 4)
            self.assertTrue(all(max(px[i:i + 3]) <= px[i + 3] for i in range(0, len(px), 4)))               # cor já multiplicada: nunca passa da transparência

    def test_transparente_em_volta_e_cheio_no_meio(self):
        p = self.s.picture("A")
        self.assertEqual(self.at(p, -150, -40), (0, 0, 0, 0))
        self.assertEqual(self.at(p, 0, -20)[3], 255)
        self.assertGreater(self.at(p, 70, 0)[3], 200)                 # a linha acesa sai do emblema
        self.assertLess(self.at(p, 156, 0)[3], 40)                    # e some na ponta

    def test_so_os_melhores_brilham(self):
        glow = lambda t: self.at(self.s.picture(t), 100, 4)
        self.assertTrue(glow("S+")[0] > 0 and glow("S")[0] > 0)
        self.assertEqual((glow("B")[0], glow("D")[0]), (0, 0))

    def test_cada_letra_e_cada_desenho_e_diferente(self):
        pics = {self.s.picture(t, look)[2] for t in ("S+", "S", "A", "B", "C", "D", None) for look in ("losango", "anel")}
        self.assertEqual(len(pics), 14)
        self.assertEqual(self.s.picture("X")[2], self.s.picture(None)[2])      # letra que ele não conhece vira "?"

    def test_posicao_entre_as_da_mesma_cor(self):
        self.assertNotEqual(self.s.picture("S", place=1, of=47)[2], self.s.picture("S", place=2, of=47)[2])
        self.assertEqual(self.s.picture("S", place=None, of=None)[2], self.s.picture("S")[2])
        self.assertTrue(set("0123456789ª de") <= set(self.s.info["text"]["glyphs"]))

    def test_png_de_ida_e_volta(self):
        w, h, px, _, _ = self.s.picture("S", place=3, of=50)
        back = seal.flat(seal.png(w, h, seal.straight(px)))
        self.assertEqual(back[:2], (w, h))
        self.assertEqual(back[2][3::4], px[3::4])


@unittest.skipUnless(overlay, "precisa de tkinter")
class Selo(unittest.TestCase):
    def tag(self):
        t = overlay.Tag(SimpleNamespace(root=None, seals=seal.Seals()))
        t.win, t.pic, t.flat = mock.Mock(), mock.Mock(), True
        t.hwnd = lambda: 0
        return t

    def test_no_meio_da_beirada_e_do_tamanho_do_jogo(self):
        t = self.tag()
        with mock.patch.object(overlay.tk, "PhotoImage"), mock.patch.object(overlay, "WIN", False):
            t.mark({"tier": "S", "place": 3, "of": 47, "x": 960, "y": 195, "w": 317, "h": 1080})
            self.assertEqual((t.pos, t.size), ((960 - 158, 195 - 48), (317, 96)))
            self.assertTrue(t.shown and t.win.deiconify.called)
            t.win.reset_mock()
            t.mark({"tier": "S", "place": 3, "of": 47, "x": 960, "y": 195, "w": 317, "h": 1080})
            self.assertFalse(t.win.geometry.called or t.win.deiconify.called)            # nada mudou: não mexe na janela
            t.mark({"tier": None, "x": 1280, "y": 260, "h": 1440})
            self.assertEqual(t.size, (421, 128))
            t.mark(None)
            self.assertFalse(t.shown)
            t.win.reset_mock()
            t.mark(None)
            self.assertFalse(t.win.withdraw.called)

    def test_a_janela_so_nasce_com_a_primeira_carta(self):
        t = overlay.Tag(SimpleNamespace(root=None, seals=None))
        t.mark(None)
        self.assertIsNone(t.win)


def paint(titles, w, h, size):
    """Uma imagem com os títulos escritos em dourado no preto, cada um no meio da sua coluna, como nas cartas."""
    P, i, u, g = ctypes.c_void_p, ctypes.c_int, ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f, args, back in ((u.GetDC, [P], P), (g.CreateCompatibleDC, [P], P), (g.CreateDIBSection, [P, P, ctypes.c_uint, P, P, ctypes.c_uint], P), (g.SelectObject, [P, P], P), (g.CreateFontW, [i] * 5 + [ctypes.c_uint] * 8 + [ctypes.c_wchar_p], P),
                          (g.SetTextColor, [P, ctypes.c_uint], ctypes.c_uint), (g.SetBkMode, [P, i], i), (g.SetTextAlign, [P, ctypes.c_uint], ctypes.c_uint), (g.TextOutW, [P, i, i, ctypes.c_wchar_p, i], i)):
        f.argtypes, f.restype = args, back
    bits, dc = P(), g.CreateCompatibleDC(u.GetDC(None))
    g.SelectObject(dc, g.CreateDIBSection(dc, struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0), 0, ctypes.byref(bits), None, 0))
    g.SelectObject(dc, g.CreateFontW(-size, 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 4, 0, "Georgia"))
    g.SetTextColor(dc, 0x9CC8E8)
    g.SetBkMode(dc, 1)
    g.SetTextAlign(dc, 6)
    for text, x, y in titles:
        g.TextOutW(dc, round(x), round(y - size / 2), text, len(text))
    g.GdiFlush()
    return ctypes.string_at(bits, w * h * 4)


@unittest.skipUnless(WIN, "o leitor de texto é do Windows")
class NoWindows(unittest.TestCase):
    def test_le_os_titulos_de_verdade(self):
        try:
            reader = eye.Reader()
        except OSError as e:
            self.skipTest(f"este Windows não tem leitor de texto: {e}")
        c = shelf()
        x, y, w, h, zoom = eye.band(W, H)
        for names in (("Saque sua Espada", "Eureca", "Pão com Geleia"), ("Voltando ao Básico", "Endureça seu Coração", "Mão do Barão"), ("Canhão de Vidro", "Coragem do Colosso", "Corrida das Sombras")):
            titles = [(n, (m - x) * zoom, (440 - y) * zoom) for n, m in zip(names, MID)]
            size = (round(w * zoom), round(h * zoom))
            t = time.perf_counter()
            lines = eye.glance(reader, [0, 0, W, H], lambda *a: (paint(titles, *size, round(25 * zoom)), *size))
            took = time.perf_counter() - t
            print(f"leitor {reader.lang}: {round(1000 * took)} ms, {lines}")
            self.assertEqual([c.card(k["id"])["name"] for k in c.read(lines, W, H)], list(names))
        for p in (cards.PITCH, .3):                                  # as quatro do Maestro Jhin
            names = ("Mão do Barão", "Saque sua Espada", "Pão com Geleia", "Coragem do Colosso")
            titles = [(n, (W / 2 + k * p * H - x) * zoom, (440 - y) * zoom) for n, k in zip(names, (-1.5, -.5, .5, 1.5))]
            lines = eye.glance(reader, [0, 0, W, H], lambda *a: (paint(titles, *size, round(25 * zoom)), *size))
            print(f"quatro cartas, até {reader.most} pontos de largura: {lines}")
            self.assertEqual([c.card(k["id"])["name"] for k in c.read(lines, W, H)], list(names))

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_da_janela_ate_o_app(self):
        """O processo de verdade, olhando uma janela com o nome do jogo e três títulos no lugar das cartas."""
        import subprocess
        import tkinter as tk
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        got = []

        class App(BaseHTTPRequestHandler):
            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"found": 0, "hot": true}')

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), App)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
        root = tk.Tk()
        root.title(eye.GAME)
        root.overrideredirect(True)
        w, h = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+0+0")
        root.attributes("-topmost", True)
        cv = tk.Canvas(root, bg="#04090B", highlightthickness=0)
        cv.pack(fill="both", expand=True)
        names = ("Saque sua Espada", "Mão do Barão", "Pão com Geleia")
        for k, n in zip((-1, 0, 1), names):
            cv.create_text(w / 2 + k * cards.PITCH * h, .41 * h, text=n, fill="#EFE6D0", font=("Georgia", -round(25 * h / 1080), "bold"))
        root.update()
        root.focus_force()
        p = subprocess.Popen([sys.executable, str(eye.Path(eye.__file__).parent.parent / "NomeBanido.pyw"), "--sound", "olho", f"http://127.0.0.1:{srv.server_port}"], stdin=subprocess.PIPE)
        try:
            end = time.time() + 20
            while time.time() < end and not any(b.get("lines") or b.get("error") for b in got):
                root.update()
                time.sleep(.02)
            seen = eye.window()
        finally:
            p.stdin.close()
            root.destroy()
        self.assertEqual(p.wait(10), 0)                              # fechou a entrada dele: ele sai sozinho
        if not got and seen is None:
            self.skipTest("nesta máquina nenhuma janela consegue ficar na frente")
        self.assertIsNone(got[0].get("error"))
        b = next(b for b in got if b["lines"])
        print("ponta a ponta:", b)
        self.assertEqual(b["box"], [0, 0, w, h])
        c = shelf()
        self.assertEqual([c.card(x["id"])["name"] for x in c.read(b["lines"], w, h)], list(names))

    @unittest.skipUnless(overlay, "precisa de tkinter")
    def test_selo_se_mistura_com_o_jogo(self):
        """O selo de verdade por cima de uma janela verde: em volta dele aparece o verde, no meio o desenho, e no brilho os dois misturados."""
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        back = tk.Toplevel(root, bg="#285830")
        back.overrideredirect(True)
        back.attributes("-topmost", True)
        back.geometry("420x160+100+100")
        t = overlay.Tag(SimpleNamespace(root=root, seals=seal.Seals()))

        def look():
            for _ in range(20):
                root.update()
                time.sleep(.02)
            px, w, _ = eye.shot(100, 100, 420, 160)
            return lambda dx, dy: tuple(px[((80 + dy) * w + 210 + dx) * 4 + k] for k in (2, 1, 0))
        try:
            root.update()
            green = look()(0, 0)
            if green != (0x28, 0x58, 0x30):
                self.skipTest(f"nesta máquina a tela não sai na foto: {green}")
            t.mark({"tier": "S+", "place": 1, "of": 47, "x": 310, "y": 180, "w": 317, "h": 1080})
            at = look()
            self.assertFalse(t.flat, "o Windows recusou a imagem com transparência")
            print("selo no Windows:", {k: at(*k) for k in ((-150, -40), (0, -24), (100, 0), (100, 3), (0, 60))})
            self.assertEqual((at(-150, -40), at(0, 60)), (green, green))                       # em volta, nada
            self.assertEqual(at(0, -24), (0xFF, 0xD1, 0x5C))                                   # o ouro do emblema
            r, g, b = at(100, 3)                                                               # o brilho da linha: nem verde puro nem ouro puro
            self.assertTrue(0x28 < r < 0xFF and 0x58 < g < 0xD1, (r, g, b))
            t.mark(None)
            self.assertEqual(look()(0, -24), green)
            t.mark({"tier": "D", "place": 44, "of": 47, "x": 310, "y": 180, "w": 317, "h": 1080})       # escondido e de volta, com outro desenho
            self.assertNotEqual(look()(70, 0), green)
        finally:
            root.destroy()

    def test_fotografa_a_tela(self):
        pixels, w, h = eye.shot(0, 0, 200, 50, 2.)
        self.assertEqual((w, h, len(pixels)), (400, 100, 400 * 100 * 4))
        self.assertIsNone(eye.window())                              # sem o jogo na frente, não olha nada


if __name__ == "__main__":
    unittest.main()
