"use strict";
// Telas de draft, conjunto, tabela, ARAM e coach. As peças comuns (api, champ, icon, seg...) vivem no app.js.
const pp = v => `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf(Math.abs(v), 1)}`;
const list3 = l => l.length > 1 ? l.slice(0, -1).join(", ") + " e " + l.at(-1) : l[0] || "";
const num = (v, s) => v == null ? "" : nf(v, s.d) + (s.pct ? "%" : "");

// ---------- escolher um campeão ----------
const fold = s => s.normalize("NFD").replace(/[\u0300-\u036f'’. ]/g, "").toLowerCase();       // para achar pelo nome sem acento nem apóstrofo
function askChamp(title, opts = {}) {
  const box = $("#picker"), all = Object.entries(D.champs).map(([id, c]) => ({ id: +id, name: c.name })).sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
  box.innerHTML = `<form method="dialog"><div class="headline"><h2>${esc(title)}</h2><button class="btn" value="">Fechar</button></div>
    <input type="search" placeholder="Nome do campeão" aria-label="Nome do campeão" autocomplete="off" spellcheck="false">
    <div class="faces"></div>${opts.clear ? `<button class="btn" value="0">Deixar vazio</button>` : ""}</form>`;
  const inp = $("input", box), grid = $(".faces", box), off = new Set(opts.off || []);
  const show = () => {
    const q = fold(inp.value), hit = all.filter(c => fold(c.name).includes(q));
    grid.innerHTML = hit.map(c => `<button value="${c.id}" ${off.has(c.id) ? "disabled" : ""} title="${esc(c.name)}">${champ(c.id, 46)}<span>${esc(c.name)}</span></button>`).join("") || '<p class="dim">Ninguém com esse nome.</p>';
  };
  inp.oninput = show; show();
  inp.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("button:not(:disabled)", grid)?.click(); } };
  box.returnValue = ""; box.showModal(); inp.focus();
  return new Promise(ok => box.onclose = () => ok(box.returnValue === "" ? null : +box.returnValue));
}

