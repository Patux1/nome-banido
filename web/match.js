"use strict";
// A partida contada pelo coach e o quadro de highlights. O desenho do mapa e dos clipes vive no stage.js.
const KIND = { gank: "Gank", "1v1": "Mano a mano perdido", rota: "Troca perdida na rota", pego: "Pego longe do time", luta: "Morte em luta", execucao: "Execução" };
const LEVEL = { 1: "Só o que decidiu", 2: "Equilibrado", 3: "Detalhado", 4: "Não perdoa nada" };
const LEVEL_SAY = { 1: "Só o que mudou o resultado.", 2: "O que mais pesou em cada posição.", 3: "Também o que custou pouco, mas se repete.", 4: "Tudo o que foi registrado, até a luta de um abate só." };
const SEAT = { TOP: "topo", JUNGLE: "caçador", MIDDLE: "meio", BOTTOM: "atirador", UTILITY: "suporte" };
const roleIcon = (r, cls = "", say = "") => `<svg class="ri ${cls}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" role="img" aria-label="${esc(say)}"><title>${esc(say)}</title>${GLYPH[r]}</svg>`;
const times = l => l.length ? `<div class="times">${l.map(t => `<button data-t="${t}">${clock(t)}</button>`).join("")}</div>` : "";
let gameTab = "fim", G = null;                  // a aba aberta e a partida na tela

// um achado vira clipe: o trecho certo, com quem errou marcado
const noteClip = (f, n, focus) => { const [a, b, zoom, x, y] = f.clips[n]; return { g: G.map, cuts: [[a, b]], at: f.moments[n], zoom: zoom ? [x / 10, y / 10] : null, focus, title: f.title, text: f.text, drill: f.drill, match: G.id, patch: G.patch, x, y }; };

async function viewGame(id) {
  const [g] = await Promise.all([api("/api/match?id=" + encodeURIComponent(id)), loadFilm()]), m = g.map, reel = cutsOf(g.id); G = g; reels.clear();
  const tabs = { ...(g.odds || g.ten?.length ? { fim: ["Como foi"] } : {}), erros: ["Seus erros", g.findings.length], ...(m ? { rotas: ["Rota por rota"], lances: ["Objetivos e lutas"] } : {}), ...(g.high?.length ? { highs: ["Highlights", g.high.length] } : {}), numeros: ["Números"], ia: ["Pergunte ao coach"] };
  if (!tabs[gameTab]) gameTab = "erros";
  main.innerHTML = `<div class="head"><span class="vs" style="display:flex;gap:6px;align-items:end">${champ(g.champ, 64)}${g.opp ? champ(g.opp, 40) : ""}</span>
      <div><h1>${g.win ? "Vitória" : "Derrota"} com ${esc(cname(g.champ))}${g.opp ? " contra " + esc(cname(g.opp)) : ""}</h1>
      <p class="dim">${ago(g.ts)}, ${clock(g.duration)} de jogo, patch ${esc(patchName(g.patch))}${g.said ? `, o draft dava ${nf(g.said * 100)}%` : ""}${reel.length ? ", com vídeo" : g.live ? ", acompanhada ao vivo" : ""}. <a href="#placar/${esc(g.id)}" style="white-space:nowrap">Ver o placar</a></p>${myNote(g)}</div>
      <div class="kda num"><b>${g.kda.join(" / ")}</b><p class="dim">${g.cs} de farm</p></div>${roastButtons()}</div>
    <section class="panel roast" id="roast" ${g.roast?.last ? "" : "hidden"}>${roastBox(g.roast)}</section>${tiltLine(g.tilt)}${g.focus ? `<section class="panel focusbox" style="margin-top:16px"><div><h2>${g.focus.ok ? "Bateu a meta do treino" : "Ficou fora da meta do treino"}</h2><p class="dim">${esc(g.focus.title)}: ${num(g.focus.value, g.focus)} de ${esc(g.focus.label.toLowerCase())}, com meta de ${g.focus.up ? "pelo menos" : "no máximo"} ${num(g.focus.goal, g.focus)}.</p></div></section>` : ""}
    <div class="tabs gametabs" role="group" aria-label="Partes da análise">${Object.entries(tabs).map(([k, [t, n]]) => `<button type="button" data-tab="${k}" aria-pressed="${k === gameTab}">${t}${n ? ` <small class="num">${n}</small>` : ""}</button>`).join("")}</div>
    ${m ? `<div class="dial" id="dial"><span>Quão minucioso é o coach</span>${seg("level", LEVEL, String(S.config.coach_level))}<span class="dim" id="levelsay">${LEVEL_SAY[level()]}</span></div>` : ""}
    <div id="part"></div>
    <div id="field"><section class="theatre ${m ? "" : "nomap"} ${reel.length ? "cine" : ""}">${m ? `<div>${reel.length ? `<div class="cinehead"><p id="cinesay"></p><div class="seg" role="group" aria-label="O que mostrar"><button type="button" data-view="video" aria-pressed="true">Vídeo</button><button type="button" data-view="mapa" aria-pressed="false">Mapa</button></div></div>
        <div id="cinebox"><video id="cine" controls playsinline preload="metadata"></video><ul class="cuts">${reel.map((v, i) => `<li><button type="button" data-cut="${i}" aria-pressed="false"><b class="num">${clock(momentOf(v))}</b> ${esc(v.title)}</button></li>`).join("")}</ul></div>` : ""}<div class="mapside" ${reel.length ? "hidden" : ""}><canvas id="map" aria-label="Minimapa da partida no instante escolhido"></canvas><div class="deck"><button class="btn" id="roll">Tocar a partida</button><div class="seg" role="group" aria-label="Velocidade">${[[8, "8x"], [20, "20x"], [60, "60x"]].map(([k, t]) => `<button type="button" data-pace="${k}" aria-pressed="${k === 20}">${t}</button>`).join("")}</div></div></div></div>
      <div class="tale"><h2>O parecer</h2><p class="verdict">${esc(m.verdict)}</p><div id="story"></div></div>` : ""}</section>
    <section class="tape" aria-label="Linha do tempo da partida"><div id="strip"></div><div class="readout" id="read" aria-live="polite"></div></section></div>
    ${g.opp ? `<section class="panel" style="margin-top:22px"><h2>Caderno: contra ${esc(cname(g.opp))}</h2><p class="dim" style="margin-bottom:10px">${upper(record(g.duel || { n: 0 }))}${g.duel?.gd == null ? "" : `, ${goldAt14(g.duel)}`}. O que você escrever aqui aparece na próxima seleção contra ${esc(cname(g.opp))}.</p>${jotBox({ champ: g.opp, text: g.duel?.text })}</section>` : ""}`;
  tape(g);
  main.onclick = gameClick;
  showStory(); showPart();
}
const level = () => S.config.coach_level || 2;

