"""Quem joga em qual rota.

O cliente diz a rota do seu time desde o começo e, a partir da temporada de 2027, a dos inimigos nos últimos segundos da seleção. Até lá, o
que falta é deduzido pelas rotas em que cada campeão costuma aparecer no OP.GG. Quando a partida carrega, os feitiços de todo mundo ficam à
vista: quem tem Golpear é o caçador, e o palpite que estava errado se corrige sozinho. O item de suporte e a rota que o jogo escreve ajudam
com o resto. E quando alguém erra mesmo assim, você troca na mão: a troca vale até a partida acabar, e rival, build, chance, picks e painéis
passam a seguir ela.
"""
from .extract import ROLES

SMITE = 11
HELP = {3865, 3866, 3867, 3869, 3870, 3871, 3876, 3877}          # Atlas do Mundo e o que ele vira: só o suporte compra
PETS = {1101, 1102, 1103}                                       # os filhotes da selva


def proofs(team):
    """{campeão: rota} do que dá para provar em um time. `team`: [(campeão, rota escrita ou None, tem Golpear, itens)]. Golpear e o item de suporte são prova,
    porque se vê na hora. A rota escrita é a da fila, e tem gente que combina de trocar: quando a prova diz outra coisa, quem estava naquele lugar fica com o que sobrou."""
    out, said = {}, {c: r for c, r, _, _ in team if r in ROLES}
    hunters = [c for c, _, smite, bag in team if smite or PETS & bag]
    if len(hunters) > 1:                                         # dois com Golpear: vale quem está escrito, ou quem comprou o filhote
        hunters = [c for c in hunters if said.get(c) == "JUNGLE"] or [c for c, _, _, bag in team if PETS & bag]
    if len(hunters) == 1:
        out[hunters[0]] = "JUNGLE"
    helpers = [c for c, _, _, bag in team if HELP & bag and c not in out]
    if len(helpers) == 1:
        out[helpers[0]] = "UTILITY"
    sure = dict(out)
    for c, r in said.items():
        seen = set()
        while c not in out and r in out.values() and r not in seen:      # o lugar dele é de outro: fica com o que era desse outro
            seen.add(r)
            r = said.get(next(k for k, v in sure.items() if v == r)) if r in sure.values() else None
        if c not in out and r in ROLES and r not in out.values():
            out[c] = r
    return out


