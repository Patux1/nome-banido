"""Os modos de jogo, num lugar só: o que existe em cada um decide o que o app pode fazer nele.

Os nomes internos e os mapas são os da lista do próprio cliente do LoL, conferida em 27/12/2026, no patch 26.24. Modo que não está aqui é reconhecido pelo mapa, e mapa que
ninguém conhece cai no caso mais simples, que ainda tem ouro, tipo de dano, próxima habilidade e resumo da luta. Quando a Riot lançar outro, o app já abre ajudando.
"""
from collections import namedtuple

# kind, o jeito de jogar:
#   rift    três rotas e a selva: tudo do app vale
#   solto   mapa do Rift, ou parecido, sem rota fixa: a build é a do Rift com aquele campeão, e a conta é contra o time inteiro
#   aram    uma ponte só, todo mundo junto
#   arena   vários times, rodada por rodada
#   fora    outro jogo, contra monstros, ou modo em que a Riot não aprova app nenhum: o Nome Banido fica quieto
# shop é o mapa que o jogo usa para dizer que itens existem ali. clock são os relógios de objetivo (hud.CLOCKS). drill: é treino, ninguém está valendo nada
Mode = namedtuple("Mode", "key name kind shop clock drill", defaults=(None, False))

RIFT, BRIDGE, RINGS, OLD = 11, 12, 30, 453
# a Riot não aprova que app junte ou mostre dado da Treta nem do Clássico, em formato nenhum (guia da Overwolf para apps de LoL, lido em 27/12/2026). O Desordem Raiz é do Clássico também
BARRED = ("BRAWL", "JADE", "KIWI_JADE")
TABLE = {k: Mode(k, *v) for k, v in {
    "CLASSIC": ("Summoner's Rift", "rift", RIFT, "rift"),
    "SWIFTPLAY": ("Jogo Dinâmico", "rift", RIFT, "dinamico"),
    "PRACTICETOOL": ("Modo de Treino", "rift", RIFT, "rift", True),
    "TUTORIAL": ("Tutorial", "rift", RIFT, None, True),
    "ARSR": ("Todos Aleatórios no Rift", "rift", RIFT, "rift"),
    "ULTBOOK": ("Livro Supremo de Ultimates", "rift", RIFT),
    "DOOMBOTSTEEMO": ("Bots da Condenação", "rift", RIFT),
    "RUBY": ("Bots da Condenação", "rift", RIFT),
    "URF": ("URF", "solto", RIFT), "ARURF": ("URF", "solto", RIFT), "SNOWURF": ("URF na Neve", "solto", RIFT),
    "ONEFORALL": ("Todos por Um", "solto", RIFT),
    "ASSASSINATE": ("Lua Sangrenta", "solto", RIFT),
    "NEXUSBLITZ": ("Blitz do Nexus", "solto", 21), "GAMEMODEX": ("Blitz do Nexus", "solto", 21),
    "BRAWL": ("Treta", "fora", 35),
    "ARAM": ("ARAM", "aram", BRIDGE, "ponte"),
    "KIWI": ("ARAM: Desordem", "aram", BRIDGE, "ponte"),
    "KIWI_JADE": ("ARAM: Desordem Raiz", "fora", BRIDGE),
    "KINGPORO": ("A Lenda do Rei Poro", "aram", BRIDGE, "ponte"),
    "FIRSTBLOOD": ("Confronto", "aram", BRIDGE),
    "CHERRY": ("Arena", "arena", RINGS),
    "JADE": ("Clássico", "fora", OLD),
    "STRAWBERRY": ("Enxame", "fora", 33),
    "TFT": ("TFT", "fora", 22)}.items()}
# as prateleiras: em que filtro da tela Partidas cada partida entra. É também por elas que você escolhe o que o app filma
KINDS = {"solo": "Solo/duo", "flex": "Flex", "normal": "Normal", "clash": "Clash", "aram": "ARAM", "caos": "ARAM: Desordem", "arena": "Arena", "urf": "URF", "treino": "Modo de Treino", "bots": "Contra bots", "outros": "Outros modos"}
MAPS = {RIFT: ("solto", None), BRIDGE: ("aram", "ponte"), RINGS: ("arena", None), OLD: ("fora", None), 22: ("fora", None), 33: ("fora", None)}


def quiet(name, kind=None):
    """Highlight guardado de um modo que a Riot não quer em aplicativo, de quando o app ainda filmava esses. Segue no disco, e só não aparece."""
    return kind == "classico" or name in {TABLE[k].name for k in BARRED}


def of(key, place=None, name=None):
    """O modo, pelo nome interno e pelo mapa. `name` é como o cliente chama a fila, e só vale para o que a tabela não conhece."""
    key = str(key or "").upper()
    known = TABLE.get(key) or next((m for k, m in TABLE.items() if key.startswith(k + "_") and k in ("RUBY", "TUTORIAL")), None)
    if known:
        return known._replace(key=key)
    place = int(place or 0)
    if not key and place == RIFT:                                    # o cliente só disse o mapa: é o Rift de sempre
        return TABLE["CLASSIC"]
    kind, clock = MAPS.get(place, ("solto", None))
    return Mode(key, name or {"aram": "ARAM", "arena": "Arena"}.get(kind, "Este modo"), kind, place or RIFT, clock)


def playing(g):
    """O modo da partida aberta, pelo pacote que o jogo manda."""
    d = g.get("gameData") or {}
    return of(d.get("gameMode") or "CLASSIC", d.get("mapNumber"))
