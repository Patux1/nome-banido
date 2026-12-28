"use strict";
// O palco: desenha a partida no minimapa e toca trechos dela. Serve o mapa grande, os clipes dos erros e os highlights.
// Abate, torre e monstro têm hora e lugar exatos. A posição de cada um é gravada uma vez por minuto, e no meio disso o caminho é estimado.
const Stage = (() => {
  const pics = new Map(), UP = "#4F95B0", DOWN = "#B55D56", GOLD = "#C5AB71";
  const image = src => { let p = pics.get(src); if (!p) { p = new Image(); p.onload = () => { p.ok = true; redraw(); }; p.src = src; pics.set(src, p); } return p; };
  const live = new Set();                       // palcos na tela, para redesenhar quando um rosto termina de carregar
  let due = 0;
  const redraw = () => { due ||= requestAnimationFrame(() => { due = 0; live.forEach(s => s.canvas.isConnected ? s.running || s.paint() : live.delete(s)); }); };
  const LANE = { top: [[118, 250], [112, 1060], [150, 1200], [285, 1335], [430, 1376], [1235, 1370]], mid: [[230, 230], [1255, 1255]], bot: [[250, 118], [1060, 112], [1200, 150], [1335, 285], [1376, 430], [1370, 1235]] };
  const WOOD = [[[225, 505], [215, 925], [330, 1035], [625, 745], [430, 545], [325, 480]]];                       // a selva de um lado; as outras três são espelho dela
  WOOD.push(WOOD[0].map(([x, y]) => [y, x])); WOOD.push(...WOOD.slice().map(w => w.map(([x, y]) => [1485 - x, 1485 - y])));
  const CAMP = [[215, 840], [380, 790], [370, 650], [700, 540], [775, 400], [840, 270]].flatMap(([x, y]) => [[x, y], [1485 - x, 1485 - y]]);
  const TOWERS = { 1: [[98, 1044], [151, 670], [117, 429], [585, 640], [505, 481], [365, 370], [1050, 103], [692, 148], [428, 125], [175, 227], [218, 181]], 0: [[432, 1388], [794, 1341], [1048, 1365], [896, 851], [977, 1011], [1113, 1121], [1387, 451], [1333, 823], [1362, 1057], [1261, 1308], [1305, 1261]] };
  const PIT = [[987, 441], [501, 1047]];
  const spot = (k, t) => {
    const d = k.d.find(d => t >= d[0] && t < d[1]), p = k.p;
    let n = p.findIndex(q => q[0] > t); if (n < 0) n = p.length;
    const a = p[Math.max(0, n - 1)], b = p[Math.min(n, p.length - 1)];
    if (d) { const at = p.filter(q => q[0] <= d[0] + 1).at(-1) || a; return { x: at[1], y: at[2], dead: t - d[0], back: d[1] - t }; }
    const w = b[0] > a[0] ? Math.max(0, Math.min(1, (t - a[0]) / (b[0] - a[0]))) : 0;
    return { x: a[1] + (b[1] - a[1]) * w, y: a[2] + (b[2] - a[2]) * w };
  };

  // o chão: não muda, então é pintado uma vez por tamanho e enquadramento
  function ground(W, V, dpr, ours) {
    const c = document.createElement("canvas"); c.width = c.height = Math.round(W * dpr);
    const g = c.getContext("2d"), s = W / V.w, X = x => (x - V.x) * s, Y = y => W - (y - V.y) * s;
    const line = (pts, w, col) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y))); g.lineWidth = w * s; g.strokeStyle = col; g.stroke(); };
    const dot = (x, y, r, col) => { g.beginPath(); g.arc(X(x), Y(y), r * s, 0, 7); g.fillStyle = col; g.fill(); };
    g.scale(dpr, dpr); g.lineJoin = g.lineCap = "round"; g.fillStyle = "#0B1013"; g.fillRect(0, 0, W, W);
    g.fillStyle = "#151C1F"; g.beginPath(); g.roundRect(X(20), Y(1465), 1445 * s, 1445 * s, 190 * s); g.fill();
    line([[215, 1290], [420, 1085], [742, 742], [1065, 400], [1275, 210]], 150, "#172F39"); line([[215, 1290], [742, 742], [1275, 210]], 62, "#1D3E4A");
    PIT.forEach(([x, y]) => { dot(x, y, 88, "#172F39"); dot(x, y, 50, "#1D3E4A"); });
    for (const w of WOOD) { g.beginPath(); w.forEach(([x, y], i) => i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y))); g.closePath(); g.fillStyle = g.strokeStyle = "#17241D"; g.lineWidth = 58 * s; g.stroke(); g.fill(); }
    CAMP.forEach(([x, y]) => { dot(x, y, 33, "#1F2F26"); dot(x, y, 15, "#34493C"); });
    for (const [x, y, side] of [[40, 40, 1], [1445, 1445, 0]]) {               // as duas bases, com o nexus no meio
      const col = side === ours ? "79,149,176" : "181,93,86"; g.save(); g.beginPath(); g.roundRect(X(20), Y(1465), 1445 * s, 1445 * s, 190 * s); g.clip();
      dot(x, y, 445, "#1B2428"); dot(x, y, 445, `rgba(${col},.13)`); g.restore(); const n = side ? 172 : 1313; dot(n, n, 46, `rgba(${col},.35)`); dot(n, n, 22, `rgba(${col},.8)`);
    }
    for (const l of [LANE.mid, LANE.top, LANE.bot]) { line(l, 70, "#292D2B"); line(l, 44, "#393C37"); }
    return c;
  }

  class Scene {
    /** g: {seats, tracks, kills, downs, takes, blue, me}. opt: cuts, zoom [x, y], focus (quem marcar além de você), at (instante parado). */
    constructor(canvas, g, opt = {}) {
      this.canvas = canvas; this.g = g; this.opt = opt; this.t = opt.at ?? 0; this.running = false; this.speed = opt.speed || 3;
      const z = opt.zoom, w = z ? opt.reach || 700 : 1510;
      this.V = { w, x: z ? Math.max(-12, Math.min(1498 - w, z[0] - w / 2)) : -12, y: z ? Math.max(-12, Math.min(1498 - w, z[1] - w / 2)) : -12 };
      live.add(this); this.fit();
    }
    fit() {
      const W = Math.round(this.canvas.clientWidth) || 200, dpr = Math.min(2, devicePixelRatio || 1);
      if (W !== this.W || dpr !== this.dpr) { this.W = W; this.dpr = dpr; this.canvas.width = this.canvas.height = Math.round(W * dpr); this.base = ground(W, this.V, dpr, +this.g.blue); }
      this.paint();
    }
    paint() {
      const { g, t, W, V, dpr } = this, c = this.canvas.getContext("2d"), s = W / V.w, X = x => (x - V.x) * s, Y = y => W - (y - V.y) * s, big = W > 330, me = g.me;
      c.setTransform(dpr, 0, 0, dpr, 0, 0); c.globalAlpha = 1; c.drawImage(this.base, 0, 0, W, W);
      const fell = g.downs.filter(d => d[0] <= t), ours = +g.blue;
      const tw = Math.max(2.4, Math.min(7, 26 * s));
      for (const side of [1, 0]) for (const [x, y] of TOWERS[side]) {       // side 1: base azul
        const gone = fell.find(d => Math.hypot(d[1] - x, d[2] - y) < 60 && !d[4].includes("inib")), mine = side === ours;
        if (gone && t - gone[0] > 5) continue;
        c.fillStyle = mine ? UP : DOWN; c.globalAlpha = gone ? .35 : .9; c.save(); c.translate(X(x), Y(y)); c.rotate(Math.PI / 4); c.fillRect(-tw / 2, -tw / 2, tw, tw); c.restore();
        if (gone) { c.globalAlpha = 1 - (t - gone[0]) / 5; c.beginPath(); c.arc(X(x), Y(y), tw + (t - gone[0]) * 5, 0, 7); c.strokeStyle = GOLD; c.lineWidth = 2; c.stroke(); }
      }
      c.globalAlpha = 1;
      for (const [at, x, y, , mine] of g.takes) if (t >= at && t < at + 6) { c.globalAlpha = 1 - (t - at) / 6; c.beginPath(); c.arc(X(x), Y(y), 30 * s + 12 + (t - at) * 5, 0, 7); c.strokeStyle = mine ? UP : DOWN; c.lineWidth = 3; c.stroke(); }
      c.globalAlpha = 1;
      const r = V.w > 1000 ? Math.max(7.5, W * .033) : Math.max(11, W * .055), who = Object.keys(g.seats), here = {};
      for (const i of who) here[i] = spot(g.tracks[i], t);
      const hero = String(this.opt.focus ?? me), mark = new Set([String(me), hero]);          // de quem é o lance, em dourado; você, quando é de outro, em branco
      for (const i of [hero]) {                                                // rastro de quem o clipe acompanha
        if (here[i].dead != null) continue;
        c.beginPath(); let on = false;
        for (let u = Math.max(0, t - 14); u <= t; u += 1) { const q = spot(g.tracks[i], u); if (q.dead != null) { on = false; continue; } on ? c.lineTo(X(q.x), Y(q.y)) : c.moveTo(X(q.x), Y(q.y)); on = true; }
        c.strokeStyle = GOLD; c.globalAlpha = .55; c.lineWidth = Math.max(1.5, r * .22); c.lineCap = c.lineJoin = "round"; c.stroke(); c.globalAlpha = 1;
      }
      for (const [at, x, y, v, k] of g.kills) if (k && t >= at && t < at + 1.6 && here[k].dead == null) {        // de quem veio o abate
        c.globalAlpha = 1 - (t - at) / 1.6; c.beginPath(); c.moveTo(X(here[k].x), Y(here[k].y)); c.lineTo(X(x), Y(y)); c.strokeStyle = g.seats[k][2] ? UP : DOWN; c.lineWidth = 2; c.stroke(); c.globalAlpha = 1;
      }
      const order = who.sort((a, b) => (here[b].dead != null) - (here[a].dead != null) || mark.has(a) - mark.has(b));
      const put = [];
      for (const i of order) {
        const q = here[i], [ch, , mine] = g.seats[i]; let x = X(q.x), y = Y(q.y);
        if (q.dead != null && q.dead > 9) continue;                          // corpo some depois de uns segundos
        if (x < -r || y < -r || x > W + r || y > W + r) continue;
        if (q.dead == null) for (let n = 0; n < 9 && put.some(p => Math.hypot(p[0] - x, p[1] - y) < r * 1.25); n++) { const a = n * 2.4 + +i; x = X(q.x) + Math.cos(a) * r * (.7 + n * .22); y = Y(q.y) + Math.sin(a) * r * (.7 + n * .22); }     // amontoado na base ou na luta: abre um pouco
        put.push([x, y]);
        const p = D.champs[ch] ? image(`${cdn()}/champion/${D.champs[ch].id}.png`) : null, hot = mark.has(i), R = hot ? r * 1.18 : r;
        c.save(); c.globalAlpha = q.dead != null ? Math.max(.25, .8 - q.dead * .07) : 1; c.beginPath(); c.arc(x, y, R, 0, 7); c.fillStyle = "#1D272D"; c.fill(); c.save(); c.clip();
        if (q.dead != null) c.filter = "grayscale(1)";
        if (p?.ok) c.drawImage(p, x - R * 1.1, y - R * 1.1, R * 2.2, R * 2.2);
        else { c.fillStyle = "#9C998E"; c.font = `600 ${Math.round(R * .85)}px "Source Sans 3",sans-serif`; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(cname(ch).slice(0, 2), x, y + 1); }
        c.restore(); c.filter = "none"; c.beginPath(); c.arc(x, y, R, 0, 7); c.lineWidth = Math.max(1.6, R * .17); c.strokeStyle = mine ? UP : DOWN; c.stroke();
        if (hot && q.dead == null) { c.beginPath(); c.arc(x, y, R + Math.max(1.6, R * .2), 0, 7); c.lineWidth = Math.max(1.4, R * .15); c.strokeStyle = i === hero ? GOLD : "#E8E2D3"; c.stroke(); }
        if (q.dead != null) { c.globalAlpha = Math.max(.3, 1 - q.dead * .09); const k = R * .72; c.beginPath(); c.moveTo(x - k, y - k); c.lineTo(x + k, y + k); c.moveTo(x + k, y - k); c.lineTo(x - k, y + k); c.lineWidth = Math.max(2, R * .24); c.lineCap = "round"; c.strokeStyle = mine ? DOWN : GOLD; c.stroke(); }
        c.restore();
      }
      if (this.opt.clock !== false) {
        const text = clock(t), f = big ? 18 : 14; c.font = `600 ${f}px "Source Sans 3",sans-serif`; c.textAlign = "left"; c.textBaseline = "top"; const w = c.measureText(text).width;
        c.fillStyle = "rgba(11,16,19,.78)"; c.fillRect(6, 6, w + 14, f + 8); c.fillStyle = "#E8E2D3"; c.fillText(text, 13, 10);
      }
      this.opt.onpaint?.(t);
    }
    /** Toca os trechos em sequência. Sem repetir, para no fim. */
    play(loop = true) {
      this.stop(); this.running = true;
      const cuts = this.opt.cuts; let n = cuts.findIndex(([a, b]) => this.t >= a && this.t < b - .5); if (n < 0) { n = 0; this.t = cuts[0][0]; }
      let last = performance.now(), wait = 0;
      const step = now => {
        if (!this.running) return;
        if (!this.canvas.isConnected) { this.running = false; live.delete(this); return; }
        const dt = Math.min(.1, (now - last) / 1000); last = now;
        if (wait > 0) wait -= dt;
        else {
          this.t += dt * this.speed;
          if (this.t >= cuts[n][1]) {
            this.t = cuts[n][1];
            if (n + 1 < cuts.length) { this.t = cuts[++n][0]; wait = .25; } else if (loop) { n = 0; wait = .9; this.back = true; } else { this.paint(); this.stop(); this.opt.onend?.(); return; }
          } else if (this.back && wait <= 0) { this.back = false; this.t = cuts[0][0]; }
          this.paint();
        }
        this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    }
    stop() { this.running = this.back = false; cancelAnimationFrame(this.raf); }
    show(t) { this.stop(); this.t = t; this.paint(); }
  }
  return { Scene, spot, ground };
})();

