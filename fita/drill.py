"""O Modo de Treino: os combos do campeão para praticar, cada um com o vídeo.

A lista é do OP.GG, que guarda os nomes em inglês e de vários jeitos: "E + Flash", "QWAEQ", "Full damage dealing combo". Aqui a sequência vira teclas, e o que é nome vira português.
"""
import re

GONE = re.compile(r"everfrost|gale ?force|claw", re.I)                       # combos com item que saiu do jogo
THINGS = ((r"hextech rocketbelt|rocketbelt|belt", "Cinto"), (r"tiam[ae]t", "Tiamat"), (r"zh?onya", "Zhonya"), (r"youmuu(?:'s ghostblade)?", "Youmuu"), (r"stride ?breaker", "Quebrapassos"), (r"ward", "sentinela"), (r"flash", "Flash"))
KEYS = r"AA\d?|[QWERAFP]\d?"
NAMES = {"F": "Flash", "A": "ataque", "AA": "ataque", "P": "passiva"}
# nomes que só fazem sentido inteiros, e depois pedaços, do mais comprido para o mais curto
WHOLE = {"fake w spot": "Fingir o W", "double w combo": "W duplo", "hidden e combo": "E escondido", "surprise q + r": "Q + R de surpresa", "q + reverse e": "Q + E ao contrário", "minion e": "E no minion",
         "plant q trick": "Truque do Q com a planta", "fast q initiating": "Q rápido para começar a luta", "e wall trick": "Truque do E na parede", "e wall jump trick": "Atravessar parede com o E", "e through walls tip": "E pela parede",
         "q + slow e combo": "Q + E devagar", "maximum range q": "Q no alcance máximo", "delivery with q": "Entrega com o Q", "w reflection": "Devolver uma habilidade com o W", "e auto attack combo": "E com ataque básico",
         "fast passive auto attack + e": "Ataque rápido da passiva + E", "flash ult full combo": "Combo completo com Flash e R", "aa tip": "Dica do ataque básico", "tiamet hard combo": "Combo difícil com Tiamat",
         "tiamet expert combo": "Combo avançado com Tiamat"}
WORDS = tuple((re.compile(rf"\b(?:{a})", re.I), b) for a, b in (
    (r"(?:full )?damage dealing(?: combo)?\b", "dano total"), (r"full stacks? combo\b", "combo com todas as cargas"), (r"(\d) stacks? combo\b", r"combo com \1 cargas"), (r"wall stun ult combo\b", "atordoar na parede, com a ultimate"),
    (r"wall stun combo\b", "atordoar na parede"), (r"tower safe shuffle\b", "empurrão para a torre"), (r"flash shuffle\b", "empurrão com Flash"), (r"tower dive(?: combo)?\b", "mergulho na torre"), (r"ult escape combo\b", "fuga com a ultimate"),
    (r"dragon, baron steal trick\b", "roubar o Dragão e o Barão"), (r"dragon steal\b", "roubar o Dragão"), (r"faster return trick\b", "volta mais rápida"), (r"wall (?:jump|dash)(?: tricks?)?\b", "atravessar parede"), (r"wall trick\b", "truque na parede:"),
    (r"over wall\b", "por cima da parede"), (r"full combo\b", "combo completo"), (r"basic combo\b", "combo básico"), (r"trade combo\b", "troca curta"), (r"(?:hard|expert) combo\b", "combo difícil"), (r"impossible combo\b", "combo impossível"),
    (r"insec combo\b", "Insec"), (r"ult combo\b", "combo com a ultimate"), (r"ult cancel\b", "cancelar a ultimate"), (r"fake ult\b", "fingir a ultimate"), (r"passive tips?\b", "dica da passiva"), (r"disguise tips?\b", "dica do disfarce"),
    (r"([QWER]) tips?\b", r"dica do \1"), (r"avoid\b", "desviar do"), (r"shadow assassin\b", "Assassino das Sombras:"), (r"runaan's hurricane\b", "Furacão de Runaan"), (r"fearing\b", "assustando"), (r"solo\b", "em um alvo só"),
    (r"split damage\b", "dividindo o dano"), (r"cc\b", "com controle"), (r"cancel\b", "cancelando"), (r"escape\b", "para fugir"), (r"ult\b", "ultimate"), (r"passive\b", "passiva"), (r"tiam[ae]t\b", "Tiamat"), (r"hard\b", "difícil"),
    (r"basic\b", "básico"), (r"combo$", "")))


def tidy(s):
    s = re.sub(r"\s{2,}", " ", s).strip(" +")
    return s[:1].upper() + s[1:]


def said(name):
    """O nome em português, para o que não é sequência de teclas."""
    s = re.sub(r"(?i)^zac\b", "", name).strip()
    if s.lower() in WHOLE:
        return WHOLE[s.lower()]
    for a, b in WORDS:
        s = a.sub(b, s)
    return tidy(s)


def steps(name):
    """(teclas do combo na ordem, observação). As teclas são None se o nome não é uma sequência."""
    note = next((m for m in re.findall(r"\(([^()]*)\)", name) if re.search(r"[A-Za-z]{2}", m) and not re.fullmatch(rf"(?:{KEYS}|\W)+", m)), "")
    s, out = re.sub(r"(?i)^zac\b|\bcombo$|\(\d\)|\s\d$", "", name.replace(f"({note})", "") if note else name).strip(), []
    for a, b in THINGS:
        s = re.sub(rf"(?i)(?<![a-z])(?:{a})\d?(?![a-z])", f" <{b} ", s)
    for part in re.split(r"[\s+,./()–-]+", s):
        if part.startswith("<"):
            out.append(part[1:])
        elif re.fullmatch(rf"(?:{KEYS})+", part) or re.fullmatch(rf"(?i)(?:{KEYS}){{4,}}", part):          # em minúsculas, só quando é comprido demais para ser palavra
            out += [NAMES.get(re.sub(r"\d$", "", k), k) for k in re.findall(KEYS, part.upper())]
        elif part:
            return None, ""
    return (out, tidy(said(note)) if note else "") if len(out) > 1 else (None, "")


class Drill:
    def __init__(self, svc):
        self.svc = svc

    def combos(self, champ, role):
        """[{"steps": [...] ou None, "name": o nome ou a observação, "video": endereço}]. Vazio se o OP.GG não tem, ou não respondeu: o resto do treino não depende disto."""
        lane = self.svc.engine.lab.lane(role)
        try:
            rows = self.svc.gg.combos(role, lane[champ]["name"]) if champ in lane else []
        except RuntimeError as e:
            print(f"! os combos não vieram: {e}")
            return []
        out, seen = [], set()
        for name, video in rows:
            if GONE.search(name) or video in seen or not str(video).startswith("https://www.youtube.com/watch?v="):
                continue
            seen.add(video)
            keys, note = steps(name)
            out.append({"steps": keys, "name": note if keys else said(name), "video": video})
        return sorted(out, key=lambda c: len(c["steps"] or ()) or 6)             # do mais curto para o mais comprido, que é a ordem de aprender
