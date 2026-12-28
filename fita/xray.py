"""O Raio-X em cima da tela de carregamento: o que cada um dos dez tem jogado, na carta dele.

Quem é quem, o jogo já mostra nas próprias cartas. O app lê o nome dos campeões nelas, do jeito que você lê, e só escreve em cima da carta que reconheceu. A ordem não é adivinhada:
sem leitor de texto no Windows, ou sem certeza de que fileira é de que time, as cartas ficam como estão e o Raio-X continua em Ao vivo.
"""
from difflib import SequenceMatcher

from . import modes, spots
from .cards import plain
from .extract import ROLES
from .scout import tags

ALIKE, SURE = .74, 2                                       # quão parecido o texto lido precisa ser, e quantas cartas bastam para saber de que time é a fileira
KINDS = ("rift", "solto", "aram")                          # nos outros modos a tela é diferente


def alike(text, name):
    """O quanto o texto da carta parece o nome: o do campeão, sozinho ou dentro do nome da skin."""
    a, b = plain(text), plain(name)
    if not a or not b:
        return 0
    return .98 if len(b) > 2 and b in a else SequenceMatcher(None, a, b).ratio()


def seat(lines, who, w, h):
    """{(fileira, coluna): qual jogador}. `lines` são os textos lidos, [texto, onde começa, onde termina, y], contando do canto do jogo. `who` são os jogadores: {"names", "ours", "role"}.
    Vazio se não der para ter certeza."""
    grid, at, found = spots.cards(w, h), spots.names(w, h), []
    for text, a, b, y in lines:
        row = next((n for n, line in enumerate(at.rows) if abs(y - line) < at.slack), None)
        if row is None:
            continue
        col = min(range(5), key=lambda n: abs((a + b) / 2 - grid[row][n][0] - grid[row][n][2] / 2))
        if abs((a + b) / 2 - grid[row][col][0] - grid[row][col][2] / 2) < at.half:
            found += [(max(alike(text, name) for name in p["names"]), (row, col), n) for n, p in enumerate(who) if p["names"]]
    out = {}
    for score, cell, n in sorted(found, reverse=True):
        if score >= ALIKE and cell not in out and n not in out.values():
            out[cell] = n
    sides = [{who[n]["ours"] for (r, _), n in out.items() if r == row} for row in (0, 1)]
    if any(len(s) > 1 for s in sides) or len(sides[0] | sides[1]) != len(sides[0]) + len(sides[1]):          # gente dos dois times na mesma fileira: alguma leitura saiu errada
        return {}
    for row in (0, 1):
        there = {c: n for (r, c), n in out.items() if r == row}
        if len(there) < SURE:
            out = {cell: n for cell, n in out.items() if cell[0] != row}
            continue
        ours = who[next(iter(there.values()))]["ours"]
        team = [n for n, p in enumerate(who) if p["ours"] == ours]
        roles = [who[n]["role"] for n in team]
        if len(team) == 5 and sorted(map(str, roles)) == sorted(ROLES) and all(ROLES.index(who[n]["role"]) == c for c, n in there.items()):
            out.update({(row, ROLES.index(who[n]["role"])): n for n in team})          # com rota, o jogo põe as cartas na ordem do topo ao suporte
        elif len(team) == 5 and len(there) == 4:                                       # só falta uma carta e só falta uma pessoa
            out[row, next(c for c in range(5) if c not in there)] = next(n for n in team if n not in there.values())
    return out


def brief(tag):
    """A etiqueta no tamanho da carta. As que só repetem a conta de vitórias, que já está em cima dela, saem."""
    text, tone = tag
    if text.startswith("Nenhuma das") or " vitórias em " in text or text.startswith("Quase sem"):
        return None
    return (text.split(":")[0] + " com ele" if text.startswith("Especialista") else text), tone


class Xray:
    def __init__(self, svc):
        self.svc, self.who, self.seats, self.key, self.mixes = svc, [], {}, None, {}

    def on(self):
        return self.svc.cfg["hud_xray"] != "nao" and self.svc.cfg["scout"]

    def feed(self, g, x):
        """Cada leitura. Só interessa a tela de carregamento, em que o relógio ainda está parado no zero."""
        if x["s"]["t"] > 0 or len(g["allPlayers"]) != 10 or modes.playing(g).kind not in KINDS:
            self.who = []
            return
        st, me = self.svc.st, x["me"]
        who = []
        for p in g["allPlayers"]:
            c = self.svc.hud.key(p)
            names = [n for n in (p.get("skinName"), p.get("championName"), st.champ_name(c) if c else None) if n]
            who.append({"champ": c, "ours": p["team"] == me["team"], "me": p is me, "role": p.get("position"), "names": list(dict.fromkeys(names))})
        key = [(p["champ"], p["ours"]) for p in who]
        if key != self.key:
            self.key, self.seats, self.mixes = key, {}, {}
        self.who = who

    def due(self):
        """Ainda falta ler a tela?"""
        return bool(self.who) and self.on() and len(self.seats) < 10

    def look(self, lines, box):
        """O texto que o olho leu nas cartas. Guarda a leitura que reconheceu mais gente."""
        if self.who:
            got = seat([[t, a - box[0], b - box[0], y - box[1]] for t, a, b, y in lines], self.who, box[2], box[3])
            if len(got) > len(self.seats):
                self.seats = got
        return len(self.seats)

    def view(self):
        """O que desenhar nas cartas, ou None fora do carregamento."""
        if not self.who or not self.on() or not self.seats:
            return None
        svc, st = self.svc, self.svc.st
        spot = {(c, side == "ours"): r for side in ("ours", "theirs") for r, c in svc.seats.now[side].items()}
        mine = next((spot.get((p["champ"], True)) or p["role"] for p in self.who if p["me"]), None)
        rows, out = {(r["champ"], r["ours"]): r for r in svc.scout.list}, []
        for (row, col), n in sorted(self.seats.items()):
            p = self.who[n]
            r, role = rows.get((p["champ"], p["ours"])), spot.get((p["champ"], p["ours"])) or p["role"]
            games = (r or {}).get("games") or []
            on, best = [g["win"] for g in games if g["champ"] == p["champ"]], next((brief(t) for t in (tags(p["champ"], role, games, r["points"]) if games else []) if brief(t)), None)
            if p["champ"] in st.champs and (p["champ"], role) not in self.mixes:
                self.mixes[p["champ"], role] = svc.teams.mix([(p["champ"], role if role in ROLES else None)])
            mix = self.mixes.get((p["champ"], role))
            out.append({"row": row, "col": col, "champ": st.champ_name(p["champ"]), "me": p["me"], "foe": not p["ours"] and role in ROLES and role == mine,
                        "wait": r is None and svc.scout.state == "lendo", "hidden": bool(r) and r["name"] is None, "rank": (r or {}).get("rank"), "on": [sum(on), len(on)], "n": len(games),
                        "tag": best, "mix": mix and mix["mix"]})
        info = svc.game.info or {}
        sides = info.get("teams") or {}
        top = next((self.who[n]["ours"] for (row, _), n in self.seats.items() if row == 0), not any(self.who[n]["ours"] for n in self.seats.values()))
        return {"cards": out, "top": top, "ours": (sides.get("ours") or {}).get("mix"), "theirs": (sides.get("theirs") or {}).get("mix"), "chance": (info.get("chance") or {}).get("p")}
