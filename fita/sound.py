"""O som da partida, gravado ao lado do vídeo.

Quem entrega é o próprio Windows. O normal é pedir só o som do jogo, pelo mesmo caminho que o OBS usa para gravar um programa: Discord, música e
navegador ficam de fora. Dá para escolher também tudo que toca no PC. Nada encosta no jogo, e o microfone nunca é aberto.

Roda num processo à parte, para um problema de áudio não derrubar nem o app nem a imagem. Sai um arquivo cru, 48 mil amostras por segundo, dois canais
de 16 bits, e ao lado dele a hora em que começou. O silêncio também é escrito, então o segundo N do arquivo é sempre N segundos depois do começo:
é isso que deixa o som casar com a imagem na hora de cortar o clipe.
"""
import ctypes
import json
import os
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .window import EXE, NO_CONSOLE

WIN = sys.platform == "win32"
RATE, FRAME = 48000, 4                                 # amostras por segundo, e bytes de cada uma: dois canais de 16 bits
SLACK = .08                                            # até aqui é atraso normal de entrega. Passou disso, é buraco, e buraco vira silêncio
MODES = ("jogo", "tudo", "nao")


# --- a fita -------------------------------------------------------------------------------------
class Tape:
    """Escreve no ritmo do relógio. `now` é quando o pedaço terminou de chegar."""
    def __init__(self, out, now):
        self.out, self.born, self.n, self.heard = out, now, 0, -9.      # n: quantas amostras já estão no arquivo. heard: quando chegou som pela última vez

    def quiet(self, n):
        while n > 0:
            k = min(n, RATE)
            self.out.write(bytes(k * FRAME))
            self.n, n = self.n + k, n - k

    def put(self, data, now):
        n = len(data) // FRAME
        off = round((now - self.born) * RATE) - n - self.n                # onde este pedaço deveria começar, contra onde a fita está
        if off > (SLACK * RATE if now - self.heard < 2 * SLACK else 0):   # emendando um pedaço no outro, tolera. Voltando de um silêncio, acerta em cheio
            self.quiet(off)
        elif off < -SLACK * RATE:                      # a fita passou na frente do relógio: corta o que sobra, senão o resto da partida fica atrasado
            data, n = data[-off * FRAME:], max(0, n + off)
        self.out.write(data)
        self.n, self.heard = self.n + n, now

    def tick(self, now):
        """Nada tocando. O Windows não manda silêncio, então quem escreve é a gente, sempre um passo atrás para não atropelar o que está chegando."""
        gap = round((now - self.born - SLACK) * RATE) - self.n
        if gap > SLACK * RATE:
            self.quiet(gap)


# --- o Windows ------------------------------------------------------------------------------------
def iid(s):
    return (ctypes.c_ubyte * 16)(*uuid.UUID(s).bytes_le)


UNKNOWN, AGILE, HANDLER = "00000000-0000-0000-c000-000000000046", "94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90", "41d949ab-9862-444a-80f6-c261334da5eb"
CLIENT, TAP = "1cb9ad4c-dbfa-4c32-b178-c2f568a703b2", "c8adbd64-e71e-48a0-a4de-185c395cd317"
ENUM_CLASS, ENUM = "bcde0395-e52f-467c-8e3d-c4579291692e", "a95664d2-9614-4f35-a746-de8db63617e6"
PCM = struct.pack("<HHIIHHH", 1, 2, RATE, RATE * FRAME, FRAME, 16, 0)
LOOPBACK, WAKE, CONVERT = 0x20000, 0x40000, 0x88000000  # escutar o que toca, tocar um sino quando chega, converter para o nosso formato
SPARE = 20_000_000                                     # dois segundos de folga no Windows, em unidades de 100 nanossegundos: aguenta o PC engasgar
EMPTY, SILENT = 0x08890001, 2


def call(obj, slot, kinds, *args):
    """Chama a função número `slot` de um objeto do Windows. Erro vira OSError."""
    table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    r = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[slot])(obj, *args)
    if r < 0:
        raise OSError(f"0x{r & 0xffffffff:08X}")
    return r


def drop(obj):
    if obj:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[2])(obj)


class Reply:
    """O objeto que o Windows avisa quando o pedido do som de um programa fica pronto. O aviso vem de outra linha de execução, por isso ele se diz ágil."""
    def __init__(self):
        P, self.ready = ctypes.c_void_p, threading.Event()
        mine = {bytes(iid(x)) for x in (UNKNOWN, AGILE, HANDLER)}

        def ask(me, which, out):
            if ctypes.string_at(which, 16) in mine:
                ctypes.cast(out, ctypes.POINTER(P))[0] = me
                return 0
            ctypes.cast(out, ctypes.POINTER(P))[0] = None
            return -2147467262                          # E_NOINTERFACE

        def done(me, op):
            self.ready.set()
            return 0
        self.keep = (ctypes.WINFUNCTYPE(ctypes.c_long, P, P, P)(ask), ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(lambda me: 2), ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(lambda me: 1),
                     ctypes.WINFUNCTYPE(ctypes.c_long, P, P)(done))
        self.table = (P * 4)(*(ctypes.cast(f, P) for f in self.keep))
        self.body = (P * 1)(ctypes.cast(self.table, P))
        self.at = ctypes.cast(self.body, P)


