"""O olho: lê na tela o título das cartas do ARAM: Desordem e da Arena, o dos itens das bigornas da Arena, e o nome dos campeões nas cartas do carregamento.

O jogo não conta para programa nenhum quais cartas ofereceu, nem em que ordem põe os dez no carregamento, então o jeito é o de quem está jogando: olhar. De tempos em
tempos, só nesses modos ou enquanto a partida carrega, e só com o jogo na frente, ele fotografa a faixa da tela onde ficam os títulos e passa para o leitor de texto que já vem no Windows, o mesmo da Ferramenta de Captura.
Nada encosta no jogo nem na memória dele, nada sai do PC, e a foto é jogada fora na hora.

Roda num processo à parte, em prioridade baixa, para nunca tirar quadros do jogo. Só devolve texto e posição: quem sabe que carta é aquela é o app.
"""
import ctypes
import json
import os
import struct
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from . import spots
from .arena import MODE as ARENA
from .cards import MODE as CHAOS
from .sound import call, drop, finish, iid
from .window import EXE, NO_CONSOLE

WIN = sys.platform == "win32"
GAME = "League of Legends (TM) Client"
LOW = 0x4000                                           # prioridade abaixo do normal
WIDE, BAND = .8, (.31, .52)                            # a faixa dos títulos, em partes da altura do jogo: meia largura a partir do meio, e do alto até embaixo. Cabem quatro cartas
SHARP, MOST = 2000, 4000                               # com o jogo mais baixo que isso, a foto é ampliada: o leitor erra menos com letra grande. MOST: a maior largura de foto
FAST, WARM, SLOW = .3, .5, 1.2                         # segundos entre uma olhada e outra: com carta na tela, quando ela pode aparecer (no começo e com você morto), e no resto

P = ctypes.c_void_p
OCR, BITMAPS, CRYPTO, ASYNC = "5bffa85a-3384-3540-9940-699120d428a8", "df0385db-672f-4a9d-806e-c2442f343e86", "320b7e22-3cb0-4cdf-8663-1d28910065eb", "00000036-0000-0000-c000-000000000046"


class Rect(ctypes.Structure):
    _fields_ = [(k, ctypes.c_float) for k in "xywh"]