class Seats:
    def __init__(self, svc):
        self.svc = svc
        self.clear()

    def clear(self):
        """Partida nova: começa do zero."""
        self.auto()
        self.now = {"me": None, "ours": {}, "theirs": {}}      # como ficou da última vez que alguém perguntou
        self.said = {}                                         # {campeão: rota} dos inimigos, quando o cliente mostrar
        self.seen = {"ours": {}, "theirs": {}}                 # {campeão: rota} do que a partida aberta provou
        self.odd = {}                                          # {rota: [(campeão, chance)]} dos inimigos que estão ali por dedução

    def auto(self):
        """Desfaz as trocas."""
        self.fix = {"me": None, "ours": {}, "theirs": {}}      # o que você trocou: sua rota e {campeão: rota} de cada lado

    def hear(self, lanes):
        """O cliente mostrou a rota dos inimigos. Vale mais que a dedução e que a troca feita antes, que era palpite. Trocar de novo depois disso ainda vale."""
        if lanes and not self.said:
            self.fix["theirs"] = {}
        self.said = lanes or self.said

    def prove(self, side, team):
        """A partida abriu e mostrou quem é quem. Vale mais que a dedução e que a troca feita na seleção. Trocar de novo depois disso ainda vale.
        Devolve {campeão: rota} do que já se sabe."""
        got = proofs(team)
        fresh = {c: r for c, r in got.items() if self.seen[side].get(c) != r}
        if fresh:
            self.fix[side] = {c: r for c, r in self.fix[side].items() if got.get(c, r) == r and r not in [v for k, v in got.items() if k != c]}
            self.seen[side] = {**self.seen[side], **got}
        return self.seen[side]

    def loading(self, teams, me):
        """A tela de carregamento abriu: confere o palpite pelos feitiços, antes de a partida começar. `teams`: o que Client.lineup devolve. Devolve (sua rota, nossos, deles)
        quando dá para dizer, ou None."""
        if len(teams) != 2 or me not in teams[0]:
            return None
        ours, theirs = ([(c, r, SMITE in spells, set()) for c, (r, spells) in t.items()] for t in teams)
        self.prove("ours", ours)
        self.prove("theirs", theirs)
        l1, l2 = self.place(teams[0], "ours", {me: self.fix["me"] or self.now["me"]})[0], self.place(teams[1], "theirs")[0]
        if len(teams[0]) == len(teams[1]) == 1:                  # um contra um
            l2 = {next(iter(l1)): next(iter(teams[1]))}
        self.now = {"me": next((r for r, c in l1.items() if c == me), self.now["me"]), "ours": l1, "theirs": l2}
        return self.now["me"], l1, l2

    @staticmethod
    def spells(p):
        """Se o jogador tem Golpear, pelo pacote do jogo. Ele muda de nome quando o filhote cresce, mas Smite fica."""
        return "Smite" in str(p.get("summonerSpells"))

    def rival(self, role):
        """Quando o seu rival é só um palpite: {champ, p, other, q}, com o segundo mais provável. None se já se sabe, ou se o palpite é firme."""
        l = self.odd.get(role) or []
        return {"champ": l[0][0], "p": round(l[0][1], 2), "other": l[1][0], "q": round(l[1][1], 2)} if len(l) > 1 and l[0][1] < .8 and l[1][1] > .15 else None

    @property
    def touched(self):
        return bool(self.fix["me"] or self.fix["ours"] or self.fix["theirs"])

    def place(self, champs, side, known=None, taken=()):
        """({rota: campeão}, {quem está num lugar incerto}). `known`: a rota que o cliente ou o jogo disse. `taken`: rotas já ocupadas.
        Primeiro vale o que você trocou, depois o que o jogo disse, depois o que o cliente disse, e por fim a dedução."""
        champs, out = [c for c in dict.fromkeys(champs) if c], {}
        free = lambda r: r in ROLES and r not in out and r not in taken
        for says in (self.fix[side], self.seen[side], known or {}, self.said if side == "theirs" else {}):
            for c in champs:
                if c not in out.values() and free(says.get(c)):
                    out[says[c]] = c
        left = [c for c in champs if c not in out.values()]
        spots = [r for r in ROLES if free(r)]
        guess, odds = self.svc.engine.guess_lanes(left[:len(spots)], spots, sure=0), self.svc.engine.role_odds
        out.update(guess)
        if side == "theirs":
            self.odd = self.svc.engine.doubts(left[:len(spots)], spots, guess) if guess else {}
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
        out, one = {}, len(players) == 2 and players[0]["team"] != players[1]["team"]
        for side in ("ours", "theirs"):
            team = [p for p in players if (p["team"] == me["team"]) == (side == "ours")]
            by = {key(p): p for p in team if key(p)}
            known = dict(self.prove(side, [(c, p.get("position"), self.spells(p), {i.get("itemID") for i in p.get("items") or []}) for c, p in by.items()]))
            mine = key(me)
            if side == "ours" and mine:
                known[mine] = self.fix["me"] or known.get(mine) or hint
            lanes, maybe = self.place(by, side, known)
            if one and side == "theirs" and by and self.now["me"]:            # um contra um: quem está do outro lado é o seu rival, seja qual for a rota dele
                lanes, maybe = {self.now["me"]: next(iter(by))}, set()
            self.now[side] = lanes
            self.now.pop("firm", None)                         # com o jogo aberto, todo mundo já confirmou
            for r, c in lanes.items():
                if c not in maybe:
                    out[id(by[c])] = r
                if side == "ours" and c == mine:
                    self.now["me"] = r
        return out

    def view(self, maybe=()):
        return {"me": self.now["me"], "ours": self.now["ours"], "theirs": self.now["theirs"], "maybe": sorted(maybe), "touched": self.touched, "told": bool(self.said or self.seen["theirs"])}