// ---------- pedaços que aparecem em mais de uma tela ----------
function chanceBox(c, title = "Chance de vocês") {
  if (!c) return "";
  const p = c.p * 100, say = Math.abs(p - 50) < 1.5 ? "Está equilibrado. A partida se decide jogando." : p > 50 ? "O draft favorece vocês." : "O draft favorece eles.";
  return `<section class="panel chance"><h2>${title}</h2><p class="huge num ${p > 50.5 ? "up" : p < 49.5 ? "down" : ""}">${nf(p)}%</p>
    <div class="tug" role="img" aria-label="${nf(p)}% para vocês"><i style="width:${p}%"></i></div>
    <p>${say}</p><p class="help">Margem de ${c.margin} ${c.margin === 1 ? "ponto" : "pontos"} para cada lado. ${c.known < 5 ? `Só ${c.known} ${c.known === 1 ? "rota entrou" : "rotas entraram"} na conta até agora.` : ""}</p></section>`;
}
// o que já está escrito embaixo do tipo de dano não se repete aqui
const notesBox = (all, l = (all || []).filter(n => n.about !== "dano")) => l.length ? `<section class="panel"><h2>Leitura dos times</h2><ul class="plain">${l.map(n => `<li>${esc(n.text)}</li>`).join("")}</ul></section>` : "";
const bansBox = (l, title = "Banimentos que mais ajudam você", extra = "") => l?.length ? `<section class="panel"><h2>${title}</h2><ul class="mini">${l.map(b => `<li>${champ(b.champ, 40)}<span><b>${esc(cname(b.champ))}</b><small>${esc(b.why)}.</small></span><span class="dim">${ROLE[b.role]}</span></li>`).join("")}</ul>${extra}</section>` : "";
function curveBox(c) {
  if (!c) return "";
  const W = Math.max(270, Math.min(520, main.clientWidth - 72)), H = 170, L = -8, R = W + 8, all = c.rows.flatMap(r => [r.ours, r.theirs]), lo = Math.min(...all) - .004, hi = Math.max(...all) + .004;
  const x = i => L + 40 + i * (R - L - 80) / (c.rows.length - 1), y = v => 14 + (hi - v) / (hi - lo) * 112;
  const line = k => c.rows.map((r, i) => `${x(i).toFixed(1)},${y(r[k]).toFixed(1)}`).join(" ");
  const dots = (k, col) => c.rows.map((r, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(r[k]).toFixed(1)}" r="4.5" fill="var(--${col})" stroke="var(--panel)" stroke-width="2"><title>${esc(r.label)}: ${pct(r[k])}</title></circle>`).join("");
  return `<section class="panel"><h2>Quem fica forte quando</h2><p style="margin:-4px 0 8px">${esc(c.text)}</p>
    <svg class="curve" viewBox="0 0 ${W} ${H}" role="img" aria-label="Vitória média por duração de partida. ${c.rows.map(r => `${r.label}: vocês ${pct(r.ours)}, eles ${pct(r.theirs)}`).join("; ")}">
      ${c.rows.map((r, i) => `<line x1="${x(i)}" x2="${x(i)}" y1="10" y2="132" stroke="var(--line)"/><text x="${x(i)}" y="156" text-anchor="middle">${esc(r.label)}</text>`).join("")}
      <polyline points="${line("theirs")}" fill="none" stroke="var(--down)" stroke-width="2"/><polyline points="${line("ours")}" fill="none" stroke="var(--up)" stroke-width="2"/>${dots("theirs", "down")}${dots("ours", "up")}</svg>
    <p class="help"><span class="swatch up">Vocês</span><span class="swatch down">Eles</span> Vitória média dos campeões conforme os minutos de partida, no OP.GG.</p></section>`;
}
function planBox(p, brief) {
  if (!p?.lane) return "";
  const l = p.lane, foe = esc(cname(p.foe)), who = id => id === 0 ? "ninguém" : id === p.champ ? "sua" : `de ${esc(cname(id))}`;
  return `<section class="panel"><h2>Sua rota contra ${foe}</h2><dl class="facts2 num"><div><dt>Vitórias no confronto</dt><dd class="${l.p > .505 ? "up" : l.p < .495 ? "down" : ""}">${pct(l.p)}</dd></div>
      ${l.edge != null ? `<div><dt>Vantagem na rota</dt><dd>${who(l.edge)}</dd></div>` : ""}${l.solo != null ? `<div><dt>Vantagem no mano a mano</dt><dd>${who(l.solo)}</dd></div>` : ""}${l.stance && !brief ? `<div><dt>Estilo que mais funciona</dt><dd>${esc(l.stance)}</dd></div>` : ""}</dl>
    ${l.tip ? `<p lang="en" style="margin-top:12px">${esc(l.tip)}</p><p class="help">Dica do OP.GG para quem joga contra ${foe}, disponível só em inglês.</p>` : ""}</section>`;
}
const fedText = l => `Se ${l.map(cname).join(" ou ")} ${l.length > 1 ? "ficarem fortes" : "ficar forte"}`;
// as respostas prontas: para cada inimigo que pode disparar, o item que mais ganha valor
const spareBox = l => !l?.length ? "" : `<section class="panel"><h2>Respostas prontas</h2><ul class="spare">${l.map(x => `<li><span class="who">${x.champs.map(c => champ(c, 34)).join("")}</span><span><b>${esc(fedText(x.champs))}</b><small>${esc(D.items[x.item]?.name || "")}: ${esc(x.why)}.${x.plan ? ` É o ${x.plan}º da sua build, então adiante.` : " Entra no lugar do último da build."}</small></span>${icon(x.item, 40)}</li>`).join("")}</ul>
    <p class="help">Saem só da composição dos times e ficam prontas antes do jogo. Na partida, estão no painel Sua build, com Tab.</p></section>`;
const PROBLEM = { cura: "Reduz cura", escudo: "Quebra escudos", fisico: "Segura dano físico", magico: "Segura dano mágico" };
function answersBox(answers, needs) {
  const keys = Object.keys(answers || {}).filter(k => !needs || needs[k]);
  if (!keys.length) return "";
  return `<section class="panel"><h2>${needs ? "Itens que esta partida pede" : "Itens conforme a partida"}</h2><ul class="answers">${keys.map(k => `<li><span><b>${PROBLEM[k]}</b>${needs ? `<small>${esc(needs[k])}</small>` : ""}</span><span class="items">${answers[k].map(i => item(i)).join("")}</span></li>`).join("")}</ul>
    <p class="help">São itens que este campeão já costuma fazer. Quem escolhe é você.</p></section>`;
}

// ---------- simulador ----------
const sim = { role: null, ours: {}, theirs: {}, bans: [], anyone: false };
async function viewSim() {
  sim.role ||= S.role;
  main.innerHTML = `<h1>Simulador de draft</h1><p class="dim">Monte qualquer partida, completa ou pela metade. A conta é a mesma da sua seleção de verdade.</p>
    <div class="bar"><div class="field"><span>Minha rota</span>${seg("simrole", ROLES_UI, sim.role)}</div>${eloPick()}
      <div class="row"><button class="btn" data-do="now">Copiar da seleção aberta</button><button class="btn" data-do="dice">Sortear</button><button class="btn" data-do="wipe">Limpar</button></div></div>
    <div id="table"></div><div id="res"></div>`;
  main.onclick = async e => {
    const r = e.target.closest('[data-seg="simrole"] button'), slot = e.target.closest("[data-slot]"), act = e.target.closest("[data-do]")?.dataset.do, use = e.target.closest("[data-use]"), un = e.target.closest("[data-unban]");
    if (r) { sim.role = r.dataset.v; r.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === r)); return runSim(); }
    if (slot) {
      const [side, role] = slot.dataset.slot.split("."), id = await askChamp(`${ROLE[role]} ${side === "ours" ? "do seu time" : "deles"}`, { clear: !!sim[side][role], off: taken() });
      if (id === null) return;
      if (id) sim[side][role] = id; else delete sim[side][role];
      return runSim();
    }
    if (use) { sim.ours[sim.role] = +use.dataset.use; return runSim(); }
    if (un) { sim.bans = sim.bans.filter(b => b !== +un.dataset.unban); return runSim(); }
    if (act === "ban") { const id = await askChamp("Quem foi banido?", { off: taken() }); if (id) { sim.bans.push(id); runSim(); } }
    if (act === "wipe") { sim.ours = {}; sim.theirs = {}; sim.bans = []; runSim(); }
    if (act === "anyone") { sim.anyone = !sim.anyone; runSim(); }
    if (act === "dice") {
      const used = new Set();
      try {
        await Promise.all(Object.keys(ROLE).map(async r => {
          const t = (await api("/api/table?role=" + r)).list.filter(c => c.pick >= .01);
          for (const side of ["ours", "theirs"]) { let c; do c = t[Math.floor(Math.random() * t.length)]; while (used.has(c.champ) && used.size < t.length); used.add(c.champ); sim[side][r] = c.champ; }
        }));
        sim.bans = []; delete sim.ours[sim.role]; runSim();
      } catch (x) { toast(x.message); }
    }
    if (act === "now") {
      const { draft: d } = await api("/api/now");
      if (!d || d.aram || d.other) return toast("Não há uma seleção com rotas aberta agora.");
      sim.role = d.role; sim.ours = { ...d.mates }; if (d.locked) sim.ours[d.role] = d.locked;
      sim.theirs = Object.fromEntries(Object.entries(d.lanes || {}).map(([c, r]) => [r, +c])); sim.bans = d.bans; viewSim();
    }
    if (act === "weights") {
      const f = new FormData($("#weights"));
      try { await api("/api/settings", { weights: { estilo: +f.get("estilo"), forca: +f.get("forca"), mao: +f.get("mao") }, min_pick: f.get("min_pick") }); S = await api("/api/state"); toast("Pesos salvos. Valem aqui e na seleção de verdade."); runSim(); } catch (x) { toast(x.message); }
    }
  };
  runSim();
}
const taken = () => [...Object.values(sim.ours), ...Object.values(sim.theirs), ...sim.bans];
let simTurn = 0;
async function runSim() {
  const turn = ++simTurn, slot = (side, r) => { const id = sim[side][r], me = side === "ours" && r === sim.role; return `<button class="slot ${me ? "me" : ""} ${id ? "" : "none"}" data-slot="${side}.${r}">${id ? champ(id, 44) : '<span class="pic" style="--s:44px">+</span>'}<span><b>${id ? esc(cname(id)) : me ? "Sua escolha" : "Escolher"}</b><small>${ROLE[r]}${me ? ", você" : ""}</small></span></button>`; };
  $("#table").innerHTML = `<div class="board"><div><h2 class="up">Seu time</h2>${Object.keys(ROLE).map(r => slot("ours", r)).join("")}</div><div id="mid"></div><div><h2 class="down">Eles</h2>${Object.keys(ROLE).map(r => slot("theirs", r)).join("")}</div></div>
    <div class="row bansrow"><span class="dim">Banidos</span>${sim.bans.map(b => `<button class="chip" data-unban="${b}" title="Tirar ${esc(cname(b))} dos banidos">${champ(b, 30)}</button>`).join("")}<button class="btn" data-do="ban">Adicionar</button></div>`;
  const w = S.config.weights, res = $("#res"), old = res.innerHTML;
  if (!old) res.innerHTML = `<p class="dim">Fazendo a conta.</p>`;
  $("#mid").innerHTML = `<section class="panel chance"><h2>Chance de vocês</h2><p class="dim">Fazendo a conta. Na primeira vez, o OP.GG demora alguns segundos.</p></section>`;
  const ask = fast => api("/api/sim", { ...sim, fast });
  const cards = l => l.map(c => pickCard(dict(c, { on: sim.ours[sim.role] === c.champ }), sim.ours[sim.role] === c.champ ? '<span class="tag">no draft</span>' : `<button class="btn" data-use="${c.champ}">Usar</button>`, 46)).join("") || '<li class="dim">Ninguém livre com esse filtro.</li>';
  let r;
  try { r = await ask(true); } catch (e) { if (turn === simTurn) { $("#mid").innerHTML = `<section class="panel chance"><p>${esc(e.message)}</p></section>`; } return; }
  if (turn !== simTurn || !$("#mid")) return;
  $("#mid").innerHTML = (r.chance ? chanceBox(r.chance) : `<section class="panel chance"><h2>Chance de vocês</h2><p class="dim">Coloque pelo menos um campeão de cada lado para a conta fazer sentido.</p></section>`) + mixBox(r.teams?.ours, r.teams?.theirs, { small: true });
  const open = $("#tune")?.open;
  res.innerHTML = `<div class="cols"><section><div class="headline"><h2>Melhores picks para jogar ${AT[sim.role]}</h2><button class="btn" data-do="anyone">${sim.anyone ? "Ver só os meus campeões" : "Ver qualquer campeão"}</button></div>
      ${r.from_pool || sim.anyone ? "" : `<p class="dim" style="margin-bottom:10px">Nenhum campeão que você joga nessa rota está livre. Estes são os mais fortes dela.</p>`}
      <ol class="picks">${cards(r.picks)}</ol>
      <details id="tune" class="panel" ${open ? "open" : ""}><summary>Ajustar os pesos da nota</summary><form id="weights" onsubmit="return false">${[["estilo", "Combina com meu estilo"], ["forca", "Força contra este draft"], ["mao", "Minha experiência com ele"]].map(([k, t]) => `<label class="field"><span>${t}</span><input type="range" name="${k}" min="0" max="100" step="5" value="${w[k]}"></label>`).join("")}
        <label class="field"><span>Esconder campeões com taxa de escolha menor que, em %</span><input name="min_pick" inputmode="decimal" value="${String(S.config.min_pick).replace(".", ",")}"></label>
        <button class="btn main" data-do="weights" type="button">Salvar pesos</button></form></details></section>
      <div class="stack">${edgeBox(r.chance)}${pairsBox(r.teams)}${curveBox(r.curve)}${notesBox(r.notes)}${bansBox(r.bans)}</div></div>`;
  if (r.whole) return;
  try { r = await ask(false); } catch { return; }            // a lista completa pergunta mais coisas ao OP.GG: quando chega, só ela troca
  if (turn === simTurn && $("#res ol.picks")) $("#res ol.picks").innerHTML = cards(r.picks);
}
const withHim = c => c.chance ? `<span class="num ${c.chance > .505 ? "up" : c.chance < .495 ? "down" : ""}" title="Chance da partida inteira com ele">${nf(c.chance * 100)}% com ele</span>` : "";
const upper = s => s ? s[0].toUpperCase() + s.slice(1) : "";
const dict = (a, b) => ({ ...a, ...b });