def of_program(pid, but=False):
    """A torneira com o som de um programa só, e dos que ele abriu. Com `but`, é o contrário: tudo que toca no PC, menos ele. Existe do Windows 11 em diante,
    e em boa parte dos Windows 10 atualizados."""
    P = ctypes.c_void_p
    try:
        ask = ctypes.WinDLL("mmdevapi").ActivateAudioInterfaceAsync
    except AttributeError:
        raise OSError("este Windows não separa o som por programa") from None
    ask.argtypes, ask.restype = [ctypes.c_wchar_p, P, P, P, P], ctypes.c_long
    who = ctypes.create_string_buffer(struct.pack("<iIi", 1, pid, int(but)), 12)                         # só o que este programa e os filhos dele tocam, ou só o resto
    want = ctypes.create_string_buffer(struct.pack("<HHHHIIQ", 65, 0, 0, 0, 12, 0, ctypes.addressof(who)), 24)     # PROPVARIANT com um bloco de bytes
    reply, op, got, hr = Reply(), P(), P(), ctypes.c_long(-1)
    r = ask("VAD\\Process_Loopback", iid(CLIENT), want, reply.at, ctypes.byref(op))
    if r < 0:
        raise OSError(f"0x{r & 0xffffffff:08X}")
    try:
        if not reply.ready.wait(5):
            _alive.append((reply, who, want))           # pode responder ainda: o objeto não pode sumir da memória
            raise OSError("o Windows não respondeu")
        call(op, 3, (P, P), ctypes.byref(hr), ctypes.byref(got))                                         # GetActivateResult
        if hr.value < 0:
            raise OSError(f"0x{hr.value & 0xffffffff:08X}")
        client = P()
        call(got, 0, (P, P), iid(CLIENT), ctypes.byref(client))                                          # QueryInterface
        return client
    finally:
        drop(got)
        drop(op)
        _alive.append((reply, who, want))


_alive = []


def of_all():
    """A torneira com tudo que sai na caixa de som padrão."""
    P = ctypes.c_void_p
    make = ctypes.OleDLL("ole32").CoCreateInstance
    make.argtypes = [P, P, ctypes.c_uint, P, P]
    lister, box, client = P(), P(), P()
    make(iid(ENUM_CLASS), None, 23, iid(ENUM), ctypes.byref(lister))
    try:
        call(lister, 4, (ctypes.c_int, ctypes.c_int, P), 0, 0, ctypes.byref(box))                       # GetDefaultAudioEndpoint
        call(box, 3, (P, ctypes.c_uint, P, P), iid(CLIENT), 23, None, ctypes.byref(client))              # Activate
        return client
    finally:
        drop(box)
        drop(lister)


class Ears:
    """O som saindo do Windows. Sem `pid`, é tudo que toca no PC."""
    def __init__(self, pid=0):
        P, k = ctypes.c_void_p, ctypes.WinDLL("kernel32")
        ctypes.OleDLL("ole32").CoInitializeEx(None, 0)
        k.CreateEventW.argtypes, k.CreateEventW.restype = [P, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p], P
        k.CloseHandle.argtypes = [P]
        self.k, self.tap, self.bell, self.client = k, P(), None, None
        try:
            self.open(of_program(pid or os.getpid(), not pid), True)      # tudo também sai por aqui, tirando só este processo, que não toca nada: não depende de qual é a caixa de som
        except OSError:
            if pid:
                raise
            self.open(of_all(), False)                                    # Windows mais antigo: o que sai na caixa de som padrão

    def open(self, client, split):
        P, self.client = ctypes.c_void_p, client
        try:
            call(self.client, 3, (ctypes.c_int, ctypes.c_uint, ctypes.c_longlong, ctypes.c_longlong, P, P), 0, LOOPBACK | (WAKE if split else CONVERT), SPARE, 0, PCM, None)       # Initialize
            if split:
                self.bell = self.k.CreateEventW(None, 0, 0, None)                                       # o Windows exige o sino, mas quem dita o passo é o relógio
                call(self.client, 13, (P,), self.bell)                                                  # SetEventHandle
            call(self.client, 14, (P, P), iid(TAP), ctypes.byref(self.tap))                             # GetService
            call(self.client, 10, ())                                                                   # Start
        except OSError:
            self.close()
            raise

    def read(self):
        """Tudo que chegou desde a última vez."""
        out, size, at, n, flags = [], ctypes.c_uint(), ctypes.c_void_p(), ctypes.c_uint(), ctypes.c_uint()
        P = ctypes.c_void_p
        while True:
            call(self.tap, 5, (P,), ctypes.byref(size))                                                 # GetNextPacketSize
            if not size.value or call(self.tap, 3, (P, P, P, P, P), ctypes.byref(at), ctypes.byref(n), ctypes.byref(flags), None, None) == EMPTY:
                return b"".join(out)
            out.append(bytes(n.value * FRAME) if flags.value & SILENT else ctypes.string_at(at, n.value * FRAME))
            call(self.tap, 4, (ctypes.c_uint,), n.value)                                                # ReleaseBuffer

    def close(self):
        try:
            if self.client:
                call(self.client, 11, ())                                                               # Stop
        except OSError:
            pass
        drop(self.tap)
        drop(self.client)
        self.tap = self.client = None
        if self.bell:
            self.k.CloseHandle(self.bell)
            self.bell = None


