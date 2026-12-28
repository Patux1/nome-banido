// Partidas: todas, de qualquer modo, com filtro. As do Rift nas filas do coach abrem a análise. As outras abrem o placar.
const boardOf = { kind: "", n: 40, seen: 0, reading: false, drawn: false };          // `seen`: quantas havia no último desenho. Chegou mais, a lista se refaz sozinha
const kdaOf = k => nf((k[0] + k[2]) / Math.max(1, k[1]), 1), perMin = g => g.duration ? nf(g.cs / g.duration * 60, 1) : "0";
const ended = g => g.early ? "Refeita" : g.place ? `${g.place}º lugar` : g.win ? "Vitória" : "Derrota";
const bagOf = l => l.slice(0, 6).map(i => i ? icon(i, 28) : '<span class="pic" style="--s:28px"></span>').join("");
const handOf = l => !l?.length ? "" : `<span class="hand">${l.map(c => `<span class="held" title="${esc(c.name)}${c.tier ? `, tier ${c.tier}` : ""}">${pic(c.icon, c.name, 26)}${c.tier ? `<i class="${"S+A".includes(c.tier) ? "full" : ""}" style="--c:${TIER_TINT[c.tier]}">${c.tier}</i>` : ""}</span>`).join("")}</span>`;
const modeOf = t => `<small class="mode">${esc(t)}</small>`;          // na tela estreita a data some, e o modo desce para baixo do campeão
/** A linha de uma partida que o coach não analisa. A das outras é a de sempre, com o nome da fila junto. */
const boardRow = g => `<a class="game ${g.early ? "void" : g.win ? "win" : "loss"}" href="#placar/${esc(g.id)}">
    <span class="vs">${champ(g.champ, 46)}</span>
    <span><b class="${g.early ? "dim" : g.win ? "up" : "down"}">${ended(g)}</b><small>${esc(cname(g.champ))}</small>${modeOf(g.name)}</span>
    <span class="num"><b>${g.kda.join(" / ")}</b><small>${kdaOf(g.kda)} de KDA</small></span>
    <span class="num farm"><b>${g.cs}</b><small>${perMin(g)} por min</small></span>
    <span class="bag">${bagOf(g.items)}</span>
    <span class="err"><span class="dim">${clock(g.duration)} de jogo${g.dmg ? `, ${nf(g.dmg)} de dano` : ""}</span>${handOf(g.cards)}${g.high ? `<small class="best">${g.high === 1 ? "1 highlight" : `${g.high} highlights`}</small>` : ""}</span>
    <span class="num mark">${markOf({ ...g, place: g.rank })}</span><span class="dim ago">${ago(g.ts)}<small>${esc(g.name)}</small></span></a>`;
async function viewGames() {
  boardOf.seen = S.board; boardOf.reading = !!S.jobs.climb?.running; boardOf.drawn = false;
  const [b, deep] = await Promise.all([api(`/api/board?kind=${boardOf.kind}&n=${boardOf.n}`), api("/api/matches"), loadFilm()]), by = Object.fromEntries(deep.map(g => [g.id, g]));
  if (location.hash !== "#partidas") return;                       // você já foi para outra tela
  main.onclick = null; boardOf.kind = b.kind; boardOf.drawn = true;
  if (!b.total) { main.innerHTML = `<h1>Partidas</h1>${noGames()}`; wirePull(); return; }
  const kinds = { "": `Todas <small class="num">${nf(b.total)}</small>`, ...Object.fromEntries(b.kinds.map(([k, t, n]) => [k, `${t} <small class="num">${nf(n)}</small>`])) }, s = b.sum;
  main.innerHTML = `<h1>Partidas</h1>
    <div class="bar kinds"><div class="field"><span>Modo de jogo</span>${seg("bkind", kinds, b.kind)}</div></div>
    ${s ? `<dl class="stats num bsum"><div><dt>Vitórias em ${games(s.n)}</dt><dd>${nf(s.wins / s.n * 100)}%</dd></div><div><dt>KDA</dt><dd>${kdaOf(s.kda)}</dd></div><div><dt>Tempo de jogo</dt><dd>${nf(s.time / 3600, 1)}h</dd></div>
      <div><dt>Mais jogados</dt><dd class="row">${s.champs.map(([c, n, w]) => `<span title="${esc(cname(c))}: ${games(n)}, ${nf(w / n * 100)}% de vitória">${champ(c, 32)}</span>`).join("")}</dd></div></dl>` : ""}
    ${b.plain && !S.config.queues.includes(400) && !S.demo ? `<div class="note"><p>As normais ficam só com o placar. Se quiser, o coach analisa as próximas e as mais recentes também, e elas passam a contar nas suas médias.</p><button class="btn" data-normals>Analisar as normais também</button></div>` : ""}
    ${boardOf.reading ? `<p class="dim" role="status" style="margin-top:12px">Lendo o resto do seu histórico no cliente do LoL. As partidas mais antigas ainda estão chegando.</p>` : ""}
    <div class="games allgames">${b.rows.map(g => g.deep && by[g.id] ? gameRow({ ...by[g.id], label: g.name }) : boardRow(g)).join("")}</div>
    ${b.of > b.rows.length ? `<p class="more"><button class="btn" data-older>Mostrar mais</button> <span class="dim">${nf(b.rows.length)} de ${nf(b.of)}</span></p>` : ""}`;
  main.onclick = async e => {
    const k = e.target.closest('[data-seg="bkind"] button');
    if (k) { boardOf.kind = k.dataset.v; boardOf.n = 40; return viewGames(); }
    if (e.target.closest("[data-older]")) { boardOf.n += 80; return viewGames(); }
    if (e.target.closest("[data-normals]")) try { await api("/api/settings", { queues: [...S.config.queues, 400] }); await refresh(); toast("Combinado. Elas entram assim que o cliente do LoL responder."); viewGames(); } catch (x) { toast(x.message); }
  };
}

