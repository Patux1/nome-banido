"""Onde o LoL desenha cada peça da tela, para o painel encaixar em cima dela.

As medidas são as do próprio jogo. Os arquivos de interface dele, lidos na versão 16.24, dizem o lugar de cada peça numa tela de projeto: 1600 por 1200 para a barra de habilidades,
a loja e o placar do Tab, e 1920 por 1440 para a tela de carregamento. O tamanho segue a altura da janela, e só a barra segue também a Escala da interface: na escala zero ela sai com
66% do tamanho. Conferido com quadros de uma partida de verdade em 1920 por 1080, na escala zero.
"""
from types import SimpleNamespace as Spot

SMALL = .66                                                # o tamanho da barra na escala zero. Na escala cheia, é 1
KEYS = "QWER"
SLOT, STEP, UP, UP_SIZE = 545, 74, 995, (58, 56)          # o Q, a distância até o W, e o botão de subir habilidade, que aparece em cima de cada uma
BAG = 990, 1196, 1042                                     # a mochila: de onde até onde ela vai, e o alto da moldura
ROW, PITCH = 388, 84.5                                    # o meio da primeira linha do placar, e de uma para a outra
CARD, CARD_STEP, CARD_SIZE, ROWS = 24 - 986.7, 394.7, (336, 613), (36 + 56, 734 + 56)         # as cartas do carregamento: a primeira, contando do meio da tela, a distância, o tamanho e o alto de cada fileira
NAME = 390                                                # o nome do campeão, contando do alto da fileira


def bar(w, h, scale=0.):
    """A barra de baixo: quanto vale um ponto do projeto em pixels, e a conta de um lugar dela. Ela se prende no meio do pé da tela."""
    k = h / 1200 * (SMALL + (1 - SMALL) * max(0., min(1., scale)))
    return k, lambda x, y: (w / 2 + (x - 800) * k, h + (y - 1200) * k)


def raise_button(w, h, key, scale=0.):
    """[x, y, largura, altura] do botão de subir a habilidade."""
    k, at = bar(w, h, scale)
    x, y = at(SLOT + 2 + STEP * KEYS.index(key), UP)
    return [x, y, UP_SIZE[0] * k, UP_SIZE[1] * k]


def bag(w, h, scale=0.):
    """[x, até x, y] do alto da mochila, que é onde fica o ouro."""
    _, at = bar(w, h, scale)
    return [at(BAG[0], 0)[0], at(BAG[1], 0)[0], at(0, BAG[2])[1]]


def board(w, h):
    """[x do meio, y do meio da primeira linha, distância entre as linhas, pixels por ponto] do placar do Tab, que não segue a Escala da interface."""
    k = h / 1200
    return [w / 2, h / 2 + (ROW - 600) * k, PITCH * k, k]


def cards(w, h):
    """As dez cartas do carregamento, por fileira: [[[x, y, largura, altura], ...], [...]]. Elas também não seguem a Escala da interface."""
    k = h / 1440
    return [[[w / 2 + (CARD + CARD_STEP * n) * k, top * k, CARD_SIZE[0] * k, CARD_SIZE[1] * k] for n in range(5)] for top in ROWS]


def names(w, h):
    """A altura dos nomes de campeão nas duas fileiras de cartas, e quanto dá para fugir dela."""
    k = h / 1440
    return Spot(rows=[(top + NAME + 76) * k for top in ROWS], slack=.012 * h, half=CARD_STEP * k / 2)
