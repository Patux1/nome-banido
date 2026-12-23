"""O coach que escreve: monta o dossiê da partida e o que se pede para a IA. Sem chave de IA, dá para copiar o dossiê e colar em qualquer conversa.

Quem acha os erros é o app (review.py e reader.py), em cima do que o LoL registrou. A IA entra depois, para ligar os pontos, explicar o porquê e
responder pergunta. Por isso ela recebe a partida inteira, e não só a lista de mortes.
"""
from .ledger import Ledger
from .reader import SEAT, clock, mil
from .review import ROLE_PT

WHO = """Você é analista de League of Legends: revisa partida de time profissional e sabe explicar para quem joga ranqueada. Fala português brasileiro informal, direto e bem-humorado, e trata a pessoa por você.
Você pensa em macro antes de mecânica. O que você sabe e usa:
- Toda decisão se paga em ondas, tempo e gente. Pergunte sempre: o que o time ganhou com isso, o que perdeu do outro lado, e quem ficou com um a mais.
- Relógio: Dragão nasce aos 5:00 e volta 5 minutos depois de cair; Vastilarvas aos 8:00; Arauto aos 15:00; Barão aos 20:00 e volta 6 minutos depois. Quem prepara 60 a 90 segundos antes (onda empurrada, volta à base, visão) escolhe a luta. Quem chega na hora aceita a que tem.
- Se não dá para disputar, troca: torre, o objetivo do outro lado ou os acampamentos deles. Objetivo entregue de graça é erro; objetivo trocado muitas vezes é acerto.
- Topo: manda na lateral. Só sai com a onda batendo na torre deles e jogada certa. Teleporte sem retorno custa a rota e a torre. Depois dos 14, ou a torre cai ou ele puxa dois.
- Caçador: joga pelo lado que tem rota forte e pelo próximo objetivo. Viu o deles de um lado, responde do outro. Rota que já virou não se salva com mais uma morte.
- Meio: chega primeiro nos dois lados do mapa. Limpa a onda e anda antes do rival. Nunca sair da rota é erro mesmo ganhando farm.
- Atirador: a torre e o objetivo caem na velocidade dele. Entra por último na luta, e só fica sozinho na lateral se os cinco deles estão no mapa.
- Suporte: tempo e visão. Anda quando o atirador volta para a base ou a onda está empurrada, e aparece também no lado de cima. Longe da luta depois dos 15 ele não ajuda ninguém.
- Vantagem se fecha com ondas laterais empurradas e o próximo objetivo, não caçando abate.
Nenhuma posição é mais importante que outra: cobre as cinco com o mesmo rigor, e diga o que quem lê podia fazer mesmo quando o erro foi de um colega.
Regras que você não quebra: use só fatos do dossiê, sempre com o minuto. Abates, torres e objetivos têm hora e lugar exatos; a posição de cada um é registrada uma vez por minuto, então "estava longe" é seguro e "estava a caminho" é hipótese. Não invente habilidade usada, recarga, sentinela, conversa nem intenção. Causa que não está registrada você chama de hipótese. Não elogie por educação e não humilhe ninguém."""
SHAPE = {
    1: "Responda em até 120 palavras, em um ou dois parágrafos: o que decidiu a partida e a única coisa que a pessoa deve mudar na próxima. Nada além disso.",
    2: "Responda em até 330 palavras, em parágrafos curtos: 1) como a partida foi decidida; 2) o erro da pessoa que mais custou, com o minuto e o que fazer no lugar; 3) o que mais pesou no resto do time e o que ela podia ter feito com isso; 4) um foco só para a próxima.",
    3: "Responda em até 700 palavras, com um título curto por parte: A partida; Os seus erros (dois ou três, com minuto, o que você via naquela hora e o que fazer no lugar); O mapa, posição por posição; Os objetivos, dizendo qual dava para disputar, qual era para trocar e qual estava certo entregar; Treino da semana.",
    4: "Seja minucioso, em até 1.300 palavras, com um título curto por parte: A partida, minuto a minuto nos pontos em que ela mudou; Os seus erros, todos os que têm peso, do maior para o menor, com minuto, consequência e alternativa; Posição por posição, as cinco; Cada objetivo, com a decisão certa em cada um; As lutas, com a conta de gente em cada lado; O que você fez certo e deve repetir; Plano de treino com três itens que dá para medir."}
LONG = {1: 90, 2: 170, 3: 280, 4: 450}


def system(level=2):
    return f"{WHO}\nO que você recebe é o dossiê de uma partida já encerrada.\n{SHAPE.get(level, SHAPE[2])}"