// ---------- melhores picks, mesmo de quem não joga com eles ----------
const best = { role: null, foe: 0, theirs: [], ours: [], anyone: true, tip: null };
async function viewBest() {
  best.role ||= S.role;
  $("#out").innerHTML = `<div class="bar"><div class="field"><span>Rota</span>${seg("bestrole", ROLES_UI, best.role)}</div><div class="field"><span>Quem entra na lista</span>${seg("bestwho", { todos: "Qualquer campeão", meus: "Meus campeões" }, best.anyone ? "todos" : "meus")}</div>${eloPick()}</div>
    <div id="besttable"></div><div id="best"></div>`;
  main.onclick = async e => {
    const b = e.target.closest("[data-seg] button"), k = b?.closest("[data-seg]").dataset.seg, slot = e.target.closest("[data-best]"), go = e.target.closest("[data-open]");
    if (b) {
      if (k === "bestrole") best.role = b.dataset.v; else best.anyone = b.dataset.v === "todos";
      b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
      return runBest();
    }
    if (slot) {
      const [side, n] = slot.dataset.best.split("."), now = side === "foe" ? best.foe : best[side][n], off = [best.foe, ...best.theirs, ...best.ours].filter(Boolean);
      const id = await askChamp({ foe: "Quem é o seu rival de rota?", theirs: "Quem mais está no time deles?", ours: "Quem está no seu time?" }[side], { clear: !!now, off });
      if (id === null) return;
      if (side === "foe") best.foe = id; else if (id) best[side][n] = id; else best[side].splice(n, 1);
      best.theirs = best.theirs.filter(Boolean); best.ours = best.ours.filter(Boolean);
      return runBest();
    }
    if (e.target.closest("[data-advise]")) return adviseBest();
    if (e.target.closest("[data-wipe]")) { best.foe = 0; best.theirs = []; best.ours = []; return runBest(); }
    if (go) seekGo(+go.dataset.open, best.role, best.foe ? String(best.foe) : "", [best.foe, ...best.theirs].filter(Boolean));
  };
  runBest();
}
let bestTurn = 0;
const tipBox = () => best.tip ? adviceBox(best.tip, id => `<button class="btn" data-open="${id}">Ver builds</button>`) : S.config.ai ? '<p style="margin-bottom:16px"><button class="btn" data-advise>Pedir a opinião da IA</button></p>' : "";
async function adviseBest() {
  const turn = bestTurn, draw = () => { if (turn === bestTurn && $("#tip")) $("#tip").innerHTML = tipBox(); };
  best.tip = { ...best.tip, busy: true, error: null }; draw();
  try { best.tip = await api("/api/advise", { role: best.role, foe: best.foe, theirs: best.theirs, ours: best.ours }); } catch (e) { best.tip = { error: e.message }; }
  draw();
}
async function runBest() {
  const turn = ++bestTurn, chip = (side, n, id, hint) => `<button class="chip" data-best="${side}.${n}" title="${id ? `Trocar ${esc(cname(id))}` : hint}">${id ? champ(id, 40) : '<span class="pic" style="--s:40px">+</span>'}</button>`;
  const row = (side, hint) => Array.from({ length: 4 }, (_, i) => chip(side, i, best[side][i], hint)).join("");
  $("#besttable").innerHTML = `<div class="bar bestbar"><div><p class="dim">Rival da rota</p><div class="row">${chip("foe", 0, best.foe, "Escolher o rival")}</div></div><div><p class="dim">Resto do time deles</p><div class="row">${row("theirs", "Adicionar um inimigo")}</div></div>
    <div><p class="dim">Seu time</p><div class="row">${row("ours", "Adicionar um aliado")}</div></div>${best.foe || best.theirs.length || best.ours.length ? '<button class="btn" data-wipe>Limpar</button>' : ""}</div>`;
  const out = $("#best"), ask = fast => api("/api/picks", { role: best.role, foe: best.foe, theirs: best.theirs, ours: best.ours, anyone: best.anyone, limit: 12, fast });
  best.tip = null;
  if (!out.innerHTML) out.innerHTML = `<p class="dim">Fazendo a conta.</p>`;
  for (const fast of [true, false]) {                       // a rápida aparece na hora, e a inteira entra por cima quando chega
    let r;
    try { r = await ask(fast); } catch (e) { if (turn === bestTurn && $("#best") && fast) out.innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; return; }
    if (turn !== bestTurn || !$("#best")) return;
    drawBest(r);
    if (r.whole) return;
  }
}
function drawBest(r) {
  const some = best.foe || best.theirs.length;
  $("#best").innerHTML = `<div id="tip">${tipBox()}</div><p class="dim" style="margin-bottom:12px">${best.anyone ? "A força de cada campeão na rota, sem contar a sua experiência com ele." : r.from_pool ? "Entre os campeões que você joga nessa rota, contando a sua experiência nela e o seu estilo." : "Nenhum campeão que você joga nessa rota está livre, então a lista é geral."} ${some ? "Cada um foi comparado com cada inimigo: azul ajuda, vermelho atrapalha. Passe o mouse para ver o motivo." : "Adicione inimigos e aliados para a lista mudar conforme a partida."}${r.whole ? "" : " Ainda estou conferindo quem pode cair contra você."}</p>
    <ol class="picks wide">${r.list.map(c => pickCard(c, `<button class="btn" data-open="${c.champ}">Ver builds</button>`, 46)).join("") || '<li class="dim">Ninguém livre com esse filtro.</li>'}</ol>
    <p class="help" style="margin-top:12px">${S.elo_on ? `Vitória na rota: OP.GG, ${bandOf(S.elo_on)[2]}. Confronto direto ele só divulga de Esmeralda para cima, então entra ajustado pela força dos dois no elo escolhido.` : "Vitória na rota e contra o rival: OP.GG, de Esmeralda para cima."} Contra os outros inimigos ninguém publica essa estatística, então valem regras do app sobre o que cada campeão faz, e elas pesam menos.</p>`;
}

