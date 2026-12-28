"""Painéis por cima do jogo. Processo separado, só com o tkinter que já vem no Python.

São janelas comuns do Windows, sempre no topo e que deixam o clique passar. Não injeta nada no LoL nem lê memória. Por isso o
jogo precisa estar em "Sem borda" ou "Janela": em tela cheia exclusiva o Windows não desenha nada por cima.

Segurando Tab os painéis destravam: arraste para mover, clique no x para tirar. O menu Painéis traz de volta, e também sai do lugar:
fechado é um botão pequeno, aberto é a lista inteira.
"""
import base64
import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import urllib.request
from ctypes import wintypes

if __package__:
    from . import radar, seal, spots
else:                               # rodando direto, como processo à parte
    import radar
    import seal
    import spots

WIN = sys.platform == "win32"
if WIN:
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    user32.FindWindowW.argtypes, user32.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
    user32.GetClientRect.argtypes, user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p, wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p, wintypes.DWORD]
    gdi32 = ctypes.windll.gdi32
    gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
    gdi32.CreateDIBSection.argtypes, gdi32.CreateDIBSection.restype = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.HANDLE, wintypes.DWORD], wintypes.HBITMAP
    gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes, gdi32.DeleteDC.argtypes = [wintypes.HGDIOBJ], [wintypes.HDC]
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass



class BitmapHead(ctypes.Structure):
    """O cabeçalho de uma imagem do Windows: 32 bits por ponto, com a primeira linha no alto quando a altura é negativa."""
    _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("rest", ctypes.c_uint32 * 6)]


class Blend(ctypes.Structure):
    _fields_ = [(k, ctypes.c_ubyte) for k in ("op", "flags", "alpha", "format")]


KEY = "#010203"                     # cor que o Windows trata como buraco: é por onde o jogo aparece
PHYS, MAGIC = "#D9A074", "#A9A2DD"
NIGHT, LINE, HOT, SUN, INK, DIM, UP, DOWN = "#0D1317", "#2C373E", "#3D1D1C", "#CDB277", "#F1ECDF", "#BDB9AC", "#9FCFE1", "#EBA89F"
TRACK, CHIP, SHADE = "#46535B", "#1D272D", "#05080A"
LEVEL = {2: (UP, "#0B1A20"), 1: ("#4F7C8C", INK), 0: (CHIP, DIM), -1: ("#8C5650", INK), -2: (DOWN, "#240F0D")}      # quem é mais forte em cada nível: azul é você, coral é ele, e a cor cheia é vantagem grande
SOLID = {"builds": .9, "picks": .9, "menu": .92, "rest": .94}                      # os que ficam por cima do cliente ou são de clicar: vidro sempre mais fechado
GAME, CLIENT = "League of Legends (TM) Client", "League of Legends"
OBJ = {"dragao": "#D9935F", "anciao": "#8FC3D6", "barao": "#A48BD6", "arauto": "#B78FCB", "larvas": "#9A86BE", "torre": "#CDB277"}
# nome de cada painel no menu de arrumar, na ordem
NAMES = {"brief": "Resumo", "map": "Minimapa pisca", "tilt": "Aviso de tilt", "cards": "Tier das cartas", "farm": "Farm", "gold": "Ouro", "lane": "Sua rota", "plan": "Próximo passo", "kit": "Sua build", "objs": "Objetivos", "rows": "Rota por rota", "dmg": "Dano deles", "foes": "Feitiços deles", "focus": "Seu treino",
         "pace": "Seu ritmo", "heal": "Cura deles", "up": "Habilidade a subir", "goal": "Falta para o item", "board": "Ouro no placar", "xray": "Raio-X"}
DOCKS = ("up", "goal", "board", "xray")                                # as peças encaixadas na tela do jogo: não são painel, não se arrastam e não pegam clique
ELO = {"IRON": ("Ferro", "#8B7F7A"), "BRONZE": ("Bronze", "#B87B55"), "SILVER": ("Prata", "#A9B6BF"), "GOLD": ("Ouro", "#E0B04E"), "PLATINUM": ("Platina", "#4FB3AE"), "EMERALD": ("Esmeralda", "#34B871"),
       "DIAMOND": ("Diamante", "#7C93F2"), "MASTER": ("Mestre", "#B86BE0"), "GRANDMASTER": ("Grão-Mestre", "#E0605A"), "CHALLENGER": ("Desafiante", "#6CC3F0")}
CLICKS = ("builds", "rest")                                            # os dois que aceitam clique sem segurar nada, e só por cima do cliente
HELP = ("Arraste qualquer um, até este menu.", "Tire no x e coloque de volta aqui.")
SAMPLE = {"rest": {"left": 822, "long": 900, "bad": True, "early": False, "title": "1/9/2. Não entre em outra agora.", "text": "Cabeça quente costuma perder a próxima também. Beba água e volte quando o relógio zerar."},
          "cards": [["S+", 1], ["B", 21], ["A", 9]], "tilt": {"kda": "1/7/2", "title": "Respire.", "text": "Já foi. A próxima vida começa do zero: sem revanche e sem pressa."},
          "brief": {"title": "Jogue avançado", "stance": "avancado", "me": [21, 89], "foe": [222, 117], "cells": [0, 2, 2, 1, 1, 2, 1, 0, 0, -1, -1], "level": 1, "say": "Você e Leona são mais fortes do nível 2 ao 7; eles, do nível 10 em diante.",
                    "do": "Empurrem a primeira onda e subam ao nível 2 antes deles: a luta é de vocês. Com Leona, bata em quem ela prender: a marca dela dá mais dano.",
                    "short": "Empurrem a primeira onda e subam ao nível 2 antes deles: a luta é de vocês.", "watch": [[117, "A transformação: espere ela gastar antes de entrar."]], "late": "", "fresh": True},
          "t": 1330, "farm": {"cs": 64, "goal": 73, "exact": False, "pm": 6.2, "diff": -9, "ready": True}, "gold": {"team": 1850, "ours": 14200, "theirs": 12350, "lane": -300, "foe": "Zed"},
          "lane": {"me": 103, "foe": 238, "name": "Zed", "rows": [["Farm", 64, 71], ["Ouro em itens", 3100, 3400], ["Nível", 9, 10], ["Abates", 3, 2]]},
          "picks": [{"champ": 103, "name": "Ahri", "score": 74, "why": "54,5% contra Zed"}, {"champ": 61, "name": "Orianna", "score": 66, "why": "você venceu 4 de 6 com ela"},
                    {"champ": 90, "name": "Malzahar", "score": 61, "why": "22 mil de maestria"}],
          "builds": {"champ": 0, "name": "Ahri", "rows": [{"id": "medida", "title": "Sob medida", "rune": "Eletrocutar", "key": 8112, "items": [6655, 4645, 3157], "wr": .531, "path": .571, "on": False},
                     {"id": "popular", "title": "Mais popular", "rune": "Eletrocutar", "key": 8112, "items": [6655, 4645, 3089], "wr": .508, "path": .543, "on": True},
                     {"id": "vence", "title": "Maior taxa de vitória", "rune": "Cometa Arcano", "key": 8229, "items": [3118, 4645, 3157], "wr": .524, "path": .617, "on": False}], "ids": [14, 4]},
          "plan": {"skill": {"key": "Q", "free": True}, "item": {"list": [{"id": 4645, "name": "Chama Sombria", "miss": 640, "cost": 3200}]}},
          "kit": {"items": [[6655, True], [4645, True], [3157, False], [3089, False], [3135, False], [3165, False]], "boots": [3020, True],
                  "spare": [{"champ": 238, "who": "Se Zed ficar forte", "item": 3157, "name": "Ampulheta de Zhonya"}, {"champ": 16, "who": "Se Soraka ficar forte", "item": 3165, "name": "Morellonomicon"},
                            {"champ": 86, "who": "Se Garen ficar forte", "item": 3135, "name": "Cajado do Vazio"}]},
          "focus": {"title": "Farmar mais até os 14 minutos", "aim": "pelo menos 7,5 por minuto"},
          "pace": [["Farm por minuto", 7.4, 6.8, 1, False], ["Ouro por minuto", 402, 390, 0, False], ["Participação", 41, 52, 0, True], ["Visão por minuto", .7, .6, 1, False]],
          "heal": {"rows": [{"champ": 16, "name": "Soraka", "text": "cura muito o time", "items": []}, {"champ": 86, "name": "Garen", "text": "12% de roubo de vida", "items": [3072]}], "cut": "Ninguém do seu time tem corta-cura.", "ok": False},
          "objs": {"next": [{"key": "dragao", "name": "Dragão", "at": 1412, "wait": 300}, {"key": "barao", "name": "Barão", "at": 1650, "wait": 360}], "down": [], "buff": {"key": "barao", "name": "Barão", "ours": True, "until": 1470, "long": 180, "holders": 4}, "drakes": [2, 1]},
          "rows": [{"a": a, "b": b, "x": x, "y": y, "d": d, "me": m} for a, b, x, y, d, m in (("Darius", "Garen", 122, 86, -500, False), ("Vi", "Lee Sin", 254, 64, 800, False), ("Ahri", "Zed", 103, 238, 650, True),
                                                                        ("Jinx", "Caitlyn", 222, 51, -1450, False), ("Lulu", "Soraka", 117, 16, 0, False))],
          "dmg": {"mix": [62, 31, 7], "hold": [43, 31]},
          "foes": [{"champ": c, "name": n, "spells": s, "ult": u} for c, n, s, u in ((86, "Garen", [[4, 300], [14, 180]], "120/100/80"), (64, "Lee Sin", [[4, 300], [11, 90]], "110/85/60"),
                                                                       (238, "Zed", [[4, 300], [14, 180]], "120/110/100"), (51, "Caitlyn", [[4, 300], [7, 240]], "90/75/60"), (16, "Soraka", [[4, 300], [3, 240]], "150/135/120"))]}
clock = lambda s: f"{max(0, int(s)) // 60}:{max(0, int(s)) % 60:02d}"


def signed(n):
    return ("+" if n > 0 else "−" if n < 0 else "") + f"{abs(n):,}".replace(",", ".")


def tone(v):
    return UP if v > 0 else DOWN if v < 0 else INK


