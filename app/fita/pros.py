"""Builds de quem vive disso: pros em partida oficial e quem mais joga do campeão na solo/duo.

Pros: Leaguepedia (lol.fandom.com), texto sob CC BY-SA 3.0. A própria janela do app faz a consulta, pela porta que o
site abre para páginas, e entrega as linhas aqui. É uma por campeão, guardada por três dias, e se o site pedir para
esperar, a gente espera. Mains: ranking e histórico público do OP.GG.
"""
import html
import json
import re
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .builds import top
from .static import SHARDS, plain

WIKI = "https://lol.fandom.com/api.php"
KEEP, WAIT = 72 * 3600, 1800
LANES = {"TOP": "Top", "JUNGLE": "Jungle", "MIDDLE": "Mid", "BOTTOM": "Bot", "UTILITY": "Support"}
FIELDS = {"SP.Link": "Link", "SP.Team": "Team", "SP.TeamVs": "Versus", "SP.Side": "Side", "SP.PlayerWin": "Win", "SP.DateTime_UTC": "Date", "SP.Items": "Items", "SP.Runes": "Runes",
          "SP.Kills": "Kills", "SP.Deaths": "Deaths", "SP.Assists": "Assists", "SP.SummonerSpells": "Spells", "SG.Patch": "Patch", "SG.Team1Picks": "Blue", "SG.Team2Picks": "Red",
          "T.League": "League", "P.Name": "Name", "P.NativeName": "Native", "P.Residency": "Residency", "P.SoloqueueIds": "Accounts"}        # apelido de coluna não pode ser palavra do SQL: "From" derruba a consulta
# nome comprido da liga -> (como chamar, peso na ordem, em dias)
LEAGUES = {"World Championship": ("Mundial", 60), "Mid-Season Invitational": ("MSI", 50), "LoL Champions Korea": ("LCK", 45), "Tencent LoL Pro League": ("LPL", 45), "LoL EMEA Championship": ("LEC", 30),
           "First Stand": ("First Stand", 30), "Esports World Cup": ("Esports World Cup", 40), "Esports Nations Cup": ("Copa das Nações", 30), "Circuit Brazilian League of Legends": ("CBLOL", 30),
           "League of Legends Championship Series": ("LCS", 20), "League of Legends Championship Pacific": ("LCP", 20)}
SPELLS = {"cleanse": 1, "exhaust": 3, "flash": 4, "ghost": 6, "heal": 7, "smite": 11, "teleport": 12, "clarity": 13, "ignite": 14, "barrier": 21, "snowball": 32, "mark": 32}
REGIONS = {"BR": "Brasil", "KR": "Coreia", "EUW": "Europa"}
# em que servidor procurar a conta de um pro, pela liga em que ele joga e pela região de onde ele é. O da China não aparece no OP.GG, mas muita gente de lá joga na Coreia
HOME = {"LCK": "KR", "LPL": "KR", "LEC": "EUW", "CBLOL": "BR", "LCS": "NA", "LCP": "TW",
        "Korea": "KR", "China": "KR", "EMEA": "EUW", "Brazil": "BR", "North America": "NA", "Asia Pacific": "TW"}
SERVERS = ("BR", "KR", "EUW", "EUNE", "NA", "TW", "VN", "JP", "LAN", "LAS", "OCE", "TR", "RU")      # os que o OP.GG acompanha: a China não está entre eles
RANKS = ("DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER")
ORDER = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", *RANKS)


def words(name):
    """As palavras de um nome, sem acento nem maiúscula: "Iván Martín Díaz" -> {ivan, martin, diaz}."""
    flat = unicodedata.normalize("NFKD", name.lower().replace("đ", "d"))
    return set(re.findall(r"[^\W\d_]+", "".join(c for c in flat if not unicodedata.combining(c))))


def wiki_accounts(text):
    """As contas que a Leaguepedia lista: "'''KR:''' Nome#KR1<br>'''EUW:''' Outro#EUW" -> {"KR": [["Nome", "KR1"]], "EUW": [["Outro", "EUW"]]}.
    Só entra conta com etiqueta: sem ela, o nome pode ser de qualquer um."""
    out, region = {}, None
    for part in re.split(r"<br\s*/?>|[,;\n]", text):
        m = re.match(r"\s*'+\s*([A-Z]{2,4})\s*:?\s*'+\s*:?", part)
        if m:
            region, part = m.group(1), part[m.end():]
        name, _, tag = (x.strip() for x in part.rpartition("#"))
        if region in SERVERS and name and re.fullmatch(r"[\w ]{2,6}", tag):
            out.setdefault(region, []).append([name, tag])
    return out


