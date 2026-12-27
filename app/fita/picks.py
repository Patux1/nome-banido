"""O melhor campeão para ESTA partida: cada candidato contra cada inimigo, e contra o que falta no seu time.

A base da nota são números: a taxa do candidato contra o seu rival, pelo OP.GG, mais o seu estilo e a sua mão com ele. Enquanto o rival não
escolhe, vale a vitória esperada contra quem ainda pode cair: ban e pick tiram gente da mesa, e o pior confronto que sobrou aparece como aviso.
Em cima disso vem o que o OP.GG não mede, porque ele só cruza quem se enfrenta na rota: se o candidato derrete o tank deles, se
morre para quem pula, se segura o carry, se o time precisa do dano dele. São regras escritas à mão (listas em kits.py), valem pouco
cada uma, têm teto, e cada ponto aparece na tela com o nome de quem causou.
"""
from . import kits
from .foes import DUO, join
from .opgg import ELOS, Cold

AT = {"TOP": "no topo", "JUNGLE": "na selva", "MIDDLE": "no meio", "BOTTOM": "de atirador", "UTILITY": "de suporte"}
CLASH, NEED = 10., 11.                             # teto do que as regras somam ou tiram, em pontos da nota: inimigos e time


def clip(x, top):
    return max(-top, min(top, x))