// ---------- o vídeo da partida ----------
// os clipes dela: primeiro os highlights, depois os erros e os lances do parecer, cada grupo na ordem em que aconteceu
const cutsOf = id => film.list.filter(v => v.match === id && v.cuts.length && v.url).sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind) || cutStart(a) - cutStart(b)), ORDER = ["high", "erro", "lance", "replay"];
const cutStart = v => Math.max(0, Math.round(v.cuts[0][0] + 1.5));
/** O minuto do lance que o clipe mostra, o mesmo que aparece nos textos da análise. */
const momentOf = v => {
  const near = a => Math.abs(a - v.cuts[0][0]) < 5, h = (G.high || []).find(h => h.title === v.title && near(h.cuts[0][0]));
  if (h) return h.t;
  for (const f of G.findings) if (f.title === v.title) { const n = (f.clips || []).findIndex(c => near(c[0])); if (n >= 0) return f.moments[n]; }
  const p = v.kind === "lance" && (G.map?.story || []).find(p => p.t != null && p.t >= v.cuts[0][0] && p.t <= v.cuts.at(-1)[1]); if (p) return p.t;
  return cutStart(v);
};
/** Segundo do vídeo -> minuto da partida. */
const outFilm = (v, s) => { const c = v.cuts.filter(c => s >= c[2] - .05).at(-1) || v.cuts[0]; return Math.min(c[1], c[0] + s - c[2]); };
/** Prende o vídeo na linha do tempo: arrastar a linha procura o clipe daquele minuto, e tocar o vídeo leva a linha junto. */
function cinema(g, moved) {
  const vid = $("#cine"); if (!vid) return null; loud.set(vid);
  const list = cutsOf(g.id), say = $("#cinesay"), span = v => v.cuts.reduce((n, [a, b]) => n + b - a, 0); let cur = null;
  const tell = html => { say.innerHTML = html; document.querySelectorAll("[data-cut]").forEach((b, i) => b.setAttribute("aria-pressed", list[i] === cur)); };
  const load = (v, at, play) => {
    const go = () => { vid.currentTime = Math.max(0, at); if (play) vid.play().catch(() => {}); };
    if (cur !== v) { cur = v; vid.src = v.url; vid.onloadedmetadata = go; } else go();
    tell(`<b>${esc(v.title)}</b> <span class="dim">${v.kind === "high" ? "Highlight" : v.kind === "erro" ? "Erro" : v.kind === "lance" ? "Lance que pesou" : "Gravado do replay"}</span>`);
  };
  vid.ontimeupdate = () => { if (cur && !vid.paused) moved(outFilm(cur, vid.currentTime)); };
  vid.onerror = () => { if (cur) tell("Este vídeo não está mais na pasta."); };
  $(".cuts").onclick = e => { const b = e.target.closest("[data-cut]"); if (b) { const v = list[+b.dataset.cut]; moved(v.cuts[0][0] + 1.5); load(v, 0, true); } };
  $(".cinehead .seg").onclick = e => { const b = e.target.closest("[data-view]"); if (!b) return; const map = b.dataset.view === "mapa"; vid.pause(); $("#cinebox").hidden = map; $(".mapside").hidden = !map; $(".cinehead .seg").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); };
  return (t, play) => {
    const v = list.filter(v => v.cuts.some(([a, b]) => t >= a - 1 && t <= b + 1)).sort((a, b) => (b === cur) - (a === cur) || span(a) - span(b))[0];
    if (v) return load(v, (inFilm(v, t) ?? 0) - (play ? 2 : 0), play);
    vid.pause(); cur = null; tell(`<span class="dim">Aos ${clock(t)} não tem clipe. Escolha um abaixo, ou veja no mapa.</span>`);
  };
}
function showStory() {
  const box = $("#story"); if (!box) return;
  box.innerHTML = G.map.story.filter(p => p.lvl <= Math.max(1, level())).map(p => `<article><h3>${esc(p.title)}</h3><p>${esc(p.text)}${p.t != null ? ` <button class="linkish num" data-t="${p.t}">Ver aos ${clock(p.t)}</button>` : ""}</p></article>`).join("");
}
function showPart() {
  const box = $("#part"), field = $("#field"); if (!box) return;
  gameTab === "fim" ? field.before(box) : field.after(box);      // no Como foi, o resumo vem antes do mapa. Nas outras, o mapa é que dá o contexto da lista
  if ($("#dial")) $("#dial").hidden = !["erros", "rotas", "lances"].includes(gameTab);
  document.querySelectorAll("[data-tab]").forEach(b => b.setAttribute("aria-pressed", b.dataset.tab === gameTab));
  box.innerHTML = ({ fim: partAfter, erros: partMine, rotas: partRoles, lances: partPlays, highs: partHighs, numeros: partNumbers, ia: partAsk }[gameTab])();
  wireClips(box); if (gameTab === "ia") wireAsk(); if (gameTab === "fim") wireAfter();
}
const more = hidden => hidden > 0 && level() < 4 ? `<p class="more"><button class="btn" data-deeper>Ver mais ${hidden === 1 ? "um achado" : hidden + " achados"} no ${LEVEL[level() + 1]}</button></p>` : "";

