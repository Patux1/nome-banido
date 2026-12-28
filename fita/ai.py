"""IA de verdade, opcional: com uma chave sua do Claude ou do Gemini, um modelo de linguagem monta a build da partida.

Com a chave salva ela entra sozinha: monta quando você trava o campeão, refaz quando o time deles fecha e escreve o coach no fim.
Ele só escolhe entre runas e itens que os números já mostraram que o campeão usa, e a resposta é conferida antes de
aparecer: item que não existe na ranqueada, repetido ou da mesma família cai fora e o da conta normal entra no lugar.
Para lá vão campeões, itens, taxas e os seus números com o campeão. Nome, conta e chat não.
"""
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

from .builds import rate
from .foes import join
from .stats import DIM_NAMES

CLAUDE = "https://api.anthropic.com/v1/messages"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models"
SYSTEM = (
    "Você monta builds de League of Legends para ranqueada em Summoner's Rift, pensando como um analista: inimigo por inimigo. Recebe o campeão, a rota, os dois times com vida, armadura e resistência "
    "esperadas de cada inimigo, e uma lista fechada de runas, caminhos, itens e feitiços, com jogos e taxa de vitória reais.\n"
    "Como decidir:\n"
    "1. A ROTA VEM PRIMEIRO. Runas, feitiços, bota, primeiro e segundo item saem do confronto com o RIVAL DA ROTA. Comece pela lista O QUE MUDA CONTRA ELE: é o que as pessoas fazem de diferente contra esse "
    "campeão, e vale mais que a taxa de vitória, que quase não muda de um rival para outro. O primeiro item ainda precisa ser um que o campeão abre de verdade. Do terceiro em diante a rota acabou, e vale o time inteiro.\n"
    "2. Não copie a build mais jogada só por ser a mais jogada. Tanque não compra resistência mágica contra time que só bate no físico. Carry contra tanque precisa de penetração, dano pela vida ou os dois. "
    "Corte de cura só se alguém ali cura de verdade. Defesa que responde a quem apaga em um combo vale mais que dano extra.\n"
    "3. Os números seguram a mão: taxa com poucos jogos vale pouco, taxas de item só se comparam na mesma posição de compra, e um item que ninguém faz nesse campeão precisa de um motivo muito forte.\n"
    "4. Olhe o meu time antes de decidir o jeito de jogar: sem ninguém na frente, um pouco de resistência vale mais. Se o time inteiro causa o mesmo tipo de dano, eles vão empilhar essa resistência, e penetração sobe de valor. "
    "Se um aliado já corta cura, eu não preciso. Se o meu campeão tem mais de um jeito de itemizar, escolha o que completa o time.\n"
    "5. A conta do app já vem pronta, com os motivos dela. Discorde quando tiver um motivo concreto, e diga qual.\n"
    "6. Antes de responder, confira: cada item responde a alguém ou é essencial para o campeão? Tem item que não serve contra ninguém desta partida? Troque.\n"
    "7. Em plano.rota, comece pela postura (jogar avançado, recuado ou de igual para igual) e diga em que níveis trocar e em que níveis segurar, contando o suporte dos dois lados quando houver. "
    "Parta da LEITURA DO APP PARA A ROTA e não a repita: acrescente o que ela não diz, ou discorde com um motivo concreto.\n"
    "Use só ids da lista e nunca dois itens do mesmo grupo. Não diga nada sobre tempo de recarga de feitiço ou ultimate de inimigo. Responda só com um JSON, sem texto em volta:\n"
    '{"pagina": número da página, "runa_motivo": "até 18 palavras", "caminho": [3 ids na ordem de compra], "depois": [3 ids], "bota": id, "feiticos": [2 ids], '
    '"motivos": {"id do item": "até 16 palavras, citando quem do time deles pede isso"}, "reservas": [{"id": id, "quando": "até 12 palavras: em que situação trocar por ele"}], '
    '"plano": {"rota": "1 ou 2 frases", "meio": "1 ou 2 frases", "luta": "1 ou 2 frases"}, "cuidado": "1 frase sobre o inimigo mais perigoso para mim"}\n'
    "Escreva em português brasileiro informal, tratando a pessoa por você, sem elogio e sem prometer vitória.")


