"""No lugar do Windows, para os testes: apita no primeiro quarto de cada segundo do relógio de parede. No resto não entrega nada, nem silêncio, como o Windows."""
import math
import sys
import time
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fita import sound  # noqa: E402


class Bipe:
    def __init__(self, pid):
        if pid == 13:
            raise OSError("não separa por programa")
        if pid == 66:
            sys.exit("caiu")
        self.at = time.time()

    def read(self):
        n, out = int((time.time() - self.at) * sound.RATE), array("h")
        for i in range(n):
            if (self.at + i / sound.RATE) % 1 < .25:
                v = int(12000 * math.sin(i * .11))
                out.extend((v, v))
        self.at += n / sound.RATE
        return out.tobytes()

    def close(self):
        pass


if __name__ == "__main__":
    sound.main(*sys.argv[1:4], make=Bipe)