/** O preço do erro em ouro. O que não dá para contar, como visão, fica sem preço. */
const costTag = f => f.cost == null ? "" : f.shared === 2 ? '<span class="cost dim" title="O ouro deste erro já está na conta de outro da lista">já contado</span>' : `<span class="cost num" title="${f.shared ? "Fora o que já está na conta de outro erro" : "Estimativa: o que o erro pagou a eles, o que você deixou de ganhar e o que eles levaram logo depois"}">−${nf(f.cost)} de ouro</span>`;
function findingCard(f, i) {
  const n = (f.clips || []).findIndex((_, k) => filmOf(noteClip(f, k, G.map?.me))), box = n >= 0 ? clipBox(noteClip(f, n, G.map.me)) : "";
  return `<article class="finding ${i < 3 ? "focus" : ""} ${box ? "filmed" : ""}" data-card="me.${i}">${box}<div><div class="priced"><h3>${esc(f.title)}</h3>${costTag(f)}</div><p>${esc(f.text)}</p><p class="do">${esc(f.drill)}</p>${times(f.moments)}</div></article>`;
}
/** De onde vêm os clipes desta partida, quando ela ainda não tem nenhum. */
function filmNote() {
  if (filmed(G.id) || S.demo) return "";
  if (S.film?.cutting) return '<p class="note">Cortando os clipes desta partida. Leva alguns segundos.</p>';
  const can = samePatch(G.patch) && film.state?.supported;
  return `<div class="note"><p>Esta partida não foi filmada, então não tem clipe. ${can ? "Dá para tirar do replay: o app abre, filma e fecha sozinho." : S.film?.on ? "As próximas são filmadas sozinhas." : ""}</p>${can ? '<button class="btn" data-filmall>Tirar do replay</button>' : S.film && !S.film.on ? '<a class="btn" href="#ajustes">Filmar as próximas</a>' : ""}</div>`;
}
/** Tudo desta partida que vale um clipe, para pedir ao replay de uma vez. */
const wantFilm = () => { const l = [...(G.high || []).filter(h => h.cuts.length === 1).map(h => highClip(h, G.map)), ...G.findings.filter(f => f.lvl <= level() && f.clips?.length).map(f => noteClip(f, 0, G.map.me))].map(c => ({ ...c, match: G.id, patch: G.patch })); return l.filter((c, i) => !l.slice(0, i).some(o => Math.abs(o.at - c.at) < 6)).slice(0, 10); };
function partMine() {
  const l = G.findings.filter(f => f.lvl <= level());
  const sum = G.findings.reduce((a, f) => a + (f.cost || 0), 0);
  return `<div class="review"><section>${filmNote()}${l.some(f => f.cost) ? `<p class="help bill">Do mais caro para o mais barato. O ouro é uma estimativa: soma o que o erro pagou a eles, o que você deixou de ganhar e o que eles levaram logo depois. Cada pedaço entra em um erro só. Tudo somado, uns <b class="num">${nf(sum)}</b> nesta partida.</p>` : ""}${l.map(f => findingCard(f, G.findings.indexOf(f))).join("") || `<p>${G.findings.length ? "Nada seu decidiu esta partida. Aumente o nível para ver o resto." : "Nenhum erro passou do limite. Ou você jogou muito, ou o inimigo dormiu. Vale olhar o mapa mesmo assim."}</p>`}
      ${more(G.findings.filter(f => f.lvl === level() + 1).length)}</section>
    <div class="side-col"><section><h2>O que deu certo</h2>${G.good.length ? `<ul class="plain" style="margin-top:10px">${G.good.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : '<p class="dim" style="margin-top:8px">Nada que se destacasse nos números.</p>'}</section>
      ${G.marks ? `<section><h2>Notas</h2><p class="help" style="margin:4px 0 10px">50 é a média de quem jogou essa rota nas suas partidas.</p><div class="marks2">${G.marks.map(([t, v]) => `<div><span>${t}</span><span class="row" style="gap:8px"><b class="num">${v}</b>${tier(v)}</span></div>`).join("")}</div></section>` : ""}
      ${filmed(G.id) ? `<section class="help">${HOWTO}</section>` : ""}</div></div>`;
}
const TAGC = { "Segurou o time": "up", "Fez a parte dele": "", "Fez a sua parte": "", "Deixou buracos": "warn", "Pesou contra": "down" };
function partRoles() {
  const m = G.map, team = m.team.filter(f => f.lvl <= level());
  const hidden = [...m.team, ...m.roles.flatMap(r => r.notes)].filter(f => f.lvl === level() + 1).length;
  const note = (f, focus, key) => `<li><div><div class="priced"><h4>${esc(f.title)}</h4>${costTag(f)}</div><p>${esc(f.text)}</p><p class="help">${esc(f.drill)}</p>${f.clips.length ? `<div class="times" data-note="${key}"><span class="dim">No mapa:</span>${f.moments.map((t, n) => f.clips[n] ? `<button data-n="${n}">${clock(t)}</button>` : "").join("")}</div>` : ""}</div></li>`;
  return `<p class="help" style="margin:0 0 14px">O ouro é uma estimativa do que cada erro custou ao time.</p><div class="rolegrid">${m.roles.map((r, n) => { const l = r.notes.filter(f => f.lvl <= level()); return `<section class="panel rolecard ${r.me ? "me" : ""}"><header>${champ(r.champ, 44)}<div><h3>${ROLE[r.role]}${r.me ? ", você" : ""}</h3><small class="dim">${esc(cname(r.champ))}${r.rival ? ` contra ${esc(cname(r.rival))}` : ""}</small></div><span class="tag ${TAGC[r.tag] || ""}">${esc(r.tag)}</span></header>
      ${r.me ? `<p>${G.findings.length ? `O que mais custou: ${esc(low(G.findings[0].title))}.` : "Nada seu passou do limite."} <button class="linkish" data-tab="erros">Ver os seus erros</button></p>` : l.length ? `<ul>${l.map(f => note(f, r.pid, `${n}.${r.notes.indexOf(f)}`)).join("")}</ul>` : `<p class="dim">Nada que pesasse neste nível.</p>`}
      ${r.good.length ? `<ul class="goods">${r.good.slice(0, level() < 3 ? 2 : 9).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</section>`; }).join("")}
      ${team.length ? `<section class="panel rolecard"><header><div><h3>O time inteiro</h3><small class="dim">Erros que não são de uma pessoa só</small></div></header><ul>${team.map(f => note(f, m.me, `team.${m.team.indexOf(f)}`)).join("")}</ul></section>` : ""}</div>${more(hidden)}`;
}
const low = s => s[0].toLowerCase() + s.slice(1);
const WAS = { la: "estava lá", perto: "estava por perto", talvez: "podia estar a caminho", longe: "estava longe", morto: "estava morto", voltando: "tinha acabado de renascer" };
const VERDICT = { livre: "Livre", disputado: "Na disputa", roubado: "Roubado", trocado: "Trocado", mortos: "Time morto", entregue: "Sem ninguém lá", desvantagem: "Em menor número", perdido: "Perdido na disputa" };
function partPlays() {
  const m = G.map, lv = level(), fights = m.fights.map((f, i) => ({ ...f, i })), big = fights.filter(f => f.lvl <= Math.max(2, lv)), l = lv === 1 ? big.sort((a, b) => Math.abs(b.swing) - Math.abs(a.swing)).slice(0, 3).sort((a, b) => a.t - b.t) : big;
  return `<section class="panel plays"><h2>Objetivos</h2><p class="help" style="margin:-6px 0 10px">Os cinco símbolos são o seu time na hora do golpe final: ${roleIcon("TOP", "la", "azul cheio")} estava lá, ${roleIcon("TOP", "talvez", "azul claro")} podia estar a caminho, ${roleIcon("TOP", "longe", "vermelho")} estava longe, ${roleIcon("TOP", "morto", "riscado")} estava morto.</p>
      <ul class="rows">${m.objs.map((o, i) => `<li><button class="btn go num" data-obj="${i}" aria-label="Ver o clipe: ${esc(o.name)}">${EYE}${clock(o.t)}</button><span class="what"><b>${esc(o.name)}</b><small class="${o.ours ? "up" : "down"}">${o.ours ? "Nosso" : "Deles"}, ${esc(low(VERDICT[o.verdict]))}</small></span>
        <span class="who">${o.us.map(([p, s]) => roleIcon(m.seats[p][1], s === "perto" ? "la" : s === "voltando" ? "morto" : s, `${+p === m.me ? "Você" : cap(SEAT[m.seats[p][1]])} ${WAS[s]}`)).join("")}</span><p>${esc(o.text)}</p></li>`).join("") || "<li><p>Ninguém levou objetivo nesta partida.</p></li>"}</ul></section>
    <section class="panel plays"><h2>${lv === 1 ? "As lutas que mais pesaram" : lv === 4 ? "Todas as lutas" : "Lutas"}</h2><ul class="rows">${l.map(f => `<li><button class="btn go num" data-fight="${f.i}" aria-label="Ver o clipe da luta aos ${clock(f.t)}">${EYE}${clock(f.t)}</button><span class="what"><b class="num ${f.for > f.against ? "up" : f.for < f.against ? "down" : ""}">${f.for} a ${f.against}</b><small>${esc(f.place)}</small></span>
        <span class="who num ${f.swing > 0 ? "up" : "down"}" title="Quanto a diferença de ouro entre os times mudou">${sign(f.swing)} de ouro</span><p>${f.me ? "" : '<span class="dim">Sem você.</span> '}${esc(f.text)}</p></li>`).join("") || '<li class="none"><p>Nenhuma luta grande nesta partida.</p></li>'}</ul>
      ${lv < 4 && fights.length > l.length ? `<p class="more"><button class="btn" data-deeper>Ver mais lutas no ${LEVEL[Math.max(3, lv + 1)]}</button></p>` : ""}</section>`;
}
const cap = s => s[0].toUpperCase() + s.slice(1);
const highClip = (h, g) => ({ g, cuts: h.cuts, at: h.at.at(-1) + .3, zoom: h.kind === "spree" ? null : [h.x / 10, h.y / 10], reach: h.kind === "backdoor" ? 900 : 640, focus: g.me, title: h.title, tags: h.tags, text: h.text, x: h.x, y: h.y, high: true });
const highCard = (h, clip, foot) => `<article class="panel high">${clipBox(clip)}<div class="hbody"><header>${seal(h.tier, 34, `${h.score} pontos`)}<h3>${esc(h.title)}</h3></header>
  ${h.tags.length ? `<p class="chips">${h.tags.map(t => `<em>${esc(t)}</em>`).join("")}</p>` : ""}<p>${esc(h.text)}</p>${h.victims.length ? `<p class="versus">${h.victims.slice(0, 5).map(v => champ(v, 28)).join("")}</p>` : ""}${foot}</div></article>`;
function partHighs() {
  return `${filmNote()}<div class="highgrid">${G.high.map(h => highCard(h, { ...highClip(h, G.map), match: G.id, patch: G.patch }, "")).join("")}</div>`;
}
const samePatch = p => film.state && film.state.patch === p.split(".").slice(0, 2).join(".");

function partNumbers() {
  const g = G;
  return `<div class="review"><section><h2>Contra o rival e contra a média</h2><table style="margin-top:8px"><thead><tr><th><th>Você<th>Rival<th>Média da rota</tr></thead><tbody>${g.metrics.map(m => {
        const ref = m.avg ?? m.opp, bad = ref != null && (m.low ? m.me > ref * 1.15 : m.me < ref * .88);
        return `<tr><td>${m.label}<td class="me ${bad ? "down" : ""}">${nf(m.me, m.d)}${bad ? " ▾" : ""}<td>${m.opp == null ? "" : nf(m.opp, m.d)}<td>${m.avg == null ? "" : nf(m.avg, m.d)}</tr>`;
      }).join("")}</tbody></table><p class="help" style="margin-top:8px">A média é de todos que jogaram nessa rota nas suas partidas, ou seja, gente do seu nível.</p></section>
      ${g.dmg ? `<section><h2>Tipo de dano</h2>${[["Causado", g.dmg.dealt], ["Sofrido", g.dmg.taken]].map(([t, [a, b, c]]) => { const s = a + b + c; return s ? `<p class="row num" style="justify-content:space-between;margin-top:10px"><span>${t}</span><span><span class="phys">${nf(a / s * 100)}% físico</span>, <span class="magic">${nf(b / s * 100)}% mágico</span>${c / s >= .05 ? `, ${nf(c / s * 100)}% verdadeiro` : ""}</span></p><div class="mix"><i style="width:${a / s * 100}%"></i><i class="true" style="width:${c / s * 100}%"></i></div>` : ""; }).join("")}</section>` : ""}</div>
    ${g.board ? `<section style="margin-top:34px"><h2>Placar</h2>${[true, false].map(o => `<div class="scroll panel" style="margin-top:10px"><table class="sort"><thead><tr><th>${o ? "Seu time" : "Eles"}<th>KDA<th>Farm<th>Ouro<th>Dano<th>Visão<th>Itens</tr></thead><tbody>${g.board.filter(p => p.ours === o).map(p => `<tr class="${p.me ? "mine" : ""}"><td><span class="item">${champ(p.champ, 32)}<span><b>${esc(cname(p.champ))}</b><small class="dim" style="display:block">${ROLE[p.role]}, nível ${p.lv}</small></span></span><td>${p.kda.join(" / ")}<td>${p.cs}<td>${nf(p.gold)}<td>${nf(p.dmg)}<td>${p.vis}<td><span class="bag">${p.items.map(i => i ? icon(i, 26) : '<span class="pic" style="--s:26px"></span>').join("")}</span></tr>`).join("")}</tbody></table></div>`).join("")}</section>` : ""}
    ${g.phases ? `<section style="margin-top:34px"><h2>Fase por fase, contra o seu rival</h2>${Object.entries(g.phase_names).map(([k, t]) => { const l = g.phases.filter(s => s.phase === k); return l.length ? `<details class="panel all"><summary>${esc(t)}</summary><table><thead><tr><th><th>Você<th>Rival</tr></thead><tbody>${l.map(s => { const d = s.foe == null || s.up == null ? 0 : (s.me - s.foe) * (s.up ? 1 : -1); return `<tr><td>${esc(s.label)}<td class="me ${d > 0 ? "up" : d < 0 ? "down" : ""}">${num(s.me, s)}<td>${num(s.foe, s)}</tr>`; }).join("")}</tbody></table></details>` : ""; }).join("")}</section>` : ""}`;
}

// ---------- pergunte ao coach ----------
const talks = {};                                // conversa de cada partida, enquanto o app está aberto. "" é a conversa sobre todas
const askBox = (key, ideas, hint) => S.config.ai ? `<div id="log" class="log" aria-live="polite">${(talks[key] || []).map(turnBox).join("")}</div><div class="chips ideas">${ideas.map(q => `<button type="button" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <form id="askform" class="row"><input name="q" maxlength="400" placeholder="${hint}" aria-label="Pergunta" autocomplete="off"><button class="btn main">Perguntar</button></form>` : '<p class="dim" style="margin-top:8px">Precisa de uma chave de IA. A do Gemini tem cota gratuita. <a href="#ajustes">Colocar uma chave</a></p>';
function partAsk() {
  const ai = S.config.ai;
  const ideas = [G.win ? "O que quase perdeu esta partida?" : "Por que a gente perdeu?", "O que eu fazia no lugar do meu maior erro?", ...(G.map ? ["Quem mais pesou no meu time, e o que eu podia fazer com isso?"] : []), "O que eu treino na próxima?"];
  return `<div class="review"><section><h2>Análise da IA</h2><p class="coach" id="coach" style="margin:10px 0 14px">${G.coach ? esc(G.coach) : ai ? "A IA ainda não leu esta partida. Ela recebe tudo o que está nas outras abas e escreve como um analista, no nível de detalhe que você escolheu." : "O parecer, os erros e a leitura do mapa já são do coach do app, e funcionam sem nada. Com uma chave de IA em Ajustes, um modelo de linguagem também conta a partida e responde às suas perguntas."}</p>
      <div class="row">${ai ? `<button class="btn main" id="ask">${G.coach ? "Pedir de novo" : "Pedir a análise"}</button>` : '<a class="btn" href="#ajustes">Colocar uma chave</a>'}<button class="btn" id="copy">Copiar o dossiê</button></div>
      <p class="help" style="margin-top:10px">O dossiê é tudo o que o coach sabe desta partida, em texto. Dá para colar em qualquer IA.</p></section>
    <section><h2>Pergunte sobre a partida</h2>${askBox(G.id, ideas, "Escreva a sua pergunta")}</section></div>`;
}
const turnBox = t => `<article><p class="q">${esc(t.q)}</p><p class="coach ${t.bad ? "down" : ""}">${t.a ? esc(t.a) : '<span class="dim">Pensando na partida</span>'}</p></article>`;
function wireAsk() {
  const id = G.id;
  $("#copy").onclick = async () => {
    try {
      const { text } = await api("/api/summary", { id });
      try { await navigator.clipboard.writeText(text); toast("Dossiê copiado. Cole em uma conversa com a IA que você usa."); }
      catch { $("#coach").textContent = text; toast("O navegador não deixou copiar. O texto está na tela: copie manualmente."); }
    } catch (e) { toast(e.message); }
  };
  if ($("#ask")) $("#ask").onclick = async e => {
    const b = e.target; b.disabled = true; b.textContent = "Lendo a partida";
    try { const { text } = await api("/api/coach", { id }); if (G.id === id) { G.coach = text; if ($("#coach")) $("#coach").textContent = text; } } catch (x) { toast(x.message); }
    b.disabled = false; b.textContent = "Pedir de novo";
  };
  wireTalk(id);
}
function wireTalk(id, extra = {}) {
  const f = $("#askform"); if (!f) return;
  const send = async q => {
    q = q.trim(); if (!q || f.busy) return;
    const log = talks[id] ||= [], t = { q }; f.busy = true; log.push(t); $("#log").innerHTML = log.map(turnBox).join(""); f.q.value = ""; $("button", f).disabled = true;
    try { t.a = (await api("/api/ask", { ...extra, id, q, log: log.slice(0, -1).filter(x => x.a && !x.bad).slice(-5) })).text; } catch (x) { t.a = x.message; t.bad = true; }
    f.busy = false; if (f.isConnected && $("#log")) { $("#log").innerHTML = log.map(turnBox).join(""); $("#askform button").disabled = false; $("#log").lastElementChild.scrollIntoView({ block: "nearest" }); }
  };
  f.onsubmit = e => { e.preventDefault(); send(f.q.value); };
  $(".ideas").onclick = e => { const b = e.target.closest("[data-q]"); if (b) send(b.dataset.q); };
}

// ---------- cliques e linha do tempo ----------
async function setLevel(v) {
  S.config.coach_level = v; $("#levelsay").textContent = LEVEL_SAY[v]; document.querySelectorAll('[data-seg="level"] button').forEach(b => b.setAttribute("aria-pressed", +b.dataset.v === v)); showStory(); showPart();
  try { await api("/api/settings", { coach_level: v }); } catch (x) { toast(x.message); }
}
function gameClick(e) {
  const roast = e.target.closest("[data-roast]"); if (roast) return askRoast(roast.dataset.roast);
  const q = s => e.target.closest(s), t = q("[data-tab]"), l = q('[data-seg="level"] button'), chip = q(".times button"), obj = q("[data-obj]"), fight = q("[data-fight]");
  if (t) { gameTab = t.dataset.tab; showPart(); if (t.classList.contains("linkish")) $("#part").scrollIntoView({ block: "start" }); else if (scrollY > $(".gametabs").offsetTop) $(".gametabs").scrollIntoView({ block: "start" }); return; }
  if (l) return setLevel(+l.dataset.v);
  if (q("[data-deeper]")) return setLevel(Math.min(4, gameTab === "lances" ? Math.max(3, level() + 1) : level() + 1));
  if (q("[data-filmall]")) return askFilm(wantFilm());
  if (obj) { const o = G.map.objs[obj.dataset.obj], a = Math.max(0, o.t - 32); seek(o.t); return openClip({ g: G.map, cuts: [[a, Math.min(G.duration, o.t + 8)]], at: o.t, focus: G.map.me, title: `${o.name} ${o.ours ? "do seu time" : "deles"}`, text: o.text, match: G.id, patch: G.patch, x: o.pit === "baixo" ? 9866 : 5007, y: o.pit === "baixo" ? 4414 : 10471 }); }
  if (fight) { const f = G.map.fights[fight.dataset.fight], k = G.map.kills.find(k => Math.abs(k[0] - f.t) < 1.2); seek(f.t); return openClip({ g: G.map, cuts: [[Math.max(0, f.t - 12), Math.min(G.duration, f.end + 7)]], at: f.t, zoom: k && f.end - f.t < 40 ? [k[1], k[2]] : null, reach: 820, focus: G.map.me, title: `Luta ${f.place}, ${f.for} a ${f.against}`, text: f.text, match: G.id, patch: G.patch, x: k ? k[1] * 10 : 7400, y: k ? k[2] * 10 : 7400 }); }
  if (chip) {
    const note = q("[data-note]"), card = q("[data-card]");
    if (note) { const [r, n] = note.dataset.note.split("."), who = r === "team" ? null : G.map.roles[r], f = (who ? who.notes : G.map.team)[n]; return openClip(noteClip(f, +chip.dataset.n, who ? who.pid : G.map.me)); }
    const at = +chip.dataset.t; seek(at);
    if (card && G.map) {                          // troca o clipe do cartão pelo desse momento
      const f = G.findings[card.dataset.card.split(".")[1]], n = f.moments.indexOf(at), old = $(".clip", card), box = document.createElement("div");
      if (f.clips?.[n]) box.innerHTML = clipBox(noteClip(f, n, G.map.me));
      if (old && box.firstElementChild) { old.replaceWith(box.firstElementChild); wireClips(card); $(".clip", card).roll(); }
      else showTop();                              // sem vídeo desse momento no cartão: mostra lá em cima
      card.querySelectorAll(".times button").forEach(b => b.setAttribute("aria-pressed", b === chip));
    }
    return;
  }
  const jump = q("[data-t]"); if (jump) { seek(+jump.dataset.t, true); showTop(); }
}
let seek = () => {};
const showTop = () => ($(".theatre > div") || $(".tape")).scrollIntoView({ block: "center" });
function tape(g) {
  const strip = $("#strip"), read = $("#read"), dur = g.duration;
  let now = g.findings.find(f => f.moments.length)?.moments[0] ?? 0, map = null, pace = 20, told = 0;
  if (g.map && $("#map")) map = new Stage.Scene($("#map"), g.map, { cuts: [[0, dur]], at: now, speed: pace, onpaint: t => { if (map?.running) { now = t; place(); if (performance.now() - told > 150) { told = performance.now(); say(t); } } }, onend: () => { $("#roll").textContent = "Tocar a partida"; now = dur; place(); say(dur); } });
  const stops = [...new Set(g.findings.flatMap(f => f.moments).concat(g.deaths.map(d => d.t)))].sort((a, b) => a - b);
  let X;
  function draw() {
    const W = strip.clientWidth, H = 268, L = W < 600 ? 14 : 20, R = W - L, top = 74, bot = 200, mid = (top + bot) / 2;
    const peak = Math.max(1000, ...g.series.map(s => Math.abs(s.gd))), y = v => mid - v / peak * (bot - top) / 2;
    X = { to: t => L + t / dur * (R - L), from: px => Math.max(0, Math.min(dur, (px - L) / (R - L) * dur)) };
    const pts = g.series.filter(s => s.t <= dur + 30).map(s => [X.to(Math.min(s.t, dur)), y(s.gd)]);
    const line = pts.map(p => p.map(n => n.toFixed(1)).join(",")).join(" "), area = `${pts[0][0]},${mid} ${line} ${pts.at(-1)[0]},${mid}`;
    const mark = (t, yy, ours, big, label) => `<path d="${big ? "M0-7 7 0 0 7-7 0z" : "M-4-4h8v8h-8z"}" transform="translate(${X.to(t).toFixed(1)} ${yy})" fill="var(--${ours ? "up" : "down"})" stroke="var(--night)" stroke-width="2"><title>${esc(label)}</title></path>`;
    const every = W < 600 ? 10 : 5;
    strip.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" tabindex="0" role="slider" aria-label="Minuto da partida" aria-valuemin="0" aria-valuemax="${dur}">
      <defs><clipPath id="hi"><rect x="0" y="0" width="${W}" height="${mid}"/></clipPath><clipPath id="lo"><rect x="0" y="${mid}" width="${W}" height="${H}"/></clipPath></defs>
      <text x="${L}" y="18">Objetivos e torres: azul é do seu time, vermelho é deles</text>
      ${g.towers.map(o => mark(o.t, 42, o.ours, false, `${o.name} ${o.ours ? "para o seu time" : "para o inimigo"} aos ${clock(o.t)}`)).join("")}
      ${g.objs.map(o => mark(o.t, 42, o.ours, true, `${o.name} ${o.ours ? "para o seu time" : "para o inimigo"} aos ${clock(o.t)}`)).join("")}
      <line x1="${L}" x2="${R}" y1="${mid}" y2="${mid}" stroke="var(--line)"/>
      <g fill-opacity=".22"><polygon points="${area}" fill="var(--up)" clip-path="url(#hi)"/><polygon points="${area}" fill="var(--down)" clip-path="url(#lo)"/></g>
      <g fill="none" stroke-width="2" stroke-linejoin="round"><polyline points="${line}" stroke="var(--up)" clip-path="url(#hi)"/><polyline points="${line}" stroke="var(--down)" clip-path="url(#lo)"/></g>
      <text x="${L + 10}" y="${top - 2}">${sign(peak)} de ouro na frente do rival</text><text x="${L + 10}" y="${bot + 4}">${sign(-peak)}</text>
      ${g.takes.map(k => `<path d="M0-5 5 4-5 4z" transform="translate(${X.to(k.t).toFixed(1)} 222)" fill="${k.assist ? "none" : "var(--up)"}" stroke="var(--up)" stroke-width="1.5"><title>${k.assist ? "Assistência" : "Abate"} em ${esc(cname(k.victim))} aos ${clock(k.t)}</title></path>`).join("")}
      ${g.deaths.map(d => `<path d="M-5-5 5 5M5-5-5 5" transform="translate(${X.to(d.t).toFixed(1)} 222)" stroke="var(--down)" stroke-width="3" stroke-linecap="round"><title>Morte aos ${clock(d.t)}</title></path>`).join("")}
      ${Array.from({ length: Math.floor(dur / 60 / every) + 1 }, (_, i) => i * every).map(m => `<text x="${X.to(m * 60)}" y="256" text-anchor="${!m ? "start" : X.to(m * 60) > R - 24 ? "end" : "middle"}">${m} min</text>`).join("")}
      <g id="head"><line y1="28" y2="238" stroke="var(--gold)" stroke-width="2"/><path d="M-7 28h14l-7 9z" fill="var(--gold)"/></g></svg>`;
    const svg = $("svg", strip);
    let down = false;
    const at = e => X.from((e.clientX - svg.getBoundingClientRect().left) * W / svg.getBoundingClientRect().width);
    const snap = t => { const s = stops.find(x => Math.abs(X.to(x) - X.to(t)) < 9); return s ?? t; };
    svg.onpointerdown = e => { down = true; svg.setPointerCapture(e.pointerId); seek(snap(at(e))); };
    svg.onpointermove = e => { if (down) seek(snap(at(e))); };
    svg.onpointerup = svg.onpointercancel = () => down = false;
    svg.onkeydown = e => { const d = { ArrowRight: 10, ArrowLeft: -10, PageUp: 60, PageDown: -60 }[e.key]; if (d) { e.preventDefault(); seek(Math.max(0, Math.min(dur, now + d))); } };
    place();
  }
  function place() {
    $("#head").setAttribute("transform", `translate(${X.to(now).toFixed(1)} 0)`);
    $("svg", strip).setAttribute("aria-valuenow", Math.round(now)); $("svg", strip).setAttribute("aria-valuetext", clock(now));
  }
  const roll = cinema(g, t => { now = t; place(); if (performance.now() - told > 200) { told = performance.now(); say(t); } });
  seek = (t, play) => { now = t; place(); roll?.(t, play); if (map) { map.show(t); $("#roll").textContent = "Tocar a partida"; } say(t); };
  const say = t => {
    const s = g.series.reduce((a, b) => Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a);
    const d = g.deaths.find(x => Math.abs(x.t - t) < 3), o = g.objs.find(x => Math.abs(x.t - t) < 8);
    let text = "Arraste a linha dourada ou pule para o próximo erro.";
    if (d) {
      text = `${KIND[d.kind]} ${d.zone}${d.foes.length ? ", por " + list3(d.foes.map(cname)) : ""}. ${d.exact ? "" : "Uns "}${nf(d.gold)} de ouro na mão.`;
      if (d.hp != null) text += ` ${d.hp}% de vida três segundos antes.`;
      if (d.alive) text += ` ${d.alive[0]} do seu time vivos contra ${d.alive[1]} deles.`;
      if (d.swing != null && d.swing <= -300) text += ` No minuto seguinte, o seu time perdeu ${nf(-d.swing)} de vantagem de ouro.`;
      if (d.cost.length) text += ` Logo depois o inimigo levou: ${d.cost.join(", ")}.`;
    } else if (o) text = `${o.name} ${o.ours ? "para o seu time" : "para o inimigo"}. ${o.there ? "Você participou." : o.dead ? "Você estava morto." : "Você não participou."}`;
    read.innerHTML = `<span class="clock num">${clock(t)}</span><dl class="num"><div><dt>Ouro vs. rival</dt><dd class="${s.gd < 0 ? "down" : "up"}">${sign(s.gd)}</dd></div><div><dt>Farm</dt><dd>${s.cs} a ${s.ocs}</dd></div><div><dt>Nível</dt><dd>${s.lv} a ${s.olv}</dd></div><div><dt>Ouro do time</dt><dd class="${s.team < 0 ? "down" : "up"}">${sign(s.team)}</dd></div></dl>
      <p class="say">${esc(text)}</p><div class="acts"><button class="btn" data-go="-1" ${stops.some(x => x < t - 1) ? "" : "disabled"}>Erro anterior</button><button class="btn" data-go="1" ${stops.some(x => x > t + 1) ? "" : "disabled"}>Próximo erro</button><button class="btn" data-go="r">Ver no replay</button></div>`;
  };
  read.onclick = async e => {
    const k = e.target.closest("[data-go]")?.dataset.go; if (!k) return;
    if (k === "r") return watchReplay({ match: g.id, cuts: [[Math.max(0, now - 15), now + 5]] });
    const n = k === "1" ? stops.find(x => x > now + 1) : stops.filter(x => x < now - 1).at(-1);
    if (n != null) { seek(n, true); $(`[data-go="${k}"]:not(:disabled)`, read)?.focus(); }
  };
  draw(); seek(now);
  if (map) {
    $("#roll").onclick = e => { if (map.running) { map.stop(); e.target.textContent = "Tocar a partida"; } else { if (now >= dur - 1) now = 0; map.t = now; map.speed = pace; map.play(false); e.target.textContent = "Pausar"; } };
    $(".mapside .seg").onclick = e => { const b = e.target.closest("[data-pace]"); if (b) { pace = map.speed = +b.dataset.pace; $(".mapside .seg").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); } };
    new ResizeObserver(() => { if (map.canvas.isConnected) map.fit(); }).observe(map.canvas);
  }
  let rw = strip.clientWidth;
  new ResizeObserver(() => { if (strip.isConnected && strip.clientWidth !== rw) { rw = strip.clientWidth; draw(); } }).observe(strip);
}

// ---------- highlights ----------
const H = { list: [], group: "", champ: "", mode: "", by: "score", show: 24 };
const GROUPS_H = { "": "Tudo", abates: "Abates", lutas: "Lutas", objetivos: "Objetivos", torres: "Torres", video: "Só com vídeo" };
// a que o coach analisou abre na análise. As outras, no placar, se a partida já apareceu no histórico
const matchOf = h => h.deep !== false ? "#partida/" + h.match : h.match.startsWith("vivo_") ? "" : "#placar/" + h.match;
const boardClip = h => ({ ...highClip(h, h.stage), many: h.kind === "spree", match: h.match, patch: h.patch, link: matchOf(h) });
const outcome = h => h.place ? `<b class="${h.win ? "up" : "down"}">${h.place}º lugar</b>` : h.win == null ? "" : `<b class="${h.win ? "up" : "down"}">${h.win ? "Vitória" : "Derrota"}</b>`;
async function viewHighlights() {
  const [l] = await Promise.all([api("/api/highlights"), loadFilm()]); H.list = l; H.show = 24; main.onclick = null;
  if (!l.length) { main.innerHTML = `<h1>Highlights</h1><div class="empty"><h2>${S.mine ? "Nenhuma jogada passou da régua ainda" : "Nenhuma partida ainda"}</h2><p>${S.mine ? "Aqui entram sequência de abates, objetivo roubado, backdoor, luta ganha com menos gente e coisas do tipo. Vale qualquer modo de jogo. Jogue mais uma." : "Abra o cliente do LoL e faça login. O app encontra o seu histórico e separa as jogadas sozinho."}</p></div>`; return; }
  const champs = [...new Set(l.map(h => h.champ))].sort((a, b) => cname(a).localeCompare(cname(b), "pt-BR"));
  if (H.champ && !champs.includes(+H.champ)) H.champ = "";
  const seen = new Set(l.map(h => h.mode)), kinds = Object.fromEntries((S.film?.modes || []).filter(m => seen.has(m[0])).map(([k, t]) => [k, t])), order = Object.keys(kinds);
  if (H.mode && !kinds[H.mode]) H.mode = "";
  main.innerHTML = `<h1>Highlights</h1><p class="dim">As suas melhores jogadas, tiradas de ${games(new Set(l.map(h => h.match)).size)}.${film.list.length ? " " + HOWTO : ""}</p>
    <div class="bar"><div class="field"><span>Tipo de jogada</span>${seg("hgroup", GROUPS_H, H.group)}</div>
      ${order.length > 1 ? `<label class="field"><span>Modo de jogo</span><select id="hmode"><option value="">Todos</option>${order.map(k => `<option value="${k}" ${k === H.mode ? "selected" : ""}>${esc(kinds[k])}</option>`).join("")}</select></label>` : ""}
      <label class="field"><span>Campeão</span><select id="hchamp"><option value="">Todos</option>${champs.map(c => `<option value="${c}" ${String(c) === H.champ ? "selected" : ""}>${esc(cname(c))}</option>`).join("")}</select></label>
      <div class="field"><span>Ordem</span>${seg("hby", { score: "Melhores", ts: "Mais novas" }, H.by)}</div></div><div id="hout"></div>`;
  $("#hchamp").onchange = e => { H.champ = e.target.value; H.show = 24; drawHighs(); };
  if ($("#hmode")) $("#hmode").onchange = e => { H.mode = e.target.value; H.show = 24; drawHighs(); };
  main.onclick = e => {
    const b = e.target.closest("[data-seg] button");
    if (b) { H[{ hgroup: "group", hby: "by" }[b.closest("[data-seg]").dataset.seg]] = b.dataset.v; H.show = 24; b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); drawHighs(); }
    if (e.target.closest("[data-moreh]")) { H.show += 24; drawHighs(); }
    if (e.target.closest("[data-folder]")) api("/api/clips/folder", {}).catch(x => toast(x.message));
  };
  drawHighs();
}
function drawHighs() {
  const out = $("#hout"); if (!out) return;
  reels.clear();
  const own = H.group === "video" ? film.list.filter(v => v.own) : [];
  const l = H.list.filter(h => (!H.group || (H.group === "video" ? filmOf(boardClip(h)) : h.group === H.group)) && (!H.champ || h.champ === +H.champ) && (!H.mode || h.mode === H.mode)).sort((a, b) => H.by === "ts" ? b.ts - a.ts || a.t - b.t : b.score - a.score || b.ts - a.ts);
  const foot = h => `<footer><span class="row" style="gap:8px;flex-wrap:nowrap">${champ(h.champ, 26)}<small>${outcome(h)} ${h.kda.join("/")}, ${ago(h.ts)}<br>${esc(h.mode_name)}</small></span>${matchOf(h) ? `<a href="${esc(matchOf(h))}">Abrir a partida</a>` : ""}</footer>`;
  const seen = l.filter(h => filmOf(boardClip(h))), blind = H.group === "video" ? [] : l.filter(h => !seen.includes(h)), [top, ...rest] = seen, more = Math.max(rest.length, blind.length) - H.show;
  const empty = H.group === "video" ? ["Nenhum clipe ainda", S.film?.on ? "Jogue uma partida com o app aberto. Ele filma, corta as suas melhores jogadas e elas aparecem aqui." : "Ligue a gravação em Ajustes. A próxima partida já rende clipes."] : ["Nada com esse filtro", "Troque o tipo de jogada, o modo ou o campeão."];
  out.innerHTML = `${top ? `<section class="panel hero-high">${clipBox(boardClip(top))}<div class="hbody"><header>${seal(top.tier, 44, `${top.score} pontos`)}<h2>${esc(top.title)}</h2></header>${top.tags.length ? `<p class="chips">${top.tags.map(t => `<em>${esc(t)}</em>`).join("")}</p>` : ""}<p>${esc(top.text)}</p>${top.victims.length ? `<p class="versus">${top.victims.slice(0, 5).map(v => champ(v, 34)).join("")}</p>` : ""}<ol class="beats still">${beats(boardClip(top)).slice(0, 6).map(b => `<li><b class="num">${clock(b.t)}</b><span>${b.html}</span></li>`).join("")}</ol>${foot(top)}</div></section>` : ""}
    ${rest.length ? `<div class="highgrid">${rest.slice(0, H.show).map(h => highCard(h, boardClip(h), foot(h))).join("")}</div>` : ""}
    ${blind.length ? `<section class="blind">${seen.length ? '<h2>Sem vídeo</h2>' : ""}<p class="dim">${S.demo ? "No modo demo não existe partida para filmar." : `São de partidas que o app não filmou, ou de vídeos que já saíram para dar lugar a outros.${S.film?.on ? " As próximas vêm com vídeo." : ""}`}</p><ul>${blind.slice(0, H.show).map(h => `<li>${seal(h.tier, 34, `${h.score} pontos`)}${champ(h.champ, 38)}<span><b>${esc(h.title)}</b>${h.tags.length ? ` <small>${esc(h.tags.join(", "))}</small>` : ""}<p class="dim">${esc(h.text)}</p></span><span class="versus">${h.victims.slice(0, 5).map(v => champ(v, 24)).join("")}</span><span class="tail"><small>${outcome(h)} ${esc(h.mode_name)}, ${ago(h.ts)}</small>${matchOf(h) ? `<a href="${esc(matchOf(h))}">Abrir a partida</a>` : ""}</span></li>`).join("")}</ul></section>` : ""}
    ${more > 0 ? `<p class="more"><button class="btn" data-moreh>Mostrar mais ${Math.min(24, more)}</button></p>` : ""}
    ${own.length ? `<section style="margin-top:28px"><h2>Gravados por você no LoL</h2><div class="highgrid" style="margin-top:12px">${own.map(v => `<article class="panel high"><video src="${esc(v.url)}" controls preload="metadata" playsinline></video><div class="hbody"><p>${esc(v.title)}</p>${v.match ? `<footer><span></span><a href="#partida/${esc(v.match)}">Abrir a partida</a></footer>` : ""}</div></article>`).join("")}</div></section>` : ""}
    ${!l.length && !own.length ? `<div class="empty"><h2>${empty[0]}</h2><p>${empty[1]}</p></div>` : ""}
    ${film.list.length && film.state?.folder ? `<p class="help" style="margin-top:18px">Os vídeos ficam em ${esc(film.state.folder)}. <button class="linkish" data-folder>Abrir a pasta</button></p>` : ""}`;
  wireClips(out);
  if (top && !matchMedia("(prefers-reduced-motion: reduce)").matches) $(".hero-high .clip", out)?.roll();
}