// ---------- tier list ----------
const tl = { role: "", data: null };
async function viewTiers() {
  $("#out").innerHTML = `<div class="bar"><div class="field"><span>Rota</span>${seg("tierrole", { "": "Todas", ...ROLES_UI }, tl.role)}</div>${eloPick()}</div><div id="tiers"><p class="dim">Consultando o OP.GG.</p></div>`;
  main.onclick = async e => {
    const b = e.target.closest('[data-seg="tierrole"] button'), go = e.target.closest("[data-go]"), up = e.target.closest("[data-fresh]");
    if (b) { tl.role = b.dataset.v; b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); return drawTiers(); }
    if (go) { const [r, c] = go.dataset.go.split("."); seekGo(+c, r); }
    if (up) { up.disabled = true; try { const r = await api("/api/meta", {}); toast(r.started ? "Buscando os números de agora no OP.GG. A lista se atualiza sozinha." : "Isso já está rodando."); refresh(); } catch (x) { toast(x.message); } }
  };
  try { tl.data = await api("/api/tiers"); drawTiers(); } catch (e) { $("#tiers").innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; }
}
const arrow = m => m > 0 ? `<span class="up" title="Subiu ${m} desde o patch passado">▲ ${m}</span>` : m < 0 ? `<span class="down" title="Caiu ${-m} desde o patch passado">▼ ${-m}</span>` : "";
function drawTiers() {
  const d = tl.data, by = (l, g) => l.filter(c => c.grade === g), roles = tl.role ? [tl.role] : Object.keys(ROLE), mine = c => c.mine || c.mastery >= 10000;
  if (!d || !$("#tiers")) return;
  const face = (r, c) => `<button class="tc" data-go="${r}.${c.champ}" title="${esc(cname(c.champ))}: ${pct(c.wr)} de vitória, ${pct(c.pick)} de escolha, ${pct(c.ban)} de banimento">${champ(c.champ, 40)}<b>${esc(cname(c.champ))}</b><small class="num">${pct(c.wr)}</small>${mine(c) ? '<i title="Você joga com ele"></i>' : ""}</button>`;
  const cut = g => g === "D" || g === "C";
  const all = () => `<div class="tiergrid"><span></span>${roles.map(r => `<h3 class="row">${ROLES_UI[r]}</h3>`).join("")}${d.grades.filter(g => !cut(g) && roles.some(r => by(d.roles[r], g).length)).map(g => `<span class="tier xl ${g[0]}">${g}</span>${roles.map(r => `<div class="tcs">${by(d.roles[r], g).map(c => face(r, c)).join("") || '<span class="dim">ninguém</span>'}</div>`).join("")}`).join("")}</div>
    <p class="help" style="margin-top:12px">Quem está em C ou D aparece ao escolher uma rota.</p>`;
  const one = r => `<div class="tierlist">${d.grades.filter(g => by(d.roles[r], g).length).map(g => `<section class="panel"><span class="tier xl ${g[0]}">${g}</span><ul>${by(d.roles[r], g).map(c => `<li><button data-go="${r}.${c.champ}">${champ(c.champ, 38)}<span><b>${esc(cname(c.champ))}</b><small>${c.rank}º da rota ${arrow(c.move)}${mine(c) ? ' <em>você joga</em>' : ""}</small></span><span class="num"><b>${pct(c.wr)}</b><small>vitória</small></span><span class="num opt"><b>${pct(c.pick)}</b><small>escolha</small></span><span class="num opt"><b>${pct(c.ban)}</b><small>banimento</small></span></button></li>`).join("")}</ul></section>`).join("")}</div>`;
  const moves = roles.flatMap(r => d.roles[r].map(c => ({ ...c, r }))).filter(c => c.pick >= .005), side = (l, t) => l.length ? `<section class="panel"><h2>${t}</h2><ul class="mini">${l.map(c => `<li>${champ(c.champ, 40)}<span><b>${esc(cname(c.champ))}</b><small>${ROLE[c.r]}, agora em ${c.rank}º</small></span><span class="num">${arrow(c.move)}</span></li>`).join("")}</ul></section>` : "";
  const top = [...moves].sort((a, b) => b.move - a.move).filter(c => c.move > 0).slice(0, 5), low = [...moves].sort((a, b) => a.move - b.move).filter(c => c.move < 0).slice(0, 5);
  $("#tiers").innerHTML = `<div class="headline"><p class="dim">Patch ${esc(patchName(d.version))}, ${bandOf(d.elo)[2]}.${d.at ? ` Atualizada ${ago(d.at * 1000)}.` : ""} O app busca de novo a cada ${S.config.meta_hours} horas.</p><button class="btn" data-fresh ${S.demo ? "disabled" : ""}>Atualizar agora</button></div>
    ${tl.role ? one(tl.role) : all()}
    <div class="two" style="margin-top:16px">${side(top, "Subiram neste patch")}${side(low, "Caíram neste patch")}</div>
    <p class="help" style="margin-top:12px">A nota é a do <a href="https://op.gg" target="_blank" rel="noopener">OP.GG</a>, que junta vitória, escolha e banimento. O ponto dourado marca os campeões que você joga. Quem só vai para a rota de vez em quando fica de fora daqui e aparece na Tabela.</p>`;
}

