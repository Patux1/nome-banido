"""O resumo da rota: como jogar o confronto, em que níveis você é mais forte e o que respeitar.

Sai pronto antes de o jogo começar, com o que a seleção já mostrou, e não muda com o que acontece na partida. A força por nível é uma
estimativa feita à mão, corrigida pelo que o OP.GG diz do confronto: quem ganha a rota, quem mata sozinho e quanto cada um vence.
"""
from . import kits
from .extract import ROLES

# Força na rota por nível, de 0 a 9: [1, 2, 3, 4 e 5, 6, 7 e 8, 9 e 10, 11 em diante]. Depois da barra, o que respeitar quando ele está do outro lado.
# Depois da segunda barra, só nos suportes: como jogar com ele do seu lado. Campeão que não está aqui conta como mediano.
SHEET = """
Aatrox 66777775|as pontas dos três golpes do Q: cole nele ou saia de lado
Ahri 45557666|o charme: fique atrás dos minions
Akali 45668776|a névoa: recue enquanto ela dura e troque quando acabar
Akshan 67776665|a corda: não lute perto de parede
Alistar 37767665|a cabeçada seguida do pisão: não deixe ele encostar|bata em quem ele jogar para cima
Ambessa 66777776|o avanço a cada habilidade: guarde o seu controle para o fim do combo
Amumu 46668776|as duas bandagens: fique atrás dos minions|entre junto quando a bandagem pegar
Anivia 23446778|a parede que fecha a sua saída. Sem o ovo, ela cai fácil
Annie 56769776|o atordoamento pronto: com quatro cargas, saia do alcance|espere o atordoamento ficar pronto e entre junto
Aphelios 56666678|a arma na mão dele: com a vermelha ele aguenta a troca, com a verde alcança longe
Ashe 66666666|a lentidão em todo ataque e, no 6, a flecha: ande de lado|persiga quem ela acertar: todo ataque dela deixa o alvo lento
AurelionSol 33445568|a chama contínua: interrompa com controle e entre
Aurora 45667766|os saltos dela: entre só depois que gastar
Azir 33456678|os soldados: lute fora do alcance deles
Bard 56666666|o atordoamento em linha: não fique entre ele e uma parede ou outro alvo|deixe ele andar atrás dos sinos e guarde a troca para quando voltar
Belveth 45556679|as investidas em quatro direções: ela troca bem em luta longa
Blitzcrank 67767655|o gancho: fique atrás dos minions|gaste tudo em quem o gancho pegar
Brand 56777776|o fogo em quem está preso: não fique colado no seu parceiro|bata em quem estiver pegando fogo
Braum 77767655|a quarta marca, que atordoa: troque curto|bata em quem ele marcar: na quarta marca o alvo fica atordoado
Briar 56767665|o frenesi: ela corre reto em você, então guarde o controle
Caitlyn 87766666|o alcance nos primeiros níveis e as armadilhas no chão
Camille 34557778|o segundo golpe carregado: troque quando o escudo dela estiver em recarga
Cassiopeia 56778888|o veneno: desvie dele e ela quase não causa dano. Vire de costas na ultimate
Chogath 34557778|a erupção no chão: não fique parado
Corki 45556678|os mísseis: fique atrás dos minions
Darius 78989876|as cinco marcas: troque curto e saia antes de completar
Diana 45668876|a lua crescente: se ela acertar, vem o avanço em seguida
DrMundo 33444568|os cutelos: fique atrás dos minions
Draven 99888776|os machados: onde eles caem é onde ele vai estar
Ekko 45667777|a zona de atordoamento: saia do círculo antes de fechar
Elise 77887654|o casulo: fique atrás dos minions
Evelynn 22338778|a investida invisível a partir do 6
Ezreal 45566665|o tiro reto: fique atrás dos minions. Sem o salto, ele não foge
Fiddlesticks 34567776|a ultimate de fora da visão a partir do 6
Fiora 66777788|os pontos fracos em volta de você: encoste na parede. Ela devolve o seu controle
Fizz 34669876|o tubarão no 6: guarde a fuga para ele
Galio 45667766|a provocação: afaste quando ele começar a carregar|entre junto quando ele provocar
Gangplank 44556678|os barris: bata neles antes ou saia de perto
Garen 66667766|o silêncio: troque curto. Se ele não apanhar, a vida volta sozinha
Gnar 66767666|a barra de fúria: quando estiver cheia, recue
Gragas 56667766|a barrigada: fique atrás dos minions
Graves 67777776|a troca de perto: ele bate mais forte colado
Gwen 44556779|a névoa: entre nela ou espere acabar
Hecarim 45668776|a corrida com impulso: ele chega rápido nas rotas
Heimerdinger 88887765|as torres: destrua uma por vez e não lute dentro delas
Hwei 45666777|a prisão de longe: ande de lado
Illaoi 55779886|o espírito: desvie da mão e, se ela pegar, saia de perto dos tentáculos
Irelia 77777875|as marcas e os minions com pouca vida: é por eles que ela chega em você
Ivern 44556666|a raiz: fique atrás dos minions
Janna 55666667|o tufão: não entre em linha reta|fique perto dela e bata com segurança: ela afasta quem entrar em você
JarvanIV 67777765|a bandeira seguida do avanço: saia da linha
Jax 57767778|o contra-ataque: pare de bater e afaste enquanto ele gira
Jayce 88776776|o tiro pelo portal: ande de lado e troque quando ele mudar para o martelo
Jhin 67777766|o quarto tiro: afaste quando ele chegar nele
Jinx 55555567|as armadilhas no chão. Ela não tem fuga: quem encosta mata
KSante 45667777|o terceiro golpe, que joga para cima: não troque longo
Kaisa 55666776|as cinco cargas: troque curto
Kalista 88877765|as lanças acumuladas: troque curto e saia antes de ela arrancar
Karma 88776665|o Q reforçado no nível 1: fique atrás dos minions|use o escudo dela para trocar nos primeiros níveis
Karthus 44557778|as explosões no chão: não fique parado. No 6, cuidado com pouca vida
Kassadin 23448789|o salto a partir do 6. Antes disso, castigue
Katarina 45668876|as adagas no chão: quando uma cair, saia de perto
Kayle 22234459|quase nada antes do 6: é a hora de castigar. No 11 ela muda de figura
Kayn 34555677|a saída pela parede: ele ganha a troca e some
Kennen 66778776|as três marcas, que atordoam: recue com duas
Khazix 56667777|o alvo isolado: fique perto dos minions ou do seu time
Kindred 66666677|as marcas: ela vai voltar para buscar
Kled 78888776|a corda: afaste antes de ela puxar. A pé ele é fraco
KogMaw 44556678|o alcance extra por alguns segundos: recue e volte. Ele não tem fuga
Leblanc 47778766|a volta para o ponto de partida: bata nela onde ela vai reaparecer
LeeSin 67777764|o Q: fique atrás dos minions
Leona 48989765|a espada, que passa pelos minions: ande de lado|bata em quem ela prender: a marca dela dá mais dano
Lillia 34567777|a semente que rola: ande de lado
Lissandra 45668766|a garra: quando ela sair, dá para ver para onde a dona vai
Locke 66777765|
Lucian 78887766|a troca curta de dois tiros: ele vence quem troca rápido
Lulu 66667667|a transformação: espere ela gastar antes de entrar|bata com o escudo dela e lute quando ela transformar alguém
Lux 66778765|a prisão, que passa por um minion: ande de lado|bata em quem ela prender: são dois segundos de alvo parado
Malphite 55668776|a ultimate no 6: guarde a fuga para ela
Malzahar 45668776|os insetos: mate-os logo. Quebre o escudo antes de trocar
Maokai 56767665|as mudas no arbusto e o avanço que não erra|entre junto quando ele segurar alguém
MasterYi 44557777|o golpe em sequência: guarde o controle para quando ele reaparecer
Mel 66777766|o reflexo: não solte a habilidade forte com ele pronto
Milio 55556668|a bola que empurra: entre depois que ela sair|bata com o fogo dele aceso: o seu alcance aumenta
MissFortune 78778767|o tiro que ricocheteia: não fique atrás de um minion morrendo
MonkeyKing 57778776|o clone: espere um instante antes de gastar o seu controle
Mordekaiser 55778886|o puxão e o golpe isolado: fique perto dos minions
Morgana 67777665|a prisão: fique atrás dos minions. O escudo dela anula controle|entre com o escudo dela: ele anula o controle
Naafiri 56778766|a matilha: mate os cães antes de lutar
Nami 77777666|a bolha: ande de lado|bata com a bênção dela: três ataques com dano e lentidão
Nasus 33335667|quase nada no começo: tire farm dele antes do 6
Nautilus 57767666|a âncora: fique atrás dos minions e longe da parede|bata em quem ele prender: o primeiro ataque dele segura o alvo
Neeko 56668766|a raiz, que fica mais forte ao passar por minions: saia de trás deles
Nidalee 66777665|a lança de longe: fique atrás dos minions
Nilah 56667778|a esquiva de ataques: espere acabar para bater
Nocturne 55668776|a ultimate de longe a partir do 6. O escudo anula uma habilidade
Nunu 56667665|a bola de neve: ande de lado quando ele aparecer
Olaf 88988775|o machado no chão: não deixe ele pegar de volta. Quanto menos vida, mais ele bate
Orianna 66667777|a bola: olhe para onde ela está, e não para a dona
Ornn 45667777|o sopro, que deixa você frágil: afaste enquanto ele estiver soprando
Pantheon 89987765|o atordoamento no nível 2 e o escudo de frente: não bata nele enquanto bloqueia|entre junto quando ele atordoar
Poppy 56777766|a investida contra a parede: lute no meio da rota
Pyke 58889864|o gancho e o atordoamento na volta: fique atrás dos minions|bata em quem ele puxar: o golpe final dele divide o ouro com você
Qiyana 46778876|a parede e o arbusto: lute longe deles
Quinn 88876665|a cegueira e o empurrão: entre só depois que ela usar os dois
Rakan 46778766|a entrada em arco: fique de olho quando ele andar para a frente|entre junto quando ele encantar alguém
Rammus 34557667|a provocação: não bata nele enquanto está fechado
RekSai 57887665|o salto que joga para cima, saindo de baixo da terra
Rell 47878765|a queda da armadura: saia do círculo|entre junto quando ela cair em cima deles
Renata 56667666|a ultimate que faz um aliado bater em outro|continue batendo mesmo quando for cair: com a ajuda dela, um abate levanta você
Renekton 68998765|a fúria pela metade: com ela vermelha, recue
Rengar 56667877|o arbusto: não lute perto de um
Riven 56778877|o terceiro golpe, que joga para cima, e o escudo: troque quando ele acabar
Rumble 56778876|o lança-chamas: afaste até apagar. Superaquecido, ele não usa habilidade
Ryze 44566678|a prisão em duas partes: sem a marca, ele não prende
Samira 56768877|a espada que apaga tiros: guarde a habilidade forte. Interrompa a ultimate com controle
Sejuani 45667766|o congelamento em aliado de perto: ela depende de quem bate corpo a corpo
Senna 77666667|o alcance que cresce com o tempo: lute cedo|segure a linha de frente: ela bate de longe e cura
Seraphine 66677777|as notas: não fique em fila com o seu parceiro|deixe alguém lento ou preso: o golpe dela piora o efeito
Sett 88888776|a barra cheia: depois de apanhar, o soco do meio dói muito. Saia de lado
Shaco 57766666|as caixas e o golpe pelas costas: fique de frente para ele
Shen 66777766|a provocação: afaste. No 6, avise quando ele sumir da rota
Shyvana 55668777|a forma de dragão a partir do 6
Singed 45667776|o arremesso: não corra atrás dele
Sion 56666666|o golpe carregado: saia da área antes de ele soltar
Sivir 55665668|o escudo que anula habilidade: espere ela gastar
Skarner 55667776|a pedra e o arrasto até a parede: lute no meio da rota
Smolder 34445569|quase nada no começo: castigue antes de ele acumular
Sona 65567778|o acorde de força: ela é frágil e não tem fuga|troque sempre que o acorde dela estiver pronto
Soraka 66666777|a estrela: desvie, senão ela se cura. O silêncio no chão|troque bastante: ela devolve a sua vida
Swain 45667777|a garra que volta: ande para a frente ou para o lado
Sylas 45668876|a corrente em duas partes e a cura: não troque longo
Syndra 66668777|as esferas no chão: o empurrão nelas atordoa
TahmKench 66777776|as três marcas: com elas, a língua atordoa
Taliyah 55666775|as pedras no chão: não avance por cima delas
Talon 57878875|o sangramento de três golpes: troque curto
Taric 46777666|o atordoamento em linha dele e do parceiro|fique perto dele: o atordoamento também sai de você
Teemo 77777776|a cegueira: troque com habilidade, e não com ataque
Thresh 57767666|a foice: fique atrás dos minions|olhe a lanterna e entre quando a foice pegar
Tristana 68877778|a bomba: quando ela pular em você, afaste antes de explodir
Trundle 77777766|a mordida, que rouba dano: não troque no soco no começo
Tryndamere 76667788|a sorte no crítico: não troque longo com a fúria dele cheia
TwistedFate 55556666|a carta dourada: recue quando ela aparecer na mão dele. No 6, avise as outras rotas
Twitch 35667779|a saída invisível: ele sumiu, recue
Udyr 66777776|o atordoamento a cada alvo: afaste quando ele acelerar
Urgot 66668898|a investida, que joga você para trás dele: ande de lado
Varus 76667766|a flecha carregada: ande de lado. Ele não tem fuga
Vayne 35557777|o empurrão contra a parede: lute no meio da rota
Veigar 34456678|a jaula: não encoste na borda. Ele não tem fuga
Velkoz 67777765|a esfera que se divide: ande de lado|bata em quem ele jogar para cima
Vex 56778876|o medo pronto: não avance nela enquanto brilha
Vi 56768776|o soco carregado. No 6, a ultimate dela não erra
Viego 56777776|a estocada com atordoamento: fique atrás dos minions
Viktor 55666778|o raio no chão: ande de lado
Vladimir 34556679|a poça: guarde o controle para depois dela. O Q vermelho é o que machuca
Volibear 77777765|a segunda mordida, que dói mais e cura: troque curto
Warwick 88888765|a cura com pouca vida: não vale perseguir
Xayah 66667777|as penas no chão: não fique entre elas e a dona
Xerath 66777777|os raios de longe: ande de lado. Ele não tem fuga|bata em quem ele atordoar
XinZhao 78987765|o terceiro golpe, que joga para cima
Yasuo 56667777|o tornado: afaste com ele pronto. A parede apaga os seus tiros
Yone 45667777|o tornado e a volta do espírito: bata no corpo quando ele voltar
Yorick 34668887|a parede circular e os mortos que ele levanta: mate-os logo
Yunara 55556778|
Yuumi 34456667|ela só bate quando desce: castigue o parceiro|lute quando ela estiver em você
Zaahen 56767778|
Zac 35667776|o salto de longe: ande de lado quando ele sumir
Zed 56879876|a sombra: fique longe dela e ande de lado. No 6, guarde a fuga
Zeri 55666678|o tiro que atravessa parede. Quem encosta nela mata
Ziggs 66667776|as bombas que quicam: ande de lado
Zilean 66767766|as duas bombas, que atordoam: saia de perto do alvo|bata em quem estiver com duas bombas
Zoe 56777875|o sono: fique atrás dos minions
Zyra 77778765|a raiz: ande de lado e pise nas sementes|bata em quem ela prender: as plantas ajudam
"""
SPAN = (0, 1, 2, 3, 3, 4, 5, 5, 6, 6, 7)                   # nível 1 a 11 -> coluna da folha

