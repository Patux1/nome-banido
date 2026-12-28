"""O seu ano, no Início: o calendário, a hora em que você joga melhor e com quem você ganha.

Sai do placar das partidas que o app já guarda (board.py), de qualquer modo. Contra bots, treino, personalizada e partida refeita ficam de fora.
"""
import json
import math
import random
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta

from . import board
from .db import unpack

WEEKS = 26
FEW, SURE, TRIES = 40, .05, 400                          # com quantas partidas dá para falar de horário, a chance de ser sorte que o app aceita, e quantas vezes ele embaralha os resultados para medir isso
WIDE = range(2, 7)                                       # o tamanho do horário procurado, em horas
PARTS = (("madrugada", 0, 6), ("manhã", 6, 12), ("tarde", 12, 18), ("noite", 18, 24))
KNOWN, LISTED, MOST = 3, 4, 4                            # do seu lado em 3 partidas deixa de ser coincidência; com 4 entra na lista, que tem até quatro nomes
SEAT = {"TOP": "no topo", "JUNGLE": "na selva", "MIDDLE": "no meio", "BOTTOM": "de atirador", "UTILITY": "de suporte"}


def rows(svc):
    """As partidas que contam, da mais nova para a mais velha."""
    db, who = svc.db, svc.db.get("owner")
    l = [dict(r) for r in db.all(f"SELECT match_id, queue, mode, ts, win, early, more FROM board WHERE who=? AND {board.OPEN}", who)]
    have = {r["match_id"] for r in l}
    l += [dict(board.told(svc, r), more=None) for r in db.all("SELECT match_id, ts, queue, champ, win, duration FROM mine") if r["match_id"] not in have]
    return sorted((r for r in l if not r["early"] and r["queue"] and board.kind(r["queue"], r["mode"]) not in ("bots", "treino")), key=lambda r: -r["ts"])


# --- calendário ---------------------------------------------------------------
def days(l, today=None):
    """{from: o domingo em que a grade começa, to: hoje, days: [[dia, vitórias, derrotas]]}."""
    today = today or date.today()
    start = today - timedelta(days=(today.weekday() + 1) % 7 + 7 * (WEEKS - 1))
    by = {}
    for r in l:
        d = date.fromtimestamp(r["ts"] / 1000)
        if start <= d <= today:
            by.setdefault(d.isoformat(), [0, 0])[0 if r["win"] else 1] += 1
    return {"from": start.isoformat(), "to": today.isoformat(), "days": [[d, *v] for d, v in sorted(by.items())]}


# --- horário ------------------------------------------------------------------
def _start(h):
    return {0: "da meia-noite", 1: "da 1h", 12: "do meio-dia"}.get(h, f"das {h}h")


def _end(h):
    return {0: "à meia-noite", 1: "à 1h", 12: "ao meio-dia"}.get(h, f"às {h}h")


def hours(l, seed=7):
    """{n, parts: as quatro partes do dia, best e worst: o horário que foge do acaso, ou None, few: ainda é pouco}.

    Procurar o melhor horário entre dezenas sempre acha algum. Por isso o app embaralha os resultados centenas de vezes e refaz a busca: o horário só vale se o acaso quase nunca chega tão longe."""
    at = [(datetime.fromtimestamp(r["ts"] / 1000).hour, bool(r["win"])) for r in l]
    n, w = [0] * 24, [0] * 24
    for h, won in at:
        n[h] += 1
        w[h] += won
    total, wins = len(at), sum(w)
    out = {"n": total, "few": total < FEW, "best": None, "worst": None, "parts": [{"name": name, "n": sum(n[a:b]), "w": sum(w[a:b])} for name, a, b in PARTS]}
    if out["few"] or not 0 < wins < total:
        return out
    p, least = wins / total, max(15, .07 * total)
    spans = [(h, k, m) for h in range(24) for k in WIDE for m in (sum(n[(h + i) % 24] for i in range(k)),) if least <= m <= .75 * total]
    if not spans:
        return out
    dev = {m: math.sqrt(p * (1 - p) / m * (total - m) / (total - 1)) for _, _, m in spans}

    def ends(won):
        """O quanto o melhor e o pior horário se afastam da média, em desvios."""
        run = [0]
        for x in won + won:
            run.append(run[-1] + x)
        z = [((run[h + k] - run[h]) / m - p) / dev[m] for h, k, m in spans]
        return max(z), min(z), z
    top, low, z = ends(w)
    bag, dice, over, under = [won for _, won in at], random.Random(seed), 0, 0
    for _ in range(TRIES):
        dice.shuffle(bag)
        won, i = [], 0
        for k in n:
            won.append(sum(bag[i:i + k]))
            i += k
        a, b, _ = ends(won)
        over, under = over + (a >= top - 1e-9), under + (b <= low + 1e-9)

    def span(i):
        h, k, m = spans[i]
        won = sum(w[(h + j) % 24] for j in range(k))
        while not n[h]:                                      # hora sem partida nenhuma na ponta não entra no que ele diz
            h, k = (h + 1) % 24, k - 1
        while not n[(h + k - 1) % 24]:
            k -= 1
        return {"say": f"{_start(h)} {_end((h + k) % 24)}", "from": h, "to": (h + k) % 24, "n": m, "w": won}
    if over / TRIES <= SURE:
        out["best"] = span(z.index(top))
    if under / TRIES <= SURE:
        out["worst"] = span(z.index(low))
    return out


