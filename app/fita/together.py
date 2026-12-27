"""Abrir junto com o LoL: um vigia pequeno começa com o Windows e, quando o cliente do LoL abre, abre o Nome Banido.

O vigia é o próprio executável com --vigia (windows/lancador.c), sem Python carregado. Quem guarda se está ligado é o Windows, na lista de
programas que começam com ele, a mesma que aparece no Gerenciador de Tarefas. O instalador escreve no mesmo lugar.
"""
import subprocess
import sys

from .window import EXE, NO_CONSOLE

RUN, OK = r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
OURS, NAME = r"Software\Nome Banido", "Nome Banido"
line = lambda: f'"{EXE}" --vigia'


def read(path, name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def state():
    """None quando não dá para usar (só o executável do Windows sabe vigiar). `off`: o Windows foi mandado não abrir, no Gerenciador de Tarefas."""
    if not EXE or sys.platform != "win32":
        return None
    mark = read(OK, NAME)
    return {"on": bool(read(RUN, NAME)), "off": bool(isinstance(mark, bytes) and mark and mark[0] & 1)}


def enable():
    if not state():
        raise RuntimeError("Só o aplicativo instalado no Windows sabe abrir junto com o LoL.")
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, line())
    remember(1)
    start()


def disable():
    if not state():
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NAME)
    except OSError:
        pass
    remember(0)
    stop()


def remember(on):
    """O que você escolheu, para o instalador de uma versão nova não religar sozinho."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, OURS) as k:
        winreg.SetValueEx(k, "ComLoL", 0, winreg.REG_DWORD, on)


def start():
    """Sobe o vigia agora, sem esperar o próximo login. Se já tem um, o novo sai na hora."""
    try:
        subprocess.Popen([str(EXE), "--vigia", "--proxima"], cwd=EXE.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_CONSOLE | 0x8)
    except OSError as e:
        print(f"! o vigia do LoL não abriu: {e}")


def stop():
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenEventW.restype = ctypes.c_void_p
    h = k.OpenEventW(2, False, "Local\\NomeBanidoVigiaSai")
    if h:
        k.SetEvent(ctypes.c_void_p(h))
        k.CloseHandle(ctypes.c_void_p(h))


def wake():
    """Na abertura do app: se está ligado, garante que o vigia está de pé e que o caminho é o desta cópia."""
    s = state()
    if s and s["on"]:
        if read(RUN, NAME) != line():
            enable()
        else:
            start()
