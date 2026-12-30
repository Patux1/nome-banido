"""Seleção de campeões: acompanha o cliente, sugere picks e manda a build que você escolher para o jogo.

Só sugere, e sempre mais de uma opção. Quem escolhe, bane e trava é você. O que ele escreve no cliente:
uma página de runas, um conjunto de itens e, quando você clica, os feitiços, o campeão e o ban.
"""
import json
import threading
import time
import traceback

from .arena import BRAVE
from .modes import BARRED
from .client import BRAND, ClientClosed, ClientError
from .config import DATA
from .extract import ROLES
from .opgg import Cold
from .picks import AT

NAMES = {"itens": "Itens", "runas": "Runas", "feiticos": "Feitiços"}
POSITION = {"top": "TOP", "jungle": "JUNGLE", "middle": "MIDDLE", "bottom": "BOTTOM", "utility": "UTILITY"}


def my_pick(s):
    """A sua escolha que ainda está aberta, do jeito que o cliente guarda. None se você já confirmou ou se o modo não tem escolha."""
    return next((a for turn in s.get("actions") or [] for a in turn if a.get("type") == "pick" and a.get("actorCellId") == s.get("localPlayerCellId") and not a.get("completed") and a.get("id") is not None), None)


def my_ban(s):
    """O seu ban que ainda está aberto. None se você já baniu, ou se o modo não tem ban."""
    return next((a for turn in s.get("actions") or [] for a in turn if a.get("type") == "ban" and a.get("actorCellId") == s.get("localPlayerCellId") and not a.get("completed")), None)


def deadline(t):
    """Em que segundo do relógio acaba o tempo desta fase. O cliente diz quanto faltava e a que horas mediu, então a conta não treme a cada leitura."""
    left, at = t.get("adjustedTimeLeftInPhase"), t.get("internalNowInEpochMs")
    return round((at + left) / 1000, 1) if left and at and not t.get("isInfinite") else None


def read(s):
    """Resume a seleção: quem já escolheu, quem caiu no ban e se você já travou."""
    me = next((p for p in s["myTeam"] if p["cellId"] == s["localPlayerCellId"]), None)
    if not me:
        return None
    acts = [a for turn in s.get("actions") or [] for a in turn]
    bans = {a["championId"] for a in acts if a.get("type") == "ban" and a.get("completed")}
    b = s.get("bans") or {}
    bans |= set(b.get("myTeamBans") or []) | set(b.get("theirTeamBans") or [])
    mine = [a for a in acts if a.get("type") == "pick" and a.get("actorCellId") == me["cellId"]]
    real = lambda c: c if (c or 0) > 0 else 0                          # número negativo não é campeão: é a Bravura da Arena, ou vaga vazia
    sure = bool(mine) and all(a.get("completed") for a in mine)
    locked = real(me["championId"]) if sure else 0
    others = [p for p in s["myTeam"] if p is not me]
    spot = lambda p: POSITION.get(str(p.get("assignedPosition") or "").lower())
    shows = lambda p: p["championId"] or p.get("championPickIntent") or 0
    wish = lambda p: real(shows(p))
    pick, veto = my_pick(s), my_ban(s)
    picking = any(a.get("type") == "pick" and (a.get("completed") or a.get("isInProgress")) for a in acts)      # começou a escolha, acabou o ban
    phase = (s.get("timer") or {}).get("phase")
    done = {a.get("actorCellId") for a in acts if a.get("type") == "pick" and a.get("completed")}               # quem já confirmou: só com esses a build e a IA contam
    shown = phase in ("FINALIZATION", "GAME_STARTING")                 # a rota dos inimigos só vale a partir da hora em que ela aparece na sua tela
    return {
        "mates": {spot(p): wish(p) for p in others if spot(p) and wish(p)}, "to_ban": bool(veto) and not picking,
        "ban": {"now": bool(veto.get("isInProgress")), "champ": real(veto.get("championId"))} if veto and not picking else None,          # o ban que é seu: se já dá para confirmar e quem está marcado
        "bench": [b["championId"] for b in s.get("benchChampions") or [] if b.get("championId", 0) > 0],
        "role": POSITION.get(str(me.get("assignedPosition") or "").lower()), "locked": locked,
        "hover": wish(me), "brave": shows(me) == BRAVE and (2 if sure else 1),               # 1: mostrou a Bravura. 2: confirmou
        "allies": [wish(p) for p in others if wish(p)],
        "firm": sorted(p["championId"] for p in others if p["championId"] > 0 and p["cellId"] in done),
        "taken": sorted(c for c in bans | {p["championId"] for p in others} | {p["championId"] for p in s["theirTeam"]} if real(c)),
        "bans": sorted(c for c in bans if real(c)), "enemies": [p["championId"] for p in s["theirTeam"] if p["championId"] > 0],
        "theirs": {p["championId"]: spot(p) for p in s["theirTeam"] if shown and p["championId"] > 0 and spot(p)},
        "turn": {"now": bool(pick.get("isInProgress"))} if pick else None, "ends": deadline(s.get("timer") or {}),
        "phase": phase, "aram": bool(s.get("benchEnabled")), "rolls": s.get("rerollsRemaining") or 0 if s.get("allowRerolling") else 0, "game": s.get("gameId") or 0, "one": len(s["myTeam"]) == len(s["theirTeam"]) == 1,      # um contra um: quem está do outro lado é o seu rival
        "spells": [me.get("spell1Id") or 0, me.get("spell2Id") or 0]}


