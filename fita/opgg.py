"""Meta, builds e confrontos pelo servidor MCP oficial do OP.GG. Público, sem chave.

https://github.com/opgginc/opgg-mcp
"""
import http.client
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime

from . import __version__

URL = os.environ.get("FITA_OPGG", "https://mcp-api.op.gg/mcp")
LANE = {"TOP": "top", "JUNGLE": "jungle", "MIDDLE": "mid", "BOTTOM": "adc", "UTILITY": "support"}
DIVISION = {1: "I", 2: "II", 3: "III", 4: "IV"}
SPOT = {"TOP": "TOP", "JUNGLE": "JUNGLE", "MID": "MIDDLE", "ADC": "BOTTOM", "BOT": "BOTTOM", "BOTTOM": "BOTTOM", "SUPPORT": "UTILITY", "UTILITY": "UTILITY"}
# seu elo -> (filtro do OP.GG, como chamar na tela). Esmeralda fica de fora porque Esmeralda para cima já é o padrão deles
TIERS = {"IRON": ("ibsg", "do Ferro ao Ouro"), "BRONZE": ("ibsg", "do Ferro ao Ouro"), "SILVER": ("silver", "na Prata"), "GOLD": ("gold", "no Ouro"),
         "PLATINUM": ("platinum_plus", "da Platina para cima"), "DIAMOND": ("diamond_plus", "do Diamante para cima")}


# o filtro de elo da tela -> (filtro do OP.GG, nome na lista, como entra em uma frase). Sem filtro, eles contam de Esmeralda para cima
ELOS = {"": (None, "Esmeralda+", "de Esmeralda para cima"), "all": ("all", "Todos", "em todos os elos"),
        "iron": ("iron", "Ferro", "no Ferro"), "bronze": ("bronze", "Bronze", "no Bronze"), "silver": ("silver", "Prata", "na Prata"), "gold": ("gold", "Ouro", "no Ouro"),
        "platinum": ("platinum", "Platina", "na Platina"), "emerald": ("emerald", "Esmeralda", "na Esmeralda"), "diamond": ("diamond", "Diamante", "no Diamante"),
        "ibsg": ("ibsg", "Ferro ao Ouro", "do Ferro ao Ouro"), "gold_plus": ("gold_plus", "Ouro+", "do Ouro para cima"),
        "platinum_plus": ("platinum_plus", "Platina+", "da Platina para cima"), "diamond_plus": ("diamond_plus", "Diamante+", "do Diamante para cima"),
        "master_plus": ("master_plus", "Mestre+", "do Mestre para cima")}
DETAIL = "lol_get_summoner_game_detail"
DOWN = 60                   # segundos sem insistir em uma pergunta que falhou, quando já existe uma resposta guardada
STALE = 5 * 86400           # na seleção não dá tempo de esperar: resposta de até cinco dias serve, e a nova vem por trás


class OpggError(RuntimeError):
    pass


class Slow(OpggError):
    """O OP.GG pediu para ir mais devagar."""


class Cold(Exception):
    """Era para usar só o que já está guardado, e isto não está."""


def exact(lane):
    """As taxas de escolha de uma rota vêm arredondadas para 1%, mas os jogos de cada campeão não. O total de partidas é um número só, o que cabe em todas as taxas ao mesmo
    tempo: com ele, 7% vira 7,4%. Se não houver um que caiba, ficam as que vieram."""
    low = max((c["play"] / (c["pick"] + .005) for c in lane if c["pick"]), default=0)
    high = min((c["play"] / (c["pick"] - .005) for c in lane if c["pick"] >= .015), default=0)
    if 0 < low <= high * 1.002:
        for c in lane:
            c["pick"] = round(c["play"] / ((low + high) / 2), 4)
    return lane


def slug(name):
    """'Kai'Sa' -> KAISA, 'Dr. Mundo' -> DR_MUNDO, 'Nunu & Willump' -> NUNU_WILLUMP."""
    return re.sub(r"[^A-Z0-9]+", "_", re.sub(r"['’]", "", name).upper()).strip("_")


_TOKEN = re.compile(r'\s*(?:("(?:[^"\\]|\\.)*")|(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)|([A-Za-z_]\w*)|([()\[\],]))')