# quem entra, quem protege e quem desgasta de longe na rota de baixo: cada um leva vantagem sobre o seguinte
ENTER = set("Alistar Amumu Blitzcrank Braum Leona Maokai Nautilus Pantheon Poppy Pyke Rakan Rell Shaco Taric Thresh Camille JarvanIV Sett".split())
GUARD = set("Janna Lulu Milio Nami Renata Seraphine Sona Soraka Taric Yuumi Zilean Karma Bard TahmKench".split())
WEAR = set("Brand Lux Velkoz Xerath Zyra Ashe Senna Heimerdinger Hwei Swain Morgana Mel Neeko Karma".split())
STRIKE = set("Draven Samira Tristana Kalista MissFortune Lucian Nilah Kaisa Xayah Vayne Yasuo Twitch".split())      # atiradores que matam junto com quem entra
CARE = set("Jinx KogMaw Twitch Vayne Aphelios Zeri Kaisa Yunara Smolder Sivir".split())                             # e os que crescem com quem protege


def _read():
    out = {}
    for line in SHEET.strip().splitlines():
        head, watch, *pair = line.split("|")
        cid, digits = head.split()
        out[cid] = ([int(x) for x in digits], watch, pair[0] if pair else "")
    return out


CARDS = _read()
PLAIN = ([5, 5, 6, 6, 7, 7, 7, 7], "", "")
GOOD = .9                                                  # diferença de força que já dá para sentir em um nível
LANE = {"avancado": "Jogue avançado", "recuado": "Jogue recuado", "parelho": "Rota parelha"}
JUNGLE = {"avancado": "Invada cedo", "recuado": "Proteja a sua selva", "parelho": "Encontro parelho"}


