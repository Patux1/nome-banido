"use strict";
// Os dois times lado a lado, no simulador e no Ao vivo: tipo de dano, sinergias e de onde vem a vantagem.
const DMG = [["phys", "físico"], ["magic", "mágico"], ["true", "verdadeiro"]];
/** A barra do tipo de dano de cada time. `hold` é quanto as suas resistências seguram agora, com a partida rolando. `small` cabe embaixo da chance, no simulador. */
function mixBox(ours, theirs, { hold, small } = {}) {
  if (!ours && !theirs) return "";
  const row = (t, m, tone) => { if (!m) return ""; const who = i => m.who[i].slice(0, 3).map(c => esc(cname(c))), say = i => `${m.mix[i]}% ${DMG[i][1]}${who(i).length ? `, de ${list3(who(i))}` : ""}`;
    return `<div class="dmgrow"><p><b class="${tone}">${t}</b>${m.n < 5 ? `<span class="dim">com ${m.n} de 5 campeões</span>` : ""}</p><div class="bars" role="img" aria-label="${t}: ${DMG.map((_, i) => say(i)).join("; ")}">${DMG.map(([k], i) => m.mix[i] ? `<i class="${k}" style="flex:${m.mix[i]}" title="${say(i)}">${m.mix[i] > 5 ? m.mix[i] + "%" : ""}</i>` : "").join("")}</div></div>`; };
  const wall = ["armadura", "resistência mágica"], most = (t, k) => t?.n > 2 ? t.mix.slice(0, 2).findIndex(v => v >= k) : -1, a = most(ours, 74), b = most(theirs, 62);
  const tip = [a >= 0 ? `O seu time causa quase só dano ${DMG[a][1]}, então eles vão acumular ${wall[a]}.` : "", b >= 0 ? `Contra eles, ${wall[b]} rende mais.` : theirs?.n > 2 ? "O dano deles é dividido: uma resistência só não resolve." : ""].filter(Boolean).join(" ");
  const how = `${hold ? "Pelos campeões e pelos itens de agora." : "Pelo que esses campeões causaram nas partidas que o app já leu e, em quem ainda não apareceu nelas, pelo kit."} É estimativa, e costuma errar uns 5 pontos.`;
  return `<section class="panel"><h2>Tipo de dano</h2>${row("Seu time", ours, "up")}${row("Eles", theirs, "down")}<p class="legend" ${small ? `title="${how}"` : ""}>${DMG.map(([k, t]) => `<span><i class="${k}"></i>${upper(t)}</span>`).join("")}</p>
    ${tip ? `<p class="tip">${tip}</p>` : ""}${small ? "" : `<p class="help">${hold ? `As suas resistências seguram ${hold[0]}% do físico e ${hold[1]}% do mágico. ` : ""}${how}</p>`}</section>`;
}
/** Uma linha por dupla que joga junto: os dois rostos e uma palavra. Azul ajuda você: dupla boa do seu time, ou fraca do deles. */
function pairsBox(t) {
  if (!t?.pairs?.length) return "";
  const tone = p => p.level == null ? "dim" : (p.ours ? ["up", "up", "", "down"] : ["down", "down", "", "up"])[p.level], sum = o => t.pairs.filter(p => p.ours === o && p.pts != null).reduce((a, p) => a + p.pts, 0), both = [true, false].every(o => t.pairs.some(p => p.ours === o && p.pts != null)), gap = sum(true) - sum(false);
  const side = (o, name, c) => { const l = t.pairs.filter(p => p.ours === o); return `<div><h3 class="${c}">${name}</h3>${l.length ? `<ul class="duos">${l.map(p => `<li title="${esc(cname(p.a))} e ${esc(cname(p.b))}: ${p.pts == null ? "poucos jogos juntos no OP.GG" : `${pp(p.pts)} ${Math.abs(p.pts) === 1 ? "ponto" : "pontos"} de vitória além do que os dois já rendem, em ${games(p.n)} no OP.GG`}"><span class="duo">${champ(p.a, 32)}${champ(p.b, 32)}</span><b class="${tone(p)}">${p.level == null ? "Sem dados" : t.levels[p.level]}</b></li>`).join("")}</ul>` : '<p class="dim">Faltam campeões.</p>'}</div>`; };
  return `<section class="panel"><h2>Sinergias</h2>${both ? `<p class="tip">${Math.abs(gap) < .8 ? "Os dois times combinam parecido." : gap > 0 ? "O seu time combina mais." : "O time deles combina mais."}</p>` : ""}<div class="two">${side(true, "Seu time", "up")}${side(false, "Eles", "down")}</div></section>`;
}
/** De onde vem a chance: uma barra por rota, que puxa para o lado de quem leva vantagem. */
function edgeBox(c) {
  if (!c?.parts?.length) return "";
  const lanes = Object.keys(ROLE).map(r => c.parts.find(p => p.kind === "rota" && p.role === r)).filter(Boolean).map(p => ({ a: p.a, b: p.b, label: ROLE[p.role], pts: p.pts, say: `${games(p.n)} no OP.GG` }));
  const duos = c.parts.filter(p => p.kind === "dupla"), hand = c.parts.find(p => p.kind === "mao"), rows = [...lanes];
  if (duos.length) rows.push({ label: "Sinergias", pts: Math.round(duos.reduce((t, p) => t + p.pts, 0) * 10) / 10, say: "a soma das duplas dos dois times" });
  if (hand) rows.push({ a: hand.a, label: "Sua experiência", pts: hand.pts, say: `${hand.n ? games(hand.n) + " seus, " : ""}${nf(hand.mastery)} pontos de maestria` });
  const max = Math.max(2.5, ...rows.map(r => Math.abs(r.pts))), face = id => id ? champ(id, 34) : '<span class="pic none" style="--s:34px"></span>';
  return `<section class="panel"><h2>Vantagens</h2><ul class="edges">${rows.map(r => { const w = Math.abs(r.pts) / max * 50, mine = r.pts >= 0; return `<li title="${esc(r.label)}: ${r.say}">${face(r.a)}<span class="pullbar" role="img" aria-label="${esc(r.label)}: ${Math.abs(r.pts) < .1 ? "empate" : `${pp(Math.abs(r.pts))} para ${mine ? "vocês" : "eles"}`}"><small>${esc(r.label)}</small><i class="${mine ? "l" : "r"}" style="width:${w.toFixed(1)}%"></i></span>${face(r.b)}<b class="num ${Math.abs(r.pts) < .1 ? "dim" : mine ? "up" : "down"}">${pp(r.pts)}</b></li>`; }).join("")}</ul>
    <p class="help">Em pontos de chance de vitória. A barra puxa para o lado de quem leva vantagem: azul é o seu time, vermelho é o deles.</p></section>`;
}
