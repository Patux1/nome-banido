"""O que cada campeão traz para o time e que o Data Dragon não conta: cura, escudo, entrada, combo e controle.

Lista feita à mão, pelo nome interno do campeão. Só alimenta aviso e item situacional,
nunca a porcentagem de vitória. Campeão novo ou refeito pode ficar de fora até alguém editar aqui.
"""
HEAL = set("""Aatrox Alistar Belveth Briar DrMundo Fiddlesticks Fiora Gwen Hecarim Illaoi Irelia Ivern Kayn Kindred Lillia Maokai
Milio MonkeyKing Nami Nasus Nidalee Olaf Rakan RekSai Renekton Samira Senna Seraphine Sona Soraka Swain Sylas Taric Trundle Tryndamere
Viego Vladimir Volibear Warwick Yuumi Zac""".split())
SHIELD = set("""Camille Diana Ivern Janna JarvanIV Karma KSante Lulu Lux Milio Mordekaiser Morgana Nautilus Orianna Rakan Rell Renata Riven
Rumble Seraphine Sett Shen Skarner Sion Sona TahmKench Taric Udyr Urgot Yuumi""".split())
ENGAGE = set("""Alistar Amumu Annie Ashe Blitzcrank Diana Fiddlesticks Galio Gnar Gragas Hecarim JarvanIV KSante Kennen Leona Lissandra
Malphite Maokai MonkeyKing Nautilus Neeko Nocturne Nunu Ornn Poppy Pyke Rakan Rammus RekSai Rell Sejuani Seraphine Sett Shen Sion
Skarner Thresh Vi Volibear Warwick XinZhao Yone Zac""".split())

# quem cura a ponto de o corte de cura pagar sozinho
HEAL_BIG = set("Aatrox Briar DrMundo Fiddlesticks Illaoi Olaf Soraka Swain Sylas Trundle Vladimir Volibear Warwick Yuumi".split())
# quem apaga um alvo em um combo (os assassinos da ficha do Data Dragon entram sozinhos)
BURST = set("""Ahri Annie Aurora Diana Ekko Elise Evelynn Fizz JarvanIV Kassadin Khazix Leblanc LeeSin Lissandra Lux MonkeyKing Naafiri Neeko Nidalee
Nocturne Pantheon Pyke Qiyana Rengar Riven Shaco Sylas Syndra Talon Veigar Vex Vi Viego Zed Zoe""".split())
# quem vive de ataque básico (os atiradores entram sozinhos) e quem monta crítico
AUTO = set("""Azir Belveth Camille Fiora Gnar Gwen Irelia Jax Kayle MasterYi Nasus Nilah Olaf Shyvana Teemo Trundle Tryndamere Udyr Viego Volibear Warwick
XinZhao Yasuo Yone""".split())
CRIT = set("""Akshan Aphelios Ashe Caitlyn Draven Gangplank Jhin Jinx Lucian MissFortune Nilah Quinn Samira Senna Sivir Tristana Tryndamere Xayah Yasuo Yone
Yunara Zeri""".split())
# quem prende no lugar com frequência
HOLD = set("""Alistar Amumu Annie Ashe Bard Blitzcrank Braum Cassiopeia Chogath Elise Fiddlesticks Galio Gragas Janna JarvanIV Leona Lissandra Lux Malphite
Malzahar Maokai Mordekaiser Morgana Nautilus Neeko Nunu Ornn Pantheon Poppy Pyke Rakan Rammus Rell Renata Sejuani Sett Shen Sion Skarner Swain TahmKench
Thresh TwistedFate Udyr Urgot Veigar Vex Vi Warwick Zac Zoe Zyra""".split())

# quanto do dano sai como dano verdadeiro, que passa reto por armadura e resistência
TRUE = {"Vayne": .35, "Fiora": .4, "Velkoz": .35, "Camille": .3, "MasterYi": .2, "Olaf": .2, "Darius": .2, "Garen": .2, "Chogath": .2, "Gwen": .2, "Belveth": .15, "Ahri": .15,
        "KogMaw": .05, "Pyke": .15, "Smolder": .1, "Sett": .2, "Ambessa": .05}