def same_person(p, a):
    """A ficha que o OP.GG achou é a dele? O apelido tem que bater, e o nome de batismo também. Sem nome para comparar, vale o time."""
    if not plain(a["nick"]) or plain(a["nick"]) != plain(p["nick"]):
        return False
    mine, theirs = words(p["name"]) | words(p["native"]), words(a["real"])
    if mine and theirs and len(mine & theirs) >= min(2, len(mine), len(theirs)):
        return True
    return same_team(a["team"], p["team"])


def same_team(a, b):
    """O mesmo time com nomes diferentes: "T1" e "T1 Esports", "Hanwha Life Esports" e "HLE"."""
    if not a or not b:
        return False
    short = lambda t: "".join(w[0] for w in re.findall(r"[a-z0-9]+", t.lower()))
    x, y = plain(a), plain(b)
    return x in y or y in x or short(a) == y or short(b) == x


class Pros:
    source = None                                      # no modo demo, quem responde no lugar da Leaguepedia

    def __init__(self, svc):
        self.svc = svc

    st = property(lambda self: self.svc.st)
    gg = property(lambda self: self.svc.engine.gg)

    # --- comum -------------------------------------------------------------------
    def places(self, champ, role):
        """Em que altura da partida cada item costuma sair nesse campeão, para pôr um inventário em ordem."""
        d = self.svc.builds.data(champ, role)
        acc = {}
        for n, row in (d["sum"].slots if d else {}).items():
            for i, (k, _) in row.items():
                a = acc.setdefault(i, [0, 0])
                a[0] += n * k
                a[1] += k
        return {i: a / b for i, (a, b) in acc.items() if b}

    def base(self, champ, role):
        d = self.svc.builds.data(champ, role)
        return self.svc.builds.bits(d) if d else {"start": [], "boots": None, "spells": [], "skills": [], "order": []}

    # --- pros ------------------------------------------------------------------------
    def query(self, champ, role, wide=False):
        """Endereço da consulta: partidas oficiais recentes. `wide` abre para liga menor e para o ano todo."""
        name = self.svc.aram.name(champ)
        if not name:
            return None
        since = (datetime.now(timezone.utc) - timedelta(days=365 if wide else 150)).strftime("%Y-%m-%d")
        level = 'T.TournamentLevel IN ("Primary","Secondary")' if wide else 'T.TournamentLevel="Primary"'
        return WIKI + "?" + urlencode({
            "action": "cargoquery", "format": "json", "origin": "*", "tables": "ScoreboardPlayers=SP,ScoreboardGames=SG,Tournaments=T,PlayerRedirects=PR,Players=P",
            "join_on": "SP.GameId=SG.GameId,SG.OverviewPage=T.OverviewPage,SP.Link=PR.AllName,PR.OverviewPage=P.OverviewPage", "fields": ",".join(f"{k}={v}" for k, v in FIELDS.items()),
            "where": f'SP.Champion="{name}" AND SP.Role="{LANES[role]}" AND {level} AND SP.DateTime_UTC > "{since}"', "order_by": "SP.DateTime_UTC DESC", "limit": 40})

    def key(self, champ, role):
        return f"pros2:{champ}:{role}"                 # o 2 é de quando as linhas passaram a trazer o nome e as contas do jogador

    def pros(self, champ, role):
        """O que já está guardado, ou os endereços para a janela consultar."""
        if self.source:
            return {"list": self.read(champ, role, self.source(champ, role)), "ask": None}
        row, now = self.svc.db.one("SELECT ts,v FROM cache WHERE k=?", self.key(champ, role)), time.time()
        have = json.loads(row["v"]) if row else None
        if have is not None and now - row["ts"] < KEEP:
            return {"list": self.read(champ, role, have), "ask": None}
        wait = (self.svc.db.get("wiki_wait") or 0) - now
        if wait > 0:
            return {"list": self.read(champ, role, have or []), "ask": None, "wait": round(wait / 60) or 1}
        return {"list": self.read(champ, role, have or []), "ask": [q for q in (self.query(champ, role), self.query(champ, role, True)) if q]}

    def slow_down(self):
        self.svc.db.set("wiki_wait", int(time.time()) + WAIT)

    def take(self, champ, role, rows):
        """Guarda as linhas que a janela trouxe, só com os campos que a gente usa."""
        clean = [{k: html.unescape(str(r.get(k) or ""))[:700].replace("\xa0", " ") for k in FIELDS.values()} for r in rows[:60] if isinstance(r, dict)]
        self.svc.db.run("INSERT OR REPLACE INTO cache VALUES(?,?,?)", self.key(champ, role), int(time.time()), json.dumps(clean))
        return {"list": self.read(champ, role, clean), "ask": None}

    def read(self, champ, role, rows):
        """Linhas da Leaguepedia -> opções de build. Uma por jogador, a mais recente com itens de verdade."""
        ids = {plain(n): c for n, c in self.gg.champions().items()}
        seen, games, played = {}, {}, {}
        place, base = self.places(champ, role), self.base(champ, role)
        for r in rows:
            who = r["Link"]
            played.setdefault(who, []).append(LEAGUES.get(r["League"], (r["League"], 0))[0])
            g = games.setdefault(who, [0, 0])
            g[0] += 1
            g[1] += r["Win"] == "Yes"
            if who in seen or "showmatch" in r["League"].lower():
                continue
            items = [self.st.shop(i) for i in (self.st.en_items.get(plain(x)) for x in r["Items"].split(";") if x.strip()) if i]
            core = sorted(dict.fromkeys(i for i in items if i in self.st.legendary), key=lambda i: place.get(i, 9))
            names = [x.strip() for x in r["Runes"].split(",") if x.strip()]
            runes = [self.st.en_runes.get(plain(x)) for x in names[:6]]
            page = [[self.st.runes[runes[0]]["tree"], *runes[:4]], [self.st.runes[runes[4]]["tree"], *runes[4:]]] if len(runes) == 6 and None not in runes else None
            if len(core) < 2 or not page or not self.st.page_ok(page):
                continue
            shards = [SHARDS.get(x.lower()) for x in names[6:9]]
            picks = [ids.get(plain(x)) for x in (r["Red"] if r["Side"] == "1" else r["Blue"]).split(",")]
            league, weight = LEAGUES.get(r["League"], (r["League"], 0))
            spells = [SPELLS.get(plain(x)) for x in r["Spells"].split(",")]
            boots = next((i for i in items if i in self.st.boots), None)
            num = lambda k: int(r[k]) if r[k].isdigit() else 0
            seen[who] = dict(base, id=f"pro:{who}:{r['Date'][:16]}", group="pros", title=re.sub(r"\s*\(.*\)$", "", who), sub=", ".join(x for x in (r["Team"], league) if x), tags=[],
                             page=page, shards=shards if len(shards) == 3 and None not in shards else [5008, 5008, 5001], runes=None, items=core[:3], path=None, later=[], full=core[:6],
                             **({"boots": boots} if boots else {}), **({"spells": spells} if len(spells) == 2 and None not in spells else {}),
                             who={"foe": picks[list(LANES).index(role)] if len(picks) == 5 else None, "versus": r["Versus"], "win": r["Win"] == "Yes", "kda": [num("Kills"), num("Deaths"), num("Assists")],
                                  "at": r["Date"][:10], "patch": r["Patch"], "team": r["Team"]}, _w=weight)
        day = lambda s: (datetime.now() - datetime.strptime(s, "%Y-%m-%d")).days if re.fullmatch(r"\d{4}-\d\d-\d\d", s) else 999
        out = sorted(seen.values(), key=lambda o: day(o["who"]["at"]) - o["_w"])[:8]
        for o in out:
            o.pop("_w")
            who = o["id"][4:].rsplit(":", 2)[0]
            r = next(r for r in rows if r["Link"] == who)
            servers = dict.fromkeys(x for x in (next((HOME[x] for x in played[who] if x in HOME), None), HOME.get(r["Residency"])) if x) or {"KR": None}
            o["who"].update(games=games[who], ident={"nick": o["title"], "name": r["Name"], "native": r["Native"], "team": o["who"]["team"], "accounts": wiki_accounts(r["Accounts"]),
                                                     "servers": [*servers, *(["KR"] if "TW" in servers and "KR" not in servers else [])]})
        return out

    def ranks(self, champ, role, secs=4):
        """O elo de cada pro da lista na solo/duo: {"ranks": {id da opção: {tier, div, lp, region}}, "more": ainda falta gente?}.
        São alguns pedidos por jogador, então vem em levas: quem já foi procurado sai do cache na próxima."""
        rows = self.pros(champ, role)["list"]
        out, end = {}, time.time() + secs
        for o in rows:
            if time.time() > end:
                return {"ranks": out, "more": True}
            try:
                r = self.rank_of(o["who"]["ident"])
            except RuntimeError:                       # sem internet ou ele mandou ir mais devagar: fica sem ícone desta vez
                break
            if r:
                out[o["id"]] = r
        return {"ranks": out, "more": False}

    def rank_of(self, p):
        """O elo de um pro: {tier, div, lp, region}, ou None. Começa pelo servidor em que ele joga e para no primeiro Mestre ou mais. Abaixo disso a conta costuma
        estar parada, então olha as outras que ele tem e fica com a melhor.

        A conta vem do OP.GG e, se ele não conhece a pessoa, da Leaguepedia. Elo de outra pessoa é pior que nenhum: procurar "Faker" na Coreia, por exemplo,
        devolve alguém que usa esse nome na fila."""
        best, level = None, lambda r: (ORDER.index(r["tier"]) if r["tier"] in ORDER else -1, r["lp"])
        for region in dict.fromkeys((*p["servers"], *p["accounts"])):
            home, listed = region in p["servers"], p["accounts"].get(region, [])
            found = next((a for key in (p["nick"], p["native"] or p["name"]) if key and home for a in [self.gg.pro(key, region)] if a and same_person(p, a)), None)
            for name, tag in ([[found["name"], found["tag"]]] if found else []) + listed[:2 if home else 1]:
                r = self.gg.rank(name, tag, region)
                if r and (not best or level(r) > level(best)):
                    best = r
                if best and best["tier"] in RANKS[1:]:
                    return best
        return best

    # --- quem vive do campeão na solo/duo ------------------------------------------------
    def mains(self, champ, role, each=2):
        """Até dois por servidor, os de elo mais alto que jogaram com ele nas últimas vinte. Usa cache; da primeira vez leva uns segundos."""
        name, out = self.svc.aram.name(champ), []
        if not name:
            return out
        d = self.svc.builds.data(champ, role)
        for region in REGIONS:
            best = sorted((x for x in self.gg.leaders(name, region) if x["tier"] in RANKS and x["play"] >= 40), key=lambda x: (-RANKS.index(x["tier"]), -x["lp"]))
            got = 0
            for x in best[:5]:
                if got == each:
                    break
                games = [g for g in self.gg.recent(region, x["name"], x["tag"]) if g["champ"] == champ and g["role"] == role]
                o = self.main(champ, role, x, games, d) if len(games) >= 3 else None
                if o:
                    got += 1
                    out.append(o)
        return sorted(out, key=lambda o: (-RANKS.index(o["who"]["tier"]), -o["who"]["lp"]))

    def main(self, champ, role, x, games, d):
        """O jeito de ele montar: o que mais aparece no inventário final vem primeiro, porque é o que sai antes."""
        count, boots, runes, spells = Counter(), Counter(), Counter(), Counter()
        for g in games:
            ids = {self.st.shop(i) for i in g["items"]} - {None}
            count.update(ids & self.st.legendary)
            boots.update(i for i in ids if i in self.st.boots)
            if None not in g["rune"]:
                runes[tuple(g["rune"])] += 1
            if len(g["spells"]) == 2:
                spells[tuple(g["spells"])] += 1
        place = self.places(champ, role)
        core = [i for i, n in sorted(count.items(), key=lambda t: (-t[1], place.get(t[0], 9))) if n >= max(2, len(games) * .15)]
        path = []
        for i in core:
            if not self.st.clash(i, path):
                path.append(i)
        if len(path) < 2 or not runes:
            return None
        tree, key, second = runes.most_common(1)[0][0]
        page, exact = self.guess(d, tree, key, second)
        if not page:
            return None
        s = d["sum"]
        wins = sum(g["win"] for g in games)
        base = self.base(champ, role)
        return dict(base, id=f"mono:{x['region']}:{x['name']}#{x['tag']}", group="mains", title=x["name"], sub=REGIONS[x["region"]], tags=[], page=[list(p) for p in s.best_shape(page)],
                    shards=list(s.shards[page].most_common(1)[0][0]) if s.shards.get(page) else [5008, 5008, 5001], runes=None, items=path[:3], path=None, later=[], full=path[:6],
                    **({"boots": top({k: [n] for k, n in boots.items()})} if boots else {}), **({"spells": list(spells.most_common(1)[0][0])} if spells else {}),
                    note="O OP.GG só mostra a runa principal e a segunda árvore dele. O resto da página é o mais usado com essa combinação." if exact
                    else "O OP.GG só mostra a runa principal dele. O resto da página é o mais usado com ela.",
                    who={"tier": x["tier"], "div": x["div"], "lp": x["lp"], "n": len(games), "w": wins, "total": x["play"], "region": x["region"],
                         "kda": [round(sum(g["kda"][k] for g in games) / len(games), 1) for k in range(3)]})

    @staticmethod
    def guess(d, tree, key, second):
        """A página mais jogada com a mesma runa principal e, se der, a mesma segunda árvore."""
        rows = d["sum"].runes if d else {}
        same = [k for k in rows if k[0] == tree and k[1][0] == key]
        exact = [k for k in same if k[2] == second]
        pool = exact or same
        return (max(pool, key=lambda k: rows[k][0]) if pool else None), bool(exact)

    def find(self, champ, role, id):
        rows = self.pros(champ, role)["list"] if id.startswith("pro:") else self.mains(champ, role)
        return next((o for o in rows if o["id"] == id), None)
