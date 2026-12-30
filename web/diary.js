"use strict";
// O que passa de uma partida para a outra: a análise que abre sozinha, o aviso de derrotas seguidas, o caderno de confrontos e a conferência da previsão.

// ---------- a análise da partida que acabou ----------
const review = { seen: null, offer: null, touched: 0, BUSY: new Set(["Matchmaking", "ReadyCheck", "ChampSelect", "GameStart", "InProgress", "Reconnect"]) };
for (const k of ["pointerdown", "keydown", "wheel"]) addEventListener(k, () => { review.touched = Date.now(); }, { passive: true });
/** Chegou partida nova ao histórico? Abre a análise dela, a não ser que você esteja na fila, na seleção, em partida ou mexendo no app: aí só avisa. */
function lookDone() {
  const d = S.done;
  if (review.seen === null) review.seen = d?.id || "";
  else if (d && d.id !== review.seen) {
    review.seen = d.id;
    const using = document.hasFocus() && Date.now() - review.touched < 20000;
    if (S.config.open_review && !review.BUSY.has(S.phase) && !using) { location.hash = "#partida/" + d.id; api("/api/front", {}).catch(() => {}); }
    else review.offer = d;
  }
  if (review.offer && location.hash === "#partida/" + review.offer.id) review.offer = null;
  const o = review.offer, box = $("#ready"), html = !o ? "" : `<div><p><b>A análise da partida de ${esc(cname(o.champ))} está pronta.</b></p></div><span class="row"><button class="btn main" data-ready="1">Abrir a análise</button><button class="btn" data-ready="">Depois</button></span>`;
  if (box.dataset.now !== html) { box.dataset.now = html; box.innerHTML = html; box.hidden = !html; }
}
document.querySelector("#ready").onclick = e => {
  const b = e.target.closest("[data-ready]"); if (!b) return;
  if (b.dataset.ready) location.hash = "#partida/" + review.offer.id;
  review.offer = null; lookDone();
};

// ---------- freio de tilt: só avisa ----------
const calm = new Set();                         // avisos que você já fechou. Vale até a próxima derrota ou até fechar o app
const longSay = s => s < 5400 ? `${Math.round(s / 60)} minutos` : `${Math.floor(s / 3600)}h${String(Math.round(s % 3600 / 60)).padStart(2, "0")}`;
const oneBack = t => t.after[0] >= 3 ? ` Das ${t.after[0]} vezes em que você jogou mais uma depois de três seguidas, venceu ${t.after[1] || "nenhuma"}.` : "";
const tiltBox = t => !t || calm.has(t.match) ? "" : `<div class="note tilt"><p><b>${t.n} derrotas seguidas em ${longSay(t.long)}.</b> Boa hora para uma pausa: levante, beba água e volte só se ainda quiser.${oneBack(t)}</p><button class="btn" data-calm="${esc(t.match)}">Entendi</button></div>`;
const soreBox = t => !t ? "" : `<div class="note tilt"><p><b class="num">${esc(t.kda)}. ${esc(t.title)}</b> ${esc(t.text)}</p></div>`;      // no meio da partida, enquanto você está morto
const tiltLine = t => !t ? "" : t.hot ? tiltBox(t) : `<p class="note">Foi a ${t.n}ª derrota seguida daquela sessão.</p>`;
document.addEventListener("click", e => { const b = e.target.closest?.("[data-calm]"); if (b) { calm.add(b.dataset.calm); b.closest(".tilt").remove(); } });

