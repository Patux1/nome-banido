"""Dados de verdade, encurtados: itens do Data Dragon 16.24.1 e confrontos do OP.GG copiados em 22/12/2026.

Servem pra testar a escolha de build com os números que o app encontra na vida real, sem internet.
"""
from contextlib import nullcontext
import re

from fita.opgg import Opgg

LETTER = {"H": "Health", "A": "Armor", "M": "SpellBlock", "R": "MagicResist", "D": "Damage", "P": "SpellDamage", "S": "AttackSpeed", "C": "CriticalStrike", "L": "ArmorPenetration",
          "G": "MagicPenetration", "V": "LifeSteal", "v": "SpellVamp", "K": "AbilityHaste", "k": "CooldownReduction", "N": "Mana", "n": "ManaRegen", "h": "HealthRegen",
          "m": "NonbootsMovement", "O": "OnHit", "a": "Active", "s": "Slow", "u": "Aura", "t": "Tenacity", "B": "Boots", "w": "Vision", "g": "GoldPer"}
# id, nome, ouro e etiquetas
ITEMS = """2065Hino Bélico de Shurelya|2200PnakmK;2501Armadura Sangrenta do Suserano|3300HD;2502Desespero Eterno|2800HAkK;2503Tocha de Chamas Negras|2800PNkK;2504Rookern Lamúrico|2900HMh;2510Aurora e Crepúsculo|3100HSPOK;2512Dardos de Caça-Demônios|2650CSmK;2517Fome Eterna|3100DVvtK;2520Quebra-Bastião|3000DLK;2522Concretizador|2800PNK;2523Hexótica C44|2800DC;2524Bandocanos|2300HMASmK;2525Couraça Protoplasmática|2600HmtK;2526Tiara Sussurrante|2250HNn;3003Cajado do Arcanjo|2900PNK;3004Manamune|2900DNkOK;3006Grevas do Berserker|1100SB;3008Grevas Vorazes|1100VvB;3009Botas da Rapidez|1000B;3020Sapatos do Feiticeiro|1100BG;3026Anjo Guardião|3200AD;3031Gume do Infinito|3500CD;3032Flechatroz de Yun Tal|3000DCS;3033Lembrete Mortal|3000DCL;3036Lembranças do Lorde Dominik|3300DCL;3046Dançarina Fantasma|2650CSm;3047Botas Galvanizadas de Aço|1200AB;3050Convergência de Zeke|2200HMAK;3053Sinal de Sterak|3200HDt;3065Semblante Espiritual|2700HMhkK;3068Égide de Fogo Solar|2800HAuK;3071Cutelo Negro|3000HDkOmLK;3072Sedenta por Sangue|3400DV;3073Hexoplaca Experimental|3000HDSkmK;3074Hidra Raivosa|3300DVkOK;3075Armadura de Espinhos|2450HA;3078Força da Trindade|3333HDSkOmK;3083Armadura de Warmog|3100Hh;3084Coração de Aço|3000Hh;3085Furacão de Runaan|2650CSOm;3087Faca de Statikk|3000DSPOm;3089Capuz da Morte de Rabadon|3500P;3091Limite da Razão|2800MSOt;3094Canhão Fumegante|2650CSm;3095Chuva de Canivete|3200DCSm;3100Perdição de Lich|2900POmK;3102Véu da Banshee|3000MP;3107Redenção|2300PnkK;3109Juramento do Cavaleiro|2300HhAuakK;3110Coração Congelado|2500ANukK;3111Passos de Mercúrio|1250BMt;3115Dente de Na'Shor|2900SPOK;3116Cetro de Cristal de Rylai|2600HPs;3118Malevolência|2700PNK;3119Aproximação Invernal|2400HNK;3124Lâmina da Fúria de Guinsoo|3000DSPO;3135Cajado do Vazio|3000GP;3137Criptoflora|3000PGK;3139Cimitarra Mercurial|3200MDVamt;3142Lâmina Fantasma de Youmuu|2800DamL;3143Presságio de Randuin|2700HAas;3146Pistola Laminar Hextec|3000DVPav;3152Explocinturão Hextec|2650HPakmK;3153Espada do Rei Destruído|3200DSVsO;3156Mandíbula de Malmortius|3100MDVvK;3157Ampulheta de Zhonya|3250APa;3158Botas Ionianas da Lucidez|900Bk;3161Lança de Shojin|3100HDK;3165Morellonomicon|2850HPkK;3179Glaive Sombria|2800DwkLK;3181Quebracascos|3000HDm;3190Medalhão dos Solari de Ferro|2200HMAuaRK;3222Bênção de Mikael|2300HnaktK;3302Terminus|3000DSOGL;3504Turíbulo Ardente|2200SPnm;3508Colhedor de Essência|3050DCnkOK;3742Couraça do Defunto|2900HAsm;3748Hidra Titânica|3300HhDO;3814Limiar da Noite|3000HDL;4005Mandato Imperial|2400PnkK;4401Força da Natureza|2800HMm;4628Foco do Horizonte|2700PK;4629Ímpeto Cósmico|3000HPmK;4633Criafendas|3100HPkv;4645Chama Sombria|3200PG;4646Ápice da Tempestade|2800PgmG;6333Dança da Morte|3300ADK;6609Serrespada Quimiopunk|3000HDkK;6610Céu Dividido|3100HDkK;6616Cajado Aquafluxo|2250PnkK;6617Regenerador de Pedra Lunar|2200HPnkK;6620Ecos de Helia|2200HPnkK;6621Auronúcleo|2500Pn;6631Quebrapassos|3300HDSs;6653Tormento de Liandry|3000HP;6655Eco de Luden|2750PNkK;6657Bastão das Eras|2600HhPNn;6662Manopla dos Glacinatas|2900HAksOK;6664Resplendor Vazio|2800HMhuRK;6665Jak'Sho, o Inconstante|3200HMAR;6672Mata-Cráquens|3000DSOm;6673Arco-escudo Imortal|3000DC;6675Adaga Oscilante Navori|2650CSm;6676A Coletora|3000DCL;6692Eclipse|2900DkK;6694Rancor de Serylda|3000DkLK;6695Presa da Serpente|2500DL;6696Arco do Axioma|2750DLK;6697Húbris|2800DakLK;6698Hidra Profana|2850DakLK;6699Cicloespada Voltaica|3000DakLK;8010Maldição Sanguinária|2900HPkG;8020Máscara Abissal|2650HMkRK"""
# id | atributos | efeitos | grupo | peças que limitam a família
TRAITS = """2065|ap50 ah15;2501|ad40 hp550;2502|hp400 ar50 ah15;2503|ap80 mana600 ah20;2504|hp400 mr80;2510|hp300 ap60 ah20 as20||Spellblade|3057;2512|as45 crit25;2517|ad65 vamp5 ten20;2520|ad55 let18 ah15;2522|ap90 mana300 ah10
2523|ad55 crit25;2524|hp200 ah15 ar20 mr20;2525|hp600 ah20|segura|Lifeline;2526|hp200 hsp8 mana300||Manaflow|3070;3003|ap70 mana600 ah25||Manaflow|3070;3004|ad35 mana500 ah15||Manaflow|3070;3006|as30;3008|vamp4;3009|;3020|mpen12
3026|ad55 ar45|renasce;3031|ad75 crit25;3032|ad50 as45 crit25;3033|ad35 arpen30 crit25|cura||3035;3036|ad35 arpen35 crit25|vida||3035;3046|as65 crit25;3047|ar25|ataque;3050|hp300 ar25 mr25 ah10;3053|hp400 ten20|segura|Lifeline;3065|hp400 mr50 ah10
3068|hp350 ar50 ah10||Immolate|6660;3071|ad45 hp400 ah20|rasga;3072|ad80 vamp15;3073|ad40 as20 hp450;3074|ad65 ah15 vamp12||Cleave|3077;3075|hp150 ar75|cura;3078|ad36 as30 hp333 ah15||Spellblade|3057;3083|hp1000;3084|hp900;3085|as40 crit25
3087|ad45 ap45 as30;3089|ap130;3091|as50 mr45 ten20;3094|as35 crit25;3095|ad50 as25 crit25;3100|ap100 ah10||Spellblade|3057;3102|ap105 mr40|anula|Annul;3107|ap30 ah15 hsp10;3109|hp200 ar40 ah10;3110|ar75 mana400 ah20|freia;3111|mr20 ten30
3115|ap80 as50 ah15;3116|ap65 hp400;3118|ap90 mana600 ah15|rasga;3119|hp550 mana500 ah15||Manaflow|3070;3124|ad30 ap30 as25;3135|ap95 mpenp40|||4630;3137|ap75 mpenp30 ah20|||4630;3139|ad50 mr35 vamp10|limpa||3140;3142|ad55 let18;3143|hp350 ar75|crit
3146|ap80 ad40 vamp10;3152|ap60 hp350 ah10;3153|ad40 as25 vamp10|vida;3156|ad60 ah15 mr40|segura|Lifeline;3157|ap105 ar50|estase;3158|ah10;3161|ad45 hp450;3165|ap75 hp350 ah15|cura;3179|ad60 let18 ah15;3181|ad40 hp500;3190|hp200 ar30 mr30 ah10
3222|hp250 hsp12 ah15;3302|ad30 as35;3504|ap45 hsp10;3508|ad50 ah20 crit25||Spellblade|3057;3742|hp350 ar55;3748|ad40 hp600||Cleave|3077;3814|ad50 let15 hp250|anula|Annul;4005|ap60 ah15;4401|hp400 mr55;4628|ap75 ah25;4629|ap70 hp350 ah25
4633|ap70 hp350 ah15;4645|ap110 mpen15;4646|ap90 mpen15;6333|ad60 ar50 ah15;6609|ad45 hp450 ah15|cura;6610|ad40 hp400 ah10;6616|ap35 hsp10 ah10;6617|ap25 hp200 ah20;6620|ap35 hp200 ah20;6621|ap45 hsp16;6631|ad40 as25 hp450||Cleave|3077
6653|ap60 hp300|vida;6655|ap100 mana600 ah10;6657|ap45 hp350 mana500;6662|hp300 ar50 ah20||Spellblade|3057;6664|hp400 mr40 ah10||Immolate|6660;6665|hp350 ar45 mr45;6672|ad45 as40;6673|ad55 crit25|segura|Lifeline;6675|as40 crit25;6676|ad50 let10 crit25
6692|ad60 ah15;6694|ad45 arpen35 ah15|||3035;6695|ad55 let15|escudo;6696|ad55 let18 ah20;6697|ad55 let18 ah10;6698|ad55 let18 ah10||Cleave|3077;6699|ad55 let10 ah10|vida;8010|ap65 hp400 ah15|rasga;8020|hp350 mr45 ah15|rasga"""
# cópias de outros modos que o Data Dragon marca como do Rift: id, nome, ouro
FAKES = {323075: ("Armadura de Espinhos", 2450), 326617: ("Regenerador de Pedra Lunar", 2200), 663193: ("Placa Gargolítica", 3200), 663060: ("Espada do Divino", 3000), 663039: ("Acerto de Contas de Atma", 3000),
         667666: ("A Coletora", 3000)}
