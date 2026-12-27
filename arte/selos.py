"""Desenha os selos de tier. Só para quem mexe na arte: o app usa o resultado pronto, que fica em fita/selos.png, fita/selos.json e web/tier.js.

Precisa de fonttools e do playwright com o Chromium. uso: python arte/selos.py <inter-tight-latin-wght-normal.woff2>
As letras são da Inter Tight, de Rasmus Andersson, sob a SIL Open Font License 1.1 (web/fonts/LICENSE-inter-tight.txt).
"""
import base64
import json
import math
import re
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
TIERS = ("S+", "S", "A", "B", "C", "D", "?")
COLOR = {"S+": "#FFD15C", "S": "#F6C54C", "A": "#6FD0F0", "B": "#E4E9EC", "C": "#8E9AA4", "D": "#C8655B", "?": "#6E7A83"}
PART = {"S+": 5, "S": 5, "A": 4, "B": 3, "C": 2, "D": 1, "?": 0}
INK, BACK, REST = "#0A0E11", "#141C22", "#263038"
BOX = (-16, -11, 152, 144)                                    # o quadro de cada selo, com espaço para o brilho
SCALE = 2                                                     # o PNG guarda cada selo em 304 x 288: sobra até para tela 4K


def glyphs(font, weight, chars):
    """{letra: (caminho, avanço, [x0, y0, x1, y1])} em mil avos do tamanho da letra, com o y para baixo."""
    f = instantiateVariableFont(TTFont(font), {"wght": weight})
    names, kinds, k, out = f.getBestCmap(), f.getGlyphSet(), 1000 / f["head"].unitsPerEm, {}
    for c in chars:
        pen, box = SVGPathPen(kinds, lambda v: f"{v:.0f}"), BoundsPen(kinds)
        for p in (pen, box):
            kinds[names[ord(c)]].draw(TransformPen(p, (k, 0, 0, -k, 0, 0)))
        out[c] = pen.getCommands(), round(kinds[names[ord(c)]].width * k), [round(v) for v in box.bounds or (0, 0, 0, 0)]
    return out


def word(text, book, x, y, size, fill):
    """O texto com o meio em (x, y), pela tinta e não pela caixa da letra: S e A ficam no mesmo centro."""
    s, pen, out, lo, hi = size / 1000, 0, [], None, None
    for c in text:
        d, step, (x0, _, x1, _) = book[c]
        small, lift = (.72, -250) if c == "+" else (1, 0)                      # o + de S+ é menor e fica no alto, como um expoente
        out.append((d, pen, small, lift))
        lo, hi = pen + x0 * small if lo is None else lo, pen + x1 * small
        pen += step * small - (30 if text == "S+" else 0)
    top, foot = book[text[0]][2][1], book[text[0]][2][3]
    return "".join(f'<path d="{d}" fill="{fill}" transform="translate({x + (p - (lo + hi) / 2) * s:.2f} {y - (top + foot) / 2 * s + lift * s:.2f}) scale({s * k:.5f})"/>' for d, p, k, lift in out)


def ring(t, book):
    """O anel: disco escuro com um aro que se fecha conforme o tier."""
    c, r = COLOR[t], 47
    whole = 2 * math.pi * r
    glow = f'<circle cx="60" cy="61" r="{r}" fill="none" stroke="{c}" stroke-width="{13 if t == "S+" else 9}" opacity="{.6 if t == "S+" else .35}" filter="url(#bl)"/>' if t in ("S+", "S") else ""
    out = f'<circle cx="60" cy="61" r="59.5" fill="none" stroke="{c}" stroke-width="2.6"/>' if t == "S+" else ""
    return (f'{glow}<circle cx="60" cy="61" r="55" fill="{INK}"/><circle cx="60" cy="61" r="{r}" fill="none" stroke="{REST}" stroke-width="7"/>'
            f'<circle cx="60" cy="61" r="{r}" fill="none" stroke="{c}" stroke-width="7" stroke-dasharray="{whole * PART[t] / 5:.1f} {whole:.1f}" transform="rotate(-90 60 61)"/>{out}'
            + word(t, book, 60, 61, 50 if t == "S+" else 57, "#FFFFFF" if t in ("S+", "S", "A", "B") else c))