def ask_system(level=2, season=False):
    what = "o resumo das últimas partidas da pessoa" if season else "o dossiê de uma partida já encerrada"
    return (f"{WHO}\nVocê recebe {what} e uma pergunta. Responda à pergunta, em até {LONG.get(level, 170)} palavras, começando pela resposta. Se o que falta para responder não está registrado, diga o que falta em uma frase e responda com o que dá. "
            "Pode ensinar um conceito geral do jogo quando ajudar, avisando que é conceito e não fato da partida. Sem título e sem repetir a pergunta.")


def summary(rep, st, style=None, deep=None, level=2):
    c, m, L = st.champ_name, rep.get("map"), []
    L += [f"PARTIDA: {'vitória' if rep['win'] else 'derrota'} em {clock(rep['duration'])}, patch {rep['patch']}. Eu jogo de {SEAT[rep['role']]}, com {c(rep['champ'])}, contra {c(rep['opp']) if rep['opp'] else '?'}. KDA {'/'.join(map(str, rep['kda']))}, {rep['cs']} de farm.",
          "Meus itens finais: " + ", ".join(st.item_name(i) for i in rep["items"] if i) + "."]
    if rep.get("board"):
        L.append("\nPLACAR (posição: meu time contra eles; abates/mortes/assistências, farm, ouro, dano, visão):")
        side = lambda ours, r: next((p for p in rep["board"] if p["ours"] == ours and p["role"] == r), None)
        show = lambda p: f"{c(p['champ'])}{' (EU)' if p['me'] else ''} {'/'.join(map(str, p['kda']))}, {p['cs']}, {mil(p['gold'])}, {mil(p['dmg'])}, {p['vis']}" if p else "?"
        L += [f"- {SEAT[r]}: {show(side(True, r))} | {show(side(False, r))}" for r in SEAT]
    gd = [s for s in rep["series"] if s["t"] and round(s["t"] / 60) % (5 if level < 4 else 3) == 0]
    L.append("Ouro, eu contra o rival e o meu time contra o deles: " + "; ".join(f"{round(s['t'] / 60)} min {s['gd']:+d} e {s['team']:+d}" for s in gd) + ".")
    if m:
        L.append("\nO PARECER DO APP: " + m["verdict"])
        L += [f"- {p['title']}: {p['text']}" for p in m["story"]]
        say = {"la": "lá", "perto": "por perto", "talvez": "talvez a caminho", "longe": "longe", "morto": "morto", "voltando": "recém-renascido"}
        L.append("\nOBJETIVOS (onde estava cada um do meu time no golpe final):")
        for o in m["objs"]:
            who = ", ".join(f"{'eu' if int(i) == m['me'] else SEAT[m['seats'][i if i in m['seats'] else str(i)][1]]} {say[s]}" for i, s in o["us"])
            L.append(f"- {clock(o['t'])} {o['name']}, {'nosso' if o['ours'] else 'deles'}. {o['text']} [{who}]")
        fights = [f for f in m["fights"] if f["lvl"] <= max(2, level)]
        L.append("\nLUTAS (abates nossos a deles, mudança na diferença de ouro):" if fights else "")
        L += [f"- {clock(f['t'])} {f['place']}: {f['for']} a {f['against']}, {f['swing']:+d} de ouro{'' if f['me'] else ', sem mim'}. {f['text']}" for f in fights]
        L.append("\nLEITURA POSIÇÃO POR POSIÇÃO:")
        for r in m["roles"]:
            notes = [f for f in r["notes"] if f["lvl"] <= max(3, level)]
            L.append(f"- {SEAT[r['role']].upper()}, {c(r['champ'])}{' (EU)' if r['me'] else ''}, {r['tag'].lower()}." + (" Os meus erros estão abaixo." if r["me"] else ""))
            L += [f"  Contra: {f['title']}. {f['text']}{Ledger.tell(f)}" for f in notes]
            L += [f"  A favor: {g}" for g in r["good"][:3]]
        if m["team"]:
            L.append("- TIME INTEIRO:")
            L += [f"  {f['title']}. {f['text']}{Ledger.tell(f)}" for f in m["team"]]
    L.append("\nMEUS ERROS, do mais caro para o mais barato (o ouro é estimativa: o que o erro pagou a eles, o que eu deixei de ganhar e o que eles levaram logo depois):")
    L += [f"- {f['title']}: {f['text']}{Ledger.tell(f)} (Treino sugerido: {f['drill']})" for f in rep["findings"] if f.get("lvl", 1) <= max(3, level)] or ["- nenhum relevante"]
    if rep["good"]:
        L.append("O que eu fiz bem: " + " ".join(rep["good"]))
    kinds = {"gank": "gank", "1v1": "mano a mano", "rota": "troca na rota", "pego": "pego sozinho", "luta": "em luta", "execucao": "execução"}
    L.append("\nMINHAS MORTES:" if rep["deaths"] else "\nNão morri nenhuma vez.")
    for d in rep["deaths"]:
        extra = [f"{mil(d['gold'])} de ouro sem gastar"]
        if d.get("hp") is not None:
            extra.append(f"{d['hp']}% de vida 3s antes")
        if d.get("alive"):
            extra.append(f"{d['alive'][0]} aliados vivos contra {d['alive'][1]}")
        if d["cost"]:
            extra.append("logo depois eles levaram " + ", ".join(d["cost"]))
        L.append(f"- {clock(d['t'])} {d['zone']}, {kinds[d['kind']]}, por {', '.join(map(c, d['foes'])) or 'ninguém'}; " + "; ".join(extra))
    if rep.get("high"):
        L.append("\nMINHAS MELHORES JOGADAS: " + " | ".join(f"{h['title']}. {h['text']}" for h in rep["high"][:4]))
    L.append("\nNÚMEROS (eu / rival / média da rota nas minhas partidas):")
    for x in rep["metrics"]:
        f = lambda v: "sem dado" if v is None else f"{v:.{x['d']}f}"
        L.append(f"- {x['label']}: {f(x['me'])} / {f(x['opp'])} / {f(x['avg'])}")
    if deep and deep.get("phases"):
        L.append("Fase por fase (eu / rival de rota):")
        val = lambda v, s: "sem dado" if v is None else f"{v:.{s['d']}f}{'%' if s['pct'] else ''}"
        for key, name in deep["phase_names"].items():
            row = [f"{s['label']} {val(s['me'], s)}/{val(s['foe'], s)}" for s in deep["phases"] if s["phase"] == key]
            if row:
                L.append(f"- {name}: " + ", ".join(row))
        f = deep.get("focus")
        if f:
            L.append(f"Estou treinando: {f['title']} ({f['label']}). Nesta partida: {val(f['value'], f)}, meta {val(f['goal'], f)}, {'bati' if f['ok'] else 'não bati'}.")
    if style:
        L.append("Meu estilo comparado com a rota (desvio): " + ", ".join(f"{k} {v:+.1f}" for k, v in style.items()))
    return "\n".join(x for x in L if x)