# --- o processo que grava ----------------------------------------------------------------------------
def record(path, pid, mode, stop, make=Ears):
    """Grava até mandarem parar. Se o Windows não souber separar o som do jogo, vai o de tudo, e o arquivo do lado conta isso."""
    path, ears, only, told = Path(path), None, mode == "jogo" and pid, False
    with open(path, "wb", buffering=1 << 16) as out:
        born, zero, saved = time.perf_counter(), time.time(), 0
        tape = Tape(out, born)

        def note():
            path.with_suffix(".som").write_text(json.dumps({"zero": zero, "mode": "jogo" if only else "tudo"}), "utf-8")
        note()
        while not stop.is_set():
            try:
                if not ears:
                    ears = make(pid if only else 0)
                data, now = ears.read(), time.perf_counter()
            except OSError as e:                       # trocou de fone, desligou a caixa, ou este Windows não separa por programa
                if ears:
                    ears.close()
                    ears = None
                elif only:
                    print(f"! som: o Windows não separou o som do jogo ({e}), então vai tudo que toca no PC")
                    only = False
                    note()
                    continue
                elif not told:
                    told = True
                    print(f"! som: nenhuma saída de áudio agora ({e}), sigo tentando")
                tape.tick(time.perf_counter())
                stop.wait(1)
                continue
            if data:
                tape.put(data, now)
            else:
                tape.tick(now)
            if now - saved > 1:                        # se o PC cair, perde um segundo
                saved = now
                out.flush()
            time.sleep(.02)
        if ears:
            ears.close()


def main(path, pid, mode, make=Ears):
    """O corpo do processo. Para quando o app fecha a entrada dele, ou quando o app some."""
    stop = threading.Event()

    def leash():
        try:
            while os.read(sys.stdin.fileno(), 1):      # direto do sistema: a leitura do Python prenderia o fim do processo
                pass
        except (AttributeError, OSError, ValueError):
            pass
        stop.set()
    threading.Thread(target=leash, daemon=True).start()
    record(path, int(pid), mode, stop, make)


# --- do lado do app ------------------------------------------------------------------------------------
def able():
    return WIN


def command(path, pid, mode):
    if EXE:
        return [str(EXE), "--sound", str(path), str(pid), mode]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "app.py"), "--sound", str(path), str(pid), mode]


def start(path, pid, mode):
    try:
        out = sys.stdout.fileno()                      # se tiver do que reclamar, fica no mesmo arquivo de mensagens
    except (AttributeError, OSError, ValueError):
        out = subprocess.DEVNULL
    return subprocess.Popen(command(path, pid, mode), stdin=subprocess.PIPE, stdout=out, stderr=out, creationflags=NO_CONSOLE)


def finish(p, wait=5):
    if not p:
        return
    try:
        p.stdin.close()
    except (OSError, ValueError):
        pass
    try:
        p.wait(wait)
    except subprocess.TimeoutExpired:
        p.kill()


def owner(hwnd):
    """De que programa é uma janela."""
    if not WIN or not hwnd:
        return 0
    from ctypes import wintypes as t
    pid, ask = t.DWORD(), ctypes.WinDLL("user32").GetWindowThreadProcessId
    ask.argtypes = [t.HWND, ctypes.POINTER(t.DWORD)]
    ask(hwnd, ctypes.byref(pid))
    return pid.value


def tapes(files):
    """As fitas que dá para usar: [(arquivo, quando começou, segundos, modo)]."""
    out = []
    for f in map(Path, files):
        try:
            d = json.loads(f.with_suffix(".som").read_text("utf-8"))
            out.append((f, float(d["zero"]), f.stat().st_size // FRAME / RATE, d.get("mode")))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def piece(found, at, size):
    """O som de `size` segundos a partir da hora `at`, tirado das fitas. O que faltar fica em silêncio. None se nenhuma fita cobre o trecho."""
    n, hit = round(size * RATE), False
    out = bytearray(n * FRAME)
    for f, zero, long, _ in found:
        a, b = max(0, round((zero - at) * RATE)), min(n, round((zero + long - at) * RATE))
        if b - a < RATE // 10:
            continue
        with open(f, "rb") as h:
            h.seek(max(0, round((at - zero) * RATE)) * FRAME)
            raw = h.read((b - a) * FRAME)
        out[a * FRAME:a * FRAME + len(raw)] = raw
        hit = True
    return bytes(out) if hit else None


def loud(raw):
    """O pico de um trecho, de 0 a 1. Serve só para dizer se tinha alguma coisa tocando."""
    import array
    v = array.array("h", raw[:len(raw) // 2 * 2])
    return max(max(v), -min(v)) / 32768 if v else 0.