PICK = (
    "Você é analista de draft de League of Legends, em ranqueada solo no Summoner's Rift. Ajuda uma pessoa a escolher o campeão dela agora. Recebe a rota dela, os dois times como estão na mesa, quem já saiu e "
    "uma lista FECHADA de candidatos, com a nota do app, os motivos a favor e contra e quanto ela já joga com cada um.\n"
    "Decida nesta ordem:\n"
    "1. A ROTA: com o rival na mesa, o campeão precisa ir bem contra ele. Sem rival, prefira quem não tem um confronto muito ruim ainda aberto.\n"
    "2. O TIME: o que falta nele? Alguém que aguente na frente, quem comece a luta, o tipo de dano que ninguém traz, quem proteja o atirador.\n"
    "3. OS INIMIGOS: quem da lista pune o que eles montaram, e quem sofre com isso?\n"
    "4. A MÃO DELA: entre duas opções parecidas, vence o campeão que ela já joga. Um que ela nunca jogou precisa de um motivo muito forte.\n"
    "A nota do app soma tudo isso com regras simples. Discorde quando enxergar algo concreto que ela não vê, como a forma de o time lutar. Use só ids da lista e só números que estão no texto. "
    "Não diga nada sobre tempo de recarga de feitiço ou ultimate de inimigo. Responda só com um JSON, sem texto em volta:\n"
    '{"escolhas": [{"id": id, "porque": "até 28 palavras, citando quem está na mesa"}], "evite": {"id": id, "porque": "até 18 palavras"} ou null, "plano": "até 25 palavras: como o time ganha com a primeira escolha"}\n'
    "Em escolhas, de uma a três, da melhor para a pior. Escreva em português brasileiro informal, tratando a pessoa por você, sem elogio e sem prometer vitória.")

DOES = {"cura": "corta cura", "escudo": "quebra escudo", "estase": "deixa invulnerável por instantes", "renasce": "renasce", "segura": "escudo com pouca vida", "anula": "bloqueia uma habilidade",
        "limpa": "remove controle", "rasga": "reduz a resistência do alvo", "vida": "dano pela vida do alvo", "freia": "reduz a velocidade de ataque deles", "crit": "reduz crítico", "ataque": "reduz ataque básico"}


class AiError(RuntimeError):
    code, key = None, False                            # o número do erro, quando foi a IA que recusou, e se o problema é a chave


BUSY = {500, 502, 503, 504, 529}                       # servidor deles lotado: costuma passar em segundos
SKIP = BUSY | {404, 429}                               # no Gemini a fila e a cota são de cada modelo, então vale tentar o próximo
SLOW = "demorou"                                       # não respondeu a tempo
PAUSE = 2.5
SOON, LONG, ALONE = 60, 130, 200                      # segundos de espera por modelo: a build tem pressa, e a análise de uma partida inteira é texto longo e demora mesmo. No Claude não há outro na fila
LIGHT = {"thinkingConfig": {"thinkingLevel": "low"}}  # pensar menos antes de escrever


def provider(cfg):
    """Quem responde: o Claude, se tiver chave dele, senão o Gemini."""
    return "Claude" if cfg["claude_key"] else "Gemini" if cfg["gemini_key"] else None


