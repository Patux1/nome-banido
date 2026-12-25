"""Quem joga em qual rota.

O cliente diz a rota do seu time desde o começo e, a partir da temporada de 2027, a dos inimigos nos últimos segundos da seleção. O jogo diz
a de todo mundo depois que abre. Até lá, o que falta é deduzido pelas rotas em que cada campeão costuma aparecer no OP.GG. E quando alguém
erra, você troca na mão: a troca vale até a partida acabar, e rival, build, chance, picks e painéis passam a seguir ela.
"""
from .extract import ROLES


class Seats:
    def __init__(self, svc):
        self.svc = svc
        self.clear()

    def clear(self):
        """Partida nova: começa do zero."""
        self.auto()
        self.now = {"me": None, "ours": {}, "theirs": {}}      # como ficou da última vez que alguém perguntou
        self.said = {}                                         # {campeão: rota} dos inimigos, quando o cliente mostrar

    def auto(self):
        """Desfaz as trocas."""
        self.fix = {"me": None, "ours": {}, "theirs": {}}      # o que você trocou: sua rota e {campeão: rota} de cada lado

    def hear(self, lanes):
        """O cliente mostrou a rota dos inimigos. Vale mais que a dedução e que a troca feita antes, que era palpite. Trocar de novo depois disso ainda vale."""
        if lanes and not self.said:
            self.fix["theirs"] = {}
        self.said = lanes or self.said

    @property
    def touched(self):
        return bool(self.fix["me"] or self.fix["ours"] or self.fix["theirs"])

    def place(self, champs, side, known=None, taken=()):
        """({rota: campeão}, {quem está num lugar incerto}). `known`: a rota que o cliente ou o jogo disse. `taken`: rotas já ocupadas.
        Primeiro vale o que você trocou, depois o que o jogo disse, depois o que o cliente disse, e por fim a dedução."""
        champs, out = [c for c in dict.fromkeys(champs) if c], {}
        free = lambda r: r in ROLES and r not in out and r not in taken
        for says in (self.fix[side], known or {}, self.said if side == "theirs" else {}):
            for c in champs:
                if c not in out.values() and free(says.get(c)):
                    out[says[c]] = c
        left = [c for c in champs if c not in out.values()]
        spots = [r for r in ROLES if free(r)]
        guess, odds = self.svc.engine.guess_lanes(left[:len(spots)], spots, sure=0), self.svc.engine.role_odds
        out.update(guess)
        full = len(champs) + len(taken) >= 5                   # com o time fechado não sobra outro lugar para ninguém
        return out, set() if full else {c for r, c in guess.items() if odds(c)[r] < .15}

    def sure(self, *a, **kw):
        """Só quem tem rota de verdade: um palpite ruim no lugar do seu rival estraga a conta inteira."""
        lanes, maybe = self.place(*a, **kw)
        return {r: c for r, c in lanes.items() if c not in maybe}

    def swap(self, side, a, b):
        """Troca quem está em duas rotas do mesmo time. Uma delas pode estar vazia."""
        if side not in ("ours", "theirs") or a not in ROLES or b not in ROLES:
            raise ValueError("Não entendi essa troca de rota.")
        team, moved = self.now[side], False
        for here, there in ((a, b), (b, a)):
            if side == "ours" and self.now["me"] == here:
                self.fix["me"], moved = there, True
            if team.get(here):
                self.fix[side][team[here]], moved = there, True
        if not moved:
            raise ValueError("Ainda não há ninguém nessas duas rotas.")

    # --- a partida já aberta -----------------------------------------------------------
    def spots(self, players, me, key, hint=None):
        """{id do jogador: rota} a partir do placar do jogo. `key` acha o campeão de cada um, `hint` é a sua rota na seleção."""
        out = {}
        for side in ("ours", "theirs"):
            team = [p for p in players if (p["team"] == me["team"]) == (side == "ours")]
            by, known = {key(p): p for p in team if key(p)}, {key(p): p.get("position") for p in team if p.get("position") in ROLES}
            mine = key(me)
            if side == "ours" and mine:
                known[mine] = self.fix["me"] or known.get(mine) or hint
            lanes, maybe = self.place(by, side, known)
            self.now[side] = lanes
            self.now.pop("firm", None)                         # com o jogo aberto, todo mundo já confirmou
            for r, c in lanes.items():
                if c not in maybe:
                    out[id(by[c])] = r
                if side == "ours" and c == mine:
                    self.now["me"] = r
        return out

    def view(self, maybe=()):
        return {"me": self.now["me"], "ours": self.now["ours"], "theirs": self.now["theirs"], "maybe": sorted(maybe), "touched": self.touched, "told": bool(self.said)}