// ---------- clipes ----------
const EYE = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 4.2v11.6L16 10z" fill="currentColor"/></svg>';
const HOWTO = matchMedia("(hover: none)").matches ? "Toque em um clipe para abrir grande." : "Passe o mouse em um clipe para tocar. Clique para abrir grande.";
const reels = new Map();                         // clipe na tela -> o que ele toca
let reelId = 0;
/** O vídeo de um lance na página, ou nada: sem filmagem não tem clipe. clip: {g, cuts, zoom, at, focus, title, text, match, tags}. */
function clipBox(clip, size = "") {
  const v = filmOf(clip); if (!v) return "";
  const id = ++reelId; reels.set(String(id), clip);
  return `<figure class="clip ${size}" data-reel="${id}"><video src="${esc(v.url)}#t=${(inFilm(v, clip.at) ?? 0).toFixed(1)}" muted loop playsinline preload="metadata" tabindex="-1"></video><span class="stamp num">${clock(clip.at)}</span><button type="button" class="see" aria-label="Ver o clipe: ${esc(clip.title)}">${EYE}</button></figure>`;
}
function wireClips(root = main) {
  for (const [id] of reels) if (!document.querySelector(`[data-reel="${id}"]`)) reels.delete(id);
  root.querySelectorAll(".clip:not([data-on])").forEach(f => {
    const c = reels.get(f.dataset.reel), v = filmOf(c), vid = $("video", f), from = inFilm(v, c.cuts[0][0]) ?? 0, still = inFilm(v, c.at) ?? from; f.dataset.on = 1;
    f.roll = () => { vid.currentTime = from; vid.play().catch(() => {}); f.classList.add("on"); };
    const rest = () => { vid.pause(); vid.currentTime = still; f.classList.remove("on"); };
    f.onpointerenter = e => { if (e.pointerType === "mouse") f.roll(); };
    f.onpointerleave = rest;
    vid.onerror = () => { f.remove(); };                     // apagou o arquivo na pasta: some daqui também
    $(".see", f).onfocus = e => { if (e.target.matches(":focus-visible")) f.roll(); };
    $(".see", f).onblur = rest;
    $(".see", f).onclick = () => { rest(); openClip(c); };
  });
}
// trecho curto toca quase no ritmo do jogo; comprido acelera para caber em uns dez segundos
const speedOf = cuts => Math.max(1.6, Math.min(9, cuts.reduce((a, [x, y]) => a + y - x, 0) / 10));

