"""A partida em vídeo enquanto você joga, e os clipes tirados dela depois.

Quem grava é o FFmpeg, que vem junto com o app. Ele pede ao Windows a imagem da janela do LoL, pela mesma porta que o OBS e o Discord usam, e a
placa de vídeo comprime. Nada encosta no jogo nem na memória dele, e nada além da janela do LoL aparece. O som é gravado à parte (sound.py) e só
encontra a imagem no clipe pronto: se ele falhar, o clipe sai mudo, mas sai. Quando a análise da partida fica pronta, só os trechos que ela aponta
viram clipe: os highlights e os seus erros. O resto é apagado.

Fora das filas que o coach analisa (ARAM, Arena, URF, treino e os outros), os highlights saem do que o próprio jogo contou ao vivo: ver moments.py. E os modos que você desmarcou em
Ajustes nem são filmados.
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from . import board, modes, moments, sound
from .clips import neat, videos
from .config import DATA
from .live import champ_key
from .window import EXE, NO_CONSOLE

WIN = sys.platform == "win32"
GAME = "League of Legends (TM) Client"
QUALITY = {"leve": (720, 30, 3.5), "boa": (1080, 30, 7), "alta": (1080, 60, 11)}         # altura, quadros por segundo e milhões de bits por segundo
LOW = 0x4000 if WIN else 0                              # prioridade abaixo do normal: o jogo passa na frente
MINE = "kind IN ('high','erro','lance') AND (who IS NULL OR who=?)"      # os clipes que saem sozinhos da gravação, da conta que está aberta
LONG = 5400                                             # nenhum pedaço passa de uma hora e meia, nem que tudo dê errado
MARGIN, SHORT, BRIEF = 1.5, 300, 60                    # folga em volta do lance, partida curta demais para guardar, e treino curto demais
MOST, TALK = 3, 90                                      # por erro: quantos momentos, e quantos segundos somados
ROOM = 4 << 30                                          # espaço livre no disco para começar a gravar
OLD = 6 * 3600                                          # gravação que não casou com partida nenhuma até aqui não casa mais
LATE = 420                                              # quanto esperar o histórico antes de cortar os clipes sem ele
AWAY = 7 * 86400                                        # a de outra conta espera a dona voltar por uma semana. Depois disso, o espaço vale mais


def engine():
    """O ffmpeg.exe que veio com o app, ou o que estiver no PC quando roda pelo código."""
    if os.environ.get("FITA_FFMPEG"):
        f = Path(os.environ["FITA_FFMPEG"])
        return f if f.is_file() else None
    if EXE:
        f = EXE.parent / "runtime" / "ffmpeg.exe"
        return f if f.is_file() else None
    f = shutil.which("ffmpeg")
    return Path(f) if f else None


def window():
    """A janela do jogo: (número dela, largura, altura, monitor, x e y dentro dele, se está na frente). None se não está aberta."""
    if not WIN:
        return None
    import ctypes
    from ctypes import wintypes as t
    u = ctypes.WinDLL("user32")
    try:
        u.SetThreadDpiAwarenessContext.argtypes, u.SetThreadDpiAwarenessContext.restype = [ctypes.c_void_p], ctypes.c_void_p
        u.SetThreadDpiAwarenessContext(-4)              # medidas em pontos de verdade, sem o zoom do Windows
    except AttributeError:
        pass
    u.FindWindowW.argtypes, u.FindWindowW.restype = [t.LPCWSTR, t.LPCWSTR], t.HWND
    u.GetClientRect.argtypes, u.ClientToScreen.argtypes = [t.HWND, ctypes.POINTER(t.RECT)], [t.HWND, ctypes.POINTER(t.POINT)]
    u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype, u.GetForegroundWindow.restype = [t.HWND, t.DWORD], t.HMONITOR, t.HWND
    h, r, p = u.FindWindowW(None, GAME), t.RECT(), t.POINT()
    if not h or not u.GetClientRect(h, ctypes.byref(r)) or not u.ClientToScreen(h, ctypes.byref(p)):
        return None
    class INFO(ctypes.Structure):
        _fields_ = [("size", t.DWORD), ("all", t.RECT), ("work", t.RECT), ("flags", t.DWORD)]
    me, i = u.MonitorFromWindow(h, 2), INFO(size=40)
    u.GetMonitorInfoW.argtypes = [t.HMONITOR, ctypes.POINTER(INFO)]
    if not u.GetMonitorInfoW(me, ctypes.byref(i)):
        return None
    x, y = max(0, p.x - i.all.left), max(0, p.y - i.all.top)
    return h, min(r.right, i.all.right - i.all.left - x), min(r.bottom, i.all.bottom - i.all.top - y), me, x, y, u.GetForegroundWindow() == h


def outputs():
    """Os monitores ligados na placa de vídeo principal, na ordem em que o FFmpeg conta. É outra ordem que a do Windows, então a conta é feita com a mesma régua dele."""
    if not WIN:
        return []
    import ctypes
    from ctypes import wintypes as t

    class DESC(ctypes.Structure):
        _fields_ = [("name", t.WCHAR * 32), ("at", t.RECT), ("on", t.BOOL), ("turn", ctypes.c_uint), ("monitor", t.HMONITOR)]

    def call(obj, slot, *args):
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        kinds = [ctypes.c_uint if isinstance(a, int) else ctypes.c_void_p for a in args]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[slot])(obj, *args)
    factory, card, out = ctypes.c_void_p(), ctypes.c_void_p(), []
    try:
        make = ctypes.WinDLL("dxgi").CreateDXGIFactory1
        make.argtypes, make.restype = [ctypes.c_void_p, ctypes.c_void_p], ctypes.c_long
        if make((ctypes.c_ubyte * 16)(*bytes.fromhex("78ae0a776ff2ba4da829253c83d1b387")), ctypes.byref(factory)) < 0:
            return []
        if call(factory, 7, 0, ctypes.byref(card)) >= 0:                     # EnumAdapters(0)
            for n in range(16):
                o, d = ctypes.c_void_p(), DESC()
                if call(card, 7, n, ctypes.byref(o)) < 0:                    # EnumOutputs(n)
                    break
                call(o, 7, ctypes.byref(d))                                  # GetDesc
                out.append(d.monitor)
                call(o, 2)                                                   # Release
            call(card, 2)
        call(factory, 2)
    except (OSError, AttributeError):
        return []
    return out


def old_windows():
    """No Windows 10, gravar uma janela pinta uma borda amarela em volta dela. Lá o app grava o pedaço da tela onde o jogo está."""
    return WIN and sys.getwindowsversion().build < 20348


_leash = None


def leash(p):
    """Prende o FFmpeg ao app: se o app cair, ele cai junto, em vez de ficar gravando sozinho."""
    global _leash
    if not WIN:
        return
    import ctypes
    from ctypes import wintypes as t
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.argtypes, k.CreateJobObjectW.restype = [ctypes.c_void_p, t.LPCWSTR], t.HANDLE
    k.SetInformationJobObject.argtypes, k.AssignProcessToJobObject.argtypes = [t.HANDLE, ctypes.c_int, ctypes.c_void_p, t.DWORD], [t.HANDLE, t.HANDLE]
    if not _leash:
        info = ctypes.create_string_buffer(144)
        struct.pack_into("<I", info, 16, 0x2000)        # fechou o app, encerra quem está preso
        _leash = k.CreateJobObjectW(None, None)
        k.SetInformationJobObject(_leash, 9, info, 144)
    k.AssignProcessToJobObject(_leash, int(p._handle))


def recipes(fps, mbps):
    """Os jeitos de gravar, do mais leve para o jogo ao mais pesado: de onde vem a imagem e quem comprime. O primeiro que funcionar neste PC fica."""
    rate = ["-b:v", f"{mbps}M", "-maxrate", f"{mbps * 1.7:.1f}M", "-bufsize", f"{mbps * 2:.1f}M", "-g", str(fps), "-bf", "0"]
    nv, amd = ["-c:v", "h264_nvenc", "-preset", "p3", "-rc", "vbr", *rate], ["-c:v", "h264_amf", "-quality", "speed", "-rc", "vbr_peak", *rate]
    qsv, mf = ["-c:v", "h264_qsv", "-preset", "veryfast", *rate], ["-c:v", "h264_mf", "-hw_encoding", "1", *rate]
    cpu = ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "3", *rate]
    mem = "hwdownload,format=bgra"                      # tira a imagem da placa: mais trabalho, mas serve quando a tela e o compressor são de placas diferentes
    gpu = [("nvenc", "", nv), ("amf", "", amd), ("qsv", "hwmap=derive_device=qsv,format=qsv,vpp_qsv=format=nv12", qsv), ("nvenc-m", mem, nv), ("amf-m", mem, amd),
           ("mf-m", mem + ",format=nv12", mf), ("cpu", mem + ",format=yuv420p", cpu)]
    gdi = [("nvenc-m", "format=bgra", nv), ("amf-m", "format=bgra", amd), ("mf-m", "format=nv12", mf), ("cpu", "format=yuv420p", cpu)]
    return [(f"{src}/{name}", tail, enc) for src, l in ((("tela", gpu), ("janela", gpu), ("gdi", gdi)) if old_windows() else (("janela", gpu), ("tela", gpu), ("gdi", gdi))) for name, tail, enc in l]


def fit(w, h, top):
    """O tamanho do vídeo: a janela, encolhida se passar da altura pedida, sempre em número par."""
    k = min(1, top / max(1, h))
    return max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)


def length(f):
    """Quantos segundos tem um .mp4, lido do cabeçalho dele."""
    with open(f, "rb") as h:
        raw = h.read(4 << 20)
    i = raw.find(b"mvhd")
    if i < 0:
        return 0.
    if raw[i + 4]:
        scale, n = int.from_bytes(raw[i + 24:i + 28], "big"), int.from_bytes(raw[i + 28:i + 36], "big")
    else:
        scale, n = int.from_bytes(raw[i + 16:i + 20], "big"), int.from_bytes(raw[i + 20:i + 24], "big")
    return n / scale if scale else 0.


def warp(marks, t):
    """Relógio da partida -> relógio de parede, pelas leituras feitas durante o jogo. Aguenta pausa."""
    if len(marks) < 2:
        return marks[0][0] + t - marks[0][1] if marks else None
    lo, hi = 0, len(marks) - 1
    if t <= marks[0][1]:
        return marks[0][0] + t - marks[0][1]
    if t >= marks[-1][1]:
        return marks[-1][0] + t - marks[-1][1]
    while hi - lo > 1:
        m = (lo + hi) // 2
        lo, hi = (m, hi) if marks[m][1] <= t else (lo, m)
    (w0, g0), (w1, g1) = marks[lo], marks[hi]
    return w0 + (w1 - w0) * (t - g0) / (g1 - g0) if g1 > g0 else w0


class Film:
    def __init__(self, svc):
        self.svc, self.cfg, self.home, self.lock = svc, svc.cfg, DATA / "gravando", threading.RLock()
        self.now = self.proc = None                     # a partida sendo gravada e o FFmpeg dela
        self.why, self.made, self.cutting, self.probing = "", None, False, False
        self.how, self.sure, self.failed = str(self.cfg["film_how"] or ""), bool(self.cfg["film_sure"]), set()
        self.gave = self.worker = self.ear = None       # partida em que desisti de gravar, quem está cuidando da câmera e quem está cuidando do som
        self.heard = None                               # que som entrou na última gravação: "jogo", "tudo" ou nada
        try:                                            # o vídeo do botão de testar mostra o seu monitor: não precisa ficar guardado
            (self.home / "teste.mp4").unlink(missing_ok=True)
        except OSError:
            pass

    able = property(lambda self: bool(engine()) and (WIN or bool(os.environ.get("FITA_FILM"))))

    def view(self):
        size, n = self.used(), self.sized[2]
        return {"able": self.able, "on": bool(self.cfg["film"]), "recording": bool(self.now and self.proc), "why": self.why, "cutting": self.cutting, "last": self.made, "clips": n, "used": size,
                "how": {"nvenc": "a placa NVIDIA", "amf": "a placa AMD", "qsv": "a placa Intel", "mf": "a placa de vídeo", "cpu": "o processador"}.get(self.how.split("/")[-1].split("-")[0]) if self.how else None,
                "screen": self.how.startswith("tela"), "sound": self.heard, "modes": [[k, t, k not in self.cfg["film_off"]] for k, t in modes.KINDS.items()]}

    # --- gravar ----------------------------------------------------------------------------------
    def command(self, key, win, out, secs=0):
        """A linha do FFmpeg para um jeito de gravar. Sem janela do jogo (teste), vale o monitor principal."""
        hwnd, w, h, screen, x, y, _ = win or (None, 1920, 1080, 0, 0, 0, True)
        seen = outputs() if hwnd and key.startswith("tela") else []
        screen = seen.index(screen) if screen in seen else 0
        part = f":video_size={w // 2 * 2}x{h // 2 * 2}:offset_x={x}:offset_y={y}" if hwnd else ""
        top, fps, mbps = QUALITY[self.cfg["film_quality"]]
        if key.endswith("/cpu"):                        # sem ajuda da placa, só o leve
            top, fps, mbps = QUALITY["leve"]
        _, tail, enc = next(r for r in recipes(fps, mbps) if r[0] == key)
        w, h = fit(w, h, top)
        src = key.split("/")[0]
        if src == "janela":
            pick = f"hwnd={hwnd}" if hwnd else "monitor_idx=0"
            grab = ["-f", "lavfi", "-i", ",".join(x for x in (f"gfxcapture={pick}:width={w}:height={h}:resize_mode=scale_aspect:max_framerate={fps}", tail) if x)]
        elif src == "tela":
            grab = ["-f", "lavfi", "-i", ",".join(x for x in (f"ddagrab=output_idx={screen}:framerate={fps}{part}", tail) if x)]
        elif WIN:
            grab = ["-f", "gdigrab", "-framerate", str(fps), *(["-i", f"title={GAME}"] if hwnd else ["-i", "desktop"]), "-vf", f"scale={w}:{h}:flags=fast_bilinear,{tail}"]
        else:                                           # só nos testes, fora do Windows
            grab = [*os.environ["FITA_FILM"].split(), "-vf", f"scale={w}:{h}:flags=fast_bilinear,{tail}"]
        # cada quadro avisa a hora em que chegou, antes de ser comprimido: é por aí que a imagem casa com o som
        return [str(engine()), "-hide_banner", "-loglevel", "warning", "-nostats", "-progress", "pipe:1", "-stats_period", "0.5", "-y", *grab, *(["-t", str(secs)] if secs else []),
                "-stats_enc_pre", "pipe:1", "-stats_enc_pre_fmt", "quadro={t}", *enc, "-an", "-cluster_time_limit", "1000", "-flush_packets", "1", str(out)]          # grava no disco a cada segundo: se cair, perde um segundo

    def spawn(self, args):
        p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_CONSOLE | LOW)
        leash(p)
        return p

    def works(self, key, win):
        try:
            f = self.home / "prova.mkv"
            self.home.mkdir(parents=True, exist_ok=True)
            p = self.spawn(self.command(key, win, f, 1.2))
            try:
                out, _ = p.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.communicate()
                return False
            frames = [int(x) for x in re.findall(rb"frame=\s*(\d+)", out)]
            if p.returncode or not frames or frames[-1] < 3:
                return False
            see = subprocess.run([str(engine()), "-loglevel", "error", "-nostdin", "-i", str(f), "-vf", "scale=32:18,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], stdin=subprocess.DEVNULL,
                                 capture_output=True, creationflags=NO_CONSOLE, timeout=15).stdout
            good = sum(x > 24 for x in see) > 12         # tela toda preta é o Windows negando a imagem, ou o jogo que ainda não desenhou nada
            self.dark |= not good
            return good
        except (OSError, subprocess.TimeoutExpired):
            return False
        finally:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass

    def choose(self, win=None):
        """Descobre o jeito mais leve que funciona neste PC, e lembra dele."""
        keys = [r[0] for r in recipes(30, 7)]
        if not WIN:
            keys = [k for k in keys if k.startswith("gdi")]
        elif win and win[3] not in outputs():           # o monitor do jogo está ligado em outra placa: gravar a tela pegaria a errada
            keys = [k for k in keys if not k.startswith("tela")]
        if self.how in keys and self.how not in self.failed and (self.sure or not win):
            return self.how
        for k in sorted(keys, key=lambda k: k != self.how):                # o que já serviu antes vai primeiro
            if k not in self.failed and self.works(k, win):
                self.remember(k, bool(win))
                return k
            self.failed.add(k)
        self.failed.clear()
        self.remember("", False)
        return None

    def remember(self, key, sure):
        """O teste sem o LoL aberto só prova que o monitor grava. A janela do jogo é conferida uma vez, na primeira partida."""
        if (key, sure) != (self.how, self.sure):
            self.how, self.sure = key, sure
            self.cfg.update({"film_how": key, "film_sure": sure})

    def feed(self, g, x):
        """Cada leitura da partida ao vivo passa por aqui: a primeira liga a câmera, e todas acertam o relógio e anotam o que o jogo contou."""
        if not (self.cfg["film"] and self.able):
            return
        try:
            self._feed(x["s"]["t"], champ_key(x["me"]), time.time(), x.get("riot_id"), g["gameData"].get("gameMode") or "CLASSIC")
            with self.lock:
                if self.now:
                    self.now["log"] = moments.note(self.now.get("log"), g, x, self.svc.hud.key)
        except Exception:                               # filmar é um extra: se der errado, os painéis e a análise seguem
            traceback.print_exc()

    def _feed(self, t, champ, wall, who=None, mode="CLASSIC"):
        with self.lock:
            r = self.now
            if r and (r["champ"] != champ or r.get("who") != who or r.get("mode", mode) != mode or r["marks"] and t < r["marks"][-1][1] - 5):          # outro campeão ou outro modo, ou o relógio voltou: é outra partida
                self.end()
            if not self.now:
                if self.gave and self.gave[0] == champ and t >= self.gave[1]:
                    self.gave = champ, t                # desisti desta partida, e ela ainda é a mesma
                    return
                self.begin(int(wall - t), champ, t, who, mode)
            if self.now:
                if not self.now["marks"] or t > self.now["marks"][-1][1]:
                    self.now["marks"].append([round(wall, 2), t])
                self.seen = wall
                if len(self.now["marks"]) % 15 == 1:
                    self.save()

    seen, dark = 0, False

    def asked(self, reel):
        """Você quer filmar este modo? Anota a fila na gravação. Se o cliente não disser qual é, e o modo sozinho não resolver, filma."""
        try:
            q = (((self.svc.client.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}).get("queue") or {}).get("id")
        except RuntimeError:
            q = None
        reel["queue"], mode = q, reel.get("mode") or "CLASSIC"
        return q is None and mode == "CLASSIC" or board.kind(q, mode) not in self.cfg["film_off"]

    def begin(self, started, champ, t=0, who=None, mode="CLASSIC"):
        self.why, self.gave = "", None
        self.home.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.home).free < ROOM:
            self.why, self.gave = "Menos de 4 GB livres no disco, então esta partida não foi gravada.", (champ, t)
            return
        # o app fechou e abriu no meio da partida? Continua a mesma gravação, em mais um pedaço
        same = next((r for r in self.reels() if r["champ"] == champ and abs(r["started"] - started) < 120 and r["marks"] and r["marks"][-1][1] <= t), None)
        self.now, self.seen, self.falls = same or {"started": started, "champ": champ, "who": who, "mode": mode, "parts": [], "marks": []}, time.time(), 0
        self.worker = threading.Thread(target=self.follow, args=(self.now,), daemon=True)
        self.worker.start()
        self.ear = None
        if self.cfg["film_sound"] != "nao" and sound.able():
            self.ear = threading.Thread(target=self.hear, args=(self.now,), daemon=True)
            self.ear.start()

    def hear(self, reel):
        """Grava o som enquanto a partida é gravada: um processo só dele, e outro se ele cair ou se o jogo reabrir."""
        p, who, tries = None, 0, 0
        try:
            while self.now is reel and tries < 6:
                win = window()
                pid = sound.owner(win[0]) if win else 0
                if reel["parts"] and (pid or not WIN) and (not p or pid != who or p.poll() is not None):          # só depois que a imagem começou: sem ela, som não serve para nada
                    sound.finish(p)
                    f, who, tries = self.home / f"{reel['started']}-{int(time.time() * 10)}.pcm", pid, tries + 1
                    reel.setdefault("sound", []).append(str(f))
                    p = sound.start(f, pid, self.cfg["film_sound"])
                time.sleep(.5)
        except Exception:                               # som é um extra: se der errado, a imagem segue
            traceback.print_exc()
        finally:
            sound.finish(p)

    def follow(self, reel):
        """Mantém a câmera ligada até a partida acabar. Se ela cair no meio, sobe outra e a gravação continua em mais um pedaço."""
        p, blank, skip = None, 0, not self.asked(reel)
        try:
            while self.now is reel and self.falls < 8 and not skip:
                win = window()
                if WIN and (not win or min(win[1:3]) < 200):          # fechada, ou minimizada: não tem o que filmar
                    if time.time() - self.seen > 12:
                        break
                    time.sleep(1)
                    continue
                if win and not win[6] and not (self.how or recipes(30, 7)[0][0]).startswith("janela"):
                    time.sleep(.5)                      # gravando a tela, só vale com o jogo na frente: o resto do seu PC não interessa
                    if time.time() - self.seen > 12:
                        break
                    continue
                self.dark = False
                key = self.choose(win)
                if not key and self.dark and blank < 3:             # só veio preto: pode ser o jogo ainda abrindo
                    blank += 1
                    time.sleep(12)
                    continue
                if not key:
                    self.why = "Nenhum jeito de gravar funcionou neste PC. Confira se o driver da placa de vídeo está atualizado."
                    break
                f = self.home / f"{reel['started']}-{int(time.time())}.mkv"
                part = {"file": str(f), "zero": None, "how": key}
                p = self.proc = self.spawn(self.command(key, win, f, LONG))
                reel["parts"].append(part)
                born, err, away = time.time(), [], False
                threading.Thread(target=self.clock, args=(p, part), daemon=True).start()
                threading.Thread(target=lambda p=p: err.extend(p.stderr.read()[-1500:].decode("utf-8", "replace").splitlines()), daemon=True).start()
                while p.poll() is None and self.now is reel and time.time() - self.seen < 12:
                    time.sleep(.4)
                    if win and not key.startswith("janela"):          # saiu do jogo ou mudou a janela de lugar: fecha o pedaço, e abre outro na volta
                        now = window()
                        away = bool(now) and (not now[6] or now[1:6] != win[1:6])
                        if away:
                            break
                part["done"] = True
                if p.poll() is None:                     # a partida acabou, ou você saiu do jogo: pede para fechar o arquivo direito
                    self.hush(p)
                    if away:
                        continue
                    break
                if time.time() - born < 6 and not (WIN and not window()):          # nem começou: este jeito não serve para a janela do jogo
                    print(f"! gravação: {key} caiu logo. {' | '.join(err[-3:])}")
                    self.failed.add(key)
                    reel["parts"].remove(part)
                    f.unlink(missing_ok=True)
                self.falls += 1
            if self.falls >= 8:
                self.why = "A gravação caiu várias vezes nesta partida, então parei de tentar. O detalhe está em fita.log."
        except Exception:
            traceback.print_exc()
            self.why = "A gravação parou por um erro. O detalhe está em fita.log."
        finally:
            quiet = self.ear
            with self.lock:
                if self.proc is p:
                    self.proc = None
                if self.now is reel:
                    self.now = None
                    if self.why or skip:                 # não deu nesta, ou não é para filmar: tentar de novo a cada leitura só atrapalharia o jogo
                        self.gave = reel["champ"], reel["marks"][-1][1] if reel["marks"] else 0
            if quiet and quiet.is_alive():               # o som fecha o arquivo dele antes de alguém contar com ele
                quiet.join(8)
            with self.lock:
                reel["ended"] = time.time()
                if self.now and self.now["started"] == reel["started"]:          # a mesma partida já continua em outro pedaço, e quem cuida dos arquivos agora é ela
                    pass
                elif reel["parts"] and reel["marks"] and reel["marks"][-1][1] > (BRIEF if modes.of(reel.get("mode") or "CLASSIC").drill else SHORT):
                    self.save(reel)
                else:
                    self.drop(reel)

    @staticmethod
    def hush(p):
        try:
            p.stdin.write(b"q")
            p.stdin.flush()
            p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            p.wait(12)
        except subprocess.TimeoutExpired:
            p.kill()

    @staticmethod
    def clock(p, part):
        """A que horas o vídeo começou: o menor atraso entre o relógio de parede e a hora que cada quadro diz ter. E quanto já está gravado."""
        for line in p.stdout:
            now = time.time()
            try:
                if line.startswith(b"quadro="):
                    at = float(line[7:])
                elif line.startswith(b"out_time_us="):
                    at = part["len"] = int(line[12:]) / 1e6
                else:
                    continue
            except ValueError:                          # "N/A" antes do primeiro quadro
                continue
            if at > .3:
                part["zero"] = min(part["zero"] or now - at, now - at)

    def end(self):
        with self.lock:
            self.now = None

    def close(self):
        """O app está fechando: termina o arquivo antes."""
        self.end()
        if self.worker and self.worker.is_alive():
            self.worker.join(15)

    def save(self, reel=None):
        reel = reel or self.now
        try:
            (self.home / f"{reel['started']}.json").write_text(json.dumps(reel), "utf-8")
        except OSError as e:
            print(f"! gravação: {e}")

    def drop(self, reel):
        for f in (*self.home.glob(f"{reel['started']}-*.*"), self.home / f"{reel['started']}.json"):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass

    # --- tirar os clipes -------------------------------------------------------------------------------
    def reels(self):
        """As gravações prontas esperando a partida aparecer no histórico."""
        out = []
        for f in sorted(self.home.glob("*.json")) if self.home.is_dir() else []:
            try:
                r = json.loads(f.read_text("utf-8"))
                r["parts"] = [p for p in r["parts"] if p.get("zero") and Path(p["file"]).is_file()]
            except (OSError, ValueError, KeyError):
                f.unlink(missing_ok=True)
                continue
            if not (self.now and self.now["started"] == r["started"]):
                out.append(r)
        return out

    def ours(self, reel):
        """A gravação é da conta que está aberta? Quem diz é o próprio jogo, pelo Riot ID de quem estava jogando."""
        me = self.svc.db.get("riot_id")
        return not reel.get("who") or not me or reel["who"].lower() == me.lower()

    def placed(self, champ, started):
        """A linha dela na lista de partidas, que tem as de todos os modos."""
        return self.svc.db.one("SELECT * FROM board WHERE who=? AND champ=? AND ABS(ts/1000-?)<300 ORDER BY ABS(ts/1000-?) LIMIT 1", self.svc.db.get("owner"), champ, started, started)

    def torn(self, champ, kind, started, last):
        """É pedaço de uma partida que está na lista com outro campeão? Até a 1.1.22, o Viego possuindo alguém partia a gravação em duas. `last`: até que segundo da partida ela vai."""
        rows = self.svc.db.all("SELECT queue, mode FROM board WHERE who=? AND ABS(ts/1000-?)<300 AND duration+30>?", self.svc.db.get("owner"), started, last) if champ else []
        return any(board.kind(r["queue"], r["mode"]) == kind for r in rows) and not self.placed(champ, started)

    def coached(self, queue, mode):
        """O coach analisa partida desta fila?"""
        return mode == "CLASSIC" and queue in self.cfg["queues"]

    def ripe(self):
        """Tem gravação que o histórico não vai resolver? Treino sozinho nem aparece nele, e com o cliente fechado ele não é lido."""
        for r in self.reels() if not self.cutting else []:
            wait = 5 if modes.of(r.get("mode") or "CLASSIC").drill else LATE
            if r.get("log") and r.get("ended") and time.time() - r["ended"] > wait and time.time() - r.get("failed", 0) > 1800 and self.ours(r) and self.loose(r):
                return True
        return False

    def loose(self, r, late=False):
        """Partida que o coach não analisa: (a linha dela, os highlights tirados do que o jogo contou ao vivo, o que guardar). None enquanto for melhor esperar."""
        log, db = r.get("log"), self.svc.db
        if not log:
            return None
        champ, mode = log["people"][log["me"]][0], log["mode"]
        row = self.placed(champ, r["started"])
        if row and self.coached(row["queue"], row["mode"]) and row["match_id"] not in (db.get("skipped") or []) and not late:
            return None                                  # essa o coach ainda vai ler, e os clipes saem da análise
        if not row and not late:
            maybe = self.coached(r.get("queue"), mode) or r.get("queue") is None and mode == "CLASSIC"
            if maybe or time.time() - (r.get("ended") or time.time()) < (5 if modes.of(mode).drill else LATE):
                return None                              # o histórico demora um pouco para trazer a partida que acabou
        queue = row["queue"] if row else r.get("queue")
        high = moments.find(log, self.svc.st.champ_name, row and row["place"])
        tale = {"champ": champ, "kind": board.kind(queue, mode), "name": board.title(queue, mode, db.get("queue_names") or {}), "win": bool(row["win"]) if row else log["win"], "place": row["place"] or None if row else None,
                "kda": [row["k"], row["d"], row["a"]] if row else log["kda"], "high": high}
        return {"match_id": row["match_id"] if row else f"vivo_{r['started']}", "champ": champ, "ts": row["ts"] if row else r["started"] * 1000}, high, tale

    def settle(self):
        """Clipe que saiu antes de a partida aparecer no histórico ganha a partida dele assim que ela chega."""
        db = self.svc.db
        for p in db.all("SELECT match_id, ts, data FROM plays WHERE who=? AND match_id LIKE 'vivo_%'", db.get("owner")):
            tale = json.loads(p["data"])
            row = self.placed(tale["champ"], p["ts"] / 1000)
            if row:
                tale.update(win=bool(row["win"]), kda=[row["k"], row["d"], row["a"]], place=row["place"] or None, kind=board.kind(row["queue"], row["mode"]), name=board.title(row["queue"], row["mode"], db.get("queue_names") or {}))
                db.run("UPDATE OR REPLACE plays SET match_id=?, ts=?, data=? WHERE who=? AND match_id=?", row["match_id"], row["ts"], json.dumps(tale, ensure_ascii=False), db.get("owner"), p["match_id"])
                db.run("UPDATE clips SET match_id=? WHERE match_id=?", row["match_id"], p["match_id"])
            elif self.torn(tale["champ"], tale["kind"], p["ts"] / 1000, max((t for h in tale["high"] for t in h["at"]), default=0)):          # as mesmas jogadas já estão na partida certa
                for c in db.all("SELECT id, file FROM clips WHERE match_id=?", p["match_id"]):
                    try:
                        os.unlink(c["file"])
                    except OSError:
                        pass
                    db.run("DELETE FROM clips WHERE id=?", c["id"])
                db.run("DELETE FROM plays WHERE who=? AND match_id=?", db.get("owner"), p["match_id"])
                self.used(True)

    def harvest(self):
        """Casa cada gravação com a partida dela e corta os clipes. Chamado sempre que o histórico é lido."""
        if self.cutting or not engine():
            return
        self.settle()
        todo = self.reels()
        names = {str(r["started"]) for r in (*todo, *([self.now] if self.now else []))}
        for f in self.home.glob("*-*.*") if self.home.is_dir() else []:          # sobra de queda de luz: arquivo que ninguém sabe de que partida é
            if re.fullmatch(r"\d+-\d+", f.stem) and f.stem.split("-")[0] not in names:
                try:
                    f.unlink()
                except OSError:
                    pass
        if not todo:
            return
        self.cutting = True

        def run():
            try:
                for r in todo:
                    if self.now and self.now["started"] == r["started"]:          # o app reabriu no meio dela, e a câmera voltou
                        continue
                    try:
                        self.tend(r)
                    except Exception:
                        traceback.print_exc()
                        self.why = "Não consegui cortar os clipes da última partida. O detalhe está em fita.log."
                        r["fails"], r["failed"] = r.get("fails", 0) + 1, time.time()
                        self.save(r) if r["fails"] < 3 else self.drop(r)          # tenta de novo mais tarde, mas não para sempre
                self.trim()
            except Exception:
                traceback.print_exc()
            finally:
                self.cutting = False
                self.svc.db.close()
        threading.Thread(target=run, daemon=True).start()

    def tend(self, r):
        """Uma gravação pronta: corta os clipes dela se já dá, espera se ainda não dá, e apaga quando não serve mais."""
        svc, age = self.svc, time.time() - r["started"]
        if not self.ours(r):                             # você trocou de conta antes de os clipes saírem: ela espera a dona voltar
            if not r["parts"] or age > AWAY:
                self.drop(r)
            return
        if not r["parts"]:
            return self.drop(r)
        row = svc.db.one("SELECT match_id, champ, ts FROM mine WHERE champ=? AND ABS(ts/1000-?)<300 ORDER BY ABS(ts/1000-?) LIMIT 1", svc.st.by_id.get(r["champ"]), r["started"], r["started"])
        if row:
            n = self.cut(r, row, svc.report(row["match_id"]))
        else:
            log = r.get("log")
            if log and self.torn(log["people"][log["me"]][0], board.kind(r.get("queue"), log["mode"]), r["started"], log["end"]):
                return self.drop(r)
            got = self.loose(r, age > OLD)
            if not got:
                if age > OLD:
                    self.drop(r)
                return
            row, high, tale = got
            if high:                                     # guarda antes de cortar: a tela já sabe da jogada quando o vídeo aparece
                svc.db.run("INSERT OR REPLACE INTO plays(who,match_id,ts,data) VALUES(?,?,?,?)", svc.db.get("owner"), row["match_id"], row["ts"], json.dumps(tale, ensure_ascii=False))
            n = self.cut(r, row, {"high": high}, tale["name"])
        self.made = {"match": row["match_id"], "champ": svc.st.champ_name(row["champ"]), "clips": n, "at": int(time.time())}
        self.drop(r)

    @staticmethod
    def wanted(rep):
        """O que vale virar vídeo: cada highlight, os momentos de cada erro seu e os lances que o parecer cita. Momento que já está em outro clipe não se repete."""
        out = [{"kind": "high", "title": h["title"], "cuts": [list(c) for c in h["cuts"]], "score": h["score"]} for h in rep.get("high") or []]

        def add(kind, title, a, b):
            inside = lambda c: min(b, c[1]) - max(a, c[0]) >= .75 * (b - a)
            if not any(inside(c) for o in out if o["kind"] != "high" or len(o["cuts"]) == 1 for c in o["cuts"]):
                out.append({"kind": kind, "title": title, "cuts": [[a, b]], "score": 0})
        for f in rep.get("findings") or []:
            spent = 0
            for a, b, *_ in (f.get("clips") or [])[:MOST]:
                if spent and spent + b - a > TALK:       # minuto inteiro de farm: um já mostra o problema
                    break
                add("erro", f["title"], a, b)
                spent += b - a
        m = rep.get("map") or {}
        for p in m.get("story") or []:                  # objetivo e luta têm o que assistir. O fim da fase de rotas é só um minuto no relógio
            if p["key"] in ("objetivos", "decisao", "fim") and p.get("t"):
                o = next((o for o in m.get("objs") or [] if abs(o["t"] - p["t"]) < 2), None) if p["key"] == "objetivos" else None
                add("lance", f"{o['name']} para eles" if o else "A última luta" if p["key"] == "fim" else p["title"], max(0, p["t"] - 9), p["t"] + 13)
        return out

    def where(self, reel, a, b):
        """O pedaço do vídeo com aquele trecho da partida: (arquivo, começo, fim). None se a câmera não estava ligada."""
        wa, wb = warp(reel["marks"], a), warp(reel["marks"], b)
        for p, after in zip(reel["parts"], [*[q["zero"] for q in reel["parts"][1:]], math.inf]):
            x, y = wa - p["zero"], wb - p["zero"]
            end = min(after - p["zero"], p.get("len") or math.inf) if p.get("done") else after - p["zero"]          # app caiu no meio? O tamanho anotado é velho
            if y > 2 and x < end - 2:
                return p["file"], max(0, x), min(y, end)
        return None

    def cut(self, reel, row, rep, mode=""):
        made, day = 0, time.strftime("%d-%m-%Y", time.localtime(row["ts"] / 1000))
        champ, tapes = self.svc.st.champ_name(row["champ"]), sound.tapes(reel.get("sound") or [])
        self.heard = None
        for w in self.wanted(rep):
            folder = videos() / {"high": "Highlights", "erro": "Erros"}.get(w["kind"], "Lances")
            folder.mkdir(parents=True, exist_ok=True)
            pieces, cuts, off, spans = [], [], 0., []
            for n, (a, b) in enumerate(w["cuts"][:8]):
                at = self.where(reel, a - MARGIN, b + MARGIN)
                if not at:
                    continue
                src, x, y = at
                f = self.home / f"corte-{reel['started']}-{n}.mp4"
                self.tool("-ss", f"{x:.2f}", "-i", src, "-t", f"{y - x:.2f}", "-map", "0:v:0", "-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", f)
                size = length(f) if f.is_file() else 0
                if size < 1:
                    f.unlink(missing_ok=True)
                    continue
                part = next(p for p in reel["parts"] if p["file"] == src)
                first = part["zero"] + self.keyframe(src, x)
                cuts.append([round(self.game_time(reel["marks"], t), 2) for t in (first, first + size)] + [round(off, 2)])
                pieces.append(f)
                spans.append((first, size))
                off += size
            if not pieces:
                continue
            at = int(w["cuts"][-1][0])
            dest = self.free(folder, neat(f"{champ} {w['title']}{' ' + mode if mode else ''} {day} {at // 60:02d}m{at % 60:02d}"))
            if len(pieces) > 1:
                names = self.home / "lista.txt"
                names.write_text("".join(f"file '{p.name}'\n" for p in pieces), "utf-8")
                self.tool("-f", "concat", "-safe", "0", "-i", names, "-c", "copy", "-movflags", "+faststart", dest)
                names.unlink(missing_ok=True)
            else:
                shutil.move(str(pieces[0]), str(dest))
            for p in pieces:
                p.unlink(missing_ok=True)
            if not dest.is_file():
                continue
            if self.dub(tapes, dest, spans):
                self.heard = tapes[-1][3]
            self.svc.db.run("INSERT INTO clips(match_id,a,b,file,title,made,kind,cuts,score,who) VALUES(?,?,?,?,?,?,?,?,?,?)", row["match_id"], cuts[0][0], cuts[-1][1], str(dest), w["title"], int(time.time()), w["kind"], json.dumps(cuts), w["score"], self.svc.db.get("owner"))
            made += 1
        return made

    def dub(self, tapes, video, spans):
        """Põe o som num vídeo pronto. `spans` diz de que hora é cada trecho dele. Deu errado? Fica o vídeo mudo, que já estava inteiro."""
        raw, new = self.home / "som.pcm", video.with_suffix(".som.mp4")
        try:
            parts = [sound.piece(tapes, at, size) for at, size in spans]
            if not any(parts):
                return False
            raw.write_bytes(b"".join(p or bytes(round(size * sound.RATE) * sound.FRAME) for p, (_, size) in zip(parts, spans)))
            if self.tool("-i", video, "-f", "s16le", "-ar", sound.RATE, "-ac", 2, "-i", raw, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", new) and length(new) > length(video) - 1:
                os.replace(new, video)
                return True
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"! o som não entrou no clipe: {e}")
        finally:
            for f in (raw, new):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
        return False

    def keyframe(self, src, x):
        """O segundo em que o corte começa de verdade: o vídeo só abre em quadro-chave, então ele recua até o anterior."""
        r = subprocess.run([str(engine()), "-loglevel", "error", "-nostdin", "-ss", f"{x:.2f}", "-copyts", "-i", str(src), "-map", "0:v:0", "-frames:v", "1", "-c", "copy", "-f", "framecrc", "-"],
                           stdin=subprocess.DEVNULL, capture_output=True, creationflags=NO_CONSOLE | LOW, timeout=60).stdout.decode("ascii", "replace")
        base, line = re.search(r"#tb 0: (\d+)/(\d+)", r), re.search(r"(?m)^0,\s*-?\d+,\s*(-?\d+),", r)
        return int(line.group(1)) * int(base.group(1)) / int(base.group(2)) if base and line else x

    @staticmethod
    def game_time(marks, wall):
        return warp([[g, w] for w, g in marks], wall)

    @staticmethod
    def free(folder, name):
        f, k = folder / f"{name}.mp4", 1
        while f.exists():
            k += 1
            f = folder / f"{name} - {k}.mp4"
        return f

    def tool(self, *args):
        r = subprocess.run([str(engine()), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, creationflags=NO_CONSOLE | LOW, timeout=120)
        if r.returncode:
            print(f"! corte: {r.stderr[-400:].decode('utf-8', 'replace').strip()}")
        return r.returncode == 0

    # --- espaço em disco ----------------------------------------------------------------------------------
    sized = (0, 0, 0)                                   # quando medi, quantos bytes e quantos vídeos ainda existem

    def used(self, fresh=False):
        if not fresh and time.time() - self.sized[0] < 30:
            return self.sized[1]
        size = n = 0
        for r in self.svc.db.all(f"SELECT file FROM clips WHERE {MINE}", self.svc.db.get("owner")):
            try:
                size += os.path.getsize(r["file"])
                n += 1
            except OSError:
                pass
        self.sized = time.time(), size, n
        return size

    def trim(self):
        """Passou do espaço que você deixou para esta conta? Saem primeiro os erros mais antigos, depois os highlights mais fracos. O que você gravou na mão nunca sai."""
        rows = self.svc.db.all(f"SELECT id, file FROM clips WHERE {MINE} ORDER BY kind='high', kind='erro', CASE WHEN kind='high' THEN score ELSE 0 END, id", self.svc.db.get("owner"))
        size, top = self.used(True), self.cfg["film_space"] * 1e9
        for r in rows:
            if size <= top:
                break
            try:
                size -= os.path.getsize(r["file"])
                os.unlink(r["file"])
            except OSError:
                pass
            self.svc.db.run("DELETE FROM clips WHERE id=?", r["id"])
        self.used(True)

    # --- experimentar -------------------------------------------------------------------------------------------
    def test(self):
        """Quatro segundos de vídeo agora, para você ver se este PC grava: a janela do LoL, se estiver aberta, ou o monitor principal."""
        if not self.able:
            raise RuntimeError("Gravar só funciona no aplicativo instalado no Windows.")
        if self.now:
            raise RuntimeError("Já tem uma partida sendo gravada.")
        if self.probing:
            raise RuntimeError("O teste já está rodando.")
        self.probing = True
        try:
            win = window()
            self.failed.clear()
            self.how = ""
            key = self.choose(win)
            if not key:
                raise RuntimeError("Nenhum jeito de gravar funcionou neste PC. Confira se o driver da placa de vídeo está atualizado.")
            self.home.mkdir(parents=True, exist_ok=True)
            raw, out, tape = self.home / "teste.mkv", self.home / "teste.mp4", self.home / "teste.pcm"
            mode, part, ear = self.cfg["film_sound"], {"zero": None}, None
            if mode != "nao" and sound.able():          # sem o LoL aberto não tem som do jogo para pedir: vale o que estiver tocando
                ear = sound.start(tape, sound.owner(win[0]) if win else 0, mode if win else "tudo")
                time.sleep(1.5)
            p = self.spawn(self.command(key, win, raw, 4))
            t = threading.Thread(target=self.clock, args=(p, part), daemon=True)
            t.start()
            try:
                p.wait(40)
            except subprocess.TimeoutExpired:
                p.kill()
            t.join(5)
            sound.finish(ear)
            self.tool("-i", raw, "-c", "copy", "-movflags", "+faststart", out)
            raw.unlink(missing_ok=True)
            if not out.is_file() or length(out) < 2:
                raise RuntimeError("O teste gravou, mas o vídeo saiu vazio.")
            found = sound.tapes([tape]) if ear else []
            heard = sound.piece(found, part["zero"], length(out)) if found and part["zero"] else None
            dubbed = bool(heard) and self.dub(found, out, [(part["zero"], length(out))])
            for f in (tape, tape.with_suffix(".som")):
                f.unlink(missing_ok=True)
            self.why = ""
            return {"url": f"/clip/teste.mp4?{int(time.time())}", "how": self.view()["how"], "window": bool(win), "sound": None if mode == "nao" else found[0][3] if dubbed else False, "loud": bool(heard) and sound.loud(heard) > .004}
        finally:
            self.probing = False

    def sample(self):
        f = self.home / "teste.mp4"
        return f if f.is_file() else None