ANSWER = {"cura": "Contra muita cura", "escudo": "Contra muitos escudos", "fisico": "Contra dano físico", "magico": "Contra dano mágico"}
PARTS = ("itens", "runas", "feiticos")
FLASH = 4


class Draft:
    def __init__(self, svc):
        self.svc, self.phase, self.now, self.sent, self._key, self.kind, self.mode = svc, None, None, None, None, None, None      # mode: o modo de jogo (modes.py), e kind é o jeito dele
        self.choice = None                           # o que você escolheu na mão nesta seleção: o envio sozinho não passa por cima
        self.used = None                             # a última opção mandada, inteira: é ela que os painéis da partida seguem
        self.inside = {}                             # de que opção veio cada parte que está no cliente
        self.sending, self.poke = threading.Lock(), threading.Event()
        self._want, self._tried, self._since, self._show = None, None, 0., (None, 0)
        self.pair, self._pair, self._hold = [], None, 0.             # os dois campeões do Jogo Dinâmico, com a build de cada um, e o que já foi mandado
        self.noted = 0                               # True: o número da partida que está aberta já foi guardado. Até lá, quantas vezes perguntou
        self.asked = 99                              # quantas vezes já perguntou quem está na partida que carrega. Só pergunta depois de uma seleção
        self.deep = self.free = None                 # quem está fazendo a conta da mesa, e os campeões que a sua conta pode usar

    @staticmethod
    def go(fn, *a):
        """Tudo que depende da internet roda à parte: quem olha o cliente não pode ficar esperando, senão perde a hora em que você confirma."""
        t = threading.Thread(target=fn, args=a, daemon=True)
        t.start()
        return t

    # --- envio -----------------------------------------------------------------
    def _backup(self, data):
        f = DATA / "itens-antes-do-fita.json"
        if not f.exists():                           # guarda só o primeiro: é o seu original
            f.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")

    def blocks(self, o, champ, role, enemy=None, short=False):
        """Transforma a opção escolhida em blocos da loja. `short` fica só com ela mesma, sem perguntar mais nada para o OP.GG."""
        st, b, count = self.svc.st, self.svc.builds, {}
        d = None if short else b.data(champ, role, enemy)
        for i in o["start"]:
            count[i] = count.get(i, 0) + 1
        say = lambda r: f": {r['wr']:.0%} de vitória" if r and r.get("wr") else ""
        out = [("Itens iniciais", list(count.items())), (f"{o['title']}{say(o.get('path'))}", [(i, 1) for i in o["items"]])]
        if o.get("later"):
            out += [(f"{len(o['items']) + n + 1}º item, escolha um", [(x["id"], 1) for x in row]) for n, row in enumerate(o["later"]) if n < 3]
        elif len(o["full"]) > len(o["items"]):
            out.append(("Para completar", [(i, 1) for i in o["full"] if i not in o["items"]]))
        boots = b.tables(d)["boots"] if d else {}
        order = [o["boots"]] + [i for i in sorted(boots, key=lambda i: -boots[i]["n"]) if boots[i]["share"] >= .08]
        out.append(("Botas", [(i, 1) for i in dict.fromkeys(order) if i]))
        out += [(ANSWER[k], [(i, 1) for i in v]) for k, v in ({} if short else self.svc.engine.lab.answers(champ, role, d and d["guide"])).items()]
        seen = [set(o["items"])]
        for x in [] if short else b.stats(champ, role, enemy):        # dois caminhos de reserva, para a partida que vira do avesso
            if len(seen) < 3 and x["items"] and all(len(set(x["items"]) & s) < 3 for s in seen):
                seen.append(set(x["items"]))
                out.append((f"Outro caminho{say(x['path'])}", [(i, 1) for i in x["items"]]))
        out.append(("Sempre úteis", [(2055, 1), (2003, 1)]))
        return [(t, [(i, n) for i, n in items if i in st.items]) for t, items in out]

    def send(self, champ, role, enemy=None, id=None, parts=None, theirs=None, by_hand=False, key=None, ready=None):
        """Manda a opção `id` (ou a padrão) para o cliente. Uma parte pode falhar sem derrubar a outra. role "ARAM" manda a build de ARAM.
        `ready` é uma opção já pronta, que vai como está."""
        with self.sending:
            svc, name, aram, arena, foe = self.svc, self.svc.st.champ_name(champ), role == "ARAM", role == "ARENA", None
            alone = aram or arena                        # sem rota nem rival: a build é do modo
            parts = [p for p in PARTS if p in parts] if parts else ["itens", "runas"] + (["feiticos"] if svc.cfg["send_spells"] else [])
            if aram:
                b = svc.aram.build(champ)
                if not b.get("n") or not b["builds"]:
                    raise ClientError(f"O OP.GG não tem build de {name} no ARAM.")
                p = b["pages"][0] if b["pages"] else {}
                o = {"id": "aram", "title": "Mais popular", "group": "aram", "page": p.get("page"), "shards": p.get("shards"), "spells": b["spells"], "full": [i for x in b["builds"] for i in x["items"]], "boots": None}
                blocks, title = svc.aram.blocks(b), f"{BRAND}: {name} no ARAM"
            elif arena:                                  # lá não há runa nem troca de feitiço: só a loja
                blocks, title = svc.arena.blocks(champ), f"{BRAND}: Bravura" if champ == BRAVE else f"{BRAND}: {name} na Arena"
                if not blocks:
                    raise ClientError(svc.cards.error or f"Ainda não há build de {name} para a Arena.")
                o = {"id": "arena", "title": "Arena", "group": "arena", "page": None, "shards": None, "spells": [], "full": [i for _, l in blocks for i, _ in l], "boots": None}
            else:
                theirs = list(theirs if theirs is not None else (self.now or {}).get("enemies") or [])
                if ready:
                    o = ready
                elif by_hand and id:
                    o = svc.builds.pick(champ, role, enemy, id, theirs)
                else:
                    how = self.choice["how"] if self.choice and self.choice["champ"] == champ else None
                    want = id or svc.cfg["auto_pick"]
                    # a da IA leva uns segundos: até ela chegar, vai a sob medida, que é a mesma ideia
                    o = next((x for k in dict.fromkeys([want, *(["medida"] if want == "ia" else []), "popular"]) for x in [svc.builds.find(champ, role, enemy, k, theirs, how)] if x), None)
                if not o:
                    raise ClientError("Essa build não está mais na lista. Atualize a tela e escolha de novo." if by_hand and id else f"Ninguém joga com {name} {AT[role]} no OP.GG, então não há build para enviar. Se quiser a de outra rota, importe em Campeões, na aba Builds.")
                d = None if ready else svc.builds.data(champ, role, enemy)
                foe = enemy if d and d["duel"] else None
                blocks = self.blocks(o, champ, role, enemy, bool(ready))
                title = f"{BRAND}: {name}" + (f", {o['title']}" if o["group"] in ("pros", "mains") else f" contra {svc.st.champ_name(foe)}" if foe else "")
            if key and self.late(key):                   # enquanto a conta fechava, a seleção andou: quem manda agora é a próxima
                return self.sent
            marks = {"itens": json.dumps([o.get("items"), o["full"], o["boots"], bool(ready)]), "runas": json.dumps([o["page"], o["shards"]]), "feiticos": json.dumps(sorted(o["spells"] or []))}
            old = self.sent if key and self.sent and self.sent["champ"] == champ and self.sent["role"] == role and not self.sent["errors"] else None
            # apareceu inimigo novo: só reescreve a parte que mudou. O que você ajustou na mão no cliente depois disso fica como está
            todo, name_of = [p for p in parts if not old or old["mark"].get(p) != marks[p]], {"id": o["id"], "title": o["title"], "champ": champ}
            for p in parts:                              # o que já estava lá e é igual passa a ser desta opção
                if old and p not in todo and old.get(p):
                    self.inside[p] = name_of
            if old and not todo:
                self.sent.update(key=key, enemy=foe, option={"id": o["id"], "title": o["title"]})
                if "itens" in parts and not alone:
                    self.used = {"champ": champ, "option": o}
                return self.sent
            out = {"champ": champ, "role": role, "enemy": foe, "at": int(time.time()), "errors": [], "option": {"id": o["id"], "title": o["title"]}, "key": key,
                   "mark": {**(old["mark"] if old else {}), **{p: marks[p] for p in todo}}, **{p: old[p] for p in parts if p not in todo and p in old}}
            steps = {"itens": lambda: svc.client.send_items(title, champ, blocks, self._backup, 12 if aram else 30 if arena else self.mode.shop if self.kind == "solto" else 11),
                     "runas": lambda: svc.client.send_runes(title, o["page"], o["shards"]), "feiticos": lambda: self.wear(o["spells"])}
            for what in todo:
                if what == "runas" and not o["page"] or what == "feiticos" and len(o["spells"] or []) != 2:
                    continue
                try:
                    steps[what]()
                    out[what] = True
                    self.inside[what] = name_of
                except ClientError as e:
                    out[what] = False
                    out["errors"].append(f"{NAMES[what]}: {e}")
            self.sent = out
            if "itens" in parts and not alone:
                self.used = {"champ": champ, "option": o}
            if by_hand and id:
                self.choice = {"champ": champ, "id": o["id"], "parts": parts, "how": o.get("how")}
            return out

    # --- o campeão, no seu clique ---------------------------------------------------
    def take(self, champ, lock=False):
        """Mostra o campeão para o time, ou confirma ele. Nada no app chama isto sozinho: é sempre um clique seu."""
        c, name, s = self.svc.client, self.svc.st.champ_name(champ), self.svc.client.champ_select()
        d, act = (read(s), my_pick(s)) if s else (None, None)
        if not act:
            raise ClientError("Você já confirmou o seu campeão." if d and d["locked"] else "Não há escolha de campeão aberta agora.")
        if lock and not act.get("isInProgress"):
            raise ClientError("Ainda não é a sua vez. O LoL só deixa confirmar quando ela chega.")
        if champ in (d["bans"] if s.get("allowDuplicatePicks") else d["taken"]):
            raise ClientError(f"{name} já foi banido ou escolhido.")
        given = c.subset() if d["aram"] else []      # o ARAM que começa com cartas de campeão: só vale quem veio nelas
        free = set(given) or c.pickable()
        if free and champ not in free:
            raise ClientError(f"{name} não está entre os que o ARAM te deu." if given else f"{name} não está liberado na sua conta.")
        self.press(act, champ, lock, my_pick)
        return {"champ": champ, "locked": lock}

    def press(self, act, champ, lock, mine):
        """Mostra ou confirma no cliente, e confere se valeu: se ele só mostrou o campeão, confirma do outro jeito que ele aceita."""
        c = self.svc.client
        try:
            c.choose(act["id"], champ, lock)
            if lock:
                still = mine(c.champ_select() or {})
                if still and still["id"] == act["id"]:
                    c.finish(act["id"])
        except ClientClosed:
            raise
        except ClientError:
            raise ClientError(f"O cliente do LoL não aceitou {self.svc.st.champ_name(champ)}. Confira se ainda é a sua vez e tente de novo.") from None
        self.hurry()

    def veto(self, champ, lock=False):
        """Mostra para o time quem você quer banir, ou confirma o ban. Como em `take`, é sempre um clique seu."""
        s = self.svc.client.champ_select()
        d, act = (read(s), my_ban(s)) if s else (None, None)
        if champ not in self.svc.st.champs:
            raise ClientError("Não conheço esse campeão.")
        if not d or not d["ban"]:
            raise ClientError("Não há banimento aberto para você agora.")
        if not act.get("isInProgress"):
            raise ClientError("Ainda não é a sua vez de banir.")
        if champ in d["bans"]:
            raise ClientError(f"{self.svc.st.champ_name(champ)} já foi banido.")
        self.press(act, champ, lock, my_ban)
        return {"champ": champ, "locked": lock}

    def grab(self, champ):
        """No ARAM: pega um campeão do banco, e o seu vai para lá."""
        s, name = self.svc.client.champ_select(), self.svc.st.champ_name(champ)
        d = read(s) if s else None
        if not d or champ not in d["bench"]:
            raise ClientError(f"{name} não está mais no banco. Alguém foi mais rápido." if d and d["aram"] else "Não há banco de campeões aberto agora.")
        try:
            self.svc.client.from_bench(champ)
        except ClientClosed:
            raise
        except ClientError:
            raise ClientError(f"O cliente do LoL não deixou pegar {name}. O banco às vezes trava por uns segundos: tente de novo.") from None
        self.hurry()
        return {"champ": champ}

    def reroll(self):
        """No ARAM: sorteia outro campeão, se você ainda tem sorteio."""
        s = self.svc.client.champ_select()
        d = read(s) if s else None
        if not d or not d["rolls"]:
            raise ClientError("Você não tem sorteio sobrando.")
        try:
            self.svc.client.reroll()
        except ClientClosed:
            raise
        except ClientError:
            raise ClientError("O cliente do LoL não deixou sortear agora.") from None
        self.hurry()
        return {"ok": True}

    # --- feitiços -----------------------------------------------------------------
    def mine(self):
        """Os feitiços que estão com você na seleção aberta: [tecla D, tecla F]."""
        s = self.svc.client.champ_select()
        me = next((p for p in (s or {}).get("myTeam") or [] if p.get("cellId") == s.get("localPlayerCellId")), None)
        now = [me.get("spell1Id") or 0, me.get("spell2Id") or 0] if me else [0, 0]
        if not all(now):
            raise ClientError("Só dá para trocar os feitiços com a seleção de campeões aberta.")
        return now

    def put(self, d, f):
        self.svc.client.set_spells(d, f)
        if FLASH in (d, f):
            self.svc.db.set("flash_key", "D" if d == FLASH else "F")
        if self.now and "spells" in self.now:
            self.now = dict(self.now, spells=[d, f])
        return {"spells": [d, f]}

    def swap(self):
        """Troca o D pelo F."""
        d, f = self.mine()
        return self.put(f, d)

    def wear(self, ids):
        """Põe os feitiços da build. O que já estava com você fica na mesma tecla, e o Flash vai para a tecla em que você usa ele."""
        now, (a, b) = self.mine(), ids
        if sorted(now) == sorted(ids):
            return {"spells": now}
        if now[0] == b or now[1] == a or (FLASH in ids and FLASH not in now and (a == FLASH) != (self.svc.db.get("flash_key", "F") == "D")):
            a, b = b, a
        return self.put(a, b)

    # --- acompanhamento -----------------------------------------------------------
    def update(self, session):
        d = read(session)
        if not d:
            return
        d["aram"] = self.kind == "aram" if self.kind else d["aram"]
        eng, seats = self.svc.engine, self.svc.seats
        if self._key and d["game"] != self._key[0]:      # a seleção caiu e abriu outra: nada do que valia nela continua
            self.sent, self.choice, self.inside = None, None, {}
            seats.clear()
            self.svc.ai.new_game()
        seats.hear(d["theirs"])
        role = seats.fix["me"] or d["role"] or (eng.spot(d["locked"], d["spells"]) if d["locked"] else eng.main_role())      # sem rota no cliente, quem diz é o campeão
        elo = (self.svc.gg.elo(), self.svc.gg.on)
        given = self.svc.client.subset() if d["aram"] and d["turn"] else []          # as cartas de campeão com que alguns ARAMs começam
        key = (d["game"], tuple(given), role, tuple(d["allies"]), tuple(d["firm"]), tuple(d["taken"]), tuple(d["enemies"]), d["locked"], d["to_ban"], tuple(d["bench"]), d["hover"] if d["aram"] else 0, json.dumps([seats.fix, seats.said], sort_keys=True), elo)
        if d["turn"] and self.free is None:              # uma vez por seleção
            self.free = sorted(self.svc.client.pickable() or [])
        if key != self._key:
            old = self.now or {}
            # os picks da mesa anterior ficam na tela até os novos chegarem, menos quem saiu da mesa
            stay = lambda k: [p for p in old.get(k) or [] if p["champ"] not in d["taken"]] if old.get("role") == role and not d["locked"] and not d["aram"] else []
            now = dict(d, role=role, guessed_role=not (d["role"] or seats.fix["me"]), foe=None, menu=old.get("menu") if d["locked"] and old.get("locked") == d["locked"] else None, picks=stay("picks"), any=stay("any"),
                       from_pool=old.get("from_pool", True), busy=not d["locked"] and not d["aram"], error=None, chance=None, plan=None, brief=None, teams=None, spare=[], seats=None,
                       ban_ideas=[b for b in old.get("ban_ideas", []) if d["to_ban"] and b["champ"] not in d["taken"]])
            lanes = {}
            try:
                if d["aram"]:
                    now["bench_power"], now["given"] = self.svc.aram.bench(d["hover"], [c for c in d["bench"] if c not in given]), self.svc.aram.bench(0, given)
                    self.svc.cards.refresh()                 # a tabela das cartas do Desordem é grande: baixa já, enquanto a partida não abre
                else:
                    ours, m1 = seats.place(d["allies"], "ours", {c: r for r, c in d["mates"].items()}, taken=(role,))
                    theirs, m2 = ({role: d["enemies"][0]}, set()) if d["one"] and d["enemies"] else seats.place(d["enemies"], "theirs")
                    d["mates"], lanes = {r: c for r, c in ours.items() if c not in m1}, {r: c for r, c in theirs.items() if c not in m2}
                    mine = d["locked"] or d["hover"]
                    seats.now = {"me": role, "ours": dict(ours, **({role: mine} if mine else {})), "theirs": theirs, "firm": d["firm"]}
                    now.update(foe=lanes.get(role), mates=d["mates"], lanes={c: r for r, c in lanes.items()}, seats=seats.view(m1 | m2))
            except RuntimeError as e:
                now.update(error=str(e), busy=False)
            self.now, self._key = now, key
            if not d["aram"] and not now["error"]:       # os picks chegam primeiro; a conta da partida inteira, logo depois
                self.deep = self.go(self.dig, key, d, role, lanes)
        now = self.now
        now.update({k: d[k] for k in ("phase", "spells", "hover", "turn", "ends", "ban", "rolls")}, free=self.free if d["turn"] else None)      # isto anda sem precisar refazer a conta da mesa
        if not d["aram"] and not d["locked"] and d["hover"]:
            show = (d["hover"], now["role"], now["foe"], tuple(d["enemies"]), elo)
            self._show = (show, self._show[1] + 1 if self._show[0] == show else 0)
            if self._show[1] == 1:                       # continua no mesmo campeão na segunda olhada: não é só o mouse passando
                self.go(self.prepare, *show[:4], key)
        if not d["aram"] and not d["locked"]:
            self.svc.ai.eye(now, d["firm"])
        if d["aram"]:
            self.auto(d["hover"], "ARAM", None, steady=4)
        elif d["locked"]:
            self.auto(d["locked"], now["role"], now["foe"])
            self.svc.ai.watch(d["locked"], now["role"], now["foe"], d["enemies"], now.get("mates"))

    def arena(self, session):
        """A seleção da Arena: não há rota nem rival, só o campeão que você mostra ou confirma. A loja vai quando ele está confirmado. Com a Bravura confirmada vai
        uma lista por tipo de campeão, e a build de verdade entra no lugar dela quando a partida carrega e conta quem caiu (`drawn`)."""
        d = read(session)
        if not d:
            return
        if not self._key or d["game"] != self._key[0]:
            self.sent, self.choice, self.inside = None, None, {}
        champ, self._key = d["locked"] or d["hover"], (d["game"],)
        self.svc.cards.refresh()                         # a tabela é grande: baixa já, enquanto a partida não abre
        self.now = {"arena": True, "champ": champ, "brave": d["brave"], "enemies": [], "firm": d["firm"], "sheet": self.svc.arena.view(champ) if champ else None, **{k: d[k] for k in ("phase", "locked", "hover", "turn", "ends", "spells", "ban", "bans", "taken", "allies")}}
        if d["locked"] and self.now["sheet"]["build"]:
            self.auto(d["locked"], "ARENA", None)
        elif d["brave"] == 2 and self.svc.arena.table.get("legend"):
            self.auto(BRAVE, "ARENA", None)

    def drawn(self):
        """A partida da Arena está carregando: confere quem ficou com você e manda a build dele. É a única hora em que dá para saber quem caiu na Bravura.
        Devolve True quando a partida já abriu: daí em diante o campeão não muda mais."""
        svc, seen = self.svc, self.svc.hud.mine()
        champ = seen or svc.client.drawn()
        if champ in svc.st.champs:
            if champ != (self.now or {}).get("champ") or not (self.now.get("sheet") or {}).get("build"):          # sem build, a tabela ainda está baixando
                self.now = dict(self.now or {}, arena=True, champ=champ, locked=champ, sheet=svc.arena.view(champ))
            if self.now["sheet"]["build"]:
                self.auto(champ, "ARENA", None)
        return bool(seen)

    def loose(self, session):
        """Modo sem rota fixa, como o URF. Ninguém publica estatística dele, então vale a build do Rift, na rota em que o campeão mais joga. Vai quando ele está confirmado."""
        d = read(session)
        if not d:
            return
        if not self._key or d["game"] != self._key[0]:
            self.sent, self.choice, self.inside = None, None, {}
        champ, self._key = d["locked"] or d["hover"], (d["game"],)
        sure = d["locked"] or champ and not d["turn"]            # campeão sorteado não passa por escolha: já é seu, a não ser que alguém troque
        role = self.svc.fight.home(champ) if champ else None
        self.now = dict(d, loose=self.mode.name, champ=champ, sure=bool(sure), role=role, foe=None)
        if sure:
            self.auto(champ, role, None, steady=0 if d["locked"] else 4)

    def hurry(self):
        """Olha de novo agora, sem esperar a próxima volta. É o que faz a troca de rota aparecer na hora."""
        self.poke.set()

    def prepare(self, champ, role, foe, enemies, key):
        """Enquanto você só mostra o campeão, adianta tudo que a build dele vai pedir. Na hora de confirmar, já está guardado."""
        try:
            now = self.now
            if (now.get("teams") or {}).get("hover") not in (None, champ):       # mostrou outro: o tipo de dano e as sinergias do time mudam com ele
                t = self.compare({r: c for r, c in (now.get("mates") or {}).items() if r != role}, {r: c for c, r in (now.get("lanes") or {}).items()}, role, champ)
                if self._key == key:
                    self.now = dict(self.now, teams=t)
            with self.svc.gg.rush("ja"):
                self.svc.builds.data(champ, role, foe)
                self.svc.foes.warm(enemies)
        except RuntimeError:
            pass
        except Exception:
            traceback.print_exc()
        finally:
            self.svc.db.close()

    def dig(self, key, *a):
        """Vai completando a tela por partes, e larga no meio se a seleção já mudou."""
        try:
            for part in self.deeper(*a):
                if self._key != key:
                    return
                self.now = dict(self.now, **part)
        except RuntimeError as e:
            print(f"! conta da partida inteira não fechou: {e}")
            if self._key == key and self.now.get("busy"):                    # nem os picks saíram: a tela precisa dizer por quê
                self.now = dict(self.now, busy=False, error=str(e))
        except Exception:
            traceback.print_exc()
        finally:
            self.svc.db.close()

    def deeper(self, d, role, lanes):
        """Os picks, os bans, a chance da partida e, com o campeão travado, as builds e o plano."""
        lab, gg, picks, anyone = self.svc.engine.lab, self.svc.gg, [], []
        mates = {r: c for r, c in d["mates"].items() if r != role}
        if d["to_ban"]:
            with gg.rush("ja"):
                ideas = lab.bans(role, lab.usual(role), skip=set(d["taken"]) | set(d["allies"]) | {d["hover"]})
            yield {"ban_ideas": ideas}
        if d["locked"]:
            foe = lanes.get(role)
            with gg.rush("ja"):                              # a lista que o painel mostra vem antes de tudo
                menu = self.menu(d["locked"], role, foe, d["enemies"]) if self.svc.builds.data(d["locked"], role, foe) else None
            yield {"menu": menu}
        else:
            table = (role, lanes.get(role), d["mates"] or d["allies"], lanes or d["enemies"], set(d["taken"]))
            res, whole = self.svc.picks.fast(*table)
            picks = res["list"]
            yield {"picks": picks, "from_pool": res["from_pool"]}
            other, done = self.svc.picks.fast(*table, anyone=True)
            anyone = other["list"]
            yield {"any": anyone, "busy": False, "whole": whole and done}
            if not whole or not done:                        # a lista rápida já está na tela: agora a que conta quem ainda pode cair e lê a build de cada um
                try:
                    with gg.rush("ja"):
                        picks = self.svc.picks.best(*table)["list"]
                        yield {"picks": picks}
                        anyone = self.svc.picks.best(*table, anyone=True)["list"]
                except RuntimeError as e:                    # o OP.GG caiu no meio: fica a rápida
                    print(f"! a lista completa de picks não fechou: {e}")
                yield {"any": anyone, "whole": True}
        lab.warm(dict(mates, **({role: d["locked"]} if d["locked"] else {})), lanes)
        if d["locked"]:
            ours = dict(mates, **{role: d["locked"]})
            yield {"brief": self.svc.matchup.keep(role, ours, lanes)}
            yield {"chance": lab.estimate(ours, lanes, role)}
            yield {"teams": self.svc.teams.view(ours, lanes)}
            yield {"plan": lab.plan(role, ours, lanes)}
            used = self.used["option"] if self.used and self.used["champ"] == d["locked"] else {}
            yield {"spare": self.svc.tailor.spare(d["locked"], role, lanes.get(role), d["enemies"], used.get("full") or ())}
            yield {"chance": lab.estimate(ours, lanes, role)}        # o plano trouxe os confrontos diretos, com mais jogos
        elif mates and lanes:                                # sem inimigo na mesa não existe chance para mostrar
            yield {"chance": lab.estimate(mates, lanes)}
            with_ = lambda c, mine: dict(c, chance=lab.estimate(dict(mates, **{role: c["champ"]}), lanes, role if mine else None, fresh=c["champ"])["p"])
            yield {"picks": [with_(c, True) for c in picks]}
            yield {"any": [with_(c, False) for c in anyone]}     # aqui a sua mão fica de fora, como na nota
        if not d["locked"] and (mates or lanes or self.now.get("hover")):
            yield {"teams": self.compare(mates, lanes, role, self.now.get("hover", d["hover"]))}      # o que está na tela agora, e não o de quando a conta começou

    def compare(self, mates, lanes, role, hover):
        """Os dois times lado a lado, já com o campeão que você está mostrando."""
        return dict(self.svc.teams.view(dict(mates, **({role: hover} if hover else {})), lanes), hover=hover)

    def menu(self, champ, role, foe, enemies):
        """A lista curta que o painel por cima do cliente mostra: sob medida, as dos números e os pros que já estão guardados."""
        svc, name = self.svc, lambda r: self.svc.st.runes.get(r, {}).get("name", "")
        view = svc.builds.view(champ, role, foe, enemies)
        options = view["options"][:6] + (svc.pros.pros(champ, role)["list"][:3] if view["options"] else [])
        best = lambda r: None if not r else r["vs"]["wr"] if r["vs"] and r["vs"]["n"] >= 80 else r["wr"]
        return [{"id": o["id"], "title": o["title"], "rune": name(o["page"][0][1]), "key": o["page"][0][1], "items": o["items"][:4], "wr": best(o["runes"]), "path": best(o["path"]),
                 "note": o["sub"] if o["group"] == "pros" else None} for o in options if o["page"]]

    def relist(self, champ, role):
        """Chegou build depois da lista pronta (pros, IA): põe no painel também."""
        n = self.now or {}
        if n.get("locked") == champ and n.get("role") == role and n.get("menu"):
            self.now = dict(n, menu=self.menu(champ, role, n["foe"], n["enemies"]))

    def ai_in(self, champ, role):
        """A IA terminou. Na seleção ela entra na lista, e vai para o jogo se é ela que vai sozinha. Na partida, o painel passa para a versão nova."""
        used, new = self.used, self.svc.ai.last(champ, role)
        if self.phase == "ChampSelect":
            self.relist(champ, role)
            self.hurry()
        elif new and used and used["champ"] == champ and used["option"]["id"] == "ia":
            self.used, self.svc.hud.build = {"champ": champ, "option": new}, self.svc.builds.follow(new)

    def auto(self, champ, role, foe, steady=0):
        """Manda ao travar, e de novo só se depois disso o rival apareceu ou mudou. Se você já escolheu na mão, não mexe, a não ser
        que a escolha seja a sob medida ou a da IA, que acompanham os inimigos. No ARAM espera a troca de campeões assentar."""
        mine = self.choice if self.choice and self.choice["champ"] == champ else None
        if not champ or (mine["id"] not in ("medida", "ia") if mine else not self.svc.cfg["auto_build"]):
            return
        id = None if role in ("ARAM", "ARENA") else mine["id"] if mine else self.svc.cfg["auto_pick"]
        theirs = tuple(sorted(self.now["enemies"])) if id in ("medida", "ia") else ()
        ours = tuple(self.now["firm"]) if id == "medida" else ()               # o seu time também muda a sob medida
        want = (champ, role, foe, id, theirs, ours, (self.svc.ai.last(champ, role) or {}).get("at") if id == "ia" else None, self.svc.gg.elo())
        if self._want != want:
            self._want, self._since = want, time.time()
        if (self.sent or {}).get("key") != want and self._tried != want and time.time() - self._since >= steady:
            self._tried = want
            self.go(self.post, champ, role, foe, id, mine and mine["parts"], theirs or None, want)

    def late(self, want):
        """A seleção mudou, ou acabou sem partida, depois que este envio começou?"""
        return self._want != (want[1] if want[0] == "antes" else want) or self.phase not in ("ChampSelect", "GameStart", "InProgress", "Reconnect")

    def post(self, champ, role, foe, id, parts, theirs, want):
        """O envio sozinho. Se está tudo guardado, a build vai na hora. Senão vai antes a mais popular, que é um pedido só, e a escolhida entra por cima quando a conta fecha."""
        svc, all_in = self.svc, lambda: self.send(champ, role, foe, id, parts, theirs, key=want)
        try:
            try:
                with svc.gg.rush("cache"):
                    return all_in()
            except Cold:
                pass
            with svc.gg.rush("ja"):
                if role not in ("ARAM", "ARENA") and not ((self.sent or {}).get("champ") == champ and not self.sent["errors"]):
                    try:
                        o = svc.builds.quick(champ, role)
                        if o:
                            self.send(champ, role, foe, parts=parts, key=("antes", want), ready=o)
                    except RuntimeError as e:
                        print(f"! a build rápida não saiu: {e}")
                svc.foes.warm(theirs or ())
                all_in()
        except RuntimeError as e:
            if not self.late(want):
                self.sent = {"champ": champ, "role": role, "enemy": foe, "at": int(time.time()), "errors": [str(e)]}
        except Exception:
            traceback.print_exc()
        finally:
            svc.db.close()

    def step(self):
        """Uma olhada no cliente. Devolve quanto esperar até a próxima."""
        before, self.phase = self.phase, self.svc.client.phase()
        if self.phase in ("InProgress", "Reconnect"):
            self.noted = self.noted if self.noted is True or self.noted > 20 else self.svc.note_game() or self.noted + 1
        else:
            self.noted = 0
        if self.phase == "ChampSelect" and self.svc.st.ready:
            if before != "ChampSelect":                  # seleção nova: o que foi mandado na partida passada não conta mais
                self.sent, self.choice, self.inside, self._key, self._tried, self.free, self.pair, self._pair = None, None, {}, None, None, None, [], None
                self.svc.seats.clear()
                self.svc.ai.new_game()
                self.svc.matchup.last = None
                self.play(self.svc.client.mode())
            if self.kind == "fora":
                self.now = {"other": True, "mode": self.mode.name, "barred": self.mode.key in BARRED}
                return 3
            s = self.svc.client.champ_select()
            if s and self.kind in ("arena", "solto"):
                (self.arena if self.kind == "arena" else self.loose)(s)
            elif s:
                with self.svc.gg.rush("ja"):
                    self.update(s)
            return .8
        if self.phase in ("GameStart", "InProgress", "Reconnect") and self.asked < 200 and self.kind == "arena":
            self.asked = 200 if self.drawn() else self.asked + 1
            return .4 if self.asked < 60 else 1.5            # o jogo lê a loja enquanto abre: cada segundo conta
        if self.phase in ("GameStart", "InProgress", "Reconnect") and self.asked < 12 and self.kind in ("rift", "aram", "solto"):
            self.asked += 1
            if self.confirm() if self.kind == "rift" else self.meet():
                self.asked = 99
            return 1.5
        if self.phase in ("Lobby", "Matchmaking", "ReadyCheck") and self.svc.st.ready:
            self.twice()
        elif self.phase not in ("GameStart", "InProgress", "Reconnect"):
            self.pair = []
        if self.phase not in ("ChampSelect", "GameStart", "InProgress", "Reconnect"):
            self.now = self._key = self._tried = self.choice = self.svc.matchup.last = None
            if before in ("GameStart", "InProgress", "Reconnect", "ChampSelect"):       # acabou: as rotas trocadas na mão eram daquela partida
                self.svc.seats.clear()
        return 1 if self.phase in ("Matchmaking", "ReadyCheck") else 3                   # a partida encontrada só espera uns segundos

    def twice(self):
        """No Jogo Dinâmico os dois campeões são escolhidos ainda no saguão, e não há seleção depois. Então a loja recebe a build dos dois de uma vez. As runas ficam como você deixou em cada um."""
        got = self.svc.client.slots()
        key = got and (tuple(got), self.svc.gg.elo())
        if not got:
            self.pair, self._pair = [], None
        elif key != self._pair and time.time() > self._hold:
            self._pair = key
            self.go(self.equip, got, key)

    def equip(self, got, key):
        svc = self.svc
        try:
            rows = []
            for champ, role in got:
                role = role or svc.engine.spot(champ)
                with svc.gg.rush("ja"):
                    o = svc.builds.quick(champ, role) or svc.builds.find(champ, role, None, "popular")
                if o:
                    rows.append((champ, role, o))
            if self._pair != key:                                # você trocou enquanto a conta fechava
                return
            self.pair = [{"champ": c, "role": r, "items": o["items"], "full": o["full"], "boots": o["boots"], "page": o["page"], "skills": o.get("skills") or []} for c, r, o in rows]
            if rows and svc.cfg["auto_build"]:
                svc.client.send_sets([(f"{BRAND}: {svc.st.champ_name(c)}", c, self.blocks(o, c, r, None, True)) for c, r, o in rows], self._backup)
                self.pair = [dict(x, sent=True) for x in self.pair]
        except RuntimeError as e:
            self._pair, self._hold = None, time.time() + 20      # cliente ocupado ou OP.GG fora do ar: tenta de novo daqui a pouco
            print(f"! as builds do Jogo Dinâmico não saíram: {e}")
        finally:
            svc.db.close()

    def play(self, mode):
        """Começou uma seleção neste modo."""
        self.mode, self.kind, self.asked = mode, mode and mode.kind, 0

    def meet(self):
        """Modo sem rota: a partida está carregando, e os dez já estão à vista. O resumo da luta sai agora, a tempo de ler. Devolve True quando deu."""
        svc, now = self.svc, self.now or {}
        if svc.hud.view():                                       # a partida já abriu: quem cuida disso agora é o jogo
            return True
        me, teams = now.get("locked") or now.get("hover") or now.get("champ"), svc.client.lineup()
        if not me or len(teams) < 2 or me not in teams[0]:
            return False
        svc.matchup.last = svc.fight.view(me, [c for c in teams[0] if c != me], list(teams[1]))
        return True

    def confirm(self):
        """A partida está carregando, e os feitiços dos dez já estão à vista. Se o palpite de rota da seleção estava errado, o resumo e a IA são refeitos agora. Devolve True quando deu para conferir."""
        svc, me = self.svc, (self.now or {}).get("locked")
        if svc.hud.view():                                       # a partida já abriu: daqui em diante quem confere é a leitura ao vivo
            return True
        before, got = dict(svc.seats.now["theirs"]), svc.seats.loading(svc.client.lineup(), me) if me else None
        if not got or not svc.seats.seen["theirs"]:
            return False
        role, ours, theirs = got
        if theirs != before or (svc.matchup.last or {}).get("doubt"):
            def go():
                try:
                    svc.matchup.keep(role, ours, theirs, True)
                    svc.ai.watch(me, role, theirs.get(role), tuple(theirs.values()), ours)
                except RuntimeError as e:
                    print(f"! o resumo da rota não foi refeito no carregamento: {e}")
                finally:
                    svc.db.close()
            threading.Thread(target=go, daemon=True).start()
        return True

    def run(self, stop):
        wait = 1
        while not stop.is_set():
            self.poke.wait(wait)
            self.poke.clear()
            try:
                wait = self.step()
            except ClientError:
                wait = 5
            except Exception:
                traceback.print_exc()
                wait = 5

    def view(self):
        sent = self.sent and dict({k: v for k, v in self.sent.items() if k not in ("key", "mark")}, inside=self.inside)
        now = self.now if self.phase == "ChampSelect" else None
        waits = self.now if self.phase in ("GameStart", "InProgress", "Reconnect") and (self.now or {}).get("arena") else None          # a Arena carregando: dá tempo de ler a build
        if now and now.get("foe"):
            now = dict(now, duel=self.svc.diary.against(now["foe"]))            # lido na hora: você pode ter acabado de anotar
        return {"phase": self.phase, "draft": now, "waits": waits, "sent": sent, "pair": self.pair}


assert set(POSITION.values()) == set(ROLES)