const film = { list: [], state: null };           // os vídeos que existem e o que o gravador de replay está fazendo
/** O vídeo que melhor mostra um lance: tem que conter o momento, e ganha o que mais coincide com o trecho. */
function filmOf(c) {
  if (!c?.match) return null;
  const size = l => l.reduce((n, [a, b]) => n + b - a, 0); let best = null, top = 0;
  for (const v of film.list) {
    if (v.match !== c.match || !v.cuts.some(([a, b]) => c.at >= a - 1 && c.at <= b + 1)) continue;
    const same = v.cuts.reduce((n, [a, b]) => n + c.cuts.reduce((m, [x, y]) => m + Math.max(0, Math.min(b, y) - Math.max(a, x)), 0), 0), fit = same / Math.max(1, size(v.cuts), size(c.cuts));
    if (fit > top) { top = fit; best = v; }
  }
  return best;
}
/** Minuto da partida -> segundo do vídeo. Um vídeo pode juntar vários trechos. */
const inFilm = (v, t) => { for (const [a, b, at] of v.cuts) if (t >= a - 1.5 && t <= b + 1.5) return at + Math.max(0, Math.min(b, t) - a); return null; };
const filmed = id => film.list.some(v => v.match === id);
async function loadFilm() { try { const r = await api("/api/clips"); film.list = r.list; film.state = r; } catch { film.list = []; } }