// ---------- a pausa entre uma partida e outra: um cronômetro no alto, e outro por cima do cliente do LoL ----------
const pause = { until: 0, timer: 0 };
function drawPause() {
  const r = S.rest, box = $("#pause"), html = !r ? "" : `<div><p><b>${esc(r.title)}</b> ${esc(r.text)}</p></div><span class="row"><b class="num" data-pause></b><button class="btn" data-unpause>Dispensar</button></span>`;
  pause.until = r ? Date.now() + r.left * 1000 : 0;
  if (box.dataset.now !== html) { box.dataset.now = html; box.innerHTML = html; box.hidden = !html; box.classList.toggle("bad", !!r?.bad); }
  clearInterval(pause.timer);
  if (!r) return;
  const tick = () => { const left = Math.round((pause.until - Date.now()) / 1000); if (left <= 0) { S.rest = null; drawPause(); } else $("[data-pause]", box).textContent = clock(left); };
  pause.timer = setInterval(tick, 1000); tick();
}
document.querySelector("#pause").onclick = async e => { if (e.target.closest("[data-unpause]")) { S.rest = null; drawPause(); await api("/api/rest", {}).catch(() => {}); } };

// ---------- caderno de confrontos ----------
const record = d => d.n ? `${tally(d.w, d.n - d.w) || games(d.n)}` : "ainda sem partidas contra ele na rota";
const goldAt14 = d => d.gd == null ? "" : Math.abs(d.gd) < 50 ? "ouro igual aos 14 minutos" : `${nf(Math.abs(d.gd))} de ouro ${d.gd > 0 ? "na frente" : "atrás"} aos 14 minutos, em média`;
/** O que você já tem sobre o rival, na seleção e na partida. */
const duelBox = d => !d ? "" : `<section class="panel facing"><div class="headline"><h2>Você contra ${esc(cname(d.champ))}</h2><a href="#escolher/confrontos">Abrir o caderno</a></div>
    ${d.text ? `<p class="jot">${esc(d.text).replace(/\n/g, "<br>")}</p>` : ""}<p class="${d.text ? "dim" : ""}">${upper(record(d))}${d.gd == null ? "" : `, ${goldAt14(d)}`}.</p>
    ${d.games.length ? `<div class="row lastfew">${d.games.map(g => `<a href="#partida/${esc(g.id)}" title="${g.win ? "Vitória" : "Derrota"} de ${esc(cname(g.champ))}, ${ago(g.ts)}">${champ(g.champ, 30)}<i class="${g.win ? "w" : ""}">${g.win ? "V" : "D"}</i></a>`).join("")}</div>` : ""}</section>`;
const jotBox = (d, label = "O que lembrar contra ele") => `<label class="field jotting"><span>${esc(label)} <em aria-live="polite"></em></span><textarea rows="2" maxlength="1200" data-jot="${d.champ}" placeholder="Ex.: não trocar no nível 2; guardar o salto para a corrente dele">${esc(d.text || "")}</textarea></label>`;
const jots = {};                                // o que ainda não foi salvo: {campeão: relógio}
async function saveJot(box) {
  const id = box.dataset.jot, say = $("em", box.closest(".jotting")); clearTimeout(jots[id]); delete jots[id];
  try { await api("/api/duels", { champ: +id, text: box.value }); if (say) { say.textContent = "guardado"; setTimeout(() => { if (say.textContent === "guardado") say.textContent = ""; }, 2500); } }
  catch (x) { if (say) say.textContent = "não salvou: " + x.message; }
}
document.addEventListener("input", e => { const t = e.target.closest?.("[data-jot]"); if (!t) return; clearTimeout(jots[t.dataset.jot]); jots[t.dataset.jot] = setTimeout(() => saveJot(t), 700); });
document.addEventListener("focusout", e => { const t = e.target.closest?.("[data-jot]"); if (t && jots[t.dataset.jot]) saveJot(t); });

