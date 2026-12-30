"""Modo demo: um cliente do LoL e um OP.GG de mentira, que respondem no formato dos de verdade.

Tudo aqui é INVENTADO. Serve para mexer no app sem o jogo aberto e para testar o
caminho inteiro (leitura, tradução, análise) com o mesmo código da vida real.
"""
import hashlib
import json
import math
import random
import re
import time
import urllib.request
from collections import Counter, defaultdict

from .arena import SHEET
from .client import Client, ClientError
from .macro import respawn
from .opgg import LANE, OpggError, slug
from .reader import TURRETS
from .static import Static, plain
from .tracks import FOUNTAIN, LANES

ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
# id: (chave, nome, rota, farm, dano, briga cedo, tanque, ajuda, objetivo, risco, força, tipo de dano, perfil de item)
CHAMPS = {
    86: ("Garen", "Garen", "TOP", .2, .0, .1, .9, -.6, .6, -.3, .02, "p", "bruiser"),
    122: ("Darius", "Darius", "TOP", .1, .5, 1.0, .5, -.6, .0, .8, .0, "p", "bruiser"),
    164: ("Camille", "Camille", "TOP", .1, .4, .7, .0, -.6, .8, .5, .01, "p", "bruiser"),
    114: ("Fiora", "Fiora", "TOP", .7, .5, .6, -.4, -.8, 1.4, .3, .0, "p", "bruiser"),
    516: ("Ornn", "Ornn", "TOP", .0, -.3, -.6, 1.5, .8, -.2, -.6, .015, "m", "tank"),
    54: ("Malphite", "Malphite", "TOP", -.3, -.1, -.5, 1.2, .7, -.4, -.4, .005, "m", "tank"),
    64: ("LeeSin", "Lee Sin", "JUNGLE", -.3, .1, 1.3, -.1, .1, .1, .7, -.015, "p", "bruiser"),
    254: ("Vi", "Vi", "JUNGLE", -.1, .2, .7, .3, .2, .3, .4, .015, "p", "bruiser"),
    113: ("Sejuani", "Sejuani", "JUNGLE", -.2, -.5, .0, 1.4, .9, .1, -.3, .01, "m", "tank"),
    234: ("Viego", "Viego", "JUNGLE", .7, .6, .1, -.2, -.6, .6, .3, .0, "p", "crit"),
    76: ("Nidalee", "Nidalee", "JUNGLE", .8, .4, 1.2, -.9, -.2, .3, .3, -.02, "m", "mage"),
    32: ("Amumu", "Amumu", "JUNGLE", .0, .0, -.3, 1.2, 1.1, .2, -.1, .02, "m", "tank"),
    103: ("Ahri", "Ahri", "MIDDLE", .1, .1, .3, -.2, .3, -.2, -.6, .02, "m", "mage"),
    238: ("Zed", "Zed", "MIDDLE", .3, .3, 1.3, -.1, -1., .3, .9, -.005, "p", "lethal"),
    134: ("Syndra", "Syndra", "MIDDLE", .3, .9, .2, -.6, .2, -.3, .0, .005, "m", "mage"),
    61: ("Orianna", "Orianna", "MIDDLE", .7, .7, -.7, -.2, .9, -.1, -.5, .0, "m", "mage"),
    90: ("Malzahar", "Malzahar", "MIDDLE", .9, .4, -1., -.2, .3, .3, -.8, .025, "m", "mage"),
    777: ("Yone", "Yone", "MIDDLE", .8, .5, .7, .4, -.4, .7, 1.0, -.01, "p", "crit"),
    112: ("Viktor", "Viktor", "MIDDLE", .9, 1.1, -.5, -.4, -.1, .1, -.1, .01, "m", "mage"),
    222: ("Jinx", "Jinx", "BOTTOM", .6, .6, -.4, -.2, -.3, .9, -.1, .025, "p", "crit"),
    51: ("Caitlyn", "Caitlyn", "BOTTOM", .8, .4, .3, -.4, -.3, .9, -.4, .0, "p", "crit"),
    81: ("Ezreal", "Ezreal", "BOTTOM", .3, .2, -.1, -.2, -.5, -.3, -.9, -.015, "p", "bruiser"),
    145: ("Kaisa", "Kai'Sa", "BOTTOM", .2, .6, .5, .1, -.6, .1, .7, .005, "m", "crit"),
    202: ("Jhin", "Jhin", "BOTTOM", -.4, .1, .4, -.4, .8, -.3, -.4, .015, "p", "lethal"),
    22: ("Ashe", "Ashe", "BOTTOM", -.3, .0, .3, -.3, 1.4, .1, .2, .01, "p", "crit"),
    412: ("Thresh", "Thresh", "UTILITY", .0, -.3, .8, .6, .6, .0, .6, .0, "m", "tank"),
    111: ("Nautilus", "Nautilus", "UTILITY", .0, -.2, 1.1, 1.1, .3, .0, .9, .005, "m", "tank"),
    89: ("Leona", "Leona", "UTILITY", .0, -.4, 1.2, 1.3, .3, .0, .7, .01, "m", "tank"),
    117: ("Lulu", "Lulu", "UTILITY", .0, .0, -.5, -.8, 1.5, .1, -.7, .015, "m", "enchant"),
    43: ("Karma", "Karma", "UTILITY", .2, .7, .1, -.6, .9, .1, -.3, .0, "m", "enchant"),
    16: ("Soraka", "Soraka", "UTILITY", .0, -.2, -.8, -.7, 1.8, .0, -.2, .02, "m", "enchant"),
}
ITEMS = {  # id: (nome, ouro, tags)
    3157: ("Ampulheta de Zhonya", 3250, "SpellDamage Armor"), 3089: ("Capuz da Morte de Rabadon", 3600, "SpellDamage"),
    6655: ("Companheiro de Luden", 2900, "SpellDamage Mana"), 4645: ("Chama Sombria", 3200, "SpellDamage"),
    3135: ("Cajado do Vazio", 3000, "SpellDamage"), 3118: ("Malignidade", 2700, "SpellDamage Mana"),
    3102: ("Véu da Banshee", 3000, "SpellDamage SpellBlock"), 6672: ("Mata-Cráquens", 3100, "Damage AttackSpeed"),
    3031: ("Gume do Infinito", 3450, "Damage CriticalStrike"), 3036: ("Lembranças do Lorde Dominik", 3300, "Damage"),
    3153: ("Espada do Rei Destruído", 3200, "Damage LifeSteal"), 3085: ("Furacão de Runaan", 2650, "AttackSpeed"),
    3072: ("Sedenta por Sangue", 3400, "Damage LifeSteal"), 3071: ("Cutelo Negro", 3000, "Damage Health"),
    3078: ("Força da Trindade", 3333, "Damage Health"), 6631: ("Quebrapassos", 3300, "Damage Health"),
    3053: ("Sinal de Sterak", 3200, "Damage Health"), 6610: ("Céu Dividido", 3100, "Damage Health"),
    3084: ("Coração de Aço", 3000, "Health"), 3068: ("Égide de Fogo Solar", 2700, "Health Armor"),
    3075: ("Armadura de Espinhos", 2450, "Health Armor"), 3065: ("Semblante Espiritual", 2700, "Health SpellBlock"),
    6665: ("Jak'Sho, o Proteico", 3200, "Health Armor SpellBlock"), 3190: ("Medalhão dos Solari de Ferro", 2200, "Health Armor SpellBlock"),
    3050: ("Convergência de Zeke", 2200, "Health Armor"), 6617: ("Renovação da Pedra Lunar", 2200, "SpellDamage"),
    3504: ("Turíbulo Ardente", 2200, "SpellDamage"), 3107: ("Redenção", 2250, "SpellDamage Health"),
    3142: ("Espada Fantasma de Youmuu", 2800, "Damage"), 6697: ("Húbris", 2800, "Damage"),
    6694: ("Rancor de Serylda", 3000, "Damage"), 3814: ("Limiar da Noite", 3000, "Damage Health"),
    6676: ("O Coletor", 2950, "Damage CriticalStrike"), 3165: ("Morellonomicon", 2850, "Health SpellDamage"), 3033: ("Lembrete Mortal", 3000, "Damage CriticalStrike ArmorPenetration"),
    6695: ("Presa da Serpente", 2500, "Damage ArmorPenetration")}
TRAITS = """3157|Zhonya's Hourglass|ap105 ar50|estase|;3089|Rabadon's Deathcap|ap130||;6655|Luden's Echo|ap100 mana600 ah10||;4645|Shadowflame|ap110 mpen15||
3135|Void Staff|ap95 mpenp40||;3118|Malignance|ap90 mana600 ah15|rasga|;3102|Banshee's Veil|ap105 mr40|anula|Annul;6672|Kraken Slayer|ad45 as40||;3031|Infinity Edge|ad75 crit25||
3036|Lord Dominik's Regards|ad35 arpen35 crit25|vida|;3153|Blade of The Ruined King|ad40 as25 vamp10|vida|;3085|Runaan's Hurricane|as40 crit25||;3072|Bloodthirster|ad80 vamp15||
3071|Black Cleaver|ad45 hp400 ah20|rasga|;3078|Trinity Force|ad36 as30 hp333 ah15||Spellblade;6631|Stridebreaker|ad40 as25 hp450||Cleave;3053|Sterak's Gage|hp400 ten20|segura|Lifeline
6610|Sundered Sky|ad40 hp400 ah10||;3084|Heartsteel|hp900||;3068|Sunfire Aegis|hp350 ar50 ah10||Immolate;3075|Thornmail|hp150 ar75|cura|;3065|Spirit Visage|hp400 mr50 ah10||
6665|Jak'Sho, The Protean|hp350 ar45 mr45||;3190|Locket of the Iron Solari|hp200 ar30 mr30 ah10||;3050|Zeke's Convergence|hp300 ar25 mr25 ah10||;6617|Moonstone Renewer|ap25 hp200 ah20||
3504|Ardent Censer|ap45 hsp10||;3107|Redemption|ap30 ah15 hsp10||;3142|Youmuu's Ghostblade|ad55 let18||;6697|Hubris|ad55 let18 ah10||;6694|Serylda's Grudge|ad45 arpen35 ah15||
3814|Edge of Night|ad50 let15 hp250|anula|Annul;6676|The Collector|ad50 let10 crit25||;3165|Morellonomicon|ap75 hp350 ah15|cura|;3033|Mortal Reminder|ad35 arpen30 crit25|cura|
6695|Serpent's Fang|ad55 let15|escudo|;3006|Berserker's Greaves|as30||;3020|Sorcerer's Shoes|mpen12||;3047|Plated Steelcaps|ar25|ataque|;3111|Mercury's Treads|mr20 ten30||
3158|Ionian Boots of Lucidity|ah10||"""
TEXT = {3165: "aplica 40% de Ferimento", 3033: "aplica Feridas Dolorosas", 3075: "causa Ferimento a quem bate", 6695: "reduz os Escudos recebidos"}
# cópias que só existem em outros modos, mas que o Data Dragon marca como do Rift: o app tem que barrar
FAKES = {323075: ("Armadura de Espinhos", 2450), 663060: ("Espada do Divino", 3000), 663193: ("Placa Gargolítica", 3200), 667666: ("O Coletor", 2950)}
PARTS = {3157: [1058, 3191], 3089: [1058, 1058], 6655: [3802, 3145], 4645: [3145, 1058], 3118: [3802, 3108]}
CORES = {"mage": [(6655, 3157), (6655, 4645), (3118, 4645), (3118, 3157)], "crit": [(6672, 3031), (3085, 3031), (3153, 6672)],
         "lethal": [(3142, 6697), (3142, 6694), (6676, 3031)], "bruiser": [(3078, 3053), (3071, 3053), (6631, 6610)],
         "tank": [(3084, 3068), (3068, 3075), (3190, 3050)], "enchant": [(6617, 3504), (6617, 3107), (3504, 3190)]}
LATE = {"mage": [3089, 3135, 3102, 4645, 3157], "crit": [3036, 3072, 3153, 3031], "lethal": [3036, 3814, 6694, 6676],
        "bruiser": [3071, 6610, 3065, 3075], "tank": [6665, 3065, 3075, 3068], "enchant": [3107, 3190, 3504]}
BOOTS = {"mage": 3020, "crit": 3006, "lethal": 3158, "bruiser": 3111, "tank": 3047, "enchant": 3158}
PAGE = {"mage": (8200, 8229, 8226, 8210, 8237, 8300, 8345, 8347), "crit": (8000, 8008, 9111, 9104, 8014, 8300, 8345, 8304),
        "lethal": (8100, 8112, 8143, 8140, 8105, 8200, 8210, 8237), "bruiser": (8000, 8010, 9111, 9104, 8299, 8400, 8473, 8451),
        "tank": (8400, 8439, 8446, 8473, 8451, 8300, 8345, 8347), "enchant": (8200, 8214, 8226, 8210, 8236, 8400, 8473, 8453)}
OTHER = {"mage": [(8100, 8112, 8139, 8140, 8106, 8200, 8226, 8236), (8200, 8230, 8226, 8210, 8236, 8300, 8345, 8347), (8300, 8369, 8304, 8345, 8347, 8200, 8226, 8210)],
         "crit": [(8000, 8005, 9111, 9104, 8014, 8100, 8139, 8105), (8000, 8021, 9111, 9104, 8014, 8300, 8345, 8304)],
         "lethal": [(8000, 8010, 9111, 9105, 8014, 8100, 8143, 8105), (8300, 8369, 8304, 8345, 8347, 8200, 8226, 8237)],
         "bruiser": [(8000, 8005, 9111, 9104, 8299, 8300, 8304, 8347), (8400, 8437, 8446, 8473, 8451, 8300, 8304, 8345)],
         "tank": [(8400, 8465, 8463, 8473, 8242, 8300, 8345, 8347), (8400, 8437, 8446, 8444, 8451, 8000, 9111, 9104)],
         "enchant": [(8400, 8465, 8463, 8473, 8453, 8200, 8226, 8210), (8200, 8229, 8226, 8210, 8237, 8300, 8345, 8347)]}