# transformações: o que o OP.GG lista -> o que se compra
TURNS = {3040: 3003, 3042: 3004, 3121: 3119, 2530: 2526}
EN = {"Zhonya's Hourglass": 3157, "Guinsoo's Rageblade": 3124, "Nashor's Tooth": 3115, "Kraken Slayer": 6672, "Shadowflame": 4645, "Trinity Force": 3078, "Spear of Shojin": 3161, "Death's Dance": 6333,
      "Terminus": 3302, "Mercury's Treads": 3111, "Blade of The Ruined King": 3153}


def items():
    """Os itens no formato que o app guarda."""
    out, en = {}, {i: n for n, i in EN.items()}
    for x in ITEMS.split(";"):
        i, name, gold, tags = re.fullmatch(r"(\d{4})(.+)\|(\d+)([A-Za-z]*)", x).groups()
        out[i] = {"name": name, "gold": {"total": int(gold), "purchasable": True}, "tags": [LETTER[t] for t in tags], "maps": {"11": True, "12": True}, "en": en.get(int(i), "")}
    for x in TRAITS.replace("\n", ";").split(";"):
        i, st, does, one, parts = (x.split("|") + [""] * 4)[:5]
        out[i].update(st={re.match("[a-z]+", s).group(): float(re.search(r"\d+", s).group()) for s in st.split()}, does=does.split(), one=one.split(), **({"from": parts.split()} if parts else {}))
    for i, (n, g) in FAKES.items():
        out[str(i)] = {"name": n, "gold": {"total": g, "purchasable": True}, "tags": ["Health", "Damage"], "maps": {"11": True}}
    for i, base in TURNS.items():
        out[str(i)] = dict(out[str(base)], name=f"Forma final de {out[str(base)]['name']}", gold={"total": out[str(base)]["gold"]["total"], "purchasable": False}, specialRecipe=base)
    for i, n in ((1086, "Arco de Doran"), (1055, "Lâmina de Doran"), (1056, "Anel de Doran"), (1101, "Filhote de Escoriante"), (2003, "Poção de Vida"), (2055, "Sentinela de Controle"), (3041, "Rouba-Almas de Mejai")):
        out[str(i)] = {"name": n, "gold": {"total": 1500 if i == 3041 else 450, "purchasable": True}, "tags": ["SpellDamage"] if i == 3041 else [], "maps": {"11": True}}
    return out


