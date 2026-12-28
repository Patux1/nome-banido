"use strict";
// O Início: a capa com a arte do campeão, o seu ano dia por dia, a hora em que você joga melhor e com quem você ganha.
/** A arte do campeão que você mais joga, atrás do seu nome. O espaço dela já nasce reservado, para a tela não pular quando ela chega. Se não vier, o cabeçalho encolhe e fica liso. */
const artOf = c => { const id = D.champs[c]?.id; return id ? `<div class="art"><img src="https://ddragon.leagueoflegends.com/cdn/img/champion/centered/${id}_0.jpg" alt="" decoding="async" onload="this.classList.add('in')" onerror="artGone(this)"></div>` : ""; };
const artGone = i => i.src.includes("/centered/") ? i.src = i.src.replace("/centered/", "/splash/") : (i.closest(".cover").classList.remove("on"), i.parentNode.remove());
function coverBox(l, rank) {
  const noted = l.filter(g => g.note != null), wins = l.filter(g => g.win).length, k = [0, 1, 2].map(i => l.reduce((a, g) => a + g.kda[i], 0)), by = {};
  l.forEach(g => by[g.champ] = (by[g.champ] || 0) + 1);
  const most = Object.entries(by).sort((a, b) => b[1] - a[1])[0]?.[0], up = rank ? rank.wins - rank.losses : 0;
  const art = artOf(most);
  return `<section class="cover ${art ? "on" : ""}">${art}<div class="hero">${mePic(74)}
      <div><h1 class="named">${esc(myName())}</h1><p class="rank">${rank ? `${crest({ tier: rank.tier, div: rank.rank, lp: rank.leaguePoints }, 26)}<b>${rankName(rank)}, ${rank.leaguePoints} PDL</b> <span class="dim num">${rank.wins} vitórias e ${rank.losses} derrotas${up ? `, saldo ${up > 0 ? "+" : "−"}${Math.abs(up)}` : ""}</span>` : '<span class="dim">Sem elo na solo/duo</span>'}</p></div>
      <dl class="stats num">${noted.length ? `<div><dt>nota média</dt><dd>${note1(noted.reduce((a, g) => a + g.note, 0) / noted.length)}</dd></div>` : ""}<div><dt>vitórias</dt><dd>${nf(wins / l.length * 100)}%</dd></div><div><dt>KDA</dt><dd>${kdaOf(k)}</dd></div><p class="dim">em ${games(l.length)} que o coach analisou</p></dl></div></section>`;
}

const dayName = d => d.toLocaleDateString("pt-BR", { weekday: "short", day: "numeric", month: "long" });
const isoOf = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const share = r => `${nf(r.w / r.n * 100)}%`;
/** Um quadrado por dia: a cor é o saldo de vitórias e derrotas, e fica mais forte até três de diferença. */
function yearBox(y) {
  if (!y?.n) return "";
  const by = Object.fromEntries(y.days.map(([d, w, l]) => [d, [w, l]])), [Y, M, D0] = y.from.split("-").map(Number), cells = [], months = []; let good = 0, bad = 0, last = -1;
  for (let i = 0; ; i++) {
    const d = new Date(Y, M - 1, D0 + i), iso = isoOf(d); if (iso > y.to) break;
    const [w, l] = by[iso] || [0, 0], gap = Math.min(3, Math.abs(w - l)); w > l ? good++ : l > w && bad++;
    if (i % 7 === 0 && d.getMonth() !== last) { last = d.getMonth(); months.push([i / 7 + 1, d.toLocaleDateString("pt-BR", { month: "short" }).replace(".", "")]); }
    cells.push(`<i class="${!w && !l ? "" : w === l ? "e" : (w > l ? "w" : "l") + gap}" title="${esc(dayName(d))}: ${w || l ? tally(w, l) : "sem jogo"}"></i>`);
  }
  const h = y.hours, spot = (t, r, c) => r ? `<div><span class="dim">${t}</span><b>${r.say}</b><span class="${c} num">${share(r)} em ${games(r.n)}</span></div>` : "";
  return `<section class="panel year"><div class="headline"><h2>Seu ano, dia por dia</h2><span class="dim">26 semanas</span></div>
      <div class="months" aria-hidden="true">${months.filter(([c], i) => !months[i + 1] || months[i + 1][0] - c > 1).map(([c, t]) => `<span style="grid-column:${c}">${t}</span>`).join("")}</div>
      <div class="days" role="img" aria-label="Últimas 26 semanas: ${good} dias com mais vitórias e ${bad} com mais derrotas">${cells.join("")}</div>
      <p class="keys"><span><i class="w3"></i>mais vitórias</span><span><i class="l3"></i>mais derrotas</span><span><i class="e"></i>empate</span><span><i></i>sem jogo</span></p>
      ${h.best || h.worst ? `<div class="hours">${spot("Você joga melhor", h.best, "up")}${spot(h.best ? "E pior" : "Você joga pior", h.worst, "down")}</div>`
      : `<div class="hours flat"><p>${h.few ? "Com umas 40 partidas, o app já consegue dizer em que hora você joga melhor." : "Nenhum horário foge da sorte: a diferença entre eles cabe no acaso."}</p>${h.few ? "" : `<p class="dim num">${h.parts.filter(p => p.n >= 5).sort((a, b) => b.n - a.n).map(p => `${upper(p.name)}: ${share(p)} em ${games(p.n)}`).join(". ")}.</p>`}</div>`}
      <p class="help">Todos os modos, menos contra bots, treino e personalizada.</p></section>`;
}
function matesBox(y) {
  const m = y?.mates; if (!m || !m.read[1]) return "";
  const row = (name, say, r, tone) => `<li><span><b>${esc(name)}</b><small>${esc(say)}</small></span><span class="num"><b class="${tone}">${share(r)}</b><small>${games(r.n)}</small></span></li>`;
  const rate = r => (r.w + 2.5) / (r.n + 5), l = m.rows.map(r => [rate(r), row(r.name, r.say, r, r.tone)]), left = m.read[1] - m.read[0];      // poucos jogos puxam para o meio: 4 de 4 não passa na frente de 40 de 60
  if (l.length && m.alone.n >= 5) l.push([rate(m.alone), row("Sozinho", "sem ninguém que se repita no seu time", m.alone, "")]);
  l.sort((a, b) => b[0] - a[0]);
  const wait = left > m.read[1] * .03 ? `<p class="help">${m.read[0] ? `Lidas ${m.read[0]} de ${m.read[1]} partidas.` : "Falta ler quem jogou com você em cada partida."} Com o cliente do LoL aberto e você fora de partida, o app lê o resto sozinho.</p>` : "";
  return `<section class="panel mates"><h2>Com quem você ganha</h2>${l.length ? `<ul class="mini one">${l.map(r => r[1]).join("")}</ul>` : m.read[0] ? `<p class="dim">${wait ? "Por enquanto, ninguém" : "Ninguém"} apareceu quatro vezes ou mais do seu lado.${m.alone.n >= 5 ? ` Sozinho, você venceu ${share(m.alone)} de ${games(m.alone.n)}.` : ""}</p>` : ""}${wait}</section>`;
}
/** Refaz só o quadro das duplas, sem mexer no resto da tela. */
async function crewBox() {
  const y = await api("/api/year").catch(() => null), box = $(".mates"); if (!y || !box) return;
  const html = matesBox(y); html ? box.outerHTML = html : box.remove();
}
