"""Me xinga e Me elogia: a partida contada por um amigo sem papas na língua.

Com chave de IA, o texto é dela, em cima dos fatos daqui. Sem chave, ou se ela não responder, o app escreve o dele. A zoeira é sempre com a partida, nunca com a pessoa, e o que a IA devolver
passa por um filtro antes de ir para a tela: na dúvida, vale o texto do app.
"""
import random
import re

from .ai import provider

KINDS = ("xinga", "elogia")
WAIT = 25                                                # segundos que a piada vale. Passou disso, sai a do app
SEAT = {"TOP": "topo", "JUNGLE": "caçador", "MIDDLE": "meio", "BOTTOM": "atirador", "UTILITY": "suporte"}
FORM = """- De 3 a 5 frases curtas, num parágrafo só. Sem título, sem lista, sem emoji, sem asterisco e sem travessão.
- Só use o que está nos FATOS. Cada frase precisa de um número, um campeão ou um minuto de lá. Não invente nada e não diga que recebeu fatos.
- Trate a pessoa por você. Os nomes dos campeões ficam como estão."""
SYSTEM = {
    "xinga": f"""Você é o amigo que assistiu à partida de League of Legends da pessoa e agora vai zoar ela sem dó. Fale português brasileiro de rua, debochado e engraçado, com um palavrão leve quando cair bem.
{FORM}
- Zoe a partida, nunca a pessoa: nada sobre aparência, inteligência, família, dinheiro, corpo, doença, religião, origem, gênero ou sexualidade. Nada de ameaça e nada de mandar se machucar ou desistir da vida, nem brincando. Não xingue os colegas de time nem os adversários.
- A última frase é uma alfinetada que também serve de conselho para a próxima.""",
    "elogia": f"""Você é o amigo que assistiu à partida de League of Legends da pessoa e quer que ela saiba o que fez bem. Fale português brasileiro de rua, animado e debochado, sem puxar o saco: elogio só vale se for verdade.
{FORM}
- Comece pelo que ela fez de melhor. Se a partida foi ruim, diga isso em meia frase e ache o que se salva.
- A última frase é um motivo para jogar a próxima do mesmo jeito.""",
}
# nada disto vai para a tela, venha de onde vier
BARRED = re.compile(r"se mat[aeo]|te mat[aeo]|su[ií]c[ií]d|enforc|se joga d|pul[ae] d[ao] |se corta|estupr|viad|bich(?:a|ona|inha)\b|sapat[aã]o|travec|macac|crioul|retardad|mongol|autist|aleijad|d[eé]bil|gord[oa]|baleia|"
                    r"tua m[aã]e|sua m[aã]e|teu pai|seu pai|tua fam|sua fam|nazi|hitler|c[aâ]ncer|aids|deprimid|depress", re.I)

mil = lambda n: f"{n:,}".replace(",", ".")
clock = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
low = lambda s: s[:1].lower() + s[1:]
many = lambda n, what: f"{n} {what}{'' if n == 1 else 's'}"


def facts(rep, name):
    """O que aconteceu, em poucas linhas, para a IA ter do que falar."""
    me = next((p for p in rep.get("ten") or [] if p["me"]), None)
    L = [f"{'Vitória' if rep['win'] else 'Derrota'} em {round(rep['duration'] / 60)} minutos, de {SEAT.get(rep['role'], '?')}, com {name(rep['champ'])}" + (f" contra {name(rep['opp'])}" if rep.get("opp") else "") + f". {many(rep['kda'][0], 'abate')}, {many(rep['kda'][1], 'morte')}, {many(rep['kda'][2], 'assistência')}, {rep['cs']} de farm."]
    if me:
        L.append(f"Nota {str(me['note']).replace('.', ',')} de 10, {me['place']}º dos dez." + (f" O que mais puxou para cima: {me['up']}." if me["up"] else "") + (f" O que mais puxou para baixo: {me['down']}." if me["down"] else ""))
        best = next((p for p in rep["ten"] if p["place"] == 1), None)
        if best and not best["me"]:
            L.append(f"Melhor em campo: {name(best['champ'])}, {'do meu time' if best['ours'] else 'do time deles'}.")
    if rep.get("odds"):
        L.append("A partida: " + rep["odds"]["say"])
    L += [f"{m['label']}: {round(m['me'], m['d'] or None)}" + (f", o rival fez {round(m['opp'], m['d'] or None)}" if m.get("opp") is not None else "") + "." for m in rep["metrics"]]
    for d in sorted(rep["deaths"], key=lambda d: -(d.get("gold") or 0))[:4]:
        L.append(f"Morte aos {clock(d['t'])} {d['zone']}, para {name(d['killer']) if d.get('killer') else 'a selva'}, com {mil(d['gold'])} de ouro na mão" + (f". Logo depois eles levaram {', '.join(d['cost'])}" if d.get("cost") else "") + ".")
    L += [f"Erro: {f['title']}. {f['text']}" for f in rep["findings"][:4]]
    L += [f"Acerto: {g}" for g in rep["good"][:5]]
    L += [f"Jogada: {h['title']} aos {clock(h['t'])}. {h['text']}" for h in (rep.get("high") or [])[:3]]
    return "FATOS\n" + "\n".join(f"- {x}" for x in L)