class Panel:
    """Um painel são duas janelas no mesmo lugar. A de baixo é o vidro: só a cor de fundo, com a transparência que você escolheu.
    A de cima é o conteúdo, com o fundo recortado: assim o jogo aparece por trás e o texto continua firme."""
    def __init__(self, app, name, w, h, default):
        self.app, self.name, self.w, self.h, self.default = app, name, int(w * app.k), int(h * app.k), default
        self.plain = (w, h)                                                       # o tamanho no projeto, antes da escala
        self.glass, self.win = self.pane(NIGHT) if WIN else None, self.pane(KEY if WIN else NIGHT)       # só o Windows sabe recortar uma cor
        self.panes = [p for p in (self.glass, self.win) if p]
        try:
            if WIN:
                self.win.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        self.cv = tk.Canvas(self.win, width=self.w, height=self.h, bg=KEY if WIN else NIGHT, highlightthickness=0)
        self.cv.pack()
        self.shown, self.through, self.pos, self.last, self.raised, self.grab, self.moved = False, None, None, None, 0, None, False
        self.tries = 0                                                            # quantas vezes ainda conferir se a janela ficou onde mandaram
        self.asked, self.settled, self.hover, self.veil = None, 0, False, None      # onde mandaram ele ficar, quando você soltou, se o mouse está em cima e o quanto o vidro cobre

    def pane(self, color):
        win = tk.Toplevel(self.app.root, bg=color)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        for event, do in (("<Button-1>", self.press), ("<B1-Motion>", self.drag), ("<ButtonRelease-1>", self.drop)):
            win.bind(event, do)
        return win

    def feel(self):
        """O mouse está em cima? É pela posição, porque o que é recortado na janela de cima não avisa. Com o Tab apertado, aparece o x."""
        x, y = self.win.winfo_pointerxy() if self.app.loose else (-1, -1)
        on = bool(self.app.loose and self.pos and self.pos[0] <= x < self.pos[0] + self.w and self.pos[1] <= y < self.pos[1] + self.h)
        if on != self.hover:
            self.hover = on
            for p in self.panes:
                p.config(cursor=self.HAND if on else "")

    def cover(self):
        """Acerta a transparência do vidro. Lista de clicar é sempre mais fechada."""
        a = max(SOLID.get(self.name, 0), 1 - self.app.clear / 100, .05)          # nunca zero: com zero, o Windows deixa o clique passar
        if a != self.veil:
            self.veil = a
            try:
                (self.glass or self.win).attributes("-alpha", a if WIN else max(a, .5))
            except tk.TclError:
                pass

    def at(self, x, y, size=True):
        self.tries = 8
        for p in self.panes:
            p.geometry(f"{self.w}x{self.h}+{x}+{y}" if size else f"+{x}+{y}")

    def hold(self):
        """Quando o tamanho muda, o Windows às vezes devolve a janela para o lugar antigo. Confere onde ela ficou e, se não foi no lugar certo, põe de novo."""
        if self.tries and self.pos and not self.grab and any([p.winfo_x(), p.winfo_y()] != self.pos for p in self.panes):
            left = self.tries - 1
            self.at(*self.pos)
            self.tries = left                             # um gerenciador de janelas que teima não prende a gente aqui

    def press(self, e):
        self.grab, self.moved = (e.x, e.y), False
        x, y = e.x / self.app.k, e.y / self.app.k
        if self.app.loose:
            if x >= self.w / self.app.k - 28 and y <= 28 and self.name in NAMES:       # o x do canto
                self.grab = None
                self.app.put(self.name, False)
        elif self.name == "builds":
            self.app.choose(x, y)
        elif self.name == "rest" and x >= self.w / self.app.k - 30 and y <= 30:
            self.app.unrest()

    def drag(self, e):
        if self.app.loose and self.grab:
            self.moved = True
            self.pos = [self.win.winfo_x() + e.x - self.grab[0], self.win.winfo_y() + e.y - self.grab[1]]
            self.at(*self.pos, size=False)

    def drop(self, _):
        if self.moved and self.pos:
            self.settled = time.time()                    # o app leva um instante para saber: até lá, ninguém puxa ele de volta
            self.app.send("/api/hud", {"pos": {self.name: self.pos}})
        self.grab, self.moved = None, False

    HAND = "fleur"                       # o cursor quando dá para arrastar
    airy = None                          # a camada que nunca pega clique, nem com o Tab apertado

    def click_through(self, on):
        if not WIN or self.through == on:
            return
        for p in self.panes:
            p.update_idletasks()
            hwnd = int(p.wm_frame(), 16)
            style = user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80 | 0x8000000     # layered, sem botão na barra, nunca pega foco
            user32.SetWindowLongW(hwnd, -20, style | 0x20 if on or p is self.airy else style & ~0x20)
        self.through = on

    def settle(self, pos):
        """Põe a janela no lugar que você escolheu, ou no de costume."""
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        want = list(pos or self.default(sw, sh))
        if not self.shown or want != self.asked and not self.grab and time.time() - self.settled > 3:
            self.asked, (x, y) = want, want
            # com mais de um monitor, a posição que você escolheu pode ser fora da tela principal, e tudo bem. Na principal, ele não passa da beirada
            away = pos and WIN and not (0 <= x < sw and 0 <= y < sh)
            self.pos = [x, y] if away else [max(0, min(sw - self.w, x)), max(0, min(sh - self.h, y))]
            self.at(*self.pos)

    def show(self, on, pos):
        if on:
            self.settle(pos)
            self.hold()
            self.cover()
            self.click_through(not self.app.loose and self.name not in CLICKS)          # antes de aparecer: assim ele nunca tira o foco do jogo
            if not self.shown:
                for p in self.panes:
                    p.deiconify()
                self.win.update_idletasks()
            self.feel()
            if WIN and (not self.shown or time.time() - self.raised > 1 and not self.app.data.get("load")):          # o jogo às vezes passa por cima; reafirmar uma vez por segundo basta. No carregamento, quem fica na frente é o raio-x
                self.raised = time.time()
                top = int(self.win.wm_frame(), 16)
                user32.SetWindowPos(top, -1, 0, 0, 0, 0, 0x13)
                user32.SetWindowPos(int(self.glass.wm_frame(), 16), top, 0, 0, 0, 0, 0x13)       # o vidro logo atrás do texto: nunca passa na frente, nem por um instante
        elif self.shown:
            for p in reversed(self.panes):
                p.withdraw()
            self.hover = False
        self.shown = on

    def resize(self, h, w=None):
        h, w = int(h * self.app.k), int(w * self.app.k) if w else self.w
        if (h, w) != (self.h, self.w):
            self.h, self.w = h, w
            self.asked = None                                 # cresceu: confere de novo se ainda cabe na tela
            self.cv.config(height=h, width=w)
            if self.shown:
                for p in self.panes:
                    p.geometry(f"{self.w}x{h}")

    def scaled(self):
        """A escala mudou: volta para o tamanho do projeto na escala nova e se desenha de novo no próximo passo."""
        self.last = self.asked = None
        self.resize(self.plain[1], self.plain[0])

    def paint(self, data, draw, size=None, hot=False):
        close, shade = self.app.loose and self.hover and self.name in NAMES, self.app.clear > 45
        key = json.dumps([data, self.app.loose, self.app.fresh, hot, close, shade])
        if key == self.last:
            return
        self.last = key
        if size:
            self.resize(size)
        self.cv.delete("all")
        (self.glass or self.cv).config(bg=HOT if hot else NIGHT)
        self.app.shade = shade and self.name not in SOLID             # quanto mais transparente, mais o texto precisa de sombra
        draw(self.cv, data)
        k = self.app.k
        if self.app.loose or hot:
            self.cv.create_rectangle(0, 0, self.w - 1, self.h - 1, outline=SUN if self.app.loose else DOWN)
        if close:
            w = self.w / k
            self.cv.create_rectangle((w - 24) * k, 4 * k, (w - 4) * k, 24 * k, fill=NIGHT, outline=DOWN)
            for a, b in ((-4, 4), (4, -4)):
                self.cv.create_line((w - 14 - 4) * k, (14 + a) * k, (w - 14 + 4) * k, (14 + b) * k, fill=DOWN, width=1.6 * k)