def parse(text):
    """Algumas ferramentas devolvem JSON, outras um formato compacto:

        class Mid: champion,play,win
        <linha vazia>
        Resposta(Data([Mid("Ahri",10,6)]))
    """
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    head, _, body = text.partition("\n\n")
    classes = {}
    for line in head.splitlines():
        m = re.match(r"class (\w+): ?(.*)", line)
        if m:
            classes[m.group(1)] = [f for f in m.group(2).split(",") if f]
    toks, i = [], 0
    body = body.strip()
    while i < len(body):
        m = _TOKEN.match(body, i)
        if not m:
            raise OpggError("O OP.GG mudou o formato da resposta.")
        toks.append(m)
        i = m.end()
    pos = 0

    def seq(end):
        nonlocal pos
        out = []
        while toks[pos].group(4) != end:
            out.append(value())
            if toks[pos].group(4) == ",":
                pos += 1
        pos += 1
        return out

    def value():
        nonlocal pos
        s, n, w, p = toks[pos].groups()
        pos += 1
        if s is not None:
            return json.loads(s)
        if n is not None:
            return float(n) if re.search(r"[.eE]", n) else int(n)
        if p == "[":
            return seq("]")
        if w is not None:
            if pos < len(toks) and toks[pos].group(4) == "(":
                pos += 1
                return dict(zip(classes.get(w, []), seq(")")))
            return {"true": True, "false": False}.get(w.lower())
        raise OpggError("O OP.GG mudou o formato da resposta.")
    try:
        return value()
    except IndexError:
        raise OpggError("A resposta do OP.GG veio cortada.") from None


def dig(d, key):
    """O primeiro valor com esse nome, em qualquer canto da resposta."""
    if isinstance(d, dict) and d.get(key) is not None:
        return d[key]
    return next((r for v in (d.values() if isinstance(d, dict) else d if isinstance(d, list) else ()) for r in [dig(v, key)] if r is not None), None)


def walk(d):
    """Todos os objetos de uma resposta, em qualquer canto dela."""
    if isinstance(d, dict):
        yield d
    for v in d.values() if isinstance(d, dict) else d if isinstance(d, list) else ():
        yield from walk(v)


def pro_card(d):
    """A ficha de um pro na resposta do OP.GG: {nick, real, name, tag, team}. None se não veio conta."""
    p = dig(d, "player")
    p = p if isinstance(p, dict) else {}
    rid, team = p.get("riot_id"), p.get("team")
    if not isinstance(rid, dict) or not rid.get("game_name") or not rid.get("tagline"):
        return None
    return {"nick": p.get("nickname") or "", "real": p.get("real_name") or "", "name": rid["game_name"], "tag": rid["tagline"], "team": team.get("name") if isinstance(team, dict) else None}