def _post(url, body, head, who, wait=60):
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, dict(head, **{"content-type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read())
            msg = str((err[0] if isinstance(err, list) else err)["error"]["message"])
        except Exception:
            msg = f"erro {e.code}"
        low = msg.lower().replace("-", " ")
        if e.code in BUSY:
            text = f"O {who} está lotado agora. Espere um minuto e peça de novo."
        elif e.code == 429:
            text = f"Sua cota do {who} acabou por enquanto. Espere um pouco ou troque de chave em Ajustes."
        elif e.code in (400, 401) and "api key" in low:
            text = f"O {who} não aceitou a chave. Confira em Ajustes se ela foi colada inteira."
        elif "credit" in low:
            text = f"A conta dessa chave do {who} está sem crédito."
        else:
            text = f"O {who} recusou o pedido: {msg[:300]}"
        out = AiError(text)
        out.code, out.key = e.code, "api key" in low
        raise out from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        why = getattr(e, "reason", e)
        late = isinstance(why, (TimeoutError, socket.timeout))
        out = AiError(f"O {who} demorou demais para responder. Peça de novo daqui a pouco." if late else f"Sem conexão com o {who}: {why}")
        out.code = SLOW if late else None
        raise out from None


_models, _busy, _plain = {}, {}, set()                 # chave -> modelos do Gemini, para não perguntar toda vez; modelo -> quando ele engasgou; quem não aceita os extras


def gemini_models(key):
    """Os modelos estáveis que essa chave enxerga, na ordem de tentativa: os dois Flash mais novos, depois os dois Flash-Lite."""
    if key not in _models:
        d = _post(f"{GEMINI}?pageSize=1000", None, {"x-goog-api-key": key}, "Gemini")
        kinds = {"flash": [], "flash-lite": []}
        for x in d.get("models") or []:
            m = re.fullmatch(r"models/(gemini-(\d+(?:\.\d+)?)-(flash(?:-lite)?))", x.get("name", ""))
            if m and "generateContent" in (x.get("supportedGenerationMethods") or ["generateContent"]):
                kinds[m.group(3)].append((tuple(map(int, m.group(2).split("."))), m.group(1)))
        found = [name for rows in kinds.values() for _, name in sorted(rows, reverse=True)[:2]]
        if not found:
            raise AiError("Essa chave do Gemini não enxerga nenhum modelo Flash.")
        _models[key] = found
    return _models[key]


def _ask(key, model, body, extra, wait):
    """Um pedido para um modelo do Gemini. Os extras (JSON garantido, pensar menos) mudam de nome de tempos em tempos: se ele não aceitar, vai sem."""
    url, head = f"{GEMINI}/{model}:generateContent", {"x-goog-api-key": key}
    if extra and model not in _plain:
        try:
            return _post(url, dict(body, generationConfig={**body["generationConfig"], **extra}), head, "Gemini", wait)
        except AiError as e:
            if e.code != 400 or e.key:
                raise
            _plain.add(model)
    return _post(url, body, head, "Gemini", wait)


def _gemini(key, body, extra=None, wait=SOON):
    """Google lotado é rotina: passa para o próximo modelo, e se todos engasgarem dá uma pausa e tenta a lista mais uma vez.
    A análise de uma partida às vezes não chega nunca: aí o próximo modelo entra pensando menos, até três deles."""
    start, long = time.time(), wait > SOON
    for n in range(2):
        time.sleep(PAUSE * n)
        codes = set()
        for model in sorted(gemini_models(key), key=lambda m: time.time() - _busy.get(m, 0) < 300):      # quem engasgou agora há pouco vai para o fim
            try:
                out = _ask(key, model, body, extra, wait)
                _busy.pop(model, None)
                return out, model
            except AiError as e:
                if not (e.code in SKIP or long and e.code == SLOW) or time.time() - start > (2.5 * wait if long else 45):
                    raise
                if e.code == SLOW:
                    extra = LIGHT
                _busy[model], last = time.time(), e
                codes.add(e.code)
        if not codes & BUSY:                           # foi só cota ou demora: esperar uns segundos não muda nada
            raise last
    raise AiError("O Gemini está lotado agora, em todos os modelos que tentei. Espere um minuto e peça de novo.")


def _claude(cfg, body, wait=SOON):
    for n in range(3):
        try:
            return _post(CLAUDE, body, {"x-api-key": cfg["claude_key"], "anthropic-version": "2023-06-01"}, "Claude", wait)
        except AiError as e:
            if e.code not in BUSY or n == 2:
                raise
        time.sleep(PAUSE * (n + 1))


def chat(cfg, system, text, tokens=6000, data=False, wait=None):
    """Uma pergunta, uma resposta em texto. Devolve (texto, nome do modelo). `data`: a resposta é só um JSON, e tem pressa. `wait`: texto curto, com pressa também, e quantos segundos vale esperar."""
    who = provider(cfg)
    if who == "Claude":
        model = cfg["claude_model"]
        d = _claude(cfg, {"model": model, "max_tokens": tokens, "system": system, "messages": [{"role": "user", "content": text}]}, wait or (SOON if data else ALONE))
        out = "\n".join(b["text"] for b in d.get("content", []) if b.get("type") == "text")
    elif who == "Gemini":
        d, model = _gemini(cfg["gemini_key"], {"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": text}]}],
                                               "generationConfig": {"maxOutputTokens": tokens + 4000}},
                           {"responseMimeType": "application/json", **LIGHT} if data else LIGHT if wait else None, wait or (SOON if data else LONG))
        parts = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        out = "\n".join(p["text"] for p in parts if p.get("text") and not p.get("thought"))
    else:
        raise ValueError("Falta uma chave de IA em Ajustes.")
    if not out.strip():
        raise AiError(f"O {who} devolveu uma resposta vazia. Tente de novo.")
    return out.strip(), model




ROUTE = {"TOP": "topo", "JUNGLE": "selva", "MIDDLE": "meio", "BOTTOM": "atirador", "UTILITY": "suporte"}
TIMES = 3                                              # quantas vezes ela entra sozinha por partida
TIPS = 4                                               # e quantas opina sobre o campeão em cada seleção. A última fica para a sua vez de escolher