class Menu(Panel):
    """O menu de arrumar, que só existe com o Tab apertado. Fechado é um botão pequeno; clicou, abre a lista. Arrastou, muda de lugar.
    O que fica guardado é o lugar do botão: a lista abre em volta dele, para baixo, ou para cima quando ele está no pé da tela."""
    LIST = 8 + 30 * ((len(NAMES) + 1) // 2)                       # a altura dos botões da lista
    SHUT, WIDE, HEAD, TALL, HAND = 118, 312, 30, 30 + LIST + 46, "hand2"

    def __init__(self, app, default):
        super().__init__(app, "menu", self.SHUT, self.HEAD, default)
        self.spot, self.open, self.up = None, False, False       # o lugar do botão, se a lista está aberta e se ela abre para cima

    def settle(self, pos):
        if self.grab:                                             # no meio do arraste, quem manda é a sua mão
            return
        k, sw, sh = self.app.k, self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        if self.spot is None or time.time() - self.settled > 3:
            self.spot = list(pos or self.default(sw, sh))
        (x, y), home = self.spot, 0 <= self.spot[0] < sw and 0 <= self.spot[1] < sh
        if home or not WIN:                                       # no monitor principal nunca some pela beirada. Nos outros, fica onde você pôs
            x, y = max(0, min(sw - self.SHUT * k, x)), max(0, min(sh - self.HEAD * k, y))
        self.up = home and y + self.TALL * k > sh and y + self.HEAD * k > self.TALL * k
        w, h = (self.WIDE, self.TALL) if self.open else (self.SHUT, self.HEAD)
        if self.open:
            x -= (self.WIDE - self.SHUT) / 2 * k
            x, y = max(0, min(sw - self.WIDE * k, x)) if home else x, y - (self.TALL - self.HEAD) * k if self.up else y
        now, size = [int(x), int(y)], (int(w * k), int(h * k))
        if now != self.pos or size != (self.w, self.h) or not self.shown:
            self.pos, (self.w, self.h) = now, size
            self.cv.config(width=self.w, height=self.h)
            self.at(*now)

    def press(self, e):
        self.grab, self.moved = (e.x, e.y), False

    def drag(self, e):
        if not self.grab or not self.moved and abs(e.x - self.grab[0]) + abs(e.y - self.grab[1]) < 6 * self.app.k:
            return                                                # mão que treme no clique não é arraste
        super().drag(e)
        if self.moved:
            k = self.app.k
            self.spot = [int(self.pos[0] + (self.WIDE - self.SHUT) / 2 * k * self.open), int(self.pos[1] + (self.TALL - self.HEAD) * k * (self.up and self.open))]

    def drop(self, e):
        if self.moved:
            self.settled = time.time()
            self.app.send("/api/hud", {"pos": {self.name: self.spot}})
        elif self.grab:
            x, y, list_at = e.x / self.app.k, e.y / self.app.k, 0 if self.up else self.HEAD
            if self.open and 0 <= y - list_at < self.TALL - self.HEAD:
                self.app.toggle(x, y - list_at)
            else:
                self.app.unfold(not self.open)
        self.grab, self.moved = None, False


class Ring(Panel):
    """O minimapa piscando: uma moldura em volta e um véu leve por cima, que acendem juntos por um instante. O miolo é um buraco, então dá para ver e clicar no mapa
    por dentro dela. Com o Tab apertado ela fica acesa, sai do lugar no arraste e muda de tamanho pelo canto."""
    GRIP, LONG, BEAT, VEIL = 26, 1.6, .2, .17                 # o canto de puxar, quanto dura, cada acende e apaga, e o quanto o véu cobre. São 2,5 piscadas por segundo: mais de 3 faz mal para quem tem fotossensibilidade

    def __init__(self, app):
        super().__init__(app, "map", 200, 200, lambda w, h: (0, 0))
        self.box, self.area, self.flip, self.sizing, self.turn, self.lit = None, None, False, False, None, -9.
        if self.glass:
            self.glass.config(bg=SUN)
            self.airy = self.glass

    @property
    def edge(self):
        """A grossura da moldura, que fica do lado de fora do mapa."""
        return max(4, round((self.area[3] if self.area else 1080) * .0055))

    def cover(self):
        since = time.time() - self.lit
        on = self.app.loose or since < self.LONG and int(since / self.BEAT) % 2 == 0
        a = (1. if on else 0., self.VEIL if on and not self.app.loose else 0.)        # com o Tab, sem véu
        if a != self.veil:
            self.veil = a
            try:
                self.win.attributes("-alpha", a[0])
                if self.glass:
                    self.glass.attributes("-alpha", a[1])
            except tk.TclError:
                pass

    def fits(self):
        """O lugar e o tamanho da janela, com a moldura por fora do mapa."""
        x, y, s = self.box
        return [x - self.edge, y - self.edge], s + 2 * self.edge

    def settle(self, _):
        if self.grab or not self.box:
            return
        now, side = self.fits()
        if now != self.pos or side != self.w or not self.shown:
            self.pos, self.w, self.h = now, side, side
            self.cv.config(width=side, height=side)
            self.at(*now)

    def beat(self, area, m, t, on):
        """Um passo: decide se é hora de piscar e acerta o lugar. `area` é onde o jogo está na tela, `t` é o relógio da partida."""
        every, now = m.get("every") or 0, time.time()
        turn = int((t or 0) // every) if every else None
        if turn != self.turn:
            if turn and self.turn is not None and turn == self.turn + 1:                 # o relógio pulou, como quando você reconecta: não é hora
                self.lit = now
            self.turn = turn
        show = bool(on and area and every and (self.app.loose or now - self.lit < self.LONG))
        if show and not self.grab and now - self.settled > 3:
            self.area, self.flip = area, bool(m.get("flip"))
            x, y, s = radar.spot(area[2], area[3], m.get("scale") or 0., self.flip, m.get("place"))
            self.box = [area[0] + x, area[1] + y, s]
        self.show(show, None)
        if show:
            key = (self.w, self.app.loose, self.flip)
            if key != self.last:
                self.last = key
                self.draw()

    def draw(self):
        cv, w, e = self.cv, self.w, self.edge
        cv.delete("all")
        for n, color in enumerate((SHADE, *[SUN] * (e - 2), SHADE)):                      # um fio escuro de cada lado: aparece em cima de qualquer coisa
            cv.create_rectangle(n, n, w - 1 - n, w - 1 - n, outline=color)
        if self.app.loose:
            g, far = self.GRIP, w - self.GRIP if self.flip else 0
            cv.create_rectangle(far, 0, far + g - 1, g - 1, fill=SUN, outline=SHADE)
            a, b = (far + g - 7, far + 7) if self.flip else (far + 7, far + g - 7)
            cv.create_line(a, 7, b, g - 7, fill=NIGHT, width=2, arrow="both", arrowshape=(6, 6, 3))

    def feel(self):
        if self.app.loose != self.hover:
            self.hover = self.app.loose
            self.win.config(cursor=self.HAND if self.hover else "")

    def press(self, e):
        self.grab, self.moved = (e.x, e.y), False
        self.sizing = e.y <= self.GRIP and (e.x >= self.w - self.GRIP if self.flip else e.x <= self.GRIP)

    def drag(self, e):
        if not self.app.loose or not self.grab or not self.box:
            return
        self.moved = True
        x, y, s = self.box
        if self.sizing:                                              # o canto de fora, embaixo, fica parado: é nele que o mapa encosta
            px, py = self.win.winfo_x() + e.x, self.win.winfo_y() + e.y
            new = int(max(80, min(self.area[3] * .8, ((px - x if self.flip else x + s - px) + (y + s - py)) / 2)))
            self.box = [x if self.flip else x + s - new, y + s - new, new]
        else:
            self.box = [self.win.winfo_x() + e.x - self.grab[0] + self.edge, self.win.winfo_y() + e.y - self.grab[1] + self.edge, s]
        self.pos, self.w = self.fits()
        self.h = self.w
        self.cv.config(width=self.w, height=self.h)
        self.at(*self.pos)
        self.draw()

    def drop(self, _):
        if self.moved and self.box and self.area:
            self.settled = time.time()
            (x, y, s), (ax, ay, w, h) = self.box, self.area
            self.app.send("/api/hud", {"map": radar.place(w, h, x - ax, y - ay, s, self.flip)})
        self.grab, self.moved, self.sizing = None, False, False


class Tag:
    """O selo com o tier, na beirada de cima de uma carta do jogo. Nunca pega clique, nem com o Tab apertado: embaixo dele tem uma carta para você escolher.
    A janela é uma imagem com transparência por ponto, que o Windows põe na tela direto. Onde isso não existe, ou se ele recusar, a imagem vai sobre um fundo escuro."""
    def __init__(self, app):
        self.app, self.win, self.pic, self.shown, self.pos, self.size, self.last, self.raised, self.flat = app, None, None, False, None, None, None, 0, not WIN

    def pane(self):
        """A janela nasce só quando a primeira carta aparece: quase toda partida passa sem nenhuma."""
        self.win = tk.Toplevel(self.app.root, bg=NIGHT)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.pic = tk.Label(self.win, bg=NIGHT, bd=0, highlightthickness=0)
        self.pic.pack()

    def hwnd(self):
        self.win.update_idletasks()
        return int(self.win.wm_frame(), 16)

    def pour(self, w, h, px):
        """Entrega a imagem ao Windows. False: ele não quis."""
        hwnd = self.hwnd()
        user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80 | 0x20 | 0x8000000)           # por pontos, fora da barra, o clique passa e nunca pega foco
        head, bits = BitmapHead(40, w, -h, 1, 32), ctypes.c_void_p()
        dc = gdi32.CreateCompatibleDC(None)
        bmp = gdi32.CreateDIBSection(dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
        try:
            if not bmp or not bits.value:
                return False
            swap = bytearray(px)                                      # o Windows guarda azul, verde e vermelho
            swap[0::4], swap[2::4] = px[2::4], px[0::4]
            ctypes.memmove(bits, bytes(swap), len(swap))
            was = gdi32.SelectObject(dc, bmp)
            size, zero, how = wintypes.SIZE(w, h), wintypes.POINT(0, 0), Blend(0, 0, 255, 1)
            ok = user32.UpdateLayeredWindow(hwnd, None, None, ctypes.byref(size), dc, ctypes.byref(zero), 0, ctypes.byref(how), 2)
            gdi32.SelectObject(dc, was)
            return bool(ok)
        finally:
            if bmp:
                gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(dc)

    def mark(self, c, look="losango"):
        """`c` é a carta: {id, tier, place, of, x, y, w, h, lift}, com o meio da beirada de cima, a largura dela e a altura do jogo. Número negativo é item. None esconde."""
        if not c:
            if self.shown:
                self.win.withdraw()
                self.shown = False
            return
        if not self.win:
            self.pane()
        what = c.get("tier"), look, c["h"], c.get("w"), c.get("place"), c.get("of"), (c.get("id") or 0) < 0, c.get("lift") or 0
        w, h, px, mx, my = self.app.seals.picture(*what)
        pos, key = (round(c["x"]) - mx, round(c["y"]) - my), what
        if pos != self.pos or (w, h) != self.size:
            self.win.geometry(f"{w}x{h}+{pos[0]}+{pos[1]}")
        if key != self.last or not self.shown:                        # escondida e de volta, o Windows pode ter jogado a imagem fora
            if not self.flat and not self.pour(w, h, px):
                self.flat = True
                hwnd = self.hwnd()
                user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) & ~0x80000)
            if self.flat:
                self.image = tk.PhotoImage(master=self.app.root, data=base64.b64encode(seal.png(w, h, seal.straight(px))))
                self.pic.config(image=self.image)
        self.pos, self.size, self.last = pos, (w, h), key
        if not self.shown:
            self.win.deiconify()
            self.win.update_idletasks()
        if WIN and (not self.shown or time.time() - self.raised > 1):
            self.raised = time.time()
            user32.SetWindowPos(self.hwnd(), -1, 0, 0, 0, 0, 0x13)
        self.shown = True


class Dock:
    """Uma peça encaixada na tela do jogo: fica onde o LoL desenha a barra, o placar do Tab ou as cartas do carregamento (spots.py). Nunca pega clique, nem com o Tab apertado: embaixo dela
    tem coisa do jogo para você clicar."""
    def __init__(self, app):
        self.app, self.win, self.cv, self.shown, self.box, self.last, self.raised = app, None, None, False, None, None, 0

    def pane(self):
        """A janela nasce na primeira vez que a peça aparece."""
        self.win = tk.Toplevel(self.app.root, bg=KEY)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            if WIN:
                self.win.attributes("-transparentcolor", KEY)
                self.win.attributes("-alpha", .95)
        except tk.TclError:
            pass
        self.cv = tk.Canvas(self.win, bg=KEY, highlightthickness=0)
        self.cv.pack()

    def hwnd(self):
        self.win.update_idletasks()
        return int(self.win.wm_frame(), 16)

    def show(self, box, data=None, draw=None):
        """`box` é [x, y, largura, altura] na tela. None esconde."""
        if not box:
            if self.shown:
                self.win.withdraw()
                self.shown = False
            return
        if not self.win:
            self.pane()
        box, key = [round(v) for v in box], None
        if box != self.box:
            self.win.geometry(f"{box[2]}x{box[3]}+{box[0]}+{box[1]}")
            self.cv.config(width=box[2], height=box[3])
        key = json.dumps([data, box[2:], self.app.size, self.app.fresh])
        if key != self.last:
            self.cv.delete("all")
            self.app.shade = False                                # toda letra daqui tem uma placa atrás
            draw(self.cv, data, box[2], box[3])
        self.box, self.last = box, key
        if not self.shown:
            if WIN:
                hwnd = self.hwnd()
                user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80 | 0x20 | 0x8000000)
            self.win.deiconify()
            self.win.update_idletasks()
        if WIN and (not self.shown or time.time() - self.raised > 1):
            self.raised = time.time()
            user32.SetWindowPos(self.hwnd(), -1, 0, 0, 0, 0, 0x13)
        self.shown = True