class Reader:
    """O leitor de texto do Windows, chamado direto, sem nada instalado. As funções são achadas pela posição delas na tabela de cada objeto."""
    def __init__(self):
        c = self.c = ctypes.WinDLL("combase")
        c.WindowsCreateString.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, P]
        c.WindowsGetStringRawBuffer.argtypes, c.WindowsGetStringRawBuffer.restype = [P, P], P
        c.WindowsDeleteString.argtypes = [P]
        c.RoGetActivationFactory.argtypes, c.RoGetActivationFactory.restype = [P, P, P], ctypes.c_long
        c.RoInitialize(1)
        self.engine, self.lang, self.most = P(), "", MOST
        self.bitmaps, self.crypto = self.factory("Windows.Graphics.Imaging.SoftwareBitmap", BITMAPS), self.factory("Windows.Security.Cryptography.CryptographicBuffer", CRYPTO)
        maker = self.factory("Windows.Media.Ocr.OcrEngine", OCR)
        try:
            most = ctypes.c_uint()
            call(maker, 6, (P,), ctypes.byref(most))                               # a maior imagem que ele aceita: em Windows antigo é bem menor
            self.most = min(MOST, most.value or MOST)
            call(maker, 10, (P,), ctypes.byref(self.engine))                       # o idioma da sua conta
            if not self.engine:                                                    # sem leitor para ele, serve qualquer um que estiver instalado: as letras são as mesmas
                langs, one = P(), P()
                call(maker, 7, (P,), ctypes.byref(langs))
                if self.count(langs):
                    call(langs, 6, (ctypes.c_uint, P), 0, ctypes.byref(one))
                    call(maker, 9, (P, P), one, ctypes.byref(self.engine))
                    drop(one)
                drop(langs)
        finally:
            drop(maker)
        if not self.engine:
            raise OSError("este Windows não tem leitor de texto instalado")
        lang = P()
        call(self.engine, 7, (P,), ctypes.byref(lang))
        self.lang = self.text(lang, 6)
        drop(lang)

    def factory(self, name, which):
        s, out = P(), P()
        self.c.WindowsCreateString(name, len(name), ctypes.byref(s))
        r = self.c.RoGetActivationFactory(s, iid(which), ctypes.byref(out))
        self.c.WindowsDeleteString(s)
        if r < 0:
            raise OSError(f"{name}: 0x{r & 0xffffffff:08X}")
        return out

    def text(self, obj, slot):
        s, n = P(), ctypes.c_uint()
        call(obj, slot, (P,), ctypes.byref(s))
        at = self.c.WindowsGetStringRawBuffer(s, ctypes.byref(n))
        out = ctypes.wstring_at(at, n.value) if at else ""
        self.c.WindowsDeleteString(s)
        return out

    @staticmethod
    def count(rows):
        n = ctypes.c_uint()
        call(rows, 7, (P,), ctypes.byref(n))
        return n.value

    def each(self, rows):
        """Um por um de uma lista do Windows, soltando cada um depois de usar."""
        for i in range(self.count(rows)):
            one = P()
            call(rows, 6, (ctypes.c_uint, P), i, ctypes.byref(one))
            try:
                yield one
            finally:
                drop(one)

    def read(self, pixels, w, h):
        """[[texto da linha, onde começa, onde termina, y do meio]] de uma imagem de 32 bits por ponto."""
        held = []

        def new():
            held.append(P())
            return ctypes.byref(held[-1])
        try:
            call(self.crypto, 9, (ctypes.c_uint, P, P), len(pixels), ctypes.cast(ctypes.c_char_p(pixels), P), new())                       # os bytes, num bloco do Windows
            call(self.bitmaps, 10, (P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, P), held[0], 87, w, h, 2, new())           # Bgra8, ignorando a transparência
            call(self.engine, 6, (P, P), held[1], new())                           # RecognizeAsync
            job = held[2]
            call(job, 0, (P, P), iid(ASYNC), new())
            state, end = ctypes.c_int(0), time.time() + 5
            while not state.value and time.time() < end:
                time.sleep(.004)
                call(held[3], 7, (P,), ctypes.byref(state))
            if state.value != 1:
                raise OSError(f"a leitura não terminou ({state.value})")
            call(job, 8, (P,), new())                                              # GetResults
            call(held[4], 6, (P,), new())                                          # Lines
            out = []
            for line in self.each(held[5]):
                words, box = P(), []
                call(line, 6, (P,), ctypes.byref(words))
                for word in self.each(words):
                    r = Rect()
                    call(word, 6, (P,), ctypes.byref(r))
                    box.append((r.x, r.y, r.x + r.w, r.y + r.h, self.text(word, 7)))
                drop(words)
                out += split(self.text(line, 7), box)
            return out
        finally:
            for x in reversed(held):
                drop(x)


