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
# e o jeito mais basico de todos: a caixa de som no formato dela, sem conversao
def raw_mix():
    c = s.of_all(); fmt = P(); s.call(c, 8, (P,), ctypes.byref(fmt)); f = ctypes.string_at(fmt, 40); import struct
    tag, ch, rate, _, block, bits = struct.unpack('<HHIIHH', f[:16]); print('formato da caixa', hex(tag), ch, 'canais', rate, 'Hz', bits, 'bits', flush=True)
    s.call(c, 3, (ctypes.c_int, ctypes.c_uint, ctypes.c_longlong, ctypes.c_longlong, P, P), 0, s.LOOPBACK, s.SPARE, 0, fmt, None); tap = P(); s.call(c, 14, (P, P), s.iid(s.TAP), ctypes.byref(tap)); s.call(c, 10, ())
    t, top, n, silent = time.time(), 0., 0, 0; size, at, k, fl = ctypes.c_uint(), P(), ctypes.c_uint(), ctypes.c_uint()
    while time.time() - t < 4:
        s.call(tap, 5, (P,), ctypes.byref(size))
        while size.value:
            s.call(tap, 3, (P, P, P, P, P), ctypes.byref(at), ctypes.byref(k), ctypes.byref(fl), None, None); d = ctypes.string_at(at, k.value * block); n += 1; silent += bool(fl.value & 2)
            a = array('f', d) if bits == 32 else array('h', d); top = max(top, max(map(abs, a), default=0)); s.call(tap, 4, (ctypes.c_uint,), k.value); s.call(tap, 5, (P,), ctypes.byref(size))
        time.sleep(.02)
    print('caixa no formato dela | pedaços', n, '| marcados como silêncio', silent, '| pico', round(top, 4), flush=True)
raw_mix()
print('FIM')
