"""Os números dos painéis em jogo.

Tudo sai do que você já vê: placar do Tab, sua própria barra de habilidades e os avisos que o jogo
dá para todo mundo ("fulano matou o Barão"). Nada de cooldown ou ultimate do inimigo, posição
escondida nem ordem do tipo "vai para tal rota": é o que a Riot proíbe em painel.
"""
import re
import time

from . import kits, modes
from .extract import ROLES
from .kits import FREE_R
from .rest import feeding

DEFAULT_GOAL = {"TOP": 6.5, "JUNGLE": 5.5, "MIDDLE": 7., "BOTTOM": 7.}
# Temporada 2026, em segundos: primeira aparição, quanto demora para voltar e quando some (0 = não volta, não some)
OBJ = {"dragao": ("Dragão", 300, 300, 0), "larvas": ("Vastilarvas", 480, 0, 885), "arauto": ("Arauto", 900, 0, 1185), "barao": ("Barão", 1200, 360, 0)}
# por modo (modes.py). No Jogo Dinâmico, a Riot só diz a hora do Barão e a do Ancião, então o dragão comum fica de fora. Na ponte do ARAM só o inibidor volta
CLOCKS = {"rift": OBJ, "dinamico": {"barao": ("Barão", 720, 360, 0), "anciao": ("Dragão Ancião", 900, 360, 0)}, "ponte": {}}
ELDER, INHIB, NEXUS = 360, 300, 180
START = 500                                                # o ouro com que todo mundo começa no Rift
BUFF = {"barao": ("Barão", 180), "anciao": ("Dragão Ancião", 150)}


def plain_spots(players, me, key, hint=None):
    """A rota que o jogo diz, sem dedução nem troca na mão."""
    out = {id(p): p["position"] for p in players if p.get("position") in ROLES}
    if hint and id(me) not in out:
        out[id(me)] = hint
    return out


# o que dizer para quem está 1/todos, um de cada vez
CALM = (("Respire.", "Já foi. A próxima vida começa do zero: sem revanche e sem pressa."),
        ("Solte o mouse um segundo.", "Beba água, relaxe os ombros e silencie o chat se ele estiver pesando."),
        ("Cabeça no lugar.", "Ninguém vira partida tiltado. Escolha uma coisa só para fazer bem agora."),
        ("Ainda dá para ajudar.", "Nem toda partida é para você carregar. Faça o simples e fique junto do time."))


