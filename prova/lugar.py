"""Muda o tamanho dos painéis várias vezes e confere, pelo Windows, se cada janela foi parar no lugar certo."""
import ctypes, json, os, subprocess, sys, time, urllib.request
from collections import Counter
from ctypes import wintypes as w
exe, port, u = sys.argv[1], 8463, ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(1)
class MODE(ctypes.Structure): _fields_ = [('name', w.WCHAR * 32), ('a', w.WORD * 2), ('size', w.WORD), ('extra', w.WORD), ('fields', w.DWORD), ('b', ctypes.c_byte * 16), ('c', w.SHORT * 5), ('form', w.WCHAR * 32), ('log', w.WORD), ('bits', w.DWORD), ('width', w.DWORD), ('height', w.DWORD), ('rest', w.DWORD * 10)]
m = MODE(); m.size = ctypes.sizeof(MODE); u.EnumDisplaySettingsW(None, -1, ctypes.byref(m)); m.width, m.height, m.fields = 1920, 1080, 0x180000; print('resolução 1920x1080:', u.ChangeDisplaySettingsW(ctypes.byref(m), 0)); time.sleep(3)
W, H = u.GetSystemMetrics(0), u.GetSystemMetrics(1); print('tela', W, H, flush=True)
def api(p, b=None):
    r = urllib.request.Request(f'http://127.0.0.1:{port}{p}', json.dumps(b).encode() if b is not None else None, {'X-Fita': '1'})
    return json.loads(urllib.request.urlopen(r, timeout=20).read())
subprocess.Popen([exe, '--demo', '--no-browser', '--port', str(port)], env=dict(os.environ, FITA_DATA=os.path.join(os.environ['TEMP'], 'lugar')))
for _ in range(120):
    try: api('/api/state'); break
    except OSError: time.sleep(1)
time.sleep(5)
def wins():
    l = []
    @ctypes.WINFUNCTYPE(ctypes.c_int, w.HWND, w.LPARAM)
    def f(h, _):
        b, r = ctypes.create_unicode_buffer(64), w.RECT(); h = w.HWND(h); u.GetClassNameW(h, b, 64)
        if u.IsWindowVisible(h) and b.value.startswith('TkTopLevel'): u.GetWindowRect(h, ctypes.byref(r)); l.append((r.right - r.left, r.bottom - r.top, r.left, r.top))
        return 1
    u.EnumWindows(f, 0); return sorted(k for k, n in Counter(l).items() if n == 2), sum(n != 2 for n in Counter(l).values())
def check(size):
    k, bad, (l, odd) = size / 100, [], wins()
    for a, b, x, y in l:
        if x > W / 2 and a < W / 2 and abs(x + a - int(W * .988)) > 3: bad.append(('direita', a, b, x, y))
        if y + b > H or x + a > W or x < 0 or y < 0: bad.append(('fora', a, b, x, y))
    for n, y0 in (('farm', 0), ('gold', 92), ('plan', 204), ('lane', 278)):
        want = int(H * .4 + y0 * k)
        if not [1 for a, b, x, y in l if abs(a - int(236 * k)) < 2 and (abs(y - want) < 2 or y + b == H)]: bad.append((n, 'esperado y', want))
    return len(l), odd, bad
api('/api/hud', {'reset': True}); api('/api/hud', {'edit': True}); api('/api/settings', {'hud_kit': 'sempre', 'hud_focus': 'sempre', 'hud_size': 100}); time.sleep(6); print(100, check(100), flush=True)
from PIL import ImageGrab
for size in (150, 70, 120, 90, 150, 100):
    api('/api/settings', {'hud_size': size}); time.sleep(4); print(size, check(size), flush=True)
    if size == 150: ImageGrab.grab().save('resultado/lugar-150.png')
api('/api/quit', {}); time.sleep(2); print('FIM')
