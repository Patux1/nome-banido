"use strict";
// O gráfico de elo do Início: pequeno, com o detalhe de cada ponto ao passar o mouse. São três vistas do mesmo cartão:
//   Saldo     vitórias menos derrotas, partida a partida, na temporada inteira. O cliente do LoL guarda o resultado, então vale para antes do app
//   PDL       cada ponto é um elo que a Riot mostrou. A curva só liga um ponto ao outro: ela nunca passa do que foi lido
//   Passadas  como cada temporada terminou
const ELO = { data: null, view: null, span: "now", queue: "RANKED_SOLO_5x5", past: null, moved: false };
try { ELO.view = localStorage.getItem("elo"); } catch { /* sem memória, começa na vista de sempre */ }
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

/** As vistas que têm o que mostrar. Sem escolha sua, abre a que cobre mais partidas. */
const eloViews = () => [["run", "Saldo", "Vitórias menos derrotas, partida a partida"], ["lp", "PDL", "O elo oficial depois de cada partida"], ["past", "Passadas", "Como cada temporada terminou"]].filter(([k]) => k === "run" ? ELO.data.run?.length > 1 : k === "lp" || ELO.past?.list.length);
function eloView() {
  const l = eloViews().map(([k]) => k);
  return l.includes(ELO.view) ? ELO.view : l.includes("run") && eloSpan("now", ELO.data.run).length > 2 * eloSpan("now").length ? "run" : "lp";
}
/** Os pontos de um período. O último antes dele entra junto, porque é de lá que a linha parte. */
function eloSpan(k, l = ELO.data.points) {
  if (k === "all") return l;
  if (k === "now") return l.slice(Math.max(0, l.findLastIndex(p => p.new)));
  const from = l.findIndex(p => p.ts >= Date.now() / 1000 - k * 86400);
  return from < 0 ? [] : l.slice(Math.max(0, from - 1));
}
/** Só aparece o período que mostra alguma coisa diferente dos outros. */
function eloSpans(l) {
  const n = k => eloSpan(k, l).length, now = n("now"), month = n(30), week = n(7), out = [];
  if (week > 2 && week < Math.min(now, month > 2 ? month : now)) out.push([7, "7 dias"]);
  if (month > 2 && month < now) out.push([30, "30 dias"]);
  if (now > 1) out.push(["now", "Temporada"]);
  if (n("all") > now) out.push(["all", "Tudo"]);
  return out;
}
function eloDraw() {
  const box = $("#elo"), d = ELO.data, views = eloViews(), view = eloView(), l = view === "run" ? d.run : d.points, spans = view === "past" ? [] : eloSpans(l);
  const span = spans.some(([k]) => k === ELO.span) ? ELO.span : spans.find(([k]) => k === "now")?.[0] || spans.at(-1)?.[0] || "now", pts = view === "past" ? eloPast() : eloSpan(span, l), flex = d.queues.length > 1;
  const tabs = (l, now, key, label, more = "") => l.length > 1 || more ? `<div class="seg" role="group" aria-label="${label}">${l.length > 1 ? l.map(([k, t, why]) => `<button data-${key}="${k}" aria-pressed="${k === now}"${why ? ` title="${why}"` : ""}>${t}</button>`).join("") : ""}${more}</div>` : "";
  box.innerHTML = `<header><h2>${ELO.queue === "RANKED_FLEX_SR" ? "Elo na flex" : "Elo na solo/duo"}</h2><p class="nowrank" style="--c:${tint(d.now.tier)}">${crest(d.now, 24)}<b>${esc(rankText(d.now, false))}</b><span class="num">${nf(d.now.lp)} PDL</span></p>
      ${tabs(views, view, "view", "O que o gráfico mostra")}</header>
    <div class="eloplot"></div>
    <footer>${tabs(spans, span, "span", "Período", flex ? `<button data-flip title="Trocar de fila">${ELO.queue === "RANKED_FLEX_SR" ? "Ver a solo/duo" : "Ver a flex"}</button>` : "")}<p class="num">${view === "past" ? eloBest(pts) : view === "run" ? runSum(pts, span) : eloSum(pts)}</p></footer>
    ${eloHelp(view, d)}`;
  box.onclick = e => {
    const b = e.target.closest("[data-view],[data-span],[data-flip]"); if (!b) return;
    const { view, span, flip } = b.dataset;
    if (flip !== undefined) { ELO.queue = ELO.queue === "RANKED_FLEX_SR" ? "RANKED_SOLO_5x5" : "RANKED_FLEX_SR"; ELO.span = "now"; return eloBox(); }
    if (view) { ELO.view = view; try { localStorage.setItem("elo", view); } catch { /* vale até fechar */ } } else ELO.span = +span || span;
    ELO.moved = true; eloDraw(); ELO.moved = false; $(view ? `[data-view="${view}"]` : `[data-span="${span}"]`, box)?.focus();
  };
  (view === "run" ? runPlot : eloPlot)($(".eloplot", box), pts, view === "past");
}
/** O que falta na linha, e de onde vem. Só quando falta mesmo. */
function eloHelp(view, d) {
  const say = t => `<p class="help">${t}</p>`, l = eloSpan("now", d.run || []), last = l.at(-1), all = last?.w == null ? 0 : last.w + last.l, lack = all - l.length, job = S.jobs.climb;
  if (view === "run" && job?.running) return `<p class="help" role="status">Lendo no cliente do LoL as ranqueadas da temporada: ${nf(job.done)} até agora.</p>`;
  if (view === "run" && lack > Math.max(2, all * .02)) return say(d.read ? `O cliente do LoL só guarda até aqui: ${nf(l.length)} das ${nf(all)} ranqueadas da temporada.` : `Faltam ${nf(lack)} ranqueadas da temporada. Abra o LoL com o app ligado, e elas entram aqui.`);
  const pts = eloSpan("now");
  if (view === "lp" && l.length > 2 * pts.length) return say(`O LoL não guarda o PDL de cada partida antiga. Esta linha começa em ${shortDay(pts[0].ts)} e ganha um ponto a cada ranqueada com o app aberto.`);
  return ELO.past?.link ? say(`As temporadas passadas vêm do OP.GG, e ele ainda não conhece a sua conta. <a href="${esc(ELO.past.link)}" target="_blank" rel="noreferrer">Abra o seu perfil lá</a> uma vez, e elas aparecem aqui.`) : "";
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

// ---------- o saldo de vitórias ----------
const tone = v => v > 0 ? "up" : v < 0 ? "down" : "", balance = v => `Saldo ${v ? sign(v) : 0}`;
/** Na temporada vale a conta do próprio LoL, que inclui as partidas que ele já não lista. */
function runSum(pts, span) {
  const last = pts.at(-1), from = typeof span === "number" ? Date.now() / 1000 - span * 86400 : 0, l = pts.filter(p => p.ts >= from), whole = span === "now" && last.w !== null;
  const won = whole ? last.w : l.filter(p => p.win).length, lost = whole ? last.l : l.length - won;
  return `<b class="${tone(won - lost)}">${balance(won - lost)}</b> <span class="dim">${tally(won, lost)}</span>`;
}
function runPlot(box, pts) {
  const n = pts.length, turns = pts.map((p, i) => p.new && i ? i : 0).filter(Boolean), peak = ELO.queue === "RANKED_SOLO_5x5" && ELO.past?.peak, top0 = peak ? pts.findLastIndex(p => p.ts <= peak.ts + 120) : -1;
  const at = top0 >= (turns.at(-1) || 0) && (top0 < n - 1 || peak.ts - pts[top0].ts < 86400 * 3) ? top0 : -1;                     // o pico só entra se a partida dele está à vista
  const W = Math.max(230, box.clientWidth), H = 176, top = at < 0 ? 12 : 32, bot = H - 27, vals = [0, ...pts.map(p => p.v)], min = Math.min(...vals), max = Math.max(...vals);
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200].find(s => Math.ceil(max / s) - Math.floor(min / s) <= 5) || 500, lo = Math.floor(min / step) * step, hi = Math.max(Math.ceil(max / step) * step, lo + step), y = v => bot - (v - lo) / (hi - lo) * (bot - top);
  const L = 36, R = W - 8, x = i => n < 2 ? (L + R) / 2 : L + 6 + i * (R - L - 14) / (n - 1), P = pts.map((p, i) => [x(i), y(p.v)]), parts = [0, ...turns].map((a, k) => P.slice(a, turns[k] ?? n)), last = pts.at(-1), zero = y(0).toFixed(1);
  const rungs = []; for (let v = lo; v <= hi; v += step) rungs.push(v);
  const f = v => v.toFixed(1), line = l => l.map(([a, b], i) => `${i ? "L" : "M"}${f(a)} ${f(b)}`).join(""), area = l => `${line(l)}L${f(l.at(-1)[0])} ${zero}L${f(l[0][0])} ${zero}Z`;
  // o eixo é por partida, então os meses não têm todos a mesma largura: cada nome fica onde o mês começou
  const month = p => new Date(p.ts * 1000).toLocaleDateString("pt-BR", { month: "short" }).replace(".", ""), starts = pts.map((p, i) => !i || month(p) !== month(pts[i - 1]) ? i : -1).filter(i => i >= 0), names = [];
  if (starts.length > 2) for (const i of starts) if (x(i) <= R - 24 && (!names.length || x(i) - x(names.at(-1)) >= 34)) names.push(i);
  const oneDay = n > 1 && shortDay(pts[0].ts) === shortDay(last.ts);
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" tabindex="0" role="img" aria-label="Vitórias menos derrotas em ${n} partidas: ${pts[0].v} em ${shortDay(pts[0].ts)}, ${last.v} em ${shortDay(last.ts).replace(/\.$/, "")}. Use as setas para percorrer.">
    <clipPath id="elup"><rect x="0" y="0" width="${W}" height="${zero}"/></clipPath><clipPath id="eldown"><rect x="0" y="${zero}" width="${W}" height="${H}"/></clipPath>
    ${rungs.map(v => `<line x1="${L}" x2="${R}" y1="${f(y(v))}" y2="${f(y(v))}" stroke="var(--dim)" stroke-opacity="${v ? .22 : .7}"/><text x="${L - 9}" y="${f(y(v) + 4.5)}" text-anchor="end">${v ? sign(v) : 0}</text>`).join("")}
    ${turns.map(i => `<line x1="${f((x(i - 1) + x(i)) / 2)}" x2="${f((x(i - 1) + x(i)) / 2)}" y1="${top}" y2="${bot}" stroke="var(--dim)" stroke-opacity=".6"/>`).join("")}
    ${parts.map(l => l.length > 1 ? `<path class="fill up" clip-path="url(#elup)" d="${area(l)}"/><path class="fill down" clip-path="url(#eldown)" d="${area(l)}"/><path class="${ELO.moved ? "drawn" : ""}" d="${line(l)}" pathLength="1"/>` : "").join("")}
    ${names.length ? names.map(i => `<line x1="${f(x(i))}" x2="${f(x(i))}" y1="${bot}" y2="${bot + 5}" stroke="var(--dim)" stroke-opacity=".6"/><text x="${f(x(i))}" y="${H - 5}">${month(pts[i])}</text>`).join("")
      : `${n > 1 ? `<text x="${L}" y="${H - 5}">${shortDay(pts[0].ts)}${oneDay ? ", " + hourOf(pts[0].ts) : ""}</text>` : ""}<text x="${n > 1 ? R : x(0)}" y="${H - 5}" text-anchor="${n > 1 ? "end" : "middle"}">${oneDay ? hourOf(last.ts) : shortDay(last.ts)}</text>`}
    ${at < 0 ? "" : `<line x1="${f(x(at))}" x2="${f(x(at))}" y1="22" y2="${f(y(pts[at].v))}" stroke="var(--ink)" stroke-opacity=".4"/><circle class="high" cx="${f(x(at))}" cy="${f(y(pts[at].v))}" r="4"/>`}<circle cx="${f(x(n - 1))}" cy="${f(y(last.v))}" r="4.5"/>
    <g class="cross" hidden><line y1="${top - 6}" y2="${bot}"/><circle r="5"/></g></svg>
    ${at < 0 ? "" : `<span class="flag">${crest(peak, 19)}Pico: ${esc(rankText(peak, false))}</span>`}<div class="eltip" hidden></div>`;
  const flag = $(".flag", box);
  if (flag) flag.style.left = Math.max(L, Math.min(R - flag.offsetWidth, x(at) - flag.offsetWidth / 2)) + "px";
  eloHover(box, pts, x, y, runTip, p => { if (p.match) location.hash = "#partida/" + p.match; });
}
function runTip(p) {
  const [tier, div, lp] = p.at || [], kda = p.kda?.every(v => v !== null) ? ` <small class="num">${p.kda.join("/")}</small>` : "";
  return `<small>${shortDay(p.ts)}, ${hourOf(p.ts)}</small><b class="${tone(p.v)}">${balance(p.v)}</b>${p.w === null ? "" : `<small>${tally(p.w, p.l)}</small>`}
    <span class="how">${champ(p.champ, 20)}${p.win ? "Vitória" : "Derrota"} com ${esc(cname(p.champ))}${kda}</span>${tier ? `<span class="how">${crest({ tier, div, lp }, 20)}${esc(rankText({ tier, div, lp }))}</span>` : ""}${p.match ? "<small>Clique para ver a partida</small>" : ""}`;
}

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
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" tabindex="0" role="img" aria-label="${seasons ? esc(pts.map(p => `${p.here ? "Agora" : shortDay(p.ts, true)}: ${rankText(p)}`).join("; ")) : `Elo de ${esc(rankText(pts[0]))}, em ${shortDay(pts[0].ts)}, até ${esc(rankText(last))}, em ${shortDay(last.ts).replace(/\.$/, "")}.`} Use as setas para percorrer.">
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
