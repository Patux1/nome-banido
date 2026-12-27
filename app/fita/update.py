"""Atualização: o app descobre sozinho que saiu versão nova, baixa, avisa, e com um clique seu reabre nela.

As versões ficam nas Releases do repositório no GitHub (o endereço vem em fita/origem.txt, escrito por quem montou o instalador). Cada uma traz um
versao.json que diz o que baixar e a impressão digital de cada arquivo. Só entra o que bater com ela, e só versão mais nova que esta.

Quase sempre muda só o app: aí é um pacote pequeno, que o executável troca de lugar antes de abrir (windows/lancador.c). Se a nova não abrir, ele volta
para esta e a gente não insiste. Quando muda o que vem junto, o Python ou o FFmpeg, quem roda é o instalador, em silêncio.
Nada é trocado no meio de seleção, partida, gravação ou corte de clipe.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import __version__
from .config import DATA, ROOT
from .window import EXE, NO_CONSOLE

EVERY, FIRST = 600, 6                                  # de quanto em quanto tempo procura, e quanto espera depois de abrir, em segundos
HUGE = 300_000_000
MODES = ("avisar", "sozinho", "nao")
NAME = re.compile(r"[A-Za-z0-9][\w.-]{0,80}")


def number(v):
    """'1.10.2' -> (1, 10, 2). None se não é versão."""
    return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", str(v or "")) else None


def base_of(folder):
    """O que veio junto com o app: executável, Python e FFmpeg. Igual ao da versão nova? Então basta trocar o app."""
    try:
        return (folder / "runtime" / "base.txt").read_text("ascii").strip()
    except OSError:
        return ""


def origin():
    """De onde vêm as versões. Vazio quando o app roda pelo código-fonte ou foi montado sem endereço: aí não procura nada."""
    if os.environ.get("FITA_UPDATE"):
        return os.environ["FITA_UPDATE"].rstrip("/") + "/{name}"
    try:
        repo = (ROOT / "fita" / "origem.txt").read_text("ascii").strip()
    except OSError:
        return ""
    return f"https://github.com/{repo}/releases/{{where}}/{{name}}" if re.fullmatch(r"[\w.-]+/[\w.-]+", repo) else ""


class UpdateError(RuntimeError):
    pass


class Update:
    """`busy` diz por que não dá para reabrir agora, ou nada. `leave` fecha o app: quem abre a versão nova é o main, por último, com `next`."""
    def __init__(self, cfg, busy=lambda: None, leave=lambda: None, home=None):
        self.cfg, self.busy, self.leave = cfg, busy, leave
        self.home = home or (EXE.parent if EXE else None)                         # a pasta onde o app está instalado
        self.store, self.memo = DATA / "atualizacao", DATA / "atualizacao.json"
        self.url = origin()
        self.state, self.pct, self.error, self.at = "em dia", 0, None, None       # em dia, procurando, baixando, pronta, marcada, trocando
        self.new = self.ready = self.next = None                                  # o versao.json da nova, o que já está baixado, e o comando que abre a nova
        self.spot = lambda: "0:8420"                                              # a janela aberta e a porta dela: a versão nova herda as duas
        self.lock, self.poke, self.awake = threading.Lock(), threading.Event(), threading.Event()      # awake: a janela já conversou com esta versão
        self.note = self.recall()

    able = property(lambda self: bool(self.url and self.home))

    def view(self):
        n = self.new or {}
        return {"able": self.able, "state": self.state, "version": n.get("versao"), "notes": n.get("novidades") or [], "pct": self.pct, "error": self.error, "at": self.at, "note": self.note,
                "why": self.busy() if self.state == "marcada" else None}

    # --- o que aconteceu da última vez ------------------------------------------------------------
    def recall(self):
        """Esta é a primeira vez que abre depois de atualizar? Ou a nova não vingou e o executável voltou para cá?"""
        if not self.home:
            return None
        try:
            memo = json.loads(self.memo.read_text("utf-8"))
        except (OSError, ValueError):
            memo = {}
        bad = self.home / "app.ruim"
        if bad.is_dir():
            m = re.search(r'__version__ = "([\d.]+)"', self.read(bad / "fita" / "__init__.py"))
            memo["ruim"] = m.group(1) if m else memo.get("para")
            print(f"! a versão {memo['ruim']} não abriu neste PC, então voltei para a {__version__}. {self.read(self.home / 'app.caiu').strip()}")
            shutil.rmtree(bad, ignore_errors=True)
            (self.home / "app.caiu").unlink(missing_ok=True)
            memo.pop("para", None)
            self.remember(memo)
            return {"kind": "voltou", "version": memo["ruim"], "notes": []}
        if memo.get("para") == __version__ and memo.get("de") != __version__:
            return {"kind": "chegou", "version": __version__, "notes": memo.get("novidades") or []}
        return None

    @staticmethod
    def read(f):
        try:
            return f.read_text("utf-8")
        except OSError:
            return ""

    def remember(self, memo):
        try:
            self.memo.write_text(json.dumps(memo, ensure_ascii=False), "utf-8")
        except OSError as e:
            print(f"! atualização: {e}")

    def recalled(self):
        try:
            return json.loads(self.memo.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def seen(self):
        """Você fechou o aviso de versão nova instalada."""
        self.note = None
        self.remember({k: v for k, v in self.recalled().items() if k == "ruim"})

    def settle(self):
        """O app abriu e está respondendo: a versão nova está aprovada, e a anterior pode ir embora."""
        if not self.home:
            return
        self.approve()
        label(self.home, __version__)
        try:
            for d in ("app.velha", *(() if self.ready or self.lock.locked() else ("app.nova", "app.parte"))):
                shutil.rmtree(self.home / d, ignore_errors=True)
            if not self.ready:
                shutil.rmtree(self.store, ignore_errors=True)
        except OSError:
            pass

    def approve(self):
        try:
            if self.home and not self.next:
                (self.home / "app.prova").unlink(missing_ok=True)
        except OSError:
            pass

    # --- procurar e baixar ----------------------------------------------------------------------------
    def fetch(self, name, version=None, to=None, size=HUGE):
        """Um arquivo da versão pedida, ou da mais nova. Com `to`, vai direto para o disco e devolve a impressão digital."""
        url = self.url.format(where=f"download/v{version}" if version else "latest/download", name=name)
        req = urllib.request.Request(url, headers={"User-Agent": f"NomeBanido/{__version__}", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=30) as r:
            if url.startswith("https:") and not r.geturl().startswith("https:"):
                raise UpdateError("O endereço da versão nova saiu da conexão segura, então não baixei.")
            if not to:
                return r.read(200_000)
            got, print_ = 0, hashlib.sha256()
            with open(to, "wb") as f:
                while True:
                    part = r.read(1 << 16)
                    if not part:
                        break
                    got += len(part)
                    if got > size:
                        raise UpdateError("O arquivo da versão nova veio maior do que o anunciado, então não usei.")
                    print_.update(part)
                    f.write(part)
                    self.pct = min(99, int(got * 100 / max(1, size)))
            return got, print_.hexdigest()

    def check(self):
        """Uma volta: procura e, se saiu versão nova, já deixa baixada. Devolve True se tem uma pronta."""
        with self.lock:
            if not self.able or self.state in ("marcada", "trocando"):
                return self.state == "marcada"
            before, self.error = self.state, None
            if before != "pronta":
                self.state = "procurando"
            try:
                try:
                    info = json.loads(self.fetch("versao.json"))
                except urllib.error.HTTPError as e:
                    if e.code == 404:                   # ainda não tem versão publicada
                        info = {}
                    else:
                        raise
                self.at = int(time.time())
                v = number(info.get("versao"))
                if not v or v <= number(__version__) or info["versao"] == self.recalled().get("ruim"):
                    self.new = self.ready = None
                    self.state = "em dia"
                    return False
                if self.ready and self.ready["versao"] == info["versao"]:
                    self.state = "pronta"
                    return True
                self.new, self.ready, self.state, self.pct = info, None, "baixando", 0
                self.ready = self.bring(info)
                self.state = "pronta"
                return True
            except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, UpdateError) as e:
                if self.ready:                          # a internet caiu na hora de procurar: a que já está baixada continua valendo
                    self.state = "pronta"
                    return True
                self.state, self.new = "em dia", None
                self.error = str(e) if isinstance(e, UpdateError) else f"Não consegui procurar versão nova agora: {getattr(e, 'reason', None) or e}"
                return False

    def bring(self, info):
        """Baixa e confere. O pacote pequeno já fica aberto ao lado do app, esperando a troca."""
        light = info.get("base") and info["base"] == base_of(self.home)
        part = info["app" if light else "completo"]
        name, size, want = str(part["arquivo"]), int(part["bytes"]), str(part["sha256"]).lower()
        if not NAME.fullmatch(name) or not 0 < size <= HUGE or not re.fullmatch(r"[0-9a-f]{64}", want):
            raise UpdateError("O anúncio da versão nova veio estranho, então não baixei.")
        self.store.mkdir(parents=True, exist_ok=True)
        for f in self.store.iterdir():                  # sobra de outra tentativa
            f.unlink(missing_ok=True)
        f = self.store / name
        got, have = self.fetch(name, info["versao"], f, size)
        if got != size or have != want:
            f.unlink(missing_ok=True)
            raise UpdateError("O arquivo da versão nova chegou diferente do anunciado, então não usei. Tento de novo mais tarde.")
        if not light:
            return {"versao": info["versao"], "kind": "completo", "file": f}
        raw, new = self.home / "app.parte", self.home / "app.nova"
        shutil.rmtree(raw, ignore_errors=True)
        shutil.rmtree(new, ignore_errors=True)
        with zipfile.ZipFile(f) as z:
            z.extractall(raw)
        if f'"{info["versao"]}"' not in self.read(raw / "fita" / "__init__.py") or not (raw / "NomeBanido.pyw").is_file():
            shutil.rmtree(raw, ignore_errors=True)
            raise UpdateError("O pacote da versão nova veio incompleto, então não usei.")
        raw.rename(new)
        f.unlink(missing_ok=True)
        return {"versao": info["versao"], "kind": "app"}

    # --- trocar ------------------------------------------------------------------------------------------
    def go(self):
        """O seu clique em Atualizar. Se agora não dá, fica marcada e entra assim que der."""
        if not self.ready:
            if not self.check():
                raise UpdateError(self.error or "Você já está na versão mais nova.")
        self.state = "marcada"
        self.poke.set()
        return self.view()

    def swap(self):
        """Deixa tudo pronto para a nova abrir no lugar desta, e pede para o app fechar."""
        r, info = self.ready, self.new
        self.state = "trocando"
        self.remember(dict({k: v for k, v in self.recalled().items() if k == "ruim"}, de=__version__, para=r["versao"], novidades=info.get("novidades") or []))
        spot = self.spot()
        if r["kind"] == "app":
            (self.home / "app.troca").write_text(r["versao"], "ascii")
            self.next = f'"{self.home / "NomeBanido.exe"}" --depois {os.getpid()} --janela {spot}'
        else:                                           # o instalador fecha esta cópia, troca tudo e abre a nova. O caminho vai por último e sem aspas, como o NSIS exige
            loose = "" if (self.home / "Desinstalar.exe").exists() else " /PORTATIL"
            self.next = f'"{r["file"]}" /S{loose} /ESPERA={os.getpid()} /VOLTA={spot} /D={self.home}'
        time.sleep(.6)                                  # a janela precisa de um instante para mostrar que está trocando
        self.leave()

    def launch(self):
        """Chamado no fim de tudo, com o banco e a porta já fechados."""
        if self.next:
            try:
                subprocess.Popen(self.next, cwd=self.home, creationflags=NO_CONSOLE)              # sem entrada nem saída, como quem abre pelo atalho: assim as mensagens dela vão para fita.log
            except OSError as e:
                print(f"! atualização: não consegui abrir a versão nova: {e}")

    # --- a volta de fundo ------------------------------------------------------------------------------------
    def run(self, stop):
        self.awake.wait(12)
        self.settle()                                   # antes de procurar: depois disso, as pastas ao lado do app são da próxima
        if not self.able:
            return
        due = time.monotonic() + FIRST
        while not stop.is_set():
            self.poke.wait(3)
            self.poke.clear()
            if stop.is_set():
                return
            try:
                if self.state not in ("marcada", "trocando") and self.cfg["update"] != "nao" and time.monotonic() >= due:
                    due = time.monotonic() + EVERY
                    if self.check() and self.cfg["update"] == "sozinho":
                        self.state = "marcada"
                if self.state == "marcada" and self.ready and not self.busy():
                    self.swap()
                    return
            except Exception as e:
                traceback.print_exc()
                self.state, self.error = "pronta" if self.ready else "em dia", f"A troca não deu certo: {e}"


def label(home, version):
    """Em Aplicativos instalados, o Windows passa a mostrar a versão de agora. Só o instalador escreve isso, e o pacote pequeno não passa por ele."""
    if sys.platform != "win32":
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Nome Banido", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if Path(winreg.QueryValueEx(k, "InstallLocation")[0]) == Path(home) and winreg.QueryValueEx(k, "DisplayVersion")[0] != version:
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, version)
    except OSError:
        pass