// ---------- meu conjunto ----------
const pool = { role: null, size: 3, keep: [], avoid: [] };
async function viewPool() {
  pool.role ||= S.role;
  $("#out").innerHTML = `<div class="bar"><div class="field"><span>Rota</span>${seg("poolrole", ROLES_UI, pool.role)}</div><div class="field"><span>Quantos campeões</span>${seg("poolsize", { 1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6" }, String(pool.size))}</div>${eloPick()}</div><div id="pool"></div>`;
  main.onclick = async e => {
    const b = e.target.closest("[data-seg] button"), k = b?.closest("[data-seg]").dataset.seg, pin = e.target.closest("[data-pin]"), no = e.target.closest("[data-no]"), act = e.target.closest("[data-do]")?.dataset.do, drop = e.target.closest("[data-drop]");
    if (k === "poolrole" || k === "poolsize") { pool[k.slice(4)] = k === "poolsize" ? +b.dataset.v : b.dataset.v; if (k === "poolrole") { pool.keep = []; pool.avoid = []; } b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); return runPool(); }
    if (pin) { const id = +pin.dataset.pin; pool.keep = pool.keep.includes(id) ? pool.keep.filter(x => x !== id) : [...pool.keep, id]; return runPool(); }
    if (no) { pool.avoid.push(+no.dataset.no); pool.keep = pool.keep.filter(x => x !== +no.dataset.no); return runPool(); }
    const save = async l => { try { await api("/api/settings", { pool: { ...S.config.pool, [pool.role]: l } }); S = await api("/api/state"); runPool(); toast(l.length ? "Conjunto salvo. O draft e os banimentos passam a usá-lo." : "Conjunto apagado. Volta a valer o que você joga."); } catch (x) { toast(x.message); } };
    if (act === "save") save(pool.last);
    if (drop) save((S.config.pool[pool.role] || []).filter(x => x !== +drop.dataset.drop));
    if (act === "add") { const id = await askChamp("Quem entra no conjunto?", { off: S.config.pool[pool.role] }); if (id) save([...(S.config.pool[pool.role] || []), id]); }
    if (act === "back") { pool.avoid = []; runPool(); }
  };
  runPool();
}
let poolTurn = 0;
async function runPool() {
  const turn = ++poolTurn, out = $("#pool");
  out.innerHTML = `<p class="dim">Cruzando os seus candidatos com a rota inteira. Na primeira vez, leva uns 15 segundos.</p>`;
  let r; try { r = await api(`/api/pool?role=${pool.role}&size=${pool.size}&keep=${pool.keep}&avoid=${pool.avoid}`); } catch (e) { if (turn === poolTurn) out.innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; return; }
  if (turn !== poolTurn || !$("#pool")) return;
  pool.last = r.list.map(c => c.champ);
  const saved = r.saved;
  out.innerHTML = `<div class="cols"><section><div class="headline"><h2>O conjunto que melhor cobre a rota</h2><button class="btn main" data-do="save">Salvar como meu conjunto</button></div>
      <p class="dim" style="margin-bottom:12px">Contra ${nf(r.cover * 100)}% dos rivais que aparecem na rota, pelo menos um deles empata ou leva vantagem. ${r.today ? `Com o que você joga hoje (${esc(list3(r.today.list.slice(0, 4).map(cname)))}), são ${nf(r.today.cover * 100)}%.` : ""}</p>
      <ol class="picks">${r.list.map(c => `<li class="pick now">${champ(c.champ, 54)}<span><b>${esc(cname(c.champ))}</b><span class="why">${c.blind ? "Bom para escolher antes do rival: é o mais estável de todos." : ""} ${c.answers.length ? `Rende mais que os outros contra ${esc(list3(c.answers.map(cname)))}.` : c.blind ? "" : "Entra quando os outros estão banidos ou ocupados."} ${c.own[0] ? `Você venceu ${c.own[1]} de ${c.own[0]}.` : c.mastery ? `${nf(c.mastery)} pontos de maestria.` : "Você ainda não joga com ele."}</span></span>
        <span class="score num" title="Vitória média esperada contra a rota, já contando a sua experiência">${nf(c.avg * 100)}%<small>esperado</small></span><span class="act"><button class="btn" data-pin="${c.champ}" aria-pressed="${pool.keep.includes(c.champ)}">${pool.keep.includes(c.champ) ? "Fixado" : "Fixar"}</button><button class="btn" data-no="${c.champ}">Trocar</button></span></li>`).join("")}</ol>
      ${pool.avoid.length ? `<p class="dim" style="margin-top:10px">Fora da conta: ${esc(list3(pool.avoid.map(cname)))}. <button class="btn" data-do="back">Trazer de volta</button></p>` : ""}</section>
    <div class="stack"><section class="panel"><h2>Meu conjunto salvo</h2>${saved.length ? `<div class="row">${saved.map(c => `<button class="chip" data-drop="${c}" title="Tirar ${esc(cname(c))}">${champ(c, 44)}</button>`).join("")}</div><p class="help">Clique em um para tirar.</p>` : `<p class="dim">Ainda não há nenhum. Sem ele, o draft usa os campeões que você já joga.</p>`}<button class="btn" data-do="add" style="margin-top:12px">Adicionar manualmente</button></section>
      ${r.holes.length ? `<section class="panel"><h2>Pontos fracos do conjunto</h2><ul class="mini">${r.holes.map(h => `<li>${champ(h.champ, 40)}<span><b>${esc(cname(h.champ))}</b><small>O melhor do conjunto vence ${pct(h.p)} contra ele</small></span><span class="dim num">${pct(h.pick)} de escolha</span></li>`).join("")}</ul><p class="help">Bons candidatos a banimento.</p></section>` : ""}</div></div>`;
}

// ---------- tabela ----------
const tab = { role: null, by: "rank", up: true };
async function viewTable() {
  tab.role ||= S.role;
  $("#out").innerHTML = `<div class="bar"><div class="field"><span>Rota</span>${seg("tabrole", ROLES_UI, tab.role)}</div>${eloPick()}</div><div id="tab"><p class="dim">Consultando o OP.GG.</p></div>`;
  let l = [];
  const COL = { rank: "Posição", champ: "Campeão", wr: "Vitória", pick: "Escolha", ban: "Banimento", move: "Desde o último patch", own: "Suas partidas" };
  const val = { rank: c => c.rank, champ: c => cname(c.champ), wr: c => -c.wr, pick: c => -c.pick, ban: c => -c.ban, move: c => c.rank - (c.prev || c.rank), own: c => -c.own[0] };
  const draw = () => {
    l.sort((a, b) => { const x = val[tab.by](a), y = val[tab.by](b); return (typeof x === "string" ? x.localeCompare(y, "pt-BR") : x - y) * (tab.up ? 1 : -1) || a.rank - b.rank; });
    $("#tab").innerHTML = `<div class="scroll panel"><table class="sort"><thead><tr>${Object.entries(COL).map(([k, t]) => `<th aria-sort="${tab.by === k ? (tab.up ? "ascending" : "descending") : "none"}"><button data-by="${k}">${t}</button>`).join("")}</tr></thead><tbody>${l.map(c => { const m = (c.prev || c.rank) - c.rank; return `<tr data-go="${c.champ}"><td>${c.rank}º<td><span class="item">${champ(c.champ, 32)}<b>${esc(cname(c.champ))}</b></span><td>${pct(c.wr)}<td>${pct(c.pick)}<td>${pct(c.ban)}<td class="${m > 0 ? "up" : m < 0 ? "down" : "dim"}">${m > 0 ? "subiu " + m : m < 0 ? "caiu " + -m : "igual"}<td>${c.own[0] ? `${c.own[1]} de ${c.own[0]}` : c.mastery >= 1000 ? `<span class="dim">${nf(c.mastery / 1000)} mil de maestria</span>` : ""}</tr>`; }).join("")}</tbody></table></div>`;
  };
  const load = async () => { try { l = (await api("/api/table?role=" + tab.role)).list; draw(); } catch (e) { $("#tab").innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; } };
  main.onclick = e => {
    const b = e.target.closest('[data-seg="tabrole"] button'), by = e.target.closest("[data-by]")?.dataset.by, go = e.target.closest("[data-go]");
    if (b) { tab.role = b.dataset.v; b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); return load(); }
    if (by) { tab.up = tab.by === by ? !tab.up : true; tab.by = by; return draw(); }
    if (go) seekGo(+go.dataset.go, tab.role);
  };
  load();
}