# --- duplas -------------------------------------------------------------------
def side(p, me):
    """Joga do meu lado? Na Arena, quem conta é a dupla, não os outros times."""
    return p["team"] == me["team"] if me.get("team") else p["side"] == me["side"]


def mates(svc, l):
    """{rows: [{name, n, w, say, tone}], alone: {n, w}, read: [quantas partidas já têm o placar inteiro, de quantas]}. Quem aparece do seu lado poucas vezes é coincidência da fila e conta como sozinho."""
    games, names, ids = [], {}, {}
    for r in l:
        more = unpack(r["more"]) if r["more"] else []
        me = next((p for p in more if p["me"]), None)
        if not me:
            continue
        with_ = [p for p in more if not p["me"] and p.get("who") and side(p, me)]
        for p in with_:
            if p.get("id"):
                ids.setdefault(p["who"], p["id"])
        games.append((r, me, with_))
    key = lambda p: p.get("id") or ids.get(p["who"]) or p["who"]
    seen = Counter(key(p) for _, _, w in games for p in w)
    known, by, alone = {k for k, n in seen.items() if n >= KNOWN}, {}, [0, 0]
    for r, me, with_ in games:
        here = [p for p in with_ if key(p) in known]
        if not here:
            alone = [alone[0] + 1, alone[1] + bool(r["win"])]
        for p in here:
            names.setdefault(key(p), p["who"])                       # a lista vem da mais nova para a mais velha: fica o nome de hoje
            by.setdefault(key(p), []).append((r, me["champ"], p["champ"]))
    total = len(games)
    base = sum(bool(r["win"]) for r, _, _ in games) / total if total else .5
    out = []
    for k in sorted((k for k in by if len(by[k]) >= LISTED), key=lambda k: -len(by[k]))[:MOST]:
        n, w = len(by[k]), sum(bool(r["win"]) for r, _, _ in by[k])
        z = (w / n - base) / math.sqrt(max(.05, base * (1 - base)) / n)
        out.append({"name": names[k], "n": n, "w": w, "say": together(svc, by[k]), "tone": "up" if z >= 1.28 else "down" if z <= -1.28 else ""})
    out.sort(key=lambda m: -(m["w"] + 5 * base) / (m["n"] + 5))
    return {"rows": out, "alone": {"n": alone[0], "w": alone[1]}, "read": [total, len(l)]}


def together(svc, l):
    """Em que rotas os dois jogam, pelas partidas que o coach analisou. Sem isso, o modo em que mais se encontram."""
    pairs = Counter()
    for r, mine, theirs in l:
        row = svc.db.one("SELECT report FROM mine WHERE match_id=? AND report IS NOT NULL", r["match_id"])
        ten = {p["champ"]: p["role"] for p in (json.loads(row["report"]).get("ten") or []) if p["ours"]} if row else {}
        if mine in ten and theirs in ten:
            pairs[ten[mine], ten[theirs]] += 1
    if pairs:
        (a, b), n = pairs.most_common(1)[0]
        if n >= 3 and n >= .4 * sum(pairs.values()):
            return f"você {SEAT[a]}, a dupla {SEAT[b]}"
    named = svc.db.get("queue_names") or {}
    (name, n), = Counter(board.title(r["queue"], r["mode"], named) for r, _, _ in l).most_common(1)
    return f"quase sempre no modo {name}" if n >= .7 * len(l) else "em vários modos"


class Year:
    """Guarda a conta pronta: ela só muda quando entra partida nova ou o dia vira."""
    def __init__(self, svc):
        self.svc, self.key, self.val, self.lock = svc, None, None, threading.Lock()

    def view(self):
        db = self.svc.db
        n = db.one("SELECT COUNT(*) n, COUNT(more) m FROM board WHERE who=?", db.get("owner"))
        key = (db.get("owner"), n["n"], n["m"], db.one("SELECT COUNT(report) c FROM mine")["c"], date.today())
        with self.lock:
            if key != self.key:
                l = rows(self.svc)
                self.key, self.val = key, dict(days(l), n=len(l), hours=hours(l), mates=mates(self.svc, l))
            return self.val


def missing(db, who):
    """As partidas dos últimos meses que ainda estão só com a sua linha."""
    since = (time.time() - WEEKS * 7 * 86400) * 1000
    return [r["match_id"] for r in db.all(f"SELECT match_id FROM board WHERE who=? AND more IS NULL AND early=0 AND queue NOT IN (0, 3140) AND ts>=? AND {board.OPEN} ORDER BY ts DESC LIMIT 400", who, since)]
