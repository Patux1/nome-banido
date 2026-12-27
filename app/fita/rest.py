"""A pausa entre uma partida e outra, e a conta de quem está 1/todos.

Quando a partida acaba, um cronômetro pede para você esperar antes da próxima: pouco se ela foi normal, mais se você perdeu ou morreu demais.
É só um aviso. Não trava a fila, não recusa partida e não mexe em nada no cliente.
"""
import time

from . import modes

SHORT, LONG = 5 * 60, 15 * 60                              # a pausa de sempre, e a de depois de uma partida ruim
REMAKE = 5 * 60                                            # partida que acabou antes disso foi refeita: não conta
BUSY = ("ChampSelect", "GameStart", "InProgress", "Reconnect")


def feeding(k, d, a, rift=True):
    """1/todos: morreu demais e quase não participou de abate. No ARAM se morre muito mais, então a conta começa depois."""
    return d >= (5 if rift else 9) and d - k >= 4 and k + a < d


class Rest:
    def __init__(self, svc):
        self.svc, self.game, self.shut = svc, None, None    # a última leitura da partida, e qual delas você já dispensou

    def feed(self, g, x):
        """Cada leitura ao vivo. A última que chegar é a do fim."""
        m = modes.playing(g)
        if m.drill:                                          # no treino não se perde nem se cansa
            self.game = None
            return
        s, ends = x["me"].get("scores") or {}, [e for e in ((g.get("events") or {}).get("Events") or []) if e.get("EventName") == "GameEnd"]
        self.game = {"at": time.time(), "t": x["s"]["t"], "kda": [s.get(k) or 0 for k in ("kills", "deaths", "assists")], "rift": m.kind in ("rift", "antigo"),
                     "won": {"Win": True, "Lose": False}.get(str(ends[-1].get("Result"))) if ends else None}

    def won(self, g):
        """Venceu? O jogo avisa no último instante. Se a gente não pegou o aviso, vale o histórico, que chega um ou dois minutos depois."""
        if g["won"] is None:
            r = self.svc.db.one("SELECT win, ts, duration FROM mine ORDER BY ts DESC LIMIT 1")
            if r and abs(r["ts"] / 1000 + (r["duration"] or 0) - g["at"]) < 400:
                g["won"] = bool(r["win"])
        return g["won"]

    def close(self):
        self.shut = self.game and self.game["at"]

    def view(self):
        """O aviso de agora, ou None. `left` é quanto falta, em segundos."""
        g, how, phase, now = self.game, self.svc.cfg["rest"], self.svc.draft.phase, time.time()
        if how == "nao" or not g or g["at"] == self.shut or g["t"] < REMAKE or phase in BUSY or not phase and now - g["at"] < 12:
            return None
        won, sore = self.won(g), feeding(*g["kda"], g["rift"])
        bad = sore or won is False
        long = LONG if bad else SHORT
        left = round(long - (now - g["at"]))
        if left <= 0 or how == "ruim" and not bad:
            return None
        kda, early = "/".join(map(str, g["kda"])), phase in ("Matchmaking", "ReadyCheck")
        title = "Você entrou na fila antes da hora." if early else f"{kda}. Não entre em outra agora." if sore else "Derrota. Não entre em outra agora." if bad else "Boa vitória. Não emende outra." if won else "Não emende outra partida."
        text = ("Ainda dá para cancelar a busca e terminar a pausa." if phase == "Matchmaking" else "A pausa ainda não acabou.") if early else (
            "Cabeça quente costuma perder a próxima também. Beba água e volte quando o relógio zerar." if bad else "Levante, beba água e descanse a mão. A próxima sai melhor.")
        return {"left": left, "long": long, "bad": bad, "early": early, "title": title, "text": text}