def diamond(t, book):
    """O losango: os bons são cheios de cor, os fracos são só contorno."""
    c, full = COLOR[t], t in ("S+", "S", "A")
    p = lambda r, s: f"60,{61 - s} {60 + r},61 60,{61 + s} {60 - r},61"
    glow = f'<polygon points="{p(56, 58)}" fill="{c}" opacity="{.75 if t == "S+" else .5}" filter="url(#bl)"/>' if t in ("S+", "S") else ""
    out = f'<polygon points="{p(62, 64)}" fill="none" stroke="{c}" stroke-width="2.4"/>' if t == "S+" else ""
    return f'{glow}{out}<polygon points="{p(53, 55)}" fill="{INK}" stroke="{c}" stroke-width="3.4"/><polygon points="{p(44, 46)}" fill="{c if full else BACK}"/>' + word(t, book, 60, 61, 47 if t == "S+" else 58, INK if full else c)


BLUR = '<defs><filter id="bl" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="5.5"/></filter></defs>'


def shoot(html, w, h):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_page(viewport={"width": w, "height": h})
        g.set_content(f'<meta charset=utf-8><style>*{{margin:0;padding:0}}svg{{position:absolute}}</style>{html}')
        raw = g.screenshot(omit_background=True)
        b.close()
    return raw


def main(font):
    sys.path.insert(0, str(ROOT))
    from fita import pix
    bold, text = glyphs(font, 780, "SABCD?+"), glyphs(font, 640, "0123456789ªºde ")
    w, h = BOX[2] * SCALE, BOX[3] * SCALE
    view = " ".join(map(str, BOX))
    html = "".join(f'<svg style="left:{n * w}px;top:{row * h}px" width="{w}" height="{h}" viewBox="{view}">{BLUR}{draw(t, bold)}</svg>' for row, draw in enumerate((diamond, ring)) for n, t in enumerate(TIERS))
    size, x, book = 64, 0, {}                                                  # a tira das letras miúdas, em branco: "3ª de 47", ou "3º de 48" quando é item
    for c, (d, step, _) in text.items():
        wide = math.ceil(step * size / 1000) + 4
        html += f'<svg style="left:{x}px;top:{2 * h}px" width="{wide}" height="{size + 8}"><path d="{d}" fill="#fff" transform="translate(2 {size - 6}) scale({size / 1000})"/></svg>'
        book[c] = [x, wide, step * size / 1000]
        x += wide
    raw = shoot(html, w * len(TIERS), 2 * h + size + 8)
    pw, ph, px = pix.decode(raw)
    (ROOT / "fita" / "selos.png").write_bytes(pix.encode(pw, ph, px))           # sem filtro nas linhas: abre num instante no Python puro
    (ROOT / "fita" / "selos.json").write_text(json.dumps({"tiers": TIERS, "box": [w, h], "center": [(60 - BOX[0]) * SCALE, (61 - BOX[1]) * SCALE], "side": 120 * SCALE, "color": COLOR, "text": {"top": 2 * h, "tall": size + 8, "base": size - 6, "size": size, "glyphs": book}}, ensure_ascii=False), "utf-8")
    js = ROOT / "web" / "tier.js"
    s = js.read_text("utf-8")
    marks = json.dumps({t: [ring(t, bold), diamond(t, bold)] for t in TIERS}, ensure_ascii=False, separators=(",", ":")).replace("url(#bl)", "url(#tierglow)")
    js.write_text(re.sub(r"(?m)^const TIER_ART = .*$", lambda _: f"const TIER_ART = {marks};", s), "utf-8")
    print(pw, ph, (ROOT / "fita" / "selos.png").stat().st_size, "bytes;", len(marks), "letras no tier.js")


if __name__ == "__main__":
    main(sys.argv[1])