// ---------- ARAM ----------
let aramChamp = null;
async function viewAram() {
  $("#out").innerHTML = `<div class="bar"><button class="btn main" id="who2">${aramChamp ? "Trocar de campeão" : "Escolher campeão"}</button></div><div id="aram"></div>`;
  const pickOne = async () => { const id = await askChamp("ARAM com qual campeão?"); if (id) { aramChamp = id; viewAram(); } };
  main.onclick = e => { const s = e.target.closest("[data-send]"); if (s) sendBuild(s, +s.dataset.send, "ARAM"); };
  $("#who2").onclick = pickOne;
  if (!aramChamp) { $("#aram").innerHTML = `<div class="empty"><h2>Uma build por jeito de jogar</h2><p>Escolha um campeão e o Nome Banido mostra a build mais popular dele no ARAM e outras que mudam de verdade o jeito de jogar. Na seleção de ARAM, isso aparece sozinho em Ao vivo.</p></div>`; return; }
  $("#aram").innerHTML = `<p class="dim">Consultando o OP.GG.</p>`;
  try { $("#aram").innerHTML = aramSheet(await api("/api/aram?champ=" + aramChamp), true); } catch (e) { $("#aram").innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; }
}
function aramSheet(b, button) {
  if (!b.builds.length) return `<div class="empty"><p>O OP.GG não tem build de ARAM de ${esc(cname(b.champ))}.</p></div>`;
  const page = b.pages[0];
  return `<div class="cols"><section class="build"><div class="top">${champ(b.champ, 56)}<div><h2 style="font-size:23px">${esc(cname(b.champ))}</h2><p class="dim">${b.wr ? `${pct(b.wr)} no ARAM, em ${games(b.n)}` : "ARAM"}</p></div>${button ? `<button class="btn main" data-send="${b.champ}">Enviar para o jogo</button>` : ""}</div>
      ${b.hard ? `<p class="down">Ele sofre neste modo. Se houver opção melhor no banco, considere a troca.</p>` : ""}
      <section>${b.builds.map((x, i) => `<div class="core ${i ? "" : "first"}"><div class="row" style="justify-content:space-between"><div><h3>${esc(x.title)}</h3><p class="dim">${esc(upper(x.say))}</p></div><span class="tag">${x.from === "aram" ? "mais popular" : "variação"}</span></div>
        <div class="path">${x.items.map(i => icon(i, 40)).join(ARROW)}</div><p class="names">${x.items.map(i => esc(D.items[i]?.name || "Item " + i)).join(", ")}</p>
        <p class="help">${x.from === "aram" ? (x.exact ? `${games(x.n)} no ARAM com esse caminho exato` : `Os três itens que mais aparecem nele no ARAM, o primeiro em ${games(x.n)}`) : `Testada em Summoner's Rift, ${AT[x.from]}, em ${games(x.n)}. No ARAM, é uma aposta`}</p></div>`).join("")}
        ${b.late.length ? `<div class="row"><span class="dim">Para completar</span>${b.late.map(f => item(f.id)).join("")}</div>` : ""}</section>
      ${page ? `<section><h3>Runas</h3><div class="runes">${page.page[0].slice(1).concat(page.page[1].slice(1)).map(rune).join("")}</div></section>` : ""}
      <div class="two"><section><h3>Botas</h3><div class="items">${b.boots.map(i => item(i)).join("")}</div></section><section><h3>Habilidades e feitiços</h3><div class="skills">${b.skills.map(k => `<b>${esc(k)}</b>`).join(ARROW)}</div><p>${b.spells.map(i => esc(D.spells[i]?.name || i)).join(" e ")}</p></section></div></section>
    ${b.augments.length ? `<section class="panel"><h2>Aprimoramentos que mais escolhem com ele</h2><ul class="augs">${b.augments.map(a => `<li><b>${esc(a.name)}</b><small>${esc(a.desc)}</small></li>`).join("")}</ul><p class="help">Só no ARAM do Caos. A ordem é por popularidade, porque a Riot não permite que apps mostrem a taxa de vitória dos aprimoramentos.</p></section>` : ""}</div>`;
}

