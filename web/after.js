"use strict";
// O fim da partida: a chance minuto a minuto, a nota dos dez, onde você morre, e os botões Me xinga e Me elogia.
const note1 = n => nf(n, 1), noteTone = n => n >= 7.5 ? "up" : n < 4 ? "down" : "";
const CROWN = p => p.best === "campo" ? "melhor em campo" : p.best === "time" ? (p.ours ? "melhor do seu time" : "melhor do time deles") : "";
/** "Vocês: 3 abates e o dragão", ou a frase que já vem pronta quando ninguém fez nada grande. */
const swingSay = m => m.text.startsWith("o ouro") ? upper(m.text) : `${m.d > 0 ? "Vocês" : "Eles"}: ${m.text}`;

/** A linha do cabeçalho: "Você foi o melhor do seu time, com nota 8,3." */
const myNote = g => { const p = (g.ten || []).find(p => p.me); return p ? `<p>${p.best === "campo" ? "Você foi o melhor em campo" : p.best === "time" ? "Você foi o melhor do seu time" : `Você foi o ${p.place}º dos dez`}, com nota ${note1(p.note)}.</p>` : ""; };

function partAfter() {
  const o = G.odds, ten = G.ten || [], gr = G.graves;
  return `${o ? `<section class="panel"><div class="oddshead"><h2>Chance de vitória, minuto a minuto</h2><p class="dim">${esc(o.say)}</p></div><div id="odds"></div>
      ${o.marks.length ? `<ul class="swings">${o.marks.map(m => `<li><button class="linkish num" data-t="${m.t}">${clock(m.t)}</button><b class="num ${m.d > 0 ? "up" : "down"}">${m.d > 0 ? "+" : "−"}${Math.abs(m.d)}</b><span>${esc(swingSay(m))}</span></li>`).join("")}</ul>` : ""}
      <p class="help">Sai do ouro, dos dragões, do Barão e dos inibidores de cada minuto. É uma estimativa: em 72 partidas que a conta nunca tinha visto, quando ela dizia 70%, o time venceu 72%.</p></section>` : ""}
    <div class="afterrow">${ten.length ? `<section class="panel"><h2>A nota dos dez</h2><div class="sheet"><table class="placar ten"><thead><tr><th>Campeão<th>Placar<th class="gold2">Dano<th>Nota</tr></thead><tbody>${ten.map(p => `<tr class="${p.me ? "me" : ""}">
        <td><span class="pname">${champ(p.champ, 34)}<span><b class="${p.ours ? "up" : "down"}">${esc(cname(p.champ))}${p.me ? ", você" : ""}</b><small class="${p.best ? "crown" : ""}">${CROWN(p) || ROLE[p.role]}</small></span></span>
        <td class="num">${p.kda.join(" / ")}<td class="num gold2">${nf(p.dmg / 1000, 1)} mil
        <td class="notecol" title="${esc([p.up && `Puxou para cima: ${p.up}`, p.down && `Puxou para baixo: ${p.down}`].filter(Boolean).join(". "))}"><b class="num ${noteTone(p.note)}">${note1(p.note)}</b><i class="${noteTone(p.note)}" style="--v:${p.note * 10}%"></i></tr>`).join("")}</tbody></table></div>
      ${(m => m ? `<p class="help">${[m.up && `A favor da sua nota: ${esc(m.up)}.`, m.down && `Contra: ${esc(m.down)}.`].filter(Boolean).join(" ")} Cada um é comparado com o costume da própria rota, e 5,5 é o jogador médio.</p>` : "")(ten.find(p => p.me))}</section>` : ""}
      ${gr?.dots?.length ? `<section class="panel graves"><div class="oddshead"><h2>Onde você morre</h2><p class="dim">${gr.games === 1 ? "só esta partida" : `últimas ${gr.games} ${AT[gr.role]}`}</p></div><canvas id="graves" role="img" aria-label="${esc(gr.say)}"></canvas>
        <p>${esc(gr.say)}</p><p class="help">Quanto mais claro, mais mortes. ${gr.ids.includes(G.id) ? "Os X são os desta partida. " : ""}O mapa está sempre do lado azul, com a sua base embaixo.${G.findings.length ? ' <button type="button" class="linkish" data-tab="erros">Ver os erros desta partida</button>' : ""}</p></section>` : ""}</div>`;
}
function wireAfter() {
  const box = $("#odds"), map = $("#graves");
  if (box) { drawOdds(box); let w = box.clientWidth; new ResizeObserver(() => { if (box.isConnected && box.clientWidth !== w) { w = box.clientWidth; drawOdds(box); } }).observe(box); }
  if (map) { drawGraves(map); let w = map.clientWidth; new ResizeObserver(() => { if (map.isConnected && map.clientWidth !== w) { w = map.clientWidth; drawGraves(map); } }).observe(map); }
}
function drawOdds(box) {
  const o = G.odds, dur = o.line.at(-1)[0], W = Math.max(280, box.clientWidth), wide = W > 620, L = 42, R = W - 6, T = 26, B = 206, H = 232, X = t => L + t / dur * (R - L), Y = p => B - p / 100 * (B - T), mid = Y(50);
  const pts = o.line.map(([t, p]) => `${X(t).toFixed(1)},${Y(p).toFixed(1)}`), area = `${L},${mid} ${pts.join(" ")} ${X(dur).toFixed(1)},${mid}`, every = wide ? 5 : 10, mins = Array.from({ length: Math.floor(dur / 60 / every) + 1 }, (_, i) => i * every);
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(o.say)}"><title>Clique para ver esse minuto no mapa</title><defs><clipPath id="oddup"><rect x="0" y="0" width="${W}" height="${mid}"/></clipPath><clipPath id="odddn"><rect x="0" y="${mid}" width="${W}" height="${H}"/></clipPath></defs>
      ${o.marks.map(m => `<rect x="${X(m.t).toFixed(1)}" y="${T}" width="${(X(m.to) - X(m.t)).toFixed(1)}" height="${B - T}" fill="var(--gold)" opacity=".09"/>`).join("")}
      <path d="M${L} ${T}H${R}M${L} ${Y(75)}H${R}M${L} ${Y(25)}H${R}M${L} ${B}H${R}" stroke="var(--line)"/>
      <polygon points="${area}" fill="var(--up)" fill-opacity=".34" clip-path="url(#oddup)"/><polygon points="${area}" fill="var(--down)" fill-opacity=".34" clip-path="url(#odddn)"/>
      <path d="M${L} ${mid}H${R}" stroke="#6B7780"/><polyline points="${pts.join(" ")}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round"/>
      ${wide ? o.marks.map(m => `<text x="${((X(m.t) + X(m.to)) / 2).toFixed(1)}" y="${T - 8}" text-anchor="middle" class="${m.d > 0 ? "up" : "down"}">${m.d > 0 ? "+" : "−"}${Math.abs(m.d)}</text>`).join("") : ""}
      ${[[100, T], [50, mid], [0, B]].map(([v, y]) => `<text x="${L - 8}" y="${(y + 5).toFixed(1)}" text-anchor="end">${v}%</text>`).join("")}
      ${mins.map(m => `<text x="${X(m * 60).toFixed(1)}" y="${H - 6}" text-anchor="${m ? X(m * 60) > R - 24 ? "end" : "middle" : "start"}">${m}${m === mins.at(-1) ? " min" : ""}</text>`).join("")}
      <g id="oddat" hidden><path stroke="var(--gold)" stroke-width="1.5"/><circle r="4" fill="var(--gold)" stroke="var(--bg)" stroke-width="2"/></g></svg><p class="oddsay num" id="oddsay" aria-live="off"></p>`;
  const svg = $("svg", box), head = $("#oddat"), say = $("#oddsay");
  const at = e => { const r = svg.getBoundingClientRect(), t = Math.max(0, Math.min(dur, ((e.clientX - r.left) * W / r.width - L) / (R - L) * dur)); return o.line.reduce((a, b) => Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a); };
  svg.onpointermove = e => { const [t, p] = at(e), x = X(t); head.removeAttribute("hidden"); $("path", head).setAttribute("d", `M${x} ${T}V${B}`); $("circle", head).setAttribute("cx", x); $("circle", head).setAttribute("cy", Y(p)); say.textContent = `${clock(t)}, ${nf(p)}%`; say.style.left = `${Math.min(86, Math.max(4, x / W * 100))}%`; };
  svg.onpointerleave = () => { head.setAttribute("hidden", ""); say.textContent = ""; };
  svg.onclick = e => { seek(at(e)[0], true); showTop(); };
}
const HEAT = [[0, 181, 93, 86, 0], [.18, 181, 93, 86, .12], [.45, 196, 98, 84, .5], [.75, 233, 138, 104, .78], [1, 255, 217, 170, .92]];      // do mais frio ao mais quente: quanto, a cor e o quanto cobre
/** As mortes somadas: cada uma é uma mancha, e onde elas se juntam fica claro. A cor vai do lugar com menos ao lugar com mais, então o mapa se lê igual com 15 mortes ou com 150. */
function drawGraves(cv) {
  const gr = G.graves, W = Math.round(cv.clientWidth) || 300, dpr = Math.min(2, devicePixelRatio || 1), V = { x: -12, y: -12, w: 1510 }, s = W / V.w, X = x => (x / 10 - V.x) * s, Y = y => W - (y / 10 - V.y) * s;
  cv.width = cv.height = Math.round(W * dpr);
  const c = cv.getContext("2d"), here = gr.ids.indexOf(G.id); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.drawImage(Stage.ground(W, V, dpr, 1), 0, 0, W, W);
  c.fillStyle = "rgba(11,16,19,.42)"; c.fillRect(0, 0, W, W);
  const N = 151, sum = new Float32Array(N * N), wide = 62, pit = document.createElement("canvas"); pit.width = pit.height = N; let peak = 0;      // a conta é feita numa grade de 10 em 10, e o canvas estica
  for (const [x, y] of gr.dots) { const px = x / 10 - V.x, py = V.w - (y / 10 - V.y); for (let j = Math.max(0, Math.floor((py - 190) / 10)); j < Math.min(N, (py + 190) / 10); j++) for (let i = Math.max(0, Math.floor((px - 190) / 10)); i < Math.min(N, (px + 190) / 10); i++) sum[j * N + i] += Math.exp(-((i * 10 + 5 - px) ** 2 + (j * 10 + 5 - py) ** 2) / (2 * wide * wide)); }
  for (const v of sum) peak = Math.max(peak, v);
  const p2 = pit.getContext("2d"), img = p2.createImageData(N, N), top = Math.max(peak, 2.2);                                                    // com quase nenhuma morte, uma só não vira o lugar mais quente
  sum.forEach((v, n) => { const q = Math.min(1, v / top), k = Math.max(1, HEAT.findIndex(h => h[0] >= q)), a = HEAT[k - 1], b = HEAT[k], w = (q - a[0]) / (b[0] - a[0]); for (let z = 0; z < 4; z++) img.data[n * 4 + z] = (a[z + 1] + (b[z + 1] - a[z + 1]) * w) * (z === 3 ? 255 : 1); });
  p2.putImageData(img, 0, 0); c.imageSmoothingQuality = "high"; c.drawImage(pit, 0, 0, W, W); c.lineCap = "round";
  for (const [x, y, , n] of gr.dots) if (n === here) { const p = X(x), q = Y(y), k = Math.max(4, 22 * s); for (const [w, col] of [[4.5, "#0B1013"], [2, "#E8E2D3"]]) { c.lineWidth = w; c.strokeStyle = col; c.beginPath(); c.moveTo(p - k, q - k); c.lineTo(p + k, q + k); c.moveTo(p + k, q - k); c.lineTo(p - k, q + k); c.stroke(); } }
}

// ---------- Me xinga e Me elogia ----------
const ROASTS = { xinga: ["Me xinga", "Escolhendo as palavras"], elogia: ["Me elogia", "Procurando o que se salva"] };
const roastButtons = () => `<div class="roasts">${Object.entries(ROASTS).map(([k, [t]]) => `<button type="button" class="btn ${k === "xinga" ? "main" : ""}" data-roast="${k}">${t}</button>`).join("")}</div>`;
const roastBox = r => { const t = r?.[r.last]; return t ? `<p>${esc(t.text)}</p><p class="help">${t.ai ? "Texto da IA, em cima dos números desta partida." : "Texto do app, em cima dos números desta partida."} <button type="button" class="linkish" data-roast="${r.last}">${r.last === "xinga" ? "Xinga de novo" : "Elogia de novo"}</button></p>` : ""; };
async function askRoast(how) {
  const box = $("#roast"), id = G.id, all = document.querySelectorAll("[data-roast]"); box.hidden = false; box.innerHTML = `<p class="dim" role="status">${ROASTS[how][1]}.</p>`; all.forEach(b => b.disabled = true);
  try {
    const r = await api("/api/roast", { id, how }); if (G.id !== id || !box.isConnected) return;
    G.roast = { ...G.roast, [how]: r, last: how }; box.innerHTML = roastBox(G.roast);
  } catch (x) { if (box.isConnected) box.innerHTML = `<p>${esc(x.message)}</p>`; }
  document.querySelectorAll("[data-roast]").forEach(b => b.disabled = false);
}
