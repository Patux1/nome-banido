"""Estilo de jogo, recomendação de campeão e de build.

Seu estilo sai das suas partidas (cliente do LoL). Força, builds e confrontos saem do OP.GG.

Ideia central: estilo é a FORMA do seu jogo comparada com quem joga a mesma rota,
não o seu nível. Então comparamos o desenho dos desvios (cosseno), não o tamanho.
"""
import json
import math
from collections import Counter, defaultdict
from itertools import permutations

from .extract import METRICS, ROLES

DIMS = ("agressao", "farm", "dano", "cautela", "luta", "mapa", "visao", "frente", "utilidade")
DIM_NAMES = {
    "agressao": "Agressividade no início", "farm": "Farm", "dano": "Dano", "cautela": "Cautela",
    "luta": "Luta em grupo", "mapa": "Torres e objetivos", "visao": "Visão",
    "frente": "Linha de frente", "utilidade": "Ajuda ao time"}
FORMULA = {
    "agressao": (("early", .55), ("solo", .25), ("earlyd", .20)),
    "farm": (("csm", 1),), "dano": (("dpm", .5), ("dshare", .5)), "cautela": (("dead", -1),),
    "luta": (("kp", 1),), "mapa": (("bldm", .5), ("objm", .5)), "visao": (("vspm", 1),),
    "frente": (("tank", 1),), "utilidade": (("heal", .5), ("cc", .5))}
MODES = {               # pesos: encaixe com seu estilo, força no meta, sua experiência
    "equilibrado": (.40, .30, .30), "elo": (.20, .30, .50),
    "novo": (.60, .40, .0), "meta": (.0, 1., .0), "partida": (.20, .40, .40),
    "todos": (.08, .92, .0)}            # qualquer campeão na seleção: quase só força, e a sua experiência fica fora


# as classes que moram em cada rota. Quem é de outra classe precisa aparecer mais nela para contar como campeão da rota
HOME = {"TOP": ("Fighter", "Tank"), "JUNGLE": ("Fighter", "Tank", "Assassin"), "MIDDLE": ("Mage", "Assassin"), "BOTTOM": ("Marksman",), "UTILITY": ("Support", "Mage")}
SMITE = 11


def shrink(wins, n, k=30, prior=.5):
    """Winrate puxada para a média quando a amostra é pequena. 3 vitórias em 3 não é 100%."""
    return (wins + prior * k) / (n + k)


# Vitória por maestria em 1 milhão de rankeadas no Ouro (itero.gg/articles/mastery-a-statistical-summary)
MASTERY = ((0, .44), (10_000, .44), (12_000, .50), (50_000, .5177))


def hand(points, games, wins):
    """Chance de vitória só pela sua experiência com o campeão. Depois de uns 50 mil pontos, mais maestria quase não muda nada."""
    base = MASTERY[-1][1]
    for (a, pa), (b, pb) in zip(MASTERY, MASTERY[1:]):
        if points <= b:
            base = pa + (pb - pa) * max(0, points - a) / (b - a)
            break
    return shrink(wins, games, 100, base)           # 8 vitórias em 11 é bom sinal, não é prova: vale uns 2 pontos, não 20


def role_baseline(rows):
    """Média e desvio de cada métrica, por rota."""
    acc = {r: {m: [] for m in METRICS} for r in ROLES}
    for r in rows:
        for m in METRICS:
            v = r["data"]["m"].get(m)
            if v is not None:
                acc[r["role"]][m].append(v)
    out = {}
    for role, ms in acc.items():
        out[role] = {}
        for m, vals in ms.items():
            if len(vals) >= 8:
                mu = sum(vals) / len(vals)
                sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals))
                out[role][m] = (mu, sd or 1e-9, len(vals))
    return out


def zscore(base, role, metric, value):
    b = base.get(role, {}).get(metric)
    if not b or value is None:
        return 0.
    return max(-3., min(3., (value - b[0]) / b[1])) if b[1] > 1e-6 else 0.


def dims_of(base, role, m):
    out = []
    for d in DIMS:
        # métrica sem variação (dado que o cliente não informa) sai da conta e as outras cobrem o peso dela
        live = [(k, w) for k, w in FORMULA[d] if base.get(role, {}).get(k, (0, 0))[1] > 1e-6]
        full, have = sum(abs(w) for _, w in FORMULA[d]), sum(abs(w) for _, w in live)
        out.append(sum(w * zscore(base, role, k, m.get(k)) for k, w in live) * full / have if have else 0.)
    return out