// ---------- coach ----------
const lab = { role: "", champ: "", mood: null };
const SPAN = { inicio: "até os 14 minutos", meio: "dos 14 aos 25 minutos", fim: "depois dos 25 minutos", geral: "na partida inteira" };      // "Farm por minuto dos 14 aos 25 minutos"
function spark(line, s) {
  if (line.length < 2) return "";
  const W = 120, H = 30, lo = Math.min(...line), hi = Math.max(...line), x = i => 3 + i * (W - 6) / (line.length - 1), y = v => hi === lo ? H / 2 : 4 + (hi - v) / (hi - lo) * (H - 8);
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="Últimas ${line.length} partidas, de ${num(line[0], s)} a ${num(line.at(-1), s)}"><polyline points="${line.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ")}" fill="none" stroke="var(--dim)" stroke-width="1.5"/><circle cx="${x(line.length - 1)}" cy="${y(line.at(-1)).toFixed(1)}" r="3" fill="var(--gold)"/></svg>`;
}
const PLACE = [["la", "Lá", "up"], ["talvez", "Não dá para saber", "dim"], ["longe", "Longe", "down"], ["morto", "Morto", "dead"]];
function presenceBox(p) {
  const row = (t, o) => { const sum = Object.values(o).reduce((a, b) => a + b, 0); return sum ? `<div class="pres"><p><b>${t}</b><span class="num dim">${sum}</span></p><div class="bars" role="img" aria-label="${PLACE.map(([k, n]) => `${n}: ${o[k]}`).join(", ")}">${PLACE.filter(([k]) => o[k]).map(([k, n, c]) => `<i class="${c}" style="flex:${o[k]}" title="${n}: ${o[k]}">${o[k] / sum > .09 ? o[k] : ""}</i>`).join("")}</div></div>` : ""; };
  return `<section class="panel"><h2>Onde você estava nos objetivos</h2>${row("Quando o seu time levou", p.won)}${row("Quando eles levaram", p.lost)}<p class="legend">${PLACE.map(([, n, c]) => `<span><i class="${c}"></i>${n}</span>`).join("")}</p><p class="help">Dragão, Barão, Arauto e Vastilarvas das últimas ${games(p.games)}, na hora do golpe final.</p></section>`;
}
async function viewCoach() {
  const q = `role=${lab.role}&champ=${lab.champ}`, [r, v, t] = await Promise.all([api("/api/macro?" + q), api("/api/style" + (lab.role ? "?role=" + lab.role : "")), api("/api/trust")]);
  const by = Object.fromEntries(r.stats.map(s => [s.key, s])), n = v.reviewed;
  const head = coachTabs("") + `<p class="dim" style="margin-top:14px">Mede cada fase das suas partidas, compara com os seus rivais de rota e aponta o que treinar primeiro.</p>
    <div class="bar"><div class="field"><span>Rota</span>${seg("crole", { "": "Todas", ...ROLES_UI }, lab.role)}</div>
      <label class="field"><span>Campeão</span><select id="cchamp"><option value="">Todos</option>${v.pool.filter(p => p.n >= 3).map(p => `<option value="${p.champ}" ${String(p.champ) === lab.champ ? "selected" : ""}>${esc(cname(p.champ))}, ${games(p.n)}</option>`).join("")}</select></label></div>`;
  const wire = () => {
    $("#cchamp").onchange = e => { lab.champ = e.target.value; viewCoach(); };
    main.onclick = async e => {
      const b = e.target.closest('[data-seg="crole"] button'), f = e.target.closest("[data-focus]"), m = e.target.closest("[data-mood]");
      if (b) { lab.role = b.dataset.v; lab.champ = ""; return viewCoach(); }
      if (m) { const l = r.talk[m.dataset.mood]; lab.mood = m.dataset.mood; const i = ((+m.dataset.i || 0)) % (l.length || 1); m.dataset.i = i + 1; $("#mood").textContent = l.length ? l[i] : m.dataset.mood === "roast" ? "Nada para zoar por enquanto. Que pena." : "Ainda procurando um motivo. Jogue mais algumas."; return; }
      if (f) { try { await api("/api/focus", { key: f.dataset.focus || null, role: lab.role, champ: +lab.champ || null }); toast(f.dataset.focus ? "Combinado. Cada partida nova vai mostrar se você bateu a meta." : "Treino encerrado."); viewCoach(); } catch (x) { toast(x.message); } }
    };
  };
  if (r.games < 3) { main.innerHTML = head + `<div class="empty"><h2>Poucas partidas ainda</h2><p>O coach precisa de pelo menos 3 partidas com esse filtro. Tem ${r.games}.</p></div>`; return wire(); }
  const f = r.focus, vs = s => `<dl class="facts2 num"><div><dt>Você</dt><dd>${num(s.me, s)}</dd></div>${s.foe == null ? "" : `<div><dt>Seus rivais</dt><dd>${num(s.foe, s)}</dd></div>`}${s.win == null ? "" : `<div><dt>Quando você vence</dt><dd>${num(s.win, s)}</dd></div>`}${s.loss == null ? "" : `<div><dt>Quando perde</dt><dd>${num(s.loss, s)}</dd></div>`}</dl>`;
  const goal = (t, s) => `${s.up ? "pelo menos" : "no máximo"} ${Number.isInteger(t) && !s.pct ? nf(t) : num(t, s)}`;
  main.innerHTML = head + (f ? `<section class="panel focusbox"><div><h2>Treinando: ${esc(f.title)}</h2><p class="dim">${esc(f.label)} ${esc(f.when)}. Meta: ${goal(f.goal, f)}. Quando você começou, era ${num(f.base, f)}.</p></div>
      <div class="marks">${f.games.length ? f.games.map(([x, ok]) => `<i class="${ok ? "ok" : ""}" title="${num(x, f)}">${num(x, f)}</i>`).join("") : '<span class="dim">Nenhuma partida nova desde então</span>'}</div><button class="btn" data-focus="">Encerrar</button></section>` : "") + `
    <section class="phases4">${Object.entries(r.phases).filter(([k]) => r.grades[k] != null).map(([k, t]) => { const g = r.grades[k]; return `<div class="panel"><p class="dim">${esc(t)}</p><p class="big2 num ${g >= 55 ? "up" : g <= 45 ? "down" : ""}">${g}</p><div class="tug"><i style="width:${g}%"></i></div></div>`; }).join("")}</section>
    <p class="help" style="margin:8px 0 22px">50 significa empatar com os seus rivais de rota. Média de ${games(r.games)}, ${r.wins} ${r.wins === 1 ? "vitória" : "vitórias"}. ${r.ahead[0] >= 3 ? `Com vantagem aos 14 minutos, você venceu ${r.ahead[1]} de ${r.ahead[0]}.` : ""} ${r.back[0] >= 3 ? `Em desvantagem, ${r.back[1]} de ${r.back[0]}.` : ""}</p>
    <div class="cols"><div><h2>As três coisas que mais valem treino</h2><p class="dim" style="margin:4px 0 14px">Estão em ordem de importância. Escolha uma, jogue cinco partidas com ela na cabeça e volte aqui.</p>
      ${r.top.map(t => { const s = by[t.key]; return `<article class="finding focus"><div class="headline" style="margin:0"><h3>${esc(t.title)}</h3>${spark(s.line, s)}</div><p class="dim">${esc(s.label)} ${SPAN[t.phase]}. ${t.behind ? "Os seus rivais fazem melhor." : "Você já faz melhor que eles, mas cai muito quando perde."}</p>${vs(s)}
        <ul class="plain do">${t.how.map(h => `<li>${esc(h)}</li>`).join("")}</ul><div class="row"><button class="btn ${f?.key === t.key ? "" : "main"}" data-focus="${t.key}" ${f?.key === t.key ? "disabled" : ""}>${f?.key === t.key ? "Em treino" : "Treinar isso"}</button><span class="help">Meta: ${goal(t.goal, s)} por partida</span></div></article>`; }).join("") || "<p>Nenhum ponto fraco claro contra os seus rivais. Ou você está pronto para subir, ou ainda faltam partidas.</p>"}
      <div class="stack" style="margin-top:16px">${trustBox(t)}${r.presence ? presenceBox(r.presence) : ""}<section class="panel"><h2>Pergunte ao coach</h2><p class="dim" style="margin:-6px 0 4px">Ele lê as suas últimas partidas uma por uma, não só a média.</p>${askBox("", ["O que muda entre as minhas vitórias e as minhas derrotas?", "Qual erro eu corrijo primeiro, e como?", "Com qual campeão eu jogo melhor o mapa?"], "Escreva a sua pergunta")}</section></div></div>
      <div class="stack">${r.good.length ? `<section class="panel"><h2>Onde você já ganha deles</h2><ul class="mini one">${r.good.map(k => { const s = by[k]; return `<li><span><b>${esc(s.label)}</b><small>${esc(r.phases[s.phase])}</small></span><span class="num"><b class="up">${num(s.me, s)}</b><small>contra ${num(s.foe, s)}</small></span></li>`; }).join("")}</ul></section>` : ""}
        <section class="panel"><h2>A real sobre você</h2><p id="mood" class="mood" aria-live="polite">Escolha o tom. Tudo sai dos seus números.</p><div class="row"><button class="btn" data-mood="roast">Me zoe</button><button class="btn" data-mood="praise">Me elogie</button></div></section>
        ${r.mates?.length ? `<section class="panel"><h2>O que mais pesa nos seus times</h2><ul class="mini one">${r.mates.map(x => `<li><span><b>${esc(x.title)}</b><small>${x.role === "TIME" ? "O time inteiro" : ROLE[x.role]}</small></span><span class="num"><b>${x.n}</b><small>de ${r.presence?.games || n}</small></span></li>`).join("")}</ul><p class="help" style="margin-top:12px">Em quantas partidas apareceu com peso. Abra uma partida para ver o que dá para você fazer com isso.</p></section>` : ""}
        <section class="panel"><h2>Erros que se repetem</h2><p class="help" style="margin-bottom:4px">Cada quadradinho é uma das últimas ${n} partidas, da mais antiga para a mais nova. Vermelho indica que aconteceu. Em cima, o que mais ouro custou.</p>
          ${v.errors.slice(0, 6).map(e => `<article class="habit"><div class="top"><h3>${esc(e.title)}</h3><span class="num">${e.hits.length} de ${n}${e.cost ? `<small>uns ${nf(e.cost)} de ouro</small>` : ""}</span></div><div class="reel" role="img" aria-label="${e.hits.length} de ${n} partidas">${Array.from({ length: n }, (_, i) => `<i class="${e.hits.includes(n - 1 - i) ? "hit" : ""}"></i>`).join("")}</div><p class="help">${esc(e.drill)}</p></article>`).join("")}</section></div></div>
    <h2 style="margin:34px 0 6px">Todas as estatísticas</h2><p class="dim">Azul: você está melhor que o rival. Vermelho: pior. A linha mostra as últimas 20 partidas.</p>
    ${Object.entries(r.phases).map(([k, t]) => { const l = r.stats.filter(s => s.phase === k); return l.length ? `<details class="panel all" ${k === "inicio" ? "open" : ""}><summary>${esc(t)}</summary><div class="scroll"><table><thead><tr><th><th>Você<th>Rivais<th>Vitórias<th>Derrotas<th>Últimas partidas</tr></thead><tbody>${l.map(s => `<tr><td>${esc(s.label)}<td class="me ${s.gap > .12 ? "up" : s.gap < -.12 ? "down" : ""}">${num(s.me, s)}<td>${num(s.foe, s)}<td>${num(s.win, s)}<td>${num(s.loss, s)}<td><span class="trend">${spark(s.line, s)}<small>${s.trend > 0 ? "melhorando" : s.trend < 0 ? "piorando" : "estável"}</small></span></tr>`).join("")}</tbody></table></div></details>` : ""; }).join("")}`;
  wire(); wireTalk("", { role: lab.role });
}

