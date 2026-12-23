"use strict";
// A trajetória do elo. Cada ponto é um elo que a Riot mostrou. Entre dois pontos não há conta nenhuma, só a linha que liga os dois.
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
    ${tab === "past" ? '<p class="help keys"><span class="k dot">Como a temporada terminou</span><span class="k hollow">O ponto mais alto dela</span></p>' : `<p class="help keys"><span class="k dot">Elo mostrado pela Riot</span><span class="k win">Vitória</span><span class="k loss">Derrota</span></p>${ELO.past?.link ? `<p class="help">As temporadas passadas vêm do OP.GG, e ele ainda não conhece a sua conta. <a href="${esc(ELO.past.link)}" target="_blank" rel="noreferrer">Abra o seu perfil lá</a> uma vez, e elas aparecem aqui.</p>` : ""}`}`;
  box.onclick = e => { const b = e.target.closest("[data-tab],[data-queue]"); if (!b) return; if (b.dataset.tab) { ELO.tab = b.dataset.tab; eloDraw(); } else { ELO.queue = b.dataset.queue; eloBox(); } };
  (tab === "past" ? pastPlot : eloPlot)($(".eloplot", box), tab === "past" ? past : d.points);
}
const tally = (w, l) => [w && `${nf(w)} ${w > 1 ? "vitórias" : "vitória"}`, l && `${nf(l)} ${l > 1 ? "derrotas" : "derrota"}`].filter(Boolean).join(" e "), seasonOf = p => new Date(p.ts * 1000).getFullYear();
function eloSay(d) {
  // a conta é só da temporada de agora: na virada todo mundo volta lá para baixo, e isso não é queda
  const k = Math.max(0, d.points.findLastIndex(p => p.new)), p = d.points.slice(k), a = p[0], b = p.at(-1), n = p.slice(1).reduce((t, x) => t + x.won + x.lost, 0), up = b.v - a.v, peak = ELO.past?.peak;
  const move = !n ? "A linha cresce a cada ranqueada que você jogar com o app aberto." : `${k ? `Na temporada de ${seasonOf(a)}, em` : "Em"} ${games(n)}, você ` + (Math.abs(up) < 5 ? `ficou no mesmo lugar: ${rankText(b)}.` : `${up > 0 ? "subiu" : "caiu"} ${nf(Math.abs(up))} PDL${rankText(a, false) === rankText(b, false) ? ` e está em ${rankText(b)}` : `, de ${rankText(a)} para ${rankText(b)}`}.`);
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
  const turn = pts.map((p, i) => p.new && i ? x(i) - gap / 2 : 0).filter(Boolean);
  let line = "", dates = "", free = -99, day = "";
  for (let i = 1; i < n; i++) if (!pts[i].new) line += `M${x(i - 1).toFixed(1)} ${s.y(pts[i - 1].v).toFixed(1)}L${x(i).toFixed(1)} ${s.y(pts[i].v).toFixed(1)}`;
  pts.forEach((p, i) => { const d = shortDay(p.ts); if (d === day) return; day = d; if (x(i) - free < 62 || x(i) > s.R + 40) return; free = x(i); dates += `<text x="${x(i).toFixed(1)}" y="${H - 3}" text-anchor="middle">${d}</text>`; });
  const last = pts.at(-1), ly = Math.max(s.top + 10, Math.min(s.bot - 18, s.y(last.v)));
  box.innerHTML = `<svg viewBox="0 0 ${s.W} ${H}" height="${H}" tabindex="0" role="img" aria-label="Elo depois de cada partida. ${esc(rankText(pts[0]))} no começo, ${esc(rankText(last))} agora.">${s.grid}
    ${turn.map(k => `<line x1="${k.toFixed(1)}" x2="${k.toFixed(1)}" y1="${s.top}" y2="${rail + 10}" stroke="var(--ink)" stroke-opacity=".35"/>`).join("")}${pts.map((p, i) => p.new && i ? `<text x="${(x(i) - gap / 2 + (x(i) > s.W * .6 ? -8 : 8)).toFixed(1)}" y="${s.top + 10}" text-anchor="${x(i) > s.W * .6 ? "end" : "start"}">Temporada de ${seasonOf(p)}</text>` : "").join("")}<path d="${line}" fill="none" stroke="var(--gold)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${pts.map((p, i) => gap > 5 ? `<circle cx="${x(i).toFixed(1)}" cy="${s.y(p.v).toFixed(1)}" r="${r}" fill="var(--gold)" stroke="var(--panel)" stroke-width="1.5"/>` : "").join("")}
    <circle cx="${x(n - 1).toFixed(1)}" cy="${s.y(last.v).toFixed(1)}" r="6" fill="var(--gold)" stroke="var(--panel)" stroke-width="2"/><text class="now" x="${(x(n - 1) + 15).toFixed(1)}" y="${ly.toFixed(1)}">${esc(rankText(last, false))}</text><text x="${(x(n - 1) + 15).toFixed(1)}" y="${(ly + 18).toFixed(1)}">${last.lp} PDL</text>
    <line x1="${s.L - 10}" x2="${s.R + 6}" y1="${rail}" y2="${rail}" stroke="var(--line)"/>${pts.map((p, i) => (i ? [[p.won, rail - 10, "up"], [p.lost, rail + 1, "down"]] : [[p.win === 1, rail - 10, "up"], [p.win === 0, rail + 1, "down"]]).map(([k, y, c]) => k ? `<rect x="${(x(i) - bar / 2).toFixed(1)}" y="${y}" width="${bar.toFixed(1)}" height="9" fill="var(--${c})"/>` : "").join("")).join("")}
    ${dates}<g class="cross" hidden><line y1="${s.top}" y2="${rail + 10}" stroke="var(--ink)" stroke-opacity=".5"/><circle r="6" fill="none" stroke="var(--ink)" stroke-width="1.5"/></g></svg><div class="eltip" hidden></div>`;
  const move = p => p.delta ? ` <span class="${p.delta > 0 ? "up" : "down"}">${sign(p.delta)} PDL</span>` : "";
  const what = p => p.new ? `<b>Começo da temporada de ${seasonOf(p)}</b><br>` : p.match ? `<b>${p.win ? "Vitória" : "Derrota"} de ${esc(cname(p.champ))}</b>${move(p)}<br>` : p !== pts[0] && p.won + p.lost ? `<b>${tally(p.won, p.lost)}</b>${move(p)}<br>` : "";
  eloHover(box, pts, x, s, p => `${what(p)}${esc(rankText(p))}<br><small>${shortDay(p.ts)}</small>`,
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