def season(d, st, reps, repeats, names):
    """As últimas partidas em texto, para a pergunta que não é de uma partida só."""
    c, L = st.champ_name, []
    L.append(f"ÚLTIMAS {len(reps)} PARTIDAS, da mais nova para a mais velha:")
    for r in reps:
        top = [f["title"][0].lower() + f["title"][1:] for f in r["findings"][:2]]
        L.append(f"- {'V' if r['win'] else 'D'} {c(r['champ'])} ({ROLE_PT[r['role']]}) contra {c(r['opp']) if r['opp'] else '?'}, {'/'.join(map(str, r['kda']))}, {r['cs']} de farm em {clock(r['duration'])}. {('Pesou: ' + '; '.join(top) + '.') if top else ''}")
    L.append("\nERROS QUE SE REPETEM (em quantas dessas partidas):")
    L += [f"- {names.get(e['code'], e['title'])}: {len(e['hits'])}" + (f", uns {e['cost']} de ouro somados" if e["cost"] else "") for e in repeats[:10]] or ["- nenhum"]
    if d.get("presence"):
        p = d["presence"]
        L.append(f"\nOBJETIVOS QUE ELES LEVARAM nessas partidas: {sum(p['lost'].values())}. Eu estava lá em {p['lost']['la']}, longe em {p['lost']['longe']}, morto em {p['lost']['morto']}, e em {p['lost']['talvez']} não dá para saber.")
    if d.get("mates"):
        L.append("O que mais pesou nos meus times: " + "; ".join(f"{x['who']}: {x['title'].lower()} ({x['n']})" for x in d["mates"]) + ".")
    if d.get("top"):
        L.append("\nPRIORIDADES DE TREINO que o app calculou: " + "; ".join(f"{t['title']} ({t['label'].lower()}, {t['phase']}, meta {t['goal']})" for t in d["top"]) + ".")
    if d.get("stats"):
        L.append("NÚMEROS (eu / rival de rota / nas vitórias / nas derrotas):")
        f = lambda v, s: "sem dado" if v is None else f"{v:.{s['d']}f}{'%' if s['pct'] else ''}"
        L += [f"- {s['label']} ({s['phase']}): {f(s['me'], s)} / {f(s['foe'], s)} / {f(s['win'], s)} / {f(s['loss'], s)}" for s in d["stats"]]
    return "\n".join(L)