// ---------- quiz de estilo ----------
const QUIZ = [
  ["Prefiro lutar no minuto 3 a farmar em paz até o 10.", { agressao: 1, farm: -.5 }], ["Vencer sem morrer me dá mais orgulho do que fazer 15 abates.", { cautela: 1, agressao: -.4 }],
  ["Gosto de ser o primeiro a entrar na luta.", { frente: 1, cautela: -.5 }], ["Prefiro salvar um aliado a finalizar um inimigo.", { utilidade: 1, dano: -.4 }],
  ["Se ninguém está olhando o dragão, isso me incomoda.", { mapa: 1, visao: .3 }], ["Quero ser o maior dano na tela de resultado.", { dano: 1, utilidade: -.3 }],
  ["Empurrar uma rota sozinho até cair torre é terapia.", { mapa: .8, luta: -.7 }], ["Luta de cinco contra cinco é a melhor parte do jogo.", { luta: 1 }],
  ["Colocar sentinelas me dá uma paz estranha.", { visao: 1 }], ["Perder tropas me irrita de verdade.", { farm: 1 }],
  ["Aceito apanhar se for para o meu time bater.", { frente: .8, utilidade: .5 }], ["Se o plano arriscado pode dar muito certo, eu vou.", { cautela: -1, agressao: .5 }]];
const FEEL = [[-2, "Nada a ver"], [-1, "Pouco"], [0, "Tanto faz"], [1, "Bastante"], [2, "Sou eu"]];
function viewQuiz() {
  const ans = Array(QUIZ.length).fill(null);
  main.innerHTML = `<h1>Como você quer jogar?</h1><p class="dim">São doze frases, um clique em cada. "Tanto faz" não conta. No fim, isso ajusta as suas preferências e sugere campeões para cada rota.</p>
    <ol class="quiz">${QUIZ.map(([t], i) => `<li class="panel"><p>${esc(t)}</p><div class="seg" role="group" aria-label="${esc(t)}">${FEEL.map(([v, l]) => `<button type="button" data-q="${i}" data-v="${v}" aria-pressed="false">${l}</button>`).join("")}</div></li>`).join("")}</ol>
    <div class="row"><button class="btn main" id="done" disabled>Ver resultado</button><a class="btn" href="#estilo">Agora não</a></div><div id="fit"></div>`;
  main.onclick = e => { const b = e.target.closest("[data-q]"); if (!b) return; ans[+b.dataset.q] = +b.dataset.v; b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#done").disabled = ans.some(a => a === null); };
  $("#done").onclick = async () => {
    const sum = {}, tot = {};
    ans.forEach((a, i) => { if (a) for (const [d, w] of Object.entries(QUIZ[i][1])) { sum[d] = (sum[d] || 0) + a * w; tot[d] = (tot[d] || 0) + Math.abs(w); } });
    const prefs = Object.fromEntries(Object.entries(sum).map(([d, v]) => [d, Math.round(v / tot[d] * 2) / 2]).filter(([, v]) => v));
    if (!Object.keys(prefs).length) return toast("Você marcou \"Tanto faz\" em tudo. Escolha um lado em pelo menos uma frase.");
    $("#done").disabled = true;
    try {
      await api("/api/settings", { prefs }); S = await api("/api/state");
      const best = await Promise.all(Object.keys(ROLE).map(async r => [r, (await api(`/api/recommend?role=${r}&mode=novo`)).list.slice(0, 3)]));
      $("#fit").innerHTML = `<section class="panel" style="margin-top:18px"><h2>${esc(upper(list3(Object.entries(prefs).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 3).map(([d, v]) => wants([d, v])))))}</h2><p class="dim">Suas preferências já foram salvas e podem ser ajustadas em Meu estilo. Campeões que combinam com isso e que você quase não usa:</p>
        <ul class="mini five">${best.map(([r, l]) => `<li><span class="dim">${ROLE[r]}</span><span class="row">${l.map(c => `<a class="item" href="#escolher" data-hop="${r}.${c.champ}">${champ(c.champ, 36)}${esc(cname(c.champ))}</a>`).join("") || '<span class="dim">sem dado</span>'}</span></li>`).join("")}</ul></section>`;
      $("#fit").onclick = e => { const a = e.target.closest("[data-hop]"); if (a) { [pick.role, pick.champ] = [a.dataset.hop.split(".")[0], +a.dataset.hop.split(".")[1]]; pick.mode = "novo"; } };
      $("#fit").scrollIntoView({ block: "nearest" });
    } catch (x) { toast(x.message); }
    $("#done").disabled = false;
  };
}
