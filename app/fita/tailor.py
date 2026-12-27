"""Build sob medida: olha inimigo por inimigo e monta os seis itens que mais rendem contra ESTE time.

0. A rota primeiro: runas, item inicial, feitiços, bota e os primeiros itens partem do que as pessoas mudam contra o SEU rival (`habit`). Do terceiro
   item em diante ele vira um inimigo como os outros.
1. Leitura (foes.py): vida, armadura e resistência que cada um deles costuma ter naquela altura, de que tipo é o dano dele,
   se vive de ataque básico, se apaga em um combo, se cura, se prende. O seu time também entra (`company`): quem aguenta na frente, de que tipo
   é o dano de vocês e quem já corta cura.
2. Conta (`power`): quanto cada item aumenta o seu dano nesses cinco e quanto aumenta o tempo que você fica de pé contra o dano
   deles. O peso de cada lado depende do que o seu campeão faz: carry vive de dano, tank vive de ficar de pé.
3. Evidência (`proof`): o que o OP.GG mostra do item nessa posição, nesse campeão e contra esse rival. Pesa mais nos primeiros
   itens, que é onde mora a combinação com as habilidades dele, e pouco depois. No tank pesa pouco desde o começo.
4. Bom senso (`useless`): item que só protege de um dano que eles não têm nem entra na lista.

A conta usa atributos de verdade, mas é um modelo: habilidade por habilidade ela não simula. A tela diz isso.
"""
import math
from collections import Counter
from types import SimpleNamespace

from .aram import helps, style
from .builds import rate
from .foes import GOLD, LEVEL, grown, join

# jeito de itemizar -> (peso do dano, peso de ficar de pé, quanto do dano é ataque básico)
FACE = {"critico": (1., .30, .85), "contato": (.95, .40, .9), "letal": (1., .30, .25), "mago": (1., .33, .04), "magoduro": (.8, .6, .1), "lutador": (.72, .72, .5), "tanque": (.2, 1., .3), "guarda": (.15, .85, .2), "apoio": (.25, .5, .08)}
FACE_NAME = {"critico": "de crítico", "contato": "de ataque rápido", "letal": "de letalidade", "mago": "de mago", "magoduro": "de mago resistente", "lutador": "de lutador", "tanque": "de tanque", "guarda": "de suporte tanque", "apoio": "de suporte"}
# em quem cada jeito gasta o dano: (tank, lutador, quem é mole). Atirador mata o que estiver na frente; assassino pula a linha de frente
AIM = {"critico": (1., 1., 1.), "contato": (1., 1., 1.), "letal": (.1, .4, 1.3), "mago": (.4, .7, 1.2), "magoduro": (.8, 1., 1.), "lutador": (.6, 1., 1.), "tanque": (.5, .8, 1.), "guarda": (.5, .8, 1.), "apoio": (.5, .8, 1.)}
SPAN = (0, .3, .23, .18, .14, .09, .06)          # quanto pesa cada momento da partida, pela quantidade de itens: ganhar a rota vale muito
TAIL = [sum(SPAN[n:]) for n in range(7)]           # e a partir de cada um
PROOF = {"tanque": (0, 1.5, 1.1, .6, .4, .35, .3), "guarda": (0, 1.5, 1.2, .7, .5, .4, .35), "lutador": (0, 1.8, 1.3, .9, .7, .6, .6)}
PROOF_ALL = (0, 2.1, 1.4, 1.05, .9, .8, .8)       # quanto a evidência pesa em cada posição
SEEN = (0, 1., .9, .6, .4, .3, .25)               # da parcela de quem faz o item, quanto vem do confronto com o rival e não da rota inteira
HABIT = (0, 2., 1.8, 1., .25, .1, 0.)             # pontos por unidade de logaritmo do que as pessoas fazem a mais (ou a menos) contra o rival: o dobro vale 0,7
CROWD = (0, 1.5, 1.3, 1.1)                         # e a parcela em si pesa mais no começo, que é quando a rota está valendo. Medido às cegas em 132 confrontos: acerta mais o que as pessoas fazem sem perder vitória
RARE = (0, .12, .08, .05)                          # abaixo dessa parcela, quase ninguém abre assim na rota, e o item perde pontos até como resposta: ele costuma ser melhor mais tarde
# Pontos por logaritmo de força. O que o item rende contra um time comum o OP.GG já mede, e melhor que esta conta: comparada com as taxas de
# vitória de verdade (tests/real.py), ela só acerta de leve quem é melhor no geral. O forte dela é a DIFERENÇA entre esse time e um time comum.
POINTS = 22
# O campeão manda no fim da build: Shen abre com Hidra e Aurora e termina de tanque, e Volibear também. Que parte do ouro dos últimos itens as pessoas gastam em aguentar ->
# (peso do dano, peso de ficar de pé) dali em diante. TURN é o quanto isso vale contra o que se espera do jeito de jogar
LEAN, TURN = ((0., 1., .3), (.15, 1., .32), (.45, .72, .72), (.75, .45, .9), (.95, .2, 1.)), .7
PLAIN, PLAIN_ALL = {"tanque": 16, "guarda": 12, "lutador": 9, "magoduro": 9, "apoio": 12}, 6
EXTRA = .10                                        # quanto rende cada mil de ouro que o item gasta em efeito em vez de atributo
MELEE_ONLY, RANGED_ONLY = {3748, 3074, 6631, 6698, 3073}, {3085}
RABADON, EDGE, GIANT = 3089, 3031, 3036
# troca dentro da mesma linha de runas, quando o time deles pede: runa -> (o que mede, quanto precisa, motivo)
SWAPS = {8017: ("duro", .55, "eles têm muita vida"), 8014: ("mole", .8, "eles caem rápido"), 8473: ("combo", .6, "segura o combo deles"), 8444: ("poke", .5, "eles desgastam você de longe"),
         8242: ("prende", .75, "eles têm muito controle"), 9105: ("prende", .85, "eles têm muito controle")}


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def seen(r, a):
    """A parcela de gente que faz isto, puxada `a` para o confronto com o seu rival."""
    return math.exp((1 - a) * math.log(max(r["share"], .0005)) + a * math.log(max(r.get("there", r["share"]), .0005)))