// clipe que você abriu com um clique toca com som, no volume que você deixou da última vez. A prévia, com o mouse em cima, é sempre muda
const loud = {
  last() { try { return JSON.parse(localStorage.getItem("som")) || {}; } catch { return {}; } },
  set(vid) {
    const { v = .6, m = false } = this.last(); vid.volume = v; vid.muted = m;
    vid.addEventListener("volumechange", () => { if (!vid.dataset.hushed) try { localStorage.setItem("som", JSON.stringify({ v: vid.volume, m: vid.muted })); } catch { } });
    return vid;
  },
  async play(vid) { try { await vid.play(); } catch (e) { if (e.name === "NotAllowedError") { vid.dataset.hushed = 1; vid.muted = true; vid.play().catch(() => {}); } } },
};

function openClip(c) {
  if (c.g?.flat) return openPlain(c);                       // fora das partidas que o coach analisa, o jogo não diz onde cada um estava: só tem o vídeo
  const box = $("#stage"), v = filmOf(c), len = c.cuts.reduce((a, [x, y]) => a + y - x, 0), fresh = c.match && c.patch && samePatch(c.patch);
  box.innerHTML = `<div class="stagebox"><div class="screen">${v ? `<video src="${esc(v.url)}" controls loop playsinline></video>` : ""}<canvas ${v ? "hidden" : ""} aria-label="Minimapa com a jogada animada"></canvas>
      <div class="deck" ${v ? "hidden" : ""}><button class="btn" data-k="play" aria-label="Pausar">Pausar</button><input type="range" min="0" max="1000" value="0" aria-label="Posição no clipe"><div class="seg" role="group" aria-label="Velocidade">${[["1", "1x"], ["3", "3x"], ["6", "6x"]].map(([k, t]) => `<button type="button" data-rate="${k}">${t}</button>`).join("")}</div></div></div>
    <div class="about"><div class="headline"><h2>${esc(c.title)}</h2><button class="btn" data-k="close">Fechar</button></div>
      ${c.tags?.length ? `<p class="row" style="gap:6px;margin-bottom:10px">${c.tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</p>` : ""}<p>${esc(c.text || "")}</p>${c.drill ? `<p class="do">${esc(c.drill)}</p>` : ""}
      <ol class="beats">${beats(c).map(b => `<li><button type="button" data-t="${b.t}"><b class="num">${clock(b.t)}</b><span>${b.html}</span></button></li>`).join("")}</ol>
      <div class="row acts">${v ? '<button class="btn" data-k="swap">Ver no mapa</button>' : ""}${fresh && !v && !c.many ? '<button class="btn main" data-k="film">Gravar em vídeo</button>' : ""}${fresh ? '<button class="btn" data-k="watch">Assistir no replay</button>' : ""}${c.link ? `<a class="btn" href="${esc(c.link)}">Abrir a partida</a>` : ""}</div>
      <p class="help" id="filmsay">${v ? "" : c.match && film.state && !fresh ? "Esta partida não foi filmada, e o LoL só abre o replay no patch em que ela foi jogada. " : ""}${v ? "" : "Abates, torres e objetivos estão no lugar e na hora exatos. O caminho de cada um é estimado, porque o LoL só guarda a posição uma vez por minuto."}</p></div></div>`;
  box.showModal();
  const cv = $("canvas", box), bar = $("input[type=range]", box), btn = $('[data-k="play"]', box), s = new Stage.Scene(cv, c.g, { cuts: c.cuts, zoom: c.zoom, reach: c.reach, focus: c.focus, at: c.cuts[0][0], speed: 3, onpaint: t => {
    let sum = 0; for (const [a, b] of c.cuts) { if (t >= a && t <= b) { sum += t - a; break; } if (t > b) sum += b - a; } if (document.activeElement !== bar || s?.running) bar.value = sum / len * 1000;
    box.querySelectorAll(".beats button").forEach(b => b.classList.toggle("now", Math.abs(+b.dataset.t - t) < 2.5)); } });
  const rate = v => { s.speed = v; box.querySelectorAll("[data-rate]").forEach(b => b.setAttribute("aria-pressed", +b.dataset.rate === v)); };
  const run = on => { on ? s.play() : s.stop(); btn.textContent = on ? "Pausar" : "Tocar"; btn.setAttribute("aria-label", btn.textContent); };
  if (v) { const vid = loud.set($("video", box)), from = inFilm(v, c.cuts[0][0]) ?? 0; loud.play(vid); vid.onloadedmetadata = () => { if (from > 2) vid.currentTime = from; }; vid.ontimeupdate = () => box.querySelectorAll(".beats button").forEach(b => { const at = inFilm(v, +b.dataset.t); b.classList.toggle("now", at != null && Math.abs(at - vid.currentTime) < 1.6); }); }
  rate(len > 45 ? 6 : 3); if (!v) run(!matchMedia("(prefers-reduced-motion: reduce)").matches); s.fit();
  bar.oninput = () => { let left = bar.value / 1000 * len; run(false); for (const [a, b] of c.cuts) { if (left <= b - a) { s.show(a + left); return; } left -= b - a; } };
  box.onclick = async e => {
    if (e.target === box) return box.close();
    const k = e.target.closest("[data-k]")?.dataset.k, r = e.target.closest("[data-rate]"), b = e.target.closest(".beats button");
    if (r) return rate(+r.dataset.rate);
    if (b) { if (!cv.hidden) { run(false); s.show(+b.dataset.t + .4); } else { const vid = $("video", box); vid.currentTime = Math.max(0, (inFilm(v, +b.dataset.t) ?? 0) - 1.5); vid.play(); } return; }
    if (k === "close" || e.target.closest("a")) box.close();
    if (k === "play") run(!s.running);
    if (k === "swap") { const vid = $("video", box), map = !cv.hidden; cv.hidden = map; $(".deck", box).hidden = map; vid.hidden = !map; e.target.textContent = map ? "Ver no mapa" : "Ver o vídeo"; map ? (run(false), vid.play()) : (vid.pause(), s.fit(), run(true)); }
    if (k === "film") askFilm([c]);
    if (k === "watch") watchReplay(c);
  };
  box.onclose = () => { s.stop(); box.innerHTML = ""; };
}
/** O clipe de um modo sem análise: o vídeo, o que aconteceu nele e o placar da partida. */
function openPlain(c) {
  const box = $("#stage"), v = filmOf(c); if (!v) return;
  box.innerHTML = `<div class="stagebox"><div class="screen"><video src="${esc(v.url)}" controls loop playsinline></video></div>
    <div class="about"><div class="headline"><h2>${esc(c.title)}</h2><button class="btn" data-k="close">Fechar</button></div>
      ${c.tags?.length ? `<p class="row" style="gap:6px;margin-bottom:10px">${c.tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</p>` : ""}<p>${esc(c.text || "")}</p>
      <ol class="beats">${beats(c).map(b => `<li><button type="button" data-t="${b.t}"><b class="num">${clock(b.t)}</b><span>${b.html}</span></button></li>`).join("")}</ol>
      ${c.link ? `<div class="row acts"><a class="btn" href="${esc(c.link)}">Abrir a partida</a></div>` : ""}</div></div>`;
  box.showModal();
  const vid = loud.set($("video", box)), from = inFilm(v, c.cuts[0][0]) ?? 0; loud.play(vid);
  vid.onloadedmetadata = () => { if (from > 2) vid.currentTime = from; };
  vid.ontimeupdate = () => box.querySelectorAll(".beats button").forEach(b => { const at = inFilm(v, +b.dataset.t); b.classList.toggle("now", at != null && Math.abs(at - vid.currentTime) < 1.6); });
  box.onclick = e => {
    const b = e.target.closest(".beats button");
    if (b) { vid.currentTime = Math.max(0, (inFilm(v, +b.dataset.t) ?? 0) - 1.5); return vid.play(); }
    if (e.target === box || e.target.closest('[data-k="close"], a')) box.close();
  };
  box.onclose = () => { box.innerHTML = ""; };
}
/** Os lances de um clipe, em ordem: abates, objetivos e torres. */
function beats(c) {
  const g = c.g, inside = t => c.cuts.some(([a, b]) => t >= a - .5 && t <= b + .5), n = i => g.seats[i] ? `<b class="${g.seats[i][2] ? "up" : "down"}">${esc(cname(g.seats[i][0]))}</b>` : "a torre";
  const M = { DRAGON: "o Dragão", BARON_NASHOR: "o Barão", RIFTHERALD: "o Arauto", HORDE: "Vastilarvas", ATAKHAN: "Atakhan", ELDER: "o Dragão Ancião" };
  return [...g.kills.map(k => ({ t: k[0], html: `${k[4] ? n(k[4]) : "Torre ou tropa"} derrubou ${n(k[3])}${k[5].length ? ` <small>com ${list3(k[5].map(i => cname(g.seats[i][0])))}</small>` : ""}` })),
    ...g.takes.map(t => ({ t: t[0], html: `<b class="${t[4] ? "up" : "down"}">${t[4] ? "Seu time" : "Eles"}</b> levou ${M[t[3]] || "um objetivo"}`.replace("Eles</b> levou", "Eles</b> levaram") })),
    ...g.downs.map(d => ({ t: d[0], html: `Caiu ${d[4] === "inibidor" ? "um inibidor" : "uma " + d[4]} ${d[3] ? '<b class="down">do seu time</b>' : '<b class="up">deles</b>'}` }))].filter(b => inside(b.t)).sort((a, b) => a.t - b.t).slice(0, 24);
}