class Picks:
    def __init__(self, svc):
        self.svc = svc

    st = property(lambda self: self.svc.st)
    eng = property(lambda self: self.svc.engine)

    def clash(self, me, f):
        """[(pontos, motivo)] do candidato contra um inimigo que não é o rival da rota."""
        i, e, name, out = self.st.champs[me.champ]["id"], self.st.champs[f.champ]["id"], self.st.champ_name(f.champ), []
        carry, shot = me.cls in ("Marksman", "Mage", "Assassin"), me.cls == "Marksman" and not me.melee
        if f.tough and (me.pct or me.true):
            out.append((2.8 * min(1, me.pct / .35) + 2.4 * min(1, me.true / .35), f"derrete {name}"))
        elif f.tank and me.cls == "Assassin":
            out.append((-1.3, f"quase não causa dano em {name}"))
        elif f.tank and carry and not me.pct and (me.phys if f.ar >= f.mr else me.magic) >= .7 and max(f.ar, f.mr) >= 120:
            out.append((-.9, f"{name} acumula {'armadura' if f.ar >= f.mr else 'resistência mágica'} contra você"))
        if i in kits.ANTI_AUTO and f.swing >= .6:
            out.append((2.4, f"atrapalha os ataques básicos de {name}"))
        if e in kits.ANTI_AUTO and me.swing >= .6:
            out.append((-2.2, f"{name} atrapalha os seus ataques básicos"))
        if e in kits.ANTI_SHOT and shot:
            out.append((-1.6, f"{name} bloqueia os seus projéteis"))
        if e in kits.ANTI_DASH and i in kits.DASH:
            out.append((-2., f"{name} impede os seus avanços"))
        if me.burst and not f.tough:
            out.append((1.9 if e in kits.STATIC else .9, f"elimina {name} em um combo"))
        elif i in kits.ENGAGE and e in kits.STATIC:
            out.append((1.5, f"{name} não tem fuga quando você entra"))
        if i in kits.STATIC and f.dive:
            out.append((-2.2, f"{name} pula em você, que não tem fuga"))
        elif i in kits.PEEL and f.dive:
            out.append((1.7, f"segura a entrada de {name}"))
        if i in kits.WALL_AD and f.phys >= .7 or i in kits.WALL_AP and f.magic >= .7:
            out.append((1.4, f"aguenta bem o dano de {name}"))
        if i in kits.FREE and f.hold:
            out.append((1., f"quase não sofre com o controle de {name}"))
        if f.poke and me.melee and not me.tank and not me.dive:
            out.append((-.8, f"{name} desgasta você de longe"))
        return [(p * max(.6, min(1.4, f.load)), t) for p, t in out]

    def needs(self, me, ours, th):
        """[(pontos, motivo)] do que o candidato traz para o time que já está na mesa. `ours` é a leitura de cada aliado, do jeito que ele joga na rota dele."""
        i, name, out = self.st.champs[me.champ]["id"], self.st.champ_name, []
        ids, magic, n = {f.champ: self.st.champs[f.champ]["id"] for f in ours}, sum(f.magic / ((f.magic + f.phys) or 1) for f in ours), len(ours)
        has = lambda kit: [c for c in ids if ids[c] in kit]
        sure = {2: .45, 3: .8}.get(n, 1.)                                      # com dois na mesa já dá para ver a tendência, mas ela ainda pode mudar
        if n >= 2 and (magic <= .2 * n or magic >= .8 * n):
            want = magic <= n / 2                                          # True: falta dano mágico
            far = me.magic + me.true if want else me.phys + me.true
            out.append((sure * (11 * far - 4), f"o seu time só tem dano {'físico' if want else 'mágico'}, e ele equilibra" if far >= .7 else f"deixa o seu time só com dano {'físico' if want else 'mágico'}" if far <= .3 else ""))
        if n >= 3 and me.front and not any(f.front for f in ours):
            out.append((6 if me.tank else 4.5, "falta uma linha de frente no seu time"))
        if n >= 3 and i in kits.ENGAGE and not has(kits.ENGAGE):
            out.append((3.5, "o seu time ainda não tem quem inicie as lutas"))
        elif n >= 3 and me.hold and not has(kits.HOLD):
            out.append((2.5, "falta controle no seu time"))
        soft, jump = has(kits.STATIC), [f.champ for f in th["team"] if f.dive]
        if i in kits.PEEL and soft and jump:
            out.append((2.5, f"protege {name(soft[0])} de {join([name(c) for c in jump[:2]])}"))
        if th["n"] >= 4 and me.tough and (th["magico"] <= .2 or th["magico"] >= .8):
            kind, wall = ("físico", kits.WALL_AD) if th["magico"] <= .2 else ("mágico", kits.WALL_AP)
            out.append(((3.5 if me.tank else 2) + (1.5 if i in wall else 0), f"eles causam quase só dano {kind}, e {'armadura' if kind == 'físico' else 'resistência mágica'} segura todos"))
        return out

    def best(self, role, foe=None, allies=(), theirs=(), taken=(), anyone=False, limit=5, deep=True):
        """Os melhores picks. allies: {rota: campeão}, ou lista quando a rota de cada um não é conhecida. theirs: o time deles, na mesma ideia.

        `anyone` olha a rota inteira e tira a sua experiência da conta: é o melhor pick mesmo que você nunca tenha encostado nele.
        `deep` faz as perguntas que demoram: quem ainda pode cair contra você e a build de verdade dos primeiros da lista. Sem ele, a lista sai na hora."""
        eng, name, svc = self.eng, self.st.champ_name, self.svc
        where = allies if isinstance(allies, dict) else {}
        mates = [c for c in (where.values() if where else allies) if c]
        lanes = {c: r for r, c in theirs.items() if c} if isinstance(theirs, dict) else svc.foes.lanes(theirs)
        them = [c for c in dict.fromkeys([*([foe] if foe else []), *lanes, *(theirs if not isinstance(theirs, dict) else ())]) if c in self.st.champs]
        spot = {a: r for r, a in where.items()}
        who_in = lambda r, a: eng.lab.lane(r).get(a) or eng.lab.lane0(r).get(a)
        # o que cada um já escolhido costuma fechar NA ROTA dele: Malphite no topo é um tanque, e no meio é um mago
        eng.gg.many([*(lambda c=c, r=r: svc.foes.usual(c, r) for c, r in [*((c, lanes.get(c)) for c in them), *((a, spot.get(a)) for a in mates if a in self.st.champs)]),
                     *(lambda r=r, n=who_in(r, a)["name"]: eng.gg.duos(r, n, role) for r, a in where.items() if r != role and who_in(r, a))])
        team = [svc.foes.read(c, lanes.get(c), 3) for c in them]
        ours = [svc.foes.read(a, spot.get(a), 3) for a in mates if a in self.st.champs]
        mean = sum(f.load for f in team) / (len(team) or 1)
        for f in team:
            f.load /= mean
        th = svc.tailor.threats(them, team=team)
        saved = set(eng.cfg["pool"].get(role, []))
        free = [c for c in eng.recommend(role, foe, "todos" if anyone else "partida")["list"] if c["champ"] not in taken]
        pool = [c for c in free if c["champ"] in saved] if saved else [c for c in free if c["own"][0] or c["here"] >= 10_000]      # o que você joga NESTA rota
        seen = [c for c in free if c["pick"] * 100 >= eng.cfg["min_pick"]]
        duo = {}                                                           # quem já está no time e com quem ele costuma vencer na sua rota
        for r, a in where.items():
            who = who_in(r, a)
            if who and r != role:
                duo[a] = (r, eng.gg.duos(r, who["name"], role))
        cards = {c["champ"]: c for c in (seen or free if anyone else pool or seen or free) if c["champ"] in self.st.champs}
        table = eng.lab.field(role, {*taken, *mates, *them}) if deep and not foe else None
        if table:                                                          # uma pergunta por rival provável responde por todos os candidatos de uma vez
            eng.gg.many([lambda f=f: eng.lab.table(role, f) for f, _ in (*table[0], *table[1])])

        def judge(champ, light):
            """A ficha inteira de um candidato nesta mesa."""
            c = cards[champ]
            me, plus, minus, versus = svc.foes.read(champ, role, 3, light=light), [], [], []
            pair, up, down = 0., [], []
            for a, (r, with_) in duo.items():
                if with_.get(champ, (0, 0))[0] >= 150:
                    x, _ = eng.lab.duo(r, a, role, champ, champ)
                    pair += clip(x * 50, 4)
                    if abs(x) >= .04:
                        (up if x > 0 else down).append(name(a))
            if up:
                plus.append((3, f"rende bem ao lado de {join(up)}"))
            if down:
                minus.append((-3, f"costuma ir mal ao lado de {join(down)}"))
            wait = 0.
            if table:                                                      # sem rival na mesa: o que muda porque alguém já saiu, e o risco de levar o pior confronto
                o = eng.lab.open(role, champ, table)
                wait = clip(500 * (o["p"] - o["base"]), 6)
                if o["freed"]:
                    many = len(o["freed"]) > 1
                    plus.append((2.2 + max(0, wait), f"{join([name(f) for f in o['freed'][:2]])}, que {'batem' if many else 'bate'} nele, já {'saíram' if many else 'saiu'} da mesa"))
                if o["worst"] and o["worst"][1] <= .475:
                    much = min(4, 1 + 80 * (.475 - o["worst"][1]))
                    wait -= much
                    minus.append((-1.5 - much, f"{name(o['worst'][0])} ainda pode cair contra você, e vence {1 - o['worst'][1]:.0%}"))
            hits, vs = 0., c["vs"] if c["vs"] and c["vs"]["n"] >= 100 else None
            for f in team:
                if f.champ == foe:                                         # contra o rival da rota tem número de verdade: vale ele
                    p = vs["wr"] - .5 if vs else 0
                    versus.append({"champ": f.champ, "lane": True, "x": round(60 * p, 1), "why": f"{vs['wr']:.1%} de vitória em {vs['n']} jogos".replace(".", ",") + (f" de Esmeralda para cima, com a força de cada um {ELOS[eng.gg.on][2]}" if eng.gg.on else "") if vs else "sem jogo suficiente no OP.GG"})
                    continue
                duo_lane = 1.5 if f.role and DUO.get(role) == f.role else 1.              # embaixo, o parceiro do seu rival também está na sua rota
                rows = [(p * duo_lane, t) for p, t in self.clash(me, f)]
                x = sum(p for p, _ in rows)
                hits += x
                top = max(rows, key=lambda r: abs(r[0]), default=None)
                versus.append({"champ": f.champ, "lane": False, "x": round(x, 1), "why": top[1] if top else ""})
                for p, t in rows:
                    if abs(p) >= 1.2:
                        (plus if p > 0 else minus).append((p, t))
            need = self.needs(me, ours, th)
            for p, t in need:
                if t and abs(p) >= 1.5:
                    (plus if p > 0 else minus).append((p, t))
            bonus = clip(hits, CLASH) + clip(sum(p for p, _ in need), NEED) + pair + wait
            why = [f"{vs['wr']:.1%} contra {name(foe)}".replace(".", ",")] if vs else []
            why += self.merge(plus, 3 - len(why))
            og, ow = c["own"]
            if not anyone:                                                 # na lista de qualquer campeão, a sua experiência fica fora da nota e também dos motivos
                if og >= 3 and ow / og < .42:                              # com menos de três partidas, o placar ainda não quer dizer nada
                    minus.append((-2.6, f"você venceu só {ow} de {og} partidas com ele {AT[role]}"))
                elif og >= 3 and ow / og >= .5:
                    why.append(f"você venceu {ow} de {og} partidas com ele {AT[role]}")
                elif c["here"] >= 10_000:
                    why.append(f"{c['mastery'] // 1000} mil pontos de maestria")
                if c["away"]:
                    minus.append((-2.3, f"você joga com ele {AT[c['away']]}, não {AT[role]}"))
            if c["guest"] and (anyone or not c["away"]):
                minus.append((-2.3, f"só {c['share']:.0%} dos jogos dele são {AT[role]}"))
            if not vs and (anyone or not why):
                why.insert(0, f"{c['wr']:.1%} {eng.lab.where()}".replace(".", ","))
            return dict(c, score=max(0, min(100, c["score"] + bonus)), why=why, but=self.merge(minus, 2), versus=versus, rules=round(bonus, 1), new=not og and not c["away"] and c["here"] < 10_000)

        order = lambda c: (-c["score"], c["rank"])
        out = sorted((judge(c, True) for c in cards), key=order)
        if deep and (team or ours):                                        # quem ficou na frente é relido pela build que faz NESTA rota, e não pela classe
            head = [c["champ"] for c in out[:limit + 6]]
            eng.gg.many([lambda c=c: svc.foes.usual(c, role) for c in head])
            out = sorted([*(judge(c, False) for c in head), *out[limit + 6:]], key=order)
        return {"list": out[:limit], "from_pool": bool(pool) and not anyone}

    def fast(self, *a, **kw):
        """(lista, se já é a inteira). A conta inteira, se tudo que ela pergunta já está guardado. Senão a rápida, na hora, para a inteira entrar por cima."""
        gg = self.eng.gg
        try:
            with gg.rush("cache"):
                return self.best(*a, **kw), True
        except Cold:
            pass
        with gg.rush("ja"):
            return self.best(*a, **dict(kw, deep=False)), False

    @staticmethod
    def merge(rows, limit):
        """Os motivos mais fortes. Dois inimigos com o mesmo motivo viram um só: "derrete Ornn e Malphite"."""
        out, used = [], []
        for p, t in sorted(rows, key=lambda x: -abs(x[0])):
            if t in used:
                continue
            used.append(t)
            for n, old in enumerate(out):
                head = join_heads(old, t)
                if head:
                    out[n] = head
                    break
            else:
                if len(out) < limit:
                    out.append(t)
        return out


