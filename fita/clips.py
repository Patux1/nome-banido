"""Clipes em vídeo: abre o replay pelo cliente do LoL, leva a câmera até o lance e usa o gravador que já vem no jogo.

Nada disso roda durante uma partida sua. O replay é outro processo do jogo, sem adversário nenhum, e a Riot oferece essa porta para quem faz
vídeo: ela só abre com EnableReplayApi=1 no game.cfg, que o app liga quando você pede, guardando antes uma cópia do arquivo.

Limites que são do LoL: replay só abre no patch em que a partida foi jogada, e o cliente aceita uns dez downloads por hora.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
from pathlib import Path

from . import live
from .client import ClientClosed, ClientError, install_dirs
from .config import DATA
from .tracks import gap

CFG = (("Config", "game.cfg"), ("Game", "Config", "game.cfg"), ("DATA", "CFG", "game.cfg"))
HIGH, TILT = 2900, 56                                  # altura da câmera e inclinação: o ângulo de sempre do jogo, mais aberto
LEAD = 1500                                            # até onde a câmera recua para mostrar de onde a pessoa veio
CLEAN = ("interfaceTimeline", "interfaceReplay", "interfaceChat", "interfaceTarget")
BODY = {"componentType": "replay-button_match-history"}
FREE = (None, "None", "Lobby", "EndOfGame", "PreEndOfGame", "WaitingForStats", "TerminatedInError", "WatchInProgress")
WHY = {"incompatible": "O LoL só abre o replay no patch em que a partida foi jogada, e esta é de outro.", "missingOrExpired": "O LoL não guarda mais o replay desta partida.", "lost": "O LoL não guarda mais o replay desta partida.",
       "unsupported": "O LoL não guarda replay deste tipo de partida."}


class Stopped(RuntimeError):
    pass


def known(guid, name):
    """Pasta do Windows (Vídeos, Documentos), mesmo que a pessoa tenha mudado de lugar ou deixado no OneDrive."""
    if sys.platform == "win32":
        import ctypes
        try:
            raw = bytes.fromhex(guid.replace("-", ""))
            g = (ctypes.c_byte * 16)(*[b - 256 if b > 127 else b for b in raw[3::-1] + raw[5:3:-1] + raw[7:5:-1] + raw[8:]])
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0 and out.value:
                return Path(out.value)
        except (OSError, AttributeError, ValueError):
            pass
    return Path.home() / name


def videos():
    return Path(os.environ["FITA_VIDEOS"]) if os.environ.get("FITA_VIDEOS") else known("18989B1D-99B5-455B-841C-AB7C74E4DDFC", "Videos") / "Nome Banido"


def lol_highlights():
    return Path(os.environ["FITA_LOLVIDEOS"]) if os.environ.get("FITA_LOLVIDEOS") else known("FDD39AD0-238F-46AF-ADB4-6C85480369C7", "Documents") / "League of Legends" / "Highlights"


def neat(text):
    """Nome de arquivo sem nada que o Windows ou o navegador estranhe."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w .-]", "", text)).strip(" .")[:90]