# cada campeão: (rota, os quatro rivais mais comuns somados, o confronto direto). Linhas: P árvores, R páginas, C três itens, D quatro ou mais, S1-S6 item por posição, B botas, L fim, T começo, F feitiços, K habilidades
SHYVANA = ("""P 8000+8300=5158/2686 8000+8400=1151/626 8000+8100=263/140
R 8000:8005,9111,9105,8299+8300:8304,8347|5005,5008,5001=2348/1202 8000:8010,9111,9104,8299+8300:8304,8347|5005,5008,5001=738/377 8000:8005,9111,9105,8299+8400:8242,8429|5005,5008,5001=723/379 8000:8005,9111,9105,8299+8300:8304,8410|5005,5008,5001=298/169 8000:8005,9111,9105,8017+8300:8304,8410|5005,5008,5001=286/150 8000:8005,9111,9105,8017+8300:8304,8316|5005,5008,5001=59/29 8000:8005,9111,9105,8299+8100:8106,8126|5005,5008,5001=57/32 8000:8010,9111,9105,8299+8300:8304,8347|5005,5008,5001=39/20
C 3078,3161,6333=3312/1922 6672,2510,6333=996/548 3078,3161,6665=301/175 3078,3161,3053=240/153 3078,6333,3161=190/114 6672,2510,3161=178/108 6672,2510,6665=174/102 3073,3161,6333=143/83 3078,6333,6665=92/44 6672,3161,6333=85/58 3078,3073,3161=28/11 3078,3073,6333=20/11
D 3078,3161,6333,6665=705/441 3078,3161,6333,3053=283/175 3078,3161,6333,3143=247/131 6672,2510,6333,6665=238/140 3078,3161,6333,6665,3053=80/52 6672,2510,6333,3143=75/38 6672,2510,6333,3161=59/28 6672,2510,6333,3053=57/36
S1 3078=7477/3944 6672=3111/1582 3073=511/270 2510=490/253 3161=157/84 3153=51/24
S2 3161=6216/3351 2510=2164/1139 6333=846/437 3073=495/256 3078=337/169 4633=204/113
S3 6333=5036/2904 6665=715/401 3161=631/364 3053=468/293 4633=208/120 3143=172/78 3073=134/82 6653=80/50 2510=43/27 3075=42/20 2501=32/26 3156=15/8
S4 6665=1296/788 3053=543/341 3143=492/268 6333=415/268 3161=166/94 3075=122/62 4633=82/59 3073=68/43 3026=62/37 2504=29/21 3157=17/11 3065=13/7
S5 6665=235/163 3053=220/145 3143=176/103 3075=91/56 3026=60/42 6333=53/32 3161=44/23 3073=32/23 4633=22/17 2504=21/10 2517=21/15 3041=6/6
S6 3143=12/3 3026=6/3 3073=5/3 4633=5/3 3053=4/2 6665=4/2 3742=3/3 4401=3/3
B 3047=3072/1612 3111=1673/898 3008=461/263 3009=62/39 3020=13/6
L 3078=616/326 3161=569/314 6333=519/282 6672=288/153 2510=232/124 6665=171/98 3073=108/58 3053=88/46 3143=81/41 4633=41/28 3153=18/10 3075=17/10
T 1101=28/13 1101,2003=15/10
F 4,11=118/60 6,11=5/3
K Q,W,E=102/66 Q,E,W=6/6""", """P 8000+8300=1129/496 8000+8400=278/102 8000+8100=44/15
R 8000:8005,9111,9105,8299+8300:8304,8347|5005,5008,5001=536/257 8000:8010,9111,9104,8299+8300:8304,8347|5005,5008,5001=215/99 8000:8005,9111,9105,8299+8400:8242,8429|5005,5008,5001=182/67 8000:8005,9111,9105,8017+8300:8304,8410|5005,5008,5001=48/18 8000:8005,9111,9105,8299+8300:8304,8410|5005,5008,5001=45/20 8000:8005,9111,9105,8017+8300:8304,8316|5005,5008,5001=20/8
C 3078,3161,6333=543/288 6672,2510,6333=155/89 3078,3161,6665=110/61 6672,2510,6665=56/33 6672,2510,3161=55/32 3078,3161,3053=52/27 3078,3161,3156=28/12 3073,3161,6333=26/14 3078,6333,3161=23/12 3078,6333,6665=17/7
D 3078,3161,6333,6665=147/83 3078,3161,6333,3053=38/21 6672,2510,6333,6665=32/21 3078,3161,6665,6333=26/17 3078,3161,6333,3143=22/12 3078,3161,6333,6665,3053=15/10 6672,2510,3161,6333=11/9 6672,2510,6665,6333=11/6
S1 3078=1659/702 6672=630/293 2510=147/57 3073=94/42 3161=26/8
S2 3161=1363/628 2510=433/212 6333=122/58 3073=75/34 3078=72/29 4633=53/22
S3 6333=818/436 6665=230/124 3161=146/90 3053=85/47 3156=53/22 3073=39/20 4633=32/15 4401=24/16 2504=19/11 6653=17/12
S4 6665=272/158 6333=107/71 3053=86/51 3143=48/21 3161=32/16 3075=26/15 2504=19/9 3073=18/11 4633=15/10 3065=11/6
S5 6665=42/30 3053=40/28 3143=28/16 3075=14/9 6333=12/11 2504=10/7 3026=10/5 4401=6/5 4633=6/5
B 3111=749/349 3047=303/121 3008=89/38 3009=10/5 3020=5/0
L 3078=168/56 3161=150/55 6333=96/43 6672=64/27 2510=57/23 6665=46/24 3073=13/4 3053=10/6
T 1101=8/3 1101,2003=5/1
F 4,11=33/10
K Q,W,E=17/8 Q,E,W=4/2""")
AHRI = ("""P 8100+8200=16292/8379 8200+8100=1887/968 8100+8400=1343/721 8100+8300=1159/595 8100+8000=271/147
R 8100:8112,8139,8140,8106+8200:8210,8226|5005,5008,5001=10455/5317 8200:8992,8226,8210,8237+8100:8106,8139|5005,5008,5001=1526/781 8100:8112,8139,8140,8106+8200:8226,8237|5005,5008,5011=1182/617 8100:8112,8139,8140,8106+8300:8345,8347|5005,5008,5001=871/442 8100:8112,8139,8140,8106+8200:8226,8237|5005,5008,5001=811/439 8100:8112,8139,8140,8106+8200:8210,8226|5005,5008,5011=751/402 8100:8112,8139,8137,8106+8200:8226,8237|5005,5008,5011=503/268 8100:8112,8139,8140,8106+8400:8451,8473|5005,5008,5001=332/168
C 3118,4645,3157=3322/1821 3118,3100,3157=1835/1048 3118,4645,3089=1690/931 3118,3100,3089=1153/667 2503,3100,3157=1058/586 3118,3100,4645=1054/607 2503,3100,3089=886/547 2503,3100,4645=585/328 6655,4645,3157=323/180 3118,4645,3041=246/198 2503,4645,3157=245/132 3118,3100,3041=102/80
D 3118,4645,3157,3089=638/345 3118,4645,3089,3157=327/180 3118,3100,3157,3089=307/169 2503,3100,3157,3089=185/107 3118,3100,4645,3157=173/112 3118,3100,3089,3157=173/86 3118,4645,3041,3157=139/104 3118,3100,3157,4645=108/59
S1 3118=23916/12352 2503=10499/5521 6655=3365/1603 3100=81/36 6657=74/42 4645=34/15
S2 4645=13337/6847 3100=12395/6783 4646=1790/935 4629=1755/928 3157=1228/598 3041=878/738
S3 3157=8276/4614 3089=4934/2867 4645=3339/1934 3041=1425/1183 3100=945/597 3137=615/333 4646=482/281 3135=476/230 4629=350/203 3102=284/157 3165=106/54 3118=89/44
S4 3089=2720/1590 3157=2151/1316 3041=760/614 3135=715/389 4645=678/413 3137=413/238 3102=346/192 3100=198/116 3165=169/95 4646=113/66
S5 3089=468/310 3157=323/207 3135=311/183 3102=214/109 3041=207/144 4645=126/69 3137=120/84 3165=99/59 4646=53/35 4629=24/12 3100=18/11
S6 3135=9/7 4629=8/7 4645=7/5 3102=5/1 3089=3/3 3100=3/2 3157=3/2
B 3020=15790/8201 3158=8598/4525 3111=2588/1301 3047=366/201 3009=62/29
L 3118=13347/6813 4645=9445/4983 3100=7627/4229 3157=6609/3665 2503=6503/3412 3089=4483/2639 6655=1890/904 3041=1853/1496 4646=1329/726 4629=1282/699 3135=834/437
T 1056,2003,2003=19221/9828 1056,2003=78/41
F 4,14=14984/7744 4,12=4090/2010
K Q,W,E=12446/7357 Q,E,W=938/553""", """P 8100+8200=3784/1921 8100+8400=427/218 8200+8100=365/179 8100+8300=302/140 8100+8000=69/33
R 8100:8112,8139,8140,8106+8200:8210,8226|5005,5008,5001=2372/1186 8200:8992,8226,8210,8237+8100:8106,8139|5005,5008,5001=304/151 8100:8112,8139,8140,8106+8200:8226,8237|5005,5008,5011=296/142 8100:8112,8139,8140,8106+8300:8345,8347|5005,5008,5001=223/100 8100:8112,8139,8140,8106+8200:8226,8237|5005,5008,5001=218/115 8100:8112,8139,8140,8106+8200:8210,8226|5005,5008,5011=152/76 8100:8112,8139,8140,8106+8400:8451,8473|5005,5008,5001=147/75 8100:8112,8139,8137,8106+8200:8226,8237|5005,5008,5011=127/66
C 3118,4645,3157=715/380 3118,3100,3157=608/354 3118,3157,4645=459/241 2503,3100,3157=299/160 3118,3157,3089=172/86 3118,4645,3089=165/90 3118,3157,3100=164/88 3118,3100,3089=150/83 3118,3100,4645=143/82 6655,3157,4645=110/55
D 3118,4645,3157,3089=149/82 3118,3100,3157,3089=114/66 3118,3157,4645,3089=84/48 2503,3100,3157,3089=70/35 3118,3100,3157,4645=48/24 3118,4645,3089,3157=38/17 3118,3100,4645,3157=31/20
S1 3118=5630/2852 2503=2036/1044 6655=879/435 3157=147/63 6657=34/22 3100=24/11
S2 3157=2255/1121 3100=2237/1251 4645=2028/1030 4646=375/199 4629=368/190 3118=158/73
S3 3157=2224/1236 4645=1060/592 3089=802/454 3100=390/215 3041=209/179 4646=105/63 4629=89/53 3137=80/53 3118=72/39 3135=65/28
S4 3089=754/440 3157=367/226 4645=227/123 3135=160/83 3041=154/122 3137=115/61 3100=61/40 3102=49/22 4629=41/22 4646=31/14
S5 3089=142/83 3135=84/45 4645=57/31 3157=52/32 3041=47/36 3137=37/25 3102=34/18 3100=22/12 2503=10/6 4646=10/6
B 3020=4581/2336 3158=2625/1314 3047=892/470 3111=61/30 3009=19/10
L 3118=5746/2916 3157=4933/2621 4645=3289/1738 3100=2674/1495 2503=2065/1041 3089=1719/996 6655=897/449 4646=517/283 4629=496/261 3135=308/158 3137=238/138
T 1056,2003,2003=8347/4203 1056,2003=30/14
F 4,14=6349/3251 4,12=1684/796
K Q,W,E=5645/3253 Q,E,W=411/240""")
JINX = ("""P 8000+8300=23790/12343 8000+8200=15468/7916 8000+8100=335/162 8000+8400=235/121
R 8000:8008,8009,9103,8017+8300:8313,8321|5005,5008,5011=14020/7258 8000:8008,8009,9103,8014+8200:8233,8236|5005,5008,5001=10812/5537 8000:8008,8009,9103,8017+8300:8321,8347|5005,5008,5011=4112/2146 8000:8008,8009,9103,8017+8200:8233,8236|5005,5008,5011=1005/531 8000:8008,8009,9103,8017+8200:8233,8236|5005,5008,5001=643/329 8000:8021,8009,9103,8014+8200:8233,8236|5005,5008,5001=414/187
C 2523,3085,3031=19563/11455 2523,3085,3036=6752/3607 3032,3085,3031=3136/1916 6672,3085,3031=2326/1307 2523,3031,3085=1965/1206 2523,3046,3031=1918/1201 3032,3031,3085=1713/1057 6672,3085,3036=1415/719 3032,3085,3036=865/462 3032,3031,3036=841/492 6672,3046,3031=234/137 2523,3085,3033=232/113
D 2523,3085,3031,3036=7764/4889 2523,3085,3036,3031=3312/1950 2523,3085,3031,3033=2061/1187 2523,3085,3031,3036,3026=1528/974 3032,3085,3031,3036=1198/754 2523,3085,3031,3036,3072=979/574 6672,3085,3031,3036=777/480 2523,3031,3085,3036=750/492
S1 2523=45340/23630 3032=12149/6577 6672=10118/5095 6676=661/342 3095=314/176 3031=186/104
S2 3085=45979/24475 3031=9548/5331 3046=5841/3274 2523=1324/692 3036=604/295 3032=448/237
S3 3031=29555/17426 3036=12718/6832 3085=5073/3047 3033=1908/938 2523=879/521 3046=734/457 3094=202/115 6673=109/56 6676=105/66 3072=90/48 6695=22/9
S4 3036=13432/8486 3031=6581/3850 3033=3696/2132 3085=1131/672 3026=776/504 2523=654/412 3072=591/361 6673=340/199 3046=249/173 3139=189/120 3094=64/38
S5 3026=4634/2940 3072=2774/1643 3139=1017/648 3036=492/317 2523=459/270 3031=227/145 3156=209/127 3033=113/69 3046=97/64 3085=94/57 3153=84/48 3094=69/32
S6 3026=1117/732 3072=827/497 3139=408/252 3046=96/57 6672=88/56 3156=80/47 2523=77/43 3094=55/27 3153=55/31 3143=38/20 3032=25/14 6676=16/12
B 3006=37200/19351 3008=2212/1209 3047=238/115 3009=113/57 3111=103/57
L 3085=13515/7265 2523=12494/6513 3031=11679/6829 3036=6789/3936 3032=3492/1885 6672=2373/1176 3046=1792/1026 3026=1608/1005 3033=1510/824 3072=1049/603 3139=394/258
T 1086,2003,2003=11332/5847 1055,2003=1252/630
F 4,21=10237/5311 3,4=1446/750
K Q,W,E=6805/4196 Q,E,W=33/19""", """P 8000+8300=5085/2659 8000+8200=3642/1899 8000+8100=70/32 8000+8400=50/27
R 8000:8008,8009,9103,8017+8300:8313,8321|5005,5008,5011=3032/1601 8000:8008,8009,9103,8014+8200:8233,8236|5005,5008,5001=2574/1345 8000:8008,8009,9103,8017+8300:8321,8347|5005,5008,5011=773/397 8000:8008,8009,9103,8017+8200:8233,8236|5005,5008,5011=193/104 8000:8008,8009,9103,8017+8200:8233,8236|5005,5008,5001=142/73 8000:8021,8009,9103,8014+8200:8233,8236|5005,5008,5001=133/66
C 2523,3085,3031=4578/2737 2523,3085,3036=1495/799 3032,3085,3031=602/344 2523,3031,3085=528/317 6672,3085,3031=475/268 2523,3046,3031=437/258 3032,3031,3085=389/243 6672,3085,3036=288/123 3032,3031,3036=262/149 3032,3085,3036=248/132
D 2523,3085,3031,3036=1854/1145 2523,3085,3036,3031=789/453 2523,3085,3031,3033=471/297 2523,3085,3031,3036,3026=348/227 2523,3085,3031,3036,3072=245/147 3032,3085,3031,3036=225/139
S1 2523=10461/5539 3032=2538/1347 6672=2070/996 6676=154/70 3095=70/37 3031=59/34
S2 3085=10200/5444 3031=2359/1292 3046=1172/651 2523=279/154 3094=122/66 3036=117/56
S3 3031=6629/3929 3036=2865/1500 3085=1232/736 3033=394/211 2523=164/99 3046=153/99 3094=57/36 3072=28/15 6672=25/12 6673=25/17
S4 3036=3127/1951 3031=1491/869 3033=823/493 3085=309/183 3026=150/103 3072=146/82 2523=116/73 6673=80/40 3094=57/29 3139=57/38
S5 3026=1026/636 3072=690/418 3139=217/124 2523=113/69 3036=104/68 3031=54/29 3094=45/24 3156=43/18 3046=32/22 6673=32/18
S6 3026=258/160 3072=170/108 3139=88/44 3156=26/15 3046=23/16 3094=23/15 2523=22/9 6672=20/10 3036=15/7 3143=15/11
B 3006=13532/7076 3008=699/376 3047=92/43 3009=53/32 3111=37/18
L 3085=11577/6245 2523=10918/5799 3031=10372/6009 3036=6120/3509 3032=2659/1414 6672=2182/1054 3026=1450/895 3046=1387/800 3033=1261/719 3072=1024/613 3139=369/204
T 1086,2003,2003=12575/6511 1055,2003=1650/849
F 4,21=12476/6499 4,6=843/423
K Q,W,E=8234/4984 W,Q,E=32/20""")
# linhas da Leaguepedia como a janela recebe (Kai'Sa de atiradora, novembro de 2026)
WIKI = [{"Link": "Aomine", "Team": "Saigon Warriors", "Versus": "DetonatioN FocusMe", "Side": "2", "Win": "No", "Date": "2026-11-13 07:01:00", "Items": "Zhonya's Hourglass;Guinsoo's Rageblade;Nashor's Tooth;Control Ward;Kraken Slayer;Shadowflame",
         "Runes": "Lethal Tempo,Presence of Mind,Legend: Bloodline,Cut Down,Cash Back,Cosmic Insight,Attack Speed,Adaptive Force,Health", "Kills": "10", "Deaths": "6", "Assists": "7", "Spells": "Flash,Barrier", "Patch": "26.22",
         "Blue": "Rumble,Xin Zhao,Orianna,Tristana,Alistar", "Red": "Gnar,Jarvan IV,Syndra,Kai'Sa,Nautilus", "League": "League of Legends Championship Pacific"},
        {"Link": "Viper (Park Do-hyeon)", "Team": "Bilibili Gaming", "Versus": "T1", "Side": "2", "Win": "No", "Date": "2026-11-08 23:04:00", "Items": "Control Ward;Zhonya's Hourglass;Terminus;Doran's Bow;Guinsoo's Rageblade;Kraken Slayer",
         "Runes": "Lethal Tempo,Triumph,Legend: Bloodline,Cut Down,Cash Back,Cosmic Insight,Attack Speed,Adaptive Force,Health", "Kills": "5", "Deaths": "5", "Assists": "1", "Spells": "Cleanse,Flash", "Patch": "26.20",
         "Blue": "Olaf,Lee Sin,Syndra,Jhin,Poppy", "Red": "Camille,Qiyana,LeBlanc,Kai'Sa,Alistar", "League": "World Championship"}]
