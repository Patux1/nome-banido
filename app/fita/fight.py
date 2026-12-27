"""O resumo da luta e a build sob medida dos modos sem rota: ARAM, ARAM: Desordem, URF e o que mais a Riot inventar.

Ali não existe rival de rota: são cinco contra cinco o tempo todo. O resumo olha os dez campeões e responde o que dá para saber antes de a primeira luta começar: quem quer entrar
e quem quer ficar longe, onde é o seu lugar, o que respeitar em cada um deles e que defesa comprar. Sai só da composição, com a folha de kits.py e a de matchup.py. Fica pronto na
tela de carregamento e não muda com o que acontece na partida.
"""
import re

from . import kits
from .cards import ROOTS
from .foes import join

LANE = re.compile(r"\brotas?\b|\bonda\b|\btorres?\b|\brio\b|\bnível 1\b|antes do 6", re.I)          # o que só faz sentido em quem joga de rota fica fora do que respeitar
HEAVY = 62                                                            # de quantos por cento em diante um tipo de dano pede a defesa dele


class Fight:
    def __init__(self, svc):
        self.svc = svc

    st = property(lambda self: self.svc.st)

    # --- quem é quem ------------------------------------------------------------------------------
    def home(self, champ):
        """A rota do Rift em que o campeão mais joga: é dela que sai a base da build. Vale o campeão, e não a rota em que você costuma usar ele."""
        try:
            return self.svc.gg.spots().get(champ, (0, None, None))[1] or self.svc.engine.spot(champ)
        except RuntimeError:                                          # sem internet e sem nada guardado
            return self.svc.engine.main_role()

    def cls(self, c):
        return (self.st.champs[c].get("tags") or ["Fighter"])[0]

    def has(self, team, kit):
        return kits.count(self.st, team, kit)

    def names(self, l, n=3):
        return join([self.st.champ_name(c) for c in list(dict.fromkeys(l))[:n]])

    def soft(self, team):
        """Quem morre se alguém encosta, do que mais causa dano para o que menos."""
        rank = {"Marksman": 0, "Mage": 1, "Support": 3}
        return sorted((c for c in team if self.cls(c) in rank and not self.has([c], kits.ENGAGE)), key=lambda c: (rank[self.cls(c)] - (self.st.champs[c]["id"] in kits.STATIC) * .5))

    def front(self, team):
        """Quem aguenta na frente."""
        return [c for c in team if self.cls(c) == "Tank" or self.cls(c) == "Fighter" and self.st.champs[c]["id"] not in kits.CRIT]

    def leaps(self, team):
        """Quem vive de pular em alguém e apagar."""
        return [c for c in team if self.cls(c) == "Assassin" or self.st.champs[c]["id"] in kits.DIVE & kits.BURST]

    def seat(self, c):
        """O lugar de um campeão na luta."""
        cid, cls = self.st.champs[c]["id"], self.cls(c)
        if cls == "Support" and cid in kits.PEEL and cid not in kits.ENGAGE:
            return "protege"
        if cid in kits.ENGAGE and cls in ("Tank", "Fighter", "Support"):
            return "entra"
        if cls == "Marksman" or cid in kits.CRIT and cls != "Fighter":
            return "carrega"
        if cls == "Assassin" or cid in kits.DIVE and cid in kits.BURST:
            return "pula"
        return "longe" if cls in ("Mage", "Support") else "segue"

    # --- o resumo -----------------------------------------------------------------------------------
    def view(self, champ, mates, theirs):
        """O resumo da luta. None se ainda não dá para saber quem é quem do outro lado."""
        ours, foes = [c for c in (champ, *mates) if c in self.st.champs], [c for c in theirs if c in self.st.champs]          # no Todos por Um os cinco são iguais, e valem por cinco
        if champ not in self.st.champs or len(foes) < 2:
            return None
        stance, title, say = self.stance(ours, foes)
        do = self.role(champ, ours[1:], foes)
        mix = (self.svc.teams.mix([(c, None) for c in foes]) or {}).get("mix")
        return {"fight": True, "stance": stance, "title": title, "me": [champ], "foe": list(dict.fromkeys(foes))[:5], "cells": [], "mix": mix, "say": say, "do": do, "short": do,
                "watch": self.watch(champ, foes), "late": self.buy(foes, mix)}

    def stance(self, ours, foes):
        """(postura, título, frase): quem quer entrar, quem quer distância, e o que isso pede de vocês."""
        a, b, far, away = (self.has(t, k) for t, k in ((ours, kits.ENGAGE), (foes, kits.ENGAGE), (ours, kits.POKE), (foes, kits.POKE)))
        many = lambda l, one, more: one if len(set(l)) == 1 else more
        jump, ours_jump = self.leaps(foes), self.leaps(ours)
        if len(jump) >= 3:
            return "recuado", "Fiquem juntos", f"{self.names(jump)} {many(jump, 'vive', 'vivem')} de pegar quem está sozinho. Andem colados e guardem o controle para quem pular."
        if len(away) >= 2 and len(away) > len(far) and a:
            return "avancado", "Entrem cedo", f"{self.names(away)} {many(away, 'desgasta', 'desgastam')} de longe: quanto mais a luta demora, pior para vocês. Quem começa é {self.names(a, 2)}."
        if len(b) >= 2 and len(b) > len(a):
            return "recuado", "Deixem eles virem", f"{self.names(b)} {many(b, 'começa', 'começam')} a luta do lado deles. Joguem espalhados e respondam juntos quando o primeiro entrar."
        if len(far) >= 2 and len(far) > len(away):
            return "avancado", "Desgastem antes de lutar", f"{self.names(far)} {many(far, 'bate', 'batem')} de mais longe que eles. Só entrem de vez quando alguém deles estiver com pouca vida."
        if len(a) >= 2 and len(a) > len(b):
            return "avancado", "A luta é de vocês", f"{self.names(a)} {many(a, 'pode', 'podem')} começar, e eles quase não têm quem comece. Esperem os cinco estarem vivos e entrem juntos."
        if len(ours_jump) >= 3:
            return "avancado", "Um alvo por vez", f"{self.names(ours_jump)} {many(ours_jump, 'apaga', 'apagam')} alguém em um combo. Escolham um alvo só, entrem juntos e saiam."
        return "parelho", "Luta parelha", "Nenhum dos lados manda na distância. Ganha quem acertar o primeiro controle com o time por perto."

    def role(self, champ, mates, foes):
        """O seu lugar na luta, em uma ou duas frases."""
        seat, prey, wall, dive = self.seat(champ), self.soft(foes), self.front(mates), [c for c in self.has(foes, kits.DIVE) if c != champ]
        carry, hold = self.soft(mates), self.has(foes, kits.HOLD)
        more = lambda l: len(set(l[:2])) > 1
        if seat == "entra":
            return f"Você é quem começa: espere o time chegar perto e procure {self.names(prey, 2)}." if prey else "Você é quem começa: espere o time chegar perto e prenda quem estiver mais à frente."
        if seat == "protege":
            text = f"Fique perto de {self.names(carry, 1)}" if carry else "Fique no meio do seu time"
            return text + (f" e guarde o seu controle para quando {self.names(dive, 2)} pular{'em' if more(dive) else ''}." if dive else " e use as suas habilidades cedo e sempre.")
        if seat == "pula":
            late = f"Não entre primeiro: espere {self.names(hold, 2)} gastar{'em' if more(hold) else ''} o controle" if hold else "Entre logo depois da primeira troca"
            return late + (f" e pule em {self.names(prey, 2)}." if prey else " e procure quem estiver sozinho.")
        if seat in ("carrega", "longe"):
            back = f"Fique atrás de {self.names(wall, 2)}" if wall else "Ninguém do seu time aguenta na frente: jogue no limite do seu alcance"
            return f"{back}{' e bata em quem estiver mais perto' if seat == 'carrega' else ' e acerte de longe antes de a luta começar'}." + (f" {self.names(dive, 2)} {'vão' if more(dive) else 'vai'} atrás de você." if dive else "")
        first = [c for c in self.has(mates, kits.ENGAGE)]
        return (f"Entre logo depois de {self.names(first, 2)}" if first else "Fique na frente dos seus e só avance com eles junto") + (f" e vá em {self.names(prey, 2)}." if prey else ".")

    def watch(self, champ, foes, n=3):
        """O que respeitar, em quem mais pode decidir a luta contra você."""
        squishy = self.seat(champ) in ("carrega", "longe", "protege")
        weigh = lambda c: sum(x for k, x in ((kits.HOLD, 1.), (kits.ENGAGE, 1.2), (kits.BURST, 1. if squishy else .5), (kits.DIVE, .8 if squishy else .2), (kits.HEAL_BIG, .4)) if self.st.champs[c]["id"] in k)
        out, foes = [], list(dict.fromkeys(foes))
        for c in sorted(foes, key=lambda c: (-weigh(c), foes.index(c))):
            text = ". ".join(p for p in self.svc.matchup.card(c)[1].rstrip(".").split(". ") if p and not LANE.search(p))
            if text and len(out) < n:
                out.append({"champ": c, "text": text[0].upper() + text[1:] + "."})
        return out

    def buy(self, foes, mix):
        """Que defesa o time deles pede, e se vale cortar cura."""
        out = []
        if mix and mix[1] >= HEAVY:
            out.append(f"{mix[1]}% do dano deles é mágico: bota de Mercúrio e resistência mágica rendem mais.")
        elif mix and mix[0] >= HEAVY:
            out.append(f"{mix[0]}% do dano deles é físico: armadura rende mais.")
        heal, big = self.has(foes, kits.HEAL), self.has(foes, kits.HEAL_BIG)
        if big or len(heal) >= 2:
            who = list(dict.fromkeys([*big, *heal]))
            out.append(f"Compre corte de cura cedo: {self.names(who)} {'cura muito' if len(who) == 1 else 'curam bastante'}.")
        return " ".join(out)

    # --- a build -----------------------------------------------------------------------------------------
    def made(self, champ, mates, theirs, mode, aram=None):
        """A opção sob medida contra o time deles, no formato das outras. No ARAM ela começa pelos três itens que mais se jogam com o campeão lá, e a conta escolhe o resto."""
        svc, st = self.svc, self.svc.st
        first = next((b["items"] for b in (aram or {}).get("builds") or [] if b["from"] == "aram"), [])           # um caminho que veio do Rift não é base de nada aqui
        core, here = [i for i in first if st.sold(i, mode.shop)], lambda i: st.local(i, mode.shop) or i
        real = [st.base(i) for i in core]                                          # a conta é feita com a versão do Rift do item, que é a que tem estatística
        svc.foes.warm(theirs)
        svc.gg.many([lambda c=c: svc.foes.usual(c) for c in mates if c in st.champs])
        how = svc.tailor.faces(champ)(real) if len(real) == 3 else None           # o jeito é o do ARAM: Malphite lá é mago, e no topo do Rift é tanque
        ask = {"how": how, "ours": [(None, c) for c in mates if c in st.champs], "shop": mode.shop}
        o = svc.tailor.build(champ, self.home(champ), None, theirs, have=real, **ask)
        if not o:
            return None
        full = [*core, *(here(i) for i in o["full"] if i not in real)]              # a base, na ordem em que as pessoas fazem
        said = "é a base do que mais se joga com ele no ARAM"
        return dict(o, full=full, items=full[:3], why={here(i): said if i in real else w for i, w in o["why"].items()}, core=core, ask=ask)

    def sheet(self, champ, mates, theirs, mode, tell):
        """Tudo de uma partida sem rota. Vai chamando `tell` conforme cada pedaço fica pronto, porque o resumo não precisa esperar a conta da build."""
        svc, old = self.svc, mode.key == ROOTS                         # a loja do Desordem Raiz é a do Clássico: os itens de hoje não existem lá
        info = {"mode": mode.kind, "champ": champ, "name": mode.name, "aram": None, "brief": self.view(champ, mates, theirs)}
        tell(info, None)
        aram = svc.aram.build(champ) if mode.kind == "aram" else None
        info = dict(info, aram=aram)
        tell(info, self.follow(None, aram, old))
        foes = [c for c in theirs if c in svc.st.champs]
        lay = lambda l: svc.teams.mix([(c, None) for c in l])
        info = dict(info, old=old, teams={"ours": lay([champ, *mates]), "theirs": lay(foes), "pairs": [], "levels": []}, needs=svc.engine.lab.needs(foes))
        if old or not foes:
            tell(info, self.follow(None, aram, old))
            return
        role = self.home(champ)
        d = svc.builds.data(champ, role, None)
        here = lambda i: svc.st.local(i, mode.shop) or i
        info["answers"] = {k: [here(i) for i in l] for k, l in svc.engine.lab.answers(champ, role, mode.kind == "aram" and svc.aram.guide(champ) or d and d["guide"], mode.shop).items()}
        made = self.made(champ, mates, foes, mode, aram)
        info["made"] = made and {k: made.get(k) for k in ("title", "sub", "full", "items", "why", "boots", "core")}
        tell(info, self.follow(made, aram, old))
        spare = svc.tailor.spare(champ, role, None, foes, [svc.st.base(i) for i in (made or {}).get("full") or ()], **(made or {}).get("ask") or {"shop": mode.shop})
        spare = [dict(x, item=here(x["item"])) for x in spare]
        tell(dict(info, spare=spare), self.follow(made, aram, old), spare)

    def follow(self, made, aram, old=False):
        """O que os painéis acompanham: a ordem das habilidades é a do modo, e os itens são os da sob medida ou, sem ela, os mais jogados."""
        b = self.svc.builds.follow(made) if made else {"cores": [{"items": x["items"]} for x in (aram or {}).get("builds") or [] if not old], "fourth": [] if old else (aram or {}).get("late") or []}
        if aram:
            b.update(order=aram.get("order"), skills=[{"id": aram.get("skills")}])
        return b