RUNES = """8000 7201_Precision Precisão
8005 PressTheAttack/PressTheAttack Pressione o Ataque|8008 LethalTempo/LethalTempoTemp Ritmo Fatal|8021 FleetFootwork/FleetFootwork Agilidade nos Pés|8010 Conqueror/Conqueror Conquistador
9101 AbsorbLife/AbsorbLife Absorção Vital|9111 Triumph Triunfo|8009 PresenceOfMind/PresenceOfMind Presença de Espírito
9104 LegendAlacrity/LegendAlacrity Lenda: Espontaneidade|9105 LegendHaste/LegendHaste Lenda: Aceleração|9103 LegendBloodline/LegendBloodline Lenda: Linhagem
8014 CoupDeGrace/CoupDeGrace Golpe de Misericórdia|8017 CutDown/CutDown Dilacerar|8299 /Sorcery/LastStand/LastStand Até a Morte
8100 7200_Domination Dominação
8112 Electrocute/Electrocute Eletrocutar|8128 DarkHarvest/DarkHarvest Colheita Sombria|9923 HailOfBlades/HailOfBlades Chuva de Lâminas
8126 CheapShot/CheapShot Golpe Desleal|8139 TasteOfBlood/GreenTerror_TasteOfBlood Gosto de Sangue|8143 SuddenImpact/SuddenImpact Impacto Repentino
8137 SixthSense/SixthSense Sexto Sentido|8140 GrislyMementos/GrislyMementos Lembranças Aterrorizantes|8141 DeepWard/DeepWard Sentinela Profunda
8135 TreasureHunter/TreasureHunter Caçador de Tesouros|8105 RelentlessHunter/RelentlessHunter Caça Incansável|8106 UltimateHunter/UltimateHunter Caça Suprema
8200 7202_Sorcery Feitiçaria
8214 SummonAery/SummonAery Invocar Aery|8229 ArcaneComet/ArcaneComet Cometa Arcano|8230 PhaseRush/StormraidersSurgeRuneIcon2 Avanço da Tempestade|8992 DeathfireTouch/DEATHFIRE_TOUCH_KEYSTONE Toque Ígneo
8224 NullifyingOrb/Axiom_Arcanist Arcanista do Axioma|8226 ManaflowBand/ManaflowBand Faixa de Fluxo de Mana|8275 NimbusCloak/6361 Manto de Nimbus
8210 Transcendence/Transcendence Transcendência|8234 Celerity/CelerityTemp Celeridade|8233 AbsoluteFocus/AbsoluteFocus Foco Absoluto
8237 Scorch/Scorch Chamuscar|8232 Waterwalking/Waterwalking Caminhar Sobre as Águas|8236 GatheringStorm/GatheringStorm Tempestade Crescente
8300 7203_Whimsy Inspiração
8351 GlacialAugment/GlacialAugment Aprimoramento Glacial|8360 UnsealedSpellbook/UnsealedSpellbook Livro de Feitiços Deslacrado|8369 FirstStrike/FirstStrike Primeiro Ataque
8306 HextechFlashtraption/HextechFlashtraption Flashtração Hextec|8304 MagicalFootwear/MagicalFootwear Calçados Mágicos|8321 CashBack/CashBack2 Reembolso
8313 PerfectTiming/AlchemistCabinet Tônico Triplo|8352 TimeWarpTonic/TimeWarpTonic Tônico de Distorção no Tempo|8345 BiscuitDelivery/BiscuitDelivery Entrega de Biscoitos
8347 CosmicInsight/CosmicInsight Perspicácia Cósmica|8410 /Resolve/ApproachVelocity/ApproachVelocity Velocidade de Aproximação|8316 JackOfAllTrades/JackofAllTrades2 Quebra-galho
8400 7204_Resolve Determinação
8437 GraspOfTheUndying/GraspOfTheUndying Aperto dos Mortos-Vivos|8439 VeteranAftershock/VeteranAftershock Pós-choque|8465 Guardian/Guardian Guardião
8446 Demolish/Demolish Demolir|8463 FontOfLife/FontOfLife Fonte da Vida|8401 MirrorShell/MirrorShell Golpe de Escudo
8429 Conditioning/Conditioning Condicionamento|8444 SecondWind/SecondWind Ventos Revigorantes|8473 BonePlating/BonePlating Osso Revestido
8451 Overgrowth/Overgrowth Crescimento Excessivo|8453 Revitalize/Revitalize Revitalizar|8242 /Sorcery/Unflinching/Unflinching Inabalável"""
EN_RUNES = {"Lethal Tempo": 8008, "Conqueror": 8010, "Electrocute": 8112, "Arcane Comet": 8229, "Summon Aery": 8214, "Aftershock": 8439, "Triumph": 9111, "Legend: Alacrity": 9104, "Legend: Haste": 9105,
            "Coup de Grace": 8014, "Last Stand": 8299, "Sudden Impact": 8143, "Taste of Blood": 8139, "Relentless Hunter": 8105, "Manaflow Band": 8226, "Transcendence": 8210, "Scorch": 8237,
            "Gathering Storm": 8236, "Cosmic Insight": 8347, "Biscuit Delivery": 8345, "Magical Footwear": 8304, "Bone Plating": 8473, "Overgrowth": 8451, "Demolish": 8446, "Revitalize": 8453,
            "Presence of Mind": 8009, "Cut Down": 8017, "First Strike": 8369, "Grisly Mementos": 8140, "Ultimate Hunter": 8106}
SPELLS = {4: ("SummonerFlash", "Flash"), 14: ("SummonerDot", "Incendiar"), 12: ("SummonerTeleport", "Teleporte"),
          11: ("SummonerSmite", "Golpear"), 21: ("SummonerBarrier", "Barreira"), 3: ("SummonerExhaust", "Exaustão")}
SPOT = {"TOP": (2000, 12800), "MIDDLE": (7400, 7400), "BOTTOM": (12800, 2000), "UTILITY": (12500, 2300)}
TAGS = {"mage": ["Mage"], "crit": ["Marksman"], "lethal": ["Assassin"], "bruiser": ["Fighter"], "tank": ["Tank"], "enchant": ["Support", "Mage"]}
ME = {"MIDDLE": [103, 103, 103, 61, 61, 134, 90], "BOTTOM": [51, 202]}


def static():
    trees, lines = [], RUNES.splitlines()
    for n in range(0, len(lines), 5):
        t, icon, name = lines[n].split(" ", 2)
        home, slots = f"perk-images/Styles/{icon.split('_')[1].replace('Whimsy', 'Inspiration')}/", []
        for row in lines[n + 1:n + 5]:
            runes = [r.split(" ", 2) for r in row.split("|")]
            slots.append({"runes": [{"id": int(i), "name": x, "icon": ("perk-images/Styles" + p if p[0] == "/" else home + p) + ".png"} for i, p, x in runes]})
        trees.append({"id": int(t), "name": name, "icon": f"perk-images/Styles/{icon}.png", "slots": slots})
    it = {str(i): {"name": n, "gold": {"total": g, "purchasable": True}, "tags": t.split(), "maps": {"11": True, "12": True}, "description": TEXT.get(i, ""),
                   "from": [str(x) for x in PARTS.get(i, [])]} for i, (n, g, t) in ITEMS.items()}
    for i, n, g, t in ((1058, "Bastão Desnecessariamente Grande", 1200, "SpellDamage"), (3191, "Braçadeira do Vigia", 1000, "Armor SpellDamage"), (3802, "Capítulo Perdido", 1200, "SpellDamage"),
                       (3145, "Alternador Hextec", 1100, "SpellDamage"), (3108, "Códex Diabólico", 850, "SpellDamage")):
        it[str(i)] = {"name": n, "gold": {"total": g, "purchasable": True}, "tags": t.split(), "maps": {"11": True, "12": True}, "into": ["3157"]}
    for i, n in ((3006, "Grevas do Berserker"), (3020, "Sapatos do Feiticeiro"), (3047, "Passos do Aço Chapado"), (3111, "Passos de Mercúrio"),
                 (3158, "Botas Ionianas da Lucidez")):
        it[str(i)] = {"name": n, "gold": {"total": 1100, "purchasable": True}, "tags": ["Boots"] + (["SpellBlock"] if i == 3111 else ["Armor"] if i == 3047 else []),
                      "from": ["1001"], "maps": {"11": True}}
    for i, n, g in ((1001, "Botas", 300), (1055, "Lâmina de Doran", 450), (1056, "Anel de Doran", 400), (1054, "Escudo de Doran", 450), (2003, "Poção de Vida", 50),
                    (3865, "Atlas Mundial", 400), (1102, "Filhote de Ventarildo", 450), (2055, "Sentinela de Controle", 75), (3877, "Cancioneiro Sangrento", 400),
                    (3340, "Sentinela Vigilante", 0)):
        it[str(i)] = {"name": n, "gold": {"total": g, "purchasable": True}, "tags": {1001: ["Boots"], 2003: ["Consumable"], 2055: ["Consumable", "Vision"], 3340: ["Trinket"]}.get(i, []), "maps": {"11": True}}
    for i, (n, g) in FAKES.items():
        it[str(i)] = {"name": n, "gold": {"total": g, "purchasable": True}, "tags": ["Health", "Armor"], "maps": {"11": True, "12": True}}
    raw = Static._slim({"version": "16.24.1",
            "champion": {"data": {v[0]: {"key": str(k), "id": v[0], "name": v[1], "tags": TAGS[v[12]], "info": {"magic": 9 * (v[11] == "m"), "attack": 5}} for k, v in CHAMPS.items()}},
            "item": {"data": it},
            "runes": trees,
            "summoner": {"data": {i: {"key": str(k), "id": i, "name": n, "cooldown": [{4: 300, 14: 180, 12: 300, 11: 90, 21: 180, 3: 240}[k]]} for k, (i, n) in SPELLS.items()}}})
    raw["kits"] = {k: [{"key": x, "name": f"Habilidade {x}", "cd": "/".join(str(c * n) for n in (5, 4, 3)) if x == "R" else str(6 + (k * n) % 9)} for n, x in enumerate("QWER", 1) for c in [20 + k % 3 * 5]] for k in CHAMPS}
    for line in TRAITS.replace("\n", ";").split(";"):
        i, en, st, does, one = line.split("|")
        raw["item"]["data"][i].update(en=en, st={re.match("[a-z]+", x).group(): float(re.search(r"\d+", x).group()) for x in st.split()}, does=does.split(), one=one.split())
    raw["en_runes"] = {plain(n): i for n, i in EN_RUNES.items()}
    items = raw["item"]["data"]                               # a loja da Arena: os mesmos itens com outro número e outro preço, mais os prismáticos
    for i, it in list(items.items()):
        if len(i) == 4 and it["gold"]["total"] >= 2000 or i in ("3006", "3020", "3047", "3111", "3158"):
            items["22" + i] = dict(it, gold={"total": 500 if "Boots" in it["tags"] else 2500, "purchasable": True}, maps={"30": True}, **{"from": [], "into": []})
    for i, n, st in PRISMATIC:
        items[str(i)] = {"name": n, "gold": {"total": 2750, "purchasable": True}, "tags": [], "maps": {"30": True}, "en": n, "st": {re.match("[a-z]+", x).group(): float(re.search(r"\d+", x).group()) for x in st.split()}, "does": [], "one": []}
    return raw


# prismáticos de verdade da Arena, com os atributos
PRISMATIC = [(443054, "Garras de Aço Sombrio", "as50 ar55"), (443060, "Espada do Divino", "crit50"), (443062, "Presente Sanguinário", "ap80 ah20 hsp15"), (443069, "Debilitador", "ad45 as40 crit25"),
             (443083, "Armadura de Warmog", "hp1100"), (443090, "Colheita do Ceifador", "as50"), (443193, "Placa Gargolítica", "ar65 mr65 ah15"), (444636, "Colhedor Noturno", "ap90 hp300 ah25"),
             (446632, "Ruptor Divino", "ad55 hp350 ah20"), (446656, "Glacieterno", "ap100 hp250 mana600 ah25"), (446671, "Força do Vendaval", "ad65 as30 crit25"), (446691, "Crepúsculo de Draktharr", "ad50 let20 ah20"),
             (447105, "Promessa Empírea", "ap70 hsp18 ah30"), (447109, "Crueldade", "ap80 ar30 mr30"), (447113, "Orbe de Detonação", "ap90 mpen12 mana600 ah20"), (447122, "Manopla do Buraco Negro", "hp900 ah25")]


CAMPS = [(3800, 7900), (3700, 6500), (7000, 5400), (7750, 4000), (2150, 8400), (8400, 2700)]
NEXUS = {100: [(1748, 2270), (2177, 1807)], 200: [(12611, 13084), (13052, 12612)]}


def _along(lane, s):
    """Um ponto da rota, de 0 (base azul) a 1 (base vermelha)."""
    pts = LANES[lane]
    size = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    left = max(0, min(1, s)) * sum(size)
    for (a, b), n in zip(zip(pts, pts[1:]), size):
        if left <= n:
            return a[0] + (b[0] - a[0]) * left / n, a[1] + (b[1] - a[1]) * left / n
        left -= n
    return pts[-1]


