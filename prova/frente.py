"""A análise abriu sozinha: a janela tem que aparecer por cima sem tirar o teclado de quem está em outro programa."""
import ctypes, json, os, subprocess, sys, time, urllib.request
from ctypes import wintypes as w
exe, port, out = sys.argv[1], 8461, os.path.join(os.environ['TEMP'], 'digitado.txt')
u = ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(1)
u.WindowFromPoint.argtypes, u.WindowFromPoint.restype, u.GetAncestor.argtypes, u.GetAncestor.restype, u.GetForegroundWindow.restype = [w.POINT], w.HWND, [w.HWND, ctypes.c_uint], w.HWND, w.HWND
u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]; u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]; u.IsIconic.argtypes = [w.HWND]; u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]; u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
def title(h): b = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, b, 200); return b.value
def wins():
    l = []
    @ctypes.WINFUNCTYPE(ctypes.c_int, w.HWND, w.LPARAM)
    def f(h, _):
        if u.IsWindowVisible(w.HWND(h)) and 'Nome Banido' in title(h): l.append(h)
        return 1
    u.EnumWindows(f, 0); return l
def api(p, b=None):
    r = urllib.request.Request(f'http://127.0.0.1:{port}{p}', json.dumps(b).encode() if b is not None else None, {'X-Fita': '1'})
    return json.loads(urllib.request.urlopen(r, timeout=20).read())
from PIL import ImageGrab
def shot(n): ImageGrab.grab().save(f'resultado/{n}.png')
subprocess.Popen([exe, '--port', str(port)], env=dict(os.environ, FITA_DATA=os.path.join(os.environ['TEMP'], 'frente')))
for _ in range(120):
    try: s = api('/api/state'); break
    except OSError: time.sleep(1)
print('aberto', s['app'], '| fase', s['phase'], '| janela própria', s['windowed'], flush=True); time.sleep(14)
h = wins()[0]; r = w.RECT(); u.GetWindowRect(h, ctypes.byref(r)); cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2; print('janela', title(h), (r.left, r.top, r.right, r.bottom), flush=True)
over = lambda: title(u.GetAncestor(u.WindowFromPoint(w.POINT(cx, cy)), 2)); fore = lambda: title(u.GetForegroundWindow())
d = subprocess.Popen([sys.executable, 'prova/digita.py', out]); time.sleep(4)
def key(c):
    for up in (0, 2): u.keybd_event(ord(c), 0, up, 0); time.sleep(.05)
def typed(): time.sleep(.5); return open(out, encoding='utf-8').read()
def tap(x, y): u.SetCursorPos(x, y); time.sleep(.1); u.mouse_event(2, 0, 0, 0, 0); time.sleep(.05); u.mouse_event(4, 0, 0, 0, 0); time.sleep(.5)
if fore() != 'Digitando': tap(200, 100)
key('A'); print('antes: por cima', over(), '| teclado em', fore(), '| digitado', repr(typed()), flush=True); shot('frente-1-antes')
print('pediu para aparecer:', api('/api/front', {})); time.sleep(1.5); key('B'); print('depois: por cima', over(), '| teclado em', fore(), '| digitado', repr(typed()), '| presa no topo', bool(u.GetWindowLongW(h, -20) & 8), flush=True); shot('frente-2-depois')
u.ShowWindow(h, 6); time.sleep(1.5); print('minimizada:', bool(u.IsIconic(h)), '| por cima', over(), '| teclado em', fore(), flush=True)
if fore() != 'Digitando': tap(200, 100)
print('pediu para aparecer:', api('/api/front', {})); time.sleep(1.5); key('C'); print('depois: minimizada', bool(u.IsIconic(h)), '| por cima', over(), '| teclado em', fore(), '| digitado', repr(typed()), flush=True); shot('frente-3-restaurada')
d.kill(); time.sleep(1); api('/api/quit', {}); time.sleep(3); print('FIM')