class Ai:
    def __init__(self, svc):
        self.svc, self.lock, self.hint, self.talk = svc, threading.Lock(), threading.Lock(), chat      # uma fila para a build e outra para o campeão: a build não espera a opinião que ficou para trás
        self.new_game()

    st = property(lambda self: self.svc.st)

    def new_game(self):
        """Seleção nova: o que ela montou era para outra partida."""
        self.made, self.count, self.job, self.tip, self.tips = {}, 0, None, None, 0

    @property
    def who(self):
        """Quem responde. None sem chave."""
        return provider(self.svc.cfg) or ("a IA do modo demo" if self.talk is not chat else None)

    @property
    def auto(self):
        """Entra sozinha? Com o Gemini, que tem cota grátis, sim. Com o Claude, que é cobrado, só se você ligar."""
        want = self.svc.cfg["ai_auto"]
        return bool(self.who) and (want if want is not None else self.who != "Claude")

    # --- quando ela entra -----------------------------------------------------------------------
    def watch(self, champ, role, enemy, theirs, ours=None):
        """Chamada a cada olhada na partida. Pede a build quando dá para pensar em alguma coisa, e de novo se a mesa mudou de verdade."""
        theirs = [c for c in dict.fromkeys([*([enemy] if enemy else []), *theirs]) if c]
        if not self.auto or self.job and self.job["busy"] or not enemy and len(theirs) < 2:
            return False
        last, now = self.made.get((champ, role)), (enemy, frozenset(theirs))
        if last and (last["enemy"], frozenset(last["against"])) == now:
            return False
        if last and last["enemy"] == enemy and len(theirs) < 5:                # só apareceu mais um: espera o time fechar para refazer
            return False
        tired = self.job and self.job["error"] and self.job["for"] == (champ, role, *now)
        if self.count >= TIMES or tired and time.time() - self.job["at"] < 30:
            return False
        self.count += 1
        self.start(champ, role, enemy, theirs, ours)
        return True

    def start(self, champ, role, enemy, theirs, ours=None):
        self.job = job = {"champ": champ, "role": role, "for": (champ, role, enemy, frozenset(theirs)), "busy": True, "error": None, "at": time.time()}

        def run():
            try:
                self.build(champ, role, enemy, theirs, ours)
            except (RuntimeError, ValueError) as e:
                job["error"] = str(e)
            except Exception as e:
                import traceback
                traceback.print_exc()
                job["error"] = f"Algo deu errado aqui: {e}"
            finally:
                job.update(busy=False, at=time.time())
                self.svc.db.close()
                self.svc.draft.ai_in(champ, role)
        threading.Thread(target=run, daemon=True).start()

    def view(self):
        """Para a tela: se ela existe, se entra sozinha e o que está fazendo."""
        j, t = self.job, self.tip
        o = self.made.get((j["champ"], j["role"])) if j else None
        lane = {"champ": j["champ"], "foe": o["enemy"], "text": o["plan"]["rota"]} if o and (o.get("plan") or {}).get("rota") else None       # o que ela disse da rota, para o resumo
        return {"lane": lane, "who": self.who, "auto": self.auto, "busy": bool(j and j["busy"]), "champ": j and j["champ"], "error": j and j["error"], "at": round(j["at"], 1) if j else None,
                "pick": t and {k: v for k, v in t.items() if k != "key"}}

    def last(self, champ, role, enemy=None, theirs=None):
        """O que ela montou, se ainda serve: feita contra gente que continua na mesa. Avisa quem apareceu depois."""
        o = self.made.get((champ, role))
        if not o or theirs is None:
            return o
        now = [c for c in dict.fromkeys([*([enemy] if enemy else []), *theirs]) if c]
        if not set(o["against"]) <= set(now):
            return None
        late = [self.st.champ_name(c) for c in now if c not in o["against"]]
        return dict(o, tags=[f"antes de {join(late)} aparecer{'em' if len(late) > 1 else ''}"] if late else [])

    # --- qual campeão escolher -----------------------------------------------------------------------
    def eye(self, now, firm=(), ask=False):
        """Chamada a cada olhada na seleção, antes de você confirmar. Opina quando a mesa muda de verdade: alguém confirmou, e não só passou o mouse.
        `ask`: foi você que clicou para pedir."""
        turn, t = bool((now.get("turn") or {}).get("now")), self.tip
        key = (now.get("role"), now.get("foe"), frozenset(firm), frozenset(now.get("enemies") or ()))
        if not self.who or t and t["busy"] or not (now.get("picks") or now.get("any")):
            return False
        if not ask:
            if not self.auto or not now.get("whole") or now.get("to_ban") or len(key[2]) + len(key[3]) < (1 if turn else 3) or self.tips >= (TIPS if turn else TIPS - 1):
                return False
            if t and (t["key"] == key and not t["error"] or t["error"] and time.time() - t["at"] < 25):
                return False
            self.tips += 1
        ours = {r: c for r, c in (now.get("mates") or {}).items() if c in firm} or list(firm)
        theirs = {r: c for c, r in (now.get("lanes") or {}).items()} or list(now.get("enemies") or ())
        self.opine(key, now["role"], now.get("foe"), ours, theirs, now.get("bans") or (), now.get("picks") or [], now.get("any") or [])
        return True

    def opine(self, key, *table):
        """Pergunta em segundo plano. O que ela disse da mesa anterior continua na tela até a resposta nova chegar."""
        old = self.tip or {}
        self.tip = tip = {"key": key, "busy": True, "error": None, "at": time.time(), **{k: old.get(k) for k in ("list", "avoid", "plan", "by")}}

        def run():
            try:
                new = dict(self.advise(*table), error=None)
            except (RuntimeError, ValueError) as e:
                new = {"error": str(e)}
            except Exception as e:
                import traceback
                traceback.print_exc()
                new = {"error": f"Algo deu errado aqui: {e}"}
            finally:
                self.svc.db.close()
            if self.tip is tip:
                self.tip = dict(tip, **new, busy=False, at=time.time())
        threading.Thread(target=run, daemon=True).start()

    def advise(self, role, foe, ours, theirs, bans, mine, others=()):
        """Qual campeão escolher, na opinião do modelo: {list: [{champ, why}], avoid, plan, by}. Só sai campeão que estava na lista."""
        svc, st, name = self.svc, self.st, self.st.champ_name
        if not self.who:
            raise ValueError("Falta uma chave de IA em Ajustes. A lista de picks funciona sem ela.")
        cards = {c["champ"]: c for c in [*others[:8], *mine[:6]]}
        if not cards:
            raise ValueError("Ainda não há candidatos para a IA comparar.")
        own = {c["champ"] for c in mine}
        def who(c, r=None):
            f = svc.foes.read(c, r, 3)
            return f"{name(c)}{f' ({ROUTE[r]})' if r else ''}: {svc.foes.says(f)}" + (f"; costuma fazer {', '.join(st.item_name(i) for i in f.items[:3])}" if f.items else "")
        side = lambda team: [(c, r) for r, c in team.items()] if isinstance(team, dict) else [(c, None) for c in team]
        L = [f"MINHA ROTA: {ROUTE[role]}.", "", "MEU TIME ATÉ AGORA:", *([f"- {who(c, r)}" for c, r in side(ours) if c in st.champs] or ["- ninguém confirmou ainda"]),
             "", "TIME DELES ATÉ AGORA:", *([f"- {who(c, r)}{' (MEU RIVAL DE ROTA)' if c == foe else ''}" for c, r in side(theirs) if c in st.champs] or ["- ninguém apareceu ainda"])]
        if not foe:
            left = svc.engine.lab.field(role, {*bans, *(c for c, _ in side(ours)), *(c for c, _ in side(theirs))}, 6)[0]
            L += ["", "MEU RIVAL AINDA NÃO ESCOLHEU. Os mais prováveis: " + ", ".join(f"{name(c)} ({p:.0%})" for c, p in left) + "."]
        if bans:
            L.append("Banidos: " + ", ".join(name(c) for c in list(bans)[:10]) + ".")
        L += ["", "CANDIDATOS (id nome, nota do app de 0 a 100, o que ele traz, motivos):"]
        for c, x in sorted(cards.items(), key=lambda x: -x[1]["score"]):
            n, w = x["own"]
            hand = f"eu joguei {n} com ele nesta rota e venci {w}" if n else f"{x['mastery'] // 1000} mil de maestria minha" if x["here"] >= 10_000 else "nunca joguei com ele nesta rota"
            L.append(f"- {c} {who(c, role)}. Nota {x['score']:.0f}{' (dos meus)' if c in own else ''}; a favor: {'; '.join(x['why']) or 'nada em especial'}; contra: {'; '.join(x['but']) or 'nada em especial'}; {hand}.")
        with self.hint:
            out, model = self.talk(svc.cfg, PICK, "\n".join(L), 2500, True)
        j = self.parse(out)
        num, say = lambda x: int(x) if str(x).strip().isdigit() else None, lambda x, size: str(x).strip()[:size] if isinstance(x, (str, int, float)) and str(x).strip() else None
        rows = {}
        for x in j.get("escolhas") if isinstance(j.get("escolhas"), list) else []:
            c = num(x.get("id")) if isinstance(x, dict) else None
            if c in cards and c not in rows and say(x.get("porque"), 260):
                rows[c] = say(x["porque"], 260)
        if not rows:
            raise AiError("A IA respondeu fora do formato. Peça de novo.")
        no = j.get("evite") if isinstance(j.get("evite"), dict) else {}
        no = {"champ": num(no.get("id")), "why": say(no.get("porque"), 200)}
        return {"list": [{"champ": c, "why": w} for c, w in list(rows.items())[:3]], "avoid": no if no["champ"] in cards and no["champ"] not in rows and no["why"] else None, "plan": say(j.get("plano"), 240), "by": self.title(model)}

    def title(self, model):
        """O nome de quem respondeu. No Gemini diz qual deles foi: com o principal lotado, quem responde é outro."""
        who = provider(self.svc.cfg) or "A IA do modo demo"
        return model.replace("gemini-", "Gemini ").replace("-flash-lite", " Flash-Lite").replace("-flash", " Flash") if who == "Gemini" else who

    @staticmethod
    def parse(text):
        try:
            j = json.loads(text[text.index("{"):text.rindex("}") + 1])
            if not isinstance(j, dict):
                raise ValueError
            return j
        except ValueError:
            raise AiError("A IA respondeu fora do formato. Peça de novo.") from None

    # --- o pedido ---------------------------------------------------------------------------------
    def brief(self, champ, role, enemy, ours, w, base):
        """O que vai para o modelo: a mesa da partida, inimigo por inimigo, e a lista fechada do que ele pode escolher."""
        svc, st, d, t, name = self.svc, self.st, w.d, w.t, self.st.champ_name
        eng, lab = svc.engine, svc.engine.lab
        pct = lambda r: "sem dado" if not r or r["wr"] is None else f"{r['wr']:.1%} em {r['n']}" + (f"; contra o rival {r['vs']['wr']:.1%} em {r['vs']['n']}" if r["vs"] else "")
        def who(c, r=None):
            f = svc.foes.read(c, r, 3)
            return f"{name(c)} ({'/'.join(st.champs[c]['tags'])}{', ' + ROUTE[r] if r else ''}): {svc.foes.says(f)}"
        def foe(f):
            built = f", costuma fazer {', '.join(st.item_name(i) for i in f.items[:4])}" if f.items else ""
            return f"- {name(f.champ)}{' (RIVAL DA ROTA)' if f.champ == enemy else f' ({ROUTE[f.role]})' if f.role else ''}: {svc.foes.says(f)}. Com três itens, uns {round(f.hp, -2):.0f} de vida, {f.ar:.0f} de armadura e {f.mr:.0f} de resistência mágica{built}."
        L = [f"MEU CAMPEÃO: {who(champ, role)}. Jeito de itemizar: " + ", ".join(f"{base_name} ({share:.0%})" for base_name, share in [(self.svc.tailor.name_of(k), x) for k, x in w.ways[:3]]) + "."]
        pts, n, won = lab.mine(champ, role)
        if n or pts:
            L.append(f"Minha mão com ele: {won} vitórias em {n} partidas minhas nessa rota, {pts} de maestria.")
        v = eng.my_vector(role)
        traits = [f"{k.lower()} {x:+.1f}" for k, x in sorted(zip(DIM_NAMES.values(), v["observed"]), key=lambda x: -abs(x[1]))[:4] if abs(x) >= .4]
        if v["games"] >= 5 and traits:
            L.append("Meu estilo, em desvios da média da rota: " + ", ".join(traits) + ".")
        if enemy:
            p, n = lab.duel(role, champ, enemy)
            g = d["guide"] if d["duel"] else {}
            edge, mode = g.get("lane_advantage_champion"), {"defensive": "defensivo", "aggressive": "agressivo"}.get(str(g.get("recommended_play_style")).lower())
            L.append((f"O CONFRONTO DA ROTA: eu venço {p:.1%} contra {name(enemy)} em {n} jogos" if n >= 50 else f"O CONFRONTO DA ROTA: contra {name(enemy)} quase não há jogos no OP.GG") + (f", vantagem na rota para {edge}" if edge and edge != "EVEN" else "") + (f", costuma render jogar {mode}" if mode else "") + ".")
            seen, shift = Counter(), []
            for x in svc.builds.shift(d):                                  # até três de cada parte da build, do que mais muda para o que menos muda
                seen[(x["what"], x["slot"])] += 1
                if seen[(x["what"], x["slot"])] <= 3:
                    shift.append(x)
            if shift:
                def told(x):
                    if x["what"] == "runa":
                        what = "runa " + st.runes.get(x["ids"][0], {}).get("name", "?")
                    elif x["what"] == "feitico":
                        what = "feitiços " + " e ".join(st.spells.get(i, {}).get("name", "?") for i in x["ids"])
                    else:
                        what = {"item": f"{x['slot']}º item", "bota": "bota", "inicio": "início"}[x["what"]] + " " + " + ".join(st.item_name(i) for i in x["ids"])
                    return f"- {what}: {x['here']:.0%} contra ele, {x['usual']:.0%} contra os outros rivais"
                L += [f"O QUE MUDA CONTRA {name(enemy).upper()} (parcela de quem faz cada coisa, em {d['duel'].n} jogos):", *map(told, shift)]
            lane = svc.matchup.view(role, {**(ours or {}), role: champ}, {**{f.role: f.champ for f in w.teams[3] if f.role and f.champ}, role: enemy})
            if lane:
                L.append(f"LEITURA DO APP PARA A ROTA: {lane['title']}. {lane['say']} {lane['do']} {lane['late']}".rstrip())
        curve = [f"{x['game_length'] or 'até 25'}{'+' if x['game_length'] else ''} min {x['rate']:.1%}" for x in d["guide"].get("game_lengths") or []]
        if curve:
            L.append("Minha vitória por duração de partida: " + ", ".join(curve) + ".")
        th = w.th
        L += ["", f"TIME INIMIGO ({len(w.theirs)} de 5 conhecidos):", *(foe(f) for f in w.teams[3] if f.champ), f"No conjunto, {100 * (1 - th['magico']):.0f}% do dano deles é físico e {100 * th['magico']:.0f}% mágico."]
        mates = [(c, r) for r, c in (ours or {}).items() if c != champ and c in st.champs]
        if mates:
            L += ["", "MEU TIME:", *(f"- {who(c, r)}" for c, r in mates), *(f"- {x['text']}" for x in lab.notes([champ, *(c for c, _ in mates)], w.theirs) if not x["foe"])]
            if w.me.alone:
                L.append("- Ninguém além de mim aguenta na frente.")
            if w.me.cutters:
                L.append(f"- {join([name(c) for c in w.me.cutters])} já costuma{'m' if len(w.me.cutters) > 1 else ''} cortar cura.")
        L += ["", "O QUE A CONTA DO APP MONTOU:"] + [f"- {i} {st.item_name(i)}: {base['why'].get(i, '')}" for i in [*base["full"], base["boots"]] if i]
        if base["out"]:
            L.append("Populares que ela deixou de fora: " + "; ".join(f"{st.item_name(x['id'])} ({x['why']})" for x in base["out"]) + ".")
        runes = sorted((k for k in t["runes"] if t["runes"][k]["n"] >= 40), key=lambda k: -t["runes"][k]["n"])[:8]
        paths = sorted((k for k in t["paths"] if t["paths"][k]["n"] >= 25), key=lambda k: -t["paths"][k]["n"])[:12]
        pool = {i for k in paths for i in k} | w.pool | set(base["full"])
        rn = lambda r: st.runes.get(r, {}).get("name", str(r))
        L += ["", "PÁGINAS DE RUNAS (número: runas, taxa):"] + [f"{n}: {' / '.join(map(rn, k[1]))} + {' / '.join(map(rn, k[3]))}. {pct(rate(t['runes'][k]))}" for n, k in enumerate(runes)]
        told = [f"{rn(r)}: {st.rune_text[r]}" for r in dict.fromkeys(r for k in runes for r in (k[1][0], *k[3])) if st.rune_text.get(r)]
        if told:
            L.append("O que elas fazem: " + " | ".join(told[:12]))
        L += ["", "CAMINHOS DE TRÊS ITENS QUE GENTE DE VERDADE JOGA (ids na ordem, taxa de quem fechou os três):"] + [f"- {list(d['sum'].best_shape(k))}: {pct(rate(t['paths'][k]))}" for k in paths]
        def item(i):
            it = st.items[i]
            slots = [f"{n}º: {pct(rate(t['slots'][n][i]))}" for n in range(1, 7) if i in t["slots"][n] and t["slots"][n][i]["n"] >= 20]
            fam, does = st.family(i), it.get("txt") or ", ".join(DOES[x] for x in it.get("does") or [])
            return f"- {i} {it['name']} ({it['gold']['total']} de ouro; {', '.join(f'{k} {v:g}' for k, v in (it.get('st') or {}).items())}{'; ' + does if does else ''}{'; grupo ' + ', '.join(sorted(fam)) if fam else ''}). {'; '.join(slots) or 'quase ninguém faz nele'}"
        L += ["", "Itens permitidos (atributos, efeitos, taxa por posição de compra):"] + [item(i) for i in sorted(pool) if i in st.items]
        L += ["", "Botas:"] + [f"- {i} {st.item_name(i)}: {pct(rate(r))}" for i, r in sorted(t["boots"].items(), key=lambda x: -x[1]["n"])[:5]]
        duos = [k for k, r in sorted(t["spells"].items(), key=lambda x: -x[1]["n"])[:5] if len(k) == 2 and all(i in st.spells for i in k)]
        if duos:
            L += ["", "Feitiços:"] + [f"- {list(k)} {' e '.join(st.spells[i]['name'] for i in k)}: {pct(rate(t['spells'][k]))}" for k in duos]
        return "\n".join(L), runes, pool, duos

    def build(self, champ, role, enemy=None, theirs=(), ours=None):
        """Pede a build para o modelo e devolve no mesmo formato das outras opções."""
        svc, st = self.svc, self.st
        if not self.who:
            raise ValueError("Falta uma chave de IA em Ajustes. A build sob medida funciona sem ela.")
        theirs = [c for c in dict.fromkeys([*([enemy] if enemy else []), *theirs]) if c]
        team = {r: c for r, c in (ours or {}).items() if c != champ} or None
        w = svc.tailor.table(champ, role, enemy, theirs, ours=team) if theirs else None
        base = w and svc.tailor.build(champ, role, enemy, theirs, ours=team)
        if not base:
            raise ValueError("Escolha pelo menos um inimigo para a IA ter contra quem montar." if not theirs else f"O OP.GG não tem jogo suficiente de {st.champ_name(champ)} nessa rota para a IA escolher.")
        with self.lock:
            text, runes, pool, duos = self.brief(champ, role, enemy, ours, w, base)
            out, model = self.talk(svc.cfg, SYSTEM, text, 5000, True)
        o = self.check(out, w, base, runes, pool, duos)
        o.update(id="ia", group="medida", title="Da IA", sub=f"{self.title(model)} analisou inimigo por inimigo e escolheu entre runas e itens usados de verdade", model=model, against=theirs, enemy=enemy, at=int(time.time()))
        self.made[(champ, role)] = o
        return o

    def check(self, text, w, base, runes, pool, duos=()):
        """Só passa o que está na lista. Buraco é coberto com a build sob medida."""
        st, t, s = self.st, w.t, w.d["sum"]
        j = self.parse(text)
        num = lambda x: int(x) if str(x).strip().isdigit() else None
        ids = lambda k: [i for i in map(num, j.get(k) if isinstance(j.get(k), list) else []) if i]
        say = lambda x, size: str(x).strip()[:size] if isinstance(x, (str, int, float)) and str(x).strip() else None
        pick = []
        for i in [*ids("caminho")[:3], *ids("depois"), *base["full"]]:
            if len(pick) < 6 and i in pool and not st.clash(i, pick):
                pick.append(i)
        page, boot = num(j.get("pagina")), num(j.get("bota"))
        key = runes[page] if page is not None and page < len(runes) else None
        w.boots = boot if boot in t["boots"] else base["boots"]
        told = self.svc.tailor.told(w, pick)                                  # a mesma leitura da sob medida, agora com os itens dela
        why = {i: say(x, 170) for k, x in (j.get("motivos") if isinstance(j.get("motivos"), dict) else {}).items() for i in [num(k)] if (i in pick or i == w.boots) and say(x, 170)}
        spells = next((list(k) for k in duos if set(k) == set(ids("feiticos"))), None)
        plan = j.get("plano") if isinstance(j.get("plano"), dict) else {"rota": j.get("plano")}
        plan = {k: say(plan.get(k), 320) for k in ("rota", "meio", "luta") if say(plan.get(k), 320)}
        spare = [{"id": num(x.get("id")), "when": say(x.get("quando"), 120) or ""} for x in (j.get("reservas") if isinstance(j.get("reservas"), list) else []) if isinstance(x, dict)]
        spare = [x for x in spare if x["id"] in pool and x["id"] not in pick][:3]
        return {**base, **told, "why": {**told["why"], **why}, "page": [list(x) for x in s.best_shape(key)] if key else base["page"], "runes": rate(t["runes"][key]) if key else base["runes"],
                "shards": list(s.shards[key].most_common(1)[0][0]) if key and s.shards.get(key) else base["shards"], "items": pick[:3], "full": pick, "later": [], "spells": spells or base["spells"],
                "rune_why": say(j.get("runa_motivo"), 200) if key else base["rune_why"], "tags": [], "plan": plan or None, "care": say(j.get("cuidado"), 240), "spare": spare, "ways": []}
