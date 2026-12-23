"""Ícones dos painéis por cima do jogo: abre o PNG do Data Dragon, encolhe com média de área e arredonda o canto.

O tkinter que vem no Python só sabe pular pixel para encolher, e fica serrilhado. Isto aqui é o mínimo de PNG para resolver.
"""
import struct
import threading
import urllib.request
import zlib

from .config import DATA
from .static import DD


def decode(raw):
    """PNG de 8 bits sem entrelaçar -> (largura, altura, bytes RGBA)."""
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    at, body, pal, alpha, head = 8, b"", b"", b"", None
    while at < len(raw):
        n, kind = struct.unpack(">I4s", raw[at:at + 8])
        part = raw[at + 8:at + 8 + n]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", part)
        elif kind == b"IDAT":
            body += part
        elif kind == b"PLTE":
            pal = part
        elif kind == b"tRNS":
            alpha = part
        at += 12 + n
    w, h, depth, color, _, _, lace = head
    step = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if depth != 8 or lace or not step:
        raise ValueError("PNG de um tipo que não uso")
    data, line, rows = zlib.decompress(body), w * step, []
    last = bytearray(line)
    for y in range(h):
        f, row = data[y * (line + 1)], bytearray(data[y * (line + 1) + 1:(y + 1) * (line + 1)])
        if f == 1:
            for i in range(step, line):
                row[i] = (row[i] + row[i - step]) & 255
        elif f == 2:
            for i in range(line):
                row[i] = (row[i] + last[i]) & 255
        elif f == 3:
            for i in range(line):
                row[i] = (row[i] + ((row[i - step] if i >= step else 0) + last[i] >> 1)) & 255
        elif f == 4:
            for i in range(line):
                a, b, c = row[i - step] if i >= step else 0, last[i], last[i - step] if i >= step else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(row)
        last = row
    out = bytearray()
    for row in rows:
        if color == 6:
            out += row
            continue
        for x in range(w):
            p = row[x * step:x * step + step]
            if color == 2:
                out += bytes((*p, 255))
            elif color == 3:
                i = p[0]
                out += pal[3 * i:3 * i + 3] + bytes((alpha[i] if i < len(alpha) else 255,))
            else:
                out += bytes((p[0], p[0], p[0], p[1] if color == 4 else 255))
    return w, h, bytes(out)


def encode(w, h, px):
    """RGBA -> PNG."""
    rows = b"".join(b"\0" + px[y * w * 4:(y + 1) * w * 4] for y in range(h))
    part = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")


def shrink(w, h, px, size, corner=.2):
    """Encolhe para um quadrado com média de área. `corner` é a curva do canto, em fração do lado (.5 vira círculo)."""
    out, r = bytearray(), corner * size
    for y in range(size):
        y0, y1 = y * h // size, max(y * h // size + 1, (y + 1) * h // size)
        for x in range(size):
            x0, x1 = x * w // size, max(x * w // size + 1, (x + 1) * w // size)
            red = green = blue = seen = n = 0
            for yy in range(y0, y1):
                for i in range((yy * w + x0) * 4, (yy * w + x1) * 4, 4):
                    a = px[i + 3]
                    red, green, blue, seen, n = red + px[i] * a, green + px[i + 1] * a, blue + px[i + 2] * a, seen + a, n + 1
            cover = 1.
            if r:
                dx, dy = max(r - x - .5, x + .5 - (size - r), 0), max(r - y - .5, y + .5 - (size - r), 0)
                cover = max(0., min(1., r - (dx * dx + dy * dy) ** .5 + .5)) if dx and dy or corner >= .5 else 1.
            out += bytes((red // seen, green // seen, blue // seen, round(seen / n * cover))) if seen else b"\0\0\0\0"
    return encode(size, size, bytes(out))


class Icons:
    """Entrega os ícones já no tamanho pedido e guarda no disco: cada um é baixado uma vez por patch."""
    def __init__(self, st, source=None):
        self.st, self.source, self.gate = st, source, threading.Semaphore(4)

    def url(self, kind, key):
        st = self.st
        if kind == "champ":
            return key in st.champs and f"{DD}/cdn/{st.version}/img/champion/{st.champs[key]['id']}.png"
        if kind == "item":
            return key in st.items and f"{DD}/cdn/{st.version}/img/item/{key}.png"
        if kind == "spell":
            return key in st.spells and f"{DD}/cdn/{st.version}/img/spell/{st.spells[key]['id']}.png"
        icon = (st.runes.get(key) or st.trees.get(key) or {}).get("icon")
        return kind == "rune" and icon and f"{DD}/cdn/img/{icon}"

    def get(self, kind, key, size):
        """PNG pronto, ou KeyError se não existir."""
        size = max(12, min(96, size))
        url = self.url(kind, key)
        if not url:
            raise KeyError("Ícone desconhecido.")
        f = DATA / "img" / f"{self.st.version}-{kind}-{key}-{size}.png"
        if f.exists():
            return f.read_bytes()
        with self.gate:                                       # poucos por vez: são pequenos, e assim não pesa no jogo
            if self.source:
                raw = self.source(kind, key, url)
            else:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nome-banido"}), timeout=12) as r:
                    raw = r.read()
            out = shrink(*decode(raw), size, .5 if kind == "rune" else .2)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            for old in f.parent.glob("*.png"):                # patch novo: os do anterior não servem mais
                if not old.name.startswith(f"{self.st.version}-"):
                    old.unlink()
            f.write_bytes(out)
        except OSError:
            pass
        return out