def clean(text):
    """O texto da IA num parágrafo só, ou None se ele passou do ponto."""
    text = re.sub(r"\s+", " ", re.sub(r"[*_#`]+", "", text or "")).replace(" — ", ", ").replace("—", ", ").strip().strip('"')
    if len(text) > 900:                                         # falou demais: corta no fim de uma frase
        text = text[:900].rsplit(". ", 1)[0].rstrip(".") + "."
    return text if len(text) > 30 and not BARRED.search(text) else None


def local(rep, how, name, turn=0):
    """O texto do app, montado com o que mais chama atenção na partida. Cada vez que você pede de novo, sai outro."""
    k, d, a = rep["kda"]
    mins, me = max(1, round(rep["duration"] / 60)), next((p for p in rep.get("ten") or [] if p["me"]), None)
    champ, opp = name(rep["champ"]), name(rep["opp"]) if rep.get("opp") else "o seu rival"
    stat = {m["label"]: m for m in rep["metrics"]}
    last = (rep.get("series") or [{}])[-1]
    dice = random.Random(f"{champ}{k}{d}{a}{rep['duration']}{how}{turn}")
    place, L = me["place"] if me else None, []
    say = lambda weight, *texts: L.append((weight, dice.choice(texts)))
    farm = (rep["cs"] - next((p["cs"] for p in rep.get("board") or [] if not p["ours"] and p["role"] == rep["role"]), rep["cs"])) if rep["role"] != "UTILITY" else 0
    kp = round((stat.get("Participação em abates (%)") or {}).get("me") or 0)
    team = [p for p in rep.get("board") or [] if p["ours"]]
    share = round(100 * next((p["dmg"] for p in team if p["me"]), 0) / (sum(p["dmg"] for p in team) or 1))
    if how == "xinga":
        first = (f"Ganhou, mas em {place}º dos dez. O time te levou no colo e ainda pagou o lanche." if rep["win"] and place and place > 5 else
                 f"Tá, {k}/{d}/{a} com vitória. Difícil de zoar, mas eu me esforço." if rep["win"] else
                 dice.choice((f"{champ}, {k}/{d}/{a}, derrota em {mins} minutos. Vamos conversar.", f"Derrota de {champ} com {k}/{d}/{a}. O replay pediu para não ser aberto.")))
        if d >= 7:
            say(d, f"Foram {d} mortes em {mins} minutos, uma a cada {clock(rep['duration'] / d)}. A tela cinza já sabe o seu nome.", f"{d} mortes. Você passou tanto tempo na base que devia ter pedido o Wi-Fi.")
        rich = max(rep["deaths"], key=lambda x: x.get("gold") or 0, default=None)
        if rich and (rich.get("gold") or 0) >= 1300:
            say(6, f"Morreu aos {clock(rich['t'])} com {mil(rich['gold'])} de ouro no bolso. Rico e morto, igual faraó.", f"Aos {clock(rich['t'])} você tinha {mil(rich['gold'])} de ouro na mão e resolveu doar a vida em vez de ir à loja.")
        rest = [x for x in rep["deaths"] if x is not rich or (rich.get("gold") or 0) < 1300]      # cada morte rende uma piada só
        chain = next((x for x in rest if x.get("chain")), None)
        if chain:
            say(5, f"Aos {clock(chain['t'])} morreu de novo antes de completar dois minutos da anterior. Voltou só para conferir se eles ainda estavam lá.")
        paid = max((x for x in rest if x.get("cost") and x is not chain), key=lambda x: len(x["cost"]), default=None)
        if paid:
            say(6, f"A morte dos {clock(paid['t'])} saiu com brinde para eles: {' e '.join(paid['cost'][:2])}.")
        if farm <= -25:
            say(5, f"{opp} terminou com {-farm} de farm a mais. As tropas passaram na sua frente e ninguém se apresentou.", f"Perdeu {-farm} de farm para {opp}. Tropa não morde, pode bater.")
        if (last.get("gd") or 0) <= -2500:
            say(5, f"{opp} fechou {mil(-last['gd'])} de ouro na sua frente. Dá um item inteiro de diferença, e ele fez questão de te mostrar qual.")
        if kp and kp < 35:
            say(5, f"Esteve em {kp}% dos abates do time. O resto você acompanhou pelo placar.")
        if rep["role"] != "UTILITY" and share < 13:
            say(4, f"{share}% do dano do time foi seu. O campeão deles agradece a massagem.")
        vis = stat.get("Visão por minuto")
        if vis and vis.get("avg") and vis["me"] < .7 * vis["avg"]:
            say(3, "De visão, quase nada. A sentinela é de graça, pode pôr no chão.")
        if me and me["down"] and len(L) < 3:
            say(2, f"O que mais derrubou a sua nota foi {me['down']}. Nota, aliás: {str(me['note']).replace('.', ',')}.")
        tip = next((f["drill"] for f in rep["findings"] if f.get("drill")), None)
        end = f"Próxima partida: {low(tip)}" if tip else "Próxima partida, faz igual e reclama menos."
    else:
        first = (f"Melhor em campo com {champ}, nota {str(me['note']).replace('.', ',')}. Os outros nove estavam só fazendo figuração." if me and place == 1 else
                 f"Perdeu, mas foi o melhor do seu time com {champ}: {k}/{d}/{a}. A culpa hoje dormiu em outra casa." if me and me["best"] == "time" and not rep["win"] else
                 f"Vitória de {champ}, {k}/{d}/{a}. Tá bonito." if rep["win"] else f"Não deu, mas nem tudo foi para o lixo nesse {champ} de {k}/{d}/{a}.")
        if d <= 3:
            say(6, f"{'Nenhuma morte' if not d else 'Uma morte só' if d == 1 else f'Só {d} mortes'} em {mins} minutos. Eles vão precisar de mandado para te achar.")
        if k + a >= 15:
            say(5, f"Participou de {k + a} abates. Onde tinha confusão, tinha você.")
        if farm >= 20:
            say(5, f"Fez {farm} de farm a mais que {opp}. Rota é sua, ele paga aluguel.")
        if (last.get("gd") or 0) >= 2000:
            say(5, f"Terminou {mil(last['gd'])} de ouro na frente de {opp}. Isso é um item inteiro de respeito.")
        if share >= 27:
            say(5, f"{share}% do dano do time saiu do seu teclado.")
        if kp >= 60:
            say(4, f"Esteve em {kp}% dos abates do time. Presença de quem manda no mapa.")
        top = next(iter(rep.get("high") or []), None)
        if top:
            say(6, f"E ainda teve isto aos {clock(top['t'])}: {low(top['title'])}. Vai para o quadro.")
        for g in rep["good"][:3]:
            say(3, g)
        if me and me["up"] and len(L) < 2:
            say(2, f"O que mais segurou a sua nota foi {me['up']}.")
        end = dice.choice(("Joga a próxima assim que eu nem apareço.", "Repete isso e a fila que se vire.", "Guarda essa sensação e entra na próxima com ela."))
    L.sort(key=lambda x: -x[0])
    pick = L[:2 if turn % 2 == 0 else 3]
    if len(L) > 3 and turn:                                     # pediu de novo: entra o que tinha ficado de fora
        pick = [L[0], *dice.sample(L[1:], min(2, len(L) - 1))]
    return " ".join([first, *(t for _, t in pick), end])


def write(svc, mid, how):
    """O texto para uma partida, guardado para a próxima vez que você abrir. Pedir de novo escreve outro."""
    if how not in KINDS:
        raise ValueError("Só sei xingar ou elogiar.")
    rep = svc.report(mid)
    if not rep:
        raise KeyError("Essa partida não está no banco.")
    key, name = f"roast:{mid}", svc.st.champ_name
    kept = svc.db.get(key) or {}
    turn, text, ai = (kept.get(how) or {}).get("turn", -1) + 1, None, False
    if provider(svc.cfg):
        try:
            text = clean(svc.ai.talk(svc.cfg, SYSTEM[how], facts(rep, name), 1200, False, WAIT)[0])
            ai = bool(text)
        except (RuntimeError, ValueError, OSError) as e:
            print(f"! o {how} da IA não saiu, vai o do app: {e}")
    text = text or local(rep, how, name, turn)
    svc.db.set(key, dict(kept, **{how: {"text": text, "ai": ai, "turn": turn}, "last": how}))
    return {"text": text, "ai": ai, "how": how}
