"use strict";
// A trajetória do elo. Cada partida é um passo; linha cheia é o elo que o LoL mostrou, tracejada é conta feita pelas vitórias e derrotas.
const ELO = { data: null, tab: "", queue: "RANKED_SOLO_5x5", past: null };
const RUNGS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"], STEPS = ["IV", "III", "II", "I"];
const rankText = (p, lp = true) => `${TIER[p.tier]}${p.div ? " " + p.div : ""}${lp ? `, ${p.lp} PDL` : ""}`;
const eloOf = ([ts, tier, div, lp]) => ({ ts, tier, div, lp, v: (APEX.includes(tier) ? 2800 : RUNGS.indexOf(tier) * 400 + Math.max(0, STEPS.indexOf(div)) * 100) + lp });
const rungName = (v, wide) => v >= 2800 ? v === 2800 ? "Mestre" : `Mestre, ${v - 2800}` : TIER[RUNGS[Math.floor(v / 400)]] + (wide ? "" : " " + STEPS[v % 400 / 100]);
const fullDay = ts => new Date(ts * 1000).toLocaleDateString("pt-BR", { day: "numeric", month: "long" }), fullMonth = ts => new Date(ts * 1000).toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
const shortDay = (ts, year) => new Date(ts * 1000).toLocaleDateString("pt-BR", year ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" });

async function eloBox() {
  const box = $("#elo"); if (!box) return;
  try { ELO.data = await api("/api/elo?queue=" + ELO.queue); } catch { box.hidden = true; return; }
  if (!ELO.data.now) { box.hidden = true; return; }
  box.hidden = false; eloDraw();
  if (ELO.past && !ELO.past.link && !ELO.past.off) return;
  try { const d = await api(`/api/elo?past=1&queue=${ELO.queue}`); ELO.past = { list: d.past, peak: d.peak && eloOf(d.peak), link: d.link }; ELO.data = d; } catch { ELO.past = { list: [], peak: null, off: true }; }   // o OP.GG demora mais, e a linha não espera por ele
  if ($("#elo")) eloDraw();
}
function eloDraw() {
  const box = $("#elo"), d = ELO.data, past = ELO.past?.list || [], tab = ELO.tab || (d.points.length > 3 || !past.length ? "games" : "past");
  box.innerHTML = `<div class="headline"><h2>Trajetória de elo</h2>${past.length ? `<div class="seg" role="group" aria-label="Período">${[["games", "Partidas"], ["past", "Temporadas"]].map(([k, t]) => `<button data-tab="${k}" aria-pressed="${k === tab}">${t}</button>`).join("")}</div>` : ""}${d.queues.length > 1 && tab === "games" ? `<div class="seg" role="group" aria-label="Fila">${d.queues.map(q => `<button data-queue="${q}" aria-pressed="${q === ELO.queue}">${q === "RANKED_FLEX_SR" ? "Flex" : "Solo/duo"}</button>`).join("")}</div>` : ""}</div>
    ${tab === "past" ? pastSay(past) : eloSay(d)}<div class="eloplot"></div>
    ${tab === "past" ? '<p class="help keys"><span class="k dot">Como a temporada terminou</span><span class="k hollow">O ponto mais alto dela</span></p>' : `<p class="help keys"><span class="k dot">Elo mostrado pelo LoL</span>${d.points.some(p => !p.real) ? '<span class="k dash">Estimativa pelas vitórias e derrotas</span>' : ""}<span class="k win">Vitória</span><span class="k loss">Derrota</span></p>${ELO.past?.link ? `<p class="help">As temporadas passadas vêm do OP.GG, e ele ainda não conhece a sua conta. <a href="${esc(ELO.past.link)}" target="_blank" rel="noreferrer">Abra o seu perfil lá</a> uma vez, e elas aparecem aqui.</p>` : ""}`}`;
  box.onclick = e => { const b = e.target.closest("[data-tab],[data-queue]"); if (!b) return; if (b.dataset.tab) { ELO.tab = b.dataset.tab; eloDraw(); } else { ELO.queue = b.dataset.queue; eloBox(); } };
  (tab === "past" ? pastPlot : eloPlot)($(".eloplot", box), tab === "past" ? past : d.points);
}
function eloSay(d) {
  const p = d.points, a = p[0], b = p.at(-1), n = p.filter(x => x.match).length, up = b.v - a.v, peak = ELO.past?.peak;
  const move = n < 2 ? "A linha cresce a cada ranqueada que você jogar com o app aberto." : Math.abs(up) < 5 ? `Em ${games(n)}, você ficou no mesmo lugar: ${rankText(b)}.` : `Em ${games(n)}, você ${up > 0 ? "subiu" : "caiu"} ${a.real && b.real ? "" : "cerca de "}${nf(Math.abs(up))} PDL${rankText(a, false) === rankText(b, false) ? ` e está em ${rankText(b)}` : `, de ${rankText(a, a.real)} para ${rankText(b)}`}.`;
  return `<p>${move}${peak && ELO.queue === "RANKED_SOLO_5x5" ? ` O seu pico nesta temporada foi ${rankText(peak)}, em ${fullDay(peak.ts)}` + (peak.v <= b.v ? ", e você já passou dele." : ".") : ""}</p>`;
}
function pastSay(l) {
  const best = l.flatMap(s => [s.high, s.end]).filter(Boolean).map(eloOf).concat(ELO.past.peak || []).reduce((a, b) => b.v > a.v ? b : a);
  return `<p>O mais alto que você já chegou foi ${rankText(best)}, em ${fullMonth(best.ts)}. O histórico vem do seu perfil público no OP.GG.</p>`;
}

function eloScale(box, vals, H, foot, side) {
  const W = Math.max(280, box.clientWidth), wideRange = Math.max(...vals) - Math.min(...vals) > 900, step = wideRange ? 400 : 100;
  const lo = Math.max(0, Math.floor((Math.min(...vals) - 12) / step) * step), hi = Math.max(lo + step * 2, Math.ceil((Math.max(...vals) + 12) / step) * step), L = 82, R = W - side, top = 16, bot = H - foot;
  const y = v => bot - (v - lo) / (hi - lo) * (bot - top), rungs = []; for (let v = lo; v < hi; v += step) rungs.push(v);
  // a faixa inteira é a divisão, então o nome fica no meio dela
  const grid = rungs.map(v => `<line x1="${L - 10}" x2="${R + 10}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--line)" ${v % 400 ? "" : 'stroke-width="2"'}/><text x="0" y="${((y(v) + y(Math.min(hi, v + step))) / 2 + 4.5).toFixed(1)}">${rungName(v, wideRange)}</text>`).join("");
  return { W, L, R, top, bot, y, grid };
}
function eloPlot(box, pts) {
  const H = 300, s = eloScale(box, pts.map(p => p.v), H, 66, 84), n = pts.length, gap = (s.R - s.L) / Math.max(1, n - 1), x = i => n < 2 ? (s.L + s.R) / 2 : s.L + i * gap, rail = H - 38, bar = Math.max(2, Math.min(8, gap - 2)), r = Math.max(2, Math.min(4.5, gap / 4));
  const seg = (i, real) => `M${x(i - 1).toFixed(1)} ${s.y(pts[i - 1].v).toFixed(1)}L${x(i).toFixed(1)} ${s.y(pts[i].v).toFixed(1)}`;
  let solid = "", dash = "", dates = "", free = -99, day = "";
  for (let i = 1; i < n; i++) if (!pts[i].cut) pts[i - 1].real && pts[i].real ? solid += seg(i) : dash += seg(i);
  pts.forEach((p, i) => { const d = shortDay(p.ts); if (d === day) return; day = d; if (x(i) - free < 62 || x(i) > s.R + 40) return; free = x(i); dates += `<text x="${x(i).toFixed(1)}" y="${H - 3}" text-anchor="middle">${d}</text>`; });
  const last = pts.at(-1), ly = Math.max(s.top + 10, Math.min(s.bot - 18, s.y(last.v)));
  box.innerHTML = `<svg viewBox="0 0 ${s.W} ${H}" height="${H}" tabindex="0" role="img" aria-label="Elo depois de cada partida. ${esc(rankText(pts[0]))} no começo, ${esc(rankText(last))} agora.">${s.grid}
    <path d="${dash}" fill="none" stroke="var(--gold)" stroke-opacity=".75" stroke-width="1.5" stroke-dasharray="3 4"/><path d="${solid}" fill="none" stroke="var(--gold)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${pts.map((p, i) => p.real && gap > 5 ? `<circle cx="${x(i).toFixed(1)}" cy="${s.y(p.v).toFixed(1)}" r="${r}" fill="var(--gold)" stroke="var(--panel)" stroke-width="1.5"/>` : "").join("")}
    <circle cx="${x(n - 1).toFixed(1)}" cy="${s.y(last.v).toFixed(1)}" r="6" ${last.real ? 'fill="var(--gold)" stroke="var(--panel)" stroke-width="2"' : 'fill="var(--panel)" stroke="var(--gold)" stroke-width="1.5"'}/><text class="now" x="${(x(n - 1) + 15).toFixed(1)}" y="${ly.toFixed(1)}">${esc(rankText(last, false))}</text><text x="${(x(n - 1) + 15).toFixed(1)}" y="${(ly + 18).toFixed(1)}">${last.real ? "" : "cerca de "}${last.lp}${last.real ? " PDL" : ""}</text>
    <line x1="${s.L - 10}" x2="${s.R + 6}" y1="${rail}" y2="${rail}" stroke="var(--line)"/>${pts.map((p, i) => p.win == null ? "" : `<rect x="${(x(i) - bar / 2).toFixed(1)}" y="${p.win ? rail - 10 : rail + 1}" width="${bar.toFixed(1)}" height="9" fill="var(--${p.win ? "up" : "down"})"/>`).join("")}
    ${dates}<g class="cross" hidden><line y1="${s.top}" y2="${rail + 10}" stroke="var(--ink)" stroke-opacity=".5"/><circle r="6" fill="none" stroke="var(--ink)" stroke-width="1.5"/></g></svg><div class="eltip" hidden></div>`;
  eloHover(box, pts, x, s, p => p.match ? `<b>${p.win ? "Vitória" : "Derrota"} de ${esc(cname(p.champ))}</b>${p.gain ? ` <span class="${p.gain > 0 ? "up" : "down"}">${sign(p.gain)} PDL</span>` : ""}<br>${p.real ? esc(rankText(p)) : `Cerca de ${esc(rankText(p))}`}<br><small>${shortDay(p.ts)}${p.real ? "" : ", estimativa"}</small>` : `<b>${esc(rankText(p))}</b><br><small>${shortDay(p.ts)}, anotado sem partida</small>`,
    p => { if (p.match) location.hash = "#partida/" + p.match; });
}
function pastPlot(box, past) {
  const now = ELO.data.now, peak = ELO.past.peak, l = [...past.map(s => ({ end: eloOf(s.end), high: s.high && eloOf(s.high) })), { end: { ...now, ts: Date.now() / 1000 }, high: peak, now: true }].slice(-14).map(s => ({ ...s, high: s.high && s.high.v > s.end.v ? s.high : null }));
  const H = 290, s = eloScale(box, l.flatMap(p => [p.end.v, p.high?.v ?? p.end.v]), H, 40, 26), n = l.length, gap = (s.R - s.L - 60) / Math.max(1, n - 1), x = i => s.L + 30 + i * gap, few = gap > 92;
  box.innerHTML = `<svg viewBox="0 0 ${s.W} ${H}" height="${H}" tabindex="0" role="img" aria-label="${esc(l.map(p => `${p.now ? "Agora" : shortDay(p.end.ts, true)}: ${rankText(p.end)}${p.high ? `, com pico em ${rankText(p.high)}` : ""}`).join("; "))}">${s.grid}
    <polyline points="${l.map((p, i) => `${x(i).toFixed(1)},${s.y(p.end.v).toFixed(1)}`).join(" ")}" fill="none" stroke="var(--gold)" stroke-width="2" stroke-linejoin="round"/>
    ${l.map((p, i) => `${p.high ? `<line x1="${x(i)}" x2="${x(i)}" y1="${s.y(p.high.v).toFixed(1)}" y2="${s.y(p.end.v).toFixed(1)}" stroke="var(--gold)" stroke-opacity=".5"/><circle cx="${x(i)}" cy="${s.y(p.high.v).toFixed(1)}" r="4.5" fill="var(--panel)" stroke="var(--gold)" stroke-width="1.5"/>` : ""}<circle cx="${x(i)}" cy="${s.y(p.end.v).toFixed(1)}" r="${p.now ? 6 : 5}" fill="var(--gold)" stroke="var(--panel)" stroke-width="2"/>
      ${few ? `<text class="${p.now ? "now" : "ink"}" x="${x(i)}" y="${(s.y(p.end.v) + (s.y(p.end.v) > s.bot - 24 && !p.high ? -13 : 22)).toFixed(1)}" text-anchor="middle">${esc(rankText(p.end, false))}</text>` : ""}<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${p.now ? "Agora" : few || !(i % Math.ceil(70 / gap)) ? shortDay(p.end.ts, true) : ""}</text>`).join("")}
    <g class="cross" hidden><line y1="${s.top}" y2="${s.bot}" stroke="var(--ink)" stroke-opacity=".4"/><circle r="7" fill="none" stroke="var(--ink)" stroke-width="1.5"/></g></svg><div class="eltip" hidden></div>`;
  eloHover(box, l.map(p => ({ ...p, v: p.end.v })), x, s, p => `<b>${esc(rankText(p.end))}</b><br><small>${p.now ? "Agora" : `Fim da temporada, em ${shortDay(p.end.ts, true)}`}</small>${p.high ? `<br>Pico: ${esc(rankText(p.high))}<br><small>em ${shortDay(p.high.ts, true)}</small>` : ""}`);
}
function eloHover(box, pts, x, s, say, open) {
  const svg = $("svg", box), tip = $(".eltip", box), cross = $(".cross", box); let at = -1;
  const show = i => {
    at = Math.max(0, Math.min(pts.length - 1, i)); const k = svg.getBoundingClientRect().width / s.W, px = x(at) * k;
    cross.removeAttribute("hidden"); $("line", cross).setAttribute("x1", x(at)); $("line", cross).setAttribute("x2", x(at)); $("circle", cross).setAttribute("cx", x(at)); $("circle", cross).setAttribute("cy", s.y(pts[at].v));
    tip.innerHTML = say(pts[at]); tip.hidden = false; const w = tip.offsetWidth, h = tip.offsetHeight, y = s.y(pts[at].v) * k;
    tip.style.left = Math.max(0, Math.min(box.clientWidth - w, px + 14 + w > box.clientWidth ? px - w - 14 : px + 14)) + "px"; tip.style.top = Math.max(0, Math.min(box.clientHeight - h, y - h / 2)) + "px";
    svg.style.cursor = open && pts[at].match ? "pointer" : "";
  };
  const hide = () => { at = -1; tip.hidden = true; cross.setAttribute("hidden", ""); };
  svg.onpointermove = svg.onpointerdown = e => { const px = (e.clientX - svg.getBoundingClientRect().left) * s.W / svg.getBoundingClientRect().width; show(pts.reduce((b, _, i) => Math.abs(x(i) - px) < Math.abs(x(b) - px) ? i : b, 0)); };
  svg.onpointerleave = svg.onblur = hide; svg.onclick = e => { if (at >= 0 && e.pointerType !== "touch") open?.(pts[at]); };
  svg.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); show(at < 0 ? pts.length - 1 : at + d); } else if (e.key === "Enter" && at >= 0) open?.(pts[at]); else if (e.key === "Escape") hide(); };
}
addEventListener("resize", () => { if ($("#elo") && !$("#elo").hidden && ELO.data) { clearTimeout(ELO.wait); ELO.wait = setTimeout(() => $("#elo") && eloDraw(), 120); } });
