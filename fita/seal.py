"""O selo de tier em cima de uma carta do jogo: o emblema, a linha acesa na beirada e a posição da carta entre as da mesma cor.

Cada ponto tem a própria transparência, para o desenho não virar um retângulo por cima do jogo. O tkinter não sabe fazer isso no Windows, então aqui se monta a
imagem e quem põe na tela é o overlay.py. O desenho vem pronto em selos.png, no dobro do tamanho, feito por arte/selos.py.
"""
import json
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIDE, LINE, LETTER = 80, 3, 17                                      # o lado do emblema, a grossura da linha e o tamanho do texto, em uma tela de 1080 de altura
WARM = ("S+", "S")                                                  # os que têm brilho também acendem a linha


def rgb(c):
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def flat(raw):
    """(largura, altura, RGBA) de um PNG nosso, que sai sem filtro nas linhas."""
    at, body, w, h = 8, b"", 0, 0
    while at < len(raw):
        n, kind = struct.unpack(">I4s", raw[at:at + 8])
        if kind == b"IHDR":
            w, h = struct.unpack(">II", raw[at + 8:at + 16])
        elif kind == b"IDAT":
            body += raw[at + 8:at + 8 + n]
        at += 12 + n
    data = zlib.decompress(body)
    return w, h, b"".join(data[y * (w * 4 + 1) + 1:(y + 1) * (w * 4 + 1)] for y in range(h))


def slots(old, new):
    """Para cada ponto novo, os antigos que ele cobre e quanto de cada um."""
    k, out = old / new, []
    for x in range(new):
        a, b = x * k, min(old, (x + 1) * k)
        out.append([(i, min(b, i + 1) - max(a, i)) for i in range(int(a), min(old, int(b) + 1)) if min(b, i + 1) - max(a, i) > 1e-6])
    return out