class Clips:
    patience = 1.                                      # multiplica as esperas; os testes baixam

    def __init__(self, svc):
        self.svc, self.lock, self.halt = svc, threading.Lock(), threading.Event()
        self.job = {"kind": "", "text": "", "done": 0, "total": 0, "made": 0, "error": None, "ended": 0}
        self.busy, self.pid = False, 0                 # o processo do replay aberto pelo app

    supported = property(lambda self: sys.platform == "win32" or bool(os.environ.get("FITA_VIDEOS")))

    # --- o que já existe ------------------------------------------------------------------
    def patch(self):
        return ".".join(str((self.svc.st.raw or {}).get("version") or "").split(".")[:2])

    def view(self):
        return {"list": self.list(), "patch": self.patch(), "ready": self.ready() if self.supported else None, "supported": self.supported, "busy": self.busy, "job": self.job, "folder": str(videos()) if self.supported else None}

    def claim(self):
        """Clipe de versão antiga não dizia de que conta era. Se a partida dele é desta, ele é desta."""
        self.svc.db.run("UPDATE clips SET who=? WHERE who IS NULL AND match_id IN (SELECT match_id FROM mine)", self.svc.db.get("owner"))

    def list(self):
        """Os vídeos da conta que está aberta. Os das outras continuam na pasta, e voltam para cá quando ela voltar."""
        out = []
        for r in self.svc.db.all("SELECT * FROM clips WHERE who IS NULL OR who=? ORDER BY id DESC", self.svc.db.get("owner")):
            if Path(r["file"]).is_file():              # apagou o vídeo na pasta? Ele some daqui também
                out.append({"match": r["match_id"], "a": r["a"], "b": r["b"], "title": r["title"], "url": f"/clip/c{r['id']}{Path(r['file']).suffix}", "own": False, "kind": r["kind"] or "replay", "cuts": json.loads(r["cuts"]) if r["cuts"] else [[r["a"], r["b"], 0]]})
        if not self.supported:
            return out
        mine = {r["match_id"].split("_")[-1]: r["match_id"] for r in self.svc.db.all("SELECT match_id FROM mine")}
        for n, f in enumerate(self._own()):
            game = next((g for g in re.findall(r"\d{7,}", f.name) if g in mine), None)
            out.append({"match": mine.get(game), "a": -1, "b": -1, "title": f.stem.replace("_", " "), "url": f"/clip/l{n}.webm", "own": True, "kind": "lol", "cuts": []})
        return out

    @staticmethod
    def _own():
        """O que a pessoa gravou na mão, com o gravador do replay do LoL."""
        try:
            return sorted(lol_highlights().glob("*.webm"), key=lambda f: -f.stat().st_mtime)[:60]
        except OSError:
            return []

    def file(self, key):
        """O caminho de um vídeo da lista. Só sai daqui o que está nela."""
        if key == "teste.mp4":
            return self.svc.film.sample()
        m = re.fullmatch(r"([cl])(\d+)\.(?:webm|mp4)", key)
        if not m:
            return None
        n = min(int(m.group(2)), 2 ** 40)
        if m.group(1) == "c":
            r = self.svc.db.one("SELECT file FROM clips WHERE id=?", n)
            f = Path(r["file"]) if r else None
        else:
            own = self._own()
            f = own[n] if n < len(own) else None
        return f if f and f.is_file() else None

    def open_folder(self):
        videos().mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(videos())

    # --- a opção do LoL -------------------------------------------------------------------------
    def config(self):
        """O game.cfg da instalação do LoL, ou None."""
        for d in install_dirs(self.svc.cfg["lol_dir"]):
            for parts in CFG:
                f = d.joinpath(*parts)
                if f.is_file():
                    return f
        return None

    def ready(self):
        """A opção está ligada? None quando não dá para achar o arquivo."""
        f = self.config()
        if not f:
            return None
        try:
            return bool(re.search(r"(?im)^\s*EnableReplayApi\s*=\s*1\s*$", f.read_bytes().decode("latin-1")))
        except OSError:
            return None

    def enable(self):
        """Liga EnableReplayApi=1 em [General], sem mexer em mais nada do arquivo."""
        f = self.config()
        if not f:
            raise RuntimeError("Não encontrei o game.cfg do LoL. Confira a pasta do LoL em Ajustes e entre em uma partida pelo menos uma vez para o jogo criar o arquivo.")
        if self.ready():
            return
        if self._playing():
            raise RuntimeError("O jogo está aberto. Feche a partida ou o replay e tente de novo: ele regrava esse arquivo quando fecha.")
        text = f.read_bytes().decode("latin-1")
        end = "\r\n" if "\r\n" in text else "\n"
        new, n = re.subn(r"(?im)^(\s*EnableReplayApi\s*=).*?(\r?)$", r"\g<1>1\g<2>", text)
        if not n:
            new, n = re.subn(r"(?im)^(\[General\][^\r\n]*)(\r?\n|$)", lambda m: m.group(1) + end + "EnableReplayApi=1" + end, text, count=1)
        if not n:
            new = "[General]" + end + "EnableReplayApi=1" + end + text
        try:
            keep = DATA / "game-antes-do-app.cfg"
            if not keep.exists():
                keep.write_bytes(text.encode("latin-1"))
            f.write_bytes(new.encode("latin-1"))
        except OSError as e:
            raise RuntimeError(f"O Windows não deixou mudar o game.cfg ({e.strerror}). Abra o arquivo no Bloco de Notas e acrescente EnableReplayApi=1 embaixo de [General]: {f}") from None

    # --- conversa com o replay ---------------------------------------------------------------------
    def nap(self, s):
        if self.halt.wait(s * self.patience):
            raise Stopped()

    def ask(self, path, body=None, tries=5):
        """O jogo derruba a conexão de vez em quando, principalmente logo depois de um pulo no tempo."""
        for n in range(tries):
            try:
                return live.call("/replay/" + path, body, 5)
            except urllib.error.HTTPError as e:
                if n == tries - 1:
                    raise RuntimeError(f"O replay não aceitou um comando (erro {e.code} em {path}).") from None
            except (OSError, ValueError):
                if n == tries - 1:
                    raise RuntimeError("Perdi o contato com o replay. Se ele fechou, tente de novo.") from None
            self.nap(.8)

    def alive(self):
        """O replay aberto agora, ou None: {time, length, ...}."""
        try:
            p = live.call("/replay/playback", None, 3)
            return p if isinstance(p, dict) and (p.get("length") or 0) > 30 else None
        except (OSError, ValueError):
            return None

    @staticmethod
    def _playing():
        try:
            live.call("/liveclientdata/gamestats", None, 2)
            return True
        except urllib.error.HTTPError:
            return True
        except (OSError, ValueError):
            return False

    # --- tarefas -----------------------------------------------------------------------------------------
    def _start(self, kind, total, fn):
        with self.lock:
            if self.busy:
                raise RuntimeError("Já tem um replay em andamento. Espere terminar ou clique em Parar.")
            self.busy = True
        self.halt.clear()
        self.job = {"kind": kind, "text": "Falando com o cliente do LoL", "done": 0, "total": total, "made": 0, "error": None, "ended": 0}

        def run():
            try:
                fn()
            except Stopped:
                self.job["error"] = "Parei a gravação." if self.job["kind"] == "film" else "Parei."
            except ClientClosed:
                self.job["error"] = "O cliente do LoL está fechado. Abra e faça login: é ele que baixa e abre o replay."
            except RuntimeError as e:                  # ClientError já vem com texto para a tela
                self.job["error"] = str(e)
            except Exception as e:
                traceback.print_exc()
                self.job["error"] = f"Algo deu errado aqui: {e}"
            finally:
                self.job["ended"], self.busy = int(time.time()), False
                self.svc.db.close()
        threading.Thread(target=run, daemon=True, name="replay").start()

    def _match(self, mid):
        r = self.svc.db.one("SELECT * FROM mine WHERE match_id=?", str(mid))
        if not r:
            raise KeyError("Essa partida não está no banco.")
        return r, self.svc.report(str(mid))

    def record(self, mid, moments):
        """Grava os trechos pedidos de uma partida: [{a, b, x, y, title}]."""
        if not self.supported:
            raise RuntimeError("A gravação só funciona no Windows, onde o LoL roda.")
        r, rep = self._match(mid)
        todo = []
        try:
            for m in list(moments)[:20]:
                a, b = max(0., float(m["a"])), float(m["b"])
                x, y = (min(15000., max(0., float(m.get(k) or 7400))) for k in ("x", "y"))
                todo.append({"a": a, "b": b, "x": x, "y": y, "who": str(m.get("who") or ""), "title": str(m.get("title") or "Jogada")[:60]})
        except (TypeError, ValueError, KeyError, AttributeError):
            raise ValueError("Não entendi qual trecho gravar.") from None
        if not all(1 <= m["b"] - m["a"] <= 120 for m in todo):
            raise ValueError("Esse trecho não dá um clipe: ele precisa ter entre 1 segundo e 2 minutos.")
        if not todo:
            raise ValueError("Escolha pelo menos uma jogada.")
        if self.ready() is False:
            raise RuntimeError("Falta ligar o EnableReplayApi do LoL. O app liga para você: é só clicar em Gravar em vídeo de novo.")
        todo.sort(key=lambda m: m["a"])
        self._start("film", len(todo), lambda: self._film(r, rep, todo))

    def watch(self, mid, t):
        """Abre o replay e, com a opção ligada, vai direto para o lance."""
        r, rep = self._match(mid)
        try:
            t = min(86400., max(0., float(t)))
        except (TypeError, ValueError):
            t = 0.

        def go():
            ready = self.ready() is not False
            self._open(r, rep, wait=ready)
            if ready:
                self.ask("playback", {"time": t, "paused": False, "speed": 1.})
                self.job["text"] = "Replay no ponto."
        self._start("watch", 1, go)

    # --- abrir --------------------------------------------------------------------------------------------
    def _open(self, r, rep, wait=True):
        now = self.alive()
        if now:
            if abs(now["length"] - rep["duration"]) < 40:
                return now                             # é o desta partida, já aberto
            raise RuntimeError("Já tem outro replay aberto. Feche ele e tente de novo.")
        c = self.svc.client
        c.me()                                         # cliente fechado ou sem login já para aqui, com o recado certo
        if c.phase() not in FREE:
            raise RuntimeError("Termine a partida ou saia da fila antes: o cliente não abre replay agora.")
        gid = r["match_id"].split("_")[-1]
        self._fetch(gid, r)
        self.job["text"] = "Abrindo o replay"
        c.request("POST", f"/lol-replays/v1/rofls/{gid}/watch", BODY)
        if not wait:
            return None
        for n in range(180):
            self.nap(1)
            now = self.alive()
            if now:
                self.nap(5)                            # ele responde antes de terminar de carregar
                try:
                    self.pid = int(live.call("/replay/game", None, 3).get("processID") or 0)
                except (OSError, TypeError, ValueError, AttributeError):
                    self.pid = 0
                return self.alive() or now
            if n == 45:
                self.job["text"] = "Esperando o replay carregar"
        raise RuntimeError("O replay abriu, mas não deixou o app controlar. Feche o replay, confira se o EnableReplayApi está ligado e tente de novo." if self._playing() else "O replay não abriu. Tente abrir pelo histórico do cliente para ver o que ele diz.")

    def _fetch(self, gid, r):
        """Espera o cliente deixar o replay pronto, pedindo o download se precisar."""
        c, asked, made = self.svc.client, 0, False
        for n in range(400):
            try:
                d = c.get(f"/lol-replays/v1/metadata/{gid}") or {}
            except ClientClosed:
                raise
            except ClientError as e:
                if str(e) != "not-found":
                    raise
                d = {}
                if not made:                           # o cliente ainda não conhece essa partida: conta para ele
                    from .db import unpack
                    info, made = unpack(r["raw"])["info"], True
                    try:
                        c.request("POST", f"/lol-replays/v2/metadata/{gid}/create", {"gameVersion": info["gameVersion"], "gameType": "MATCHED_GAME", "queueId": info["queueId"], "gameEnd": info.get("gameEndTimestamp") or 0})
                    except ClientClosed:
                        raise
                    except ClientError:
                        pass
                elif n > 20:
                    raise RuntimeError("O cliente do LoL não encontrou o replay desta partida.") from None
            state = d.get("state")
            if state == "watch":
                return
            if state in WHY:
                raise RuntimeError(WHY[state])
            if state in ("download", "retryDownload", "error") or state == "found" and n > 4:
                if asked >= 3:
                    raise RuntimeError("O cliente do LoL não conseguiu baixar o replay. Ele aceita uns dez downloads por hora: espere um pouco e tente de novo.")
                if n >= asked * 12:
                    asked += 1
                    c.request("POST", f"/lol-replays/v1/rofls/{gid}/download", BODY)
            self.job["text"] = f"Baixando o replay, {round(d.get('downloadProgress') or 0)}%" if state == "downloading" else "Preparando o replay"
            self.nap(1)
        raise RuntimeError("O download do replay demorou demais. Tente de novo mais tarde.")

    # --- filmar -------------------------------------------------------------------------------------------
    def _film(self, r, rep, todo):
        now = self._open(r, rep)
        folder = videos()
        folder.mkdir(parents=True, exist_ok=True)
        self._tidy()
        champ = self.svc.st.champ_name(rep["champ"])
        day = time.strftime("%Y-%m-%d", time.localtime(r["ts"] / 1000))
        for n, m in enumerate(todo):
            self.job.update(done=n, text=f"Gravando {n + 1} de {len(todo)}: {m['title']}")
            b = min(m["b"], now["length"] - 8)         # encostar no fim fecha o replay
            if b - m["a"] < 3:
                continue
            if n and not self._awake():                # o gravador às vezes deixa o replay travado depois de um clipe: abre outro
                self._close(True)
                self.nap(4)
                now = self._open(r, rep)
                self._tidy()
                self.job["text"] = f"Gravando {n + 1} de {len(todo)}: {m['title']}"
            src = self._shoot(rep.get("map"), m, b, folder / f"gravando-{int(time.time())}-{n}")
            at = f"{int(m['a']) // 60:02d}m{int(m['a']) % 60:02d}"
            name, k = neat(f"{champ} {m['title']} {day} {at}"), 1
            dest = folder / f"{name}.webm"
            while dest.exists():
                k += 1
                dest = folder / f"{name} - {k}.webm"
            shutil.move(str(src), str(dest))
            shutil.rmtree(src.parent, ignore_errors=True)
            self.svc.db.run("INSERT INTO clips(match_id,a,b,file,title,made,who) VALUES(?,?,?,?,?,?,?)", r["match_id"], m["a"], b, str(dest), m["title"], int(time.time()), self.svc.db.get("owner"))
            self.job["made"] += 1
        self.job.update(done=len(todo), text="Fechando o replay")
        self._close()
        if not self.job["made"]:
            raise RuntimeError("Nenhum trecho deu para gravar: eles estavam colados no fim do replay.")

    def _shoot(self, view, m, b, folder):
        """Um trecho: pula, aponta a câmera, grava e devolve o arquivo quando ele para de crescer."""
        a = m["a"]
        folder.mkdir(parents=True, exist_ok=True)
        self.ask("playback", {"time": max(0, a - 4), "paused": False, "speed": 1.})
        for _ in range(240):                           # pulo longo demora, e no meio dele o jogo para de responder
            self.nap(.5)
            p = self.alive()
            if p and not p.get("seeking") and p.get("time", 0) >= a - 5:
                break
        self.aim(view, m, b)
        self.ask("recording", {"recording": True, "path": str(folder), "codec": "webm", "startTime": a, "endTime": b, "width": 1280, "height": 720, "framesPerSecond": 60, "enforceFrameRate": False, "lossless": False, "replaySpeed": 1.})
        start, quiet, last = time.time(), 0, -1
        limit, least = start + ((b - a) * 4 + 60) * max(.02, self.patience), start + (b - a) * .8 * self.patience
        while time.time() < limit:                     # a API para de responder no fim, então vale mais o arquivo do que a palavra dela
            self.nap(1)
            try:
                rec = live.call("/replay/recording", None, 3)
                over = not rec.get("recording") or rec.get("currentTime", 0) >= b
            except (OSError, ValueError):
                over = True
            files = sorted(folder.rglob("*.webm"), key=lambda f: f.stat().st_mtime)
            size = files[-1].stat().st_size if files else 0
            quiet, last = quiet + 1 if over and size > 2000 and size == last else 0, size
            if quiet >= 3 and time.time() >= least:    # o tamanho também para entre um pedaço e outro: antes da duração do trecho não acabou
                return files[-1]
        shutil.rmtree(folder, ignore_errors=True)
        raise RuntimeError("O gravador do LoL não entregou o vídeo. Se acontecer de novo, confira o espaço no disco e se há um aparelho de som ligado: sem som ele não grava.")

    def _tidy(self):
        """Tira da tela o que é do replay e não da partida. Um campo por pedido: se um não existir mais, os outros passam."""
        for key in CLEAN:
            self._try("render", {key: False})

    def _try(self, path, body):
        try:
            self.ask(path, body, 2)
        except RuntimeError:
            pass
        self.nap(.3)

    def _awake(self):
        """O replay voltou a responder depois do último clipe?"""
        for _ in range(15):
            if self.alive():
                return True
            self.nap(1)
        return False

    def aim(self, view, m, b):
        """A câmera segue o que está registrado: chega de onde a pessoa vinha e passa por cada lance do trecho, na hora em que ele acontece."""
        spots, home = [], (m["x"], m["y"])
        for t, x, y, *_ in sorted((view or {}).get("kills", []) + (view or {}).get("takes", []), key=lambda k: k[0]):
            if m["a"] - 2 <= t <= b + 2 and gap((x * 10, y * 10), home) < 6500:
                spots.append((t, (x * 10, y * 10)))
        first, at = (spots[0][1], spots[0][0]) if spots else (home, b)
        keys = [(max(0, m["a"] - 6), self._from(view, m, first))]
        if gap(keys[0][1], first) > 350:               # parada no lugar da morte ela só filma parede: o que interessa é a chegada
            keys.append((max(keys[0][0] + 1, at - 2.5), first))
        for t, p in spots:
            if t - keys[-1][0] > 1.2 and gap(p, keys[-1][1]) > 350:
                keys.append((max(keys[-1][0] + .6, t - 1.2), p))
        keys.append((b + 6, keys[-1][1]))
        back = HIGH / math.tan(math.radians(TILT))
        at = lambda p: {"x": p[0], "y": HIGH, "z": p[1] - back}
        still = {"x": 0., "y": float(TILT), "z": 0.}
        for part in ({"cameraMode": "top"}, {"cameraMode": "path"}, {"cameraPosition": at(keys[0][1])}, {"cameraRotation": still}):      # sem passar para "path" ele aceita a posição e ignora
            self._try("render", part)
        self.ask("sequence", {"cameraPosition": [{"time": t, "value": at(p), "blend": "linear"} for t, p in keys], "cameraRotation": [{"time": t, "value": still, "blend": "linear"} for t in (keys[0][0], keys[-1][0])]})

    @staticmethod
    def _from(view, m, end):
        """De onde a pessoa vinha no começo do trecho, sem afastar tanto que o lance saia do quadro."""
        track = ((view or {}).get("tracks") or {}).get(m["who"]) or {}
        pts = [q for q in track.get("p") or []]
        a, b = [q for q in pts if q[0] <= m["a"]][-1:], [q for q in pts if q[0] > m["a"]][:1]
        if not a or not b:
            return end
        w = (m["a"] - a[0][0]) / max(1, b[0][0] - a[0][0])
        x, y = (10 * (a[0][k] + (b[0][k] - a[0][k]) * w) - end[k - 1] for k in (1, 2))
        far = math.hypot(x, y)
        k = min(1, LEAD / far) if far else 0
        return (end[0] + x * k, end[1] + y * k)

    def _close(self, force=False):
        """Fecha o replay que o app abriu, pedindo com educação: é o mesmo que clicar no X. `force` é para quando ele travou."""
        try:
            self.pid = int(live.call("/replay/game", None, 3).get("processID") or 0) or self.pid
        except (OSError, TypeError, ValueError, AttributeError):
            pass
        if self.pid and sys.platform == "win32":
            subprocess.run(["taskkill", *(["/F"] if force else []), "/PID", str(self.pid)], capture_output=True, creationflags=0x08000000)
        self.pid = 0