class Overlay:
    def __init__(self, url):
        self.url, self.edit, self.loose, self.lost, self.data, self.fresh = url, False, False, 0, {}, 0
        self.clear, self.shade = 34, False                    # transparência do vidro, em %, e se o texto leva sombra
        self.root = tk.Tk()
        self.root.withdraw()
        have = set(tkfont.families())
        fam = next((f for f in ("Segoe UI Variable Display", "Segoe UI", "Open Sans", "DejaVu Sans") if f in have), "TkDefaultFont")
        self.fam, self.rulers, self.pics, self.asked, self.arrived, self.wanted = fam, {}, {}, set(), queue.Queue(), queue.Queue()
        self.dpi, self.size = self.root.winfo_fpixels("1i") / 96, 100          # a escala do Windows, e o tamanho que você escolheu, em %
        self.k, self.f = self.dpi, self.fonts()
        left, right = lambda y: lambda w, h: (int(w * .012), int(h * .4 + y * self.k)), lambda y, size: lambda w, h: (int(w * .988 - size * self.k), int(h * .14 + y * self.k))
        self.seals, self.tags = seal.Seals(), [Tag(self) for _ in range(5)]          # quase sempre são três cartas, e com o Maestro Jhin são quatro
        self.ring, self.fields = Ring(self), {}                      # a moldura do minimapa, e onde o jogo e o cliente estão na tela
        self.panels = {
            "brief": Panel(self, "brief", 330, 170, lambda w, h: (int(w * .012), int(h * (.012 if self.data.get("load") else .03)))),          # no carregamento, um pouco mais alto, para não encostar no raio-x
            "tilt": Panel(self, "tilt", 330, 86, lambda w, h: (int((w - 330 * self.k) / 2), int(h * .2))),              # no meio e no alto: só aparece com a tela cinza
            "farm": Panel(self, "farm", 236, 84, left(0)), "gold": Panel(self, "gold", 236, 104, left(92)), "plan": Panel(self, "plan", 236, 66, left(204)),
            "lane": Panel(self, "lane", 236, 128, left(278)), "rows": Panel(self, "rows", 250, 154, left(-162)), "focus": Panel(self, "focus", 250, 54, left(-224)),
            "objs": Panel(self, "objs", 216, 64, right(0, 216)), "dmg": Panel(self, "dmg", 216, 82, self.under(216, "objs")), "foes": Panel(self, "foes", 262, 190, self.under(262, "objs", "dmg")),
            "kit": Panel(self, "kit", 262, 170, self.under(262, "objs", "dmg", "foes")),
            "pace": Panel(self, "pace", 250, 122, lambda w, h: (int(w / 2 - .537 * h), int(h * .654))),                       # os dois logo abaixo do placar do Tab
            "heal": Panel(self, "heal", 300, 96, lambda w, h: (int(w / 2 - .537 * h + 258 * self.k), int(h * .654))),
            "builds": Panel(self, "builds", 344, 200, lambda w, h: (int(w * .012), int(h * .06))), "picks": Panel(self, "picks", 320, 166, lambda w, h: (int(w * .012), int(h * .06))),
            "rest": Panel(self, "rest", 372, 92, self.by_button),
            "menu": Menu(self, lambda w, h: (int(w / 2 + .165 * h), int(h * .012)))}               # no alto, do lado dos relógios que o próprio jogo mostra com o Tab
        self.docks = {name: Dock(self) for name in DOCKS}
        self.behind_since, self.flash, self.near, self.mine, self.ahead = None, 0, {}, {}, ""
        self.folded, self.busy, self.whose, self.sad = False, None, None, ""
        for _ in range(4):
            threading.Thread(target=self.load, daemon=True).start()
        self.root.after(50, self.poll)
        self.root.after(80, self.tick)

    def fonts(self):
        """As letras no tamanho escolhido. A escala do Windows já entra sozinha, porque o tamanho delas é em pontos."""
        return {name: (self.fam, max(6, round(pt * self.size / 100)), *style) for name, pt, *style in (("huge", 20, "bold"), ("big", 16, "bold"), ("mid", 12, "bold"), ("small", 10), ("bold", 10, "bold"), ("tiny", 9))}

    def rescale(self, size):
        """O tamanho dos painéis mudou em Ajustes. Tudo é desenhado multiplicado por k, então basta trocar ele, as letras e o tamanho das janelas."""
        self.size, self.k = size, self.dpi * size / 100
        self.f = self.fonts()
        self.rulers.clear()
        for p in self.panels.values():
            p.scaled()
        self.ring.last = None

    def under(self, size, *names):
        """Logo abaixo de outros painéis da direita, que mudam de altura no meio da partida."""
        def spot(w, h):
            y = int(h * .14)
            for n in names:
                p = self.panels[n]
                if p.shown and not (self.data.get("pos") or {}).get(n):
                    y += p.h + int(8 * self.k)
            return int(w * .988 - size * self.k), y
        return spot

    # --- conversa com o app -----------------------------------------------------------------
    def fetch(self, path, body=None, timeout=2, raw=False):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode() if body is not None else None, {"X-Fita": "1", "Content-Type": "application/json"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
            return r.read() if raw else json.loads(r.read())

    def send(self, path, body):
        """Manda sem travar o desenho."""
        def go():
            try:
                self.fetch(path, body)
            except (OSError, ValueError):
                pass
        threading.Thread(target=go, daemon=True).start()

    def poll(self):
        try:
            self.data, self.lost = self.fetch("/api/overlay"), 0
        except (OSError, ValueError):
            self.lost += 1
            if self.lost > 12:                       # o app fechou: vai junto
                self.root.destroy()
                return
        self.root.after(300 if self.data.get("chaos") or self.data.get("up") else 800, self.poll)       # no ARAM: Desordem o selo tem que chegar junto com a carta, e a moldura da habilidade tem que sair junto com o ponto

    def load(self):
        """Busca os ícones em segundo plano. Quem cria a imagem é a janela, na vez dela."""
        while True:
            key = self.wanted.get()
            try:
                self.arrived.put((key, self.fetch(f"/img/{key[0]}/{key[1]}/{key[2]}.png", timeout=15, raw=True)))
            except (OSError, ValueError):
                self.arrived.put((key, None))

    def icon(self, cv, x, y, kind, key, size, off=False):
        """Um ícone com o canto de cima em (x, y). Enquanto não chega, fica o espaço dele."""
        px = round(size * self.k)
        at = (kind, key, px)
        if self.pics.get(at):
            cv.create_image(x * self.k, y * self.k, image=self.pics[at], anchor="nw")
            return
        if at not in self.asked and key:
            self.asked.add(at)
            self.wanted.put(at)
        cv.create_rectangle(x * self.k, y * self.k, (x + size) * self.k, (y + size) * self.k, fill=CHIP, outline=LINE)

    # --- quem aparece -------------------------------------------------------------------------------
    def front(self):
        """Que janela está na frente: o jogo, o cliente ou outra coisa. Clicar num painel não conta como sair do jogo."""
        if not WIN:
            return GAME if self.data.get("playing") else CLIENT
        hwnd, owner = user32.GetForegroundWindow(), wintypes.DWORD()
        if hwnd and not any(p.grab for p in (*self.panels.values(), self.ring)):                 # nada some no meio de um arraste, nem no meio de uma troca de janela
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value != os.getpid():
                buf = ctypes.create_unicode_buffer(80)
                user32.GetWindowTextW(hwnd, buf, 80)
                self.ahead = buf.value
        return self.ahead

    def ground(self, title=GAME):
        """Onde o jogo, ou o cliente, está desenhado na tela: [x, y, largura, altura]. Sem ele aberto, vale a tela inteira, para dar para ajeitar antes."""
        whole = [0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()]
        if not WIN:
            return whole
        at, box = self.fields.get(title, (0., None))
        if time.time() - at > 1.5:
            hwnd, r, p = user32.FindWindowW(None, title), wintypes.RECT(), wintypes.POINT(0, 0)
            box = None
            if hwnd and user32.GetClientRect(hwnd, ctypes.byref(r)) and user32.ClientToScreen(hwnd, ctypes.byref(p)) and r.right > 300 and r.bottom > 300:
                box = [p.x, p.y, r.right, r.bottom]
            self.fields[title] = time.time(), box
        return box or (whole if self.edit else None)

    def pretend(self):
        """Três selos de mentira onde as cartas ficariam, para você ver como é sem abrir uma partida."""
        x, y, w, h = self.ground() or [0, 0, 1920, 1080]
        return [{"tier": t, "place": p, "of": 47, "x": x + w / 2 + (n - 1) * .341 * h, "y": y + .181 * h, "w": round(.293 * h), "h": h} for n, (t, p) in enumerate(SAMPLE["cards"])]

    def by_button(self, sw, sh):
        """O lugar da pausa: em cima do botão de jogar de novo, que fica no pé do cliente, no meio do que sobra da barra de amigos."""
        x, y, w, h = self.ground(CLIENT) or [0, 0, sw, sh]
        p = self.panels["rest"]
        return int(x + (w * .824 - p.w) / 2), int(y + h * .865 - p.h)

    @staticmethod
    def held(key):
        return bool(WIN and user32.GetAsyncKeyState(key) & 0x8000)

    def off_track(self, name, src):
        """Farm e ouro só aparecem quando saem do normal, e só somem quando voltam de verdade: assim não piscam."""
        v = src[name]
        far = abs(v["diff"]) / 5 if name == "farm" else max(abs(v["team"]) / 1000, abs(v.get("lane") or 0) / 500)
        self.near[name] = far >= (.5 if self.near.get(name) else 1)
        return self.near[name]

    def tick(self):
        """Um passo do desenho. Se um painel der erro, conta uma vez no arquivo de mensagens e segue: os outros não podem sumir junto."""
        try:
            self.step()
        except tk.TclError:                                          # a janela está fechando
            pass
        except Exception as e:
            if str(e) != self.sad:
                self.sad = str(e)
                traceback.print_exc()
        self.root.after(60 if self.loose else 90, self.tick)

    def step(self):
        d, o = self.data, dict(self.data.get("opts", {}), **{k: v for k, (v, at) in self.mine.items() if time.time() - at < 2})
        try:
            while True:
                key, raw = self.arrived.get_nowait()
                if raw:
                    self.pics[key] = tk.PhotoImage(master=self.root, data=base64.b64encode(raw))
                    self.fresh += 1
        except (queue.Empty, tk.TclError):
            pass
        self.edit, self.clear = bool(d.get("edit")), d.get("glass", self.clear)
        if d.get("size", self.size) != self.size:
            self.rescale(d["size"])
        tab = self.held(9) and not self.held(18) or bool(d.get("tab"))             # Alt+Tab é trocar de janela, não arrumar painel
        ahead = self.front()
        play = bool(d.get("playing")) and not d.get("load") and (ahead == GAME or not WIN)
        load = (bool(d.get("load")) or not d.get("playing")) and ahead == GAME     # a tela de carregamento: o jogo ainda não responde, ou já responde com o relógio parado no zero
        pick = not d.get("playing") and ahead == CLIENT and bool(d.get("picks") or d.get("builds"))
        dragging = any(p.grab and p.moved for p in (*self.panels.values(), self.ring))
        self.loose = self.edit or dragging or tab and (play or pick or load or bool(d.get("rest")) and ahead == CLIENT)
        src = SAMPLE if self.edit else d
        want = {}
        for name in NAMES:
            if name in ("map", "cards", *DOCKS):                     # esses não são painel: a moldura tem o próprio relógio, os selos vão atrás das cartas, e as peças, da tela do jogo
                continue
            v, how = src.get(name), o.get(name)
            if name == "brief":
                want[name] = bool(v) and how != "nao" and (self.edit or (load or play) and (self.loose or how == "sempre" or how == "auto" and bool(load or v["fresh"])))
                continue
            ok = bool(v) and (name != "farm" or v["ready"]) and how != "nao" and (self.edit or play)
            if name == "tilt":                                       # é na mesma hora que o ARAM: Desordem oferece as cartas: aí quem fica são elas
                want[name] = ok and (self.edit or not d.get("cards"))
                continue
            want[name] = ok and (self.loose or how == "sempre" or how == "auto" and self.off_track(name, src))
        out = self.edit or not d.get("playing")
        want["builds"] = out and o.get("builds") != "nao" and bool(src.get("builds"))
        want["picks"] = out and o.get("picks") != "nao" and bool(src.get("picks")) and not want["builds"]
        want["rest"] = bool(src.get("rest")) and (self.edit or not d.get("playing") and ahead == CLIENT)
        want["menu"] = self.loose and (self.edit or play)
        self.panels["menu"].open = self.unfolded()
        if want["builds"] and src["builds"]["champ"] != self.whose:             # campeão novo: a lista abre inteira de novo
            self.whose, self.folded = src["builds"]["champ"], False
        self.ring.beat(self.ground() if play or self.edit else None, d.get("map") or {}, d.get("t"), o.get("map") != "nao")
        cards = (self.pretend() if self.edit else d.get("cards") if play else None) if o.get("cards") != "nao" else None
        for n, tag in enumerate(self.tags):
            tag.mark(cards[n] if cards and n < len(cards) else None, d.get("look") or "losango")
        self.fasten(d, o, play and not self.edit, load and not self.edit, tab)
        pos = d.get("pos", {})
        for name, p in self.panels.items():
            p.show(bool(want[name]), pos.get(name))
            if not want[name]:
                continue
            v = src.get(name)
            if name == "farm":
                p.paint(v, self.draw_farm, hot=self.alarm(v))
            elif name == "brief":
                room = self.above_cards() if load and d.get("xray") and o.get("xray") != "nao" else None
                p.paint([v, self.edit or load, room], self.draw_brief, self.tall_brief(v, self.edit or load, room))
            elif name == "tilt":
                p.paint(v, self.draw_tilt, 50 + 17 * len(self.wrap(v["text"], "small", 302)))
            elif name == "gold":
                p.paint(v, self.draw_gold, 104 if v.get("lane") is not None else 82)
            elif name == "plan":
                p.paint(v, self.draw_plan, 66 if len((v.get("item") or {}).get("list") or []) < 2 else 80)
            elif name == "objs":                                                # o relógio anda sozinho: o segundo atual entra no que decide redesenhar
                n = len(v["next"][:3]) + len(v["down"][:2]) + bool(v.get("buff"))
                p.paint([v, int(src["t"])], self.draw_objs, (40 if v.get("drakes") else 20) + 28 * n)
            elif name == "rows":
                p.paint(v, self.draw_rows, 16 + 28 * len(v))
            elif name == "foes":
                p.paint(v, self.draw_foes, 34 + 32 * len(v))
            elif name == "lane":
                p.paint(v, self.draw_lane, 50 + 21 * len(v["rows"]))
            elif name == "kit":
                p.paint(v, self.draw_kit, 70 + (36 * len(v["spare"][:3]) + 4 if v["spare"] else 0))
            elif name == "builds":
                p.paint([v, self.folded, self.busy], self.draw_builds, self.HEAD if self.folded else self.HEAD + self.ROW * len(v["rows"][:9]) + self.FOOT)
            elif name == "picks":
                p.paint(v, self.draw_picks, 16 + 50 * len(v[:3]))
            elif name == "pace":
                p.paint(v, self.draw_pace, 34 + 21 * len(v))
            elif name == "heal":
                p.paint(v, self.draw_heal, 58 + 32 * len(v["rows"]))
            elif name == "menu":
                p.paint([o, p.open, p.up], self.draw_menu)
            elif name == "rest":
                p.paint(v, self.draw_rest, 48 + 17 * len(self.wrap(v["text"], "small", 264, 4)))
            else:
                p.paint(v, getattr(self, "draw_" + name))

    def fasten(self, d, o, play, load, tab):
        """As peças encaixadas: cada uma no lugar em que o jogo desenha o que ela explica."""
        ground, put = self.ground() if play or load else None, {}
        if ground:
            x, y, w, h = ground
            scale, k = d.get("hud") or 0., self.k
            if play and d.get("up") in tuple(spots.KEYS):
                a, b = (spots.raise_button(w, h, key, scale) for key in (spots.KEYS[0], spots.KEYS[-1]))
                put["up"] = [x + a[0] - 6, y + a[1] - 6, b[0] + b[2] - a[0] + 18 + 74 * k, a[3] + 12], [d["up"], w, h, scale], self.dock_up
            if play and d.get("goal"):
                a, b, top = spots.bag(w, h, scale)
                put["goal"] = [x + a, y + top - 46 * k, max(b - a, 140 * k), 42 * k], d["goal"], self.dock_goal
            if play and tab and d.get("board"):
                cx, first, step, _ = spots.board(w, h)
                put["board"] = [x + cx - 70 * h / 1080, y + first - 70 * h / 1080, 140 * h / 1080, 4 * step + 80 * h / 1080], [d["board"], h], self.dock_board
            if load and d.get("xray"):
                grid = spots.cards(w, h)
                (a, top, _, _), (b, low, wide, tall) = grid[0][0], grid[1][4]
                put["xray"] = [x + a, y + top, b + wide - a, low + tall - top], [d["xray"], w, h], self.dock_xray
        for name, dock in self.docks.items():
            dock.show(*(put[name] if name in put and o.get(name) != "nao" else (None,)))

    def alarm(self, f):
        """Acende por 5 segundos quando o farm cai 10 abaixo da meta, e de novo a cada 2 minutos."""
        now = time.time()
        if f["diff"] > -10:
            self.behind_since = None
        elif now - self.flash > (60 if self.behind_since is None else 120):
            self.behind_since, self.flash = now, now
        else:
            self.behind_since = self.behind_since or now
        return self.behind_since is not None and now - self.flash < 5

    # --- arrumar com Tab ---------------------------------------------------------------------------------
    def put(self, name, on):
        """Tira ou põe um painel. A escolha fica guardada."""
        self.mine[name] = ((self.data.get("usual") or {}).get(name, "sempre") if on else "nao", time.time())      # vale já, sem esperar o app confirmar
        self.send("/api/hud", {"show": {name: on}})

    def unrest(self):
        """Dispensa o aviso de pausa. Some já, sem esperar o app confirmar."""
        self.data = dict(self.data, rest=None)
        self.send("/api/rest", {})

    def unfolded(self):
        """A lista está aberta? Vale o que você acabou de clicar, antes mesmo de o app confirmar."""
        now = self.mine.get("menu")
        return now[0] if now and time.time() - now[1] < 2 else bool(self.data.get("menu"))

    def unfold(self, on):
        self.mine["menu"] = (on, time.time())
        self.send("/api/hud", {"menu": on})

    @staticmethod
    def chips():
        """Onde fica cada botão da lista, em duas colunas: [(nome, x, y, largura)]."""
        return [(name, 12 + 147 * (n % 2), 8 + 30 * (n // 2), 141) for n, name in enumerate(NAMES)]

    def draw_menu(self, cv, data):
        """O cabeçalho é o próprio botão. A lista fica embaixo dele, ou em cima se o menu está no pé da tela."""
        opts, wide, up = data
        k, w, y = self.k, Menu.WIDE if wide else Menu.SHUT, Menu.TALL - Menu.HEAD if up and wide else 0
        for n in range(6):                                                    # os pontinhos de quem se arrasta
            a, b = 12 + 5 * (n % 2), y + 9 + 5 * (n // 2)
            cv.create_rectangle(a * k, b * k, (a + 2) * k, (b + 2) * k, fill=DIM, outline="")
        self.text(cv, 28, y + 15, "Painéis", "bold", INK)
        a, b, tip = w - 18, y + 15, -2.5 if wide == up else 2.5               # a seta aponta para onde a lista vai
        cv.create_line((a - 5) * k, (b + tip) * k, a * k, (b - tip) * k, (a + 5) * k, (b + tip) * k, fill=SUN, width=1.8 * k)
        if not wide:
            return
        top = 0 if up else Menu.HEAD
        cv.create_line(0, (y or top) * k, w * k, (y or top) * k, fill=LINE)
        for name, x, y, w in self.chips():
            on, y = opts.get(name) != "nao", y + top
            self.box(cv, x, y, w, 24, CHIP if on else NIGHT, LINE)
            if on:
                cv.create_line((x + 9) * k, (y + 12) * k, (x + 12.5) * k, (y + 16) * k, (x + 18.5) * k, (y + 8) * k, fill=SUN, width=1.8 * k)
            else:
                for a, b in (((9, 12), (19, 12)), ((14, 7), (14, 17))):
                    cv.create_line((x + a[0]) * k, (y + a[1]) * k, (x + b[0]) * k, (y + b[1]) * k, fill=DIM, width=1.6 * k)
            self.text(cv, x + 26, y + 12, self.fit(NAMES[name], "small", w - 32), "small", INK if on else DIM)
        for n, line in enumerate(HELP):
            self.text(cv, 14, top + Menu.LIST + 8 + 17 * n, line, "tiny", DIM)

    def toggle(self, px, py):
        """Um clique na lista: `py` conta a partir do alto dela."""
        for name, x, y, w in self.chips():
            if x <= px <= x + w and y <= py <= y + 24:
                now = self.mine.get(name)
                self.put(name, (now[0] if now and time.time() - now[1] < 2 else self.data.get("opts", {}).get(name)) == "nao")

    # --- peças de desenho ------------------------------------------------------------------------------------
    def text(self, cv, x, y, s, font, fill, anchor="w"):
        if self.shade:
            for dx, dy in ((1, 1), (-1, 1), (0, 0)):
                cv.create_text(x * self.k + dx, y * self.k + dy, text=s, font=self.f[font], fill=SHADE, anchor=anchor)
        return cv.create_text(x * self.k, y * self.k, text=s, font=self.f[font], fill=fill, anchor=anchor)

    def ruler(self, font):
        return self.rulers.setdefault(font, tkfont.Font(font=self.f[font]))

    def wide(self, s, font):
        return self.ruler(font).measure(s) / self.k

    def fit(self, s, font, width):
        """Corta com reticências o que não cabe na largura."""
        f = self.ruler(font)
        while len(s) > 1 and f.measure(s) > width * self.k:
            s = s[:-2].rstrip() + "…"
        return s

    def say(self, cv, x, y, room, *texts):
        """A primeira frase que couber no espaço, da mais completa para a mais curta."""
        self.text(cv, x, y, next((t for t in texts if self.wide(t, "small") <= room), ""), "small", INK)

    def box(self, cv, x, y, w, h, fill, line):
        k = self.k
        cv.create_rectangle(x * k, y * k, (x + w) * k, (y + h) * k, fill=fill, outline=line)

    def bar(self, cv, x, y, w, share, color, thick=4):
        """Barra que enche da esquerda. `share` de 0 a 1."""
        k = self.k
        cv.create_line(x * k, y * k, (x + w) * k, y * k, fill=TRACK, width=thick * k)
        if share > .01:
            cv.create_line(x * k, y * k, (x + max(1, w * min(1, share))) * k, y * k, fill=color, width=thick * k)

    def tug(self, cv, x, y, w, share, thick=4):
        """Barra que puxa do meio: para a direita quando você está na frente, para a esquerda quando está atrás. `share` de -1 a 1."""
        k, mid = self.k, x + w / 2
        cv.create_line(x * k, y * k, (x + w) * k, y * k, fill=TRACK, width=thick * k)
        if abs(share) > .01:
            cv.create_line(mid * k, y * k, (mid + w / 2 * max(-1, min(1, share))) * k, y * k, fill=UP if share > 0 else DOWN, width=thick * k)
        cv.create_line(mid * k, (y - thick / 2 - 3) * k, mid * k, (y + thick / 2 + 3) * k, fill=INK, width=1.4 * k)

    # --- os painéis --------------------------------------------------------------------------------------------------
    def wrap(self, s, font, width, limit=3):
        """Quebra a frase em linhas que cabem na largura. O que passar do limite vira reticências."""
        out, line, words = [], "", s.split()
        for n, w in enumerate(words):
            if line and self.wide(f"{line} {w}", font) > width:
                if len(out) == limit - 1:
                    return [*out, self.fit(" ".join([line, *words[n:]]), font, width)]
                out.append(line)
                line = w
            else:
                line = f"{line} {w}" if line else w
        return [*out, line] if line else out

    def above_cards(self):
        """A altura que o resumo pode ter no carregamento sem encostar na placa do raio-x da primeira carta, que fica logo embaixo dele."""
        _, _, w, h = self.ground() or (0, 0, 1920, 1080)
        return round((spots.cards(w, h)[0][0][1] + 222 * h / 1080 - .012 * h) / self.k)

    def lines_brief(self, d, whole, room=None):
        """[(campeão ou None, linhas)]. No carregamento, quando dá tempo de ler, vai tudo o que couber em `room`. Na partida, só os níveis e o principal."""
        rows = [(None, self.wrap(t, "small", 302, 4 if whole else 3 if d.get("fight") else 2)) for t in ((d.get("doubt"), d["say"], d["do"], d["late"]) if whole else (d["say"], d["short"])) if t]
        rows += [(c, self.wrap(t, "small", 270)) for c, t in d["watch"][:2] if whole]
        while room and len(rows) > 2 and self.stack(rows) > room:
            rows.pop()
        return rows

    @staticmethod
    def stack(rows):
        return 77 + sum(max(17 * len(l), 24 if c else 0) + 7 for c, l in rows)

    def tall_brief(self, d, whole, room=None):
        return 46 + 21 * len(d["combos"]) if d.get("combos") else self.stack(self.lines_brief(d, whole, room))

    def draw_brief(self, cv, data):
        """O resumo da rota: a postura, quem é mais forte em cada nível e o que fazer. O da luta troca os níveis pelos cinco deles, e o treino é só a lista de combos."""
        d, whole, *room = data
        fight, faces = d.get("fight"), [] if d.get("fight") or d.get("combos") else [d["me"], d["foe"]]
        k, color, x = self.k, {"avancado": UP, "recuado": DOWN}.get(d["stance"], INK), 316 - (27 * sum(map(len, faces)) + 11 if faces else -8)
        self.text(cv, 14, 21, self.fit(d["title"], "mid", x - 22), "mid", color)
        for n, c in enumerate(d.get("combos") or ()):
            self.text(cv, 14, 50 + 21 * n, self.fit(c, "small", 302), "small", INK)
        if d.get("combos"):
            return
        if fight:
            for n, c in enumerate(d["foe"][:5]):
                self.icon(cv, 14 + 27 * n, 41, "champ", c, 24)
            if d.get("mix"):
                a, b = d["mix"][:2]
                self.text(cv, 316, 53, f"{max(a, b)}% {'mágico' if b >= a else 'físico'}", "small", MAGIC if b >= a else PHYS, "e")
        for side in faces:
            for c in side:
                self.icon(cv, x, 9, "champ", c, 24)
                x += 27
            if side is d["me"]:
                self.text(cv, x + 4, 21, "x", "small", DIM, "center")
                x += 11
        for n, e in enumerate(d["cells"]):
            a, (fill, ink) = 14 + 27.6 * n, LEVEL[e]
            cv.create_rectangle(a * k, 43 * k, (a + 25) * k, 63 * k, fill=fill, outline="")
            cv.create_text((a + 12.5) * k, 53 * k, text=f"{n + 1}{'+' if n == 10 else ''}", font=self.f["tiny"], fill=ink)
            if d.get("level") and min(11, d["level"]) == n + 1:
                cv.create_rectangle((a - 1.5) * k, 41.5 * k, (a + 26.5) * k, 64.5 * k, outline=SUN, width=1.6 * k)
        y = 74
        odd = bool(whole and d.get("doubt"))                     # a primeira linha é o aviso de que o rival é palpite
        for m, (c, rows) in enumerate(self.lines_brief(d, whole, *room)):
            tall = max(17 * len(rows), 24 if c else 0)
            if c:
                self.icon(cv, 14, y, "champ", c, 24)
            for n, line in enumerate(rows):
                self.text(cv, 46 if c else 14, y + tall / 2 + 17 * (n - (len(rows) - 1) / 2), line, "small", SUN if odd and not m else INK if m < 2 + odd else DIM)
            y += tall + 7

    def draw_tilt(self, cv, d):
        """O seu placar e um conselho curto para a cabeça."""
        self.text(cv, 14, 22, d["kda"], "big", DOWN)
        self.text(cv, 14 + self.wide(d["kda"], "big") + 14, 23, d["title"], "mid", INK)
        for n, line in enumerate(self.wrap(d["text"], "small", 302)):
            self.text(cv, 14, 50 + 17 * n, line, "small", INK)

    def draw_rest(self, cv, d):
        """O cronômetro da pausa, o porquê dela e o x para dispensar."""
        k, w = self.k, 372
        self.text(cv, 47, 30, clock(d["left"]), "big", SUN, "center")
        self.text(cv, 92, 20, self.fit(d["title"], "bold", w - 126), "bold", DOWN if d["bad"] else INK)
        for n, line in enumerate(self.wrap(d["text"], "small", 264, 4)):
            self.text(cv, 92, 41 + 17 * n, line, "small", INK)
        self.bar(cv, 0, self.panels["rest"].h / k - 2, w, d["left"] / d["long"], SUN)
        for a, b in ((-4, 4), (4, -4)):
            cv.create_line((w - 16 - 4) * k, (16 + a) * k, (w - 16 + 4) * k, (16 + b) * k, fill=INK, width=1.6 * k)

    def draw_farm(self, cv, f):
        """A diferença grande, a conta do lado e a barra com o risco da meta."""
        n, words = f["diff"], ("na meta",) if abs(f["diff"]) < 2 else ("abaixo da meta", "abaixo") if f["diff"] < 0 else ("acima da meta", "acima")
        color = DOWN if n <= -2 else UP if n >= 2 else INK
        self.text(cv, 14, 16, "Farm", "small", DIM)
        self.text(cv, 222, 16, f"{f['pm']:.1f} por minuto".replace(".", ","), "small", DIM, "e")
        s = signed(n) if n else "0"
        self.text(cv, 14, 41, s, "huge", color)
        count, x = f"{'' if f['exact'] else '~'}{f['cs']} de {f['goal']}", 14 + self.wide(s, "huge") + 7
        self.say(cv, x, 44, 222 - self.wide(count, "bold") - 8 - x, *words)
        self.text(cv, 222, 44, count, "bold", INK, "e")
        top = max(f["goal"] * 1.25, f["cs"], 1)
        self.bar(cv, 14, 67, 208, f["cs"] / top, color if color != INK else SUN)
        x = (14 + 208 * f["goal"] / top) * self.k
        cv.create_line(x, 61 * self.k, x, 73 * self.k, fill=INK, width=2 * self.k)

    def draw_gold(self, cv, g):
        """Seu time contra o deles em ouro de itens, e você contra o rival."""
        n, k1 = g["team"], lambda v: f"{v / 1000:.1f}".replace(".", ",")
        self.text(cv, 14, 16, "Ouro em itens", "small", DIM)
        self.text(cv, 222, 16, f"{k1(g['ours'])} x {k1(g['theirs'])} mil", "small", DIM, "e")
        s = signed(n) if n else "0"
        self.text(cv, 14, 41, s, "huge", tone(n))
        x = 14 + self.wide(s, "huge") + 7
        self.say(cv, x, 44, 222 - x, *(("seu time na frente", "na frente") if n > 0 else ("seu time atrás", "atrás") if n < 0 else ("times iguais",)))
        self.tug(cv, 14, 67, 208, n / max(5000, abs(n) * 1.1))
        if g.get("lane") is not None:
            self.text(cv, 14, 88, self.fit(f"Você contra {g.get('foe') or 'seu rival'}", "small", 130), "small", DIM)
            self.text(cv, 222, 88, signed(g["lane"]) if g["lane"] else "0", "bold", tone(g["lane"]), "e")

    def draw_lane(self, cv, d):
        """Você contra o rival da rota: cada linha é uma barra dividida entre os dois."""
        self.icon(cv, 14, 10, "champ", d["me"], 28)
        self.icon(cv, 194, 10, "champ", d["foe"], 28)
        self.text(cv, 118, 24, self.fit(f"Você contra {d['name']}", "bold", 140), "bold", INK, "center")
        for n, (label, a, b) in enumerate(d["rows"]):
            y, show = 54 + 21 * n, lambda v: f"{v:,}".replace(",", ".")
            self.text(cv, 14, y, show(a), "small", UP if a > b else INK if a == b else DIM)
            self.text(cv, 222, y, show(b), "small", DOWN if b > a else INK if a == b else DIM, "e")
            self.text(cv, 118, y - 3, label, "tiny", DIM, "center")
            share = a / (a + b) if a + b else .5
            k = self.k
            cv.create_line(66 * k, (y + 7) * k, (66 + 104 * share) * k, (y + 7) * k, fill=UP, width=3 * k)
            cv.create_line((66 + 104 * share) * k, (y + 7) * k, 170 * k, (y + 7) * k, fill=DOWN, width=3 * k)

    def draw_plan(self, cv, d):
        """Próxima habilidade da ordem e próximo item do caminho, com a barra de quanto do ouro você já tem. A tecla acende quando tem ponto sobrando."""
        s, it, x, k = d.get("skill"), d.get("item"), 14, self.k
        if s:
            cv.create_rectangle(13 * k, 14 * k, 51 * k, 52 * k, fill=SUN if s["free"] else "", outline=SUN, width=1.4 * k)
            self.text(cv, 32, 33, s["key"], "big", "#15120A" if s["free"] else SUN, "center")
            x = 62
        rows = it["list"][:2] if it else []
        for n, i in enumerate(rows):
            one = len(rows) == 1
            y, size = (14 if one else 8 + 34 * n), 38 if one else 28
            self.icon(cv, x, y, "item", i["id"], size)
            tx, room = x + size + 9, 222 - x - size - 9
            text = f"faltam {signed(i['miss'])[1:]}" if i["miss"] else "já dá para comprar"
            if one:
                self.text(cv, tx, y + 7, self.fit(i["name"], "small", room), "small", INK)
                self.text(cv, tx, y + 22, text, "tiny", DIM if i["miss"] else UP)
            else:
                self.text(cv, tx, y + 8, self.fit(i["name"], "tiny", room - 74), "tiny", INK)
                self.text(cv, 222, y + 8, text, "tiny", DIM if i["miss"] else UP, "e")
            cost = i.get("cost") or 1
            self.bar(cv, tx, y + size - (3 if one else 5), room, 1 - i["miss"] / cost, SUN if i["miss"] else UP, 3)
        if not rows and s:
            self.text(cv, x, 33, "próximo ponto de habilidade", "small", DIM)

    def draw_kit(self, cv, d):
        """A build inteira na ordem, com o que você já tem marcado, e as respostas que ficaram prontas antes do jogo."""
        k, items = self.k, [*d["items"][:6], *([d["boots"]] if d.get("boots") else [])]
        self.text(cv, 14, 16, "Sua build", "small", DIM)
        done = sum(1 for _, got in d["items"][:6] if got)
        self.text(cv, 248, 16, f"{done} de {len(d['items'][:6])}", "bold", INK, "e")
        for n, (i, got) in enumerate(items):
            x = 14 + 34 * n
            self.icon(cv, x, 30, "item", i, 30)
            if got:                                                            # comprado: moldura e um certo no canto
                cv.create_rectangle((x - 1) * k, 29 * k, (x + 31) * k, 61 * k, outline=UP, width=1.6 * k)
                cv.create_rectangle((x + 17) * k, 47 * k, (x + 31) * k, 61 * k, fill=NIGHT, outline="")
                cv.create_line((x + 20) * k, 54 * k, (x + 23) * k, 57.5 * k, (x + 28.5) * k, 50.5 * k, fill=UP, width=1.8 * k)
        for n, r in enumerate(d["spare"][:3]):
            y = 74 + 36 * n
            self.icon(cv, 14, y, "champ", r["champ"], 26)
            self.text(cv, 48, y + 6, self.fit(r["who"], "tiny", 168), "tiny", DIM)
            self.text(cv, 48, y + 20, self.fit(r["name"], "small", 168), "small", INK)
            self.icon(cv, 222, y, "item", r["item"], 26)

    def draw_focus(self, cv, d):
        """O que você escolheu treinar, para não sumir da cabeça no meio da partida."""
        self.text(cv, 14, 17, self.fit(d["title"], "bold", 222), "bold", SUN)
        self.text(cv, 14, 37, self.fit(f"Meta: {d['aim']}", "small", 222), "small", INK)

    def draw_objs(self, cv, data):
        o, t = data
        y, k = 12, self.k
        def line(color, name, right, tint, share=None):
            nonlocal y
            cv.create_polygon(20 * k, (y + 2) * k, 26 * k, (y + 8) * k, 20 * k, (y + 14) * k, 14 * k, (y + 8) * k, fill=color, outline="")
            self.text(cv, 34, y + 8, self.fit(name, "small", 120 if right else 170), "small", tint)
            self.text(cv, 202, y + 8, right, "bold", tint, "e")
            if share is not None:
                self.bar(cv, 34, y + 20, 168, share, color, 2)
            y += 28
        if o.get("buff"):
            b = o["buff"]
            line(OBJ.get(b.get("key"), OBJ["barao"]), f"{b['name']}: {b['holders']} {'de vocês' if b['ours'] else 'deles'}", clock(b["until"] - t), UP if b["ours"] else DOWN, (b["until"] - t) / (b.get("long") or 180))
        for x in o["next"][:3]:
            left = x["at"] - t
            line(OBJ.get(x["key"], DIM), x["name"], "no mapa" if left <= 0 else clock(left), INK, 1 if left <= 0 else 1 - min(1, left / (x.get("wait") or 300)))
        for x in o["down"][:2]:
            line(OBJ["torre"], x["name"] + " volta", clock(x["at"] - t), DIM)
        if not o.get("drakes"):                                                 # na ponte do ARAM não tem dragão
            return
        self.text(cv, 14, y + 8, "Dragões", "small", DIM)
        half = o.get("soul") or 4
        for n in range(2 * half):                                               # os que faltam para a Alma de cada lado, acesos conforme cada time pega
            on = n < o["drakes"][0] if n < half else n - half < o["drakes"][1]
            x = 84 + 14 * n + (10 if n >= half else 0)
            cv.create_oval(x * k, (y + 4) * k, (x + 9) * k, (y + 13) * k, fill=(UP if n < half else DOWN) if on else TRACK, outline="")

    def draw_rows(self, cv, rows):
        top = max(2000, *(abs(r["d"]) for r in rows))
        for n, r in enumerate(rows):
            y = 8 + 28 * n
            if r.get("me"):
                cv.create_rectangle(12.5 * self.k, (y - 1.5) * self.k, 39.5 * self.k, (y + 25.5) * self.k, outline=SUN, width=1.4 * self.k)
            self.icon(cv, 14, y, "champ", r.get("x"), 24)
            self.icon(cv, 212, y, "champ", r.get("y"), 24)
            self.tug(cv, 48, y + 18, 154, r["d"] / top, 3)
            self.text(cv, 125, y + 5, signed(r["d"]) if r["d"] else "0", "tiny", tone(r["d"]), "center")

    def draw_dmg(self, cv, d):
        """De que tipo é o dano deles, e quanto de cada um as suas resistências seguram."""
        k, (phys, magic, true), x = self.k, d["mix"], 15
        self.text(cv, 14, 16, "Dano deles", "small", DIM)
        self.text(cv, 202, 16, f"{true}% verdadeiro", "small", DIM, "e")
        self.text(cv, 14, 36, f"{phys}% físico", "bold", PHYS)
        self.text(cv, 202, 36, f"{magic}% mágico", "bold", MAGIC, "e")
        for part, color in ((phys, PHYS), (true, INK), (magic, MAGIC)):              # cada tipo encostado no próprio número, e o verdadeiro no meio
            if part:
                cv.create_line(x * k, 51 * k, (x + 186 * part / 100) * k, 51 * k, fill=color, width=4 * k, capstyle="butt")
            x += 186 * part / 100
        self.text(cv, 14, 68, f"você reduz {d['hold'][0]}%", "tiny", DIM)
        self.text(cv, 202, 68, f"você reduz {d['hold'][1]}%", "tiny", DIM, "e")

    def draw_foes(self, cv, rows):
        """Quanto cada feitiço e ultimate demora para voltar, de tabela. Não conta tempo de ninguém: a Riot não deixa."""
        self.text(cv, 14, 16, "Tempo de recarga, sem aceleração", "small", DIM)
        for n, r in enumerate(rows):
            y = 30 + 32 * n
            self.icon(cv, 14, y, "champ", r["champ"], 26)
            for m, (key, cd) in enumerate(r["spells"][:2]):
                x = 50 + 55 * m
                self.icon(cv, x, y + 2, "spell", key, 22)
                self.text(cv, x + 27, y + 13, clock(cd) if cd else "?", "tiny", INK)
            if r.get("ult"):
                self.text(cv, 160, y + 13, "R", "bold", SUN)
                self.text(cv, 172, y + 13, self.fit(r["ult"], "tiny", 84), "tiny", DIM)

    def draw_pace(self, cv, rows):
        """O seu número, o da média do elo nesta altura da partida, e uma barra que puxa para o lado de quem está na frente."""
        self.text(cv, 14, 16, "Seu ritmo", "bold", SUN)
        self.text(cv, 186, 16, "você", "tiny", DIM, "e")
        self.text(cv, 236, 16, "elo", "tiny", DIM, "e")
        for n, (name, me, elo, dec, pct) in enumerate(rows):
            y, show = 38 + 21 * n, lambda v: f"{v:.{dec}f}".replace(".", ",") + ("%" if pct else "")
            self.text(cv, 14, y, name, "small", DIM)
            self.text(cv, 186, y, show(me), "bold", INK if not elo or .95 < me / elo < 1.05 else UP if me > elo else DOWN, "e")
            self.text(cv, 236, y, show(elo) if elo is not None else "", "small", DIM, "e")

    def draw_heal(self, cv, d):
        """Quem se cura do lado de lá, com os itens que já têm roubo de vida, e se alguém do seu time corta isso."""
        self.text(cv, 14, 16, "Cura deles", "bold", SUN)
        for n, r in enumerate(d["rows"]):
            y = 30 + 32 * n
            self.icon(cv, 14, y, "champ", r["champ"], 26)
            x = 286 - 26 * len(r["items"])
            self.text(cv, 48, y + 13, self.fit(f"{r['name']}: {r['text']}", "small", x - 54), "small", INK)
            for m, i in enumerate(r["items"]):
                self.icon(cv, x + 26 * m + 2, y + 1, "item", i, 24)
        self.text(cv, 14, 43 + 32 * len(d["rows"]), self.fit(d["cut"], "small", 272), "small", UP if d["ok"] else DOWN)

    # --- as peças encaixadas na tela do jogo ----------------------------------------------------------------------------
    def dock_up(self, cv, data, w, h):
        """Uma moldura no botão da habilidade que a ordem manda subir, e o nome dela do lado dos quatro botões."""
        key, gw, gh, scale = data
        first, mine, last = (spots.raise_button(gw, gh, k, scale) for k in (spots.KEYS[0], key, spots.KEYS[-1]))
        x, y = mine[0] - first[0] + 6, 6
        for grow, color, wide in ((3.5, SHADE, 5), (2.5, SUN, 3)):
            cv.create_rectangle(x - grow, y - grow, x + mine[2] + grow, y + mine[3] + grow, outline=color, width=wide)
        a, tall = last[0] + last[2] - first[0] + 14, 24 * self.k
        cv.create_rectangle(a, h / 2 - tall / 2, a + 70 * self.k, h / 2 + tall / 2, fill=NIGHT, outline=SUN)
        cv.create_text(a + 35 * self.k, h / 2, text=f"Suba {key}", font=self.f["bold"], fill=SUN)

    def dock_goal(self, cv, d, w, h):
        """Quanto falta para o próximo item da build, com a barra do que você já tem."""
        k, done = self.k, not d["miss"]
        cv.create_rectangle(0, 0, w - 1, h - 1, fill=NIGHT, outline=LINE)
        self.text(cv, 9, 12, "Dá para comprar" if done else f"Faltam {signed(d['miss'])[1:]}", "bold", UP if done else SUN)
        self.text(cv, 9, 27, self.fit(d["name"], "tiny", w / k - 16), "tiny", INK)
        self.bar(cv, 1, h / k - 3, w / k - 2, d["share"], UP if done else SUN, 3)

    def plate(self, cv, x, y, w, h, line=LINE, wide=1):
        cv.create_rectangle(x, y, x + w, y + h, fill=NIGHT, outline=line, width=wide)

    def dock_board(self, cv, data, w, h):
        """A diferença de ouro em itens de cada rota, na linha dela do placar, encostada no meio. A seta aponta para o lado de quem está na frente: uma, duas a partir de 400 e três a partir de 800."""
        d, gh = data
        u, mid = gh / 1080, w / 2
        num, big = (self.fam, -round(12 * u), "bold"), (self.fam, -round(13 * u), "bold")
        if d.get("team"):
            say = f"{signed(d['team'])} de ouro"
            half = tkfont.Font(font=big).measure(say) / 2 + 8 * u
            self.plate(cv, mid - half, 5 * u, 2 * half, 19 * u)
            cv.create_text(mid, 14.5 * u, text=say, font=big, fill=tone(d["team"]))
        for n, diff in enumerate(d["rows"]):
            if not diff or abs(diff) < 50:
                continue
            y, color = 70 * u + n * spots.PITCH * gh / 1200 - 34 * u, UP if diff > 0 else DOWN
            left = (diff > 0) == d["blue"]                                # o time azul fica sempre na esquerda do placar
            many = 1 + (abs(diff) >= 400) + (abs(diff) >= 800)
            self.plate(cv, mid - 64 * u, y, 61 * u, 17 * u)
            for m in range(many):
                x = mid - (59 - 6 * m if left else 8 + 6 * m) * u
                cv.create_line(x + (4 if left else -4) * u, y + 4 * u, x, y + 8.5 * u, x + (4 if left else -4) * u, y + 13 * u, fill=color, width=1.6 * u)
            cv.create_text(mid - (7 if left else 60) * u, y + 8.5 * u, text=signed(abs(diff))[1:], font=num, fill=color, anchor="e" if left else "w")

    def dock_xray(self, cv, data, w, h):
        """Na carta de cada um: o elo, como ele vai com esse campeão nas últimas 20 partidas e o que chama atenção. No vão entre as fileiras, os dois times."""
        d, gw, gh = data
        u, grid = gh / 1080, spots.cards(gw, gh)
        ox, oy = grid[0][0][0], grid[0][0][1]
        name, big, small = (self.fam, -round(14 * u), "bold"), (self.fam, -round(25 * u), "bold"), (self.fam, -round(12 * u))
        size = lambda s, f: tkfont.Font(font=f).measure(s)

        def cut(s, f, room):
            while len(s) > 1 and size(s, f) > room:
                s = s[:-2].rstrip() + "…"
            return s

        def put(x, y, s, f, color, anchor="w"):
            """Escreve e devolve onde o texto acabou de verdade: a largura calculada antes nem sempre é a que sai na tela."""
            box = cv.bbox(cv.create_text(x, y, text=s, font=f, fill=color, anchor=anchor)) or (x, y, x, y)
            return box[0] if anchor == "e" else box[2]

        def mix(x, y, wide, m):
            for part, color in zip(m, (PHYS, MAGIC, INK)):
                if part:
                    cv.create_rectangle(x, y, x + wide * part / 100, y + 4 * u, fill=color, outline="")
                x += wide * part / 100
        for c in d["cards"]:
            cx, cy, cw, _ = grid[c["row"]][c["col"]]
            x, y, wide, tall = cx - ox + 8 * u, cy - oy + 228 * u, cw - 16 * u, 98 * u
            line = SUN if c["me"] else DOWN if c["foe"] else LINE
            self.plate(cv, x, y, wide, tall, line, max(1, round(1.6 * u)) if line != LINE else 1)
            l, r, rank = x + 11 * u, x + wide - 11 * u, c.get("rank")
            if rank:
                label, color = ELO.get(rank["tier"], (rank["tier"].capitalize(), DIM))
                say = label + (f" {rank['div']}" if rank.get("div") not in (None, "", "NA") and rank["tier"] not in ("MASTER", "GRANDMASTER", "CHALLENGER") else "")
                cv.create_text(r, y + 17 * u, text=say, font=small, fill=INK, anchor="e")
                r -= size(say, small) + 9 * u
                cv.create_polygon(r - 5 * u, y + 17 * u, r, y + 11 * u, r + 5 * u, y + 17 * u, r, y + 23 * u, fill=color, outline="")
                r -= 10 * u
            tail = "você" if c["me"] else "seu rival" if c["foe"] else ""
            who = cut(c["champ"], name, r - l - (size(tail, small) + 6 * u if tail else 0))
            a = put(l, y + 17 * u, who, name, INK)
            if tail:
                put(a + 6 * u, y + 17.5 * u, tail, small, line)
            won, on = c["on"]
            if c["hidden"] or c["wait"] or not c["n"]:
                for n, s in enumerate(("Nome escondido", "Quem esconde fica de fora.") if c["hidden"] else ("Lendo o perfil",) if c["wait"] else ("Sem partidas recentes",)):
                    cv.create_text(l, y + (45 + 17 * n) * u, text=s, font=small, fill=DIM, anchor="w")
            else:
                room = wide - 22 * u
                if on:
                    say = f"{round(100 * won / on)}%"
                    a = put(l, y + 45 * u, say, big, INK) + 9 * u
                    for n, s in enumerate((f"em {on} {'jogo' if on == 1 else 'jogos'} com ele", f"das últimas {c['n']}")):
                        cv.create_text(a, y + (38 + 15 * n) * u, text=cut(s, small, x + wide - 8 * u - a), font=small, fill=DIM, anchor="w")
                else:
                    for n, s in enumerate(("Nenhum jogo com ele", f"nas últimas {c['n']}")):
                        cv.create_text(l, y + (38 + 15 * n) * u, text=s, font=small, fill=DIM if n else INK, anchor="w")
                if c["tag"]:
                    cv.create_text(l, y + 74 * u, text=cut(c["tag"][0], small, room), font=small, fill={"forte": SUN, "fraco": DOWN}.get(c["tag"][1], DIM), anchor="w")
            if c.get("mix"):
                mix(x + 1, y + tall - 5 * u, wide - 2, c["mix"])
        if not (d.get("ours") and d.get("theirs")):
            return
        y, whole = grid[0][0][3] + 9 * u, w - 16 * u                       # o vão entre as duas fileiras
        self.plate(cv, 8 * u, y, whole, 45 * u)
        say = lambda m: f"{m[0]}% físico, {m[1]}% mágico"
        for side, label, m in ((0, "O dano do seu time", d["ours"]), (1, "O dano deles", d["theirs"])):
            x, anchor = (w - 22 * u, "e") if side else (22 * u, "w")
            a = put(x, y + 15 * u, label, name, DOWN if side else UP, anchor)
            put(a + (-10 if side else 10) * u, y + 15.5 * u, say(m), small, INK, anchor)
            mix(x - (430 * u if side else 0), y + 30 * u, 430 * u, m)
        if d.get("chance") is not None:
            cv.create_text(w / 2, y + 15 * u, text=f"{round(100 * d['chance'])}% de chance de vitória", font=name, fill=SUN)
            cv.create_text(w / 2, y + 32 * u, text="só pelo draft", font=small, fill=DIM)

    def draw_picks(self, cv, picks):
        for i, p in enumerate(picks[:3]):
            y = 10 + i * 50
            self.icon(cv, 14, y, "champ", p.get("champ"), 38)
            self.text(cv, 62, y + 10, self.fit(p["name"], "mid", 190), "mid", INK)
            if p["score"] is not None:
                self.text(cv, 306, y + 10, str(round(p["score"])), "mid", SUN, "e")
            self.text(cv, 62, y + 29, self.fit(p["why"], "small", 244), "small", DIM)

    HEAD, ROW, FOOT = 40, 46, 44

    def draw_builds(self, cv, data):
        """As opções de build com a taxa de cada uma. Clicou, mandou."""
        (d, folded, busy), k = data, self.k
        self.text(cv, 14, 20, self.fit(f"Builds de {d['name']}", "mid", 240), "mid", INK)
        self.text(cv, 330, 20, "abrir" if folded else "recolher", "small", DIM, "e")
        if folded:
            return
        rate = lambda v: "" if v is None else f"{v:.1%}".replace(".", ",")
        rows = d["rows"][:9]
        for n, r in enumerate(rows):
            y = self.HEAD + n * self.ROW
            if r["on"] or busy == r["id"]:
                cv.create_rectangle(6 * k, y * k, 338 * k, (y + self.ROW - 3) * k, fill=CHIP, outline="")
            self.icon(cv, 14, y + 5, "rune", r.get("key"), 32)
            room = 184 if r["wr"] is not None else 276
            self.text(cv, 54, y + 12, self.fit(r["title"], "bold", room), "bold", SUN if r["on"] else INK)
            if busy == r["id"]:
                self.text(cv, 54, y + 30, "enviando", "small", DIM)
            else:
                for m, i in enumerate((r.get("items") or [])[:4]):
                    self.icon(cv, 54 + 21 * m, y + 21, "item", i, 18)
                if r.get("note"):
                    x = 60 + 21 * len((r.get("items") or [])[:4])
                    self.text(cv, x, y + 30, self.fit(r["note"], "tiny", 330 - x), "tiny", DIM)
            if r["wr"] is not None:
                self.text(cv, 330, y + 12, f"runas {rate(r['wr'])}", "small", INK, "e")
            if r["path"] is not None:
                self.text(cv, 330, y + 30, f"itens {rate(r['path'])}", "small", DIM, "e")
        y = self.HEAD + len(rows) * self.ROW + 7
        self.box(cv, 14, y, 116, 28, NIGHT, SUN)
        self.text(cv, 71, y + 14, "trocando" if busy == "swap" else "Trocar D e F", "small", INK, "center")
        ids = d.get("ids") or []
        for m, i in enumerate(ids[:2]):
            x = 236 + 50 * m
            self.text(cv, x, y + 14, "DF"[m], "bold", DIM)
            self.icon(cv, x + 13, y + 2, "spell", i, 24)

    def choose(self, x, y):
        """Um clique no painel de builds: recolher, mandar uma opção ou trocar os feitiços."""
        d = self.data.get("builds")
        if not d or self.busy:
            return
        if y < self.HEAD:
            self.folded = not self.folded
            return
        rows = d["rows"][:9]
        n = int((y - self.HEAD) // self.ROW)
        if n < len(rows):
            self.busy, body = rows[n]["id"], ("/api/send", {"champ": d["champ"], "role": d["role"], "enemy": d["enemy"], "foes": d["foes"], "id": rows[n]["id"]})
        elif x <= 134:
            self.busy, body = "swap", ("/api/spells", {"swap": True})
        else:
            return

        def go():
            try:
                self.fetch(*body, timeout=20)
            except (OSError, ValueError):
                pass                                          # o que deu errado aparece na janela do app
            self.busy = None
        threading.Thread(target=go, daemon=True).start()


if __name__ == "__main__":
    Overlay(sys.argv[1]).root.mainloop()