// ---------- o placar de uma partida que o coach não analisa ----------
async function viewScore(id) {
  main.innerHTML = '<p class="dim">Buscando o placar no cliente do LoL.</p>';
  let g; const back = '<p><a href="#partidas">Voltar para as partidas</a></p>';
  try { [g] = await Promise.all([api("/api/board/game?id=" + encodeURIComponent(id)), loadFilm()]); } catch (e) { main.innerHTML = `<div class="empty"><h2>O placar completo não veio</h2><p>${esc(e.message)}</p>${back}</div>`; return; }
  if (!location.hash.endsWith(id)) return;
  const top = Math.max(1, ...g.teams.flatMap(t => t.players.map(p => p.dmg))), farm = g.teams.some(t => t.players.some(p => p.cs)), many = g.teams.length > 2, noted = g.teams.some(t => t.players.some(p => p.note));
  const highs = (g.high || []).filter(h => filmOf(boardClip({ ...h, match: g.id, deep: false }))).map(h => ({ ...h, match: g.id, deep: false }));
  const row = p => `<tr class="${p.me ? "me" : ""}"><td><span class="pname">${champ(p.champ, 34)}<span><b>${esc(cname(p.champ))}</b><small>${p.me ? "você" : esc(p.who)}</small></span></span><td class="num kdacol">${p.kda.join(" / ")}<small>${kdaOf(p.kda)}</small>${noted ? `<td class="num markcol">${p.note ? `<b class="${noteTone(p.note[0])}">${note1(p.note[0])}</b><small class="${p.note[2] ? "crown" : ""}">${p.note[2] === "campo" ? "melhor em campo" : p.note[2] ? "melhor do time" : `${p.note[1]}º`}</small>` : ""}` : ""}
      <td class="dmgcol num">${nf(p.dmg)}<i style="width:${(p.dmg / top * 100).toFixed(1)}%"></i><td class="num gold2 right">${nf(p.gold)}${farm ? `<td class="num gold2 right">${p.cs}` : ""}<td class="bagcol"><span class="bag">${bagOf(p.items)}</span>${handOf(p.cards)}</tr>`;
  const sums = t => `<span class="dim num">${nf(t.kills)} ${t.kills === 1 ? "abate" : "abates"}, ${nf(t.gold)} de ouro</span>`;
  const table = body => `<div class="sheet"><table class="placar ${noted ? "noted" : ""}"><thead><tr><th>Campeão<th>KDA${noted ? "<th>Nota" : ""}<th>Dano em campeões<th class="gold2 right">Ouro${farm ? '<th class="gold2 right">Farm' : ""}<th class="bagcol">Itens</tr></thead>${body}</table></div>`;
  main.innerHTML = `<div class="head"><span class="vs">${champ(g.champ, 64)}</span><div><h1>${ended(g)} com ${esc(cname(g.champ))}</h1><p class="dim">${esc(g.name)}, ${ago(g.ts)}, ${clock(g.duration)} de jogo</p></div>
      <div class="kda num"><b>${g.kda.join(" / ")}</b>${g.dmg ? `<p class="dim">${nf(g.dmg)} de dano</p>` : ""}</div></div>
    ${g.cards.length ? `<section class="panel" style="margin-top:16px"><h2>Suas cartas</h2><ul class="mycards">${g.cards.map(c => `<li>${c.tier ? seal(c.tier, 30) : ""}${pic(c.icon, c.name, 30)}<span>${esc(c.name)}</span></li>`).join("")}</ul></section>` : ""}
    ${highs.length ? `<section style="margin-top:18px"><h2>Highlights</h2><div class="highgrid" style="margin-top:12px">${highs.map(h => highCard(h, boardClip(h), "")).join("")}</div></section>` : ""}
    ${many ? `<section class="panel squad" style="margin-top:16px"><h2>Todos os times</h2>${table(g.teams.map(t => `<tbody><tr class="rank"><td colspan="6"><b class="${t.ours ? "up" : ""}">${t.place ? `${t.place}º lugar` : "Time"}${t.ours ? ", o seu time" : ""}</b> ${sums(t)}</tr>${t.players.map(row).join("")}</tbody>`).join(""))}</section>`
    : g.teams.map(t => `<section class="panel squad" style="margin-top:16px"><h2 class="${t.ours ? "up" : "down"}">${t.ours ? "Seu time" : "Eles"}${sums(t)}</h2>${table(`<tbody>${t.players.map(row).join("")}</tbody>`)}</section>`).join("")}
    ${g.why ? `<div class="note"><p>${esc(g.why)}</p></div>` : ""}
    ${g.deep ? `<p style="margin-top:14px"><a href="#partida/${esc(g.id)}">Ver a análise do coach</a></p>` : `<p class="help" style="margin-top:14px">Este é o placar do próprio cliente do LoL.${noted ? " A nota sai dele: abates, mortes, dano e ouro, comparando só quem jogou esta partida." : ""} O coach só analisa Summoner's Rift, nas filas marcadas em Ajustes.</p>`}${back}`;
  wireClips();
}