def mean_vec(vecs, weights=None):
    weights = weights or [1.] * len(vecs)
    tot = sum(weights) or 1
    return [sum(v[i] * w for v, w in zip(vecs, weights)) / tot for i in range(len(DIMS))]


def center(a):
    m = sum(a) / len(a)
    return [x - m for x in a]


def cosine(a, b):
    a, b = center(a), center(b)          # centraliza: estilo é forma, não nível
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na > 1e-9 and nb > 1e-9 else 0.


# Ponto de partida do estilo de cada classe do jogo, na ordem de DIMS. É palpite de quem escreveu
# o app, e perde força conforme o campeão aparece nas suas partidas.
CLASS_STYLE = {
    "Assassin": (.6, .1, .3, -.3, 0, -.1, -.1, -.4, -.4), "Fighter": (.3, .1, 0, -.2, -.2, .5, -.1, .4, -.3),
    "Mage": (-.1, .1, .4, 0, .1, -.2, 0, -.4, .2), "Marksman": (-.1, .4, .3, .1, 0, .5, -.1, -.4, -.3),
    "Support": (-.1, -.3, -.4, .2, .3, -.3, .3, -.2, .9), "Tank": (0, -.3, -.5, .1, .4, -.1, .1, 1., .5)}


class Homes:
    """De que rota é cada campeão, tudo do mesmo instante: as rotas do OP.GG, as suas partidas e o seu conjunto."""
    def __init__(self, eng):
        (self.odds, self.picks), self.own, self.pool, self.champs = eng.lab.places(), eng.data()["own"], eng.cfg["pool"], eng.st.champs

    def share(self, champ, role):
        """Que parte dos jogos dele é nesta rota."""
        return self.odds.get(champ, {}).get(role, .2 if champ not in self.odds else 0.)

    def mine(self, champ, role):
        """Quantas vezes você jogou com ele nesta rota, e quantas venceu."""
        return self.own.get(champ, {}).get(role, (0, 0))

    def yours(self, champ, role):
        """Está no seu conjunto desta rota, ou você já jogou com ele nela pelo menos três vezes?"""
        return champ in self.pool.get(role, []) or self.mine(champ, role)[0] >= 3

    def belongs(self, champ, role):
        """Esse campeão é mesmo da rota?

        O OP.GG lista em cada rota todo mundo que passa de meio por cento das partidas dela, e aí cabe quem só vai às vezes: Swain de atirador, Darius na selva. Por mais que
        vençam, eles não respondem a quem quer um campeão da rota. Aqui, da rota é quem faz nela uma boa parte dos próprios jogos ou é comum de verdade nela. Quem você já joga
        ali e quem você pôs no seu conjunto entra sempre."""
        tag = (self.champs.get(champ, {}).get("tags") or [""])[0]
        return self.yours(champ, role) or self.share(champ, role) >= (.25 if tag in HOME[role] else .35) or self.picks.get(champ, {}).get(role, 0) >= .03

    def guest(self, champ, role):
        """Quantos pontos da nota ele perde por ser de outra rota na maioria dos jogos: Warwick, que é da selva, não abre a lista do topo. Quem é comum aqui ou já é seu não perde nada."""
        return 0. if self.yours(champ, role) or self.picks.get(champ, {}).get(role, 0) >= .03 else 45 * max(0., .5 - self.share(champ, role))

    def here(self, champ, role, pts):
        """Quanto da sua maestria vale nesta rota. Ela soma todas: vale a fração dos seus jogos com ele que foi aqui e, sem jogo seu guardado, a fração de todo mundo."""
        return pts * (self.mine(champ, role)[0] + 5 * self.share(champ, role)) / (sum(n for n, _ in self.own.get(champ, {}).values()) + 5)


