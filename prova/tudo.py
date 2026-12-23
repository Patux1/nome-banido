"""O som de tudo que toca no PC: pelos dois caminhos, com o medidor da caixa de som ao lado para saber se tinha mesmo som saindo."""
import ctypes, os, sys, time
from array import array
sys.path.insert(0, '.')
from fita import sound as s
P = ctypes.c_void_p
def device():
    ctypes.OleDLL("ole32").CoInitializeEx(None, 0); make = ctypes.OleDLL("ole32").CoCreateInstance; make.argtypes = [P, P, ctypes.c_uint, P, P]; l, b = P(), P()
    make(s.iid(s.ENUM_CLASS), None, 23, s.iid(s.ENUM), ctypes.byref(l)); s.call(l, 4, (ctypes.c_int, ctypes.c_int, P), 0, 0, ctypes.byref(b)); return b
def part(b, i): o = P(); s.call(b, 3, (P, ctypes.c_uint, P, P), s.iid(i), 23, None, ctypes.byref(o)); return o
b = device(); meter, vol = part(b, 'C02216F6-8C67-4B5B-9D00-D008E73E0064'), part(b, '5CDF2C82-841E-4546-9722-0CF74078229A')
def peak(): f = ctypes.c_float(); s.call(meter, 3, (P,), ctypes.byref(f)); return f.value
m, v = ctypes.c_int(), ctypes.c_float(); s.call(vol, 15, (P,), ctypes.byref(m)); s.call(vol, 9, (P,), ctypes.byref(v)); print('caixa de som: mudo', bool(m.value), 'volume', round(v.value, 2), flush=True)
def listen(name, ears):
    t, raw, top, n = time.time(), b'', 0, 0
    while time.time() - t < 4:
        d = ears.read(); raw += d; n += bool(d); top = max(top, peak()); time.sleep(.02)
    ears.close(); a = array('h', raw[:len(raw) // 2 * 2]); print(name, '| pedaços', n, '| segundos', round(len(raw) / s.FRAME / s.RATE, 2), '| pico gravado', max(map(abs, a), default=0), '| medidor da caixa', round(top, 3), flush=True)
listen('normal (tudo menos este processo)', s.Ears())
class Old(s.Ears):
    def __init__(self):
        k = ctypes.WinDLL("kernel32"); k.CreateEventW.argtypes, k.CreateEventW.restype = [P, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p], P; k.CloseHandle.argtypes = [P]
        self.k, self.tap, self.bell, self.client = k, P(), None, None; self.open(s.of_all(), False)
listen('reserva (a caixa de som padrão)', Old())
print('FIM')