# quem tira porcentagem da vida: contra eles, empilhar só vida não segura, resistência segura
MELT = {"Vayne": .35, "Fiora": .4, "KogMaw": .4, "Gwen": .4, "Lillia": .4, "Brand": .3, "Trundle": .3, "Camille": .15, "Varus": .25, "Kaisa": .2, "Velkoz": .1, "Aatrox": .1, "Ambessa": .15,
        "Belveth": .15, "Zac": .2, "Malzahar": .15, "Elise": .2, "Smolder": .2, "KSante": .2, "DrMundo": .25, "Nunu": .1, "Sion": .15, "Sett": .15, "Udyr": .2, "Shyvana": .15,
        "Viego": .15, "Kled": .2, "Amumu": .2, "TahmKench": .15, "Zed": .1, "Evelynn": .15, "MasterYi": .1, "Skarner": .15, "Poppy": .1, "Maokai": .15, "Fiddlesticks": .15}
# quem alcança a linha de trás com facilidade
DIVE = set("""Akali Ambessa Camille Diana Ekko Elise Evelynn Fizz Hecarim Irelia JarvanIV Jax Kassadin Katarina Kayn Khazix Kled Leblanc LeeSin Malphite MasterYi MonkeyKing Naafiri Nocturne
Pantheon Qiyana Rammus RekSai Rengar Riven Shaco Sylas Talon Tristana Vi Viego Volibear Warwick XinZhao Yone Zac Zed""".split())
# quem protege a linha de trás do seu time
PEEL = set("""Alistar Braum Galio Gragas Ivern Janna Karma Leona Lulu Milio Morgana Nami Nautilus Orianna Poppy Rakan Renata Seraphine Shen Skarner Sona Soraka TahmKench Taric Thresh
Trundle Yuumi Zilean""".split())
# quem bate de muito longe e desgasta o time antes da luta
POKE = set("""Ashe Caitlyn Corki Ezreal Gangplank Hwei Jayce Jhin Karma KogMaw Lux Mel Nidalee Seraphine Senna Smolder Sona Syndra Varus Velkoz Vex Xerath Ziggs Zoe Zyra""".split())

# daqui até o tipo de dano, só os picks usam: o que faz um campeão render ou sofrer contra outro fora da rota
# carry ou mago sem fuga: morre se alguém encosta
STATIC = set("""Anivia Annie Aphelios Ashe Brand Cassiopeia Draven Heimerdinger Hwei Jhin Jinx Karthus KogMaw Lux Malzahar MissFortune Nami Orianna Senna Seraphine Sona Soraka
Syndra TwistedFate Varus Veigar Velkoz Viktor Xerath Ziggs Zyra""".split())
# quem vive de avanço, e quem pune ou trava avanço
DASH = set("""Ahri Akali Ambessa Aurora Belveth Camille Ekko Fiora Fizz Gwen Irelia JarvanIV Kalista Kassadin Katarina Khazix Kled LeeSin Leblanc Lucian Naafiri Nilah Qiyana Rakan
Riven Samira Sylas Talon Tristana Vayne Vi Yasuo Yone Zeri""".split())
ANTI_DASH = set("Cassiopeia Poppy Taliyah Vex".split())
# quem esquiva, cega, bloqueia ou devolve ataque básico, e quem apaga tiro no ar
ANTI_AUTO = set("Jax Malphite Nasus Nilah Pantheon Rammus Shen Teemo".split())
ANTI_SHOT = set("Braum Mel Samira Yasuo".split())
# quem o próprio kit deixa mais duro contra um tipo de dano
WALL_AD = set("Amumu Jax Leona Malphite Poppy Rammus Sejuani Shen Taric".split())
WALL_AP = set("Galio Kassadin Morgana Nocturne Sivir".split())
# quem tira ou ignora controle
FREE = set("Alistar DrMundo Gangplank Milio Morgana Nocturne Olaf Sivir".split())

# Tipo de dano onde a ficha do Data Dragon engana, conferido no OP.GG em dezembro de 2026
MAGIC = set("Alistar Gwen Leona Locke Rell Seraphine TwistedFate Vex".split())
PHYSICAL = {"Belveth", "Qiyana"}
MIXED = set("Bard DrMundo Ezreal Jax Kaisa KogMaw Ornn Rammus Shaco Shen Shyvana Skarner Taric Udyr Varus Volibear Warwick".split())
FREE_R = {"Elise", "Jayce", "Karma", "Nidalee"}          # já começam com um ponto na ultimate


def ap_share(cid, info):
    """0 para quem bate no físico, 1 no mágico, meio a meio para quem faz os dois."""
    if cid in MIXED:
        return .5
    return 1. if cid in MAGIC else 0. if cid in PHYSICAL else float(info.get("magic", 0) > info.get("attack", 0))


def count(st, champs, kit):
    """Quais desses campeões têm o traço."""
    return [c for c in champs if st.champs.get(c, {}).get("id") in kit]