class Engine:
    def __init__(self, db, static, cfg, opgg):
        self.db, self.st, self.cfg, self.gg = db, static, cfg, opgg
        self._key = self._cache = None
        from .lab import Lab
        self.lab = Lab(self)

    # --- carga -----------------------------------------------------------
    def data(self):
        k = tuple(self.db.one("SELECT COUNT(*), MAX(ts), MAX(rowid) FROM parts WHERE source='mine'")) + (self.db.get("rows_version"), self.db.get("owner"))
        if k != self._key:
            self._cache, self._key = self._build(), k
        return self._cache

    def _build(self):
        rows = []
        for r in self.db.all("SELECT match_id,pid,patch,ts,champ,role,win,opp,me,data FROM parts WHERE source='mine'"):
            d = dict(r)
            d["data"] = json.loads(d["data"])
            rows.append(d)
        base, by_champ, own = role_baseline(rows), defaultdict(list), {}
        for r in rows:
            r["z"] = dims_of(base, r["role"], r["data"]["m"])
            by_champ[r["champ"]].append(r)
            if r["me"]:
                x = own.setdefault(r["champ"], {}).setdefault(r["role"], [0, 0])
                x[0] += 1
                x[1] += r["win"]
        return {"base": base, "by_champ": by_champ, "rows": rows, "own": own, "me": sorted((r for r in rows if r["me"]), key=lambda r: -r["ts"])}

    # --- estilo ----------------------------------------------------------
    def main_role(self):
        c = Counter(r["role"] for r in self.data()["me"])
        return c.most_common(1)[0][0] if c else "MIDDLE"

    def my_vector(self, role=None):
        """Seu estilo na rota (ou no geral, se jogou menos de 5 nela), com peso maior no recente."""
        me = self.data()["me"]
        rs = [r for r in me if r["role"] == role] if role else me
        used = role if role and len(rs) >= 5 else None
        rs = rs if used else me
        vec = mean_vec([r["z"] for r in rs], [.5 ** (i / 20) for i in range(len(rs))]) if rs else [0.] * len(DIMS)
        prefs, observed = self.cfg["prefs"], list(vec)
        if any(prefs.values()):
            vec = [.65 * v + .35 * prefs.get(d, 0) for v, d in zip(vec, DIMS)]
        return {"vec": vec, "observed": observed, "games": len(rs), "role": used}

    def class_style(self, champ):
        tags = [t for t in self.st.champs.get(champ, {}).get("tags", []) if t in CLASS_STYLE]
        return mean_vec([CLASS_STYLE[t] for t in tags], [2, 1, 1][:len(tags)]) if tags else [0.] * len(DIMS)

    def champ_style(self, champ, middle):
        """Classe do campeão (relativa à rota) misturada com como jogam dele nas suas partidas."""
        prior = [a - b for a, b in zip(self.class_style(champ), middle)]
        seen = [r["z"] for r in self.data()["by_champ"].get(champ, []) if not r["me"]]
        n, k = len(seen), 6
        real = mean_vec(seen) if seen else prior
        return [(k * p + n * x) / (k + n) for p, x in zip(prior, real)], n

    # --- campeões --------------------------------------------------------
    def popular_foe(self, role, champ):
        """O adversário mais comum na rota, sempre de Esmeralda para cima: é de lá que vêm os guias de confronto, então o mesmo guia serve para qualquer filtro."""
        return max((c for c in self.gg.base()[role] if c["champ"] != champ), key=lambda c: c["play"], default=None)

    @property
    def homes(self):
        """Uma foto de agora, para quem vai perguntar de muitos campeões."""
        return Homes(self)

    belongs = lambda self, champ, role: self.homes.belongs(champ, role)
    guest = lambda self, champ, role: self.homes.guest(champ, role)
    here = lambda self, champ, role, pts: self.homes.here(champ, role, pts)

    def recommend(self, role, enemy=None, mode="equilibrado"):
        """Os campeões da rota, do melhor para o pior. Quem só aparece nela de vez em quando fica de fora."""
        d, me, home = self.data(), self.my_vector(role), self.homes
        lane = self.gg.lanes()[role]
        wf, ws, we = MODES.get(mode, MODES["equilibrado"])
        if mode == "partida":                    # no draft os pesos são seus
            w = self.cfg["weights"]
            wf, ws, we = (w[k] / (sum(w.values()) or 1) for k in ("estilo", "forca", "mao"))
        mast = {int(k): v for k, v in (self.db.get("mastery") or {}).items()}
        duel = {}
        foe = next((c for c in lane if c["champ"] == enemy), None)
        if foe:                                  # a lista de confrontos do inimigo, vista do outro lado
            g = self.gg.matchup(role, foe["name"], self.popular_foe(role, enemy)["name"])
            duel = {c["champion_id"]: (c["play"], c["play"] - c["win"]) for c in (g or {}).get("counters") or []}
        picks = sum(c["pick"] for c in lane) or 1
        styles = [self.class_style(c["champ"]) for c in lane]
        middle = mean_vec(styles, [c["pick"] / picks for c in lane]) if styles else [0.] * len(DIMS)
        knows_me = me["games"] or any(self.cfg["prefs"].values())
        out = []
        for c in lane:
            champ = c["champ"]
            if champ == enemy or not home.belongs(champ, role):
                continue
            own = d["own"].get(champ, {})
            pts, (og, ow) = mast.get(champ, 0), own.get(role, (0, 0))
            here, most = home.here(champ, role, pts), max(own, key=lambda r: own[r][0], default=None)
            if mode == "novo" and (pts > 25_000 or og >= 5):
                continue
            style, seen = self.champ_style(champ, middle)
            wr = shrink(c["win"], c["play"], 1000)
            vs = None
            if enemy:
                n, w = duel.get(champ, (0, 0))
                vs = {"n": n, "wr": self.lab.versus(role, champ, enemy, n, w, self.lab.wr0(role, champ))}
            fit = 50 + 50 * cosine(me["vec"], style) if knows_me else 50.
            # confronto varia bem mais que a média geral, então a régua dele é mais larga. No draft vale sempre a larga,
            # do mesmo tamanho da régua da sua mão: assim a nota e a chance da partida contam a mesma história
            wide = vs or mode in ("partida", "todos")
            strength = max(0., min(100., ((vs or {"wr": wr})["wr"] - .43) / .14 * 100 if wide else (wr - .465) / .07 * 100))
            exp = max(0., min(100., (hand(here, og, ow) - .44) / .14 * 100))
            cut = home.guest(champ, role)
            pull = sorted(((a * b, i, b) for i, (a, b) in enumerate(zip(center(me["vec"]), center(style)))), reverse=True)
            out.append({
                "champ": champ, "n": c["play"], "wr": wr, "pick": c["pick"], "tier": c["tier"], "rank": c["rank"], "prev": c["prev"],
                "vs": vs, "fit": fit, "strength": strength, "exp": exp, "mastery": pts, "own": [og, ow], "seen": seen,
                "share": round(home.share(champ, role), 4), "guest": round(cut, 1), "here": round(here), "away": most if not og and most and own[most][0] >= 3 else None,      # você joga com ele, mas em outra rota
                "score": max(0., wf * fit + ws * strength + we * exp - cut),
                # [dimensão, 1 se o campeão pede muito disso, -1 se pede pouco]
                "good": [[DIMS[i], 1 if b > 0 else -1] for p, i, b in pull[:2] if p > .02] if knows_me else [],
                "bad": [[DIMS[i], 1 if b > 0 else -1] for p, i, b in pull[-1:] if p < -.03] if knows_me else []})
        out.sort(key=lambda r: (-r["score"], r["rank"]))
        return {"role": role, "enemy": enemy, "mode": mode, "me": me, "list": out, "total": len(lane), "foe_ok": bool(foe) or not enemy}

    # --- na seleção de campeões ------------------------------------------
    def role_odds(self, champ):
        """Em que rota esse campeão costuma ir, pelos jogos do OP.GG."""
        return self.lab.places()[0].get(champ) or {r: .2 for r in ROLES}

    def spots(self, champ):
        """As rotas de um campeão, da mais comum para a mais rara: quanto ele aparece em cada uma e quanto você já jogou com ele ali."""
        home, rows = self.homes, []
        for r in ROLES:
            wr, n = self.lab.wr(r, champ)
            rows.append({"role": r, "n": n, "share": round(home.share(champ, r), 4) if n else 0, "wr": round(wr, 4), "fits": home.belongs(champ, r), "mine": list(home.mine(champ, r))})
        return sorted(rows, key=lambda x: -x["n"])

    def spot(self, champ=None, spells=()):
        """A sua rota quando nem o cliente nem o jogo dizem. Com Golpear, é a selva. Senão, a rota em que você joga com esse campeão e, se você quase não joga com ele, a mais
        comum dele. Sem campeão, a que você mais joga."""
        if SMITE in spells:
            return "JUNGLE"
        own, odds = self.data()["own"].get(champ, {}), self.role_odds(champ) if champ else {}
        most = max(own, key=lambda r: own[r][0], default=None)
        if most and own[most][0] >= 3:
            return most
        return max(odds, key=odds.get) if odds and len(set(odds.values())) > 1 else self.main_role()

    def guess_lanes(self, champs, roles=ROLES, sure=.15):
        """O cliente não diz a rota do inimigo: acha a divisão mais provável. {rota: campeão}, sem quem ficou num lugar improvável."""
        odds = {c: self.role_odds(c) for c in champs}
        best = max(permutations(roles, len(champs)), key=lambda rs: sum(math.log(odds[c][r] + .005) for c, r in zip(champs, rs)), default=())
        return {r: c for c, r in zip(champs, best) if odds[c][r] >= sure}

    def doubts(self, champs, roles, best):
        """O quanto a divisão de `guess_lanes` é certa: {rota: [(campeão, chance)]}, do mais provável para o menos, somando todas as divisões possíveis.
        Ekko e Sylas no mesmo time, por exemplo: os dois vão ao meio e à selva, e a dedução é quase cara ou coroa."""
        odds, total = {c: self.role_odds(c) for c in champs}, defaultdict(float)
        for rs in permutations(roles, len(champs)):
            weight = math.prod(odds[c][r] + .005 for c, r in zip(champs, rs))
            for c, r in zip(champs, rs):
                total[r, c] += weight
        out = {}
        for r, first in best.items():
            whole = sum(total[r, c] for c in champs) or 1
            rest = sorted(((c, total[r, c] / whole) for c in champs if c != first), key=lambda x: -x[1])
            out[r] = [(first, total[r, first] / whole), *rest]
        return out

    def farm_curve(self, reports):
        """A régua do painel de farm: seu normal ou o dos seus rivais, o que for mais exigente.
        Devolve (de quem é, farm médio em cada minuto)."""
        mine, foes = defaultdict(list), defaultdict(list)
        for r in reports:
            for s in r["series"]:
                m = round(s["t"] / 60)
                mine[m].append(s["cs"])
                foes[m].append(s["ocs"])
        avg = lambda acc: [sum(acc[m]) / len(acc[m]) for m in range(max(acc, default=-1) + 1) if len(acc.get(m, ())) >= 3]
        a, b = avg(mine), avg(foes)
        return ("seu ritmo normal", a) if sum(a[8:21]) >= sum(b[8:21]) else ("seus rivais", b)

    # --- build -----------------------------------------------------------
    def tankiness(self, items):
        """Fração dos itens que dá vida ou resistência."""
        real = [i for i in items if i in self.st.items]
        return sum(any(self.st.has_tag(i, t) for t in ("Health", "Armor", "SpellBlock")) for i in real) / len(real) if real else 0

    def card(self, champ, role, enemy=None):
        """A ficha do campeão na rota: força, confrontos e o que comprar conforme a partida. As builds ficam em builds.py."""
        lane = self.gg.lanes()[role]
        me = next((c for c in lane if c["champ"] == champ), None)
        if not me:
            return {"champ": champ, "role": role, "n": 0}
        wr = shrink(me["win"], me["play"], 1000)
        foe = next((c for c in lane if c["champ"] == enemy), None) or self.popular_foe(role, champ)
        g = (self.gg.matchup(role, me["name"], foe["name"]) if foe else None) or {}
        counters = [{"champ": c["champion_id"], "n": c["play"], "wr": self.lab.versus(role, champ, c["champion_id"], c["play"], c["win"], self.lab.wr0(role, champ))}
                    for c in g.get("counters") or [] if c["play"] >= 100 and c["champion_id"] in self.st.champs]
        counters.sort(key=lambda c: -c["wr"])
        edge = {c["name"]: c["champ"] for c in lane}
        return {
            "champ": champ, "role": role, "n": me["play"], "wr": wr, "tier": me["tier"], "rank": me["rank"], "prev": me["prev"],
            "foe": foe["champ"] if foe else None, "enemy": enemy if foe and foe["champ"] == enemy else None,
            "good": [c for c in counters if c["wr"] >= wr][:5], "bad": [c for c in reversed(counters) if c["wr"] < wr][:5],
            "vs": next((c for c in counters if c["champ"] == enemy), None),
            "edge": edge.get(g.get("lane_advantage_champion")) if enemy else None, "tip": g.get("opponent_champion_tip") if enemy else None,
            "answers": self.lab.answers(champ, role, g or None)}

    @staticmethod
    def skill_order(o, g):
        """As primeiras subidas de habilidade, da ordem com mais jogos."""
        some = lambda k: [k["skills"]] if isinstance(k.get("skills"), dict) else k.get("skills") or []
        best = max((x for k in (o, g) for x in some(k) if x.get("order")), key=lambda x: x.get("play") or 0, default=None)
        return best["order"] if best else []