class Seals:
    def __init__(self):
        self.info = json.loads((HERE / "selos.json").read_text("utf-8"))
        self.w, _, self.px = flat((HERE / "selos.png").read_bytes())
        self.kept, self.done = {}, {}

    def cut(self, x0, y0, w, h, nw, nh):
        """Um pedaço da folha encolhido por média de área, com a cor já multiplicada pela transparência: [linhas de [r, g, b, a]]."""
        px, line, across, down, rows = self.px, self.w * 4, slots(w, nw), slots(h, nh), []
        for y in range(y0, y0 + h):
            row, src = [], px[y * line + x0 * 4:y * line + (x0 + w) * 4]
            for l in across:
                r = g = b = a = 0.
                for i, part in l:
                    t = src[4 * i + 3] * part
                    if t:
                        r, g, b, a = r + src[4 * i] * t, g + src[4 * i + 1] * t, b + src[4 * i + 2] * t, a + t
                row.append((r, g, b, a))
            rows.append(row)
        area, out = w / nw * h / nh, []
        for l in down:
            line = []
            for x in range(nw):
                r = g = b = a = 0.
                for i, part in l:
                    p = rows[i][x]
                    r, g, b, a = r + p[0] * part, g + p[1] * part, b + p[2] * part, a + p[3] * part
                line.append((r / 255 / area, g / 255 / area, b / 255 / area, a / area))
            out.append(line)
        return out

    def mark(self, tier, look, scale):
        """O emblema no tamanho pedido: (linhas, meio x, meio y)."""
        n = self.info["tiers"].index(tier if tier in self.info["tiers"] else "?")
        key = n, look, scale
        if key not in self.kept:
            (w, h), k = self.info["box"], SIDE * scale / self.info["side"]
            self.kept[key] = self.cut(n * w, h if look == "anel" else 0, w, h, round(w * k), round(h * k)), self.info["center"][0] * k, self.info["center"][1] * k
        return self.kept[key]

    def letters(self, text, scale):
        """O texto miúdo: ([(linhas, x)], largura, da linha de base até o alto)."""
        t = self.info["text"]
        k, x, out = LETTER * scale / t["size"], 0., []
        for c in text:
            x0, wide, step = t["glyphs"][c]
            if c != " ":
                key = c, scale
                if key not in self.kept:
                    self.kept[key] = self.cut(x0, t["top"], wide, t["tall"], max(1, round(wide * k)), max(1, round(t["tall"] * k)))
                out.append((self.kept[key], round(x - 2 * k)))
            x += step * k
        return out, round(x), round(t["base"] * k)

    def picture(self, tier, look="losango", height=1080, wide=None, place=None, of=None, item=False, lift=0):
        """(largura, altura, pontos RGBA já multiplicados, meio x, meio y). O meio é o lugar da beirada de cima da carta, em que o emblema fica centrado, ou `lift` acima dela.
        Item é o primeiro, carta é a primeira."""
        scale = max(.75, round(height / 1080, 3))
        key = tier, look, scale, wide, place, of, item, lift
        if key in self.done:
            return self.done[key]
        rows, mx, my = self.mark(tier, look, scale)
        w = max(len(rows[0]) + 2, round(wide or 316 * scale))
        up = round(lift * scale)
        h, cx, cy = len(rows) + up, w // 2, round(my) + up
        buf = [[(0., 0., 0., 0.)] * w for _ in range(h)]

        def over(x, y, p):
            if 0 <= x < w and 0 <= y < h and p[3] > 0:
                q, k = buf[y][x], 1 - p[3] / 255
                buf[y][x] = p[0] + q[0] * k, p[1] + q[1] * k, p[2] + q[2] * k, p[3] + q[3] * k
        c, thick = rgb(self.info["color"].get(tier) or self.info["color"]["?"]), max(2, round(LINE * scale))
        for x in range(w):
            far = abs(x + .5 - w / 2) / (w / 2)
            a = max(0., min(1., (1 - far) / .45))                  # cheia no meio, some nas pontas
            for y in range(cy - thick // 2 - round(5 * scale), cy + thick - thick // 2 + round(5 * scale)):
                away = max(cy - thick // 2 - y, y - (cy + thick - thick // 2 - 1), 0)
                k = a if not away else a * .3 * (1 - away / (5 * scale + 1)) if tier in WARM else a * .35 if away == 1 else 0.          # brilho nos melhores, um fio escuro nos outros
                if k > 0:
                    over(x, y, (*(v * k for v in c), 255 * k) if not away or tier in WARM else (0., 0., 0., 255 * k))
        if place and of:
            glyphs, _, base = self.letters(f"{place}{'º' if item else 'ª'} de {of}", scale)
            x0, y0 = cx + round((SIDE / 2 + 5) * scale), cy - round(9 * scale) - base
            for shade in (True, False):
                for part, dx in glyphs:
                    for y, row in enumerate(part):
                        for x, (_, _, _, a) in enumerate(row):
                            if a > 1:
                                for sx, sy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)) if shade else ((0, 0),):
                                    over(x0 + dx + x + sx, y0 + y + sy, (0., 0., 0., a * .55) if shade else (241 * a / 255, 236 * a / 255, 223 * a / 255, a))
        x0, y0 = cx - round(mx), 0
        for y, row in enumerate(rows):
            for x, p in enumerate(row):
                over(x0 + x, y0 + y, p)
        out = bytes(max(0, min(255, round(v))) for row in buf for p in row for v in p)
        if len(self.done) > 60:
            self.done.clear()
        self.done[key] = w, h, out, cx, cy
        return self.done[key]


def straight(px):
    """Desfaz a multiplicação, para o PNG do tkinter fora do Windows."""
    out = bytearray(px)
    for i in range(0, len(px), 4):
        a = px[i + 3]
        if 0 < a < 255:
            out[i], out[i + 1], out[i + 2] = (min(255, px[i + n] * 255 // a) for n in range(3))
    return bytes(out)


def png(w, h, px):
    part = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + px[y * w * 4:(y + 1) * w * 4] for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")