def join(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


def runs(levels):
    """[1, 4, 5, 11] -> [[1, 1], [4, 5], [11, 11]]"""
    out = []
    for n in levels:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def spans(levels):
    """[2, 3, 6] -> "nos níveis 2 e 3 e no 6"; [2, 3, 4, 5] -> "do nível 2 ao 5"; [7..11] -> "do nível 7 em diante". Um nível solto no meio da rota é ruído, e só
    entra se não houver mais nada: contam sozinhos o 2 e o 6, que são os que abrem luta, e o 11, que é dali em diante."""
    got = runs(levels)
    got = [r for r in got if r[0] != r[1] or r[0] in (2, 6, 11)] or got[:1]
    first = lambda a, b: f"no nível {a}" if a == b and a < 11 else f"do nível {a} em diante" if b == 11 else f"nos níveis {a} e {b}" if b == a + 1 else f"do nível {a} ao {b}"
    rest = lambda a, b: f"no {a}" if a == b and a < 11 else f"do {a} em diante" if b == 11 else f"no {a} e no {b}" if b == a + 1 else f"do {a} ao {b}"
    return join([first(*got[0]), *(rest(*r) for r in got[1:])])


class Matchup:
    def __init__(self, svc):
        self.svc, self.last = svc, None                    # o último resumo pronto, para a tela de carregamento, quando a seleção já fechou e o jogo ainda não responde

    def keep(self, role, ours, theirs, shown=False):
        """Guarda o resumo que o painel mostra. `shown`: a partida já abriu, e o que dava para provar pelos feitiços já foi provado."""
        self.last = self.view(role, ours, theirs)
        d = self.last and self.svc.seats.rival(role)
        if d and d["champ"] == theirs[role]:                     # dois campeões deles cabem na sua rota: o app avisa que chutou, e confere quando a partida carregar
            who = {"JUNGLE": "o caçador deles"}.get(role, "o seu rival de rota")
            self.last["doubt"] = f"{self.svc.st.champ_name(d['champ'])} é palpite: {who} também pode ser {self.svc.st.champ_name(d['other'])}. " + (
                "Se for, troque os dois em Quem joga em cada rota, no Ao vivo." if shown else "Confiro sozinho quando a partida carregar.")
        return self.last

    def cid(self, c):
        return self.svc.st.champs.get(c, {}).get("id")

    def card(self, c):
        return CARDS.get(self.cid(c), PLAIN)

    def curve(self, team):
        """A força da rota em cada nível, de 1 a 11: a média de quem está nela."""
        rows = [self.card(c)[0] for c in team]
        return [sum(r[k] for r in rows) / len(rows) for k in SPAN]

    def pair(self, carry, helper):
        """O que os dois ganham por combinar, nível por nível."""
        a, b = self.cid(carry), self.cid(helper)
        out = [0.] * 11
        if b in ENTER and a in STRIKE:                       # quem entra e quem mata junto: o nível 2 e o 6 são deles
            for n, x in ((2, .7), (3, .6), (4, .3), (5, .3), (6, .6)):
                out[n - 1] += x
        if b in GUARD and a in CARE:
            for n in range(6, 12):
                out[n - 1] += .4
        if b in WEAR and self.svc.st.champs.get(carry, {}).get("range", 0) >= 600:
            for n in range(1, 6):
                out[n - 1] += .4
        return out

    def beats(self, mine, theirs):
        """Pedra, papel e tesoura dos suportes: quem entra pega quem desgasta, quem protege segura quem entra e quem desgasta castiga quem protege."""
        kind = lambda c: next((k for k, s in (("entra", ENTER), ("protege", GUARD), ("desgasta", WEAR)) if self.cid(c) in s), None)
        a, b = kind(mine), kind(theirs)
        wins = {("entra", "desgasta"), ("protege", "entra"), ("desgasta", "protege")}
        return .5 if (a, b) in wins else -.5 if (b, a) in wins else 0

    def facts(self, role, me, foe):
        """O que o OP.GG diz do confronto: (quem ganha a rota, quem mata sozinho, chance de vitória, estilo). 1 é você, -1 é ele, 0 é empate ou sem dado.
        O estilo é 1 para agressivo, -1 para defensivo, 0 para equilibrado e None quando ele não diz."""
        lab = self.svc.engine.lab
        lane = lab.lane(role)
        if me not in lane or foe not in lane:
            return 0, 0, .5, None
        try:
            g, p = self.svc.gg.matchup(role, lane[me]["name"], lane[foe]["name"]) or {}, lab.duel(role, me, foe)[0]
        except RuntimeError:                                 # o OP.GG está fora do ar: vale só a folha
            return 0, 0, .5, None
        side = lambda k: {lane[me]["name"]: 1, lane[foe]["name"]: -1}.get(g.get(k), 0)
        return (side("lane_advantage_champion"), side("lane_solo_kill_advantage_champion"), p,
                {"aggressive": 1, "defensive": -1, "even": 0}.get(str(g.get("recommended_play_style")).lower()))

    def edges(self, role, ours, theirs):
        """Quanto a sua rota é mais forte que a deles em cada nível, de 1 a 11, e o estilo que o OP.GG recomenda, de -1 a 1."""
        me, foe = ours[role], theirs[role]
        if role in ("BOTTOM", "UTILITY"):
            mate = "UTILITY" if role == "BOTTOM" else "BOTTOM"
            two = lambda t: [t[r] for r in ("BOTTOM", "UTILITY") if t.get(r)]
            a, b = two(ours), two(theirs)
            diff = [x - y for x, y in zip(self.curve(a), self.curve(b))]
            if len(a) == len(b) == 2:
                up, down, trio = self.pair(*a), self.pair(*b), self.beats(a[1], b[1])
                diff = [d + u - w + (trio if n else 0) for n, (d, u, w) in enumerate(zip(diff, up, down))]
            both = [self.facts(r, ours[r], theirs[r]) for r in (role, mate) if ours.get(r) and theirs.get(r)]
            lane, solo, p = (sum(x[k] for x in both) / len(both) for k in range(3))
            style = [x[3] for x in both if x[3] is not None]
        else:
            diff = [x - y for x, y in zip(self.curve([me]), self.curve([foe]))]
            lane, solo, p, how = self.facts(role, me, foe)
            style = [how] if how is not None else []
        push = 1.1 * lane + .8 * solo + 12 * (p - .5)              # é o que se sabe deste confronto de verdade: vale mais que a folha
        return [d + push * (1 if n < 9 else .5) for n, d in enumerate(diff)], sum(style) / len(style) if style else None

    def view(self, role, ours, theirs):
        """O resumo inteiro, em poucas frases. None sem o rival na mesa."""
        if role not in ROLES or not ours.get(role) or not theirs.get(role):
            return None
        ours, theirs = {r: c for r, c in ours.items() if c}, {r: c for r, c in theirs.items() if c}
        name, me, foe = self.svc.st.champ_name, ours[role], theirs[role]
        edge, style = self.edges(role, ours, theirs)
        good, bad = [n for n, e in enumerate(edge, 1) if e >= GOOD], [n for n, e in enumerate(edge, 1) if e <= -GOOD]
        early = sum(edge[:6]) / 6
        lead = sum(1 if e >= GOOD else -1 if e <= -GOOD else 0 for e in edge[:6])                            # em quantos dos seis primeiros níveis você sobra
        # com o estilo do OP.GG a favor, basta pouco para dizer. Contra ele, precisa de muito. Sem ele, quem decide é sobrar em metade dos níveis
        need = .4 if (style or 0) * early > 0 else 1.4 if style and abs(style) >= .5 else .5 if lead * early > 0 and abs(lead) >= 3 else 1.2
        stance = "avancado" if early >= need else "recuado" if early <= -need else "parelho"
        bot = role in ("BOTTOM", "UTILITY")
        mate = ours.get("UTILITY" if role == "BOTTOM" else "BOTTOM") if bot else None
        rival = theirs.get("UTILITY" if role == "BOTTOM" else "BOTTOM") if bot else None
        we, them = f"Você e {name(mate)}" if mate else "Você", "Eles" if mate else name(foe)
        say = self.levels(we, them, bool(mate), good, bad, role == "JUNGLE")
        out = {"role": role, "stance": stance, "title": (JUNGLE if role == "JUNGLE" else LANE)[stance], "me": [c for c in (me, mate) if c], "foe": [c for c in (foe, rival) if c],
               "cells": [2 if e >= 2 else 1 if e >= GOOD else -2 if e <= -2 else -1 if e <= -GOOD else 0 for e in edge], "say": say}
        tips = self.jungle(stance, ours, theirs) if role == "JUNGLE" else self.lane(stance, role, me, foe, mate, rival, good, bad)
        out["do"], out["short"] = " ".join(tips), tips[-1 if role == "JUNGLE" else 0] if tips else ""        # o curto é o que fica na tela com a partida andando
        watch = [(c, self.card(c)[1]) for c in (foe, rival) if c and self.card(c)[1]]
        if bot and len(watch) == 2 and self.cid(rival) in ENTER | WEAR and role == "BOTTOM":
            watch.reverse()                                  # embaixo, quem decide a troca costuma ser o suporte deles
        out["watch"] = [{"champ": c, "text": t[0].upper() + t[1:] + "."} for c, t in watch]
        out["late"] = self.late(stance, edge, them if not mate else "eles", bool(mate), self.growth(role, ours, theirs), role == "JUNGLE")
        return out

    def growth(self, role, ours, theirs):
        """Quanto a sua rota cresce a mais que a deles quando a partida passa dos 35 minutos, pela vitória por duração do OP.GG. None sem dado dos dois lados."""
        lab, sides = self.svc.engine.lab, []
        for team in (ours, theirs):
            got = []
            for r in ("BOTTOM", "UTILITY") if role in ("BOTTOM", "UTILITY") else (role,):
                try:
                    x = lab.spans(r, team.get(r))
                except RuntimeError:
                    x = None
                if x:
                    got.append((x[-1] + x[-2]) / 2 - x[0])
            if not got:
                return None
            sides.append(sum(got) / len(got))
        return sides[0] - sides[1]

    @staticmethod
    def levels(we, them, two, good, bad, jungle=False):
        """Em que níveis você é mais forte e em que níveis eles são, na ordem em que acontecem."""
        be, fill = "são mais fortes" if two else "é mais forte", lambda got, other: sorted({*got, *(n for n in range(2, 11) if n not in other and n - 1 in got and n + 1 in got)})
        good, bad = fill(good, bad), fill(bad, good)               # um nível igual entre dois da mesma pessoa não quebra a frase
        if len(good) == 11:
            return f"{we} {be} em todos os níveis."
        if len(bad) == 11:
            return f"{them} {be} em todos os níveis: {'farme e evite o encontro' if jungle else 'jogue pelo farm e chame o caçador'}."
        sides = sorted(((got, who) for got, who in ((good, we), (bad, them)) if got), key=lambda x: x[0][0])
        if not sides:
            return "Nenhum nível decide sozinho: ganha quem trocar melhor."
        out = f"{sides[0][1]} {be} {spans(sides[0][0])}"
        if len(sides) == 2:
            got, who = sides[1]
            out += f"; {who.replace('Você', 'você').replace('Eles', 'eles')}, {spans(got)}"
        return out + "."

    def lane(self, stance, role, me, foe, mate, rival, good, bad):
        """O que fazer na rota: uma ou duas frases."""
        cid, name, out = self.cid, self.svc.st.champ_name, []
        far = lambda c: self.svc.st.champs.get(c, {}).get("range", 0) >= 450
        if mate:
            helper, carry = (mate, me) if role == "BOTTOM" else (me, mate)
            theirs = rival if role == "BOTTOM" else foe
            if 2 in good:
                out.append("Empurrem a primeira onda e subam ao nível 2 antes deles: a luta é de vocês")
            elif 2 in bad:
                out.append("Não disputem o nível 2: recuem quando eles forem subir primeiro")
            tip = self.card(helper)[2]
            if role == "BOTTOM":
                kind = next((t for t, group in ((f"entre junto quando {name(helper)} segurar alguém", ENTER), (f"bata perto de {name(helper)}: a proteção é sua", GUARD),
                                                (f"deixe {name(helper)} desgastar de longe e entre quando eles estiverem com pouca vida", WEAR)) if cid(helper) in group), "")
                if tip or kind:
                    out.append(f"Com {name(helper)}, {tip}" if tip else kind[0].upper() + kind[1:])
            elif role == "UTILITY" and cid(helper) in ENTER:
                out.append(f"Entre quando {name(carry)} estiver perto para bater junto")
            elif role == "UTILITY" and cid(helper) in GUARD:
                out.append(f"Fique perto de {name(carry)} e guarde a proteção para a entrada deles")
            elif theirs and cid(theirs) in ENTER:
                out.append("Fiquem atrás dos minions e separados, para um avanço não pegar os dois")
        else:
            kit, who = cid(foe), name(foe)
            if stance == "avancado":
                out.append(f"Segure a onda perto da sua torre e castigue cada farm de {who}" if not far(me) and far(foe) else f"Bata em {who} a cada ida ao farm" if far(me) and not far(foe)
                           else f"Dispute cada onda e troque quando {who} gastar a habilidade principal")
            elif stance == "recuado":
                out.append(f"Deixe a onda chegar na sua torre e só troque depois que {who} gastar a habilidade principal")
            else:
                out.append(f"Troque quando {who} errar a habilidade principal e saia antes da resposta")
            if kit in kits.STATIC and (cid(me) in kits.DIVE or cid(me) in kits.ENGAGE):
                out.append(f"{who} não tem fuga: com o caçador por perto, a entrada vira abate")
            elif cid(me) in kits.STATIC and kit in kits.DIVE:
                out.append("Você não tem fuga: deixe visão no rio e jogue do lado em que o seu caçador está")
        return [f"{x}." for x in out[:2]]

    def jungle(self, stance, ours, theirs):
        """Para o caçador: como tratar o outro caçador e qual rota rende mais visita."""
        name = self.svc.st.champ_name
        who = name(theirs["JUNGLE"])
        first = {"avancado": f"Você ganha o encontro com {who} no começo: dispute o rio e a selva deles", "recuado": f"{who} ganha o encontro no começo: evite o rio sem uma rota sua por perto",
                 "parelho": f"O encontro com {who} é parelho: só lute com uma rota sua chegando antes"}[stance]
        best = []
        for lanes, label in ((("TOP",), "do topo"), (("MIDDLE",), "do meio"), (("BOTTOM", "UTILITY"), "de baixo")):
            mine, foes = [ours[r] for r in lanes if r in ours], [theirs[r] for r in lanes if r in theirs]
            if not mine or not foes:
                continue
            hold = [c for c in mine if self.cid(c) in kits.HOLD]
            stuck, slip = [c for c in foes if self.cid(c) in kits.STATIC], [c for c in foes if self.cid(c) in kits.DASH]
            best.append((1.2 * bool(hold) + 1. * bool(stuck) - .7 * (len(slip) == len(foes)), label, hold, stuck))
        best.sort(key=lambda x: -x[0])
        if best and best[0][0] >= 1:
            _, label, hold, stuck = best[0]
            why = join([*([f"{name(hold[0])} prende"] if hold else []), *([f"{name(stuck[0])} não tem fuga"] if stuck else [])])
            return [first + ".", f"A rota mais fácil de visitar é a {label}: {why}."]
        return [first + "."]

    @staticmethod
    def late(stance, edge, them, two, growth=None, jungle=False):
        """Vale a pena esperar ou é melhor decidir cedo? Com a vitória por duração na mão, ela decide. Sem ela, vale a folha."""
        gain = growth * 45 if growth is not None else edge[10] - sum(edge[:6]) / 6
        us, grow = "vocês" if two else "você", "crescem" if two else "cresce"
        if gain >= 1.5:
            return "E com o tempo a vantagem continua: não arrisque à toa." if stance == "avancado" else f"Com o tempo {us} {grow} mais: não precisa forçar cedo."
        if gain <= -1.5:
            return f"Com o tempo {them} também {grow} mais: procure vantagem no resto do mapa." if stance == "recuado" else f"Com o tempo {them} {grow} mais: tente {'abrir vantagem cedo' if jungle else 'resolver a rota antes do nível 9'}."
        return ""