def split(text, box):
    """Uma linha do leitor, partida onde sobra espaço demais entre duas palavras: com as cartas lado a lado, às vezes dois títulos vêm como uma linha só.
    `box`: [(x, y, até x, até y, palavra)]. Devolve [[texto, onde começa, onde termina, y do meio]]."""
    out, part = [], []
    tall = sorted(b[3] - b[1] for b in box)[len(box) // 2] if box else 0
    for b in sorted(box, key=lambda b: b[0]):
        if part and b[0] - part[-1][2] > 1.6 * tall:
            out.append(part)
            part = []
        part.append(b)
    out += [part] if part else []
    return [[text if len(out) == 1 else " ".join(b[4] for b in p), min(b[0] for b in p), max(b[2] for b in p), (min(b[1] for b in p) + max(b[3] for b in p)) / 2] for p in out]


# --- a foto ---------------------------------------------------------------------------------------------
def band(w, h, most=MOST, what=None):
    """[x, y, largura, altura, ampliação] da faixa dos títulos dentro de um jogo de `w` por `h`. "carga": das duas fileiras de nomes da tela de carregamento."""
    half, top, foot = min(w / 2, WIDE * h), BAND[0] * h, BAND[1] * h
    if what == "carga":
        at = spots.names(w, h)
        half, top, foot = min(w / 2, 5 * at.half), at.rows[0] - 3 * at.slack, at.rows[1] + 2 * at.slack
    return [round(w / 2 - half), round(top), round(2 * half), round(foot - top), max(min(1., most / (2 * half)), min(2.5, SHARP / h, most / (2 * half)))]


def shot(x, y, w, h, zoom=1.):
    """Os pontos de um pedaço da tela, já ampliado: (bytes, largura, altura)."""
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    i = ctypes.c_int
    for f, args, back in ((u.GetDC, [P], P), (u.ReleaseDC, [P, P], i), (g.CreateCompatibleDC, [P], P), (g.CreateDIBSection, [P, P, ctypes.c_uint, P, P, ctypes.c_uint], P), (g.SelectObject, [P, P], P),
                          (g.SetStretchBltMode, [P, i], i), (g.StretchBlt, [P, i, i, i, i, P, i, i, i, i, ctypes.c_uint], i), (g.DeleteObject, [P], i), (g.DeleteDC, [P], i)):
        f.argtypes, f.restype = args, back
    W, H, bits = round(w * zoom), round(h * zoom), P()
    screen = u.GetDC(None)
    mem = g.CreateCompatibleDC(screen)
    pic = g.CreateDIBSection(screen, struct.pack("<IiiHHIIiiII", 40, W, -H, 1, 32, 0, 0, 0, 0, 0, 0), 0, ctypes.byref(bits), None, 0)
    old = g.SelectObject(mem, pic)
    try:
        g.SetStretchBltMode(mem, 4)
        if not pic or not g.StretchBlt(mem, 0, 0, W, H, screen, x, y, w, h, 0x00CC0020):
            raise OSError("a foto da tela não saiu")
        g.GdiFlush()
        return ctypes.string_at(bits, W * H * 4), W, H
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(pic)
        g.DeleteDC(mem)
        u.ReleaseDC(None, screen)


def window():
    """Onde o jogo está na tela, se ele é a janela da frente: [x, y, largura, altura]."""
    from ctypes import wintypes as t
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = t.HWND
    u.GetWindowTextW.argtypes, u.GetClientRect.argtypes, u.ClientToScreen.argtypes = [t.HWND, t.LPWSTR, ctypes.c_int], [t.HWND, P], [t.HWND, P]
    hwnd, name, r, p = u.GetForegroundWindow(), ctypes.create_unicode_buffer(80), t.RECT(), t.POINT(0, 0)
    if not hwnd or not u.GetWindowTextW(hwnd, name, 80) or name.value != GAME or not u.GetClientRect(hwnd, ctypes.byref(r)) or not u.ClientToScreen(hwnd, ctypes.byref(p)):
        return None
    return [p.x, p.y, r.right, r.bottom] if r.right > 600 and r.bottom > 400 else None


def glance(reader, box, snap=shot, what=None):
    """Uma olhada: as linhas da faixa, com a posição já em pixels do jogo."""
    x, y, w, h, zoom = band(box[2], box[3], getattr(reader, "most", MOST), what)
    return [[text, round(x + a / zoom), round(x + b / zoom), round(y + c / zoom)] for text, a, b, c in reader.read(*snap(box[0] + x, box[1] + y, w, h, zoom))]


# --- o processo ---------------------------------------------------------------------------------------------
def tell(url, body):
    req = urllib.request.Request(url + "/api/olho", json.dumps(body).encode(), {"X-Fita": "1", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=3) as r:
        return json.loads(r.read())


def watch(url, stop, make=Reader, where=window, snap=shot, say=tell):
    """Olha até mandarem parar. Sem leitor de texto no Windows, avisa o app e sai."""
    try:
        reader = make()
    except (OSError, AttributeError) as e:
        print(f"! cartas: {e}")
        try:
            say(url, {"error": str(e)})
        except (OSError, ValueError):
            pass
        return
    lost, what = 0, "nada"                                                             # o que ler agora quem diz é o app: cartas, os nomes do carregamento, ou nada
    while not stop.is_set() and lost < 10:
        found, hot, box = 0, False, where()
        if box:
            try:
                back = say(url, {"lines": glance(reader, box, snap, what) if what != "nada" else [], "box": box, "what": what})
                found, hot, lost, next_ = back.get("found") or 0, back.get("hot"), 0, back.get("look") or "cartas"
                if next_ != what:
                    what = next_
                    if what != "nada":
                        continue                                                           # mudou o que ler: olha já
            except (OSError, ValueError) as e:                                     # o app fechou, ou a tela não deixou fotografar agora
                lost += 1
                if lost in (1, 10):
                    print(f"! cartas: {e}")
        stop.wait(FAST if found else WARM if hot else SLOW)


def main(url):
    """O corpo do processo. Para quando o app fecha a entrada dele, ou quando o app some."""
    stop = threading.Event()
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)                          # as mesmas coordenadas dos painéis
    except (AttributeError, OSError):
        pass

    def leash():
        try:
            while os.read(sys.stdin.fileno(), 1):
                pass
        except (AttributeError, OSError, ValueError):
            pass
        stop.set()
    threading.Thread(target=leash, daemon=True).start()
    watch(url, stop)


# --- do lado do app ------------------------------------------------------------------------------------------
class Eye:
    """Abre o olho quando uma partida de ARAM: Desordem ou de Arena está de pé, ou enquanto qualquer partida carrega, e fecha quando não há mais o que ler."""
    def __init__(self, svc):
        self.svc, self.url, self.proc, self.last, self.born, self.why, self.champ, self.hot, self.lock = svc, None, None, 0., [], None, None, False, threading.Lock()
        self.arena, self.gold, self.stir = False, None, 0.                         # na Arena: o seu ouro na última leitura e quando ele deu um pulo
        self.what = "nada"                                                         # o que há para ler agora: cartas, carga (os nomes do carregamento) ou nada

    def command(self):
        """O lançador do Windows só conhece os ajudantes que já existiam quando ele foi montado, então o olho entra pela porta do som."""
        return [str(EXE), "--sound", "olho", self.url] if EXE else [sys.executable, str(Path(__file__).resolve().parent.parent / "NomeBanido.pyw"), "--sound", "olho", self.url]

    def feed(self, g, x):
        """Cada leitura ao vivo. É o jogo que diz o modo."""
        mode = (g.get("gameData") or {}).get("gameMode")
        self.what = "carga" if self.svc.xray.due() else "cartas" if mode in (CHAOS, ARENA) and self.svc.cfg["hud_cards"] != "nao" else "nada"
        if self.what == "nada":
            return
        now, gold, self.arena = time.time(), float((g.get("activePlayer") or {}).get("currentGold") or 0), mode == ARENA
        if self.gold is None or abs(gold - self.gold) >= 300:                       # começou uma rodada, ou você comprou uma bigorna: é quando as escolhas aparecem
            self.stir = now
        self.gold = gold
        self.last, self.champ, self.hot = now, self.svc.hud.key(x["me"]), now - self.stir < 45 if self.arena else bool(x["me"].get("isDead")) or x["s"]["t"] < 150
        if self.what == "cartas":
            self.svc.cards.refresh()
        with self.lock:
            if not WIN or not self.url or self.why or self.proc and self.proc.poll() is None:
                return
            self.born = [t for t in self.born if time.time() - t < 600]
            if len(self.born) >= 3:                                                # caiu três vezes em dez minutos: melhor parar de insistir
                return
            self.born.append(time.time())
            try:
                out = sys.stdout.fileno()
            except (AttributeError, OSError, ValueError):
                out = subprocess.DEVNULL
            self.proc = subprocess.Popen(self.command(), stdin=subprocess.PIPE, stdout=out, stderr=out, creationflags=NO_CONSOLE | LOW)
        threading.Thread(target=self.guard, args=(self.proc,), daemon=True).start()

    def guard(self, proc):
        """A partida acabou, não há mais o que ler, ou você desligou: fecha."""
        while proc.poll() is None and time.time() - self.last < 10 and (self.what != "cartas" or self.svc.cfg["hud_cards"] != "nao"):
            time.sleep(1)
        if proc.poll() is None and self.born:                                      # fechei porque quis: não é queda, e não conta para desistir
            self.born.pop()
        finish(proc)
        self.gold = None
        self.svc.cards.clear()

    def hear(self, b):
        """O que o olho mandou."""
        if b.get("error"):
            self.why = str(b["error"])[:200]
            return {"found": 0}
        lines, box, read = [[str(t)[:120], float(x0), float(x1), float(y)] for t, x0, x1, y in (b.get("lines") or [])[:60]], [int(x) for x in b.get("box") or []][:4], b.get("what") or "cartas"
        if read == "carga":
            self.svc.xray.look(lines, box)
            self.what = "carga" if self.svc.xray.due() else "nada"                 # reconheceu todo mundo: para de olhar
            return {"found": 0, "hot": True, "look": self.what}
        return {"found": self.svc.cards.look(lines, box, self.champ, self.arena) if self.champ and read == "cartas" else 0, "hot": self.hot or self.what == "carga", "look": self.what}
