"""O minimapa: onde ele fica na sua tela, para o pisca cair em cima dele.

O pisca é só um relógio: acende a moldura de tempos em tempos e não sabe nada do que está no mapa. O lado sai da opção de escala do próprio jogo,
e a conta foi acertada com duas medidas de tela: escala 3 em 1440p e escala 2,31. Quem quiser, ajeita na mão, segurando Tab.
"""
import re
import threading
import time

BASE, STEP, RIGHT, BOTTOM = .2012, .25, .0174, .0188        # o lado do mapa na escala zero, quanto ele cresce por ponto de escala e a folga até a beirada. Tudo em partes da altura do jogo
EVERY = (0, 15, 20, 30, 45, 60, 90)                         # de quantos em quantos segundos dá para pedir


def spot(w, h, scale=1., flip=False, place=None):
    """[x, y, lado] do minimapa dentro de um jogo de `w` por `h`. `place` são as folgas e o lado que você acertou na mão."""
    side, bottom, size = place or (RIGHT, BOTTOM, BASE * (1 + STEP * max(0., min(5., scale))))
    s = size * h
    return [round(side * h if flip else w - side * h - s), round(h - bottom * h - s), round(s)]


def place(w, h, x, y, size, flip=False):
    """O contrário: guarda em partes da altura, para continuar certo se a resolução mudar."""
    return [round((x if flip else w - x - size) / h, 4), round((h - y - size) / h, 4), round(size / h, 4)]


def sane(v):
    """O lugar guardado, ou None se não fizer sentido."""
    try:
        a, b, s = (float(x) for x in v)
    except (TypeError, ValueError):
        return None
    return [round(a, 4), round(b, 4), round(s, 4)] if -.1 <= a <= 3 and -.1 <= b <= 1 and .08 <= s <= .8 else None


class Radar:
    def __init__(self, svc):
        self.svc, self.at, self.scale, self.flip, self.hud = svc, 0., 1., False, 0.         # hud: a Escala da interface, de 0 a 1. É dela que sai o tamanho da barra de habilidades

    def read(self):
        """A escala e o lado do minimapa: pelo arquivo de opções do jogo, que muda na hora em que você mexe nelas, ou pelo cliente do LoL se ele não estiver no lugar de sempre."""
        f = self.svc.clips.config()
        try:
            text = f.read_bytes().decode("latin-1") if f else ""
        except OSError:
            text = ""
        find = lambda k: next(iter(re.findall(rf"(?im)^\s*{k}\s*=\s*([\d.]+)", text)), None)
        got = find("MinimapScale"), find("FlipMiniMap"), find("GlobalScale")
        if got[0] is None:
            try:
                hud = (self.svc.client.get("/lol-game-settings/v1/game-settings") or {}).get("HUD") or {}
                got = hud.get("MinimapScale"), hud.get("FlipMiniMap"), hud.get("GlobalScale")
            except (RuntimeError, OSError, AttributeError):
                return
        try:
            if got[0] is not None:
                self.scale, self.flip = float(got[0]), bool(float(got[1] or 0))
            self.hud = max(0., min(1., float(got[2] or 0)))
        except (TypeError, ValueError):
            pass

    def view(self, on=True, docked=False):
        """O que o painel precisa: o intervalo e a conta do lugar. As opções do jogo são relidas de vez em quando, sem segurar a resposta.
        `on`: só pisca no Summoner's Rift. Nos outros modos está todo mundo na mesma rota. `docked`: tem peça encaixada na barra, que precisa da Escala da interface."""
        every = max(0, self.svc.cfg["map_blink"]) if on else 0
        if (every or docked) and time.time() - self.at > 20:
            self.at = time.time()
            threading.Thread(target=self.read, daemon=True).start()
        return {"every": every, "scale": self.scale, "flip": self.flip, "place": self.svc.cfg["map_place"]}
