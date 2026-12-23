"use strict";
// O gráfico de elo do Início: pequeno, com os escudos na lateral e o detalhe de cada ponto ao passar o mouse.
// Cada ponto é um elo que a Riot mostrou. A curva só liga um ponto ao outro: ela nunca passa do que foi lido, e o detalhe só para em ponto de verdade.
const ELO = { data: null, span: "now", queue: "RANKED_SOLO_5x5", past: null, moved: false };
const RUNGS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"], STEPS = ["IV", "III", "II", "I"];
const rankText = (p, lp = true) => `${TIER[p.tier]}${p.div ? " " + p.div : ""}${lp ? `, ${p.lp} PDL` : ""}`;
const eloOf = ([ts, tier, div, lp]) => ({ ts, tier, div, lp, v: (APEX.includes(tier) ? 2800 : RUNGS.indexOf(tier) * 400 + Math.max(0, STEPS.indexOf(div)) * 100) + lp });
const tierAt = v => v >= 2800 ? "MASTER" : RUNGS[Math.floor(v / 400)], tint = tier => (CREST[tier] || CREST.MASTER)[1];
const shortDay = (ts, year) => new Date(ts * 1000).toLocaleDateString("pt-BR", year ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" });
const hourOf = ts => new Date(ts * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
const tally = (w, l) => [w && `${nf(w)} ${w > 1 ? "vitórias" : "vitória"}`, l && `${nf(l)} ${l > 1 ? "derrotas" : "derrota"}`].filter(Boolean).join(" e "), seasonOf = p => new Date(p.ts * 1000).getFullYear();

async function eloBox() {
  const box = $("#elo"); if (!box) return;
  try { ELO.data = await api("/api/elo?queue=" + ELO.queue); } catch { box.hidden = true; return; }
  if (!ELO.data.now) { box.hidden = true; return; }
  box.hidden = false; eloDraw();
  if (ELO.past && !ELO.past.link && !ELO.past.off) return;
  try { const d = await api(`/api/elo?past=1&queue=${ELO.queue}`); ELO.past = { list: d.past, peak: d.peak && eloOf(d.peak), link: d.link }; ELO.data = d; } catch { ELO.past = { list: [], peak: null, off: true }; }   // o OP.GG demora mais, e a linha não espera por ele
  if ($("#elo")) eloDraw();
}

/** Os pontos de um período. O último antes dele entra junto, porque é de lá que a linha parte. */
function eloSpan(k) {
  const l = ELO.data.points;
  if (k === "all") return l;
  if (k === "now") return l.slice(Math.max(0, l.findLastIndex(p => p.new)));
  const from = l.findIndex(p => p.ts >= Date.now() / 1000 - k * 86400);
  return from < 0 ? [] : l.slice(Math.max(0, from - 1));
}
/** Só aparece o período que mostra alguma coisa diferente dos outros. */
function eloSpans() {
  const n = k => eloSpan(k).length, now = n("now"), month = n(30), week = n(7), out = [];
  if (week > 2 && week < Math.min(now, month > 2 ? month : now)) out.push([7, "7 dias"]);
  if (month > 2 && month < now) out.push([30, "30 dias"]);
  if (now > 1) out.push(["now", "Temporada"]);
  if (n("all") > now) out.push(["all", "Tudo"]);
  if (ELO.past?.list.length) out.push(["past", "Passadas"]);
  return out;
}
function eloDraw() {
  const box = $("#elo"), d = ELO.data, spans = eloSpans(), span = spans.some(([k]) => k === ELO.span) ? ELO.span : spans.find(([k]) => k === "now")?.[0] || spans.at(-1)?.[0] || "now";
  const pts = span === "past" ? eloPast() : eloSpan(span), flex = d.queues.length > 1;
  box.innerHTML = `<header><h2>${ELO.queue === "RANKED_FLEX_SR" ? "Elo na flex" : "Elo na solo/duo"}</h2><p class="nowrank" style="--c:${tint(d.now.tier)}">${crest(d.now, 24)}<b>${esc(rankText(d.now, false))}</b><span class="num">${nf(d.now.lp)} PDL</span></p></header>
    <div class="eloplot"></div>
    <footer>${spans.length > 1 || flex ? `<div class="seg" role="group" aria-label="Período">${spans.length > 1 ? spans.map(([k, t]) => `<button data-span="${k}" aria-pressed="${k === span}">${t}</button>`).join("") : ""}${flex ? `<button data-flip title="Trocar de fila">${ELO.queue === "RANKED_FLEX_SR" ? "Ver a solo/duo" : "Ver a flex"}</button>` : ""}</div>` : ""}<p class="num">${span === "past" ? eloBest(pts) : eloSum(pts)}</p></footer>
    ${S.jobs.climb?.running ? `<p class="help" role="status">Buscando no OP.GG o elo das partidas antigas da temporada: ${nf(S.jobs.climb.done)} até agora.</p>` : ""}${ELO.past?.link ? `<p class="help">As temporadas passadas vêm do OP.GG, e ele ainda não conhece a sua conta. <a href="${esc(ELO.past.link)}" target="_blank" rel="noreferrer">Abra o seu perfil lá</a> uma vez, e elas aparecem aqui.</p>` : ""}`;
  box.onclick = e => {
    const b = e.target.closest("[data-span],[data-flip]"); if (!b) return;
    if ("flip" in b.dataset) { ELO.queue = ELO.queue === "RANKED_FLEX_SR" ? "RANKED_SOLO_5x5" : "RANKED_FLEX_SR"; ELO.span = "now"; return eloBox(); }
    ELO.span = +b.dataset.span || b.dataset.span; ELO.moved = true; eloDraw(); ELO.moved = false; $(`[data-span="${b.dataset.span}"]`, box)?.focus();
  };
  eloPlot($(".eloplot", box), pts, span === "past");
}
/** O saldo do período. Na virada de temporada todo mundo volta lá para baixo, e isso não é queda: aí conta só os jogos. */
function eloSum(pts) {
  const won = pts.slice(1).reduce((t, p) => t + p.won, 0), lost = pts.slice(1).reduce((t, p) => t + p.lost, 0), up = pts.length > 1 ? pts.at(-1).v - pts[0].v : 0;
  if (pts.length < 2) return '<span class="dim">A linha cresce a cada ranqueada com o app aberto.</span>';
  const move = pts.slice(1).some(p => p.new) ? "" : up ? `<b class="${up > 0 ? "up" : "down"}">${sign(up)} PDL</b>` : "<b>0 PDL</b>";
  return [move, won + lost ? `<span class="dim">${tally(won, lost)}</span>` : ""].filter(Boolean).join(" ");
}
function eloPast() {
  const now = ELO.data.now, high = (a, b) => a && a.v > b.v ? a : null, l = ELO.past.list.map(s => { const e = eloOf(s.end); return { ...e, high: high(s.high && eloOf(s.high), e) }; });
  return [...l, { ...now, ts: Date.now() / 1000, high: high(ELO.past.peak, now), here: true }].slice(-14);
}
const eloBest = l => { const b = l.map(p => p.high || p).reduce((a, x) => x.v > a.v ? x : a); return `<span class="dim">Pico: ${esc(rankText(b, false))}, em ${shortDay(b.ts, true)}</span>`; };

/** Curva suave que passa por todos os pontos e nunca sobe nem desce além deles (média harmônica das inclinações). */
function eloCurve(P) {
  if (P.length < 2) return "";
  const d = P.slice(1).map((p, i) => (p[1] - P[i][1]) / (p[0] - P[i][0])), m = P.map((_, i) => !i ? d[0] : i === d.length ? d[i - 1] : d[i - 1] * d[i] <= 0 ? 0 : 2 * d[i - 1] * d[i] / (d[i - 1] + d[i])), f = v => v.toFixed(1);
  return P.slice(1).reduce((s, [x, y], i) => { const [a, b] = P[i], h = (x - a) / 3; return `${s}C${f(a + h)} ${f(b + m[i] * h)} ${f(x - h)} ${f(y - m[i + 1] * h)} ${f(x)} ${f(y)}`; }, `M${f(P[0][0])} ${f(P[0][1])}`);
}
/** A janela de elo que o gráfico mostra: no mínimo duas divisões, e elos inteiros quando a linha passa por vários. */
function eloWindow(vals) {
  let lo = Math.floor((Math.min(...vals) - 6) / 100) * 100, hi = Math.ceil((Math.max(...vals) + 6) / 100) * 100;
  if (hi - lo > 500) { lo = Math.floor(lo / 400) * 400; hi = Math.ceil(hi / 400) * 400; }
  lo = Math.max(0, lo);
  return [lo, Math.max(hi, lo + 200)];
}
function eloPlot(box, pts, seasons) {
  const W = Math.max(230, box.clientWidth), H = 176, top = 12, bot = H - 27, [lo, hi] = eloWindow(pts.flatMap(p => [p.v, p.high?.v ?? p.v])), y = v => bot - (v - lo) / (hi - lo) * (bot - top);
  const step = hi - lo > 800 ? 400 : 100, named = (bot - top) / (hi - lo) * 100 >= 21, L = named ? 48 : 32, R = W - 8, n = pts.length, x = i => n < 2 ? (L + R) / 2 : L + 6 + i * (R - L - 14) / (n - 1), P = pts.map((p, i) => [x(i), y(p.v)]);
  const rungs = []; for (let v = lo; v <= hi; v += step) rungs.push(v);
  const whole = v => v % 400 === 0 && v <= 2800, turns = pts.map((p, i) => p.new && i ? i : 0).filter(Boolean), parts = [0, ...turns].map((a, k) => P.slice(a, turns[k] ?? n)), last = pts.at(-1), oneDay = !seasons && n > 1 && shortDay(pts[0].ts) === shortDay(last.ts);
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" tabindex="0" role="img" aria-label="${seasons ? esc(pts.map(p => `${p.here ? "Agora" : shortDay(p.ts, true)}: ${rankText(p)}`).join("; ")) : `Elo de ${esc(rankText(pts[0]))}, em ${shortDay(pts[0].ts)}, até ${esc(rankText(last))}, em ${shortDay(last.ts)}.`} Use as setas para percorrer.">
    ${rungs.map(v => `<line x1="${L}" x2="${R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="${v > 2800 ? "var(--dim)" : tint(tierAt(v))}" stroke-opacity="${whole(v) ? .62 : .3}" stroke-dasharray="${whole(v) ? "8 5" : "2 5"}"/>`).join("")}
    ${turns.map(i => `<line x1="${((x(i - 1) + x(i)) / 2).toFixed(1)}" x2="${((x(i - 1) + x(i)) / 2).toFixed(1)}" y1="${top}" y2="${bot}" stroke="var(--dim)" stroke-opacity=".6"/><text x="${((x(i - 1) + x(i)) / 2 + (x(i) > W * .7 ? -5 : 5)).toFixed(1)}" y="${top + 9}" text-anchor="${x(i) > W * .7 ? "end" : "start"}">${seasonOf(pts[i])}</text>`).join("")}
    ${parts.map(l => `<path class="${ELO.moved ? "drawn" : ""}" d="${eloCurve(l)}" pathLength="1"/>`).join("")}
    ${pts.map((p, i) => `${p.high ? `<line x1="${x(i).toFixed(1)}" x2="${x(i).toFixed(1)}" y1="${y(p.high.v).toFixed(1)}" y2="${y(p.v).toFixed(1)}" stroke="var(--ink)" stroke-opacity=".35"/><circle class="high" cx="${x(i).toFixed(1)}" cy="${y(p.high.v).toFixed(1)}" r="3.5"/>` : ""}${seasons || parts.some(l => l.length === 1 && l[0] === P[i]) ? `<circle cx="${x(i).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="3.5"/>` : ""}`).join("")}
    <circle cx="${x(n - 1).toFixed(1)}" cy="${y(last.v).toFixed(1)}" r="4.5"/>
    ${n > 1 ? `<text x="${L}" y="${H - 5}">${shortDay(pts[0].ts, seasons)}${oneDay ? ", " + hourOf(pts[0].ts) : ""}</text>` : ""}<text x="${n > 1 ? R : x(0)}" y="${H - 5}" text-anchor="${n > 1 ? "end" : "middle"}">${seasons ? "agora" : oneDay ? hourOf(last.ts) : shortDay(last.ts)}</text>
    <g class="cross" hidden><line y1="${top - 6}" y2="${bot}"/><circle r="5"/></g></svg>
    ${rungs.map((v, k) => { const t = tierAt(Math.min(v, 2800)), mark = whole(v) || !k; return mark || named || v > 2800 ? `<span class="rung" style="top:${y(v).toFixed(1)}px">${mark ? crest({ tier: t, div: STEPS[v % 400 / 100], lp: 0 }, 19) : "<i></i>"}${v > 2800 ? v - 2800 : named && v < 2800 ? STEPS[v % 400 / 100] : ""}</span>` : ""; }).join("")}
    <div class="eltip" hidden></div>`;
  eloHover(box, pts, x, y, p => eloTip(p, pts, seasons), p => { if (p.match) location.hash = "#partida/" + p.match; });
}
function eloTip(p, pts, seasons) {
  const when = seasons ? p.here ? "Agora" : `Fim da temporada, ${shortDay(p.ts, true)}` : `${shortDay(p.ts)}, ${hourOf(p.ts)}`, move = p.delta ? `<em class="${p.delta > 0 ? "up" : "down"}">${sign(p.delta)}</em>` : "";
  const what = seasons ? p.high ? `<small>Pico: ${esc(rankText(p.high))}</small>` : "" : p.new ? `<small>Começo da temporada de ${seasonOf(p)}</small>`
    : p.champ ? `<span class="how">${champ(p.champ, 20)}${p.win ? "Vitória" : "Derrota"} com ${esc(cname(p.champ))}</span>${p.match ? "<small>Clique para ver a partida</small>" : ""}` : p !== pts[0] && p.won + p.lost ? `<small>${tally(p.won, p.lost)}</small>` : "";
  return `<small>${when}</small><b style="color:${tint(p.tier)}">${crest(p, 22)}${esc(rankText(p, false))}</b><span class="num">${nf(p.lp)} PDL ${move}</span>${what}`;
}
function eloHover(box, pts, x, y, say, open) {
  const svg = $("svg", box), tip = $(".eltip", box), cross = $(".cross", box); let at = -1;
  const show = i => {
    i = Math.max(0, Math.min(pts.length - 1, i));
    if (i !== at) { tip.innerHTML = say(pts[i]); at = i; }
    const px = x(at), py = y(pts[at].v), w = (tip.hidden = false, tip.offsetWidth), h = tip.offsetHeight, room = box.clientWidth;
    cross.removeAttribute("hidden"); $("line", cross).setAttribute("x1", px); $("line", cross).setAttribute("x2", px); $("circle", cross).setAttribute("cx", px); $("circle", cross).setAttribute("cy", py);
    // ao lado do cursor, para a linha continuar à vista. Pode passar da borda de cima ou de baixo do cartão
    tip.style.left = Math.max(-8, Math.min(room - w + 8, px + 14 + w > room + 8 ? px - w - 14 : px + 14)) + "px"; tip.style.top = Math.max(-34, Math.min(box.clientHeight - h + 34, py - h / 2)) + "px";
    svg.style.cursor = open && pts[at].match ? "pointer" : "";
  };
  const hide = () => { at = -1; tip.hidden = true; cross.setAttribute("hidden", ""); };
  svg.onpointermove = svg.onpointerdown = e => { const px = e.clientX - svg.getBoundingClientRect().left; show(pts.reduce((b, _, i) => Math.abs(x(i) - px) < Math.abs(x(b) - px) ? i : b, 0)); };
  svg.onpointerleave = svg.onblur = hide; svg.onclick = e => { if (at >= 0 && e.pointerType !== "touch") open?.(pts[at]); };
  svg.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); show(at < 0 ? pts.length - 1 : at + d); } else if (e.key === "Enter" && at >= 0) open?.(pts[at]); else if (e.key === "Escape") hide(); };
}
addEventListener("resize", () => { if ($("#elo") && !$("#elo").hidden && ELO.data) { clearTimeout(ELO.wait); ELO.wait = setTimeout(() => $("#elo") && eloDraw(), 120); } });