const book = { find: "", extra: null };
async function viewDuels() {
  const l = await api("/api/duels"), have = new Set(l.map(d => d.champ)), names = Object.entries(D.champs).filter(([id]) => !have.has(+id)).sort((a, b) => a[1].name.localeCompare(b[1].name, "pt-BR"));
  $("#out").innerHTML = `<p class="dim" style="margin:16px 0">O seu histórico contra cada rival de rota e o que você quer lembrar dele. Na próxima seleção contra o mesmo campeão, isso aparece sozinho no ${LIVE_TAB}.</p>
    <div class="bar"><label class="field"><span>Procurar</span><input id="bookfind" value="${esc(book.find)}" placeholder="Nome do campeão"></label>
      <label class="field"><span>Anotar sobre quem você ainda não enfrentou</span><select id="bookadd"><option value="">Escolha um campeão</option>${names.map(([id, c]) => `<option value="${id}">${esc(c.name)}</option>`).join("")}</select></label></div>
    <div id="book" class="book"></div>`;
  const page = d => `<article class="panel" data-name="${esc(cname(d.champ).toLowerCase())}"><header>${champ(d.champ, 48)}<div><h3>${esc(cname(d.champ))}</h3><p class="dim num">${upper(record(d))}${d.gd == null ? "" : `, ${goldAt14(d)}`}</p></div></header>
      ${d.games.length ? `<div class="row lastfew">${d.games.map(g => `<a href="#partida/${esc(g.id)}" title="${g.win ? "Vitória" : "Derrota"} de ${esc(cname(g.champ))}, ${ago(g.ts)}">${champ(g.champ, 30)}<i class="${g.win ? "w" : ""}">${g.win ? "V" : "D"}</i></a>`).join("")}</div>` : ""}${jotBox(d)}</article>`;
  const draw = () => {
    const all = book.extra && !have.has(book.extra) ? [{ champ: book.extra, n: 0, w: 0, gd: null, games: [], text: "" }, ...l] : l;
    $("#book").innerHTML = all.map(page).join("") || `<div class="empty"><h2>O caderno está em branco</h2><p>Ele se enche com as suas partidas. Se quiser, já comece anotando sobre alguém ali em cima.</p></div>`; sift();
  };
  const sift = () => { const f = book.find.trim().toLowerCase(); document.querySelectorAll("#book [data-name]").forEach(x => { x.hidden = !!f && !x.dataset.name.includes(f); }); };
  $("#bookfind").oninput = e => { book.find = e.target.value; sift(); };
  $("#bookadd").onchange = e => { book.extra = +e.target.value || null; book.find = ""; $("#bookfind").value = ""; draw(); $(`[data-jot="${book.extra}"]`)?.focus(); };
  draw();
}

// ---------- a previsão acerta? ----------
function trustBox(t) {
  if (!t) return "";
  if (!t.n) return `<section class="panel" id="trust"><h2>A previsão acerta?</h2><p class="dim">A partir de agora, a chance que o app dá em cada draft fica guardada e é comparada com o resultado. ${t.waiting ? "A primeira está esperando a partida chegar ao histórico." : "A conta começa na sua próxima ranqueada com o app aberto."}</p></section>`;
  const p0 = v => `${nf(v * 100)}%`, bar = (v, c) => `<span class="tbar ${c}"><i style="width:${(v * 100).toFixed(1)}%"></i><b class="num">${p0(v)}</b></span>`;
  return `<section class="panel" id="trust"><h2>A previsão acerta?</h2><p>${esc(t.say)}</p>
    <table class="trust"><thead><tr><th>Chance que o draft dava<th>Jogos<th>O app dizia<th>Você venceu</tr></thead><tbody>${t.bands.map(b => `<tr><td>${b.name}<small>${b.lo ? b.hi < 1 ? `de ${p0(b.lo)} a ${p0(b.hi)}` : `mais de ${p0(b.lo)}` : `menos de ${p0(b.hi)}`}</small><td class="num">${b.n}<td>${b.n ? bar(b.said, "said") : '<span class="dim">sem jogo</span>'}<td>${b.n ? bar(b.won, "won") : ""}</tr>`).join("")}</tbody></table>
    <p class="help">${t.sided[0] ? `Quando apontou um lado, o app acertou ${t.sided[1]} de ${t.sided[0]}. ` : ""}Com ${games(t.n)}, só a sorte já muda a conta em até ${nf(t.luck, 1)} ${t.luck === 1 ? "vitória" : "vitórias"} para cada lado. A chance olha só os campeões: quem joga com eles pesa mais que o draft.</p></section>`;
}