HEADS = ("derrete ", "elimina ", "atrapalha os ataques básicos de ", "aguenta bem o dano de ", "quase não causa dano em ", "segura a entrada de ", "quase não sofre com o controle de ")
TAILS = ((" não tem fuga quando você entra", " não têm fuga quando você entra"), (" pula em você, que não tem fuga", " pulam em você, que não tem fuga"))


def join_heads(old, new):
    """Junta duas frases que só mudam no nome do inimigo."""
    for h in HEADS:
        if old.startswith(h) and new.startswith(h):
            tail = " em um combo" if old.endswith(" em um combo") and new.endswith(" em um combo") else ""
            names = both(old[len(h):len(old) - len(tail)], new[len(h):len(new) - len(tail)])
            return names and h + names + tail
    for one, many in TAILS:
        for end in (one, many):
            if new.endswith(one) and old.endswith(end):
                names = both(old[:-len(end)], new[:-len(one)])
                return names and names + many
    return None


def both(a, b, pair="Nunu e Willump"):
    """"Ornn e Malphite" mais "Leona" vira "Ornn, Malphite e Leona". Quatro nomes já é lista demais."""
    a = a.replace(pair, "\0")                                               # este já tem um "e" no nome
    if " e " in a:
        if "," in a:
            return None
        a = a.replace(" e ", ", ")
    return f"{a} e {b}".replace("\0", pair)
