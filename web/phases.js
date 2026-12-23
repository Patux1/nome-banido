"use strict";
// Coach, aba Fase a fase: a partida em pedaços de sete minutos, cada um com nota, os números que puxam ela e como eles vêm mudando.
const FZ = { role: "", queue: "", side: "weak", phase: null, key: null, wide: 10, all: false, data: null };
const COACH = { "": "Resumo", fases: "Fase a fase" };
const coachTabs = at => `<h1>Coach</h1><div class="tabs">${Object.entries(COACH).map(([k, t]) => `<a href="#coach${k ? "/" + k : ""}" ${k === at ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</div>`;
const QUEUE = { 420: "Solo/duo", 440: "Flex", 400: "Normal", 430: "Normal às cegas", 480: "Partida Rápida", 490: "Partida Rápida" };
const mood = v => v >= 55 ? "up" : v <= 45 ? "down" : "even";
const shown = (v, s) => s.diff ? sign(Math.round(v)) : num(v, s);
// quem não vira treino aponta para o número da família que vira
const TRAIN = { loss: "deaths", dead: "deaths", gain: "kp", ka: "kp", gpm: "cs", xpm: "cs", gd: "cs", xd: "cs" };

async function viewPhases() {
  if (S.jobs.reread?.running) {                          // versão nova: as contas ainda estão sendo refeitas, e metade das partidas não conta a história certa
    main.innerHTML = coachTabs("fases") + `<div class="empty" role="status"><h2>Refazendo as contas</h2><p>O app está relendo as suas partidas com os números novos. Leva alguns segundos.</p></div>`;
    return setTimeout(async () => { if (location.hash !== "#coach/fases") return; try { S = await api("/api/state"); } catch { } if (location.hash === "#coach/fases") route(); }, 900);
  }
  const d = FZ.data = await api(`/api/sevens?role=${FZ.role}&queue=${FZ.queue}`);
  if (!d.phases.length || d.games.length < 3) { main.innerHTML = coachTabs("fases") + `<div class="empty"><h2>Poucas partidas ainda</h2><p>Esta aba precisa de pelo menos 3 partidas na mesma rota. ${d.games.length ? `Tem ${d.games.length}.` : "Jogue com o app aberto, ou abra o cliente do LoL para ele ler o seu histórico."}</p></div>`; return; }
  FZ.role = d.role; FZ.queue = d.queue;
  const n = d.games.length, roles = Object.fromEntries(Object.entries(ROLES_UI).filter(([r]) => d.roles[r]));
  if (!d.phases.some(p => p.key === FZ.phase)) FZ.phase = null;
  main.innerHTML = coachTabs("fases") + `<div class="bar fzbar"><div class="field"><span>Rota</span>${seg("fzrole", roles, d.role)}</div>
      ${Object.keys(d.queues).length > 1 ? `<div class="field"><span>Fila</span>${seg("fzqueue", Object.fromEntries(Object.keys(d.queues).map(q => [q, QUEUE[q] || "Outra"])), String(d.queue))}</div>` : ""}
      <div class="field last"><span>Mostrar</span>${seg("fzside", { weak: "O que melhorar", strong: "Pontos fortes" }, FZ.side)}</div></div>
    <dl class="stats num fzsum"><div><dt>${n === 1 ? "partida" : "partidas"} na ${(QUEUE[d.queue] || "fila").toLowerCase()}</dt><dd>${n}</dd></div><div><dt>de vitórias</dt><dd>${nf(d.wins / n * 100)}%</dd></div>
      <div class="tens"><dt>Últimas ${Math.min(10, n)}</dt><dd>${d.last.map(([c, w, l]) => `<span title="${esc(cname(c))}: ${tally(w, l)}">${champ(c, 30)}<small><b class="up">${w}V</b> <b class="down">${l}D</b></small></span>`).join("")}</dd></div></dl>
    <div class="fzcards" role="group" aria-label="Fases da partida"></div><section class="panel fzbox"></section><section class="fzlast"></section>
    <p class="help fzhow">A nota vai de 0 a 100, e 50 é a média do seu elo: os outros ${d.others} jogadores da sua rota nas suas ${QUEUE[d.queue] === "Solo/duo" || QUEUE[d.queue] === "Flex" ? "ranqueadas" : "partidas"}, que o LoL junta pelo nível. "Melhor que 40%" quer dizer que, pegando uma partida sua e uma deles ao acaso, a sua sai melhor em 40 de cada 100 vezes. Visão e dano o LoL só informa no total da partida, então ficam no Resumo.</p>`;
  main.onclick = fzClick;
  fzDraw();
}
function fzClick(e) {
  const s = e.target.closest("[data-seg] button"), card = e.target.closest("[data-phase]"), lead = e.target.closest("[data-lead]"), row = e.target.closest("[data-stat]"), wide = e.target.closest("[data-wide]"), t = e.target.closest("[data-fztrain]");
  if (s) {
    const k = s.closest("[data-seg]").dataset.seg;
    if (k === "fzside") { FZ.side = s.dataset.v; FZ.phase = FZ.key = null; s.parentNode.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b === s)); return fzDraw(); }
    if (k === "fzrole") FZ.role = s.dataset.v; else FZ.queue = s.dataset.v;
    FZ.phase = FZ.key = null; return viewPhases();
  }
  const back = (sel, fn) => { fn(); fzDraw(); $(sel)?.focus({ preventScroll: true }); };
  if (card) return back(`[data-phase="${card.dataset.phase}"]`, () => { FZ.phase = card.dataset.phase; FZ.key = null; });
  if (lead) return back(`[data-lead="${lead.dataset.lead}"]`, () => { FZ.key = lead.dataset.lead; });
  if (row) return back(`[data-stat="${row.dataset.stat}"]`, () => { FZ.key = row.dataset.stat; });
  if (wide) return back(`[data-wide="${wide.dataset.wide}"]`, () => { FZ.wide = +wide.dataset.wide; });
  if (e.target.closest("[data-more]")) return back("[data-more]", () => { FZ.all = !FZ.all; });
  if (t) (async () => {
    try { await api("/api/focus", { key: t.dataset.fztrain || null, role: FZ.role, queue: FZ.queue }); toast(t.dataset.fztrain ? "Combinado. Cada partida nova vai mostrar se você bateu a meta." : "Treino encerrado."); await viewPhases(); } catch (x) { toast(x.message); }
  })();
}
/** O arco da nota: vazio em 0, cheio em 100, com a média do elo marcada no topo. */
const arc = g => { const r = 40, len = Math.PI * r; return `<svg viewBox="0 0 100 58" aria-hidden="true"><path class="track" d="M10 52A40 40 0 0 1 90 52"/><path class="fill" d="M10 52A40 40 0 0 1 90 52" stroke-dasharray="${(len * g / 100).toFixed(1)} 999"/><line x1="50" x2="50" y1="5" y2="19"/></svg>`; };
function fzDraw() {
  const d = FZ.data, good = FZ.side === "strong", mark = good ? d.best : d.train;
  FZ.phase ||= mark[0] || d.phases.find(p => !p.few)?.key || d.phases[0].key;
  $(".fzcards").innerHTML = d.phases.map(p => `<button class="panel fzcard ${p.few ? "few" : mood(p.grade)}" data-phase="${p.key}" aria-pressed="${p.key === FZ.phase}">
      ${mark.includes(p.key) && d.phases.length > 1 ? `<span class="star" title="${good ? "Uma das suas fases mais fortes" : "É aqui que mais vale treinar"}">${good ? "Forte" : "Treine aqui"}</span>` : ""}
      <span class="arc">${arc(p.few ? 0 : p.grade)}<b class="num">${p.few ? "–" : p.grade}</b></span><b class="name">${esc(p.name)}</b><small>${p.few ? `Só ${p.n} ${p.n === 1 ? "partida" : "partidas"}, ainda é cedo` : `${p.n} partidas`}</small></button>`).join("");
  const p = d.phases.find(x => x.key === FZ.phase), tabs = p[FZ.side], by = Object.fromEntries(p.stats.map(x => [x.key, x]));
  if (!by[FZ.key]) FZ.key = tabs[0];
  const x = by[FZ.key], s = d.stats[x.stat], lead = tabs.find(k => d.stats[by[k].stat].fam === s.fam), kin = p.stats.filter(y => d.stats[y.stat].fam === s.fam).sort((a, b) => (b.key === lead) - (a.key === lead));
  const fit = s.act ? x : by[`${p.key}_${TRAIN[x.stat]}`], on = d.focus && fit && d.focus.key === fit.key;
  $(".fzbox").innerHTML = `<div class="bp-tabs" role="group" aria-label="${good ? "Os seus pontos fortes" : "O que mais vale melhorar"} ${esc(p.when)}">${tabs.map(k => `<button data-lead="${k}" aria-pressed="${k === lead}">${esc(d.stats[by[k].stat].label)}</button>`).join("")}</div>
    <div class="fzgrid"><div><p class="what">${esc(s.what)}</p>
      <div class="scroll"><table class="fzstats"><thead><tr><th>Estatísticas relacionadas<th>Você<th>Média do elo<th>Melhor que</tr></thead><tbody>${kin.map(y => { const t = d.stats[y.stat], c = mood(y.better); return `<tr class="${y.key === x.key ? "on" : ""}"><td><button data-stat="${y.key}" aria-pressed="${y.key === x.key}" title="${esc(t.what)}">${esc(t.label)}</button><td class="me">${shown(y.me, t)}<td>${shown(y.elo, t)}<td class="${c}"><span class="rank"><i style="left:${y.better}%"></i></span>${y.better}%</tr>`; }).join("")}</tbody></table></div>
      ${fit ? `<div class="drill"><h3>${esc(d.stats[fit.stat].act)} ${esc(p.when)}</h3>${(d.tips[fit.key] || []).length ? `<ul class="plain">${d.tips[fit.key].map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
        <div class="row">${on ? `<span class="dim">Em treino desde ${shortDay(d.focus.since)}, com meta de ${d.stats[fit.stat].up ? "pelo menos" : "no máximo"} ${num(d.focus.goal, d.stats[fit.stat])}.</span><button class="btn" data-fztrain="">Encerrar</button>` : `<button class="btn main" data-fztrain="${fit.key}">Treinar isso</button><span class="help">A meta aparece na seleção, no jogo e na análise de cada partida.</span>`}</div></div>` : ""}</div>
      <div class="fztrend"></div></div>`;
  fzChart($(".fztrend"), x, s, p); fzGames(x, s, p);
}
/** Média móvel: cada ponto é a média das últimas N partidas até ali. */
function fzChart(box, x, s, p) {
  const d = FZ.data, all = d.games.map((g, i) => ({ ...g, value: x.values[i] })).filter(g => g.value != null), can = [5, 10, 20].filter(n => all.length >= n + 3), n = can.includes(FZ.wide) ? FZ.wide : can.filter(k => k <= FZ.wide).at(-1) || 1;
  const pts = all.map((g, i) => ({ ...g, match: g.id, v: i + 1 < n ? null : all.slice(i + 1 - n, i + 1).reduce((t, q) => t + q.value, 0) / n })).filter(g => g.v != null);
  const since = d.focus && d.stats[d.focus.key.split("_")[1]]?.fam === s.fam && d.focus.key[0] === p.key ? d.focus.since : 0;
  box.innerHTML = `<header><h3>${n > 1 ? `Média móvel de ${n} partidas` : "Partida a partida"}</h3>${can.length > 1 ? `<div class="seg" role="group" aria-label="Partidas na média">${can.map(k => `<button data-wide="${k}" aria-pressed="${k === n}">${k}</button>`).join("")}</div>` : ""}</header><div class="eloplot fzplot"></div>
    <p class="fzkey"><span class="mine">Sua média</span><span class="elo-mean">Média do elo</span>${since ? '<span class="start">O treino começou</span>' : ""}</p>`;
  const plot = $(".fzplot", box), W = Math.max(250, plot.clientWidth), H = 232, top = 12, bot = H - 26, vals = [...pts.map(q => q.v), x.elo], span = Math.max(...vals) - Math.min(...vals) || Math.abs(x.elo) * .2 || 1;
  const step = (raw => { const m = 10 ** Math.floor(Math.log10(raw)); return [1, 2, 2.5, 5, 10].map(k => k * m).find(k => k >= raw); })(span * 1.3 / 4), floor = !s.diff && Math.min(...vals) >= 0 ? 0 : -Infinity;
  const lo = Math.max(floor, Math.floor((Math.min(...vals) - span * .1) / step) * step), hi = Math.min(s.pct ? 100 : Infinity, Math.ceil((Math.max(...vals) + span * .1) / step) * step), ticks = []; for (let v = lo; v <= hi + step / 9; v += step) ticks.push(+v.toFixed(6));
  const deep = Math.max(s.d, step % 1 ? step * 10 % 1 ? 2 : 1 : 0), say = v => s.diff ? sign(v) : nf(v, step >= 1 && s.d < 2 ? 0 : deep) + (s.pct ? "%" : ""), L = 14 + 7.6 * Math.max(...ticks.map(v => say(v).length)), R = W - 6, y = v => bot - (v - lo) / (hi - lo) * (bot - top), k = pts.length, at = i => k < 2 ? (L + R) / 2 : L + 6 + i * (R - L - 14) / (k - 1);
  const go = since ? pts.findIndex(q => q.ts / 1000 >= since) : -1, from = since ? go < 0 ? R : go ? (at(go - 1) + at(go)) / 2 : L + 2 : null;
  plot.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" tabindex="0" role="img" aria-label="${esc(s.label)} ${esc(p.when)}: de ${shown(pts[0].v, s)} a ${shown(pts.at(-1).v, s)}, com média do elo de ${shown(x.elo, s)}. Use as setas para percorrer.">
    ${ticks.map(v => `<line x1="${L}" x2="${R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--line)"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${say(v)}</text>`).join("")}
    ${from != null ? `<line class="start" x1="${from.toFixed(1)}" x2="${from.toFixed(1)}" y1="${top}" y2="${bot}"/>` : ""}
    <line class="mean" x1="${L}" x2="${R}" y1="${y(x.elo).toFixed(1)}" y2="${y(x.elo).toFixed(1)}"/><path d="${eloCurve(pts.map((q, i) => [at(i), y(q.v)]))}"/><circle cx="${at(k - 1).toFixed(1)}" cy="${y(pts.at(-1).v).toFixed(1)}" r="4.5"/>
    ${k > 1 ? `<text x="${L}" y="${H - 5}">${shortDay(pts[0].ts / 1000)}</text>` : ""}<text x="${R}" y="${H - 5}" text-anchor="end">${shortDay(pts.at(-1).ts / 1000)}</text><g class="cross" hidden><line y1="${top - 6}" y2="${bot}"/><circle r="5"/></g></svg><div class="eltip" hidden></div>`;
  eloHover(plot, pts, at, y, q => `<small>${shortDay(q.ts / 1000)}, ${hourOf(q.ts / 1000)}</small>${n > 1 ? `<b>${shown(q.v, s)}</b><small>média das ${n} até aqui</small>` : ""}<span class="how">${champ(q.champ, 20)}${q.win ? "Vitória" : "Derrota"}: <b>${shown(q.value, s)}</b></span><small>Clique para ver a partida</small>`, q => { location.hash = "#partida/" + q.match; });
}
function fzGames(x, s, p) {
  const d = FZ.data, l = d.games.map((g, i) => ({ ...g, value: x.values[i] })).reverse(), cut = FZ.all ? l : l.slice(0, 8), tone = v => s.up === false ? v < x.elo : v > x.elo;
  $(".fzlast").innerHTML = `<div class="headline"><h2>Partidas recentes</h2><span class="dim">${esc(s.label)} ${esc(p.when)}</span></div>
    ${cut.map(g => `<a class="play ${g.win ? "win" : "loss"}" href="#partida/${esc(g.id)}"><span class="vs">${champ(g.champ, 42)}${g.opp ? champ(g.opp, 26) : ""}</span><span><b class="${g.win ? "up" : "down"}">${g.win ? "Vitória" : "Derrota"}</b><small>${esc(cname(g.champ))}${g.opp ? ` contra ${esc(cname(g.opp))}` : ""}</small></span>
      <span class="dim num">${clock(g.dur)}</span><span class="dim">${shortDay(g.ts / 1000)}</span><span class="num worth">${g.value == null ? '<span class="dim">acabou antes</span>' : `<b class="${g.value === x.elo ? "" : tone(g.value) ? "up" : "down"}">${shown(g.value, s)}</b>`}</span></a>`).join("")}
    ${l.length > 8 ? `<button class="btn" data-more>${FZ.all ? "Mostrar menos" : `Ver as ${l.length}`}</button>` : ""}`;
}
addEventListener("resize", () => { if ($(".fztrend")) { clearTimeout(FZ.wait); FZ.wait = setTimeout(() => $(".fztrend") && fzDraw(), 140); } });