class Tailor:
    def __init__(self, svc):
        self.svc = svc

    st = property(lambda self: self.svc.st)
    foes = property(lambda self: self.svc.foes)

    # --- o time deles em números ----------------------------------------------------------------------
    def threats(self, theirs, foe=None, live=None, team=None):
        """Níveis de 0 a 1 de cada problema e quem traz cada um."""
        team = team if team is not None else self.foes.team(theirs, 3, foe, live)
        team = sorted(team, key=lambda f: -f.load)
        n, tot = len(team), sum(f.load for f in team) or 1
        some = lambda test: list(dict.fromkeys(f.champ for f in team if test(f)))
        who = {"cura": some(lambda f: f.heal), "escudo": some(lambda f: f.shield), "tanque": some(lambda f: f.tank), "duro": some(lambda f: f.tough), "combo": some(lambda f: f.burst),
               "prende": some(lambda f: f.hold), "basico": some(lambda f: f.swing >= .6), "critico": some(lambda f: f.crit >= 25), "fisico": some(lambda f: f.phys > .5), "magico": some(lambda f: f.magic > .5),
               "verdadeiro": some(lambda f: f.true >= .2), "derrete": some(lambda f: f.pct >= .25), "mole": some(lambda f: not f.tough), "poke": some(lambda f: f.poke)}
        # quantos trazem o problema, com quem está mais forte pesando mais, mas sem deixar um só virar três
        weigh = lambda f: clip(f.load / (tot / n), .6, 1.7) if n else 1
        count = lambda k: sum(weigh(f) for f in team if f.champ in who[k])
        heal = sum(weigh(f) * f.heal for f in team)
        magic = sum(f.load * f.magic for f in team) / tot if n else .5
        phys = sum(f.load * f.phys for f in team) / tot if n else .5
        sure = {0: 0, 1: .3, 2: .55, 3: .8}.get(n, 1)                      # com pouca gente na mesa, o tipo de dano do time ainda é chute
        return {"n": n, "who": who, "team": team, "magico": .5 + (magic / (magic + phys or 1) - .5) * sure, "cura": min(1, heal / 1.6), "escudo": min(1, count("escudo") / 2.5),
                "tanque": min(1, (count("tanque") + .45 * (count("duro") - count("tanque"))) / 2.5), "duro": min(1, count("duro") / 3), "combo": min(1, count("combo") / 2.2), "prende": min(1, count("prende") / 3.5),
                "basico": min(1, count("basico") / 2.5), "critico": min(1, count("critico") / 2), "mole": min(1, count("mole") / 4), "poke": min(1, count("poke") / 2.5), "full": n >= 3}

    # --- seu campeão --------------------------------------------------------------------------------------
    def me(self, champ, role, how):
        info = self.st.champs.get(champ, {})
        off, body, swing = FACE[how]
        cls = (info.get("tags") or ["Fighter"])[0]
        from .foes import BASE
        base = info.get("st") or BASE.get(cls, BASE["Fighter"])
        magic = {"mago": 1., "magoduro": 1., "apoio": 1., "guarda": 1.}.get(how, {"critico": .05, "letal": 0., "contato": .3 if info.get("ap") else .12}.get(how, info.get("ap", 0)))
        far = info.get("range", 0) > 250 if info.get("range") else cls in ("Marksman", "Mage", "Support")
        return SimpleNamespace(champ=champ, role=role, how=how, off=off, body=body, swing=swing, base=base, magic=magic, far=far, mana=base[10] > 0, cls=cls, cid=info.get("id", ""),
                               aim=AIM[how], proof=PROOF.get(how, PROOF_ALL), plain=PLAIN.get(how, PLAIN_ALL))

    def mates(self, champ):
        """{rota: campeão} do seu time, se este é o campeão que você confirmou, está mostrando ou está jogando agora. Só quem já confirmou. Vazio fora de uma partida."""
        now = self.svc.seats.now
        firm = now.get("firm")
        return {r: c for r, c in now["ours"].items() if c != champ and (firm is None or c in firm)} if now["me"] and now["ours"].get(now["me"]) == champ else {}

    def way(self, champ, role, t, ways, mates):
        """De que jeito jogar esta partida, entre os que o campeão usa de verdade nessa rota. Pesam: quantos fazem assim contra o seu rival, quanto isso vence, o que falta no
        seu time (alguém na frente, o outro tipo de dano) e como você costuma jogar com ele. Devolve (jeito, motivo ou None)."""
        real = [(k, x) for k, x in ways if x >= .12] or ways[:1]
        if len(real) == 1:
            return real[0][0], None
        kind = self.faces(champ)
        edge = {k: [0., 0] for k, _ in real}
        for p, r in t["paths"].items():
            if kind(p) in edge:
                edge[kind(p)][0] += r["n"] * clip(r["edge"], -2, 2)
                edge[kind(p)][1] += r["n"]
        own = Counter(kind([i for i in r["data"]["items"] if i in self.st.legendary][:3]) for r in self.svc.engine.data()["me"] if r["champ"] == champ and r["role"] == role and len([i for i in r["data"]["items"] if i in self.st.legendary]) >= 2)
        front, n = sum(f.front for f in mates), len(mates)
        magic = sum(f.load * f.magic / ((f.magic + f.phys) or 1) for f in mates) / (sum(f.load for f in mates) or 1)
        rows = []
        for k, x in real:
            me, wall, why = self.me(champ, role, k), {"tanque": 1., "guarda": 1., "lutador": .5, "magoduro": .4}.get(k, 0.), []
            v = 1.6 * math.log(x) + edge[k][0] / (edge[k][1] or 1)
            if n >= 3:
                if not front and wall:
                    v += 1.8 * wall
                    why.append((1.8 * wall, "ninguém do seu time aguenta na frente"))
                elif front >= 2:
                    v -= .9 * wall
                far = me.magic if magic <= .2 else 1 - me.magic if magic >= .8 else 0
                if far:
                    v += 1.6 * far
                    why.append((1.6 * far, f"o seu time só tem dano {'físico' if magic <= .2 else 'mágico'}"))
            if sum(own.values()) >= 3:
                v += own[k] / sum(own.values())
            rows.append((v, k, max(why)[1] if why else None))
        best = max(rows, key=lambda r: r[0])
        return best[1], best[2] if best[1] != real[0][0] else None

    def company(self, me, mates):
        """O que o seu time muda na sua build. Escreve em `me`: `same` é quanto do dano de vocês é do mesmo tipo do seu, porque é essa resistência que eles vão empilhar."""
        me.mates, me.same, me.front, me.cutters, me.alone = mates, .66, None, [], False
        if len(mates) < 2:                                                     # com um só na mesa ainda não dá para dizer nada do time
            return me
        kind = lambda f: f.magic if me.magic > .5 else f.phys
        load = sum(f.load for f in mates)
        same = (sum(f.load * kind(f) / ((f.magic + f.phys) or 1) for f in mates) + 1) / (load + 1)
        sure = min(1, len(mates) / 4)
        me.same = .66 + (same - .66) * sure
        me.front = [f.champ for f in mates if f.front]
        me.cutters = [f.champ for f in mates if any(self.st.does(i, "cura") for i in f.items[:4])]
        if len(mates) >= 3 and me.body >= .6:                                 # lutador ou tanque: alguém precisa ficar na frente, e se já tem quem fique, sobra para o dano
            me.alone = not me.front
            turn = .14 if me.alone else -.08 if len(me.front) >= 2 and me.how in ("lutador", "magoduro") else 0
            me.body, me.off = me.body * (1 + turn), me.off * (1 - turn / 2)
        return me

    def wall(self, i):
        """Que parte do ouro de um item vai em aguentar, de 0 a 1."""
        st = self.st.items.get(i, {}).get("st") or {}
        hit, hold = (sum(st.get(k, 0) * GOLD[k] for k in l) for l in (("ap", "ad", "as", "crit", "let", "arpen", "mpen", "mpenp"), ("hp", "ar", "mr", "ten")))
        return hold / (hit + hold) if hit + hold else .5

    def lean(self, champ, t, me, s, main):
        """Escreve em `me.lean` o peso do dano e o de ficar de pé em cada altura da partida. Até o terceiro item vale o jeito de jogar. Depois, o que as pessoas compram com ESTE campeão
        quando começam desse jeito. `main`: é o jeito mais comum dele aqui, e aí a lista por posição também serve."""
        kind, n, wall = self.faces(champ), 0, 0.
        me.lean = [(me.off, me.body)] * 7
        if me.how == "apoio":                                                 # item de cura não é nem dano nem corpo
            return me
        for key, r in t["deep"].items():
            order = s.best_shape(key)
            if kind(order[:3]) == me.how:
                n += r["n"] * len(order[3:])
                wall += r["n"] * sum(map(self.wall, order[3:]))
        if n < 120 and main:
            for k in (4, 5, 6):
                for i, r in t["slots"][k].items():
                    n += r["n"]
                    wall += r["n"] * self.wall(i)
        if n < 60:
            return me
        x = clip(wall / n, 0, LEAN[-1][0])
        (a, o1, b1), (b, o2, b2) = next((p, q) for p, q in zip(LEAN, LEAN[1:]) if x <= q[0])
        k = (x - a) / (b - a)
        me.lean[4:] = [(me.off + TURN * (o1 + k * (o2 - o1) - me.off), me.body + TURN * (b1 + k * (b2 - b1) - me.body))] * 3
        return me

    def gap(self, i):
        """O que o item custa além dos atributos, separado em (dano, corpo): é o tamanho do efeito dele."""
        it = self.st.items.get(i, {})
        st = it.get("st") or {}
        hit = sum(st.get(k, 0) * GOLD[k] for k in ("ap", "ad", "as", "crit", "let", "arpen", "mpen", "mpenp")) + st.get("ah", 0) * GOLD["ah"] / 2
        hold = sum(st.get(k, 0) * GOLD[k] for k in ("hp", "ar", "mr", "ten", "vamp")) + st.get("ah", 0) * GOLD["ah"] / 2
        left = clip(it.get("gold", {}).get("total", 0) - hit - hold - st.get("mana", 0) - st.get("hsp", 0) * GOLD["hsp"], 0, 1500) if i not in (RABADON, EDGE) else 0
        share = hit / (hit + hold) if hit + hold else .5
        return left * share / 1000, left * (1 - share) / 1000

    def power(self, me, items, stage, team, boots=None):
        """(dano, corpo) em logaritmo: o dano que sai nesses inimigos e o tempo que você fica de pé contra eles."""
        st, L = self.st, LEVEL[stage]
        have = [*items, *([boots] if boots else [])]
        s = self.foes.total(have)
        get = lambda k: s.get(k, 0)
        does = lambda k: any(st.does(i, k) for i in have)
        crit = min(100, get("crit")) / 100
        ap = get("ap") * (1.3 if RABADON in have else 1)
        ad = grown(me.base, 6, L) + get("ad")
        speed = me.base[8] * (1 + (me.base[9] * (L - 1) * (.7025 + .0175 * (L - 1)) + get("as")) / 100)
        swing = (ad + (.25 * ap if me.magic >= .5 else 0)) * min(2.5, speed) * (1 + crit * (.75 + (.3 if EDGE in have else 0)))
        cast = (ap + 140 + 13 * L if me.magic > .5 else get("ad") + 95 + 9 * L if me.magic < .5 or ap < 60 else ap + 140 + 13 * L) * (1 + get("ah") / 100)
        pen, mpen = 1 - min(60, get("arpen")) / 100, 1 - min(60, get("mpenp")) / 100
        if does("rasga"):                                                   # derreter resistência vale como penetração, e o time também aproveita
            pen, mpen = pen * (.82 if get("ad") else 1), mpen * (.9 if ap or not get("ad") else 1)
        melt = sum((.4 * me.swing if st.stat(i, "as") else .17 if st.stat(i, "ap") else .08) * st.force(i, "vida") for i in have if self.st.does(i, "vida") and i != GIANT)
        need, pile = 0., clip((me.same - .72) / .28, 0, 1)                    # o seu time só tem um tipo de dano: todos eles compram a resistência certa
        aims = [me.aim[0 if f.tank else 1 if f.tough else 2] * f.near for f in team]
        for f, w in zip(team, aims):
            # tank se ajusta: empilha a resistência do dano que está doendo nele
            more = 9 * stage * (.4 + .9 * me.same) if f.tank else (6 if f.tough else 3) * stage * pile
            a, m = max(0, (f.ar + more * (1 - me.magic)) * pen - get("let")), max(0, (f.mr + more * me.magic) * mpen - get("mpen"))
            x = (1 - me.magic) * 100 / (100 + a) + me.magic * 100 / (100 + m)
            # o que importa é o tempo para derrubar cada um: quem tem mais vida e resistência toma mais do seu tempo
            need += w * f.hp / (x * ((1 + .14 * clip((f.hp - 1900) / 1500, 0, 1)) if GIANT in have else 1) * (1 + melt * f.hp / 2500))
        tot = sum(aims) or 1
        off = me.swing * math.log(swing) + (1 - me.swing) * math.log(cast) - math.log(need / tot if need else 1)
        # quem bate neles
        hp, ar, mr = grown(me.base, 0, L) + get("hp"), grown(me.base, 2, L) + get("ar"), grown(me.base, 4, L) + get("mr")
        soft, slow, calm = does("ataque"), does("freia"), does("crit")
        take, phys, magic = 0., 0., 0.
        for f in team:
            a, m = max(0, ar * (1 - f.arpen / 100) - f.let), max(0, mr * (1 - f.mpenp / 100) - f.mpen)
            basic = f.swing * (.88 if soft else 1) * (.84 if slow else 1) * (1 - .22 * min(1, f.crit / 75) if calm else 1)
            x = f.phys * 100 / (100 + a) * (basic + 1 - f.swing) + f.magic * 100 / (100 + m) + f.true
            take += f.load * x * (1 - f.pct + f.pct * hp / 3000)
            phys += f.load * f.phys
            magic += f.load * f.magic
        load = sum(f.load for f in team) or 1
        body = math.log(hp) - math.log(take / load if take else 1) + .006 * get("vamp")
        # efeitos: o que o item custa além dos atributos, valendo mais quando o que ele responde existe
        for i in have:
            o, b = self.gap(i)
            it = st.items.get(i, {}).get("st") or {}
            if st.does(i, "vida"):
                o = 0                                                       # já entrou no dano por vida, ali em cima
            if it.get("ar") and not it.get("mr"):
                b *= 2 * phys / load
            elif it.get("mr") and not it.get("ar"):
                b *= 2 * magic / load
            off += EXTRA * o
            body += EXTRA * b
        return off, body

    # --- o que a conta não mede ------------------------------------------------------------------------------
    def replies(self, i, th, me):
        """[(pontos, motivo, quem)] do que o item resolve e que não é dano nem corpo: cortar cura, quebrar escudo, sumir na hora do combo..."""
        who, out, names, does = th["who"], [], lambda k, n=3: join([self.st.champ_name(c) for c in who[k][:n]]), lambda k: self.st.does(i, k)
        near = me.how in ("critico", "contato", "letal", "mago", "apoio")   # quem é mole sente mais o combo
        front = join([self.st.champ_name(c) for c in (who["tanque"] or who["duro"])[:3]])
        if me.off >= .7 and front:                                            # carry sem resposta para tank não joga
            pen = max(self.st.stat(i, "arpen"), self.st.stat(i, "mpenp"))
            if pen >= 25:
                out.append((3.4 * (th["tanque"] - .3), f"sem isso, o seu dano não passa por {front}", who["tanque"] or who["duro"]))
            if does("vida"):
                out.append((2.2 * (th["tanque"] - .3), f"o dano cresce com a vida de {front}", who["tanque"] or who["duro"]))
        if does("cura"):                                                       # se alguém do seu time já costuma trazer o corte, o seu vale menos: ele não soma
            out.append(((5.5 * th["cura"] - 1.1) * (.55 if me.cutters else 1), f"reduz a cura de {names('cura')}", who["cura"]))
        if does("escudo"):
            cut = self.st.force(i, "escudo")
            out.append((3 * th["escudo"] * cut - .9, f"{'quebra os' if cut == 1 else 'causa mais dano nos'} escudos de {names('escudo')}", who["escudo"]))
        if does("estase"):
            out.append(((3.4 if near else 1.6) * (th["combo"] - .3), f"deixa você intocável na hora do combo de {names('combo')}", who["combo"]))
        if does("segura"):
            out.append((2.2 * (th["combo"] - .3), f"escudo na hora do combo de {names('combo')}", who["combo"]))
        if does("renasce"):
            out.append((1.7 * (th["combo"] - .35), f"segunda chance contra {names('combo')}", who["combo"]))
        if does("anula"):
            k = "prende" if th["prende"] >= th["combo"] else "combo"
            out.append((1.7 * (th[k] - .4), f"anula a habilidade que começa a jogada de {names(k, 2)}", who[k][:2]))
        if does("limpa"):
            out.append((2.6 * (th["prende"] - .5), f"livra você do controle de {names('prende')}", who["prende"]))
        ten = self.st.stat(i, "ten")
        if ten >= 20:
            out.append((2.4 * (th["prende"] - .4) * min(1, ten / 30), f"encurta o controle de {names('prende')}", who["prende"]))
        return [(p, t, w) for p, t, w in out if w and abs(p) >= .1]

    def useless(self, i, th, me):
        """Por que esse item nem entra na conta desta partida. None se ele serve."""
        st, m = self.st, th["magico"]
        ar, mr = st.stat(i, "ar"), st.stat(i, "mr")
        if th["n"] >= 4:
            few = lambda k: f"só {self.st.champ_name(th['who'][k][0])} causa dano {'mágico' if k == 'magico' else 'físico'}, e pouco" if len(th["who"][k]) == 1 else f"quase nada do dano deles é {'mágico' if k == 'magico' else 'físico'}"
            if mr >= 20 and ar < 20 and m <= .16 and not (st.stat(i, "ten") >= 20 and th["prende"] >= .55) and not (st.does(i, "limpa") and th["prende"] >= .7):
                return "ninguém do time deles causa dano mágico" if not th["who"]["magico"] and m < .06 else few("magico")
            if ar >= 20 and mr < 20 and m >= .84 and not (st.does(i, "estase") and th["combo"] >= .6):
                return "ninguém do time deles causa dano físico" if not th["who"]["fisico"] and m > .94 else few("fisico")
            if st.does(i, "cura") and not th["who"]["cura"] and i != 3075:
                return "ninguém ali cura de verdade"
        if st.does(i, "rasga") and me.magic < .5 and not st.stat(i, "ad"):
            return "ele ajuda quem causa dano mágico, e o seu é físico"
        return None

    def suits(self, me, i):
        """Um item que esse campeão quase não faz ainda pode ser resposta, se for do jeito dele de jogar."""
        st = self.st
        s = lambda k: st.stat(i, k)
        if not st.items.get(i, {}).get("st") or s("mana") and not me.mana or i in MELEE_ONLY | RANGED_ONLY:
            return False
        guard = s("ar") >= 25 or s("mr") >= 25
        if helps(st, i):
            return False
        harm = s("ad") or s("ap") or s("as") or any(st.has_tag(i, t) for t in ("Damage", "SpellDamage", "AttackSpeed"))
        return {"tanque": (s("hp") or guard) and not harm and "Spellblade" not in st.family(i),
                "lutador": s("ad") >= 30 and (s("hp") >= 250 or guard or s("arpen")) and not s("crit") or guard and s("hp") >= 300 and not harm,
                "critico": s("arpen") >= 25 and s("crit") or st.does(i, "renasce") or st.does(i, "limpa") or s("ad") >= 45 and (guard or st.does(i, "segura")),
                "contato": st.does(i, "renasce") or st.does(i, "limpa") or s("as") >= 35 and guard or st.does(i, "vida") and s("as"),
                "letal": s("ad") >= 45 and (s("let") or s("arpen") or guard) and not s("crit"),
                "mago": s("ap") >= 60 and not s("as") and not s("ad"), "magoduro": s("ap") >= 55 and not s("as") and not s("ad") or guard and s("hp") >= 300 and not harm and "Spellblade" not in st.family(i),
                "guarda": (s("hp") or guard) and not harm and "Spellblade" not in st.family(i), "apoio": False}[me.how] or False

    # --- evidência ------------------------------------------------------------------------------------------------
    @staticmethod
    def common(share):
        """O que ninguém faz tem motivo, quase sempre."""
        return clip(.45 * math.log2(max(share, .001) / .1), -1.8, 1.2)

    def proof(self, t, i, slot, lift=0):
        """O que os números dizem do item nessa posição: rendimento acima da média e quanta gente faz.

        Item de resposta tem taxa ruim no geral porque só entra na partida que já está difícil. Quando a conta diz que ele
        rende aqui (`lift`), a parte negativa pesa menos."""
        here = t["slots"].get(slot, {}).get(i)
        side = max((t["slots"][n][i] for n in (slot - 1, slot + 1) if i in t["slots"].get(n, {})), key=lambda r: r["n"], default=None)
        if not here and not side:                                              # ninguém faz nessa altura: quanto mais longe de quando fazem, pior
            far = min((abs(n - slot) for n in t["slots"] if i in t["slots"][n]), default=2)
            return -1.4 - .35 * far
        share = max(seen(here, SEEN[slot]) if here else 0, seen(side, SEEN[slot]) * ((.25 if slot < 3 else .6) if here else .3) if side else 0)      # no começo a ordem é parte da build
        edge = min((here or side)["edge"], 2.)                                 # item de quem já está ganhando (Anjo Guardião) tem taxa inflada
        return (edge * .3 if edge < 0 and lift >= .8 else edge) + self.common(share) * (CROWD[slot] if slot < len(CROWD) else 1)

    @staticmethod
    def odd(rows, i, slot):
        """Quantos pontos o item perde por quase ninguém fazer ele tão cedo nessa rota. O começo é o que o seu campeão precisa para funcionar: Malzahar contra Zed faz Zhonya, mas depois da Tocha."""
        if slot >= len(RARE) or sum(r["n"] for r in rows.values()) < 300:
            return 0.
        r = rows.get(i)
        return min(6., 2.5 * max(0., math.log2(RARE[slot] / max(seen(r, .6) if r else 0, RARE[slot] / 16))))

    @staticmethod
    def habit(rows, i, slot):
        """Quantos pontos o item ganha ou perde pelo que as pessoas mudam contra o seu rival. É a parte da build que mais segue a rota."""
        r = rows.get(i)
        return HABIT[slot] * clip(r["turn"], -1.6, 1.6) if r else 0.

    def pool(self, d, t, me, th, shop=None):
        """Os itens que podem entrar: os que o campeão já faz e os que respondem a um problema e são do jeito dele."""
        seen = {i for n in t["slots"] for i, r in t["slots"][n].items() if r["n"] >= 10 and r["share"] >= .004} | {i for i, r in t["last"].items() if r["n"] >= 20 and i in self.st.legendary}
        like = {i for i in self.st.legendary if i not in seen and self.suits(me, i)}
        out = {i for i in seen | like if self.st.ranked(i) and self.st.sold(i, shop)}
        if max(b for _, b in me.lean) < .5:                                    # carry não compra item sem dano nenhum
            out = {i for i in out if any(self.st.stat(i, k) for k in ("ad", "ap", "as", "crit"))} or out
        fine = {i for i in out if not self.useless(i, th, me)}
        return fine if len(fine) >= 6 else out

    @staticmethod
    def waste(crit, total):
        """Crítico acima de 100% é ouro jogado fora."""
        return .06 * max(0, min(crit, total - 100))

    name_of = staticmethod(FACE_NAME.get)

    # --- a montagem -----------------------------------------------------------------------------------------------------
    def faces(self, champ):
        """Uma função que diz que jeito de jogar é um conjunto de itens neste campeão. Leona faz item de suporte, mas vive de ficar de pé."""
        cls = (self.st.champs.get(champ, {}).get("tags") or [""])[0]
        return lambda k: "guarda" if (f := style(self.st, champ, k)) == "apoio" and cls in ("Tank", "Fighter") else f

    def styles(self, t, champ):
        """Os jeitos de itemizar que esse campeão usa de verdade: [(jeito, fração)], do mais comum para o menos."""
        c, kind = Counter(), self.faces(champ)
        for k, r in t["paths"].items():
            c[kind(k)] += r["there"]                                           # contra o seu rival, se ele já está na mesa
        if not c:
            top = sorted(t["slots"][1], key=lambda i: -t["slots"][1][i]["n"])[:3] or sorted(t["last"], key=lambda i: -t["last"][i]["n"])[:3]
            c[kind(top)] = 1
        tot = sum(c.values())
        return [(k, n / tot) for k, n in c.most_common()]

    def table(self, champ, role, enemy=None, theirs=(), live=None, have=(), how=None, ours=None, shop=None):
        """A mesa posta para uma conta: números do OP.GG, leitura de cada inimigo em cada altura da partida e os itens que podem entrar. None se falta dado."""
        b, theirs = self.svc.builds, [c for c in (theirs.values() if isinstance(theirs, dict) else theirs) if c]
        if enemy and enemy not in theirs:
            theirs = [enemy, *theirs]
        given = [c for c in theirs if c in self.st.champs]
        theirs = list(dict.fromkeys(given))
        d = b.data(champ, role, enemy)
        if not d or not d["sum"].runes or not theirs:
            return None
        t = b.tables(d)
        ways, mates = self.styles(t, champ), [self.foes.read(c, r, 3) for r, c in (self.mates(champ).items() if ours is None else ours.items() if isinstance(ours, dict) else ours) if c in self.st.champs]
        how, turn = (how, None) if how in FACE else self.way(champ, role, t, ways, mates)
        me, lanes = self.lean(champ, t, self.company(self.me(champ, role, how), mates), d["sum"], bool(ways) and how == ways[0][0]), self.foes.lanes(theirs)
        teams = [None, *(self.foes.team(theirs, n, enemy, live, lanes, role) for n in range(1, 7))]
        if len(given) > len(theirs):                                           # Todos por Um: cinco iguais pesam como cinco
            teams = [None, *([f for c in given for f in x if f.champ == c] for x in teams[1:])]
        if len(given) < 5:                                                     # quem ainda não apareceu conta como gente comum
            teams = [None, *(x + self.crowd(n, 5 - len(given), lanes) for n, x in enumerate(teams[1:], 1))]
        th = self.threats(theirs, enemy, live, [f for f in teams[3] if f.champ])
        have = [i for i in dict.fromkeys(self.st.shop(x) for x in have) if i in self.st.legendary][:6]
        known = d["duel"].n if d["duel"] else 0                                # com muito jogo contra o rival, o que as pessoas fazem vale mais que a regra escrita à mão
        return SimpleNamespace(d=d, t=t, me=me, th=th, teams=teams, pool=self.pool(d, t, me, th, shop) | set(have), have=have, memo={}, ways=ways, how=how, turn=turn, enemy=enemy, theirs=theirs,
                               paths=[(set(k), r["n"]) for k, r in [*t["paths"].items(), *t["deep"].items()]], total=sum(r["n"] for r in t["paths"].values()) or 1, boots=None, reply={},
                               usual=max(t["paths"], key=lambda k: t["paths"][k]["n"], default=None),
                               push={"JUNGLE": .4, "BOTTOM": .6, "UTILITY": .6}.get(role, 1.) * (1 - .7 * known / (known + 800)), crowd=[None, *(self.crowd(n, 5, {}) for n in range(1, 7))])

    def build(self, champ, role, enemy=None, theirs=(), live=None, have=(), how=None, ours=None, shop=None):
        """A opção "sob medida". `have`: itens que já estão na mochila e que a build tem que aceitar. `how`: um jeito de jogar que você pediu.
        `ours`: {rota: campeão} do seu time, ou [(rota ou None, campeão)] onde ninguém tem rota. Sem dizer, vale o time da partida que está aberta.
        `shop`: o mapa da loja, quando não é o Rift."""
        w = self.table(champ, role, enemy, theirs, live, have, how, ours, shop)
        if not w:
            return None
        b, d, t, s, th = self.svc.builds, w.d, w.t, w.d["sum"], w.th
        w.boots = self.shoes(w, [])
        pick = self.climb(w, self.greedy(w))
        w.boots = self.shoes(w, pick)
        pick = self.climb(w, pick)
        rk, page, rune_why = self.runes(t, s, b, pick, th, enemy)
        later = []
        for n in range(3, 6):                                                  # em cada posição, a escolha e duas reservas com o motivo delas
            keep = pick[:n]
            rest = sorted((i for i in w.pool if i not in pick and not self.st.clash(i, keep)), key=lambda i: -self.step(w, keep, i, n + 1))[:2]
            row = [*pick[n:n + 1], *rest]
            if row:
                later.append([dict(self.line(t, i, n + 1), id=i, why=self.reason(w, [*keep, i], n + 1, i)) for i in row])
        o = b.option(d, "medida", "medida", "Sob medida", self.headline(th, enemy), rk, w.usual)
        o.update(items=pick[:3], full=pick, later=later, page=page, rune_why=rune_why, against=w.theirs, **self.told(w, pick))
        return o

    def told(self, w, pick):
        """Tudo que se conta de uma lista de itens contra esses inimigos: motivo de cada um, campeão por campeão e o que ficou de fora."""
        t, key = w.t, tuple(sorted(pick[:3]))
        why = {i: self.reason(w, pick, n, i) for n, i in enumerate(pick, 1)}
        out = {"why": why, "path": rate(t["paths"][key]) if key in t["paths"] else None, "how": w.how, "how_name": FACE_NAME[w.how], "turn": w.turn, "ways": [[k, FACE_NAME[k]] for k, share in w.ways if share >= .12][:3],
               "foes": self.sheet(w, pick, w.enemy), "out": self.left_out(w, pick, w.usual), "swap": [i for i in pick[:3] if w.usual and i not in w.usual],
               "threats": {k: round(w.th[k], 2) for k in ("magico", "cura", "escudo", "tanque", "combo", "prende", "basico", "critico", "mole")}}
        if w.boots:
            why[w.boots] = self.reason(w, pick, 0, w.boots)
            out["boots"] = w.boots
        return out

    def crowd(self, stage, n, lanes):
        """Gente comum no lugar de quem ainda não apareceu: um lutador, um mago, um atirador, um tank e um suporte, na média das rotas que faltam."""
        from .foes import BASE, LOAD, SWING, TYPICAL
        out, L = [], LEVEL[stage]
        spots = [("TOP", "Fighter"), ("MIDDLE", "Mage"), ("BOTTOM", "Marksman"), ("JUNGLE", "Fighter"), ("UTILITY", "Support")]
        for role, cls in [x for x in spots if x[0] not in lanes.values()][:n]:
            add, base = TYPICAL[cls], BASE[cls]
            magic = {"Mage": 1., "Support": .8, "Fighter": .25}.get(cls, 0.)
            out.append(SimpleNamespace(champ=None, role=role, cls=cls, rival=False, load=.8 * LOAD[cls], hp=grown(base, 0, L) + stage * add.get("hp", 0), ar=grown(base, 2, L) + stage * add.get("ar", 0), mr=grown(base, 4, L) + stage * add.get("mr", 0) + 10,
                                       phys=1 - magic, magic=magic, true=0, swing=SWING[cls], near=1., pct=0, let=0, arpen=0, mpen=0, mpenp=0, crit=25 * stage if cls == "Marksman" else 0, tough=cls in ("Tank", "Fighter"), tank=False))
        return out

    def worth(self, w, items, stage, plain=False):
        """Dano e corpo juntos, com o peso do seu jeito de jogar. `plain` mede contra um time comum em vez deste."""
        key = (frozenset(items), stage, w.boots, plain)
        if key not in w.memo:
            o, b = self.power(w.me, items, stage, w.crowd[stage] if plain else w.teams[stage], w.boots if stage >= 2 else None)
            # contra quem apaga, até carry precisa de corpo
            hit, stand = w.me.lean[stage]
            w.memo[key] = hit * o + (stand + (.12 * w.th["combo"] if stand < .5 else 0)) * b
        return w.memo[key]

    def strength(self, w, items, stage):
        """Em pontos: um pouco do que rende no geral e muito do que rende a mais contra estes cinco."""
        return POINTS * self.worth(w, items, stage) - (POINTS - w.me.plain) * self.worth(w, items, stage, True)

    def extra(self, w, keep, i, slot):
        """Quantos pontos o item rende a mais (ou a menos) contra esse time do que contra um time comum."""
        new = [*keep, i]
        return POINTS * (self.worth(w, new, slot) - self.worth(w, keep, slot) - self.worth(w, new, slot, True) + self.worth(w, keep, slot, True))

    def answer(self, w, i):
        if i not in w.reply:
            w.reply[i] = self.replies(i, w.th, w.me)
        return sum(p for p, _, _ in w.reply[i])

    def lane(self, w, i, slot):
        """Item de começo que serve contra o rival da rota ganha um empurrão. Do terceiro em diante, a rota já acabou."""
        f = next((f for f in w.teams[slot] if f.rival), None) if slot in (1, 2) else None
        if not f:
            return 0
        me, x, stat, does = w.me, 0., lambda k: self.st.stat(i, k), lambda k: self.st.does(i, k)
        if stat("ar") >= 20 and f.phys >= .6 or stat("mr") >= 20 and f.magic >= .6:
            x += 2.4 * me.body
        if does("cura") and f.heal == 1:
            x += 1.4
        if f.burst and me.body < .5 and (does("estase") or does("segura")):
            x += .8
        if f.tough and me.off >= .7 and (does("vida") or does("rasga") and (me.magic >= .5) == (not stat("ad")) or max(stat("arpen"), stat("mpenp")) >= 25):
            x += 1.3
        if f.swing >= .6 and (does("freia") or does("ataque")):
            x += .8
        return x * (1 if slot == 1 else .5) * w.push

    def join_up(self, w, keep, i):
        """Essa combinação existe de verdade? Mede em quantos caminhos jogados esses itens aparecem juntos."""
        want = {*keep, i}
        n = sum(n for k, n in w.paths if want <= k)
        return .4 * clip(math.log2((n / w.total + .003) / .05), -2.5, 2.5)

    def own(self, w, keep, i, slot):
        """O que o item vale fora da conta de dano e corpo: evidência, combinação, resposta e preço."""
        a = self.answer(w, i)
        l = self.lane(w, i, slot) + self.habit(w.t["slots"].get(slot, {}), i, slot)
        lift = a + l + self.extra(w, keep, i, slot)
        x = w.me.proof[slot] * self.proof(w.t, i, slot, lift) + a + l - self.odd(w.t["slots"].get(slot, {}), i, slot) + .9 * (3000 - self.st.items[i]["gold"]["total"]) / 1000
        if slot in (2, 3):
            x += (.5 if w.me.how == "tanque" else 1.) * self.join_up(w, keep, i)
        if self.st.stat(i, "crit"):
            x -= self.waste(self.st.stat(i, "crit"), sum(self.st.stat(k, "crit") for k in [*keep, i]))
        return x + (30 if i in w.have else 0)

    def step(self, w, keep, i, slot):
        """Vale a pena esse item agora?"""
        return self.own(w, keep, i, slot) + self.strength(w, [*keep, i], slot) - self.strength(w, keep, slot)

    def greedy(self, w):
        pick = []
        while len(pick) < 6:
            left = [i for i in w.have if i not in pick and not self.st.clash(i, pick)]      # o que já está na mochila entra primeiro
            row = left or [i for i in w.pool if i not in pick and not self.st.clash(i, pick)]
            if not row:
                break
            pick.append(max(row, key=lambda i: (self.step(w, pick, i, len(pick) + 1), -i)))
        return pick

    def score(self, w, pick):
        """A partida inteira: o que cada item traz, pelo tempo em que ele está com você."""
        x = 0.
        for n, i in enumerate(pick, 1):
            x += TAIL[n] * self.own(w, pick[:n - 1], i, n) + SPAN[n] * self.strength(w, pick[:n], n)
        return x

    def climb(self, w, pick):
        """Troca item por item e de ordem enquanto a partida inteira melhorar: o melhor de cada passo nem sempre dá a melhor build."""
        best, fixed = self.score(w, pick), sum(i in w.have for i in pick)
        for _ in range(4):
            top = (best + .15, None)
            for n in range(fixed, len(pick)):
                rest = pick[:n] + pick[n + 1:]
                for i in w.pool:
                    if i in pick or self.st.clash(i, rest):
                        continue
                    new = pick[:n] + [i] + pick[n + 1:]
                    top = max(top, (self.score(w, new), new), key=lambda x: x[0])
            for n in range(fixed, len(pick) - 1):
                new = pick[:n] + [pick[n + 1], pick[n]] + pick[n + 2:]
                top = max(top, (self.score(w, new), new), key=lambda x: x[0])
            if top[1] is None:
                break
            best, pick = top
        return pick

    def shoes(self, w, pick):
        """A bota: evidência mais a mesma conta, no meio da partida."""
        rows = {i: r for i, r in w.t["boots"].items() if r["share"] >= .05 or i in (3047, 3111) and not (i == 3047 and w.me.how == "mago" and r["share"] < .01)}
        rows = {i: r for i, r in rows.items() if not self.useless(i, w.th, w.me)} or rows
        for i in (3047, 3111):                                                 # as duas de defesa servem para qualquer um que apanhe
            if i in self.st.items and i not in rows and not self.useless(i, w.th, w.me) and w.me.body >= .5:
                rows[i] = {"share": .01, "edge": 0, "n": 0}
        if not rows:
            return None
        was, top = w.boots, max(r["share"] for r in rows.values())
        def value(i):
            w.boots = i
            gain = (self.strength(w, pick[:1], 2) + self.strength(w, pick[:3], 4)) / 2      # compra cedo, na rota, e fica até o fim
            r = rows[i]
            a = self.answer(w, i)
            return gain + a + .8 * ((r["edge"] * .3 if r["edge"] < 0 and a >= .5 else r["edge"]) + self.common(seen(r, .7))) + 1.1 * clip(r.get("turn", 0), -1.6, 1.6) + .35 * (r["share"] == top)
        best = max(rows, key=lambda i: (value(i), -i))
        w.boots = was
        return best

    # --- respostas prontas -------------------------------------------------------------------------------------------------------
    def spare(self, champ, role, enemy, theirs, full=(), limit=3, how=None, ours=None, shop=None):
        """"Se Zed ficar forte: Zhonya". Para cada inimigo, a conta é refeita com ele bem na frente dos outros, e fica o item que mais ganha valor com isso
        e que responde a ele. Sai só da composição, antes do jogo: nada do que acontece na partida muda esta lista. [{champs, item, why, plan}]"""
        st, calm = self.st, self.table(champ, role, enemy, theirs, how=how, ours=ours, shop=shop)
        if not calm or len(calm.theirs) < 3:
            return []
        full = [i for i in full if i in st.legendary] or self.climb(calm, self.greedy(calm))
        keep, before, seen = full[:2], {}, []                                             # quando alguém dispara, você costuma ter dois itens: a resposta é o próximo
        calm.boots = self.shoes(calm, keep)
        for f in (f for f in calm.teams[3] if f.champ):
            c, name = f.champ, st.champ_name(f.champ)
            w = self.table(champ, role, enemy, theirs, {x: 9000 if x == c else 3000 for x in calm.theirs}, how=how, ours=ours, shop=shop)
            w.boots = calm.boots
            for i in w.pool:
                if i in keep or st.clash(i, keep):
                    continue
                wall = "físico" if st.stat(i, "ar") >= 20 and f.phys >= .5 else "mágico" if st.stat(i, "mr") >= 20 and f.magic >= .5 else None
                hits = []
                for p, t, who in self.parts(w, keep, i, 3):                    # só o que responde a ele mesmo. Alvo sem resistência não é ameaça, é presente
                    t = t.split(" (")[0]
                    said = name in t and "causa" not in t and "segura" not in t
                    if p >= .4 and c in who[:3] and "quase não têm" not in t and (said or wall and ("causa" in t or "segura" in t)):
                        hits.append((said, p, t if said else f"segura o dano {wall} de {name}"))
                if hits:
                    if i not in before:
                        before[i] = self.step(calm, keep, i, 3)
                    seen.append((c, i, f.load / f.near, self.step(w, keep, i, 3), before[i], hits))
        out = []
        for floor in (.9, .4):                                                 # primeiro só o que responde de verdade. Se não der duas, vale o que ajuda
            found, also, best = {}, [], {}
            for c, i, share, now, was, hits in seen:
                good = [h for h in hits if h[1] >= floor]
                if good:
                    _, p, why = max(good)
                    gain = (now - was + .3 * min(3, p)) * share
                    also.append((gain, c, why, i))
                    x = now + 2 * (now - was) + .4 * min(3, p), i, gain, why
                    best[c] = max(best.get(c, x), x)
            for c, (_, i, gain, why) in best.items():
                found.setdefault(i, []).append((gain, c, why))
            rank = sorted(((max(l), i, l) for i, l in found.items()), key=lambda x: -x[0][0])
            out = [x for n, x in enumerate(rank) if x[0][0] >= (.2 if n < 2 else max(.4, .25 * rank[0][0][0]))][:limit]            # duas sempre que der, e a terceira só se pesar
            out = [{"champs": [c for v, c, _ in sorted(l, reverse=True) if v >= .6 * top[0]][:2], "item": i, "why": top[2]} for top, i, l in out]
            if len(out) == 1:                                                  # a mesma resposta serviu para todo mundo: a segunda é a melhor de outro item, para quem ainda não apareceu
                more = sorted((x for x in also if x[3] != out[0]["item"] and x[0] > .2), key=lambda x: (x[1] in out[0]["champs"], -x[0]))
                out += [{"champs": [c], "item": i, "why": why} for v, c, why, i in more if floor < .9 or c not in out[0]["champs"]][:1]
            if len(out) > 1:
                break
        return [dict(x, plan=full.index(x["item"]) + 1 if x["item"] in full else 0) for x in out]

    # --- runas ---------------------------------------------------------------------------------------------------------------
    def runes(self, t, s, b, pick, th, enemy):
        """A página: a que mais rende entre as jogadas de verdade e que combina com os itens. Depois troca, na mesma linha, o que o time deles pede."""
        runes = {k: r for k, r in t["runes"].items() if r["n"] >= max(25, .03 * sum(x["n"] for x in t["runes"].values()))} or t["runes"]
        def suits(k):
            return sum(.7 * (th.get(SWAPS[r][0], 0) - SWAPS[r][1]) for r in (*k[1], *k[3]) if r in SWAPS)
        rk = max(runes, key=lambda k: runes[k]["edge"] + self.common(seen(runes[k], .9)) + .8 * clip(runes[k]["turn"], -1.6, 1.6) - (0 if b.fits(k, pick[:3]) else 1.5) + suits(k))
        page, told = [list(x) for x in s.best_shape(rk)], None
        row = lambda r: (self.st.runes.get(r, {}).get("tree"), self.st.runes.get(r, {}).get("row"))
        taken = {r for x in page for r in x[1:]}
        for new, (k, need, text) in SWAPS.items():
            if told or new in taken or new not in self.st.runes or th.get(k, 0) < need + .15:
                continue
            for x in page:
                for n, old in enumerate(x[1:], 1):
                    if row(old) == row(new) and old in SWAPS and th.get(SWAPS[old][0], 0) < SWAPS[old][1] - .1:
                        x[n], told = new, f"{self.st.runes[new]['name']} no lugar de {self.st.runes[old]['name']}, porque {text}"
        r, same = runes[rk], [x for k, x in t["runes"].items() if k[1][0] == rk[1][0]]
        base = "a melhor taxa entre as páginas com muitos jogos" if r["edge"] >= .5 else "a página mais segura para esse confronto" if enemy else "a página mais segura"
        tot = sum(x["vn"] for x in t["runes"].values())
        here, usual = sum(x["vn"] for x in same) / (tot or 1), sum(x["usual"] for x in same)
        if enemy and tot >= 200 and here >= .1 and here >= 1.2 * usual:                  # a runa principal também muda com o rival
            base = f"{here:.0%} vão de {self.st.runes.get(rk[1][0], {}).get('name', 'outra runa')} contra {self.st.champ_name(enemy)} ({self.elsewhere(usual)})"
        return rk, page, f"{base}, com {told}" if told else base

    # --- em palavras -------------------------------------------------------------------------------------------------------------
    def line(self, t, i, slot):
        r = t["slots"].get(slot, {}).get(i) or t["last"].get(i)
        return rate(r) if r else {"n": 0, "wr": None, "vs": None}

    def parts(self, w, keep, i, stage, lane=False):
        """De onde vem o valor do item aqui, inimigo por inimigo: [(pontos, motivo, quem)]. `lane`: item de começo, o rival da rota vem primeiro."""
        st, me, team = self.st, w.me, [f for f in w.teams[stage] if f.champ]
        hit, stand = me.lean[stage]
        rival = next((f for f in team if f.rival), None) if lane else None
        name = lambda l, n=3: join([st.champ_name(f.champ) for f in l[:n]])
        late = {f.champ: f for f in w.teams[4] if f.champ}                     # o número que vai no texto é o mesmo da ficha: com quatro itens
        out = [x for x in (w.reply.get(i) or self.replies(i, w.th, me)) if x[0] >= .4]
        load = sum(f.load for f in w.teams[stage]) or 1
        ar, mr = st.stat(i, "ar"), st.stat(i, "mr")
        num = lambda v: f"{round(v, -2):,.0f}".replace(",", ".")
        for amount, k, word in ((ar, "phys", "físico"), (mr, "magic", "mágico")):
            if amount >= 20:
                rows = sorted((f for f in team if getattr(f, k) >= .5), key=lambda f: -f.load * getattr(f, k))
                share = sum(f.load * getattr(f, k) for f in w.teams[stage]) / load
                if rows:
                    many = len([f for f in team if getattr(f, k) >= .5])
                    text = f"{('os cinco causam' if many == 5 else 'os quatro causam') if many == len(team) >= 4 else f'{many} de {len(team)} causam' if many >= 3 and len(team) >= 4 else name(rows) + (' causam' if len(rows[:3]) > 1 else ' causa')} dano {word}"
                    if rival in rows:
                        rest = [f for f in rows if f is not rival]
                        text = f"segura {st.champ_name(rival.champ)} na rota, que causa dano {word}" + (f", como mais {len(rest)} do time deles" if len(rest) >= 2 else "")
                        rows = [rival, *rest]
                    out.append((6 * share * amount / 50 * stand + 4 * (rival in rows) * min(1, stand / .6), text, [f.champ for f in rows]))
        answered = any("não passa por" in t for _, t, _ in out)
        if (max(st.stat(i, "arpen"), st.stat(i, "mpenp")) >= 25 or st.does(i, "rasga")) and hit >= .5:
            k = "mr" if st.stat(i, "mpenp") and (me.magic >= .5 or not st.stat(i, "arpen")) or st.does(i, "rasga") and not st.stat(i, "ad") else "ar"
            wall = sorted((f for f in team if getattr(f, k) >= (110 if k == "ar" else 80)), key=lambda f: -getattr(f, k))
            if wall:
                word = "armadura" if k == "ar" else "resistência mágica"
                text = f"{st.champ_name(wall[0].champ)} chega a uns {round(getattr(late[wall[0].champ], k), -1):.0f}"
                out = [(p + 2, f"{t} ({text} de {word})", q) if "não passa por" in t else (p, t, q) for p, t, q in out]
                if not answered:
                    out.append((2.2 * len(wall) + .02 * (getattr(wall[0], k) - 100), f"{'ignora parte da' if max(st.stat(i, 'arpen'), st.stat(i, 'mpenp')) >= 25 else 'reduz a'} {word} deles ({text})", [f.champ for f in wall[:3]]))
        if st.does(i, "vida") and hit >= .5 and not any("cresce com a vida" in t for _, t, _ in out):
            wall = sorted((f for f in team if f.hp >= 3000), key=lambda f: -f.hp)
            if wall:
                out.append((1.8 * len(wall), f"o dano cresce com a vida deles ({st.champ_name(wall[0].champ)} chega a {num(late[wall[0].champ].hp)})", [f.champ for f in wall[:3]]))
        if st.does(i, "freia") or st.does(i, "ataque"):
            rows = [f for f in sorted(team, key=lambda f: -f.load) if f.swing >= .6]
            if rows:
                out.append((1.4 * len(rows), f"enfraquece os ataques básicos de {name(rows)}", [f.champ for f in rows[:3]]))
        if st.does(i, "crit"):
            rows = [f for f in sorted(team, key=lambda f: -f.load) if f.crit >= 25]
            if rows:
                out.append((1.5 * len(rows), f"reduz os acertos críticos de {name(rows)}", [f.champ for f in rows[:3]]))
        if st.stat(i, "hp") >= 500 and stand >= .6 and ar < 20 and mr < 20:
            rows = [f for f in team if f.true >= .2]
            if rows:
                out.append((1.2 * len(rows), f"a vida segura o dano verdadeiro de {name(rows)}, que ignora armadura", [f.champ for f in rows]))
        if me.alone and (ar >= 20 or mr >= 20 or st.stat(i, "hp") >= 450):
            out.append((1.3, "ninguém do seu time aguenta na frente além de você", []))
        if len(me.mates) >= 3 and me.same >= .88 and max(st.stat(i, "arpen"), st.stat(i, "mpenp")) >= 25:
            out.append((1.6, f"o seu time só causa dano {'mágico' if me.magic > .5 else 'físico'}, e eles vão comprar {'resistência mágica' if me.magic > .5 else 'armadura'}", []))
        if (st.stat(i, "let") >= 10 or st.stat(i, "mpen") >= 10) and len(w.th["who"]["mole"]) >= 3:
            out.append((.5 * len(w.th["who"]["mole"]), f"{len(w.th['who']['mole'])} deles quase não têm resistência", w.th["who"]["mole"][:3]))
        return sorted(out, key=lambda x: -x[0])

    def custom(self, w, i, slot):
        """O que as pessoas fazem com este item contra o seu rival, quando é bem mais do que contra os outros. É a prova de que ele é da rota."""
        rows = w.t["boots"] if not slot else w.t["slots"].get(slot, {})
        r, tot = rows.get(i), sum(x["vn"] for x in rows.values())
        if not r or tot < 200 or r["turn"] < .2 or r["vn"] < .05 * tot:
            return None
        here, usual = r["vn"] / tot, r["usual"]
        return f"{here:.0%} fazem {'' if not slot else f'como {slot}º item '}contra {self.st.champ_name(w.enemy)} ({self.elsewhere(usual)})" if here >= 1.25 * usual else None

    @staticmethod
    def elsewhere(usual):
        return "contra os outros rivais, " + ("quase ninguém" if usual < .015 else f"{usual:.0%}")

    def reason(self, w, pick, slot, i):
        """O motivo de um item, com nome de quem ele responde. `slot` 0 é a bota."""
        keep, stage = pick[:slot - 1] if slot else pick[:2], slot or 3
        good, told, own = [], set(), self.custom(w, i, slot) if slot < 4 else None
        for p, text, who in self.parts(w, keep, i, stage, slot in (1, 2)):
            if p >= .9 and text not in told and len(good) < (1 if own else 2):
                good.append(text)
                told.add(text)
        if own:
            good.append(own)
        if i in w.have:
            return "já está com você" + (f", e {good[0]}" if good else "")
        r = (w.t["boots"].get(i) if not slot else w.t["slots"].get(slot, {}).get(i)) or {}
        n = lambda v: f"{v:,}".replace(",", ".")
        if len(good) < 2 and slot in (1, 2) and r.get("share", 0) >= .3:
            good.append(f"{r['share']:.0%} de quem joga com ele {'começa por este' if slot == 1 else 'faz este em segundo'}")
        elif len(good) < 2 and r.get("n", 0) >= 60 and r["edge"] >= .35:
            more = f"{r['edge']:.1f}".replace(".", ",")
            good.append(f"rende {more} {'ponto' if r['edge'] < 1.95 else 'pontos'} acima da média {'das botas' if not slot else f'do {slot}º item'} ({n(r['n'])} jogos)")
        if good:
            return join(good, ", e ")
        if not slot:
            return "a que mais rende aqui, e nada no time deles pede outra"
        plus = next((text for k, text in (("renasce", "dá uma segunda chance na luta"), ("limpa", "livra você de controle"), ("estase", "deixa você intocável por um instante quando pulam em você"), ("segura", "dá um escudo quando a sua vida cai"), ("anula", "bloqueia uma habilidade")) if self.st.does(i, k)), None)
        if plus:
            return plus
        o1, b1 = self.power(w.me, [*keep, i], stage, w.teams[stage], w.boots)
        o0, b0 = self.power(w.me, keep, stage, w.teams[stage], w.boots)
        up, (hit, stand) = lambda x: f"{100 * (math.exp(x) - 1):.0f}%", w.me.lean[stage]
        return f"aumenta em cerca de {up(o1 - o0)} o seu dano contra eles" if hit * (o1 - o0) >= stand * (b1 - b0) else f"faz você durar cerca de {up(b1 - b0)} a mais contra eles"

    def sheet(self, w, pick, enemy):
        """Campeão por campeão: o que cada um traz e quais dos seus itens respondem."""
        out, items = [], [*pick, *([w.boots] if w.boots else [])]
        hits = {i: self.parts(w, [x for x in pick if x != i][:3], i, 4) for i in items}
        for f in sorted((f for f in w.teams[4] if f.champ), key=lambda f: ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY").index(f.role) if f.role else 9):
            rows = sorted(((sum(p for p, _, who in hits[i] if f.champ in who), i) for i in items), reverse=True)
            out.append({"champ": f.champ, "role": f.role, "lane": f.champ == enemy, "says": self.foes.says(f), "hp": round(f.hp), "ar": round(f.ar), "mr": round(f.mr), "known": f.known,
                        "items": f.items[:3], "answer": [i for p, i in rows if p >= .9][:3]})
        return out

    def left_out(self, w, pick, usual):
        """O que quase todo mundo faria e aqui ficou de fora, com o motivo."""
        t, want = w.t, Counter()
        for i in usual or ():
            want[i] += 1
        for n in (1, 2, 3, 4):
            for i, r in t["slots"][n].items():
                if r["share"] >= .2:
                    want[i] += r["share"]
        for i, r in t["boots"].items():
            if r["share"] >= .25:
                want[i] += r["share"]
        out = []
        for i, _ in want.most_common():
            if i in pick or i == w.boots or i not in self.st.items:
                continue
            text = self.useless(i, w.th, w.me)
            if not text:
                clash = next((x for x in pick if self.st.family(i) & self.st.family(x)), None)
                slot = max((n for n in t["slots"] if i in t["slots"][n]), key=lambda n: t["slots"][n][i]["share"], default=3)
                diff = self.extra(w, [], i, slot) if i not in self.st.boots else 0
                text = f"não pode ser comprado junto com {self.st.item_name(clash)}" if clash else self.weak(w, i) or ("contra esse time ele rende menos que o normal" if diff <= -.4 else "outros itens rendem mais contra esses cinco" if w.th["n"] >= 5 else "outros itens rendem mais contra quem já apareceu")
            out.append({"id": i, "why": text})
        return out[:3]

    def weak(self, w, i):
        """Um motivo concreto para um item popular render menos aqui."""
        st, th, m = self.st, w.th, w.th["magico"]
        if st.stat(i, "mr") >= 20 and st.stat(i, "ar") >= 20 and not .25 < m < .75 and w.me.body >= .6:
            return f"metade da proteção dele é contra dano {'mágico' if m <= .25 else 'físico'}, que eles quase não têm"
        if st.stat(i, "mr") >= 20 and st.stat(i, "ar") < 20 and m <= .35:
            return f"só {round(100 * m)}% do dano deles é mágico"
        if st.stat(i, "ar") >= 20 and st.stat(i, "mr") < 20 and m >= .65:
            return f"só {round(100 * (1 - m))}% do dano deles é físico"
        if (st.stat(i, "let") >= 10 or st.stat(i, "mpen") >= 10) and th["tanque"] >= .5:
            return f"penetração fixa quase não faz diferença contra {join([st.champ_name(c) for c in (th['who']['tanque'] or th['who']['duro'])[:2]])}"
        if st.stat(i, "arpen") >= 25 and not th["who"]["duro"]:
            return "eles quase não têm armadura para penetrar"
        if st.does(i, "cura") and th["cura"] < .3:
            return "a cura deles é pouca"
        return None

    def headline(self, th, enemy):
        """Em meia frase, contra o que essa build foi montada."""
        bits = []
        if th["full"] and th["magico"] <= .35:
            bits.append("dano quase todo físico" if th["magico"] <= .2 else "mais dano físico")
        if th["full"] and th["magico"] >= .65:
            bits.append("dano quase todo mágico" if th["magico"] >= .8 else "mais dano mágico")
        for k, level, text in (("tanque", .6, "campeões resistentes"), ("cura", .7, "muita cura"), ("combo", .75, "dano explosivo"), ("prende", .7, "muito controle"), ("escudo", .6, "muito escudo"), ("critico", .7, "acertos críticos")):
            if th[k] >= level:
                bits.append(text)
        if bits:
            return "contra " + join(bits[:3])
        return f"contra {self.st.champ_name(enemy)}" if enemy and th["n"] < 3 else "contra o time deles"