EN_RUNES = {"Lethal Tempo": 8008, "Presence of Mind": 8009, "Triumph": 9111, "Legend: Bloodline": 9103, "Cut Down": 8017, "Cash Back": 8321, "Cosmic Insight": 8347}
# últimas ranqueadas de um main de Shyvana (itens no fim da partida, como o OP.GG manda)
MAIN = [[3161, 3078, 1082, 3157], [3111, 3078, 1082, 2504, 3161, 1011], [3161, 3078, 3111, 4401, 1082, 1033], [3161, 3078, 1082, 6333, 3047, 1011], [3078, 3161, 1082, 3111], [3161, 3078, 3047], [3161, 3111, 6665, 1033, 3078],
        [3161, 3078, 1037, 3111, 3026], [3111, 3078, 1082, 2504], [3161, 3078, 3111, 6333, 3026, 6665], [3161, 3078, 3047, 3143, 6333], [3161, 3078, 3111, 6665]]


def guide(text, counters=()):
    """Linhas compactas -> guia de confronto no formato do OP.GG."""
    rows = {l.split(" ", 1)[0]: [x.rsplit("=", 1) for x in l.split(" ")[1:]] for l in text.splitlines()}
    hit = lambda s: dict(zip(("play", "win"), map(int, s.split("/"))))
    nums = lambda s: [int(x) for x in s.split(",")]
    pages = {k: {"primary_page_id": int(k.split("+")[0]), "secondary_page_id": int(k.split("+")[1]), **hit(v), "builds": []} for k, v in rows["P"]}
    for k, v in rows["R"]:
        a, b = k.split("+")
        (pa, ra), (pb, rest) = a.split(":"), b.split(":")
        rb, mods = rest.split("|")
        pages[f"{pa}+{pb}"]["builds"].append({"primary_page_id": int(pa), "primary_rune_ids": nums(ra), "secondary_page_id": int(pb), "secondary_rune_ids": nums(rb), "stat_mod_ids": nums(mods), **hit(v)})
    lists = lambda key: [{"ids": nums(k), **hit(v)} for k, v in rows.get(key, [])]
    return {"rune_pages": list(pages.values()), "combination_items": [{"depth": 2, "items": lists("C")}, {"depth": 3, "items": lists("D")}], "single_items": [{"depth": n, "items": lists(f"S{n}")} for n in range(1, 7)],
            "boots": lists("B"), "last_items": lists("L"), "starter_items": lists("T"), "summoner_spells": lists("F"), "skill_masteries": [{"ids": k.split(","), **hit(v)} for k, v in rows["K"]],
            "counters": [{"champion_id": c, "play": n, "win": n // 2} for c, n in counters]}


# campeões que aparecem nesses confrontos: id, nome interno, nome, classes, tipo de dano na ficha
CHAMPS = """102 Shyvana Shyvana Fighter,Tank m;64 LeeSin Lee_Sin Fighter,Assassin p;234 Viego Viego Assassin,Fighter p;59 JarvanIV Jarvan_IV Tank,Fighter p;141 Kayn Kayn Fighter,Assassin p;517 Sylas Sylas Mage,Assassin m
103 Ahri Ahri Mage,Assassin m;134 Syndra Syndra Mage m;112 Viktor Viktor Mage m;157 Yasuo Yasuo Fighter,Assassin p;238 Zed Zed Assassin p;222 Jinx Jinx Marksman p;202 Jhin Jhin Marksman,Mage p;145 Kaisa Kai'Sa Marksman p
81 Ezreal Ezreal Marksman,Mage p;804 Yunara Yunara Marksman p;51 Caitlyn Caitlyn Marksman p;16 Soraka Soraka Support,Mage m;266 Aatrox Aatrox Fighter p;516 Ornn Ornn Tank m;54 Malphite Malphite Tank,Mage m
113 Sejuani Sejuani Tank m;111 Nautilus Nautilus Tank,Support m;117 Lulu Lulu Support,Mage m;40 Janna Janna Support,Mage m;43 Karma Karma Mage,Support m;55 Katarina Katarina Assassin,Mage m;77 Udyr Udyr Fighter,Tank p
8 Vladimir Vladimir Mage,Fighter m;50 Swain Swain Mage,Fighter m;23 Tryndamere Tryndamere Fighter,Assassin p;98 Shen Shen Tank p;89 Leona Leona Tank,Support m;121 Khazix Kha'Zix Assassin p;75 Nasus Nasus Fighter,Tank p"""
SETS = {102: ("JUNGLE", SHYVANA, 517, (64, 234, 59, 141)), 103: ("MIDDLE", AHRI, 238, (517, 134, 112, 157)), 222: ("BOTTOM", JINX, 51, (202, 145, 81, 804))}


def champs():
    out = {}
    for x in CHAMPS.replace("\n", ";").split(";"):
        i, cid, name, tags, kind = x.split(" ")
        out[cid] = {"key": i, "id": cid, "name": name.replace("_", " "), "tags": tags.split(","), "info": {"magic": 9 * (kind == "m"), "attack": 5}}
    return out


class Gg:
    """No lugar do OP.GG: os três confrontos guardados aqui."""
    spots = Opgg.spots
    fresh_after, guides, turn, on = 0, {}, 0, ""

    def elo(self):
        return ""

    def base(self):
        return self.lanes()

    def many(self, jobs, *a, **k):
        pass

    def rush(self, mode="ja"):
        return nullcontext()

    def __init__(self):
        self.names = {int(c["key"]): c["name"] for c in champs().values()}

    def champions(self):
        return {n: i for i, n in self.names.items()}

    def lanes(self):
        out = {r: [] for r in ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")}
        for me, (role, _, foe, others) in SETS.items():
            for n, c in enumerate((me, *others, foe)):
                out[role].append({"champ": c, "name": self.names[c], "play": 100000 - 9000 * n, "win": 50000 - 4500 * n, "pick": .05, "ban": .03, "tier": 2, "rank": n + 1, "prev": n + 1})
        return out

    def matchup(self, role, mine, foe):
        me = next((c for c, s in SETS.items() if self.names[c] == mine and s[0] == role), None)
        if not me:
            return None
        _, (rest, duel), enemy, others = SETS[me]
        counters = [(others[0], 1516)] + [(enemy, 1142)]                      # os quatro comuns estão somados numa conta só
        return guide(duel if self.names[enemy] == foe else rest, counters) if foe in (self.names[enemy], self.names[others[0]]) else None

    def overall(self, role, champ, tier=None):
        return None

    def leaders(self, champ, region):
        return [{"name": "Monkeyzera", "tag": "br1", "region": region, "place": 2, "tier": "MASTER", "div": 1, "lp": 428, "play": 1071, "win": 550}] if region == "BR" else []

    def recent(self, region, name, tag):
        return [{"at": "", "champ": 102, "role": "JUNGLE", "items": m, "rune": [8000, 8005, 8300], "spells": [4, 11], "kda": [6, 5, 7], "win": n % 3 != 0} for n, m in enumerate(MAIN)]
