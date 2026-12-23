"""A janela do app: o motor do Edge (que já vem no Windows) em modo aplicativo.

Sem abas, sem barra de endereço, com perfil próprio: não mistura com seu navegador.
Fechou a janela, o app fecha. Se tiver partida rolando, ele termina de gravar antes.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from .config import DATA, ROOT

NO_CONSOLE = 0x08000000 if sys.platform == "win32" else 0
# o executável do app, quando é ele que está rodando. None quando roda pelo Python instalado no PC
EXE = Path(sys.executable) if Path(sys.executable or "").stem.lower() == "nomebanido" else None


def engines():
    """Executáveis que sabem abrir em modo aplicativo, na ordem de preferência."""
    if os.environ.get("FITA_ENGINE"):
        return [Path(os.environ["FITA_ENGINE"])]
    if sys.platform == "win32":
        bases = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        tails = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                 r"BraveSoftware\Brave-Browser\Application\brave.exe")
        return [Path(b) / t for t in tails for b in bases if b]
    if sys.platform == "darwin":
        return [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in ("Microsoft Edge", "Google Chrome")]
    return [Path(d) / n for n in ("microsoft-edge", "google-chrome", "chromium") for d in ("/usr/bin", "/usr/local/bin")]


class Held:
    """Um programa que outro abriu. Sabe dizer só se ele ainda está aberto, do jeito que o Popen diz."""
    def __init__(self, pid):
        self.pid, self.h = int(pid), None
        if sys.platform == "win32":
            import ctypes
            self.k = ctypes.WinDLL("kernel32")
            self.k.OpenProcess.argtypes, self.k.OpenProcess.restype = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint], ctypes.c_void_p
            self.k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self.h = self.k.OpenProcess(0x100000, 0, self.pid)

    def poll(self):
        if sys.platform == "win32":
            return None if self.h and self.k.WaitForSingleObject(self.h, 0) == 258 else 0
        try:
            os.kill(self.pid, 0)
            return None
        except OSError:
            return 0


class Window:
    def __init__(self, url):
        self.url, self.proc, self.born, self.seen, self.bye = url, None, 0, time.time(), 0
        self.engine = next((e for e in engines() if e.is_file()), None)

    def open(self):
        """Abre a janela. False se não achou motor nenhum."""
        if not self.engine:
            return False
        profile = DATA / "janela"
        args = [str(self.engine), f"--app={self.url}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                "--disable-background-mode", "--disable-extensions", "--disable-sync", "--disable-features=Translate,msEdgeTranslate",
                # minimizado durante o jogo, ele precisa continuar atento para seleção abrir
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"]
        if not profile.exists():                      # depois da primeira vez, a janela lembra o tamanho que você deixou
            args.append("--window-size=1340,900")
        if os.environ.get("FITA_ENGINE_ARGS"):
            args += os.environ["FITA_ENGINE_ARGS"].split()
        try:
            self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_CONSOLE)
        except OSError as e:
            print(f"! não consegui abrir a janela: {e}")
            return False
        self.born, self.seen, self.bye = time.time(), time.time(), 0
        return True

    def adopt(self, pid):
        """A janela já está aberta: é a da versão que acabou de dar lugar a esta. Ela se recarrega sozinha quando vê a versão nova."""
        self.proc, self.born, self.seen, self.bye = Held(pid), time.time(), time.time(), 0

    def front(self):
        """Mostra a janela por cima das outras sem tomar o teclado: se você estiver digitando em outro lugar, continua lá. False se não achou."""
        if sys.platform != "win32" or not self.proc:
            return False
        import ctypes
        from ctypes import wintypes
        u, found = ctypes.WinDLL("user32"), []
        each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes, u.IsWindowVisible.argtypes, u.IsIconic.argtypes = [each, wintypes.LPARAM], [wintypes.HWND], [wintypes.HWND]
        u.GetWindowThreadProcessId.argtypes, u.ShowWindow.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], [wintypes.HWND, ctypes.c_int]
        u.GetClassNameW.argtypes = u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]

        def look(h, _):
            pid, kind, title = wintypes.DWORD(), ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            u.GetClassNameW(h, kind, 64)
            u.GetWindowTextW(h, title, 64)
            if u.IsWindowVisible(h) and kind.value == "Chrome_WidgetWin_1" and title.value and (pid.value == self.proc.pid or title.value == "Nome Banido"):
                found.append((h, pid.value == self.proc.pid))
            return True
        u.EnumWindows(each(look), 0)
        found = [h for h, own in found if own] or [h for h, _ in found]           # a do processo que abrimos; pelo título, só se ela não aparecer
        for h in found:
            if u.IsIconic(h):
                u.ShowWindow(h, 4)                       # volta do jeito que estava, sem ativar
            for order in (-1, -2):                       # sobe para o topo e larga: fica na frente agora, sem ficar presa lá
                u.SetWindowPos(h, order, 0, 0, 0, 0, 0x13)
        return bool(found)

    def closed(self):
        """Fechou? Pelo processo, ou pela página que se despediu e não voltou (recarregar não conta)."""
        now = time.time()
        if self.proc and self.proc.poll() is not None and now - self.born > 6 and now - self.seen > 9:
            return True
        return bool(self.bye) and self.seen < self.bye and now - self.bye > 5

    def watch(self, stop, busy, quit_app):
        """Espera a janela fechar. `busy` diz se tem partida sendo gravada."""
        told = False
        while not stop.wait(1):
            if not self.closed():
                told = False
                continue
            if busy():
                if not told:
                    print("Janela fechada no meio da partida: termino de gravar e fecho depois.")
                told = True
                continue
            quit_app()
            return


def alert(text):
    """Sem janela preta, erro de abertura precisa aparecer em algum lugar."""
    print(text)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Nome Banido", 0x10)


def make_shortcut():
    """Atalho na área de trabalho e no menu Iniciar, com ícone, que abre sem janela preta."""
    if sys.platform != "win32":
        raise RuntimeError("O atalho só funciona no Windows.")
    if EXE:
        target, args, where, icon = EXE, "", EXE.parent, EXE
    else:
        exe = Path(sys.executable).with_name("pythonw.exe")
        target, args, where, icon = exe if exe.exists() else Path(sys.executable), f'"{ROOT / "NomeBanido.pyw"}"', ROOT, ROOT / "web" / "nome-banido.ico"
    env = dict(os.environ, FITA_EXE=str(target), FITA_ARGS=args, FITA_DIR=str(where), FITA_ICO=str(icon))
    script = ("$ErrorActionPreference='Stop'; $w = New-Object -ComObject WScript.Shell; "
              # no menu Iniciar, a busca do Windows acha ele pelo nome
              "foreach ($k in 'Desktop', 'Programs') { $s = $w.CreateShortcut([Environment]::GetFolderPath($k) + '\\Nome Banido.lnk'); $s.TargetPath = $env:FITA_EXE; "
              "$s.Arguments = $env:FITA_ARGS; $s.WorkingDirectory = $env:FITA_DIR; $s.IconLocation = $env:FITA_ICO; $s.Save() }; "
              # o atalho com o nome antigo só sai se for mesmo desta pasta
              "$old = [Environment]::GetFolderPath('Desktop') + '\\Fita.lnk'; if ((Test-Path -LiteralPath $old) -and ($w.CreateShortcut($old).WorkingDirectory -eq $env:FITA_DIR)) { Remove-Item -LiteralPath $old }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env, capture_output=True, text=True, creationflags=NO_CONSOLE, timeout=40)
    if r.returncode:
        raise RuntimeError(f"O Windows não deixou criar o atalho. Dá para fazer na mão: botão direito no {target.name if EXE else 'iniciar.bat'}, enviar para a área de trabalho.")