def _plays(q, P, ev, dur, win, mine, kill):
    """Dá ao jogador demo o que mostrar nos highlights: sequência de abates, objetivo roubado e backdoor, em algumas das partidas."""
    seen = sorted(e["timestamp"] / 1000 for l in ev.values() for e in l if e["type"] in ("CHAMPION_KILL", "ELITE_MONSTER_KILL"))
    quiet = [t for t in range(9 * 60, dur * 60 - 160, 20) if all(abs(t - s) > 64 for s in seen)]
    foes, near = [p for p in P if p["team"] != mine["team"]], []
    if quiet and q.random() < .62:
        t, (x, y) = q.choice(quiet), q.choice([(9300, 5600), (6000, 9300), (8300, 8300), (10900, 6900)])
        for n, v in enumerate(q.sample(foes, q.choice((2, 2, 3, 3, 4, 5)))):
            kill((t + n * 3.7) * 1000, mine, v, [])
            ev[int((t + n * 3.7) // 60) + 1][-1]["position"] = {"x": x + q.randint(-420, 420), "y": y + q.randint(-420, 420)}
    drakes = [e for l in ev.values() for e in l if e["type"] == "ELITE_MONSTER_KILL" and e["monsterType"] == "DRAGON" and e["killerTeamId"] == mine["team"]]
    if drakes and q.random() < .4:
        e = q.choice(drakes)
        e.update(killerId=mine["id"], assistingParticipantIds=[])
        near.append((e["timestamp"] / 1000, (9866, 4414), {p["id"] for p in q.sample(foes, 3)}))
    if win == mine["team"] and q.random() < .22:
        for n, (x, y) in enumerate(NEXUS[300 - win]):
            t = dur * 60 - 11 + n * 6
            ev[int(t // 60) + 1].append({"timestamp": t * 1000, "type": "BUILDING_KILL", "killerId": mine["id"], "teamId": 300 - win, "buildingType": "TOWER_BUILDING", "towerType": "NEXUS_TURRET", "laneType": "MID_LANE",
                                         "assistingParticipantIds": [], "position": {"x": x, "y": y}})
        near.append((dur * 60 - 8, (9000, 3600), {p["id"] for p in P if p is not mine}))
    return near


def _settle(q, P, frames, ev, dur, win, near):
    """Põe cada torre na rota certa e cada um dos dez onde faria sentido estar, minuto a minuto."""
    names, fallen = {"TOP": "TOP_LANE", "MIDDLE": "MID_LANE", "BOTTOM": "BOT_LANE"}, Counter()
    for e in sorted((e for l in ev.values() for e in l if e["type"] == "BUILDING_KILL" and e["towerType"] != "NEXUS_TURRET"), key=lambda e: e["timestamp"]):
        want = {"TOP": "TOP", "MIDDLE": "MIDDLE", "BOTTOM": "BOTTOM", "UTILITY": "BOTTOM"}.get(P[e["killerId"] - 1]["role"]) or q.choice(list(names))
        lane = min(names, key=lambda n: (fallen[e["teamId"], n] >= 3, n != want, fallen[e["teamId"], n]))
        n = min(2, fallen[e["teamId"], lane])
        fallen[e["teamId"], lane] += 1
        x, y = TURRETS[e["teamId"]][lane][n]
        e.update(laneType=names[lane], towerType=("OUTER_TURRET", "INNER_TURRET", "BASE_TURRET")[n], position={"x": x, "y": y})
    anchors, gone = {p["id"]: [] for p in P}, {p["id"]: [] for p in P}
    for e in (e for l in ev.values() for e in l if e["type"] in ("CHAMPION_KILL", "BUILDING_KILL", "ELITE_MONSTER_KILL")):
        t, at = e["timestamp"] / 1000, (e["position"]["x"], e["position"]["y"])
        for i in {e["killerId"], *e["assistingParticipantIds"]}:
            anchors[i].append((t, at))
        if "victimId" in e:
            lv = frames[min(len(frames) - 1, int(t // 60))]["participantFrames"][str(e["victimId"])]["level"]
            gone[e["victimId"]].append((t, t + respawn(lv, t), at))
    for t, at, who in near:
        for i in who:
            anchors[i].append((t, at))
    for m, f in enumerate(frames):
        t = f["timestamp"] / 1000
        wave = {ln: .5 + q.gauss(0, .07) + (.004 * (m - 14) * (1 if win == 100 else -1) if m > 14 else 0) for ln in LANES}
        meet = {side: q.random() < .42 for side in (100, 200)}
        bot = {side: q.choice(("BOTTOM", "MIDDLE", "MIDDLE")) if m >= 14 else "BOTTOM" for side in (100, 200)}
        for p in P:
            side, role, s = p["team"], p["role"], -.025 if p["team"] == 100 else .025
            mirror = lambda c: c if side == 100 else (14850 - c[0], 14850 - c[1])
            base = FOUNTAIN[side]
            dead = next((g for g in gone[p["id"]] if g[0] <= t < g[1]), None)
            close = min(anchors[p["id"]], key=lambda a: abs(a[0] - t), default=(9e9, None))
            if dead:
                x, y = dead[2]
            elif abs(close[0] - t) <= 16:
                far = abs(close[0] - t) * 60
                x, y = (c + q.uniform(-far, far) for c in close[1])
            elif m < 1 or any(0 <= t - g[1] < 9 for g in gone[p["id"]]) or q.random() < .06:
                x, y = base
            elif role == "JUNGLE":
                x, y = mirror(CAMPS[(m + p["id"]) % 6]) if q.random() < .74 else _along(q.choice(list(LANES)), .5)
            elif m >= 14 and meet[side] and role != "TOP":
                x, y = _along("MIDDLE", wave["MIDDLE"] + s)
            elif role == "UTILITY" and q.random() < .2:
                x, y = q.choice([(8600, 6100), (6300, 8700), (7300, 7300)])
            else:
                x, y = _along({"TOP": "TOP" if m < 16 or m % 3 else "BOTTOM", "MIDDLE": "MIDDLE"}.get(role, bot[side]), wave[{"TOP": "TOP", "MIDDLE": "MIDDLE"}.get(role, bot[side])] + s)
            if not dead:
                x, y = x + q.randint(-260, 260), y + q.randint(-260, 260)
            f["participantFrames"][str(p["id"])]["position"] = {"x": round(max(250, min(14600, x))), "y": round(max(250, min(14600, y)))}


def simulate(mid, start_ms, my_champ=None, my_role=None):
    """Gera (partida, timeline) coerentes entre si: os totais saem dos eventos."""
    r = random.Random(hashlib.md5(mid.encode()).hexdigest())
    picks, mine = {}, None
    for role in ROLES:
        pool = [c for c, v in CHAMPS.items() if v[2] == role]
        if my_champ and role == my_role:
            pool.remove(my_champ)
            picks[(100, role)], picks[(200, role)] = my_champ, r.choice(pool)
        else:
            picks[(100, role)], picks[(200, role)] = r.sample(pool, 2)
    P = []
    for t in (100, 200):
        for role in ROLES:
            c = CHAMPS[picks[(t, role)]]
            skill = r.gauss(0, .35)
            P.append({"id": len(P) + 1, "team": t, "role": role, "champ": picks[(t, role)], "c": c, "skill": skill,
                      "cs": 0, "jg": 0, "gold": 500, "bag": 0, "xp": 0, "k": 0, "d": 0, "a": 0, "items": [], "core": None, "ward": 0,
                      "farm": c[3] + skill, "dmg": c[4] + skill * .5, "early": c[5], "tank": c[6], "util": c[7], "obj": c[8], "risk": c[9]})
            if my_champ and t == 100 and role == my_role:
                mine = P[-1]
                mine["farm"] += .5; mine["risk"] -= .5; mine["early"] -= .6
    strength = lambda t: sum(p["skill"] * .5 + p["c"][10] * 6 for p in P if p["team"] == t)
    p100 = 1 / (1 + 2.718 ** (-(strength(100) - strength(200)) * 1.1))
    win = 100 if r.random() < p100 else 200
    dur = r.randint(23, 36)
    ev, frames = defaultdict(list), []
    emit = lambda ms, typ, **kw: ev[int(ms // 60000) + 1].append({"timestamp": int(ms), "type": typ, **kw})
    for p in P:
        prof = p["c"][12]
        opts = CORES[prof]
        # gente cautelosa puxa para o primeiro núcleo: dá sinal de estilo para a recomendação
        w = [2.2 - i * .4 + (-p["risk"] if i == 0 else p["risk"] * .5) for i in range(len(opts))]
        p["core"] = list(r.choices(opts, [max(.2, x) for x in w])[0])
        p["path"] = p["core"] + [i for i in r.sample(LATE[prof], len(LATE[prof])) if i not in p["core"]]
        p["boot"] = BOOTS[prof]
        first = {"UTILITY": 3865, "JUNGLE": 1102}.get(p["role"], {"mage": 1056, "tank": 1054}.get(prof, 1055))
        for i in (first, 2003):
            emit(8000 + r.randint(0, 9000), "ITEM_PURCHASED", participantId=p["id"], itemId=i)
        order = r.choice([(1, 3, 2), (1, 3, 2), (1, 2, 3)])
        pts, seq = {1: 0, 2: 0, 3: 0, 4: 0}, []
        for lv in range(1, 19):
            s = 4 if lv in (6, 11, 16) else {1: order[0], 2: order[1], 3: order[2]}.get(lv) or next(x for x in order if pts[x] < 5)
            pts[s] += 1; seq.append(s)
        p["seq"], p["lv"] = seq, 0
    kills = []

    def spot(victim, ms, deep=False):
        side = 1 if victim["team"] == 100 else -1
        if ms < 14 * 60000 and victim["role"] != "JUNGLE":
            x, y = SPOT[victim["role"]]
            push = r.randint(-700, 1200) * side
            return {"x": max(400, min(14400, x + push)), "y": max(400, min(14400, y + (push if victim["role"] == "MIDDLE" else r.randint(-300, 300))))}
        a, off = r.randint(3500, 11300), (r.randint(1800, 3600) if deep else r.randint(-2200, 2200)) * side
        return {"x": max(400, min(14400, a + off)), "y": max(400, min(14400, 14850 - a + off))}

    def kill(ms, killer, victim, helpers, deep=False):
        kills.append(ms)
        killer["k"] += 1; victim["d"] += 1
        killer["gold"] += 300; killer["bag"] += 300
        for h in helpers:
            h["a"] += 1; h["gold"] += 90; h["bag"] += 90
        dmg = []
        for x in [killer] + helpers:
            amt = r.randint(350, 1100)
            dmg.append({"participantId": x["id"], "name": x["c"][0], "spellName": "", "spellSlot": r.randint(-1, 3), "basic": False, "type": "OTHER",
                        "physicalDamage": amt if x["c"][11] == "p" else 60, "magicDamage": amt if x["c"][11] == "m" else 40, "trueDamage": 0})
        emit(ms, "CHAMPION_KILL", killerId=killer["id"], victimId=victim["id"], assistingParticipantIds=[h["id"] for h in helpers],
             position=spot(victim, ms, deep), bounty=300, shutdownBounty=r.choice([0, 0, 0, 0, 300, 450]), killStreakLength=0, victimDamageReceived=dmg)
        victim["buy"] = True

    def stand(p, m):
        """Onde o jogador está no minuto: na rota dele até os 12, depois em qualquer canto."""
        if m < 1 or r.random() < .12:
            return {"x": 900, "y": 900} if p["team"] == 100 else {"x": 13900, "y": 13900}
        x, y = SPOT[p["role"]] if m < 12 and p["role"] != "JUNGLE" else (r.randint(3000, 11500), r.randint(3000, 11500))
        return {"x": max(300, min(14500, x + r.randint(-1300, 1300))), "y": max(300, min(14500, y + r.randint(-1300, 1300)))}

    dead_dragon = [m for m in range(16, dur - 1, 5) if mine and r.random() < .45]
    dragons = list(range(6, dur, 5))
    for m in range(dur + 1):
        frames.append({"timestamp": m * 60000 + (25 if m else 0), "participantFrames": {
            str(p["id"]): {"participantId": p["id"], "minionsKilled": round(p["cs"]), "jungleMinionsKilled": round(p["jg"]), "totalGold": round(p["gold"]),
                           "currentGold": round(p["bag"]), "xp": round(p["xp"]), "level": max(1, min(18, int((p["xp"] / 95) ** .53))),
                           "position": stand(p, m)} for p in P}})
        if m == dur:
            break
        t0 = m * 60000
        for p in P:
            lead = .12 if p["team"] == win else -.08
            if m >= 2:
                if p["role"] == "JUNGLE":
                    p["jg"] += max(0, r.gauss(5.4 + p["farm"] * .7, 1.2))
                elif p["role"] == "UTILITY":
                    p["cs"] += max(0, r.gauss(.9, .5))
                else:
                    drop = .62 if mine is p and m > 15 else 1
                    p["cs"] += max(0, r.gauss((7.1 + p["farm"] * .9) * drop, 1.5))
            inc = {"UTILITY": 225, "JUNGLE": 330}.get(p["role"], 345) * (1 + lead * min(1, m / 15)) * (1 + p["farm"] * .06) if m >= 2 else 0
            p["gold"] += inc; p["bag"] += inc
            p["xp"] += {"UTILITY": 330, "JUNGLE": 420}.get(p["role"], 470) * (1 + lead * .4) if m >= 1 else 0
            lv = max(1, min(18, int((p["xp"] / 95) ** .53)))
            while p["lv"] < lv:
                emit(t0 + r.randint(0, 50000), "SKILL_LEVEL_UP", participantId=p["id"], skillSlot=p["seq"][p["lv"]], levelUpType="NORMAL")
                p["lv"] += 1
            if r.random() < {"UTILITY": .95}.get(p["role"], .35 if p is not mine else .16):
                p["ward"] += 1
                emit(t0 + r.randint(0, 59000), "WARD_PLACED", creatorId=p["id"], wardType="YELLOW_TRINKET")
            if p.pop("buy", False) or (m and m % (5 if p is not mine else 6) == p["id"] % 5):
                while True:
                    has = p["items"]
                    nxt = p["boot"] if len(has) >= 1 and p["boot"] not in has else next((i for i in p["path"] if i not in has), None)
                    cost = 1100 if nxt == p["boot"] else ITEMS[nxt][1] if nxt else 9e9
                    # metade do valor já foi em componente: aproxima o ouro parado de uma partida real
                    paid = p.setdefault("paid", 0)
                    if nxt and len(has) < 6 and p["bag"] + paid >= cost:
                        p["bag"] -= max(0, cost - paid); p["paid"] = 0
                        has.append(nxt)
                        emit(t0 + 30000 + len(has) * 10, "ITEM_PURCHASED", participantId=p["id"], itemId=nxt)
                    else:
                        if nxt and len(has) < 6:
                            part = p["bag"] * .85
                            p["paid"] += part; p["bag"] -= part
                        break
        if m >= 3:
            n = r.choices((0, 1, 2, 3), (.38, .4, .15, .07) if m < 14 else (.3, .3, .22, .18))[0]
            for i in range(n):
                side = win if r.random() < .59 else 300 - win
                A, B = [p for p in P if p["team"] == side], [p for p in P if p["team"] != side]
                ms = t0 + r.randint(2000, 50000)
                if m < 14:
                    victim = r.choices(B, [1.0 + max(-.8, p["risk"]) * .8 for p in B])[0]
                    lane = [p for p in A if p["role"] == victim["role"]]
                    jg = [p for p in A if p["role"] == "JUNGLE"]
                    team = lane + (jg if r.random() < .45 else []) if victim["role"] != "JUNGLE" else [r.choice(A)]
                    kr = max(team, key=lambda p: p["early"] + r.gauss(.4, .9))
                    kill(ms, kr, victim, [p for p in team if p is not kr])
                else:
                    victim = r.choices(B, [1.0 + max(-.8, p["risk"]) * .6 for p in B])[0]
                    team = r.sample(A, r.choice((2, 3, 4)))
                    kr = max(team, key=lambda p: p["dmg"] + r.gauss(0, .9))
                    kill(ms, kr, victim, [p for p in team if p is not kr])
        if m in dragons:
            ms = t0 + 20000
            forced = m in dead_dragon
            side = 200 if forced else (win if r.random() < .62 else 300 - win)
            A = [p for p in P if p["team"] == side]
            if forced:                       # o vício do jogador demo: cai sozinho antes do dragão
                mine["bag"] += r.randint(500, 1500)
                kr, h = r.sample(A, 2)
                kill(ms - r.randint(18000, 50000), kr, mine, [h], deep=True)
            who = r.sample(A, r.choice((2, 3, 4)))
            emit(ms, "ELITE_MONSTER_KILL", killerId=who[0]["id"], killerTeamId=side, monsterType="DRAGON", monsterSubType="FIRE_DRAGON",
                 assistingParticipantIds=[p["id"] for p in who[1:]], position={"x": 9866, "y": 4414})
            for p in who:
                p["od"] = p.get("od", 0) + 4000
        if m == 24 and dur > 26:
            A = [p for p in P if p["team"] == win]
            emit(t0 + 40000, "ELITE_MONSTER_KILL", killerId=A[1]["id"], killerTeamId=win, monsterType="BARON_NASHOR",
                 assistingParticipantIds=[p["id"] for p in A[2:]], position={"x": 5007, "y": 10471})
        if m >= 12 and r.random() < .3:
            side = win if r.random() < .75 else 300 - win
            kr = max([p for p in P if p["team"] == side], key=lambda p: p["obj"] + r.gauss(0, 1))
            kr["bd"] = kr.get("bd", 0) + 3000
            emit(t0 + 45000, "BUILDING_KILL", killerId=kr["id"], teamId=300 - side, buildingType="TOWER_BUILDING", towerType="OUTER_TURRET",
                 laneType="MID_LANE", assistingParticipantIds=[], position={"x": 7000, "y": 7000})
    q, hold = random.Random("mapa " + mid), r.getstate()          # sorteio à parte: não mexe nos números da partida
    near = _plays(q, P, ev, dur, win, mine, kill) if mine else []
    r.setstate(hold)
    _settle(q, P, frames, ev, dur, win, near)
    for i, f in enumerate(frames):
        f["events"] = sorted(ev.get(i, []), key=lambda e: e["timestamp"])
    parts = []
    for p in P:
        g = lambda mu, sd: max(0, r.gauss(mu, sd))
        dpm = {"UTILITY": 300, "JUNGLE": 520}.get(p["role"], 690) * (1 + .22 * p["dmg"] + r.gauss(0, .1))
        items = p["items"][:6] + [0] * (6 - len(p["items"][:6]))
        if p["role"] == "UTILITY":
            items = ([3877] + p["items"])[:6]; items += [0] * (6 - len(items))
        page = PAGE[p["c"][12]]
        parts.append({
            "participantId": p["id"], "puuid": "eu" if p is mine else f"p-{mid}-{p['id']}", "riotIdGameName": "Demo" if p is mine else "Fulano", "riotIdTagline": "BAN",
            "teamId": p["team"], "teamPosition": p["role"], "championId": p["champ"], "championName": p["c"][0], "win": p["team"] == win, "champLevel": p["lv"],
            "kills": p["k"], "deaths": p["d"], "assists": p["a"], "totalMinionsKilled": round(p["cs"]), "neutralMinionsKilled": round(p["jg"]),
            "goldEarned": round(p["gold"]), "totalDamageDealtToChampions": round(dpm * dur), "damageDealtToEpicMonsters": round(p.get("od", 0) + (g(9000, 2500) if p["role"] == "JUNGLE" else 200)),
            "damageDealtToObjectives": round(p.get("od", 0) + p.get("bd", 0)), "damageDealtToBuildings": round(p.get("bd", 0) + g(1500 + 900 * p["obj"], 500)),
            "visionScore": round(g({"UTILITY": 2.3, "JUNGLE": 1.1}.get(p["role"], .8) * dur * (.62 if p is mine else 1), 4)),
            "visionWardsBoughtInGame": r.randint(0, 2) if p is mine else r.randint(1, 6), "wardsPlaced": p["ward"],
            "totalDamageTaken": round(g((720 + 260 * p["tank"]) * dur, 1500)), "damageSelfMitigated": round(g((620 + 480 * p["tank"]) * dur, 1500)),
            "totalHealsOnTeammates": round(g(max(0, p["util"]) * 170 * dur, 300)), "totalDamageShieldedOnTeammates": round(g(max(0, p["util"]) * 110 * dur, 200)),
            "wardsKilled": r.randint(0, 7), "neutralMinionsKilledEnemyJungle": r.randint(0, 24) if p["role"] == "JUNGLE" else 0,
            "physicalDamageDealtToChampions": round(dpm * dur * (.86 if p["c"][11] == "p" else .09)), "magicDamageDealtToChampions": round(dpm * dur * (.07 if p["c"][11] == "p" else .85)),
            "trueDamageDealtToChampions": round(dpm * dur * .06), "timeCCingOthers": round(g((.7 + .4 * p["util"] + .2 * p["tank"]) * dur, 3)), "summoner1Id": 4,
            "summoner2Id": {"TOP": 12, "JUNGLE": 11, "MIDDLE": 14, "BOTTOM": 21, "UTILITY": 14}[p["role"]],
            **{f"item{n}": i for n, i in enumerate(items)}, "item6": 3340, "roleBoundItem": 0,
            "perks": {"statPerks": {}, "styles": [{"description": "primaryStyle", "style": page[0], "selections": [{"perk": x} for x in page[1:5]]},
                                                  {"description": "subStyle", "style": page[5], "selections": [{"perk": x} for x in page[6:8]]}]}})
    info = {"mapId": 11, "gameMode": "CLASSIC", "gameVersion": f"16.{24 if start_ms > (time.time() - 9 * 86400) * 1000 else 23}.700.1", "gameDuration": dur * 60,
            "gameCreation": start_ms, "gameStartTimestamp": start_ms, "gameEndTimestamp": start_ms + dur * 60000, "queueId": 420, "platformId": "BR1", "participants": parts, "teams": []}
    return ({"metadata": {"matchId": mid, "participants": [x["puuid"] for x in parts]}, "info": info},
            {"metadata": {"matchId": mid}, "info": {"frameInterval": 60000, "frames": frames}})


def live_tape(match, tl, pid):
    """Inventa a gravação ao vivo de uma partida demo, a partir da própria timeline."""
    from .extract import events, frame_at, pf
    kills = [e for e in events(tl) if e["type"] == "CHAMPION_KILL"]
    team = {p["participantId"]: p["teamId"] for p in match["info"]["participants"]}
    out = []
    for t in range(0, match["info"]["gameDuration"], 2):
        down = {k["victimId"] for k in kills if k["timestamp"] / 1000 <= t < k["timestamp"] / 1000 + 28}
        nxt = next((k["timestamp"] / 1000 - t for k in kills if k["victimId"] == pid and k["timestamp"] / 1000 > t), 999)
        f = pf(frame_at(tl, t * 1000), pid)
        hpm = 600 + f["level"] * 105
        out.append({"t": t + .3, "hp": 0 if pid in down else round(hpm * (.27 if nxt < 22 else .8)), "hpm": hpm, "g": f["currentGold"], "lv": f["level"],
                    "cs": f["minionsKilled"], "dead": pid in down, "aa": 5 - sum(team[x] == team[pid] for x in down), "ea": 5 - sum(team[x] != team[pid] for x in down)})
    return {"samples": out}


def to_client(match, tl):
    """Vira a partida para o formato do cliente do LoL, que é mais pobre que o da API da Riot."""
    info, parts, who = match["info"], [], []
    for p in info["participants"]:
        st = {k: v for k, v in p.items() if k in STATS}
        perks = [x["perk"] for s in p["perks"]["styles"] for x in s["selections"]]
        st.update({f"perk{i}": x for i, x in enumerate(perks)}, perkPrimaryStyle=p["perks"]["styles"][0]["style"], perkSubStyle=p["perks"]["styles"][1]["style"],
                  damageDealtToTurrets=p["damageDealtToBuildings"], damageDealtToObjectives=p["damageDealtToEpicMonsters"] + p["damageDealtToBuildings"],
                  magicalDamageTaken=round(p["totalDamageTaken"] * .45), physicalDamageTaken=round(p["totalDamageTaken"] * .5), trueDamageTaken=round(p["totalDamageTaken"] * .05))
        parts.append({"participantId": p["participantId"], "teamId": p["teamId"], "championId": p["championId"], "spell1Id": p["summoner1Id"],
                      "spell2Id": p["summoner2Id"], "stats": st, "timeline": {"lane": "NONE", "role": "SOLO"}})
        who.append({"participantId": p["participantId"], "player": {"puuid": p["puuid"], "gameName": p["riotIdGameName"], "tagLine": "BAN"}})
    ev = ("type", "timestamp", "itemId", "participantId", "teamId", "killerId", "victimId", "skillSlot", "position", "assistingParticipantIds",
          "buildingType", "laneType", "towerType", "monsterType", "monsterSubType")
    real = ("CHAMPION_KILL", "BUILDING_KILL", "ELITE_MONSTER_KILL")          # o de verdade só manda esses três
    frames = [dict(f, events=[{k: e[k] for k in ev if k in e} for e in f["events"] if e["type"] in real]) for f in tl["info"]["frames"]]
    return ({**{k: info[k] for k in ("gameCreation", "gameDuration", "gameVersion", "gameMode", "mapId", "queueId", "platformId")},
             "gameId": int(match["metadata"]["matchId"].split("_")[1]), "participants": parts, "participantIdentities": who}, {"frames": frames})


STATS = {"win", "kills", "deaths", "assists", "champLevel", "totalMinionsKilled", "neutralMinionsKilled", "goldEarned", "totalDamageDealtToChampions", "visionScore",
         "visionWardsBoughtInGame", "wardsPlaced", "totalDamageTaken", "damageSelfMitigated", "timeCCingOthers", "roleBoundItem", "wardsKilled", "neutralMinionsKilledEnemyJungle",
         "physicalDamageDealtToChampions", "magicDamageDealtToChampions", "trueDamageDealtToChampions", *(f"item{i}" for i in range(7))}


LIVE = ((122, 254, 103, 222, 117), (86, 64, 238, 51, 16))          # os dez da partida de mentira


TRIOS = ((222, 103, 89), (86, 64, 238), (51, 16, 122), (254, 117, 114), (61, 32, 412), (22, 99, 54))          # os dezoito da Arena de mentira: você é o segundo


def drill_packet(t):
    """O Modo de Treino: só você, sem ninguém do outro lado."""
    g = live_packet(t)
    g["gameData"].update(gameMode="PRACTICETOOL", mapNumber=11)
    g["allPlayers"] = [dict(p, position="") for p in g["allPlayers"] if p["riotIdGameName"] == "Demo"]
    g["events"]["Events"] = []
    return g


def arena_packet(t):
    """O mesmo pacote numa Arena: dezoito jogadores, itens de lá e nenhum objetivo."""
    g = live_packet(t)
    base, players = g["allPlayers"][2], []
    for side, trio in enumerate(TRIOS):
        for i, c in enumerate(x for x in trio if x in CHAMPS):
            v, me = CHAMPS[c], (side, i) == (0, 1)
            path = [BOOTS[v[12]], *CORES[v[12]][0]]
            players.append(dict(base, championName=v[1], rawChampionName=f"game_character_displayname_{v[0]}", team="CHAOS" if side else "ORDER", position="", level=min(18, 3 + int(t / 90)),
                                items=[{"itemID": int(f"22{x}"), "count": 1, "price": 0, "slot": n} for n, x in enumerate(path[:1 + int(t / 240)])], scores=dict(base["scores"], creepScore=0),
                                **{k: ("Demo#BR1" if k != "riotIdGameName" else "Demo") if me else f"Fulano{side}{i}" + ("" if k == "riotIdGameName" else "#BR1") for k in ("riotId", "riotIdGameName", "summonerName")}))
    return dict(g, gameData={"gameMode": "CHERRY", "gameTime": t}, allPlayers=players, events={"Events": [{"EventID": 0, "EventName": "GameStart", "EventTime": 0}]}, activePlayer=dict(g["activePlayer"], level=min(18, 3 + int(t / 90)), currentGold=1700))


def live_packet(t, aram=False):
    """Um pacote da Live Client Data API no minuto pedido, com campos e nomes como os de verdade."""
    evs, eid = [], 0

    def ev(name, at, **kw):
        nonlocal eid
        if at <= t:
            evs.append({"EventID": eid, "EventName": name, "EventTime": at, **kw})
            eid += 1
    name = lambda side, i: "Demo" if (side, i) == (0, 2) else f"Fulano{side}{i}"
    ev("GameStart", 0)
    ev("DragonKill", 412, KillerName=name(0, 1), Assisters=[name(0, 2)], DragonType="Fire", Stolen="False")
    for k in range(3):
        ev("HordeKill", 500 + k * 6, KillerName=name(1, 1), Assisters=[])
    ev("DragonKill", 730, KillerName=name(1, 1), Assisters=[], DragonType="Water", Stolen="False")
    ev("HeraldKill", 940, KillerName=name(0, 1), Assisters=[], Stolen="False")
    ev("BaronKill", 1290, KillerName=name(1, 1), Assisters=[name(1, 2)], Stolen="False")
    ev("ChampionKill", 1310, KillerName="Demo", VictimName=name(1, 3), Assisters=[])
    ev("InhibKilled", 1345, KillerName=name(1, 0), InhibKilled="Inhib_TOrder_L0_P1_2971077479", Assisters=[])
    if aram:                                                                 # na ponte só existe o inibidor
        evs = [e for e in evs if e["EventName"] in ("GameStart", "ChampionKill", "InhibKilled")]
    m, players = t / 60, []
    for side, champs in enumerate(LIVE):
        for i, c in enumerate(champs):
            v, role = CHAMPS[c], ROLES[i]
            path = [BOOTS[v[12]]] + list(CORES[v[12]][0]) + [x for x in LATE[v[12]] if x not in CORES[v[12]][0]]
            budget, items = (330 if role != "UTILITY" else 210) * m * (1 + .05 * side), []
            for x in path:
                cost = 1100 if x == path[0] else ITEMS[x][1]
                if cost <= budget and len(items) < 6:
                    items.append({"itemID": x, "count": 1, "price": cost, "slot": len(items)})
                    budget -= cost
            if (side, i) == (0, 2) and budget > 1300:
                items.append({"itemID": 3802, "count": 1, "price": 1200, "slot": 6})
                budget -= 1200
            who = name(side, i) if (side, i) != (1, 4) else v[1]             # um escondeu o nome: o raio-x tem que pular
            second = {"TOP": 12, "JUNGLE": 11, "MIDDLE": 14, "BOTTOM": 21, "UTILITY": 14}[role]
            players.append({"summonerSpells": {k: {"displayName": SPELLS[x][1], "rawDisplayName": f"GeneratedTip_SummonerSpell_{SPELLS[x][0]}_DisplayName"} for k, x in (("summonerSpellOne", 4), ("summonerSpellTwo", second))},
                            "championName": v[1], "rawChampionName": f"game_character_displayname_{v[0]}", "riotId": f"{who}#BR1", "riotIdGameName": who, "summonerName": f"{who}#BR1",
                            "team": "CHAOS" if side else "ORDER", "position": "NONE" if aram else role, "level": min(18, 1 + int(m * .75)), "isDead": False, "isBot": False, "items": items,
                            "scores": {"creepScore": int((7.4 if role in ("TOP", "MIDDLE", "BOTTOM") else 5.6 if role == "JUNGLE" else 1) * max(0, m - 1)) // 10 * 10, "kills": 2, "deaths": 1, "assists": 3, "wardScore": 9}})
            if (side, i) == (0, 2):
                bag = budget
    lv = min(18, 1 + int(m * .75))
    seq, ab = list("QEWQQRQEQEREEWWRWW")[:max(0, lv - 1)], {}
    for k in "QWER":
        ab[k] = {"abilityLevel": seq.count(k), "displayName": k, "id": k}
    return {"gameData": {"gameMode": "KIWI" if aram else "CLASSIC", "gameTime": t}, "allPlayers": players, "events": {"Events": evs},
            "activePlayer": {"riotId": "Demo#BR1", "summonerName": "Demo#BR1", "level": lv, "currentGold": round(bag), "abilities": ab,
                             "championStats": {"currentHealth": 1500, "maxHealth": 1900, "armor": 74, "magicResist": 45}}}


class FakeClient(Client):
    pause = 0

    def __init__(self):
        super().__init__()
        now, r, self.games = int(time.time() * 1000), random.Random(7), {}
        for i in range(24):
            role = "MIDDLE" if i % 4 else "BOTTOM"
            self.games[9000000 - i] = (now - 3600_000 * (3 + i * 9), r.choice(ME[role]), role)
        self.pages = [{"id": 1, "name": "minha página", "isDeletable": True}]
        self.sets = {"accountId": 1, "timestamp": 0, "itemSets": [{"uid": "meu", "title": "meu conjunto", "blocks": []}]}
        self.stage, self.locked, self.hover, self.aram, self.to_ban, self.spells = "ChampSelect", 0, 0, False, False, [12, 4]
        self.arena, self.special = False, None               # special: (modo, mapa, nome) de uma fila de evento
        self.fell = 0                                        # quem caiu na Bravura: o cliente só conta quando a partida carrega
        self.clock = None
        self.said, self.since, self.marked, self.banned = None, 0., 0, 0                         # a fila: o que você respondeu e desde quando. O ban: quem está marcado e quem saiu
        self.one, self.bench, self.rolls, self.given = 103, [61, 32, 22, 114, 412], 1, []           # o ARAM: o seu, o banco, os sorteios e as cartas de campeão do começo

    def line(self):
        """A fila de mentira anda sozinha: oito segundos procurando, doze para responder e, com o seu aceite, a seleção abre."""
        gone = time.time() - self.since
        if self.stage == "Matchmaking" and gone > 8:
            self.stage, self.since, self.said = "ReadyCheck", time.time(), None
        elif self.stage == "ReadyCheck" and (self.said == "Declined" or gone > (12 if not self.said else 2.5)):
            self.stage, self.since = ("ChampSelect" if self.said == "Accepted" else "Lobby"), time.time()
            self.to_ban, self.locked, self.hover, self.marked = True, 0, 0, 0
        return self.stage

    def request(self, method, path, body=None):
        if method == "GET":
            return self.get(path)
        if path.endswith("matchmaking/search"):
            self.stage, self.since = ("Matchmaking" if method == "POST" else "Lobby"), time.time()
        elif "/ready-check/" in path:
            self.said, self.since = ("Accepted" if path.endswith("accept") else "Declined"), time.time()
        elif "/bench/swap/" in path:
            new = int(path.rsplit("/", 1)[1])
            self.bench[self.bench.index(new)], self.one = self.one, new
        elif path.endswith("/reroll"):
            self.bench, self.one, self.rolls = [*self.bench, self.one], next(c for c in (81, 202, 134, 43) if c not in self.bench), self.rolls - 1
        elif self.given and "/actions/" in path:
            self.hover = (body or {}).get("championId", self.hover)
            if (body or {}).get("completed"):
                self.one, self.bench, self.given = self.hover, [c for c in self.given if c != self.hover], []
        elif self.to_ban and "/actions/12" in path:
            self.marked = body.get("championId", self.marked)
            if body.get("completed"):
                self.banned, self.to_ban, self.clock = self.marked, False, None
        elif method == "DELETE":
            self.pages = [p for p in self.pages if p["id"] != int(path.rsplit("/", 1)[1])]
        elif "/actions/" in path:                        # a escolha do campeão: mostrar, ou confirmar
            if self.to_ban and body.get("completed"):
                raise ClientError("not-found")
            self.hover = body.get("championId", self.hover)
            if body.get("completed") or path.endswith("/complete"):
                self.locked = self.hover
        elif method == "PATCH":
            self.spells = [body["spell1Id"], body["spell2Id"]]
        elif "perks" in path:
            self.pages.append(dict(body, id=max((p["id"] for p in self.pages), default=0) + 1, isDeletable=True))
        else:
            self.sets = body

    def session(self):
        """Uma seleção parada no meio: você é o meio, o inimigo já mostrou Zed, Lee Sin e Caitlyn."""
        s = self._session()
        next(p for p in s["myTeam"] if p["cellId"] == s["localPlayerCellId"]).update(spell1Id=self.spells[0], spell2Id=self.spells[1])
        return s

    def _session(self):
        if self.aram:
            pick = [[{"id": 40, "type": "pick", "actorCellId": 0, "championId": self.hover, "completed": False, "isInProgress": True}]] if self.given else []
            return {"gameId": 2, "localPlayerCellId": 0, "benchEnabled": True, "timer": {"phase": "BAN_PICK" if self.given else "FINALIZATION"}, "bans": {}, "actions": pick, "theirTeam": [],
                    "benchChampions": [] if self.given else [{"championId": c} for c in self.bench], "allowRerolling": True, "rerollsRemaining": 0 if self.given else self.rolls,
                    "myTeam": [{"cellId": i, "championId": c, "championPickIntent": 0, "assignedPosition": ""} for i, c in enumerate((self.hover if self.given else self.one, 86, 222, 89, 64))]}
        if self.arena:
            me = self.locked or self.hover
            return {"gameId": 3, "localPlayerCellId": 1, "benchEnabled": False, "timer": {"phase": "BAN_PICK"}, "bans": {}, "theirTeam": [],
                    "myTeam": [{"cellId": i, "championId": c, "championPickIntent": 0, "assignedPosition": ""} for i, c in enumerate((222, me, 0))],
                    "actions": [[{"id": 20 + i, "type": "pick", "actorCellId": i, "championId": c, "completed": i == 0 or i == 1 and bool(self.locked), "isInProgress": True} for i, c in enumerate((222, me, 0))]]}
        me = self.locked or self.hover
        pos, mine = ("top", "jungle", "middle", "bottom", "utility"), (122, 254, me, 222, 0)
        if not self.clock or self.clock < time.time():                                             # meio minuto para escolher, e recomeça
            self.clock = time.time() + 27
        timer = {"phase": "BAN_PICK", "adjustedTimeLeftInPhase": 27000, "internalNowInEpochMs": round(self.clock * 1000) - 27000}
        if self.to_ban:                                  # fase de ban: ninguém escolheu, o time só mostrou intenção
            return {"gameId": 1, "localPlayerCellId": 2, "benchEnabled": False, "timer": timer, "bans": {"myTeamBans": [], "theirTeamBans": []},
                    "myTeam": [{"cellId": i, "championId": 0, "championPickIntent": c, "assignedPosition": p} for i, (c, p) in enumerate(zip(mine, pos))],
                    "theirTeam": [{"cellId": 5 + i, "championId": 0, "assignedPosition": ""} for i in range(5)],
                    "actions": [[{"id": 10 + i, "type": "ban", "actorCellId": i, "championId": 90 if not i else self.marked if i == 2 else 0, "completed": not i, "isInProgress": bool(i)} for i in range(5)],
                                [{"id": 20 + i, "type": "pick", "actorCellId": i, "championId": me if i == 2 else 0, "completed": False} for i in range(10)]]}
        pick = lambda cell, c: {"id": 20 + cell, "type": "pick", "actorCellId": cell, "championId": c, "completed": bool(c) and (cell != 2 or bool(self.locked)), "isInProgress": cell == 2 and not self.locked}
        return {"gameId": 1, "localPlayerCellId": 2, "benchEnabled": False, "timer": timer, "bans": {"myTeamBans": [], "theirTeamBans": []},
                "myTeam": [{"cellId": i, "championId": c, "championPickIntent": 0, "assignedPosition": p} for i, (c, p) in enumerate(zip(mine, pos))],
                "theirTeam": [{"cellId": 5 + i, "championId": c, "assignedPosition": ""} for i, c in enumerate((238, 64, 51, 0, 0))],
                "actions": [[{"type": "ban", "actorCellId": 0, "championId": 90, "completed": True}], [{"type": "ban", "actorCellId": 2, "championId": self.banned, "completed": True}],
                            [pick(i, c) for i, c in enumerate(mine)]]}

    def get(self, path):
        if "gameflow-phase" in path:
            return self.line()
        if path.endswith("subset-champion-list"):
            return list(self.given)
        if path.endswith("/lol-matchmaking/v1/search"):
            return {"timeInQueue": time.time() - self.since, "estimatedQueueTime": 95.}
        if path.endswith("/ready-check"):
            return {"state": "InProgress", "playerResponse": self.said or "None", "timer": time.time() - self.since}
        if path.endswith("pickable-champion-ids"):
            return [c for c in CHAMPS if c not in (157, 517)]                # esta conta não tem Yasuo nem Sylas
        if "champ-select" in path:
            return self.session()
        if path.endswith("/lol-game-queues/v1/queues"):
            return [{"id": q, "name": n, "shortName": n, "description": n, "gameMode": m} for q, n, m in ((420, "Ranqueada Solo/Duo", "CLASSIC"), (450, "ARAM", "ARAM"), (1020, "Um por Todos", "ONEFORALL"))]
        if path.endswith("/lol-lobby/v2/lobby"):
            return {"gameConfig": {"queueId": 420, "isCustom": False}, "localMember": {"isLeader": True}, "members": [{}], "canStartActivity": True} if self.stage == "Lobby" else {}
        if path.endswith("game-settings"):
            return {"HUD": {"MinimapScale": 1.0, "FlipMiniMap": False, "GlobalScale": 0.}}
        if path.endswith("/perks/v1/pages") or path.endswith("/lol-perks/v1/pages"):
            return list(self.pages)
        if "perks/v1/inventory" in path:
            return {"canAddCustomPage": True}
        if "item-sets" in path:
            return json.loads(json.dumps(self.sets))
        if path.endswith("current-summoner"):
            return {"puuid": "eu", "summonerId": 77, "gameName": "Demo", "tagLine": "BAN", "profileIconId": 588}
        if "current-ranked-stats" in path:
            return {"queueMap": {"RANKED_SOLO_5x5": {"tier": "GOLD", "division": "II", "leaguePoints": 47, "wins": 61, "losses": 58}, "RANKED_FLEX_SR": {"tier": "NONE"}}}
        if "gameflow/v1/session" in path:
            if self.arena:
                who = [("x-1", 222), ("eu", self.locked if self.locked > 0 else self.fell or -3), ("x-2", 86)] if self.stage != "ChampSelect" else []
                return {"gameData": {"queue": {"id": 1750, "gameMode": "CHERRY"}, "playerChampionSelections": [{"puuid": p, "championId": c, "spell1Id": 4, "spell2Id": 32} for p, c in who],
                                     "teamOne": [{"puuid": p, "championId": c} for p, c in who], "teamTwo": []}, "map": {"id": 30}}
            key, place, name = self.special or (("ARAM", 12, "ARAM") if self.aram else ("CLASSIC", 11, "Ranqueada Solo/Duo"))
            return {"map": {"id": place}, "gameData": {"queue": {"gameMode": key, "description": name}, **{k: [{"puuid": "eu" if c == LIVE[0][2] and not t else f"x-{t}-{c}", "championId": c} for c in LIVE[t]] for t, k in enumerate(("teamOne", "teamTwo"))}}}
        path = path.replace("ranked-stats/eu", f"ranked-stats/x-0-{LIVE[0][2]}").replace("/lol/eu/", f"/lol/x-0-{LIVE[0][2]}/")          # o seu perfil, no raio-x
        if "ranked-stats/x-" in path:
            r = random.Random(path)
            return {"queueMap": {"RANKED_SOLO_5x5": {"tier": r.choice(("SILVER", "GOLD", "GOLD", "PLATINUM")), "division": r.choice(("I", "II", "III", "IV")), "leaguePoints": r.randint(0, 99)}}}
        if "/lol/x-" in path:
            c, r = int(path.split("/matches")[0].rsplit("-", 1)[1]), random.Random(path)
            love, die, luck, now = r.random(), r.uniform(3, 8), r.uniform(.3, .7), int(time.time() * 1000)
            return {"games": {"games": [{"gameId": i, "queueId": 420, "gameDuration": 1800, "gameCreation": now - i * 7200_000, "participants": [{
                "championId": c if r.random() < love else r.choice(list(CHAMPS)), "spell1Id": 4, "spell2Id": 11 if CHAMPS[c][2] == "JUNGLE" else 14, "stats": {
                    "win": r.random() < luck, "kills": r.randint(1, 12), "deaths": max(0, round(r.gauss(die, 2))), "assists": r.randint(2, 14),
                    "totalMinionsKilled": r.randint(150, 240), "neutralMinionsKilled": 8, "firstBloodKill": r.random() < .3}}]} for i in range(20)]}}
        if "/champion-mastery/v1/x-" in path:
            return [{"championId": c, "championPoints": 60000} for c in CHAMPS]
        if "champion-mastery" in path:
            return [{"championId": c, "championPoints": p} for c, p in
                    ((103, 182000), (61, 74000), (134, 41000), (90, 22000), (51, 38000), (202, 19000), (238, 9000), (86, 12000))]
        if "/matches?" in path:
            a, b = (int(x.split("=")[1]) for x in path.split("?")[1].split("&"))
            return {"games": {"games": [{"gameId": g, "queueId": 420, "mapId": 11, "platformId": "BR1", "gameCreation": self.games[g][0]} for g in list(self.games)[a:b + 1]]}}
        gid = int(path.rsplit("/", 1)[1])
        if gid not in self.games:
            raise ClientError("not-found")
        game, tl = to_client(*simulate(f"BR1_{gid}", *self.games[gid]))
        return tl if "timelines" in path else game


def past_seasons():
    """As temporadas passadas da conta de demonstração, no formato compacto do OP.GG."""
    day = lambda n: time.strftime("%Y-%m-%dT%H:%M:%S+09:00", time.gmtime(time.time() + 9 * 3600 - n * 86400))
    info = lambda t, d, lp, n: f'RankInfo("{t}",{d},{lp},"{day(n)}")'
    old = ((23, "BRONZE", 2, 41, 1080, "BRONZE", 1, 3, 1120), (25, "SILVER", 4, 12, 950, "SILVER", 3, 60, 980), (27, "SILVER", 2, 77, 820, "SILVER", 1, 22, 850),
           (29, "GOLD", 4, 5, 712, "GOLD", 3, 48, 740), (31, "SILVER", 1, 88, 347, "GOLD", 2, 9, 480))
    return ("class LolGetSummonerProfile: data\nclass Data: summoner\nclass Summoner: lp_histories,previous_season_tiers,current_season_high_tiers\nclass PreviousSeasonTier: season_id,rank_entries\n"
            "class RankEntrie: game_type,rank_info,high_rank_info\nclass RankEntrie1: game_type\nclass RankEntrie3: game_type,high_rank_info\nclass RankInfo: tier,division,lp,created_at\n\n"
            "LolGetSummonerProfile(Data(Summoner([],[" + ",".join(f'PreviousSeasonTier({s},[RankEntrie("SOLORANKED",{info(t, d, lp, n)},{info(*high)}),RankEntrie1("FLEXRANKED")])' for s, t, d, lp, n, *high in reversed(old))
            + f'],PreviousSeasonTier(33,[RankEntrie3("SOLORANKED",{info("GOLD", 1, 12, 66)})]))))')


def fake_elo(db, who):
    """O elo depois de cada uma das últimas partidas, como se o app já estivesse ligado nelas. Das outras da temporada, só o resultado, que é o que o cliente guarda."""
    from .db import unpack
    from .ladder import floor, named
    r, v, w, l, first = random.Random(5), 1447, 61, 58, time.time()
    for g in db.all("SELECT match_id,ts,duration,win,champ,pid,raw FROM mine WHERE queue=420 ORDER BY ts DESC LIMIT 40"):
        tier, div, lp = named(v)
        d, first = next(p for p in unpack(g["raw"])["info"]["participants"] if p["participantId"] == g["pid"]), g["ts"] // 1000
        db.run("INSERT OR REPLACE INTO elo(who,queue,ts,src,tier,div,lp,wins,losses) VALUES(?,'RANKED_SOLO_5x5',?,'lol',?,?,?,?,?)", who, first + g["duration"] + 90, tier, div, lp, w, l)
        db.run("INSERT OR REPLACE INTO games VALUES(?,?,420,?,?,?,?,?,?)", who, g["match_id"], first + g["duration"], g["champ"], g["win"], d["kills"], d["deaths"], d["assists"])
        v, w, l = v - (r.randint(18, 24) if g["win"] else -r.randint(16, 21)), w - bool(g["win"]), l - (not g["win"])
    old, start = [1] * w + [0] * l, floor() + 9 * 86400
    r.shuffle(old)
    for i, win in enumerate(old):
        db.run("INSERT OR REPLACE INTO games VALUES(?,?,420,?,?,?,?,?,?)", who, f"BR1_{8000000 + i}", int(start + (first - 7200 - start) * (i + .5 + r.uniform(-.4, .4)) / len(old)),
               r.choice((103, 103, 61, 134, 90, 51)), win, r.randint(3, 13) + 2 * win, r.randint(2, 9) - win, r.randint(3, 13))


def fake_diary(db):
    """Uma previsão para cada partida e duas anotações, como se o app já estivesse ligado nelas."""
    r = random.Random(9)
    for g in db.all("SELECT match_id,ts,champ,role,win FROM mine ORDER BY ts"):
        p = min(.63, max(.38, .5 + (.022 if g["win"] else -.018) + r.gauss(0, .035)))
        db.run("INSERT OR REPLACE INTO guesses(at,champ,role,foe,p,margin,match_id,win,who) VALUES(?,?,?,NULL,?,4,?,?,?)", g["ts"] // 1000, g["champ"], g["role"], round(p, 4), g["match_id"], g["win"], db.get("owner"))
    for n, row in enumerate(db.all("SELECT opp, COUNT(*) n FROM parts WHERE source='mine' AND me=1 AND opp IS NOT NULL GROUP BY opp ORDER BY n DESC LIMIT 2")):
        db.run("INSERT OR REPLACE INTO notes VALUES(?,?,?)", row["opp"], ("Segura a habilidade principal até ele gastar a dele. No nível 6, joga atrás das tropas.", "Perde a troca longa. Bate, sai e volta quando a passiva dele cair.")[n], db.get("meta_at") or 0)


NICKS = ("Pedrinho do Mid", "Sem Mana", "GG Izi", "Tia do Zap", "Smite Cego", "Zé Flash", "Cadê o Jungle", "Bronze Eterno", "Rei do Kiting", "Última Ward", "Café Frio", "Só Mais Uma", "Dona Redenção", "Farm é Vida", "Ping de Perigo", "Sem Flash")


def scoreboard(gid, queue, mode, start, champ, win):
    """Uma partida de modo rápido, com o placar completo, no formato do cliente do LoL. É só o resultado: esses modos não têm análise."""
    r, arena, chaos = random.Random(f"placar-{gid}"), mode == "CHERRY", mode == "KIWI"
    who = [champ, *r.sample([c for c in CHAMPS if c != champ], 15 if arena else 9)]
    size, minutes = 2 if arena else 5, r.uniform(16, 24) if mode != "CLASSIC" else r.uniform(22, 34)
    first = r.randrange(4) if win else r.randrange(4, 8)
    order, busy = [first, *r.sample([n for n in range(8) if n != first], 7)], {"ARAM": 2.4, "KIWI": 2.9, "CHERRY": 1.1}.get(mode, 1)
    parts, ids, nicks = [], [], r.sample(NICKS, 16)
    for i, c in enumerate(who):
        team, prof = i // size, CHAMPS[c][12]
        won = order[team] < 4 if arena else win == (team == 0)
        k, d, a = (max(0, round(r.gauss(m * busy, 1.8 * busy))) for m in ((6.4 if won else 4.6), (4.4 if won else 6.6), (8 if won else 5.5)))
        bag = [BOOTS[prof], *r.choice(CORES[prof]), *LATE[prof]]
        bag = list(dict.fromkeys(bag))[:r.randint(4, 6)]
        cards = r.sample([i for l in CARDS.values() for i, _ in l], 4) if chaos else []
        parts.append({"participantId": i + 1, "teamId": 100 if team == 0 or arena else 200, "championId": c, "spell1Id": 4, "spell2Id": 32 if mode in ("ARAM", "KIWI") else 14, "stats": {
            "win": won, "kills": k, "deaths": d, "assists": a, "champLevel": r.randint(15, 18), "goldEarned": round(minutes * r.uniform(520, 700)), "totalDamageDealtToChampions": round((k * 1500 + a * 600 + 6000) * r.uniform(.8, 1.25)),
            "totalMinionsKilled": 0 if arena else round(minutes * r.uniform(1.4, 3.6) * (1.9 if mode == "CLASSIC" else 1)), "neutralMinionsKilled": 0, **{f"item{n}": x for n, x in enumerate(bag)},
            **{f"playerAugment{n + 1}": x for n, x in enumerate(cards)}, **({"playerSubteamId": team + 1, "subteamPlacement": order[team] + 1} if arena else {})}})
        ids.append({"participantId": i + 1, "player": {"puuid": "eu" if not i else f"x{gid}-{i}", "gameName": "Demo" if not i else nicks[i]}})
    return {"gameId": gid, "platformId": "BR1", "queueId": queue, "gameMode": mode, "mapId": 11 if mode == "CLASSIC" else 30 if arena else 12, "gameCreation": start, "gameDuration": round(minutes * 60), "participants": parts, "participantIdentities": ids}


def fake_board(svc):
    """As partidas dos outros modos, no meio das ranqueadas."""
    from . import board
    from .db import pack
    db, who = svc.db, svc.db.get("owner")
    r, now, gid = random.Random(12), int(time.time() * 1000), 7000000
    modes = [(450, "ARAM")] * 9 + [(2400, "KIWI")] * 8 + [(400, "CLASSIC")] * 6 + [(480, "SWIFTPLAY")] * 3 + [(1700, "CHERRY")] * 4 + [(900, "URF")] * 3 + [(1020, "ONEFORALL")] * 2 + [(0, "CLASSIC"), (890, "CLASSIC")]
    r.shuffle(modes)
    for n, (queue, mode) in enumerate(modes):
        g = scoreboard(gid - n, queue, mode, now - round(3600_000 * (1.2 + n * 6.1 + r.uniform(0, 3))), r.choice((103, 103, 61, 222, 51, 81, 412, 64, 777)), n % 9 not in (1, 4, 6, 8))
        if n == 11:                                      # uma refeita, que não entra na conta
            g["gameDuration"] = 92
            g["participants"][0]["stats"].update(kills=0, deaths=0, assists=0, totalMinionsKilled=0, totalDamageDealtToChampions=0, goldEarned=500, win=False, gameEndedInEarlySurrender=True, item1=0, item2=0, item3=0, item4=0, item5=0)
        board.keep(db, who, [g])
        l = [dict(board.score(p), side=p["teamId"], who=i["player"]["gameName"], id=i["player"]["puuid"], me=i["player"]["puuid"] == who) for p, i in zip(g["participants"], g["participantIdentities"])]
        db.run("UPDATE board SET more=? WHERE who=? AND match_id=?", pack(l), who, f"BR1_{g['gameId']}")
    board.learn(svc)


PALS = (("Capivara", "JUNGLE", .27, .16), ("Bolovo", "TOP", .16, .02), ("Pastel", "UTILITY", .13, -.16))          # os amigos do demo: nome, rota, em que parte das partidas aparecem e o quanto ajudam


def fake_year(svc):
    """Os meses de antes: só o placar, com alguns amigos que se repetem, dias cheios e dias sem jogo, e um horário bom e um ruim de verdade."""
    from datetime import datetime, timedelta

    from . import board
    from .db import pack, unpack
    db, who, r = svc.db, svc.db.get("owner"), random.Random(2027)
    save = lambda mid, l: db.run("UPDATE board SET more=? WHERE who=? AND match_id=?", pack(l), who, mid)

    def pal(l, n, name):
        l[n].update(who=name, id="amigo-" + name)
    for row in db.all("SELECT match_id, queue, ts, champ, win, duration, raw FROM mine"):          # as analisadas também entram, com o amigo na rota dele
        ps = unpack(row["raw"])["info"]["participants"]
        me = next(p for p in ps if p["championId"] == row["champ"] and bool(p["win"]) == bool(row["win"]))
        l = [dict(board.score({"championId": p["championId"], "stats": p}), side=p["teamId"], who="" if p is me else NICKS[n], id=f"{row['match_id']}-{n}", me=p is me) for n, p in enumerate(ps)]
        for name, role, often, _ in PALS:
            n = next(n for n, p in enumerate(ps) if p["teamId"] == me["teamId"] and p["teamPosition"] == role)
            if ps[n] is not me and r.random() < 1.7 * often:
                pal(l, n, name)
        x = dict(board.told(svc, row), who=who, spells="[]")
        db.run(f"INSERT OR REPLACE INTO board({board.COLS}) VALUES({','.join('?' * len(board.COLS.split(',')))})", *(x[c] for c in board.COLS.split(",")))
        save(row["match_id"], l)
    now, gid = datetime.now(), 6000000
    for back in range(13, 180):
        if r.random() < .47:
            continue
        for _ in range(r.choice((1, 1, 2, 2, 3, 4))):
            hour, gid = r.choice((0, 1, 1, 2, 14, 16, 18, 19, 20, 20, 21, 21, 22, 22, 23)), gid - 1
            here = [p for p in PALS if r.random() < p[2]]
            odds = .5 + (.2 if 20 <= hour <= 22 else -.24 if hour <= 2 else 0) + sum(p[3] for p in here)
            queue, mode = r.choice(((420, "CLASSIC"),) * 5 + ((450, "ARAM"), (2400, "KIWI"), (400, "CLASSIC")))
            at = (now - timedelta(days=back)).replace(hour=hour, minute=r.randrange(60), second=0, microsecond=0)
            g = scoreboard(gid, queue, mode, int(at.timestamp() * 1000), r.choice((103, 103, 61, 134, 51)), r.random() < odds)
            board.keep(db, who, [g])
            l = [dict(board.score(p), side=p["teamId"], who=i["player"]["gameName"], id=i["player"]["puuid"], me=i["player"]["puuid"] == who) for p, i in zip(g["participants"], g["participantIdentities"])]
            for n, p in enumerate(here):
                pal(l, n + 1, p[0])
            save(f"BR1_{gid}", l)


def fake_plays(svc):
    """Jogadas dos modos que o coach não analisa. A partida é inventada, e quem acha a jogada nela é a mesma conta das de verdade."""
    from . import board, moments
    db, who, r = svc.db, svc.db.get("owner"), random.Random(31)
    script = {"KIWI": [(412, 0, 6, [2]), (415, 0, 7, []), (421, 0, 9, [1, 3]), (424, 0, 5, []), (668, 8, 1, [6]), (670, 8, 2, []), (672, 5, 3, [8]), (675, 6, 4, []), (683, 0, 8, []), (690, 0, 5, [])],
              "ARAM": [(300, 6, 1, []), (507, 0, 6, []), (509, 2, 7, [0]), (512, 0, 8, [2]), (515, 0, 9, []), (518, 0, 5, [1])],
              "CHERRY": [(310, 4, 1, [5]), (321, 0, 4, []), (329, 0, 5, []), (700, 1, 8, [0]), (962, 0, 6, [1])],
              "URF": [(204, 0, 7, []), (209, 0, 5, []), (216, 0, 9, []), (480, 6, 0, []), (733, 0, 6, [])]}
    for mode, kills in script.items():
        for row in db.all("SELECT * FROM board WHERE who=? AND mode=? AND early=0 ORDER BY ts DESC LIMIT 2", who, mode):
            others = r.sample([c for c in CHAMPS if c != row["champ"]], 9)
            down = lambda t, i: any(v == i and k <= t < k + 26 for k, _, v, _ in kills)
            log = {"mode": mode, "place": {"KIWI": 12, "ARAM": 12, "CHERRY": 30}.get(mode, 11), "me": 0, "win": bool(row["win"]), "people": [[c, i < 5, False] for i, c in enumerate([row["champ"], *others])], "kda": [row["k"], row["d"], row["a"]],
                   "kills": [list(k) for k in kills], "takes": [[733, 0, "BaronKill", True, False]] if mode == "URF" else [], "downs": [], "aces": [[518, True]] if mode == "ARAM" else [], "end": row["duration"],
                   "pulse": [[t, 8 if mode == "KIWI" and 684 < t < 694 else 80, sum(not down(t, i) for i in range(5)), sum(not down(t, i) for i in range(5, 10)), int(down(t, 0))] for t in range(0, row["duration"], 2)]}
            tale = {"champ": row["champ"], "kind": board.kind(row["queue"], mode), "name": board.title(row["queue"], mode), "win": bool(row["win"]), "place": row["place"] or None, "kda": log["kda"], "high": moments.find(log, svc.st.champ_name, row["place"])}
            db.run("INSERT OR REPLACE INTO plays(who,match_id,ts,data) VALUES(?,?,?,?)", who, row["match_id"], row["ts"], json.dumps(tale, ensure_ascii=False))


# quem também aparece em outra rota, e o que faz nela: {campeão: {rota: (jeito, jogos)}}
ALSO = {54: {"MIDDLE": ("mage", 11000)}, 122: {"JUNGLE": ("bruiser", 13000)}, 112: {"BOTTOM": ("mage", 9000)}}


def does(champ, role):
    """O jeito de itemizar do campeão nessa rota. None se ele não aparece nela."""
    return CHAMPS[champ][12] if CHAMPS[champ][2] == role else ALSO.get(champ, {}).get(role, (None,))[0]


def fake_opgg(tool, args):
    """Responde como o MCP do OP.GG: ora no formato compacto, ora em JSON."""
    seed = lambda *k: random.Random(hashlib.md5(repr(k).encode()).hexdigest())
    if tool == "lol_list_champions":
        body = ",".join(f"Champion({i},{json.dumps(v[0])},{json.dumps(v[1])})" for i, v in CHAMPS.items())
        # o de verdade também manda cópias de um modo especial com o mesmo nome
        return f'class LolListChampions: data\nclass Data: champions\nclass Champion: champion_id,key,name\n\nLolListChampions(Data([{body},Champion(60103,"Jade_Ahri","Ahri")]))'
    if tool == "lol_list_lane_meta_champions":
        cols = "champion,is_rip,play,win,win_rate,pick_rate,role_rate,ban_rate,kda,tier,rank,rank_prev_patch"
        lanes = []
        for role in ROLES:
            pool = sorted((i for i, v in CHAMPS.items() if v[2] == role), key=lambda i: -CHAMPS[i][10]) + [i for i in ALSO if role in ALSO[i]]
            rows = []
            for n, i in enumerate(pool):
                r = seed(role, i)
                play = r.randint(60000, 230000) if CHAMPS[i][2] == role else ALSO[i][role][1]
                rows.append(f'Top({json.dumps(CHAMPS[i][1])},false,{play},{round(play * (.5 + CHAMPS[i][10] * .8))},0.5,{play / 2.2e6:.2f},0.9,0.05,2.3,{1 + n // 2},{n + 1},{r.randint(1, 7)})')
            lanes.append("[" + ",".join(rows) + "]")
        return (f"class LolListLaneMetaChampions: data\nclass Data: positions\nclass Positions: {','.join(LANE.values())}\nclass Top: {cols}\n\n"
                f"LolListLaneMetaChampions(Data(Positions({','.join(lanes)})))")
    if tool == "lol_get_champion_synergies":
        ra, rb = (next(k for k, v in LANE.items() if v == args[x]) for x in ("my_position", "synergy_position"))
        me = next((i for i, v in CHAMPS.items() if slug(v[1]) == args["champion"] and v[2] == ra), None)
        if me is None:
            raise OpggError("sem-dado")
        rows = []
        for i in [i for i, v in CHAMPS.items() if v[2] == rb][:10]:
            r = seed("dupla", min(i, me), max(i, me))
            n = r.randint(200, 6000)
            rows.append(f"Synergie({i},{n},{round(n * (.5 + CHAMPS[me][10] + CHAMPS[i][10] + r.uniform(-.03, .03)))})")
        return f"class LolGetChampionSynergies: data\nclass Data: synergies\nclass Synergie: synergy_champion_id,play,win\n\nLolGetChampionSynergies(Data([{','.join(rows)}]))"
    if tool in ("lol_list_champion_leaderboard", "lol_list_summoner_matches"):
        return fake_players(tool, args)
    if tool == "lol_get_pro_player_riot_id":
        # como no servidor de verdade: a busca é frouxa, o time pode estar velho, e quem não está lá vira outra pessoa de nome parecido
        nick, real, team, account = {("Jaguatirica", "BR"): ("Jaguatirica", "Fulana de Exemplo", "Time Antigo", "Jaguatirica#DEMO"), ("Onça", "KR"): ("Oncinha", "Outra Pessoa", "Progamer", "Onça#0000"),
                                     ("견본", "KR"): ("Onça", "Kim Exemplo (견본)", "Demo Challengers", "Pintada#DEMO"), ("Quati", "EUW"): ("Quatizinho", "Mais Alguém", "Progamer", "Quatizinho#EUW")}.get(
            (args["player_name"], args["region"]), (None,) * 4)
        if not nick:
            raise OpggError("sem-dado")
        name, tag = account.split("#")
        return json.dumps({"data": {"player": {"nickname": nick, "real_name": real, "region": args["region"].lower(), "team": {"id": 1, "name": team, "short_name": None},
                                               "riot_id": {"game_name": name, "tagline": tag, "full": account}, "aliases": [nick, real, name]}}, "suggestions": []})
    if tool == "lol_get_summoner_profile" and any("lp_histories" in f for f in args["desired_output_fields"]):
        return past_seasons()
    if tool == "lol_get_summoner_profile":
        r = seed("elo", args["game_name"])
        tier = r.choice(("MASTER", "GRANDMASTER", "CHALLENGER"))
        return ("class LolGetSummonerProfile: data\nclass Data: summoner\nclass Summoner: league_stats\nclass LeagueStat: game_type,tier_info\nclass TierInfo: tier,division,lp\n\n"
                f'LolGetSummonerProfile(Data(Summoner([LeagueStat("SOLORANKED",TierInfo("{tier}",1,{r.randint(50, 1500)})),LeagueStat("FLEXRANKED",TierInfo(null,null,null))])))')
    aram = args.get("game_mode") == "aram"
    role = next(k for k, v in LANE.items() if v == args["position"])
    if aram:
        role = next((v[2] for v in CHAMPS.values() if slug(v[1]) == args["champion"]), role)
    find = lambda s: next((i for i, v in CHAMPS.items() if slug(v[1]) == s and does(i, role)), None)
    if tool == "lol_get_champion_analysis" and any("positions" in f for f in args["desired_output_fields"]):       # a força em um elo só
        me = find(args["champion"])
        if me is None:
            raise OpggError("sem-dado")
        r = seed("forca", me, args["tier"])
        play, rank = r.randint(9000, 60000), r.randint(1, 40)
        win, name = round(play * (.5 + CHAMPS[me][10] * .8 + r.uniform(-.018, .018))), {"MIDDLE": "MID", "BOTTOM": "ADC", "UTILITY": "SUPPORT"}.get(role, role)
        return ("class LolGetChampionAnalysis: data\nclass Data: summary\nclass Summary: positions\nclass Position: name,stats,roles\nclass Stats: play,win_rate,ban_rate,tier_data\n"
                "class TierData: tier,rank,rank_prev_patch\nclass Role: stats\nclass Stats1: play,win\n\n"
                f'LolGetChampionAnalysis(Data(Summary([Position("{name}",Stats({play},{win / play:.2f},0.04,TierData({min(5, rank // 8)},{rank},{max(1, rank + r.randint(-6, 6))})),'
                f"[Role(Stats1({play * 9 // 10},{win * 9 // 10})),Role(Stats1({play // 20},{win // 20}))])])))")
    if tool == "lol_get_champion_analysis" and any("skill_combos" in f for f in args["desired_output_fields"]):
        names = ("A + W + A", "Q + Flash", "E + Flash", "E + Q + W + A", "R+A+W+Q+E+A+R+A+R", "Full damage dealing combo", "Q + Everfrost")
        rows = ",".join(f'SkillCombo("{n}","https://www.youtube.com/watch?v=demo{i}")' for i, n in enumerate(names))
        return f"class LolGetChampionAnalysis: data\nclass Data: skill_combos\nclass SkillCombo: name,video_url\n\nLolGetChampionAnalysis(Data([{rows}]))"
    if tool == "lol_get_champion_analysis":
        me = find(args["champion"])
        if me is None:
            raise OpggError("sem-dado")
        r, prof, tier = seed("geral", me, args.get("tier")), does(me, role), args.get("tier")
        core = CORES[prof][2 if tier == "master_plus" else 1 if tier in ("iron", "bronze", "silver", "platinum", "diamond") else 0]
        three, n = list(core) + [next(i for i in LATE[prof] if i not in core)], r.randint(4000, 9000)
        P = OTHER[prof][0] if tier == "master_plus" else PAGE[prof]
        win = lambda n, x=.52: round(n * x)
        order = list("QEWQQRQEQEREEWW")
        extra = (f",[{','.join(f'CoreItems([{i}],{n // 3},{win(n // 3)},0.2)' for i in LATE[prof][1:4])}],Summary(AverageStats({n * 20},{seed('aram', me).uniform(.45, .55):.3f},0.05,2,40))" if aram else "")
        return ("class LolGetChampionAnalysis: data\nclass Data: core_items,boots,starter_items,fourth_items,summoner_spells,skill_masteries,runes,skills,last_items,summary\n"
                "class Skills: order,play,win\nclass Summary: average_stats\nclass AverageStats: play,win_rate,pick_rate,tier,rank\n"
                "class CoreItems: ids,play,win,pick_rate\nclass Runes: primary_page_id,primary_rune_ids,secondary_page_id,secondary_rune_ids,play,win,pick_rate\n\n"
                f"LolGetChampionAnalysis(Data(CoreItems({three},{n},{win(n)},0.12),CoreItems([{BOOTS[prof]}],{n * 8},{win(n * 8)},0.58),"
                f"CoreItems([{ {'UTILITY': 3865, 'JUNGLE': 1102}.get(role, 1056 if prof == 'mage' else 1055)},2003,2003],{n},{win(n)},0.9),"
                f"[{','.join(f'CoreItems([{i}],{n // 2},{win(n // 2)},0.2)' for i in LATE[prof][:3])}],CoreItems([4,{ {'TOP': 12, 'JUNGLE': 11, 'MIDDLE': 14, 'BOTTOM': 21, 'UTILITY': 14}[role]}],{n},{win(n)},0.67),"
                f'CoreItems(["Q","E","W"],{n},{win(n)},0.9),Runes({P[0]},{list(P[1:5])},{P[5]},{list(P[6:8])},{n * 7},{win(n * 7)},0.49),Skills({json.dumps(order)},{n},{win(n)}){extra}))')
    me, foe = find(args["my_champion"]), find(args["opponent_champion"])
    if me is None or foe is None:
        raise OpggError("sem-dado")
    r, prof = seed("duelo", me, foe), does(me, role)
    hit = lambda n, x: {"play": n, "win": round(n * x)}
    cores = []
    for k, c in enumerate(CORES[prof] + ([(3157, 3102), (6655, 3102)] if prof == "mage" else [])):
        for j, third in enumerate([i for i in LATE[prof] if i not in c][:2]):
            cores.append({"ids": [*c, third], **hit(round(900 / (k + 1) / (j + 1)) + r.randint(0, 60), .55 + r.uniform(-.05, .05)), "pick_rate": .1})
    base = .5 + CHAMPS[me][10] - CHAMPS[foe][10]
    pages = []
    for k, P in enumerate([PAGE[prof], *OTHER[prof]]):
        n = round(1500 / (k + 1) ** 1.3) + r.randint(0, 90)
        b = {"primary_page_id": P[0], "primary_rune_ids": list(P[1:5]), "secondary_page_id": P[5], "secondary_rune_ids": list(P[6:8]), "stat_mod_ids": [5008, 5008, 5001], **hit(n, base + r.uniform(-.03, .03)), "pick_rate": .5}
        pages.append({"id": P[1], "primary_page_id": P[0], "secondary_page_id": P[5], **hit(round(n * 1.4), base), "builds": [b]})
    late = LATE[prof] + {"mage": [3165], "crit": [3033], "lethal": [6695, 3033], "tank": [3075], "bruiser": [3075]}.get(prof, [])
    start = {"UTILITY": [2003, 2003], "JUNGLE": [1102, 2003]}.get(role, [1056 if prof == "mage" else 1054 if prof == "tank" else 1055, 2003])
    second = {"TOP": 12, "JUNGLE": 11, "MIDDLE": 14, "BOTTOM": 21, "UTILITY": 14}[role]
    order = list("QEWQQRQEQEREEWW")
    duels = []
    for i, v in CHAMPS.items():
        if v[2] == role and i != me:
            n = seed("n", min(i, me), max(i, me)).randint(300, 9000)
            duels.append({"champion_id": i, "champion_name": v[1], "play": n, "win": round(n * (.5 + (CHAMPS[me][10] - v[10]) + seed("w", min(i, me), max(i, me)).uniform(-.03, .03) * (1 if i > me else -1)))})
    slot = lambda ids, n, x: [{"ids": [i], **hit(max(12, round(n / (j + 1))), x + seed("slot", me, foe, i, n).uniform(-.04, .04))} for j, i in enumerate(dict.fromkeys(ids))]
    three = [x for c in CORES[prof] for x in c]
    return json.dumps({"lang": "pt_BR", "position": args["position"], "my_champion": CHAMPS[me][1], "opponent_champion": CHAMPS[foe][1], "data": {
        "core_items": cores[:4], "boots": [{"ids": [b], **hit(900 - 400 * k, .51 + .01 * k), "pick_rate": .6} for k, b in enumerate(dict.fromkeys((BOOTS[prof], 3111, 3047)))][:3], "rune_pages": pages, "runes": [pages[0]["builds"][0]],
        "combination_items": [{"depth": 1, "items": [{"ids": c["ids"][:2], "play": c["play"] * 2, "win": c["win"] * 2} for c in cores]}, {"depth": 2, "items": cores},
                              {"depth": 3, "items": [{"ids": [*c["ids"], next(i for i in late if i not in c["ids"])], "play": c["play"] // 4, "win": round(c["win"] / 3.7)} for c in cores if set(late) - set(c["ids"])]}],
        "single_items": [{"depth": 1, "items": slot(three[::2], 1600, .51)}, {"depth": 2, "items": slot(three[1::2], 1300, .54)}, {"depth": 3, "items": slot(LATE[prof], 800, .57)},
                         {"depth": 4, "items": slot(late, 420, .59)}, {"depth": 5, "items": slot(late[::-1], 160, .61)}, {"depth": 6, "items": slot(late[1:], 40, .6)}],
        "starter_items": [{"ids": start, **hit(1400, .5)}], "summoner_spells": [{"ids": sorted([4, second]), **hit(1300, .51)}, {"ids": [3, 4], **hit(120, .49)}],
        "skill_masteries": [{"ids": ["Q", "E", "W"], **hit(1100, .51), "builds": [{"order": order, **hit(700, .52)}]}],
        "last_items": [{"ids": [i], "play": 400 - 40 * k, "win": 200 - 20 * k, "pick_rate": .3} for k, i in enumerate(late)],
        "skills": [{"order": order, **hit(700, .52)}], "game_lengths": [{"game_length": m, "rate": round(.5 + CHAMPS[me][10] + (CHAMPS[me][3] - CHAMPS[me][5]) * (k - 2) * .007, 4), "average": .5, "rank": 1}
                                                           for k, m in enumerate((0, 25, 30, 35, 40))],
        "recommended_play_style": r.choice(("defensive", "aggressive")), "lane_solo_kill_advantage_champion": CHAMPS[r.choice((me, foe))][1],
        "counters": duels, "lane_advantage_champion": CHAMPS[r.choice((me, foe))][1], "opponent_champion_tip": "Demo tip. The real one comes from OP.GG."}})


NAMES = {"BR": ("Capivara Zen", "Pão de Queijo", "Trovão Azul"), "KR": ("DemoOne", "DemoTwo", "DemoThree"), "EUW": ("Baguette", "Schnitzel", "Paella")}


def fake_players(tool, args):
    """Ranking de quem mais joga do campeão e as últimas partidas de cada um, no formato do OP.GG."""
    r = random.Random(repr(sorted((k, str(v)) for k, v in args.items() if k != "desired_output_fields")))
    if tool == "lol_list_champion_leaderboard":
        champ = next((i for i, v in CHAMPS.items() if slug(v[1]) == args["champion"]), 0)
        rows = ",".join(f'Leaderboard({n + 1},Summoner({json.dumps(x)},"{champ}",[LeagueStat("SOLORANKED",TierInfo("{r.choice(("MASTER", "GRANDMASTER", "DIAMOND"))}",1,{r.randint(20, 900)}))]),MostChampionStat({r.randint(300, 1200)},{r.randint(160, 200)}))'
                        for n, x in enumerate(NAMES.get(args["region"], ())))
        return ("class LolListChampionLeaderboard: leaderboard\nclass Leaderboard: rank,summoner,most_champion_stat\nclass Summoner: game_name,tagline,league_stats\nclass LeagueStat: game_type,tier_info\n"
                f"class TierInfo: tier,division,lp\nclass MostChampionStat: play,win\n\nLolListChampionLeaderboard([{rows}])")
    champ = int(args["tag_line"])
    v = CHAMPS[champ]
    prof, core = v[12], r.choice(CORES[v[12]])
    P, rows = r.choice([PAGE[prof], *OTHER[prof]]), []
    for n in range(20):
        rest = [i for i in LATE[prof] if i not in core]
        path = [*core, *r.sample(rest, min(2, len(rest)))][:r.randint(2, 4)]
        rows.append(f'GameHistory("2026-12-{20 - n // 2:02d}T12:00:00+09:00","SOLORANKED",[Participant({champ if r.random() < .7 else 103},"{ {"MIDDLE": "MID", "BOTTOM": "ADC", "UTILITY": "SUPPORT"}.get(v[2], v[2])}",'
                    f'{[*path, BOOTS[prof]]},Rune({P[0]},{P[1]},{P[5]}),[4,{11 if v[2] == "JUNGLE" else 14}],Stats({r.randint(2, 12)},{r.randint(1, 8)},{r.randint(2, 14)},"{r.choice(("WIN", "WIN", "LOSE"))}"))])')
    return ("class LolListSummonerMatches: data\nclass Data: game_history\nclass GameHistory: created_at,game_type,participants\nclass Participant: champion_id,position,items,rune,spells,stats\n"
            f"class Rune: primary_page_id,primary_rune_id,secondary_page_id\nclass Stats: kill,death,assist,result\n\nLolListSummonerMatches(Data([{','.join(rows)}]))")


# cartas de verdade do ARAM: Desordem, com números inventados: {cor: [(número, nome)]}
CARDS = {"prismatic": [(1134, "Saque sua Espada"), (1335, "Laceração Dourada"), (1389, "Mão do Barão"), (1361, "Queda de Icathia"), (1225, "Ataque Duplo"), (1325, "Canhão de Vidro"), (1194, "Magia Feérica"), (2107, "Possuído"), (1004, "Voltando ao Básico"),
                       (1048, "Manopla Adornada"), (1030, "Eureca"), (1195, "Mata-Gigantes"), (3079, "Dança da Morte"), (1323, "Crueldade"), (1018, "Coragem do Colosso"), (1062, "Omnialma")],
         "gold": [(1301, "Intervenção Divina"), (2119, "Superextensão"), (2102, "Panela de Pressão"), (1077, "Sifão da Alma"), (1038, "Do Início ao Fim"), (1353, "Motor de Tanque"), (1152, "Endureça seu Coração"), (1150, "Pão com Geleia"),
                  (1151, "Pão com Queijo"), (1328, "Ritmo Crítico"), (1047, "Crítico e Crucial"), (1373, "Engenho do Encolhimento"), (2100, "Busca por Aceleração"), (1036, "Incendiário")],
         "silver": [(1028, "Erosão"), (1060, "Alma do Oceano"), (1046, "Alma Infernal"), (1057, "Alma da Montanha"), (1187, "Explosão de Luz"), (1105, "Guarda Territorial"), (1315, "Seguro e Veloz"), (1205, "ADAPte-se"), (1073, "Corrida das Sombras"),
                    (2157, "Aprimorar Dança da Morte"), (1007, "Força Bruta"), (1181, "Porradeiro"), (1026, "Não Pisque"), (1080, "Aguenta ou Vaza"), (1022, "Especialista"), (1044, "Geladinho"), (1087, "Tufão")]}


def fake_cards(url, timeout=0):
    """A tabela das cartas, no formato de quem publica."""
    if url.endswith("latest.json"):
        return {"seq": 1, "patch": "16.24", "path": "demo", "snapshot_at": "2026-12-23", "matches": 64_000_000}
    if url.endswith("/heroes.json"):
        return {str(c): {"win_rate": .5, "games": 1_000_000} for c in CHAMPS}
    if url.endswith("/augments.json"):
        return {str(i): {"rarity": k} for k, l in CARDS.items() for i, _ in l}
    if url.endswith("/hero_augments.json"):
        out = {}
        for c in CHAMPS:
            for i in (i for l in CARDS.values() for i, _ in l):
                r = random.Random(f"carta-{c}-{i}")
                rate, n = r.gauss(.5, .025), r.choice((8_000, 20_000, 40_000, 90_000))
                out.setdefault(str(c), {})[str(i)] = {"games": n, "wins": round(n * rate)}
        return out
    if url.endswith("/hero_item_holdings.json"):                                          # o que cada campeão carrega no fim: mais o que é da classe dele
        out = {}
        for c, v in CHAMPS.items():
            r, own = random.Random(f"mochila-{c}"), {*(x for l in CORES[v[12]] for x in l), *LATE[v[12]], BOOTS[v[12]]}
            out[str(c)] = {str(i): {"games": round(r.uniform(.15, .5) * 900_000) if i in own else round(r.uniform(.0005, .02) * 900_000), "wins": 0} for i in (*(i for i, x in ITEMS.items() if x[1] >= 2000), *set(BOOTS.values()))}
        return out
    if url.endswith("/equipment_heroes.json"):
        return {str(c): {"games": 900_000, "win_rate": .5} for c in CHAMPS}
    if url.endswith("/core_builds.json"):
        return {str(c): [{"games": 9_000 - 3_000 * n, "wins": 4_500 - 1_500 * n, "items": [str(i) for i in core]} for n, core in enumerate(CORES[v[12]])] for c, v in CHAMPS.items()}
    kind = {"prismatic": "kPrismatic", "gold": "kGold", "silver": "kSilver"}
    names = [{"id": i, "nameTRA": n, "rarity": kind[k], "augmentSmallIconPath": ""} for k, l in CARDS.items() for i, n in l]
    twin = {x["id"]: x for x in names}                                                      # as da Arena têm outro número, e quase todas o mesmo nome
    return names + [dict(twin[t], id=int(i)) for i, (_, t, _, _) in json.loads(SHEET.read_text("utf-8"))["cards"].items() if t in twin and int(i) < 1000]


def fake_wiki(champ, role):
    """Linhas de partida oficial no formato da Leaguepedia. Jogadores e times inventados."""
    v = CHAMPS.get(champ)
    if not v or v[2] != role:
        return []
    r, prof, st = random.Random(champ), v[12], {i: line.split("|")[1] for line in TRAITS.replace("\n", ";").split(";") for i in [int(line.split("|")[0])]}
    back, out = {i: n for n, i in EN_RUNES.items()}, []
    foes = [c for c, x in CHAMPS.items() if x[2] == role and c != champ]
    quati = "Quati", "Exemplo Esports", "LoL EMEA Championship", "Beltrano Modelo", "", "EMEA", "'''EUW:''' Quati#DEMO<br>'''KR:''' semetiqueta"
    for n, (who, team, league, name, native, home, accounts) in enumerate((
            ("Jaguatirica", "Leões do Demo", "Circuit Brazilian League of Legends", "Fulana&nbsp;de Exemplo", "", "Brazil", ""), ("Onça", "Demo Challengers", "LoL Champions Korea", "Kim Exemplo", "견본", "Korea", ""),
            quati, ("Lontra", "Time Fictício", "World Championship", "Ninguém Conhece", "", "Brazil", ""), quati)):
        P = next(p for p in r.sample([PAGE[prof], *OTHER[prof]], len(OTHER[prof]) + 1) + [PAGE[prof]] if all(x in back for x in (*p[1:5], *p[6:8])))
        core = r.choice(CORES[prof])
        rest = [i for i in LATE[prof] if i not in core]
        items = [*core, *r.sample(rest, min(3, len(rest))), BOOTS[prof]]
        row = [next(CHAMPS[c][1] for c in CHAMPS if CHAMPS[c][2] == x) for x in ROLES]
        mine, foe = list(row), list(row)
        mine[ROLES.index(role)], foe[ROLES.index(role)] = v[1], CHAMPS[r.choice(foes)][1]
        out.append({"Link": who, "Team": team, "Versus": "Adversário Demo", "Side": "1", "Win": r.choice(("Yes", "No")), "Date": f"2026-12-{18 - 3 * n:02d} 18:00:00", "Items": ";".join(st[i] for i in items if i in st),
                    "Runes": ",".join([*(back[x] for x in (*P[1:5], *P[6:8])), "Adaptive Force", "Adaptive Force", "Health Scaling"]), "Kills": str(r.randint(1, 9)), "Deaths": str(r.randint(0, 6)),
                    "Assists": str(r.randint(2, 12)), "Spells": "Flash,Smite" if role == "JUNGLE" else "Flash,Teleport", "Patch": "26.24", "Blue": ",".join(mine), "Red": ",".join(foe), "League": league,
                    "Name": name.replace("&nbsp;", " "), "Native": native, "Residency": home, "Accounts": accounts})
    return out


OFFLINE = False


def fake_icon(kind, key, url):
    """O ícone de verdade, se der para baixar. Senão, um quadrado colorido que muda conforme o que ele representa."""
    from .pix import encode
    global OFFLINE
    try:
        if OFFLINE:
            raise OSError
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nome-banido"}), timeout=4) as r:
            return r.read()
    except OSError:
        OFFLINE = True                                  # sem internet: não tenta de novo a cada ícone
        a, b, c = hashlib.md5(f"{kind}{key}".encode()).digest()[:3]
        return encode(48, 48, bytes(v for y in range(48) for x in range(48) for k in [.45 + .55 * ((x + y) // 12 % 2)] for v in (int(a * k), int(b * k), int(c * k), 255)))


WAIT = 0                                                # quanto a IA de mentira demora, em segundos: o app em modo demo aumenta, os testes não


def fake_ai(cfg, system, text, tokens=0, data=False, wait=None):
    """Resposta de IA de mentira: escolhe da própria lista que recebeu, no formato pedido."""
    time.sleep(WAIT)
    if not data:
        return "Texto inventado do modo demo. Com uma chave sua, quem comenta a partida aqui é a IA de verdade.", "demo"
    if "CANDIDATOS" in text:                             # a pergunta sobre o campeão
        ids = [int(i) for i in re.findall(r"^- (\d+) ", text.split("CANDIDATOS")[1], re.M)]
        return json.dumps({"escolhas": [{"id": i, "porque": "motivo inventado do modo demo"} for i in ids[:2]], "evite": {"id": ids[-1], "porque": "motivo inventado do modo demo"} if len(ids) > 3 else None,
                           "plano": "Texto inventado do modo demo. Com uma chave sua, quem lê a mesa aqui é a IA de verdade."}), "demo"
    paths = [json.loads(m) for m in re.findall(r"^- (\[\d+, \d+, \d+\]):", text, re.M)]
    items = [int(i) for i in re.findall(r"^- (\d+) ", text.split("Itens permitidos")[1].split("Botas:")[0], re.M)]
    path = random.Random(text).choice(paths[:4])
    rest = [i for i in items if i not in path][:3]
    return json.dumps({"pagina": min(1, len(re.findall(r"^\d+: ", text, re.M)) - 1), "runa_motivo": "motivo inventado do modo demo", "caminho": path, "depois": rest, "motivos": {str(i): "motivo inventado do modo demo" for i in path + rest},
                       "reservas": [{"id": i, "quando": "situação inventada do modo demo"} for i in items if i not in path + rest][:2],
                       "plano": {"rota": "Texto inventado do modo demo.", "meio": "Com uma chave sua, quem escreve aqui é a IA de verdade.", "luta": "Ela cita os inimigos desta partida pelo nome."},
                       "cuidado": "aviso inventado do modo demo."}), "demo"