class Hud:
    def __init__(self, st, cfg, curve, spots=plain_spots):
        self.st, self.cfg, self.curve = st, cfg, curve     # curve(rota) -> (de quem é, farm médio por minuto)
        self.mix = None                                    # quem estima o tipo de dano de um time (teams.py)
        self.pace = None                                   # quem compara o seu ritmo com a média do elo (pace.py)
        self.spots = spots                                 # quem está em qual rota
        self.hint = None                                   # rota da seleção, se o jogo não disser
        self.build = None                                  # build que está valendo, para dizer o próximo passo
        self.spare = []                                    # respostas prontas desta partida, feitas pela composição antes de ela andar
        self.reset()

    def reset(self):
        self.data, self.at, self.step, self.role = None, 0, None, None
        self.seen, self.bag = {}, []                       # o que cada inimigo tem agora e o que está na sua mochila, para refazer a build no meio da partida
        self._curve, self.holders = {}, {}
        self.sore = None                                   # (mortes, qual conselho) do último aviso de tilt desta partida
        self.purse = None                                  # (preço da mochila, ouro na mão, tudo que já entrou) na última leitura

    # --- ouro -------------------------------------------------------------------
    def price(self, it):
        item = self.st.items.get(it.get("itemID"))
        if item is None:
            return it.get("price", 0) * it.get("count", 1)
        if {"Consumable", "Trinket"} & set(item.get("tags", [])):
            return 0
        return item.get("gold", {}).get("total", 0) * max(1, it.get("count", 1))

    def earned(self, items, gold):
        """Quanto ouro já entrou na partida, sem contar o do começo. O jogo só diz quanto você tem na mão, então o app soma cada vez que ele sobe. Na compra, o que entrou é a diferença entre
        o que saiu da mão e o que apareceu na mochila. Conferido com sete partidas de verdade, minuto a minuto: o erro ficou em até 7%, quase sempre para menos."""
        bag = sum((self.st.items.get(it.get("itemID"), {}).get("gold", {}).get("total") or 0) * max(1, it.get("count", 1)) for it in items)
        if self.purse is None:
            tot = max(0, bag + gold - START)               # abriu com a partida andando: vale o que está à vista
        else:
            b, g, tot = self.purse
            up = gold - g
            if up < 0:
                tot += max(0, min(400, up + bag - b))
            elif not (bag < b and up >= .4 * (b - bag)):   # vendeu um item: não é ouro novo
                tot += up
        self.purse = bag, gold, tot
        return tot

    # --- farm --------------------------------------------------------------------
    def farm(self, role, t, cs):
        """O jogo só informa farm de 10 em 10. Entre um degrau e outro, segue o ritmo que você vinha."""
        if role not in DEFAULT_GOAL:
            return None
        if self.step is None or cs != self.step[1]:
            self.step = (t, cs)
        pace = self.step[1] / max(1., self.step[0] / 60)
        now = self.step[1] + min(9, int(pace * (t - self.step[0]) / 60))
        mins, goal = t / 60, self.cfg["farm_goal"]
        if role not in self._curve:
            self._curve[role] = self.curve(role)
        whose, cv = self._curve[role]
        if goal:
            want = goal * mins
        elif len(cv) > 12:
            i = int(mins)
            want = cv[i] + (cv[i + 1] - cv[i]) * (mins - i) if i + 1 < len(cv) else cv[-1] + (cv[-1] - cv[-6]) / 5 * (mins - len(cv) + 1)
        else:
            want = DEFAULT_GOAL[role] * max(0, mins - 1)
        return {"cs": now, "exact": now == self.step[1], "pm": round(now / max(1., mins), 1), "goal": max(0, round(want)), "diff": round(now - want), "ready": t >= 150,
                "source": "sua meta" if goal else whose if len(cv) > 12 else "meta padrão"}

    # --- próxima habilidade e próximo item ------------------------------------------
    def skill(self, ap, champ=None):
        """Onde vai o próximo ponto, pela ordem com mais jogos. `free` diz se você já tem ponto sobrando."""
        order = (self.build or {}).get("order") or []
        lv = {k: (ap.get("abilities") or {}).get(k, {}).get("abilityLevel") for k in "QWER"}
        if not order or None in lv.values():
            return None
        if self.st.champs.get(champ, {}).get("id") in FREE_R:
            lv["R"] = max(0, lv["R"] - 1)                  # o ponto que veio de graça não conta na ordem
        have, need = sum(lv.values()), {k: 0 for k in "QWER"}
        six = len(order) >= 11 and ("R" not in order or order.count("R") > 3)      # Jayce e Udyr não têm ultimate de três pontos: as outras vão até o 6. A Yuumi leva só o Q
        cap = lambda k: 6 if six else 3 if k == "R" else max(5, order.count(k))
        full = [*order, *([] if six else ["R"]), *order[-2:], "W", "E", "Q"][:24]                     # a lista do OP.GG para no 15
        for k in full:
            if k not in need:
                return None
            need[k] += 1
            if need[k] > lv[k] and lv[k] < cap(k):
                return {"key": k, "free": have < min(18, ap.get("level", 0)), "order": (self.build.get("skills") or [{}])[0].get("id") or []}
        return None

    def owned_value(self, want, bag):
        """Quanto do preço de um item já está na mochila em peças. Consome as peças que usou."""
        total = 0
        for part in self.st.items.get(want, {}).get("from", []):
            part = int(part)
            if bag.get(part):
                bag[part] -= 1
                total += self.st.items.get(part, {}).get("gold", {}).get("total", 0)
            else:
                total += self.owned_value(part, bag)
        return total

    def next_item(self, items, gold):
        b = self.build or {}
        paths = [c["items"] for c in b.get("cores") or [] if c.get("items")]
        if not paths:
            return None
        bag = {}
        for it in items:
            i = it.get("itemID")
            i = self.st.items.get(i, {}).get("specialRecipe") or i           # Muramana na mochila conta como a Manamune do caminho
            bag[i] = bag.get(i, 0) + max(1, it.get("count", 1))
        path = max(paths, key=lambda p: sum(i in bag for i in p))               # segue o caminho que você já começou
        own = [i for i in bag if i in self.st.legendary]                         # você fez outro da mesma família: o jogo não deixa ter dois, ou o segundo não soma
        fits = lambda i: i not in bag and not self.st.clash(i, own)
        todo = [i for i in path if fits(i)]
        choices = todo[:1] or [f["id"] for f in b.get("fourth") or [] if fits(f["id"])][:2]
        out = []
        for i in choices:
            it = self.st.items.get(i)
            if it:
                cost = it.get("gold", {}).get("total", 0)
                out.append({"id": i, "name": it.get("name", ""), "cost": cost, "miss": max(0, round(cost - self.owned_value(i, dict(bag)) - gold))})
        return {"list": out, "done": len(path) - len(todo), "of": len(path)} if out else None

    def kit(self, items):
        """A build inteira na ordem, com o que já está na mochila, e as respostas que ficaram prontas antes do jogo. Nada daqui muda com o que acontece na partida."""
        b = self.build or {}
        if not b.get("full"):
            return None
        bag = {self.st.shop(it.get("itemID")) or it.get("itemID") for it in items}          # Muramana conta como Manamune, e bota de nível 3 como a de nível 2
        return {"items": [[i, i in bag] for i in b["full"]], "boots": [b["boots"], b["boots"] in bag] if b.get("boots") else None, "spare": self.spare}

    # --- a cura deles -------------------------------------------------------------------------
    def healing(self, ours, theirs):
        """Quem se cura do lado de lá, pelo kit e pelos itens que já aparecem no placar, e quem do seu time tem corta-cura. None se ninguém ali cura de verdade."""
        st, out = self.st, []
        ids = lambda p: [i.get("itemID") for i in p.get("items") or []]
        for p in theirs:
            c = self.key(p)
            if c not in st.champs:
                continue
            name, vamp = st.champs[c]["id"], round(sum(st.stat(i, "vamp") for i in ids(p)))
            kit = 2 if name in kits.HEAL_BIG else 1 if name in kits.HEAL else 0
            if kit == 2 or vamp >= 8:
                out.append((kit + vamp / 10, {"champ": c, "kit": kit, "help": "Support" in st.champs[c]["tags"][:1], "vamp": vamp, "items": [i for i in ids(p) if st.stat(i, "vamp")][:3]}))
        if not out:
            return None
        cut = [{"champ": self.key(p), "item": i} for p in ours for i in ids(p) if st.does(i, "cura")]
        return {"rows": [r for _, r in sorted(out, key=lambda x: -x[0])[:3]], "cut": list({x["champ"]: x for x in cut}.values())[:3]}

    # --- que tipo de dano vem de lá -------------------------------------------------------
    def damage(self, ours, theirs, spot, look, stats):
        """De que tipo é o dano de cada time, pelos campeões e itens de agora, e quanto do deles você segura. O jogo não informa o dano de ninguém ao vivo."""
        side = lambda l: self.mix([(self.key(p), spot.get(id(p))) for p in l if self.key(p)], look(l)) if self.mix else None
        a, b = side(ours), side(theirs)
        hold = lambda r: round(100 * r / (100 + r)) if r and r > 0 else 0
        return {"ours": a, "theirs": b, "hold": [hold(stats.get("armor")), hold(stats.get("magicResist"))]} if b else None

    # --- objetivos ---------------------------------------------------------------------------
    @staticmethod
    def team_of(e, by_name):
        for n in [e.get("KillerName"), *(e.get("Assisters") or [])]:
            if n in by_name:
                return by_name[n]["team"]
        return None

    def objectives(self, g, t, mine, clock="rift"):
        """Relógios que o jogo também anuncia, juntos num lugar só, e quem ainda está com o bônus."""
        by_name = {}
        for p in g["allPlayers"]:
            for k in ("riotIdGameName", "summonerName", "riotId"):
                if p.get(k):
                    by_name[p[k]] = p
        evs, last, drakes, larvas = (g.get("events") or {}).get("Events") or [], {}, {"ORDER": 0, "CHAOS": 0}, 0
        down, back, buffs = [], set(), []
        for e in evs if CLOCKS[clock] else [e for e in evs if str(e.get("EventName")).startswith("Inhib")]:
            n, at = e.get("EventName"), e.get("EventTime", 0)
            team = self.team_of(e, by_name)
            if n == "DragonKill":
                elder = str(e.get("DragonType", "")).lower() == "elder"
                last["anciao" if elder and "anciao" in CLOCKS[clock] else "dragao"] = at
                if team and not elder:
                    drakes[team] += 1
                if elder:
                    buffs.append(("anciao", e, team))
            elif n == "BaronKill":
                last["barao"] = at
                buffs.append(("barao", e, team))
            elif n == "HeraldKill":
                last["arauto"] = at
            elif n == "HordeKill":
                larvas += 1
            elif n == "InhibKilled":
                down.append((str(e.get("InhibKilled")), at, INHIB))
            elif n == "InhibRespawned":
                back.add(str(e.get("InhibRespawned")))
            elif n == "TurretKilled" and clock != "ponte" and re.search(r"_C_0[12]_|_P[45]_", str(e.get("TurretKilled"))):
                down.append((str(e.get("TurretKilled")), at, NEXUS))
        soul = clock == "rift" and max(drakes.values()) >= 4          # no Jogo Dinâmico o Ancião tem hora marcada
        out = []
        for k, (name, first, again, gone) in CLOCKS[clock].items():
            if k == "larvas" and larvas >= 3 or k == "arauto" and "arauto" in last:
                continue
            at = first
            if k in last:
                at = last[k] + (ELDER if k == "dragao" and soul else again)
            if gone and t >= gone:
                continue
            wait = at - last[k] if k in last else first
            out.append({"key": "anciao" if k == "dragao" and soul else k, "name": "Dragão Ancião" if k == "dragao" and soul else name, "at": round(at), "wait": round(wait), "until": gone or None})
        out.sort(key=lambda o: max(o["at"], t))
        towers = [{"name": "Inibidor" if not owner else ("Seu inibidor" if owner == mine else "Inibidor deles") if wait == INHIB else "Sua torre do nexus" if owner == mine else "Torre do nexus deles", "at": round(at + wait), "ours": owner == mine}
                  for name, at, wait in down if t < at + wait and name not in back
                  for owner in ["ORDER" if re.search(r"_T(Order|1)_", name) else "CHAOS" if re.search(r"_T(Chaos|2)_", name) else None]]
        live = None
        for kind, e, team in buffs:
            name, long = BUFF[kind]
            at = e.get("EventTime", 0)
            if t < at + long and team:
                eid = e.get("EventID", at)
                if eid not in self.holders:                # quem estava vivo na hora leva o bônus; quem cai, perde
                    self.holders[eid] = {n for n, p in by_name.items() if p["team"] == team and not p.get("isDead")}
                fell = {x.get("VictimName") for x in evs if x.get("EventName") == "ChampionKill" and x.get("EventTime", 0) > at} if clock != "dinamico" or kind != "barao" else set()        # no Jogo Dinâmico o bônus do Barão sobrevive à morte
                left = {id(by_name[n]) for n in self.holders[eid] - fell if n in by_name and not (by_name[n].get("riotIdGameName") in fell or by_name[n].get("summonerName") in fell)}
                if left:
                    live = {"key": kind, "name": name, "ours": team == mine, "until": round(at + long), "long": long, "holders": len(left)}
        other = "CHAOS" if mine == "ORDER" else "ORDER"
        return {"next": out[:3], "down": towers[:3], "buff": live, "drakes": [drakes.get(mine, 0), drakes[other]] if CLOCKS[clock] else None, "soul": 2 if clock == "dinamico" else 4} if out or towers or live else None

    # --- a leitura inteira --------------------------------------------------------------------------
    def key(self, p):
        """O id do campeão de um jogador do placar."""
        return self.st.by_id.get((p.get("rawChampionName") or "").rsplit("_", 1)[-1].lower())

    def spells(self, p):
        """Os feitiços que o placar mostra: [id, id]. O jogo dá o nome interno, com enfeite quando o feitiço evolui."""
        out = []
        for k in ("summonerSpellOne", "summonerSpellTwo"):
            raw = str(((p.get("summonerSpells") or {}).get(k) or {}).get("rawDisplayName") or "").lower()
            hit = max((i for i, s in self.st.spells.items() if s["id"].lower() in raw), key=lambda i: len(self.st.spells[i]["id"]), default=None)
            out += [hit] if hit else []
        return out

    def duel(self, me, foe, worth):
        """Você contra o rival da rota, com o que o placar mostra dos dois."""
        n = lambda p, k: (p.get("scores") or {}).get(k, 0)
        return {"me": self.key(me), "foe": self.key(foe), "rows": [["Farm", n(me, "creepScore"), n(foe, "creepScore")], ["Ouro em itens", worth[id(me)], worth[id(foe)]],
                                                                  ["Nível", me.get("level") or 1, foe.get("level") or 1], ["Abates", n(me, "kills"), n(foe, "kills")]]}

    def mood(self, me, rift):
        """O aviso de tilt: morreu demais e quase não participou de abate, o famoso 1/todos. Só enquanto você está morto, que é quando dá para ler sem atrapalhar.
        Volta a cada 3 mortes, se continuar assim. São só o seu placar e um conselho para a cabeça: nada sobre o que fazer no mapa."""
        k, d, a = ((me.get("scores") or {}).get(x) or 0 for x in ("kills", "deaths", "assists"))
        if not me.get("isDead"):
            return None
        if feeding(k, d, a, rift) and (self.sore is None or d >= self.sore[0] + 3):
            self.sore = d, (self.sore[1] + 1) % len(CALM) if self.sore else 0
        if not self.sore or d != self.sore[0]:
            return None
        title, text = CALM[self.sore[1]]
        return {"kda": f"{k}/{d}/{a}", "title": title, "text": text}

    def feed(self, g, x):
        """g: pacote do jogo. x: leitura já resumida pelo gravador."""
        me, t, ap = x["me"], x["s"]["t"], g.get("activePlayer") or {}
        if self.data and t < self.data["t"] - 60:
            self.reset()
        m = modes.playing(g)
        rift, arena = m.kind == "rift", m.kind == "arena"
        players = g["allPlayers"]
        spot = self.spots(players, me, self.key, self.hint) if rift else {}
        role = spot.get(id(me))
        worth = {id(p): sum(self.price(i) for i in p.get("items") or []) for p in players}
        ours, theirs = [p for p in players if p["team"] == me["team"]], [p for p in players if p["team"] != me["team"]]
        total = lambda side: sum(worth[id(p)] for p in side)
        at = lambda side, r: next((p for p in side if r and spot.get(id(p)) == r), None)
        rival, rows = at(theirs, role), []
        for r in ROLES:
            a, b = at(ours, r), at(theirs, r)
            if a and b:
                rows.append({"role": r, "a": self.key(a), "b": self.key(b), "me": a is me, "d": worth[id(a)] - worth[id(b)], "worth": [worth[id(a)], worth[id(b)]]})
        self.role, self.at = role, time.time()
        load = t <= 0                                      # o jogo já responde durante o carregamento, com o relógio parado no zero
        by = lambda side, r: next((p for p in players if p["team"] == side and p.get("position") == r), None)          # o placar do Tab segue a rota que o jogo deu, e não a troca feita à mão
        farm, got = self.farm(role, t, x["s"]["cs"]) if rift else None, 0 if load else self.earned(me.get("items") or [], x["s"].get("g", 0))
        side = "ORDER" if me["team"] == "ORDER" else "CHAOS"
        look = lambda side: {self.key(p): {"gold": worth[id(p)], "items": [i.get("itemID") for i in p.get("items") or []], "level": p.get("level") or 1} for p in side if self.key(p)}
        self.seen = look(theirs)
        self.bag = [i.get("itemID") for i in me.get("items") or []]
        self.data = {
            "t": t, "champ": self.key(me), "rift": rift, "mode": m.key, "kind": m.kind, "name": m.name, "drill": m.drill, "wide": m.shop == modes.RIFT, "level": ap.get("level") or me.get("level") or 1, "farm": farm,
            "arena": arena, "gold": None if arena or not theirs else {"team": total(ours) - total(theirs), "ours": total(ours), "theirs": total(theirs), "lane": worth[id(me)] - worth[id(rival)] if rival else None, "foe": self.key(rival) if rival else None},
            "duel": self.duel(me, rival, worth) if rival else None, "tilt": None if arena or m.drill else self.mood(me, rift),           # na Arena, cada rodada perdida é uma morte. No treino, morrer é de graça
            "rows": rows, "skill": self.skill(ap, self.key(me)), "item": self.next_item(me.get("items") or [], x["s"].get("g", 0)), "kit": self.kit(me.get("items") or []),
            "damage": self.damage(ours, theirs, spot, look, ap.get("championStats") or {}) if theirs and not arena else None,        # são vários times, e o adversário muda a cada rodada
            "foes": [] if arena else [{"champ": self.key(p), "spells": self.spells(p)} for p in sorted(theirs, key=lambda p: ROLES.index(spot[id(p)]) if id(p) in spot else 9) if self.key(p)],
            "objs": self.objectives(g, t, me["team"], m.clock) if m.clock else None, "load": load, "blue": side == "ORDER",
            "pace": self.pace(role, t, farm["cs"] if farm else x["s"]["cs"], got, me.get("scores"), sum((p.get("scores") or {}).get("kills") or 0 for p in ours)) if self.pace and rift and not m.drill else None,
            "heal": self.healing(ours, theirs) if theirs and not arena and not load else None,
            "board": [(worth[id(a)] - worth[id(b)]) * (1 if side == "ORDER" else -1) if a and b else None for a, b in ((by("ORDER", r), by("CHAOS", r)) for r in ROLES)] if rift and theirs else None}

    def view(self):
        """A última leitura, com o relógio andando entre uma e outra."""
        if not self.data or time.time() - self.at >= 8:
            return None
        return dict(self.data, t=0. if self.data["load"] else round(self.data["t"] + time.time() - self.at, 1))

    def mine(self):
        """O seu campeão na partida que está aberta. 0 sem partida."""
        return (self.view() or {}).get("champ") or 0
