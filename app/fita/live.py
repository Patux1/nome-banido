"""Assiste a partida pela Live Client Data API, que o próprio jogo abre em 127.0.0.1:2999.

Lê, grava e alimenta os painéis de farm e ouro. A análise dos erros espera a partida
acabar: a Riot proíbe app que dita decisão em jogo, e coach falando no meio da luta atrapalha.
"""
import json
import os
import ssl
import time
import traceback
import urllib.error
import urllib.request

from . import modes
from .db import pack

BASE = os.environ.get("FITA_GAME_BASE", "https://127.0.0.1:2999")
# o jogo usa certificado próprio; a exceção vale só para este endereço local
_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE
_open = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=_ctx))


def call(path, body=None, timeout=3):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data, {"content-type": "application/json"})
    with _open.open(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def champ_key(player):
    """rawChampionName vem como 'game_character_displayname_Ahri', igual em qualquer idioma."""
    raw = player.get("rawChampionName") or ""
    return (raw.rsplit("_", 1)[-1] or player.get("championName", "")).lower()


def clean(g):
    """O pacote no formato que o app espera. Na Arena entram na lista os campeões que só fazem figuração, e deles o jogo manda {"error": "Unable to find player"} no lugar dos itens e do placar:
    não são jogadores, então saem. De quem fica, o que não veio direito vira vazio."""
    broken = lambda v: isinstance(v, dict) and "error" in v
    players = []
    for p in g.get("allPlayers") or []:
        if broken(p.get("scores")) and broken(p.get("items")):
            continue
        fix = {k: empty for k, kind, empty in (("items", list, []), ("scores", dict, {}), ("summonerSpells", dict, {})) if not isinstance(p.get(k), kind) or broken(p[k])}
        players.append(dict(p, **fix) if fix else p)
    t, ev = (g.get("gameData") or {}).get("gameTime") or 0, g.get("events")
    ev = ev.get("Events") if isinstance(ev, dict) else None
    ap = g.get("activePlayer")
    return dict(g, allPlayers=players, activePlayer=ap if isinstance(ap, dict) else {}, events={"Events": [e for e in ev or [] if e.get("EventTime", 0) <= t + 5]})           # nos primeiros segundos, a lista ainda pode ser a da partida anterior


def sample(g):
    """Reduz o pacote do jogo ao que a análise usa. None se não for partida jogada por você."""
    ap = g.get("activePlayer") or {}
    if "championStats" not in ap or modes.playing(g).kind == "fora":
        return None
    ids = {ap.get("riotId"), ap.get("summonerName")} - {None, ""}
    me = next((p for p in g["allPlayers"] if {p.get("riotId"), p.get("summonerName")} & ids), None)
    if not me:
        return None
    cs = ap["championStats"]
    alive = lambda same: sum(1 for p in g["allPlayers"] if (p["team"] == me["team"]) == same and not p.get("isDead"))
    return {"me": me, "riot_id": ap.get("riotId") or ap.get("summonerName"), "s": {
        "t": round(g["gameData"]["gameTime"], 1), "hp": round(cs.get("currentHealth", 0)), "hpm": round(cs.get("maxHealth", 0)),
        "g": round(ap.get("currentGold", 0)), "lv": ap.get("level", 0), "cs": me.get("scores", {}).get("creepScore", 0),
        "dead": bool(me.get("isDead")), "aa": alive(True), "ea": alive(False)}}


CALLS = {"DragonKill", "BaronKill", "HeraldKill", "HordeKill", "AtakhanKill", "Multikill", "Ace"}


def calls(g, me):
    """Os avisos do jogo que não vão para o histórico: quem roubou o quê. De nome, só fica se foi você."""
    mine = {me.get("riotIdGameName"), me.get("summonerName"), str(me.get("riotId") or "").split("#")[0]} - {None, ""}
    return [{"n": e["EventName"], "t": round(e.get("EventTime", 0), 1), "me": (e.get("KillerName") or e.get("Acer")) in mine, "stolen": str(e.get("Stolen")) == "True"}
            for e in ((g.get("events") or {}).get("Events") or []) if e.get("EventName") in CALLS]


class Recorder:
    def __init__(self, db, on_end, idle=8, step=2, on_read=None):
        self.db, self.on_end, self.idle, self.step, self.on_read = db, on_end, idle, step, on_read
        self.odd = set()                                 # os erros de leitura que já foram para o fita.log: um aviso de cada basta
        self.session, self.last, self.other, self.people = None, None, "", 0      # other: o modo da partida que a gente acompanha sem gravar. people: quantas pessoas estão nela

    def view(self):
        s = self.session
        return {"recording": bool(s), "samples": len(s["samples"]) if s else 0, "time": s["samples"][-1]["t"] if s else 0,
                "last": self.last}

    def run(self, stop):
        misses = 0
        while not stop.wait(self.step if self.session or self.other else self.idle):
            try:
                g = call("/liveclientdata/allgamedata")
                misses = 0
            except (urllib.error.URLError, OSError, ValueError):
                misses += 1
                if misses >= 4:
                    mode, self.other = self.other, ""
                    if self.session:
                        self.finish()
                    elif mode and (self.people > 1 or not modes.of(mode).drill):             # sem análise, mas o placar dela entra na lista de partidas. Treino sozinho não vai para o histórico
                        self.on_end()
                continue
            try:
                self.feed(g)
            except Exception as e:                    # uma leitura estranha não pode derrubar quem acompanha a partida
                if repr(e) not in self.odd:
                    self.odd.add(repr(e))
                    print(f"! leitura ao vivo estranha, pulei: {e!r}")
                    traceback.print_exc()

    def feed(self, g):
        g = clean(g)
        x = sample(g)
        if not x:
            return
        if g["gameData"]["gameMode"] != "CLASSIC":      # fora do Rift normal só os painéis funcionam: não tem gravação para analisar
            self.other, self.people = g["gameData"]["gameMode"], sum(not p.get("isBot") for p in g["allPlayers"])
            if self.on_read:
                self.on_read(g, x)
            return
        started = int(time.time() - x["s"]["t"])
        s = self.session
        if s and (s["champ"] != champ_key(x["me"]) or s["samples"] and x["s"]["t"] < s["samples"][-1]["t"] - 5):
            self.finish()                     # outro campeão, ou o relógio voltou: começou outra partida sem a gente ver o fim
        if not self.session:
            self.session = {"started": started, "riot_id": x["riot_id"], "champ": champ_key(x["me"]), "samples": [], "events": []}
        ss = self.session["samples"]
        if not ss or x["s"]["t"] > ss[-1]["t"]:
            ss.append(x["s"])
        self.session["events"] = calls(g, x["me"]) or self.session["events"]
        if len(ss) % 60 == 0:                 # salva no caminho: se o PC cair, a gravação fica
            self.save()
        if self.on_read:
            self.on_read(g, x)

    def save(self):
        s = self.session
        self.db.run("INSERT OR REPLACE INTO live(id,started,riot_id,champ_key,match_id,data) VALUES(?,?,?,?,NULL,?)",
                    s.setdefault("id", s["started"]), s["started"], s["riot_id"], s["champ"], pack({"samples": s["samples"], "events": s.get("events") or []}))

    def finish(self):
        s = self.session
        self.session = None
        if s and s["samples"][-1]["t"] > 300:
            self.session = s
            self.save()
            self.session = None
            self.last = {"champ": s["champ"], "ended": int(time.time()), "minutes": round(s["samples"][-1]["t"] / 60)}
            self.on_end()