// ---------- gravar do replay ----------
async function askFilm(clips) {
  const l = clips.filter(c => !c.many && !filmOf(c)), st = film.state, box = $("#stage");
  if (S.demo) return toast("No modo demo não existe replay de verdade para gravar.");
  if (!l.length) return toast("Tudo o que dava para gravar daqui já está em vídeo.");
  if (st.busy) return toast("Já tem uma gravação em andamento. Espere ela terminar.");
  if (!st.supported) return toast("A gravação só funciona no Windows, onde o LoL roda.");
  const mins = Math.max(1, Math.round((70 + l.reduce((a, c) => a + c.cuts[0][1] - c.cuts[0][0] + 10, 0)) / 60)), off = st.ready === false;
  if (box.open) await new Promise(ok => { const end = box.onclose; box.onclose = () => { end?.(); ok(); }; box.close(); });      // o aviso de fechou chega depois, e apagaria a pergunta
  box.innerHTML = `<form method="dialog" class="ask"><h2>Gravar ${l.length === 1 ? "esta jogada" : `${l.length} jogadas`} em vídeo</h2>
    <p>O app baixa o replay da partida pelo cliente do LoL, abre na sua tela, leva a câmera até o lance e grava. Deve levar cerca de ${mins === 1 ? "um minuto" : mins + " minutos"}, e nesse tempo não passe o mouse por cima do replay: isso solta a câmera.</p>
    ${off ? '<p>Falta ligar uma opção do próprio LoL, chamada <b>EnableReplayApi</b>. É ela que deixa um programa controlar o replay. Só vale para replay, não muda nada nas suas partidas, e o app guarda uma cópia do arquivo antes. O jogo precisa estar fechado.</p>' : ""}
    <div class="row"><button class="btn main" value="go">${off ? "Ligar e gravar" : "Gravar"}</button><button class="btn" value="">Agora não</button></div></form>`;
  box.returnValue = ""; box.onclick = e => { if (e.target === box) box.close(""); }; box.showModal();
  box.onclose = async () => {
    const go = box.returnValue === "go"; box.innerHTML = ""; if (!go) return;
    try {
      if (off) await api("/api/clips/enable", {});
      await api("/api/clips", { id: l[0].match, moments: l.map(c => ({ a: c.cuts[0][0], b: c.cuts[0][1], x: c.x, y: c.y, who: c.focus, title: c.title })) });
      followFilm();
    } catch (x) { toast(x.message); }
  };
}
let filming = 0;
/** Acompanha a gravação no canto da tela, em qualquer página. */
async function followFilm() {
  clearTimeout(filming); const box = $("#filming");
  let st; try { st = await api("/api/clips"); } catch { filming = setTimeout(followFilm, 3000); return; }
  const was = film.list.length; film.list = st.list; film.state = st;
  const j = st.job; box.hidden = !st.busy;
  if (st.busy) {
    box.innerHTML = `<b>${esc(j.text)}</b><div class="goal"><i style="width:${Math.round(100 * j.done / Math.max(1, j.total))}%"></i></div><button class="linkish" id="stopfilm">Parar</button>`;
    $("#stopfilm").onclick = () => api("/api/clips/stop", {}).catch(() => {});
    filming = setTimeout(followFilm, 1200);
  } else if (j.ended) {
    toast(j.error || (j.kind === "watch" ? (st.ready ? "Replay no ponto." : "O replay está abrindo. Para o app pular direto para o lance, ligue o controle do replay em Ajustes.") : "") || `${j.made === 1 ? "Vídeo pronto" : `${j.made} vídeos prontos`}. ${j.made ? "É só abrir a jogada de novo." : ""}`);
    if (st.list.length !== was) { if (G && location.hash.startsWith("#partida")) showPart(); else if (location.hash.startsWith("#highlights")) drawHighs(); }
  }
}
async function watchReplay(c) {
  if (S.demo) return toast("No modo demo não existe replay de verdade para abrir.");
  try { await api("/api/replay", { id: c.match, t: c.cuts[0][0] }); followFilm(); } catch (x) { toast(x.message); }
}