class Opgg:
    """Os pedidos têm quatro pressas. "" é o normal, de fundo: dois por vez, com folga. "frente" é a tela que você abriu: não espera os de fundo.
    "ja" é a seleção de campeões: também não espera, e aceita resposta vencida enquanto a nova não chega. "cache" não sai para a internet."""
    def __init__(self, db, max_age, send=None, elo=lambda: ""):
        self.db, self.max_age, self.send, self.elo = db, max_age, send or self._send, elo
        self.last, self.fresh_after, self.turn = 0., 0, 0
        self.gate, self.slots, self.calm, self.keys = threading.Lock(), threading.BoundedSemaphore(8), threading.BoundedSemaphore(2), {}
        self.local, self.lines, self.old, self.tls, self.busy = threading.local(), [], {}, None, False
        self.mem, self.guides, self._lanes = OrderedDict(), {}, (None, None)      # o que já foi lido, para não abrir o mesmo JSON mil vezes
        self._at, self._ids, self.down = (None, 0, None), (None, None), {}        # down: quando cada pergunta falhou pela última vez

    # --- pressa -------------------------------------------------------------------
    @property
    def mode(self):
        return getattr(self.local, "mode", "")

    @contextmanager
    def rush(self, mode="ja"):
        was, self.local.mode = self.mode, mode
        try:
            yield
        finally:
            self.local.mode = was

    def many(self, jobs, width=6, tell=None):
        """Adianta vários pedidos ao mesmo tempo, com a pressa de quem chamou. Quem precisar da resposta pergunta de novo, e aí ela já está guardada:
        por isso o erro de um não derruba os outros."""
        jobs, mode, done = list(jobs), self.mode, [0]
        if mode == "cache" or not jobs:
            return
        it, lock = iter(jobs), threading.Lock()

        def work():
            with self.rush(mode):
                while True:
                    with lock:
                        job = next(it, None)
                    if job is None:
                        return
                    try:
                        job()
                    except RuntimeError:
                        pass
                    with lock:
                        done[0] += 1
                        n = done[0]
                    if tell:
                        tell(n, len(jobs))

        def run():
            try:
                work()
            finally:
                self.db.close()
        if len(jobs) == 1:
            return work()
        ts = [threading.Thread(target=run, daemon=True) for _ in range(min(width, len(jobs)))]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    # --- rede ----------------------------------------------------------------------
    def _post(self, data, head):
        """Um pedido, de preferência por uma conexão que já está aberta: abrir outra custa mais do que a resposta. Com proxy no sistema, vai pelo caminho comum do Python."""
        u = urllib.parse.urlsplit(URL)
        if urllib.request.getproxies().get(u.scheme) and not urllib.request.proxy_bypass(u.hostname):
            with urllib.request.urlopen(urllib.request.Request(URL, data, head), timeout=30) as r:
                return r.read()
        while True:
            with self.gate:
                kept = [x for x in self.lines if time.time() - x[1] < 20]            # parada há mais tempo, o outro lado já deve ter fechado
                for c, _ in self.lines:
                    if not any(c is k for k, _ in kept):
                        c.close()
                old, self.lines = kept.pop()[0] if kept else None, kept
                if u.scheme == "https" and not self.tls:
                    self.tls = ssl.create_default_context()
            c = old or (http.client.HTTPSConnection(u.hostname, u.port, timeout=30, context=self.tls) if u.scheme == "https" else http.client.HTTPConnection(u.hostname, u.port, timeout=30))
            try:
                c.request("POST", u.path or "/", data, head)
                r = c.getresponse()
                out, code = r.read(), r.status
            except (http.client.HTTPException, OSError):
                c.close()
                if old:                                      # essa tinha caído enquanto esperava: tenta com uma nova
                    continue
                raise
            if r.will_close:
                c.close()
            else:
                with self.gate:
                    self.lines.append((c, time.time()))
            if code >= 400:
                raise urllib.error.HTTPError(URL, code, r.reason, r.headers, None)
            return out

    def _send(self, tool, args):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": tool, "arguments": dict(args, client_app=f"NomeBanido/{__version__}")}}
        if tool == "tools/list":                             # o que cada ferramenta aceita, em vez de uma resposta dela
            body = {"jsonrpc": "2.0", "id": 1, "method": tool, "params": {k: args[k] for k in ("cursor",) if args.get(k)}}
        try:
            raw = self._post(json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": f"NomeBanido/{__version__}"}).decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise Slow("O OP.GG pediu para ir mais devagar. Tente de novo daqui a pouco.") from None
            raise OpggError(f"O OP.GG respondeu com erro {e.code}.") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise OpggError(f"Sem conexão com o OP.GG: {getattr(e, 'reason', e) or type(e).__name__}") from None
        if not raw.lstrip().startswith("{"):     # também pode vir como event-stream
            raw = next((x[5:] for x in raw.splitlines() if x.startswith("data:")), "{}")
        d = json.loads(raw)
        if "error" in d or (d.get("result") or {}).get("isError"):
            raise OpggError("sem-dado")
        if tool == "tools/list":
            r = d.get("result") or {}
            it = next((t for t in r.get("tools") or [] if t.get("name") == args["name"]), None)
            if not it and r.get("nextCursor") and r["nextCursor"] != args.get("cursor"):
                return self._send(tool, dict(args, cursor=r["nextCursor"]))
            return json.dumps(((it or {}).get("inputSchema") or {}).get("properties") or {})
        try:
            return d["result"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise OpggError("O OP.GG mudou o formato da resposta.") from None

    def call(self, tool, args, hours=None, slim=lambda d: d):
        """Com cache. Se o OP.GG cair, usa a última resposta boa. `slim` corta o que não interessa antes de guardar."""
        key = tool + json.dumps(args, sort_keys=True)
        row, mode = self.db.one("SELECT ts,v FROM cache WHERE k=?", key), self.mode
        old = row and (lambda: self.keep(key, row["ts"], lambda: json.loads(row["v"])))
        if row and row["ts"] >= self.fresh_after and time.time() - row["ts"] < (hours or self.max_age()) * 3600:
            return old()
        if row and self.down.get(key, 0) > max(self.fresh_after, time.time() - DOWN):     # acabou de falhar: vale a guardada, sem insistir a cada pergunta
            return old()
        if row and mode in ("ja", "cache") and time.time() - row["ts"] < STALE:
            self.renew(key, lambda: self.call(tool, args, hours, slim))
            return old()
        if mode == "cache":
            raise Cold(tool)
        try:
            return self.fetch(key, row, tool, args, slim)
        except OpggError:
            self.down[key] = time.time()
            if row:
                return old()
            raise

    @contextmanager
    def only(self, key):
        """Dois pedidos iguais ao mesmo tempo viram um só."""
        with self.gate:
            k = self.keys.setdefault(key, [threading.Lock(), 0])
            k[1] += 1
        try:
            with k[0]:
                yield
        finally:
            with self.gate:
                k[1] -= 1
                if not k[1]:
                    self.keys.pop(key, None)

    def ask(self, tool, args, slim, calm):
        if calm and self.send == self._send:
            time.sleep(max(0, self.last + .15 - time.time()))
        for wait in (2, 5, 0):
            try:
                return slim(parse(self.send(tool, args)))
            except Slow:
                if not wait:
                    raise
                time.sleep(wait)
            except OpggError as e:
                if str(e) != "sem-dado":
                    raise
                return None                              # combinação que não existe: também vale guardar
            finally:
                self.last = time.time()

    def fetch(self, key, row, tool, args, slim):
        calm = not self.mode
        if calm:
            self.calm.acquire()
        try:
            with self.only(key):
                late = self.db.one("SELECT ts,v FROM cache WHERE k=?", key)
                if late and (not row or late["ts"] > row["ts"]) and late["ts"] >= self.fresh_after:
                    return self.keep(key, late["ts"], lambda: json.loads(late["v"]))      # outra tela pediu o mesmo enquanto esta esperava
                with self.slots:
                    out = self.ask(tool, args, slim, calm)
                now = int(time.time())
                self.db.run("INSERT OR REPLACE INTO cache VALUES(?,?,?)", key, now, json.dumps(out))
                return self.keep(key, now, lambda: out)
        finally:
            if calm:
                self.calm.release()

    def renew(self, key, job):
        """Pede de novo, sem pressa, o que foi usado vencido."""
        with self.gate:
            self.old.setdefault(key, job)
            if self.busy:
                return
            self.busy = True

        def run():
            while True:
                with self.gate:
                    if not self.old:
                        self.busy, self.turn = False, self.turn + 1       # quem somou os números velhos refaz a conta na próxima vez
                        break
                    job = self.old.pop(next(iter(self.old)))
                try:
                    job()
                except RuntimeError:
                    pass
            self.db.close()
        threading.Thread(target=run, daemon=True).start()

    def keep(self, key, ts, load):
        """Guarda na memória as últimas respostas abertas. Quem recebe não pode mexer no conteúdo."""
        hit = self.mem.get(key)
        if hit and hit[0] == ts:
            return hit[1]
        out = load()
        self.mem[key] = (ts, out)
        while len(self.mem) > 80:
            try:
                self.mem.popitem(last=False)
            except KeyError:                     # outra linha de execução limpou primeiro
                break
        return out

    # --- perguntas que o app faz --------------------------------------------------
    def champions(self):
        """nome em inglês -> id. Existem cópias de um modo especial ('Jade_Ahri') com o
        mesmo nome e outro id; vale sempre o menor, que é o campeão de verdade."""
        d = self.call("lol_list_champions", {"lang": "en_US", "desired_output_fields": ["data.champions[].{champion_id,key,name}"]}, 168)
        if self._ids[0] is d:
            return self._ids[1]
        out = {}
        for c in sorted(d["data"]["champions"], key=lambda c: -c["champion_id"]):
            if not c["key"].startswith("Jade_"):
                out[c["name"]] = c["champion_id"]
        self._ids = (d, out)
        return out

    def lanes(self):
        """A força de cada campeão em cada rota, no elo escolhido. Enquanto os números dele não chegam, valem os de Esmeralda para cima."""
        elo = self.elo()
        return elo and self.at(elo) or self.base()

    @property
    def on(self):
        """O elo que está valendo mesmo: vazio enquanto o escolhido ainda não foi baixado."""
        elo = self.elo()
        return elo if elo and self.at(elo) else ""

    def at(self, elo):
        if self._at[0] != elo:
            row = self.db.one("SELECT ts,v FROM cache WHERE k=?", f"rotas:{elo}")
            self._at = (elo, row["ts"] if row else 0, json.loads(row["v"]) if row else None)
        return self._at[2]

    def age(self, elo):
        """Há quantas horas os números desse elo foram baixados. Infinito se nunca."""
        self.at(elo)
        return (time.time() - self._at[1]) / 3600 if self._at[2] else float("inf")

    def spots(self):
        """{campeão: (jogos, rota principal, nome)}, de Esmeralda para cima."""
        main = {}
        for role, lane in self.base().items():
            for c in lane:
                if c["play"] > main.get(c["champ"], (0,))[0]:
                    main[c["champ"]] = (c["play"], role, c["name"])
        return main

    def thin(self):
        """Quase ninguém joga de Esmeralda para cima? É o que acontece quando a temporada nova zera o elo de todo mundo."""
        plays = sorted((c["play"] for lane in self.base().values() for c in lane), reverse=True)[:20]
        return not plays or plays[-1] < 800

    def load(self, elo, tell=None):
        """Baixa a força de todos os campeões em um elo. A lista de rotas do OP.GG não aceita filtro, mas a ficha de cada campeão aceita e traz todas as rotas dele."""
        main, got = {int(c): tuple(x) for c, x in (self.db.get("spots") or {}).items()}, {}
        main.update(self.spots())                        # quem sumiu da lista de Esmeralda para cima continua sendo perguntado

        def ask(champ, role, name):
            got[champ] = self.call("lol_get_champion_analysis", {"champion": slug(name), "position": LANE[role], "game_mode": "ranked", "lang": "en_US", "tier": ELOS[elo][0], "desired_output_fields": [
                "data.summary.positions[].name", "data.summary.positions[].stats.{play,win_rate,ban_rate}", "data.summary.positions[].stats.tier_data.{tier,rank,rank_prev_patch}",
                "data.summary.positions[].roles[].stats.{play,win}"]}, 20)
        with self.rush("frente"):
            self.many([lambda c=c, r=r, n=n: ask(c, r, n) for c, (_, r, n) in main.items()], 5, tell)
        if len(got) < .8 * len(main):
            raise OpggError(f"O OP.GG não mandou os números {ELOS[elo][2]}. Tente de novo daqui a pouco.")
        out = {role: [] for role in LANE}
        for champ, d in got.items():
            for p in (((d or {}).get("data") or {}).get("summary") or {}).get("positions") or []:
                role, st = SPOT.get(p.get("name")), p.get("stats") or {}
                if not role or not st.get("play"):
                    continue
                seen = [x.get("stats") or {} for x in p.get("roles") or []]          # a taxa vem arredondada; as vitórias por função, não
                n, w, t = sum(x.get("play") or 0 for x in seen), sum(x.get("win") or 0 for x in seen), st.get("tier_data") or {}
                out[role].append({"champ": champ, "name": main[champ][2], "play": st["play"], "win": round(st["play"] * (w / n if n else st.get("win_rate") or .5)), "pick": 0.,
                                  "ban": st.get("ban_rate") or 0, "tier": t.get("tier"), "rank": t.get("rank") or 0, "prev": t.get("rank_prev_patch")})
        if not all(out.values()):
            raise OpggError("O OP.GG mudou o formato da resposta.")
        for lane in out.values():
            total = sum(c["play"] for c in lane) / 2                     # cada partida tem dois de cada rota
            lane.sort(key=lambda c: (not c["rank"], c["rank"], -c["play"]))
            for i, c in enumerate(lane):
                c["pick"], c["rank"] = round(c["play"] / total, 4), c["rank"] or i + 1
        now = int(time.time())
        self.db.run("INSERT OR REPLACE INTO cache VALUES(?,?,?)", f"rotas:{elo}", now, json.dumps(out))
        self._at = (elo, now, out)
        return out

    def base(self):
        """rota -> [{champ, name, play, win, pick, tier, rank, prev}], da mais forte para a mais fraca, de Esmeralda para cima."""
        ids = self.champions()
        fields = [f"data.positions.{p}[].{{champion,is_rip,play,win,pick_rate,ban_rate,role_rate,tier,rank,rank_prev_patch}}" for p in LANE.values()]
        d = self.call("lol_list_lane_meta_champions", {"position": "all", "lang": "en_US", "desired_output_fields": fields})
        if self._lanes[0] is d:
            return self._lanes[1]
        out = {role: exact([{"champ": ids[c["champion"]], "name": c["champion"], "play": c["play"], "win": c["win"], "pick": c["pick_rate"],
                              "ban": c["ban_rate"], "tier": c["tier"], "rank": c["rank"], "prev": c.get("rank_prev_patch")}
                             for c in d["data"]["positions"].get(p) or [] if c["champion"] in ids and c["play"] and not c.get("is_rip")])
               for role, p in LANE.items()}
        self._lanes = (d, out)
        return out

    def matchup(self, role, mine, foe):
        """Tudo do confronto: builds, runas e a lista de confrontos de `mine`. None se não existir, ou se a resposta for de outra rota."""
        d = self.call("lol_get_lane_matchup_guide", {"my_champion": slug(mine), "opponent_champion": slug(foe), "position": LANE[role], "lang": "pt_BR"})
        if d and d.get("position") not in (None, LANE[role]):
            return None
        if d and d.get("data"):
            seen = self.guides.setdefault((role, mine), [])
            if foe not in seen:
                seen.append(foe)
        return d and d.get("data")

    def overall(self, role, champ, tier=None):
        """Resumo geral do campeão, sem rival. Sem `tier`, o OP.GG conta de Esmeralda para cima."""
        block = "{ids[],pick_rate,play,win}"
        args = {"champion": slug(champ), "position": LANE[role], "game_mode": "ranked", "lang": "en_US",
                "desired_output_fields": [f"data.core_items.{block}", f"data.boots.{block}", f"data.starter_items.{block}",
                                          *(f"data.{k}[].{block}" for k in ("fourth_items", "fifth_items", "sixth_items")),
                                          f"data.summoner_spells.{block}", f"data.skill_masteries.{block}", "data.skills.{order[],play,win}",
                                          "data.runes.{primary_page_id,primary_rune_ids[],secondary_page_id,secondary_rune_ids[],stat_mod_ids[],play,win,pick_rate}"]}
        d = self.call("lol_get_champion_analysis", dict(args, tier=tier) if tier else args)
        return d and d.get("data")

    def combos(self, role, champ):
        """Os combos do campeão, com o vídeo de cada um: [[nome, endereço]]."""
        d = self.call("lol_get_champion_analysis", {"champion": slug(champ), "position": LANE[role], "game_mode": "ranked", "lang": "en_US", "desired_output_fields": ["data.skill_combos[].{name,video_url}"]}, 24 * 7)
        return [[x["name"], x["video_url"]] for x in ((d or {}).get("data") or {}).get("skill_combos") or [] if x.get("name") and x.get("video_url")]

    def leaders(self, champ, region):
        """Quem mais joga do campeão num servidor: [{name, tag, region, place, tier, div, lp, play, win}]. O OP.GG solta dez."""
        d = self.call("lol_list_champion_leaderboard", {"region": region, "champion": slug(champ), "desired_output_fields": [
            "leaderboard[].rank", "leaderboard[].summoner.{game_name,tagline}", "leaderboard[].summoner.league_stats[].game_type",
            "leaderboard[].summoner.league_stats[].tier_info.{tier,division,lp}", "leaderboard[].most_champion_stat.{play,win}"]}, 96)
        out = []
        for x in (d or {}).get("leaderboard") or []:
            who, st = x.get("summoner") or {}, x.get("most_champion_stat") or {}
            solo = next((q.get("tier_info") or {} for q in who.get("league_stats") or [] if q.get("game_type") == "SOLORANKED"), {})
            if who.get("game_name") and solo.get("tier"):
                out.append({"name": who["game_name"], "tag": who.get("tagline") or "", "region": region, "place": x.get("rank"), "tier": solo["tier"],
                            "div": solo.get("division"), "lp": solo.get("lp") or 0, "play": st.get("play") or 0, "win": st.get("win") or 0})
        return out

    def recent(self, region, name, tag):
        """As últimas ranqueadas de um jogador: campeão, rota, itens finais, runa principal, segunda árvore e resultado."""
        def slim(d):
            out = []
            for g in ((d or {}).get("data") or {}).get("game_history") or []:
                p = next((p for p in g.get("participants") or [] if p), None)
                if p and g.get("game_type") == "SOLORANKED":
                    s = p.get("stats") or {}
                    out.append({"at": g.get("created_at"), "champ": p.get("champion_id"), "role": SPOT.get(str(p.get("position")).upper()), "items": p.get("items") or [],
                                "rune": [(p.get("rune") or {}).get(k) for k in ("primary_page_id", "primary_rune_id", "secondary_page_id")], "spells": p.get("spells") or [],
                                "kda": [s.get("kill") or 0, s.get("death") or 0, s.get("assist") or 0], "win": s.get("result") == "WIN"})
            return out
        return self.call("lol_list_summoner_matches", {"region": region, "game_name": name, "tag_line": tag, "limit": 20, "lang": "en_US",
                                                       "desired_output_fields": ["data.game_history"]}, 24, slim) or []

    # --- elo de quem é pro -------------------------------------------------------------
    def pro(self, who, region):
        """Quem o OP.GG acha por esse apelido ou nome de batismo num servidor: {nick, real, name, tag, team}, ou None.
        A busca deles é frouxa: se a pessoa não está lá, vem outra de nome parecido. Quem chama tem que conferir."""
        return self.call("lol_get_pro_player_riot_id", {"player_name": who, "region": region}, 24 * 5, pro_card)

    def rank(self, name, tag, region):
        """O elo de agora na solo/duo: {tier, div, lp, region}. None se ele não tem."""
        d = self.call("lol_get_summoner_profile", {"region": region, "game_name": name, "tag_line": tag, "lang": "en_US", "desired_output_fields": [
            "data.summoner.league_stats[].game_type", "data.summoner.league_stats[].tier_info.{tier,division,lp}"]}, 24)
        solo = next((q.get("tier_info") or {} for q in dig(d, "league_stats") or [] if q.get("game_type") == "SOLORANKED"), {})
        return {"tier": solo["tier"], "div": solo.get("division"), "lp": solo.get("lp") or 0, "region": region} if solo.get("tier") else None

    def ladder(self, region, name, tag):
        """O passado de um perfil na solo/duo: {marks: últimos pontos anotados, past: como cada temporada acabou e até onde chegou, peak: o pico desta}."""
        info = "{created_at,division,lp,tier}"

        def spot(x):
            """[quando, elo, divisão, PDL], ou None."""
            t = x.get("tier_info") or x if isinstance(x, dict) else {}
            if not t.get("tier") or not x.get("created_at"):
                return None
            div = t.get("division")
            return [int(datetime.fromisoformat(x["created_at"]).timestamp()), t["tier"], None if t["tier"] in ("MASTER", "GRANDMASTER", "CHALLENGER") else DIVISION.get(div, div), t.get("lp") or 0]

        def slim(d):
            solo = lambda s: next((e for e in (s or {}).get("rank_entries") or [] if e.get("game_type") == "SOLORANKED"), {})
            past = [{"id": s.get("season_id"), "end": spot(solo(s).get("rank_info")), "high": spot(solo(s).get("high_rank_info"))} for s in dig(d, "previous_season_tiers") or []]
            return {"known": True, "marks": sorted(p for p in map(spot, dig(d, "lp_histories") or []) if p), "past": sorted((p for p in past if p["end"]), key=lambda p: p["end"][0]),
                    "peak": spot(solo(dig(d, "current_season_high_tiers")).get("high_rank_info"))}
        ask = ("lol_get_summoner_profile", {"region": region, "game_name": name, "tag_line": tag, "lang": "en_US", "desired_output_fields": [
            "data.summoner.lp_histories", "data.summoner.previous_season_tiers[].season_id", "data.summoner.previous_season_tiers[].rank_entries[].game_type",
            f"data.summoner.previous_season_tiers[].rank_entries[].rank_info.{info}", f"data.summoner.previous_season_tiers[].rank_entries[].high_rank_info.{info}",
            "data.summoner.current_season_high_tiers.rank_entries[].game_type", f"data.summoner.current_season_high_tiers.rank_entries[].high_rank_info.{info}"]})
        # perfil que o OP.GG não conhece passa a existir assim que alguém abre a página dele, então pergunta de novo mais cedo
        return self.call(*ask, 6, slim) or self.call(*ask, .2, slim) or {"known": False, "marks": [], "past": [], "peak": None}

    def near(self, region, name, tag, until):
        """As últimas ranqueadas solo de um jogador que terminaram até `until`, com o elo que o OP.GG anotou dele em cada uma:
        [[quando começou, duração, campeão, venceu, elo, divisão, PDL]]. A lista deles vai até a vigésima partida e não diz o elo: quem diz é o detalhe de cada
        uma, e o nome dos campos sai do que a ferramenta anuncia. Se o primeiro detalhe vier sem elo, não insiste."""
        takes = self.call("tools/list", {"name": DETAIL}, 24) or {}
        told = str((takes.get("desired_output_fields") or {}).get("description")).split("Available fields:")[-1].split("\n\n")[0]
        every = re.findall(r"^- (data\S*)", told, re.M)
        who = {"region": region, "game_name": name, "tag_line": tag, "lang": "en_US"}
        base = dict(who, desired_output_fields=[f for f in every if re.search("tier|participant|team|champion", f)] or every or ["data"])
        with self.slots:
            l, rows = self.ask("lol_list_summoner_matches", dict(who, limit=20, desired_output_fields=["data.game_history"]), lambda d: d, True), []
        for g in dig(l, "game_history") or []:
            p = next((p for p in g.get("participants") or [] if p), None) or {}
            won, champ, start = (p.get("stats") or {}).get("result"), p.get("champion_id"), int(datetime.fromisoformat(g["created_at"]).timestamp())
            long = g.get("game_length_second") or 1800
            if g.get("game_type") != "SOLORANKED" or won not in ("WIN", "LOSE") or start + long > until:
                continue
            args = {k: v for k, v in base.items() if k in takes}
            for k, rule in takes.items():
                if re.search("(^|_)id$", k):
                    args[k] = g.get("id")
                elif re.search("creat|time|date", k):
                    args[k] = start * 1000 if (rule or {}).get("type") in ("integer", "number") else g["created_at"]
            mine = lambda d, champ=champ: next((x["tier_info"] for x in walk(d) if x.get("champion_id") == champ and (x.get("tier_info") or {}).get("tier")), None)
            t = self.call(DETAIL, args, 720, mine) or {}               # partida acabada não muda: fica guardado
            if not t and not rows:
                break
            div = t.get("division")
            rows.append([start, long, champ, int(won == "WIN"), t.get("tier"), None if t.get("tier") in ("MASTER", "GRANDMASTER", "CHALLENGER") else DIVISION.get(div, div), t.get("lp")])
        return rows

    def duos(self, role, champ, other):
        """Com quem `champ` joga junto na outra rota: {campeão: (jogos, vitórias)}. O OP.GG só solta os 10 mais comuns."""
        d = self.call("lol_get_champion_synergies", {
            "champion": slug(champ), "my_position": LANE[role], "synergy_position": LANE[other], "lang": "en_US",
            "desired_output_fields": ["data.synergies[].{synergy_champion_id,play,win}"]})
        return {x["synergy_champion_id"]: (x["play"], x["win"]) for x in ((d or {}).get("data") or {}).get("synergies") or []}

    def aram(self, champ):
        """Itens, runas e força no ARAM."""
        block = "{ids[],pick_rate,play,win}"
        d = self.call("lol_get_champion_analysis", {
            "champion": slug(champ), "position": "mid", "game_mode": "aram", "lang": "en_US",
            "desired_output_fields": [*(f"data.{k}.{block}" for k in ("core_items", "boots", "starter_items", "summoner_spells", "skill_masteries")),
                                      *(f"data.{k}[].{block}" for k in ("fourth_items", "fifth_items", "last_items")), "data.skills.{order[],play,win}",
                                      "data.runes.{primary_page_id,primary_rune_ids[],secondary_page_id,secondary_rune_ids[],stat_mod_ids[],play,win,pick_rate}",
                                      "data.summary.average_stats.{play,win_rate,pick_rate,tier,rank}"]})
        return d and d.get("data")
