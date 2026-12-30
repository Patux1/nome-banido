"use strict";
const $ = (s, r = document) => r.querySelector(s);
const main = $("#main");
const ROLE = { TOP: "Topo", JUNGLE: "Selva", MIDDLE: "Meio", BOTTOM: "Atirador", UTILITY: "Suporte" };
const MODE = { equilibrado: "Equilibrado", elo: "Subir de elo", novo: "Campeões novos", meta: "Só o meta" };
const TIER = { IRON: "Ferro", BRONZE: "Bronze", SILVER: "Prata", GOLD: "Ouro", PLATINUM: "Platina", EMERALD: "Esmeralda", DIAMOND: "Diamante", MASTER: "Mestre", GRANDMASTER: "Grão-Mestre", CHALLENGER: "Desafiante" };
// "Você joga no meio", "Melhores picks para jogar de suporte"
const AT = { TOP: "no topo", JUNGLE: "na selva", MIDDLE: "no meio", BOTTOM: "de atirador", UTILITY: "de suporte" };
const APEX = ["MASTER", "GRANDMASTER", "CHALLENGER"];                         // elos sem divisão
let S = null, D = null, pick = { role: null, enemy: "", mode: "equilibrado", champ: null, foes: [] }, wasBusy = false, wasClimbing = false, wasCrewing = false;

// ---------- utilidades ----------
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (v, d = 0) => v == null ? "sem dado" : v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
const pct = v => nf(v * 100, 1) + "%";
const pct0 = v => v > 0 && v < .01 ? "menos de 1%" : Math.round(100 * v) + "%";
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const sign = v => (v > 0 ? "+" : v < 0 ? "−" : "") + nf(Math.abs(v));
const patchName = v => { const [a, b] = String(v || "").split("."); return b == null ? "" : `${a >= 15 && a < 25 ? +a + 10 : a}.${b}`; };       // o jogo se chama de 17.1 por dentro, e a Riot chama de 27.1
const games = n => `${nf(n)} ${n === 1 ? "jogo" : "jogos"}`;
const ago = ts => {
  const h = (Date.now() - ts) / 36e5;
  return h < 1 ? "há pouco" : h < 24 ? `há ${Math.round(h)} h` : h < 48 ? "ontem" : `há ${Math.round(h / 24)} dias`;
};
const rankName = r => `${TIER[r.tier] || r.tier}${APEX.includes(r.tier) || !r.rank || r.rank === "NA" ? "" : " " + r.rank}`;
let turn = 0;                                 // muda a cada troca de tela
const BASE = window.PHONE?.base || "";        // no celular, todo pedido e todo vídeo saem do endereço dele
const LIVE_TAB = BASE ? "Agora" : "Ao vivo";     // o nome da mesma aba em cada um
async function api(path, body) {
  const at = turn, quick = BASE && /^\/api\/(state|now)/.test(path);           // sem rede, o celular ficaria um minuto esperando
  const r = await fetch(BASE + path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Fita": "1" }, body: JSON.stringify(body) } : quick ? { signal: AbortSignal.timeout(7000) } : undefined);
  const j = BASE ? JSON.parse((await r.text()).replaceAll('"/clip/', `"${BASE}/clip/`)) : await r.json();
  if (j.out) window.PHONE.gone(j.error);
  // a pessoa já trocou de tela: a que pediu isso não termina nunca, e assim não desenha por cima da nova
  if (!body && at !== turn && !/^\/api\/(state|static|now)/.test(path)) return new Promise(() => {});
  if (!r.ok) throw new Error(j.error || "Erro " + r.status);
  return j;
}
let toastTimer;
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 7000);
}
const cdn = () => `https://ddragon.leagueoflegends.com/cdn/${D.version}/img`;
const pic = (src, name, size, kind = "") => `<span class="pic ${kind}" style="--s:${size}px" title="${esc(name)}">${esc(name.replace(/[^\p{L}]/gu, "").slice(0, 2))}${src ? `<img src="${esc(src)}" alt="" loading="lazy" onerror="this.remove()">` : ""}</span>`;
const cname = id => D.champs[id]?.name || "Desconhecido";
const champ = (id, size = 44) => pic(D.champs[id] ? `${cdn()}/champion/${D.champs[id].id}.png` : "", cname(id), size, "face");
const icon = (id, size = 38) => pic(`${cdn()}/item/${id}.png`, D.items[id]?.name || "Item", size);
const myName = () => (S.riot_id || "").split("#")[0];
// o ícone da sua conta. Um recém-lançado pode não estar no Data Dragon do patch: aí ele vem do CommunityDragon. Sem ícone conhecido ficam as iniciais
const mePic = (size = 74) => `<span class="pic" id="me" data-icon="${S.icon ?? ""}" style="--s:${size}px" title="${esc(myName())}">${esc(myName().replace(/[^\p{L}]/gu, "").slice(0, 2))}${S.icon == null ? "" : `<img src="${cdn()}/profileicon/${+S.icon}.png" alt="Ícone da sua conta" onerror="this.onerror=()=>this.remove();this.src='https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/profile-icons/${+S.icon}.jpg'">`}</span>`;
const ARROW = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m4 2 4 4-4 4"/></svg>';
const GLYPH = {
  TOP: '<path d="M3 17V3h14l-4 4H7v6z" fill="currentColor"/><path d="M17 8v9H8"/>', JUNGLE: '<path d="M10 18C9 12 7 7 3 3c5 2 7 6 7 9 0-4 1-8 5-10-2 5-1 7-2 10 1-2 2-3 4-4-2 4-4 7-7 10z" fill="currentColor"/>',
  MIDDLE: '<path d="M3 17v-4L13 3h4v4L7 17z" fill="currentColor"/><path d="M3 9V3h6M17 11v6h-6"/>', BOTTOM: '<path d="M17 3v14H3l4-4h6V7z" fill="currentColor"/><path d="M3 12V3h9"/>',
  UTILITY: '<path d="M10 8 8 18l2-1.5 2 1.5zM10 7 6 6H2l3 3.5 3 .5zM10 7l4-1h4l-3 3.5-3 .5z" fill="currentColor"/><circle cx="10" cy="4" r="1.8" fill="currentColor"/>' };
const ROLES_UI = Object.fromEntries(Object.entries(ROLE).map(([k, v]) => [k, `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${GLYPH[k]}</svg>${v}`]));
const letter = v => v >= 70 ? "S" : v >= 58 ? "A" : v >= 46 ? "B" : v >= 34 ? "C" : "D";
const tier = v => seal(letter(v), 32, `Nota ${nf(v)} de 100`);
const item = (id, note = "") => `<span class="item">${pic(`${cdn()}/item/${id}.png`, D.items[id]?.name || "Item", 32)}<span>${esc(D.items[id]?.name || "Item " + id)}${note ? ` <span class="dim">${esc(note)}</span>` : ""}</span></span>`;
const rune = id => {
  const r = D.runes[id] || D.trees[id] || { name: "Runa " + id };
  return `<span class="item">${pic(r.icon ? "https://ddragon.leagueoflegends.com/cdn/img/" + r.icon : "", r.name, r.key ? 38 : 28, r.key ? "rune key" : "rune")}${esc(r.name)}</span>`;
};
const seg = (name, opts, cur) => `<div class="seg ${/role/.test(name) ? "icons" : ""}" role="group" aria-label="${name}" data-seg="${name}">${Object.entries(opts).map(([k, v]) => `<button type="button" data-v="${k}" aria-pressed="${k === cur}">${v}</button>`).join("")}</div>`;

// ---------- filtro de elo: um só, vale para builds, picks e tier list ----------
const ELO_LIST = { "Faixas": ["", "all", "ibsg", "gold_plus", "platinum_plus", "diamond_plus", "master_plus"], "Um elo só": ["iron", "bronze", "silver", "gold", "platinum", "emerald", "diamond"] };
const bandOf = id => D.elos.find(e => e[0] === (id || "")) || D.elos[0];
const eloSays = () => { const j = S.jobs.elo, e = S.elo_now; return e && (S.elo_on !== e || j.error) && (j.running || j.error) ? j.running ? `baixando${j.total ? `, ${j.done} de ${j.total}` : ""}` : "não baixou agora" : e && !S.config.elo ? "por enquanto, todos" : ""; };
const eloWhy = () => S.jobs.elo.error || (S.elo_now && !S.config.elo ? "A temporada acabou de começar e quase ninguém chegou em Esmeralda, então os números são de todos os elos até ela encher." : "");
function eloPick() {
  const now = S.config.elo || "", r = S.rank.find(x => x.queueType === "RANKED_SOLO_5x5")?.tier || "", mine = APEX.includes(r) ? "master_plus" : r.toLowerCase();
  const opt = id => `<option value="${id}" ${id === now ? "selected" : ""}>${esc(bandOf(id)[1])}${id && id === mine ? " (o seu)" : ""}</option>`;
  return `<label class="field elopick"><span>Elo <em data-elosays title="${esc(eloWhy())}">${eloSays()}</em></span><select data-elo aria-label="De que elo vêm os números">${Object.entries(ELO_LIST).map(([t, l]) => `<optgroup label="${t}">${l.map(opt).join("")}</optgroup>`).join("")}</select></label>`;
}
let eloOpen = 0;                                // a lista está aberta: a seleção de campeões não pode redesenhar por cima dela
document.addEventListener("pointerdown", e => { if (e.target.closest?.("[data-elo]")) eloOpen = Date.now(); });
document.addEventListener("focusout", e => { if (e.target.closest?.("[data-elo]")) eloOpen = 0; });
document.addEventListener("change", async e => {
  const box = e.target.closest?.("[data-elo]"); if (!box) return;
  eloOpen = 0; box.blur();
  try { await api("/api/settings", { elo: box.value }); await refresh(); await route(); }
  catch (x) { toast(x.message); }
});

// ---------- estado e status ----------
let phase = null, born = null;                  // born: a versão que desenhou esta página
async function refresh() {
  S = await api("/api/state");
  if (born && S.app !== born) return location.reload();       // o app acabou de se atualizar por baixo da janela
  born = S.app; drawNews();
  if (!D || D.version !== S.version) D = await api("/api/static");
  lookDone(); drawPause();
  if (S.phase === "ChampSelect" && phase !== "ChampSelect" && phase !== null && !location.hash.startsWith("#agora")) location.hash = "#agora";
  phase = S.phase || "";
  $("#demo").hidden = !S.demo;
  document.querySelectorAll("[data-elosays]").forEach(x => { x.textContent = eloSays(); x.title = eloWhy(); });
  const { sync, meta, reread, elo: byElo } = S.jobs, rank = S.rank.find(r => r.queueType === "RANKED_SOLO_5x5");
  const elo = rank ? `${rankName(rank)}, ${rank.leaguePoints} PDL` : "";
  $("#who").textContent = myName();
  if ($("#me") && $("#me").dataset.icon !== String(S.icon ?? "")) $("#me").outerHTML = mePic();       // trocou o ícone no cliente
  $("#status").textContent = S.live.recording ? `${S.film?.recording ? "Filmando" : "Acompanhando"} a partida, ${clock(S.live.time)}`
    : sync.running ? sync.text : meta.running ? meta.text : reread.running ? reread.text
    : elo || (S.client_open ? sync.error || "" : "Esperando o cliente do LoL abrir");
  $('nav a[href="#agora"]').classList.toggle("live", ["ChampSelect", "InProgress", "GameStart"].includes(S.phase));
  const climbing = !!S.jobs.climb?.running;          // as partidas de antes do app entram no gráfico assim que chegam
  if ($("#elo") && (climbing || wasClimbing)) eloBox();
  if (location.hash === "#partidas" && boardOf.drawn && (S.board !== boardOf.seen || climbing !== boardOf.reading)) viewGames();
  wasClimbing = climbing;
  const crewing = !!S.jobs.crew?.running;            // o quadro das duplas vai se enchendo enquanto o app lê quem jogou com você
  if ((crewing || wasCrewing) && $(".mates")) crewBox();
  wasCrewing = crewing;
  const busy = sync.running || meta.running || reread.running || byElo.running;
  if (wasBusy && !busy) { wasBusy = false; if (!location.hash.startsWith("#ajustes")) route(); }
  wasBusy = busy;
  const cut = S.film?.last?.at || 0;                 // os clipes da última partida acabaram de sair
  if (cutAt !== null && cut > cutAt) {
    const { clips, champ: who, match } = S.film.last; await loadFilm();
    toast(clips ? `${clips === 1 ? "Um clipe pronto" : `${clips} clipes prontos`} da partida de ${who}.` : `A partida de ${who} foi filmada, mas nenhum lance rendeu clipe.`);
    const at = location.hash;                       // a tela aberta agora ganha os vídeos sem precisar recarregar
    if (at.startsWith("#partida/") && G?.id === match) viewGame(match); else if (at.startsWith("#highlights")) drawHighs(); else if (!at || at === "#inicio") viewHome();
  }
  cutAt = cut;
}
let cutAt = null;
async function loop() {
  const swapping = () => S?.update?.state === "trocando";
  try { await refresh(); } catch { $("#status").textContent = swapping() ? "Atualizando" : "O Nome Banido foi fechado. Abra de novo no PC."; }
  setTimeout(loop, swapping() ? 700 : S && (wasBusy || S.live.recording) ? 1500 : 6000);
}

// ---------- versão nova ----------
const later = new Set();                        // versões em que você clicou Depois. Vale até fechar o app
const WAITING = { partida: "a partida acabar", clipes: "a análise e os clipes da última partida ficarem prontos", "histórico": "o seu histórico terminar de carregar" };
function drawNews() {
  const u = S.update, box = $("#news"), l = u.notes.length ? u.notes : u.note?.notes || [], what = l.length ? `<ul>${l.slice(0, 4).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  const html = u.state === "trocando" ? `<div><p><b>Atualizando para a ${esc(u.version)}.</b> Leva alguns segundos, e esta janela volta sozinha.</p></div>`
    : u.state === "marcada" ? `<div><p><b>A ${esc(u.version)} entra assim que ${WAITING[u.why] || "der"}.</b> Não precisa fazer mais nada.</p></div>`
    : u.state === "pronta" && !later.has(u.version) ? `<div><p><b>Saiu a versão ${esc(u.version)} do Nome Banido.</b></p>${what}</div><span class="row"><button class="btn main" data-up="go">Atualizar agora</button><button class="btn" data-up="later">Depois</button></span>`
    : u.note?.kind === "chegou" ? `<div><p><b>Atualizado para a ${esc(u.note.version)}.</b></p>${what}</div><span class="row"><button class="btn" data-up="seen">Fechar</button></span>`
    : u.note?.kind === "voltou" ? `<div><p><b>A ${esc(u.note.version)} não abriu neste PC, então voltei para a ${esc(S.app)}.</b> Nada se perdeu. Quando sair outra versão, eu aviso.</p></div><span class="row"><button class="btn" data-up="seen">Fechar</button></span>` : "";
  if (box.dataset.now !== html) { box.dataset.now = html; box.innerHTML = html; box.hidden = !html; }
}
$("#news").onclick = async e => {
  const b = e.target.closest("[data-up]"); if (!b) return;
  if (b.dataset.up === "later") { later.add(S.update.version); return drawNews(); }
  b.disabled = true;
  try { S.update = await api("/api/update", { [b.dataset.up]: true }); drawNews(); if (b.dataset.up === "go") hurry(); } catch (x) { toast(x.message); b.disabled = false; }
};
// depois do clique, olha de perto até a versão nova responder
function hurry() { let n = 0; const go = async () => { try { await refresh(); } catch { S.update.state = "trocando"; drawNews(); } if (["marcada", "trocando"].includes(S.update.state) && !S.update.why && ++n < 150) setTimeout(go, 600); }; setTimeout(go, 500); }
const UPDATE_SAY = () => { const u = S.update; return !u.able ? "" : u.state === "procurando" ? "Procurando." : u.state === "baixando" ? `Baixando a ${esc(u.version)}, ${u.pct}%.` : u.state === "pronta" ? `A ${esc(u.version)} está baixada, pronta para entrar.` : u.state === "marcada" ? `A ${esc(u.version)} entra assim que ${WAITING[u.why] || "der"}.` : u.state === "trocando" ? "Atualizando." : u.error ? esc(u.error) : u.at ? `Você está na mais nova. Procurei ${ago(u.at * 1000)}.` : "Procuro sozinho a cada dez minutos."; };

// ---------- escolher ----------
const TABS = { "": "Para você", builds: "Builds", melhores: "Melhores picks", tier: "Tier list", conjunto: "Meu conjunto", tabela: "Tabela", confrontos: "Confrontos", aram: "ARAM", arena: "Arena" };
async function viewPick(tabName = "") {
  const head = `<h1>Campeões</h1><div class="tabs">${Object.entries(TABS).map(([k, t]) => `<a href="#escolher${k ? "/" + k : ""}" ${k === tabName ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</div>`;
  if (tabName) { main.innerHTML = head + '<div id="out"></div>'; return ({ builds: viewBuilds, melhores: viewBest, tier: viewTiers, conjunto: viewPool, tabela: viewTable, confrontos: viewDuels, aram: viewAram, arena: viewArena }[tabName] || viewTiers)(); }
  pick.role ||= S.role;
  const names = Object.entries(D.champs).sort((a, b) => a[1].name.localeCompare(b[1].name, "pt-BR"));
  main.innerHTML = head + `
    <div class="bar">
      <div class="field"><span>Rota</span>${seg("role", ROLES_UI, pick.role)}</div>
      <label class="field"><span>Contra quem (opcional)</span><select id="enemy"><option value="">Ainda não sei</option>${names.map(([id, c]) => `<option value="${id}" ${id === pick.enemy ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
      <div class="field"><span>Prioridade</span>${seg("mode", MODE, pick.mode)}</div>${eloPick()}
    </div><div id="out"></div>`;
  main.onclick = e => {
    const b = e.target.closest("[data-seg] button"), p = e.target.closest(".pick");
    if (b) {
      const k = b.closest("[data-seg]").dataset.seg; pick[k] = b.dataset.v; if (k === "role") pick.champ = null;
      b.parentNode.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); list();
    }
    if (p) openBuild(+p.dataset.id, true);
  };
  $("#enemy").onchange = e => { pick.enemy = e.target.value; pick.foes = []; list(); };
  await list();
}
const WANT = { agressao: ["muita luta cedo", "pouca luta cedo"], farm: ["muito farm", "pouco farm"], dano: ["muito dano", "pouco dano"], cautela: ["jogo seguro", "jogo de risco"], luta: ["muita luta em grupo", "pouca luta em grupo"],
  mapa: ["pressão em torres e objetivos", "pouca pressão em torres e objetivos"], visao: ["muito controle de visão", "pouco controle de visão"], frente: ["presença na linha de frente", "distância da linha de frente"], utilidade: ["muita ajuda ao time", "pouca ajuda ao time"] };
const wants = ([d, s]) => WANT[d][s > 0 ? 0 : 1];
async function list() {
  const out = $("#out"); if (!out) return;
  if (!out.children.length) out.innerHTML = `<p class="dim">Consultando o OP.GG.</p>`;
  let r;
  try { r = await api(`/api/recommend?role=${pick.role}&mode=${pick.mode}${pick.enemy ? "&enemy=" + pick.enemy : ""}`); }
  catch (e) { out.innerHTML = `<div class="empty"><h2>Não foi possível ler o meta agora</h2><p>${esc(e.message)}</p><button class="btn main" id="again">Tentar de novo</button></div>`; $("#again").onclick = list; return; }
  if (!D.version) { await refresh(); if (D.version) return viewPick(); }   // primeira abertura: os nomes acabaram de baixar
  if (!r.list.length) { out.innerHTML = `<div class="empty"><h2>Nenhum campeão passou no filtro</h2><p>Você já joga com todos os bons campeões dessa rota. Mude a prioridade.</p></div>`; return; }
  const meta = pick.mode === "meta";
  out.innerHTML = `<div class="split"><div>
    <p class="dim" style="margin-bottom:12px">Força segundo o ${S.demo ? "OP.GG de mentira do modo demo" : `OP.GG, ${bandOf(S.elo_on)[2]}`}. ${r.me.games ? `O seu estilo vem de ${games(r.me.games)}${r.me.role ? " nesta rota" : " em todas as rotas"}.` : "Ainda não há partidas suas, então a nota só considera o meta. Abra o cliente do LoL para buscá-las."}${r.foe_ok ? "" : ` O OP.GG quase não tem jogos de ${esc(cname(pick.enemy))} nessa rota, então o confronto não entrou na nota.`}</p>
    <ol class="picks">${r.list.slice(0, 12).map(c => `<li><button class="pick" data-id="${c.champ}" aria-expanded="false">
      ${gauge(c.score)}${champ(c.champ, 46)}<span><b>${esc(cname(c.champ))}</b><span class="why">${why(c, meta)}</span></span>
      ${meta ? "" : `<span class="meters">${[["Seu estilo", c.fit], ["Força", c.strength], ["Sua experiência", c.exp]].map(([l, v]) => `<span>${l} ${nf(v)}<i style="--v:${Math.max(0, Math.min(100, v))}%"></i></span>`).join("")}</span>`}
    </button></li>`).join("")}</ol></div><div id="build"></div></div>`;
  const first = r.list.find(c => c.champ === pick.champ) || r.list[0];
  if (matchMedia("(min-width:901px)").matches || pick.champ) openBuild(first.champ, false);
}
const moved = c => !c.prev || c.prev === c.rank ? "" : c.prev > c.rank ? `, subiu ${c.prev - c.rank} desde o patch passado` : `, caiu ${c.rank - c.prev} desde o patch passado`;
function why(c, meta) {
  const wr = `${pct(c.wr)} de vitória em ${games(c.n)}`, off = c.guest ? ` Só ${pct0(c.share)} dos jogos dele são ${AT[pick.role]}.` : "";
  if (c.vs) return `${c.vs.n ? `${pct(c.vs.wr)} contra ${esc(cname(pick.enemy))}, em ${games(c.vs.n)}` : `Sem jogos contra ${esc(cname(pick.enemy))} no OP.GG`}. No geral, ${wr}.${off}`;
  if (meta) return `${c.rank}º da rota${moved(c)}. ${wr}.${off}`;
  const bits = off ? [off.trim()] : [];
  if (c.good.length) bits.push(`Combina com você: pede ${c.good.map(wants).join(" e ")}.`);
  if (c.bad.length) bits.push(`Você pode estranhar: pede ${wants(c.bad[0])}.`);
  if (c.own[0] >= 3) bits.push(`Você venceu ${c.own[1]} de ${c.own[0]} com ele.`);
  return bits.join(" ") || wr;
}
async function openBuild(id, byUser) {
  pick.champ = id;
  const small = matchMedia("(max-width:900px)").matches, box = $("#build"); if (!box) return;
  document.querySelectorAll(".pick").forEach(p => p.setAttribute("aria-expanded", +p.dataset.id === id));
  if (small) $(`.pick[data-id="${id}"]`)?.closest("li").append(box);
  const head = sub => `<div class="top">${champ(id, 56)}<div><h2 style="font-size:23px">${esc(cname(id))}</h2><p class="dim">${ROLE[pick.role]}${sub ? ", " + sub : ""}</p></div></div>`;
  box.innerHTML = `<div class="build">${head("buscando os números")}</div>`;
  if (byUser && small) $(`.pick[data-id="${id}"]`).scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
  let b;
  try { b = await api(`/api/card?champ=${id}&role=${pick.role}${pick.enemy ? "&enemy=" + pick.enemy : ""}`); }
  catch (e) { box.innerHTML = `<div class="build">${head("")}<p>${esc(e.message)}</p></div>`; return; }
  if (pick.champ !== id) return;
  const duel = (t, l) => `<section><h3>${t}</h3><ul class="duel">${l.map(m => `<li>${champ(m.champ, 30)} ${esc(cname(m.champ))}<span class="num"><b>${pct(m.wr)}</b> <span class="dim">${nf(m.n)}</span></span></li>`).join("") || '<li class="dim">Sem jogos suficientes</li>'}</ul></section>`;
  const foe = b.foe && esc(cname(b.foe));
  if (!b.n) { box.innerHTML = `<div class="build">${head("quase ninguém joga com ele aqui")}<div id="bpslot"></div></div>`; return showPicks(); }
  box.innerHTML = `<div class="build">
    ${head(`${pct(b.wr)} em ${games(b.n)}, ${b.rank}º da rota${moved(b)}`)}
    ${b.vs ? `<p>Contra ${foe}: <b>${pct(b.vs.wr)}</b> em ${games(b.vs.n)}.${b.edge ? ` Na rota, quem leva vantagem costuma ser ${esc(cname(b.edge))}.` : ""}</p>` : ""}
    <div id="bpslot"></div>
    ${Object.keys(b.answers || {}).length ? `<section><h3>Conforme a partida</h3><ul class="answers">${Object.entries(b.answers).map(([k, l]) => `<li><span><b>${PROBLEM[k]}</b></span><span class="items">${l.map(i => item(i)).join("")}</span></li>`).join("")}</ul></section>` : ""}
    ${b.tip ? `<section><h3>Dica do confronto</h3><p lang="en">${esc(b.tip)}</p><p class="help">Texto do OP.GG, disponível só em inglês.</p></section>` : ""}
    <div class="two">${duel("Melhores confrontos", b.good)}${duel("Piores confrontos", b.bad)}</div>
    <p class="help">Confrontos do <a href="https://op.gg" target="_blank" rel="noopener">OP.GG</a>.</p></div>`;
  showPicks();
}
// a escolha de build dentro de Campeões, com o time deles montado na mão
function showPicks() {
  const slot = $("#bpslot"); if (!slot) return;
  picker.show(slot, { champ: pick.champ, role: pick.role, enemy: +pick.enemy || null, foes: pick.foes, where: "campeao", onFoes: l => {
    if (pick.enemy && !l.includes(+pick.enemy)) { pick.enemy = ""; $("#enemy").value = ""; }
    pick.foes = l; showPicks();
  } });
}

async function sendBuild(btn, champ, role, enemy) {
  btn.disabled = true;
  try { toast(sentText(await api("/api/send", { champ, role, enemy: +enemy || null }))); } catch (e) { toast(e.message); }
  btn.disabled = false;
}
const sentText = r => {
  if (r.errors.length) return r.errors.join(" ");
  const what = [r.runas && "runas ativas", r.itens && "itens na loja", r.feiticos && "feitiços trocados"].filter(Boolean);
  if (r.champ < 0) return "Já deixei na loja uma lista por tipo de campeão. Quando a partida carregar e o LoL contar quem caiu, a build dele entra no lugar.";
  if (r.role === "ARENA") return `Build de ${cname(r.champ)} para a Arena enviada: ${list3(what) || "nada para enviar"}.`;
  return `Build "${r.option?.title || "Mais popular"}" de ${cname(r.champ)}${r.role === "ARAM" ? " no ARAM" : r.enemy ? " contra " + cname(r.enemy) : ""} enviada: ${list3(what) || "nada para enviar"}.`;
};

// ---------- agora ----------
let nowTimer, nowKey;
async function viewNow() { nowKey = seat = null; main.onclick = nowClick; await tickNow(); }
async function nowClick(e) {
  const c = e.target.closest('[data-seg="scene"] button'), a = e.target.closest("[data-aram]");
  if (a) aramChamp = +a.dataset.aram;
  if (c) { await api("/api/demo", { scene: c.dataset.v }); nowKey = null; setTimeout(tickNow, 700); }
  const take = e.target.closest("[data-pick]"); if (take) return locker.take(+take.dataset.pick);
  const out = e.target.closest("[data-ban]"), grab = e.target.closest("[data-grab]"), btn = out || grab;
  if (btn) { btn.disabled = true; try { await api(out ? "/api/ban" : "/api/bench", { champ: +(out ? out.dataset.ban : grab.dataset.grab), ...(out ? { lock: true } : {}) }); if (out) toast(`${cname(+out.dataset.ban)} banido.`); } catch (x) { toast(x.message); btn.disabled = false; } nowKey = null; return setTimeout(tickNow, 300); }
  const say = e.target.closest("[data-advise]"); if (say) { say.disabled = true; return api("/api/advise", { here: true }).then(r => { if (!r.ok) { say.disabled = false; toast("A lista de picks ainda está sendo montada. Tente em um instante."); } }).catch(x => { say.disabled = false; toast(x.message); }); }
  const b = e.target.closest("[data-send]"); if (b) sendBuild(b, +b.dataset.send, b.dataset.role, b.dataset.foe);
  const sw = e.target.closest("[data-swap]"); if (sw) { await swapSpells(sw); nowKey = null; tickNow(); }
  const st = e.target.closest("[data-seat]"), au = e.target.closest("[data-unseat]"), who = e.target.closest('[data-seg="who"] button');
  if (st) return pickSeat(st.dataset.seat);
  if (au) return moveSeat({ reset: true });
  if (who) { anyPick = who.dataset.v === "todos"; nowKey = null; tickNow(); }
}
// troca de rota: o primeiro clique marca, o segundo no mesmo time troca os dois
let seat = null, anyPick = false;
async function pickSeat(at) {
  const [side, role] = at.split("."), [s0, r0] = (seat || "").split(".");
  if (seat === at) seat = null;
  else if (s0 === side) { seat = null; return moveSeat({ side, a: r0, b: role }); }
  else seat = at;
  nowKey = null; tickNow();
}
async function moveSeat(body) {
  try { await api("/api/lanes", body); toast(body.reset ? "As rotas voltaram para o automático." : "Rotas trocadas. Rival, builds, chance e painéis já seguem a mudança."); } catch (e) { toast(e.message); }
  nowKey = null; setTimeout(tickNow, 450);
}
function seatsBox(s) {
  if (!s) return "";
  const maybe = new Set(s.maybe), cell = (side, r) => {
    const id = s[side][r], me = side === "ours" && r === s.me, at = `${side}.${r}`;
    return `<button class="seat ${me ? "me" : ""}" data-seat="${at}" aria-pressed="${seat === at}" title="${id ? esc(cname(id)) : me ? "Você" : "Vazio"}, ${ROLE[r]}${maybe.has(id) ? ", rota incerta" : ""}">${id ? champ(id, 42) : `<span class="pic" style="--s:42px">${me ? "você" : ""}</span>`}${maybe.has(id) ? "<i>?</i>" : ""}</button>`;
  };
  return `<section class="seats"><div class="headline"><h2>Quem joga em cada rota</h2><span class="help">${seat ? "Agora clique em outro do mesmo time para trocar os dois." : s.touched ? '<button class="linkish" data-unseat>Voltar ao automático</button>' : `${s.told ? "O LoL confirmou a rota deles." : "Rota errada?"} Clique em dois do mesmo time para trocar.`}</span></div>
    <div class="seatgrid"><span></span>${Object.keys(ROLE).map(r => `<span class="dim">${ROLES_UI[r].split("</svg>")[0]}</svg><small>${ROLE[r]}</small></span>`).join("")}
      <b class="up">Seu time</b>${Object.keys(ROLE).map(r => cell("ours", r)).join("")}<b class="down">Eles</b>${Object.keys(ROLE).map(r => cell("theirs", r)).join("")}</div></section>`;
}
// um pick: nota, motivos e, embaixo, como ele vai contra cada inimigo
function pickCard(c, act = "", size = 54) {
  const faces = (c.versus || []).map(v => { const k = v.x >= .8 ? "good" : v.x <= -.8 ? "bad" : ""; return `<span class="ring ${k}" title="${esc(cname(v.champ))}${v.lane ? ", seu rival" : ""}: ${esc(v.why || "nada que mude a escolha")}">${champ(v.champ, 28)}${k ? `<i>${k === "good" ? "+" : "−"}</i>` : ""}</span>`; }).join("");
  return `<li class="pick now ${c.on ? "on" : ""}">${gauge(c.score)}${champ(c.champ, size)}<span><b>${esc(cname(c.champ))}</b>${c.new ? ' <span class="tag quiet">novo para você</span>' : ""}
      <span class="why">${esc(upper(c.why.join("; ")))}.</span>${c.but?.length ? `<span class="why down">Contra: ${esc(c.but.join("; "))}.</span>` : ""}</span>
    <span class="foot">${faces ? `<span class="versus" aria-label="Contra cada inimigo">${faces}</span>` : ""}<span class="act">${withHim(c)}${act}</span></span></li>`;
}
/** A cor da tela diz o que o clique faz: avermelhada na hora de banir, azulada na de escolher, e mais forte quando é a sua vez. No resto do tempo, a de sempre. */
const SKY = { ban: "#14090B", pick: "#07131C" };
function skyNow(kind = "", hot = false) {
  const b = document.body, now = `${kind} ${!!hot}`; if (b.dataset.felt === now) return;
  b.dataset.felt = now; b.dataset.mood = kind; b.classList.toggle("myturn", !!kind && !!hot);
  $('meta[name="theme-color"]').content = SKY[kind] || "#0B1013";
}
const skyOf = d => !d || d.other || d.locked ? [] : d.ban && d.phase !== "PLANNING" ? ["ban", d.ban.now] : d.turn ? ["pick", d.turn.now && !d.ban] : [];
async function tickNow() {
  if (BASE) return window.PHONE.tick();                 // no celular, quem desenha esta tela é o celular.js
  clearTimeout(nowTimer);
  if (!location.hash.startsWith("#agora")) return;
  let n; try { n = await api("/api/now"); } catch { n = null; }
  if (!location.hash.startsWith("#agora")) return;
  if (n) skyNow(...n.hud ? [] : skyOf(n.draft));
  const key = JSON.stringify(n);
  if (n && key !== nowKey) {
    nowKey = key;
    if (Date.now() - eloOpen < 9000) { nowKey = null; nowTimer = setTimeout(tickNow, 700); return; }
    const held = [picker.el, locker.el].some(x => x.contains(document.activeElement)) ? document.activeElement : null;
    main.innerHTML = (S.demo ? `<div class="bar" style="margin:0 0 18px"><div class="field"><span>Cena do modo demo</span>${seg("scene", SCENES, n.scene)}</div></div>` : "") + (n.hud ? inGame(n) : n.draft ? inDraft(n) : idle(n)).replace("</h1>", "</h1>" + (n.hud || n.draft && !n.draft.other ? focusLine(n.focus) : ""));
    const slot = $("#bpslot"), d = n.draft, g = n.game;
    if (slot) picker.show(slot, n.hud ? { champ: g.champ, role: g.role, enemy: g.foe, foes: Object.values(g.theirs || {}), where: "partida", sent: n.sent, ai: n.ai }
      : { champ: d.locked || d.champ, role: d.role, enemy: d.foe, foes: d.enemies, where: "selecao", spells: d.spells, sent: n.sent, ai: n.ai });
    if ($("#lockslot")) locker.show($("#lockslot"), d);
    held?.isConnected && held.focus({ preventScroll: true });
  }
  nowTimer = setTimeout(tickNow, 1300);
}
const focusLine = f => !f ? "" : `<p class="training"><b>Seu treino</b><span>${esc(f.title)}. <span class="dim">${esc(f.line)}</span></span></p>`;
const SCENES = { ban: "Banimento", picks: "Escolha", travado: "Confirmado", jogo: "Partida", aram: "Seleção de ARAM", aramjogo: "Partida de ARAM", arena: "Seleção da Arena", arenajogo: "Partida da Arena", urf: "Seleção de URF", treinojogo: "Modo de Treino" };
const spellBar = d => d.spells?.every(Boolean) ? `<div class="panel spellbar"><h3>Seus feitiços</h3>${keysBox(d.spells)}</div>` : "";
// a Arena carregando: é quando a Bravura revela o campeão, e dá tempo de ler a build antes da primeira rodada
const braveBox = n => `<div class="empty" style="margin:18px 0"><p>${n.sent?.champ < 0 ? esc(sentText(n.sent)) : `O LoL só conta quem caiu quando a partida carrega. ${S.config.auto_build ? "Assim que ele contar, a build desse campeão vai para a loja sozinha." : "A build aparece aqui assim que ele contar, e o botão manda ela para a loja."}`}</p></div>`;
const arenaWait = (n, w = n.waits) => `<h1>${w.champ ? `${w.brave ? "Caiu para você: " : ""}${esc(cname(w.champ))}` : "Carregando a Arena"}</h1><p class="dim" style="margin-top:6px">${w.champ ? "Dá para ler a build enquanto a partida carrega." : "Esperando o LoL contar qual é o seu campeão."}</p>${w.champ ? `${sentBox(w, w.champ, "ARENA", null, n)}${arenaSheet(w.sheet)}` : w.brave ? braveBox(n) : ""}`;
const idle = n => n.waits ? arenaWait(n) : `<h1>${{ Matchmaking: "Procurando partida", ReadyCheck: "Partida encontrada", Lobby: "No saguão", GameStart: "Carregando a partida", InProgress: "Partida em andamento", EndOfGame: "Partida encerrada", WaitingForStats: "Partida encerrada", PreEndOfGame: "Partida encerrada" }[n.phase] || "Nada acontecendo agora"}</h1>
  <div class="empty"><p>${n.phase === "InProgress" ? "Esperando o jogo liberar os dados da partida." : n.phase ? "Quando a seleção de campeões abrir, banimentos e picks aparecem aqui sozinhos." : "Abra o cliente do LoL. Na seleção de campeões, banimentos e picks aparecem aqui sozinhos."}</p>
  ${n.sent && !n.sent.errors.length ? `<p>${esc(sentText(n.sent))}</p>` : ""}<a class="btn" href="#draft">Treinar no simulador</a></div>${pairBox(n.pair)}`;
const sentBox = (d, champ, role, foe, n) => {
  const s = n.sent && n.sent.champ === champ ? n.sent : null;
  return `<div class="empty" style="margin:18px 0">${s ? `<p>${esc(sentText(s))}</p>` : `<p>${S.config.auto_build ? "Enviando a build." : "O envio automático está desligado em Ajustes."}</p>`}
    <div class="row"><button class="btn main" data-send="${champ}" data-role="${role}" data-foe="${foe || ""}">${s ? "Enviar de novo" : "Enviar para o jogo"}</button><span class="help">Na loja, dentro da partida, procure o conjunto &quot;Nome Banido&quot;.</span></div></div>`;
};
// na lista de picks: o clique mostra o campeão para o time. Quem confirma é o botão fixo lá em cima
const takeBtn = (d, id) => !d.turn ? "" : id === d.hover ? '<span class="tag">Escolhido</span>' : d.free?.length && !d.free.includes(id) ? '<span class="dim">Não está na sua conta</span>' : `<button class="btn main" data-pick="${id}">Escolher</button>`;
function inDraft(n) {
  const d = n.draft, faces = (l, t) => `<div><p class="dim">${t}</p><div class="row" style="gap:5px;margin-top:5px">${l.map(c => champ(c, 30)).join("") || '<span class="dim">ninguém ainda</span>'}</div></div>`;
  if (d.other) return outBox(d);
  if (d.loose) return looseDraft(d);
  if (d.arena) return `<h1>Seleção da Arena</h1><p class="dim" style="margin-top:6px">${d.champ ? "O que comprar, quais prismáticos rendem e o tier de cada carta." : d.brave ? "Você vai de Bravura." : "Mostre ou confirme um campeão, e a build da Arena aparece aqui."}</p>${d.brave ? braveBox(n) : ""}${d.champ ? `${sentBox(d, d.champ, "ARENA", null, n)}${arenaSheet(d.sheet)}` : ""}`;
  if (d.aram) return `<h1>Seleção de ARAM</h1><p class="dim" style="margin-top:6px">O seu campeão e os do banco, do mais forte para o mais fraco neste modo.</p>
    <ul class="bench">${(d.bench_power || []).map(b => `<li class="panel ${b.mine ? "mine" : ""}">${champ(b.champ, 54)}<b>${esc(cname(b.champ))}</b><span class="num ${b.wr >= .51 ? "up" : b.wr && b.wr < .49 ? "down" : ""}">${b.wr ? pct(b.wr) : "sem dado"}</span><small>${b.mine ? "com você" : "no banco"}</small>${b.mine ? "" : `<button class="btn" data-grab="${b.champ}">Pegar</button>`}</li>`).join("")}</ul>
    ${d.hover ? sentBox(d, d.hover, "ARAM", null, n) : ""}${spellBar(d)}<p style="margin-top:16px"><a class="btn" href="#escolher/aram" data-aram="${d.hover}">Ver as builds de ${esc(cname(d.hover))}</a></p>`;
  const first = d.to_ban && d.ban_ideas.length;
  return `<h1>${d.locked ? `${esc(cname(d.locked))} confirmado` : first ? "Hora de banir" : "Melhores picks para esta partida"}</h1>
    <p class="dim" style="margin-top:6px">Você joga ${AT[d.role]}${d.guessed_role ? " (o cliente não informou a rota, então este é o palpite do app)" : ""}${d.foe ? `. Rival provável: ${esc(cname(d.foe))}.` : ". O rival da sua rota ainda não apareceu."}</p>
    ${d.error ? `<p class="down" style="margin-top:12px">${esc(d.error)}</p>` : ""}${d.turn && !d.locked ? '<div id="lockslot"></div>' : ""}
    <div class="table">${seatsBox(d.seats)}<section class="aside">${faces(d.bans, "Banidos")}${d.spells?.every(Boolean) ? `<div><p class="dim">Seus feitiços</p><div style="margin-top:6px">${keysBox(d.spells)}</div></div>` : ""}</section></div>
    ${d.locked ? `${briefBox(d.brief, n.ai)}<p class="said">${n.sent && n.sent.champ === d.locked ? esc(sentText(n.sent)) : S.config.auto_build ? "Enviando a build padrão." : "O envio automático está desligado em Ajustes. Escolha uma e importe."}</p><div id="bpslot" class="panel bpslot"></div><div class="cols"><div class="stack">${duelBox(d.duel)}${spareBox(d.spare)}${planBox(d.plan, d.brief)}${curveBox(d.plan?.curve)}${notesBox(d.plan?.notes)}</div><div class="stack">${chanceBox(d.chance)}${edgeBox(d.chance)}${mixBox(d.teams?.ours, d.teams?.theirs)}${pairsBox(d.teams)}</div></div>`
    : `<div class="cols" style="margin-top:16px"><div>${first ? bansBox(d.ban_ideas, "Banimentos que mais ajudam você", '<p class="help">Considera quanto cada um atrapalha os seus campeões e a chance de ele aparecer contra você. Quem o seu time já mostrou fica de fora.</p>', d.ban?.now ? b => `<button class="btn main" data-ban="${b.champ}">Banir</button>` : undefined) + '<h2 style="margin:22px 0 10px">Seus melhores picks</h2>' : ""}
      <div class="bar whobar">${seg("who", { meus: "Meus campeões", todos: "Qualquer campeão" }, anyPick ? "todos" : "meus")}${eloPick()}${S.config.ai && !n.ai?.pick ? '<button class="btn" data-advise>Pedir a opinião da IA</button>' : ""}</div>
      ${adviceBox(n.ai?.pick, id => takeBtn(d, id))}${d.busy ? '<p class="dim" style="margin-bottom:12px" role="status">Refazendo a conta com quem está na mesa agora.</p>' : ""}
      ${anyPick ? `<p class="dim" style="margin-bottom:12px">Os mais fortes para esta partida, sem contar se você já joga com eles.</p>` : d.from_pool ? "" : `<p style="margin-bottom:12px">Nenhum campeão que você joga nessa rota está livre. Estes são os mais fortes dela.</p>`}
      <ol class="picks">${(anyPick ? d.any : d.picks).map(c => pickCard({ ...c, on: d.turn && c.champ === d.hover }, takeBtn(d, c.champ) + `<button class="btn" data-send="${c.champ}" data-role="${d.role}" data-foe="${d.foe || ""}">Enviar build</button>`)).join("")}</ol></div>
      <div class="stack">${duelBox(d.duel)}${chanceBox(d.chance, "O draft até aqui")}${edgeBox(d.chance)}${mixBox(d.teams?.ours, d.teams?.theirs)}${pairsBox(d.teams)}</div></div>`}`;
}
const TONE = { forte: "up", fraco: "down", info: "dim" };
function scoutBox(s) {
  if (!s || !s.state || s.list.length === 1 && s.list[0].me) return "";       // treino sozinho: não há quem olhar
  if (!s.list.length) return s.state === "falhou" ? `<section class="panel"><h2>Raio-X dos jogadores</h2><p class="dim">O cliente do LoL não liberou os perfis desta partida.</p></section>` : `<section class="panel"><h2>Raio-X dos jogadores</h2><p class="dim">Lendo os perfis. Leva alguns segundos.</p></section>`;
  const row = p => `<li>${champ(p.champ, 40)}<span><b>${p.name ? esc(p.name) : "Nome escondido"}${p.me ? " (você)" : ""}</b><small>${p.rank ? esc(rankName({ tier: p.rank.tier, rank: p.rank.div })) : p.name && !p.me ? "Sem elo na solo/duo" : ""}${p.n ? `, ${p.wins} vitórias nas últimas ${p.n}` : ""}</small>
    ${p.tags.length ? `<span class="chips">${p.tags.map(([t, k]) => `<em class="${TONE[k]}">${esc(t)}</em>`).join("")}</span>` : ""}</span></li>`;
  return `<section class="panel"><h2>Raio-X dos jogadores</h2><div class="two">${[[true, "Seu time"], [false, "Eles"]].map(([o, t]) => `<div><h3 class="${o ? "up" : "down"}">${t}</h3><ul class="scout">${s.list.filter(p => p.ours === o).map(row).join("")}</ul></div>`).join("")}</div>
    <p class="help">Aparece só depois que a partida abre, com o que o seu cliente mostra de cada perfil. Quem escondeu o nome fica de fora.</p></section>`;
}
function inGame(n) {
  const { farm: f, gold: g, t, rows, objs: o, damage: dm, skill, item: it } = n.hud, tone = v => v < 0 ? "down" : v > 0 ? "up" : "", m = n.game || {};
  const left = x => x <= t ? "no mapa" : clock(x - t);
  const top = f && Math.max(f.goal * 1.25, f.cs, 1), off = f && Math.abs(f.diff) < 2 ? "" : f?.diff < 0 ? "down" : "up";
  const farm = f && `<section><h2>Farm</h2><p class="huge num ${off}">${f.diff ? sign(f.diff) : "0"}</p><p class="num">${off ? (f.diff < 0 ? "abaixo da meta" : "acima da meta") : "na meta"}, ${f.exact ? "" : "~"}${f.cs} de ${f.goal}</p>
      <div class="goal ${off}" role="img" aria-label="${f.cs} de farm, com meta de ${f.goal}"><i style="width:${(f.cs / top * 100).toFixed(1)}%"></i><b style="left:${(f.goal / top * 100).toFixed(1)}%"></b></div>
      <p class="num">${nf(f.pm, 1)} por minuto</p>
      <p class="help">A meta é ${{ "sua meta": "a que você escolheu", "seus rivais": "a média dos seus rivais de rota nesse minuto", "seu ritmo normal": "o seu próprio ritmo nesse minuto, que já é melhor que o dos seus rivais", "meta padrão": "um valor padrão, até haver partidas suas suficientes" }[f.source]}. O jogo só informa o farm de 10 em 10, então o resto é estimativa.</p></section>`;
  const reach = Math.max(5000, Math.abs(g?.team || 0) * 1.1);
  const gold = !g ? "" : `<section><h2>Ouro em itens</h2><p class="huge num ${tone(g.team)}">${g.team ? sign(g.team) : "0"}</p><p class="num">${g.team > 0 ? "seu time na frente" : g.team < 0 ? "seu time atrás" : "times iguais"}, ${nf(g.ours)} contra ${nf(g.theirs)}</p>
      <div class="pull" role="img" aria-label="Diferença de ouro em itens: ${sign(g.team)}"><i class="${g.team < 0 ? "l" : "r"}" style="width:${(Math.abs(g.team) / reach * 50).toFixed(1)}%"></i></div>
      ${rows.length ? `<table class="lanes">${rows.map(r => `<tr class="${r.me ? "me" : ""}"><td>${champ(r.a, 26)}<td class="num">${nf(r.worth[0])}<td class="num ${tone(r.d)}">${r.d ? sign(r.d) : "0"}<td class="num">${nf(r.worth[1])}<td>${champ(r.b, 26)}</tr>`).join("")}</table>` : ""}<p class="help">Soma do preço dos itens no placar. O ouro que o inimigo ainda não gastou o jogo não mostra a ninguém.</p></section>`;
  const next = skill || it ? `<section class="panel"><h2>Seu próximo passo</h2><div class="row" style="gap:22px">${skill ? `<span class="row"><b class="keycap ${skill.free ? "on" : ""}">${skill.key}</b><span>Próximo ponto<small class="dim" style="display:block">${skill.order.length ? "Maximize " + skill.order.join(", ") : ""}</small></span></span>` : ""}
        ${it ? it.list.map(i => `<span class="row">${icon(i.id, 44)}<span>${esc(i.name)}<small class="dim" style="display:block">${i.miss ? `faltam ${nf(i.miss)} de ouro` : "já dá para comprar"}</small></span></span>`).join("") : ""}</div></section>` : "";
  const mix = dm ? mixBox(dm.ours, dm.theirs, { hold: dm.hold }) : "";
  const objs = o ? `<section class="panel"><h2>Objetivos</h2>${o.buff ? `<p class="buff ${o.buff.ours ? "up" : "down"}"><b>${esc(o.buff.name)} ${o.buff.ours ? "de vocês" : "deles"}</b> por mais ${clock(o.buff.until - t)}, ${o.buff.holders} com o bônus</p>` : ""}<ul class="mini one">${o.next.map(x => `<li><span><b>${esc(x.name)}</b></span><span class="num">${left(x.at)}</span></li>`).join("")}${o.down.map(x => `<li><span class="dim">${esc(x.name)} volta</span><span class="num dim">${clock(x.at - t)}</span></li>`).join("")}${o.drakes ? `<li><span class="dim">Dragões</span><span class="num">${o.drakes[0]} a ${o.drakes[1]}</span></li>` : ""}</ul></section>` : "";
  const head = BASE ? "" : `<h1>${n.hud.mode === "CLASSIC" ? "Partida" : esc(n.hud.name)} em andamento, ${clock(t)}</h1><p class="dim" style="margin-top:6px">Os mesmos números dos painéis, para quem usa uma segunda tela.</p>`;
  if (n.hud.arena) return `${head}<div class="stack" style="margin-top:16px">${next}${m.arena ? arenaSheet(m.arena) : ""}</div>`;
  if (!n.hud.rift) return `${head}${soreBox(n.hud.tilt)}${m.error ? `<p class="down" style="margin-top:12px">${esc(m.error)}</p>` : ""}${briefBox(m.brief)}<div class="big"><div class="stack">${next}${gold}</div><div class="stack">${objs}${mix}</div></div>
    <div class="cols" style="margin-top:16px"><div class="stack">${madeBox(m.made)}</div><div class="stack">${spareBox(m.spare)}${m.needs ? answersBox(m.answers, m.needs) : ""}</div></div>
    ${m.aram ? `<div style="margin-top:16px">${aramSheet(m.aram)}</div>` : ""}<div style="margin-top:16px">${scoutBox(n.scout)}</div>`;
  const side = objs + mix, drill = m.drill ? drillBox(m.combos, m.champ) : "";                    // sem placar de ouro, que é o caso do treino, os objetivos sobem para o lado do farm
  return `${head}${soreBox(n.hud.tilt)}${m.error ? `<p class="down" style="margin-top:12px">${esc(m.error)}</p>` : ""}${drill ? `<div style="margin-top:16px">${drill}</div>` : ""}${m.seats && (!m.drill || Object.keys(m.theirs || {}).length) ? `<div class="table">${seatsBox(m.seats)}</div>` : ""}${briefBox(m.brief, n.ai, n.hud.level)}<div class="big"><div class="stack">${farm || ""}${next}</div>${gold || `<div class="stack">${side}</div>`}</div>
    <div class="cols" style="margin-top:16px"><div class="stack">${duelBox(m.duel)}${spareBox(m.spare)}${m.needs ? answersBox(m.answers, m.needs) : ""}${m.plan ? planBox(m.plan, m.brief) + curveBox(m.plan.curve) : ""}</div>
      <div class="stack">${gold ? side : ""}${m.chance ? chanceBox(m.chance, "Como o draft saiu") + edgeBox(m.chance) : ""}${pairsBox(m.teams)}${m.plan ? notesBox(m.plan.notes) : ""}</div></div>
    ${m.champ && m.role ? '<div id="bpslot" class="panel bpslot"></div>' : ""}
    <div style="margin-top:16px">${scoutBox(n.scout)}</div>`;
}

// ---------- partidas ----------
/** A nota da partida e o lugar entre os dez. */
const markOf = g => g.note == null ? "" : `<b class="${noteTone(g.note)}">${note1(g.note)}</b><small class="${g.best ? "crown" : ""}">${g.best === "campo" ? "melhor em campo" : g.best ? "melhor do time" : `${g.place}º ${(g.of || 10) === 10 ? "dos dez" : `de ${g.of}`}`}</small>`;
const gameRow = g => `<a class="game ${g.win ? "win" : "loss"}" href="#partida/${g.id}">
    <span class="vs">${champ(g.champ, 46)}${g.opp ? champ(g.opp, 26) : ""}</span>
    <span><b class="${g.win ? "up" : "down"}">${g.win ? "Vitória" : "Derrota"}</b><small>${esc(cname(g.champ))}<i class="since">, ${ago(g.ts)}</i></small>${g.label ? modeOf(g.label) : ""}</span>
    <span class="num"><b>${g.kda.join(" / ")}</b><small>${nf((g.kda[0] + g.kda[2]) / Math.max(1, g.kda[1]), 1)} de KDA</small></span>
    <span class="num farm"><b>${g.cs}</b><small>${nf(g.cs / g.duration * 60, 1)} por min</small></span>
    <span class="bag">${g.items.map(i => i ? icon(i, 28) : '<span class="pic" style="--s:28px"></span>').join("")}</span>
    <span class="err">${esc(g.top || "Nada grave nesta")}${g.high ? `<small class="best">${esc(g.high)}</small>` : ""}${g.live ? `<small>${filmed(g.id) ? "com vídeo" : "acompanhada ao vivo"}</small>` : ""}</span>
    <span class="num mark">${markOf(g)}</span>
    <span class="dim ago">${ago(g.ts)}${g.label ? `<small>${esc(g.label)}</small>` : ""}</span></a>`;
const noGames = () => `<div class="empty"><h2>Nenhuma partida ainda</h2><p>${S.client_open ? "O cliente está aberto. Se ele acabou de abrir, aguarde alguns segundos." : "Abra o cliente do LoL e faça login. O Nome Banido o encontra sozinho, busca o seu histórico e analisa partida por partida."}</p>${S.jobs.sync.error ? `<p class="down">${esc(S.jobs.sync.error)}</p>` : ""}<button class="btn main" id="pull">Procurar agora</button></div>`;
const wirePull = () => { if ($("#pull")) $("#pull").onclick = async () => { await api("/api/sync", {}); refresh(); }; };
// ---------- início ----------
async function viewHome() {
  const [l, v, k, hs, y] = await Promise.all([api("/api/matches"), api("/api/style"), api("/api/macro"), api("/api/highlights?last=10"), api("/api/year").catch(() => null), loadFilm()]), top = hs.find(h => filmOf(boardClip(h))) || hs[0]; main.onclick = null;
  if (!l.length) {                                            // quem só joga ARAM ou normal ainda tem ano e duplas para ver
    main.innerHTML = `<h1>Início</h1>${y?.n ? '<div class="note" style="margin-top:16px"><p>Nenhuma ranqueada para o coach analisar ainda. As partidas dos outros modos estão em <a href="#partidas">Partidas</a>, e já contam aqui embaixo.</p></div>' : noGames()}${y?.n ? `<div class="pair">${yearBox(y)}${matesBox(y)}</div>` : ""}`;
    if (!y?.n) wirePull(); return;
  }
  const rank = S.rank.find(r => r.queueType === "RANKED_SOLO_5x5"), by = {}, e = v.errors[0], n = v.reviewed;
  l.forEach(g => { const c = by[g.champ] ||= { id: g.champ, n: 0, w: 0, k: [0, 0, 0] }; c.n++; c.w += g.win; g.kda.forEach((x, i) => c.k[i] += x); });
  const pool = Object.values(by).sort((a, b) => b.n - a.n).slice(0, 5), kda = k => nf((k[0] + k[2]) / Math.max(1, k[1]), 1);
  main.innerHTML = `${coverBox(l, rank)}${S.film?.able && S.film.on && !S.config.film_told && !BASE ? `<div class="note" id="told"><p>As suas partidas são filmadas, agora em todos os modos: só a janela e o som do LoL. Discord, música e microfone ficam de fora, e fica tudo no seu PC. No fim sobram os clipes dos highlights e, nas filas que o coach analisa, os dos erros. O resto é apagado.</p><span class="row"><button class="btn main" data-told="1">Combinado</button><a class="btn" href="#ajustes">Escolher os modos</a><button class="btn" data-told="">Não filmar</button></span></div>` : ""}${tiltBox(S.tilt)}
    <div class="cols home"><div class="stack"><section class="panel"><div class="headline"><h2>Últimas partidas</h2><a href="#partidas">Ver todas</a></div><div class="games short" style="margin:0">${l.slice(0, 6).map(gameRow).join("")}</div></section>
        <section class="panel elo" id="elo" hidden></section>
        ${top ? `<section class="panel"><div class="headline"><h2>Sua melhor jogada recente</h2><a href="#highlights">Ver todas</a></div><div class="lastbest">${clipBox(boardClip(top))}<div><h3>${esc(top.title)}</h3><p class="dim">${esc(top.text)}</p><small class="dim">${esc(cname(top.champ))}, ${esc(top.mode_name)}, ${ago(top.ts)}</small></div></div></section>` : ""}
        ${e ? `<section class="panel"><h2>O que mais custa caro</h2><h3>${esc(e.title)}</h3><p class="dim" style="margin:4px 0 10px">Aconteceu em ${e.hits.length} das últimas ${n} partidas${e.cost ? `, e custou uns ${nf(e.cost)} de ouro somando todas` : ""}.</p>
          <div class="reel" role="img" aria-label="${e.hits.length} de ${n} partidas">${Array.from({ length: n }, (_, i) => `<i class="${e.hits.includes(n - 1 - i) ? "hit" : ""}"></i>`).join("")}</div><p style="margin-top:12px">${esc(e.drill)}</p></section>` : ""}</div>
      <div class="stack">${yearBox(y)}${matesBox(y)}
        <section class="panel"><div class="headline"><h2>Seus campeões</h2><a href="#escolher">Encontrar outro</a></div><ul class="mini">${pool.map(c => `<li>${champ(c.id, 40)}<span><b>${esc(cname(c.id))}</b><small>${games(c.n)}</small></span><span class="num"><b>${nf(c.w / c.n * 100)}%</b><small>${kda(c.k)} de KDA</small></span></li>`).join("")}</ul></section>
        ${k.top?.length ? `<section class="panel"><div class="headline"><h2>${k.focus ? "Em treino" : "Treinar primeiro"}</h2><a href="#coach">Abrir o coach</a></div>${k.focus ? `<h3>${esc(k.focus.title)}</h3><p class="dim" style="margin:4px 0 10px">${k.focus.games.length ? `Na meta em ${k.focus.games.filter(g => g[1]).length} de ${k.focus.games.length} partidas desde que você começou.` : "A próxima partida já conta."}</p>` : `<ol class="top3">${k.top.map(t => `<li>${esc(t.title)}</li>`).join("")}</ol>`}</section>` : ""}
</div></div>`;
  wireClips(); eloBox();
  main.onclick = async e => {
    const b = e.target.closest("[data-told]"); if (!b) return;
    try { await api("/api/settings", { film_told: true, ...(b.dataset.told ? {} : { film: false }) }); $("#told").remove(); S = await api("/api/state"); if (!b.dataset.told) toast("Certo, sem filmagem. Dá para ligar em Ajustes."); } catch (x) { toast(x.message); }
  };
}

// ---------- estilo ----------
let styleRole = "";
async function viewStyle(sub) {
  if (sub === "quiz") return viewQuiz();
  const v = await api("/api/style" + (styleRole ? "?role=" + styleRole : ""));
  const max = Math.max(1, ...Object.values(v.vec).map(Math.abs));
  main.innerHTML = `<div class="headline" style="margin:0"><h1>Como você joga</h1><a class="btn" href="#estilo/quiz">Fazer o quiz de estilo</a></div><p class="dim">Comparado com quem joga na mesma rota nas suas partidas. ${v.games ? `Conta de ${games(v.games)}, com os mais recentes pesando mais.` : ""}</p>
    <div class="bar"><div class="field"><span>Rota</span>${seg("srole", { "": "Todas", ...ROLES_UI }, styleRole)}</div></div>
    ${v.asked && !v.role && v.games ? `<p>Você tem menos de 5 jogos nessa rota, então esta é a média de todas.</p>` : ""}
    ${v.games ? "" : `<div class="empty"><h2>Ainda não há partidas suas</h2><p>Mesmo assim, você pode dizer abaixo como quer jogar. A recomendação já usa isso.</p></div>`}
    <div class="review"><section>
      <div class="traits"><div class="trait top"><span></span><span>Menos que a média à esquerda, mais à direita</span><span>Quero jogar menos ou mais assim</span></div>
      ${Object.entries(v.vec).map(([k, x]) => `<div class="trait"><span>${D.dims[k]}</span><div class="axis" title="${nf(x, 2)} desvios da média"><i class="${x < 0 ? "l" : "r"}" style="width:${(Math.abs(x) / max * 38).toFixed(1)}%;--c:var(--${x < 0 ? "down" : "up"})"></i><span class="num" style="${x < 0 ? "right" : "left"}:${(50 + Math.abs(x) / max * 38).toFixed(1)}%">${Math.abs(x) < .05 ? "" : x < 0 ? "−" : "+"}${nf(Math.abs(x), 1)}</span></div>
        <input type="range" min="-2" max="2" step="0.5" value="${v.prefs[k] || 0}" data-pref="${k}" aria-label="Querer mais ou menos: ${D.dims[k]}"></div>`).join("")}</div>
      <div class="row" style="margin-top:16px"><button class="btn main" id="saveprefs">Salvar preferências</button><p class="help">Na recomendação, o seu histórico pesa 65% e o que você quer, 35%.</p></div>
    </section><section>${v.pool.length ? `<h2 style="margin-bottom:10px">Seus campeões</h2><table><thead><tr><th>Campeão<th>Jogos<th>Vitórias</tr></thead><tbody>${v.pool.slice(0, 8).map(p => `<tr><td><span class="item">${champ(p.champ, 32)}${esc(cname(p.champ))}</span><td>${p.n}<td>${p.w}</tr>`).join("")}</tbody></table>` : ""}
    </section></div>`;
  main.onclick = e => { const b = e.target.closest('[data-seg="srole"] button'); if (b) { styleRole = b.dataset.v; viewStyle(); } };
  $("#saveprefs").onclick = async () => {
    const prefs = {}; document.querySelectorAll("[data-pref]").forEach(i => { if (+i.value) prefs[i.dataset.pref] = +i.value; });
    try { await api("/api/settings", { prefs }); toast("Preferências salvas. A nota dos campeões já usa isso."); } catch (x) { toast(x.message); }
  };
}

// ---------- ajustes ----------
const AUTO_NAME = { medida: "Sob medida (acompanha o time deles)", ia: "Da IA (até ela responder, vai a sob medida)", popular: "Mais jogada contra o rival da rota", vence: "Maior vitória contra o rival da rota", elo: "Mais popular no meu elo", mestre: "Mais popular do Mestre para cima" };
// os mesmos nomes do menu que aparece no jogo com o Tab apertado
const PANELS = [["brief", "Resumo", "como jogar a rota, ou a luta nos modos sem rota, e no treino os combos do campeão"], ["tilt", "Aviso de tilt", "quando você fica 1/todos"], ["cards", "Tier das cartas", "em cima de cada carta, na hora de escolher"], ["farm", "Farm", "o seu contra a meta"], ["gold", "Ouro", "seu time contra o deles, em itens"], ["lane", "Sua rota", "você contra o rival"], ["plan", "Próximo passo", "habilidade e item"], ["kit", "Sua build", "os seis itens e as respostas prontas"],
  ["objs", "Objetivos", "dragão, Barão e quem está com o bônus"], ["rows", "Rota por rota", "ouro em itens de cada dupla, num painel à parte"], ["dmg", "Dano deles", "físico ou mágico"], ["foes", "Feitiços deles", "tempo de recarga de tabela"], ["focus", "Seu treino", "o que você escolheu treinar no Coach"],
  ["pace", "Seu ritmo", "farm, ouro, lutas e visão contra o seu elo"], ["heal", "Cura deles", "quem se cura lá e quem corta aqui"],
  ["up", "Habilidade a subir", "uma moldura no botão, quando você tem ponto"], ["goal", "Falta para o item", "em cima do seu ouro"], ["board", "Ouro no placar", "a diferença de cada rota, dentro do placar do Tab"], ["xray", "Raio-X", "na carta de cada um, enquanto a partida carrega"]];
const DOCKED = { cards: "Ligado, na hora de escolher", up: "Ligado, na barra do jogo", goal: "Ligado, na barra do jogo", board: "Ligado, no placar do Tab", xray: "Ligado, no carregamento" };          // estes não são painel: ficam presos na tela do jogo

const ALONE = { brief: "No carregamento e até os 3 minutos", tilt: "Ligado, enquanto você está morto", farm: "Só quando sai do normal", gold: "Só quando sai do normal" };      // os que sabem aparecer sozinhos
const BLINK = [[0, "Desligado"], [15, "A cada 15 segundos"], [20, "A cada 20 segundos"], [30, "A cada 30 segundos"], [45, "A cada 45 segundos"], [60, "A cada minuto"], [90, "A cada minuto e meio"]];

async function viewSettings() {
  const c = S.config, dis = S.demo ? "disabled" : "", aiAuto = c.ai_auto ?? c.ai !== "Claude"; main.onclick = null;
  main.innerHTML = `<h1>Ajustes</h1><div class="review"><form id="f">
    <fieldset ${dis}><legend>Suas partidas</legend>
      <p class="help">Não precisa de chave nem de Riot ID. Com o cliente do LoL aberto e conectado, o Nome Banido lê o seu perfil e o seu histórico direto dele.</p>
      <div class="checks">${[[420, "Solo/duo"], [440, "Flex"], [400, "Normal"]].map(([v, n]) => `<label><input type="checkbox" name="queues" value="${v}" ${c.queues.includes(v) ? "checked" : ""}> ${n}</label>`).join("")}</div>
      <p class="help">São as filas que o coach analisa e que contam nas suas médias. A tela Partidas mostra todas, de qualquer modo.</p>
      <label class="field"><span>Quantas partidas buscar</span><input type="number" name="my_matches" min="5" max="100" value="${c.my_matches}"></label>
      <label class="field"><span>Pasta do LoL</span><input name="lol_dir" value="${esc(c.lol_dir)}" placeholder="Só se o app não encontrar sozinho" autocomplete="off" spellcheck="false"></label></fieldset>
    <fieldset><legend>Coach</legend>
      <label class="field"><span>Quão minucioso</span><select name="coach_level">${Object.entries(LEVEL).map(([k, t]) => `<option value="${k}" ${+k === c.coach_level ? "selected" : ""}>${t}: ${low(LEVEL_SAY[k])}</option>`).join("")}</select></label>
      <p class="help">Vale para a análise de cada partida e para o tamanho do que a IA escreve. Dá para trocar na própria partida.</p></fieldset>
    <fieldset><legend>Dentro do jogo</legend>
      <div class="checks"><label><input type="checkbox" name="auto_build" ${c.auto_build ? "checked" : ""}> Enviar runas e itens quando eu confirmar o campeão</label><label><input type="checkbox" name="send_spells" ${c.send_spells ? "checked" : ""}> Trocar também os feitiços</label></div>
      <label class="field"><span>Qual build é enviada sozinha</span><select name="auto_pick">${Object.entries(AUTO_NAME).map(([k, t]) => `<option value="${k}" ${k === c.auto_pick ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <p class="help">Vale para quando você confirma o campeão sem escolher uma build. Se você importar outra, ela não é substituída. O Flash fica sempre na tecla que você costuma usar.</p>
      <div class="checks"><label><input type="checkbox" name="hud_picks" ${c.hud_picks ? "checked" : ""}> Painel de picks durante a seleção</label><label><input type="checkbox" name="hud_builds" ${c.hud_builds ? "checked" : ""}> Painel de builds ao confirmar o campeão</label><label><input type="checkbox" name="scout" ${c.scout ? "checked" : ""}> Raio-X dos jogadores quando a partida abre</label><label><input type="checkbox" name="open_review" ${c.open_review ? "checked" : ""}> Abrir a análise sozinha quando a partida acabar</label></div>
      <label class="field"><span>Aviso de pausa quando a partida acaba<small>um cronômetro por cima do cliente do LoL, para você não emendar outra na hora. Só avisa: não mexe na fila</small></span><select name="rest">${[["sempre", "Depois de toda partida: 5 minutos, ou 15 se foi ruim"], ["ruim", "Só quando eu perder ou ficar 1/todos: 15 minutos"], ["nao", "Desligado"]].map(([k, t]) => `<option value="${k}" ${k === c.rest ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label class="field"><span>Meta de farm por minuto (com 0, vale o seu ritmo normal ou o dos rivais, o que for maior)</span><input name="farm_goal" inputmode="decimal" value="${String(c.farm_goal).replace(".", ",")}"></label></fieldset>
    <fieldset><legend>Painéis da partida</legend>
      <p class="help">Na partida, segure Tab para soltar os painéis: arraste para mover e clique no × para tirar. O botão Painéis, no alto da tela, abre a lista para colocar de volta, e também sai do lugar. Farm e ouro sabem aparecer sozinhos: 5 de farm acima ou abaixo da meta, mil de ouro entre os times ou 500 contra o seu rival.</p>
      <label class="field"><span>Transparência do fundo<small>o texto continua firme. Para ver o efeito na hora, clique em Escolher onde ficam e mexa aqui</small></span><span class="slide"><input type="range" name="hud_glass" min="0" max="90" step="2" value="${c.hud_glass}"><output class="num">${c.hud_glass}%</output></span></label>
      <label class="field"><span>Tamanho<small>de 70% a 150%, letras e ícones juntos. Vale também para os painéis da seleção</small></span><span class="slide"><input type="range" name="hud_size" min="70" max="150" step="5" value="${c.hud_size}"><output class="num">${c.hud_size}%</output></span></label>
      <label class="field"><span>Desenho do tier<small>em cima das cartas do jogo e nas listas do app</small></span><select name="tier_look">${TIER_LOOK.map(([k, t]) => `<option value="${k}" ${k === c.tier_look ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <div class="when">${PANELS.map(([k, l, more]) => `<label class="field"><span>${l}<small>${more}</small></span><select name="hud_${k}">${[...(ALONE[k] ? [["auto", ALONE[k]]] : []), ...(k === "tilt" ? [] : DOCKED[k] ? [["sempre", DOCKED[k]]] : [["sempre", "Sempre na tela"], ["tab", "Só com Tab apertado"]]), ["nao", "Desligado"]].map(([v, t]) => `<option value="${v}" ${v === c["hud_" + k] ? "selected" : ""}>${t}</option>`).join("")}</select></label>`).join("")}
        <label class="field"><span>Minimapa piscando<small>uma moldura acende em volta dele, para você não esquecer de olhar</small></span><select name="map_blink">${BLINK.map(([v, t]) => `<option value="${v}" ${v === Math.max(0, c.map_blink) ? "selected" : ""}>${t}</option>`).join("")}</select></label></div>
      <p class="help">O lugar e o tamanho do minimapa saem das opções do próprio jogo. Se a moldura não cair certinho em cima dele, segure Tab, arraste e puxe pelo canto dourado.</p></fieldset>
    <fieldset ${dis}><legend>Clipes</legend>
      <div class="checks"><label><input type="checkbox" name="film" ${c.film ? "checked" : ""}> Filmar as minhas partidas e cortar os clipes sozinho</label></div>
      <p class="help">Grava só a janela do LoL, com a placa de vídeo. O microfone nunca é gravado. Quando a partida acaba, sobram os highlights, e nas filas que o coach analisa também os seus erros. O resto é apagado. Fica tudo no seu PC. Se o jogo perder quadros, use a qualidade leve ou desligue.</p>
      <div class="field"><span>Modos que ele filma<small>desmarque os que você não quer. Modo novo da Riot já entra, em Outros modos</small></span><div class="checks" id="filmodes">${(S.film?.modes || []).map(([k, t]) => `<label><input type="checkbox" name="film_modes" value="${k}" ${(c.film_off || []).includes(k) ? "" : "checked"}> ${t}</label>`).join("")}</div>
        <div class="row" style="gap:14px"><button type="button" class="linkish" data-allmodes="1">Marcar todos</button><button type="button" class="linkish" data-allmodes="">Desmarcar todos</button></div></div>
      <div class="when"><label class="field"><span>Qualidade</span><select name="film_quality">${[["leve", "Leve: 720p, 30 quadros"], ["boa", "Boa: 1080p, 30 quadros"], ["alta", "Alta: 1080p, 60 quadros"]].map(([k, t]) => `<option value="${k}" ${k === c.film_quality ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="field"><span>Som</span><select name="film_sound">${[["jogo", "Só o do jogo"], ["tudo", "Tudo que toca no PC, com Discord e música"], ["nao", "Sem som"]].map(([k, t]) => `<option value="${k}" ${k === c.film_sound ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="field"><span>Espaço máximo por conta, em GB</span><input type="number" name="film_space" min="1" max="500" value="${c.film_space}"></label></div>
      <p class="help">Passou do espaço, saem primeiro os lances e os erros mais antigos, e depois os highlights mais fracos.</p></fieldset>
    <fieldset ${dis}><legend>Meta</legend>
      <label class="field"><span>Atualizar a cada quantas horas</span><input type="number" name="meta_hours" min="1" max="168" value="${c.meta_hours}"></label></fieldset>
    <fieldset ${dis}><legend>IA (opcional)</legend>
      <p class="help">A build sob medida e a análise das partidas já pensam sozinhas, sem chave nenhuma. Com uma chave, entra também um modelo de linguagem: ele opina sobre o campeão enquanto você escolhe, monta a build "Da IA" quando você confirma, refaz quando o time deles fecha e comenta a partida no fim.</p>
      ${[["gemini", "Chave do Gemini", "Tem cota gratuita"], ["claude", "Chave da API do Claude", "Cobrada por uso, à parte da assinatura do app"]].map(([k, l, hint]) => `<label class="field"><span>${l}</span><input name="${k}_key" type="password" autocomplete="off" placeholder="${c[`has_${k}_key`] ? "Já há uma salva. Cole outra para trocar" : hint}"></label>${c[`has_${k}_key`] ? `<button type="button" class="linkish" data-forget="${k}_key">Apagar a chave ${k === "gemini" ? "do Gemini" : "do Claude"}</button>` : ""}`).join("")}
      <div class="checks"><label><input type="checkbox" name="ai_auto" ${aiAuto ? "checked" : ""}> Deixar a IA entrar sozinha na seleção e no fim da partida</label></div>
      <p class="help">A do Gemini é gratuita em <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey</a>. No plano gratuito, o Google pode usar o que recebe para melhorar os produtos dele. Daqui saem só campeões, itens e números, nada da sua conta. Com as duas chaves, quem responde é o Claude, e como ele é cobrado por uso, só entra sozinho se você marcar a opção acima.</p></fieldset>
    <div class="stay"><button class="btn main">Salvar ajustes</button></div></form>
    <div class="side-col">
      <section><h2>Situação</h2><p style="margin:10px 0">Cliente do LoL: <b>${S.demo ? "de mentira" : S.client_open ? "conectado" : "fechado"}</b><br>${S.riot_id ? `Conta: <b>${esc(S.riot_id)}</b><br>` : ""}Partidas analisadas: <b>${S.mine}</b><br>${S.away?.length ? `Outras contas guardadas: ${S.away.map(([who, n]) => `<b>${esc(who)}</b> (${nf(n)} ${n === 1 ? "partida" : "partidas"})`).join(", ")}<br>` : ""}Versão: <b>${esc(S.app)}</b>${S.meta_at ? `<br>Meta atualizado: ${ago(S.meta_at * 1000)}` : ""}</p>
        ${[S.jobs.sync, S.jobs.meta].filter(j => j.error).map(j => `<p class="down" style="margin-bottom:10px">${esc(j.error)}</p>`).join("")}
        <div class="row"><button class="btn" id="sync" ${dis}>Buscar minhas partidas</button><button class="btn" id="meta" ${dis}>Atualizar o meta</button></div></section>
      <section><h2>No celular</h2><div id="fone" class="fone"></div></section>
      ${S.update.able ? `<section><h2>Atualização</h2><p id="upsay" style="margin:8px 0 10px">${UPDATE_SAY()}</p>
        <label class="field" style="margin-bottom:10px"><span>Quando sair versão nova</span><select id="upmode">${[["avisar", "Avisar aqui e esperar o meu clique"], ["sozinho", "Atualizar sozinho, fora de partida"], ["nao", "Não procurar"]].map(([k, t]) => `<option value="${k}" ${k === c.update ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <button class="btn" id="upgo">${["pronta", "marcada"].includes(S.update.state) ? "Atualizar agora" : "Procurar agora"}</button></section>` : ""}
      <section><h2>Abrir junto com o LoL</h2><p style="margin:8px 0 10px">${!S.together ? "Funciona no aplicativo instalado no Windows. Rodando pelo Python, não." : S.together.on && S.together.off ? "Está ligado aqui, mas desligado no Gerenciador de Tarefas do Windows, na aba de aplicativos de inicialização. Ligue lá para voltar a funcionar." : S.together.on ? "Ligado. Quando o cliente do LoL abre, o Nome Banido abre junto. Quem percebe isso é um vigia pequeno, que começa com o Windows e não pesa." : "Desligado. Ligando, um vigia pequeno começa com o Windows e abre o Nome Banido quando o cliente do LoL abrir."}</p>${S.together ? `<button class="btn" id="with">${S.together.on ? "Desligar" : "Ligar"}</button>` : ""}</section>
      <section><h2>Atalho</h2><p style="margin:10px 0">Cria um atalho na área de trabalho e no menu Iniciar. Depois, é só digitar "nome banido" na busca do Windows. ${S.windowed ? "Fechar esta janela fecha o app. Para jogar com ele aberto, é só minimizar." : ""}</p><button class="btn" id="lnk">Criar atalho</button></section>
      <section><h2>Painéis na tela</h2>${S.overlay.supported ? `<p style="margin:10px 0">${S.overlay.running ? "Prontos. Aparecem sozinhos na seleção e na partida." : "Ainda abrindo. Se isso não mudar em alguns segundos, reabra o app."}</p>
        <div class="row"><button class="btn" id="place">${S.overlay.edit ? "Pronto, travar no lugar" : "Escolher onde ficam"}</button><button class="btn" id="unplace">Voltar à posição padrão</button></div>` : `<p style="margin:10px 0">Só funcionam no Windows.</p>`}
        <p class="help" style="margin-top:8px">O LoL precisa estar em Sem borda ou Janela, nas opções de vídeo. Em tela cheia o Windows não desenha nada por cima.</p></section>
      <section><h2>Acompanhar ao vivo</h2><p style="margin-top:10px">Deixe o app aberto e jogue normalmente. Ele percebe a partida sozinho, anota vida, ouro e quem está vivo a cada 2 segundos e deixa a análise dos erros para o fim.</p>
        <p style="margin-top:8px" class="dim">${S.live.last ? `Última partida acompanhada: ${esc(S.live.last.champ)}, ${S.live.last.minutes} minutos.` : "Nenhuma partida desde que você abriu o app."}</p></section>
      <section><h2>Gravação da partida</h2><p style="margin:8px 0 10px">${!S.film?.able ? "Funciona no aplicativo instalado no Windows." : S.film.recording ? `Filmando agora, com ${S.film.how}.` : S.film.how ? `Pronta. Quem grava é ${S.film.how}${S.film.screen ? ", e neste PC ela pega o pedaço da tela onde o jogo está, só enquanto ele está na frente" : ""}. ${S.film.sound === "tudo" && c.film_sound === "jogo" ? "Este Windows não separa o som do jogo, então os clipes levam tudo que toca no PC. Se não quiser, escolha Sem som. " : ""}${S.film.clips ? `${S.film.clips === 1 ? "Um clipe ocupa" : `${nf(S.film.clips)} clipes ocupam`} ${S.film.used < 1e9 ? `${nf(Math.max(1, S.film.used / 1e6))} MB` : `${nf(S.film.used / 1e9, 1)} GB`}.` : ""}` : "Ainda não testada neste PC. Clique abaixo para ver se funciona antes de jogar."}</p>${S.film?.why ? `<p class="down" style="margin-bottom:10px">${esc(S.film.why)}</p>` : ""}
        ${S.film?.able ? '<button class="btn" id="filmtest">Testar a gravação</button><div id="filmout"></div>' : ""}</section>
      <section><h2>Clipes do replay</h2><div id="clipset"><p class="dim" style="margin-top:10px">Conferindo</p></div></section>
    </div></div>`;
  $("#f").onsubmit = async e => {
    e.preventDefault(); const f = new FormData(e.target), b = Object.fromEntries(f);
    if (!S.demo) b.queues = f.getAll("queues");
    delete b.ai_auto;
    if (!S.demo && f.has("ai_auto") !== aiAuto) b.ai_auto = f.has("ai_auto");       // sem mexer, segue o padrão de cada IA
    for (const k of ["auto_build", "send_spells", "hud_picks", "hud_builds", "scout", "open_review"]) b[k] = f.has(k);
    if (!S.demo) { const on = f.getAll("film_modes"); b.film = f.has("film"); b.film_off = (S.film?.modes || []).map(m => m[0]).filter(k => !on.includes(k)); }
    delete b.film_modes;
    if (b.film && b.film_off?.length && b.film_off.length === S.film.modes.length) return toast("Marque pelo menos um modo, ou desligue a filmagem.");
    try { await api("/api/settings", b); toast("Ajustes salvos."); await refresh(); viewSettings(); } catch (x) { toast(x.message); }
  };
  wirePhone();
  for (const x of document.querySelectorAll("[data-allmodes]")) x.onclick = () => document.querySelectorAll("#filmodes input").forEach(i => i.checked = !!x.dataset.allmodes);
  for (const k of ["hud_glass", "hud_size"]) {            // os dois valem na hora, para você ver o efeito nos painéis enquanto arrasta
    const box = $(`[name=${k}]`); let late;
    box.oninput = () => { box.nextElementSibling.textContent = box.value + "%"; clearTimeout(late); late = setTimeout(() => api("/api/settings", { [k]: +box.value }).then(() => S.config[k] = +box.value).catch(x => toast(x.message)), 250); };
  }
  const go = (id, p) => $(id).onclick = async () => { try { const r = await api(p, {}); toast(r.started ? "Começou. O andamento aparece no canto inferior." : "Isso já está em andamento."); refresh(); } catch (x) { toast(x.message); } };
  go("#sync", "/api/sync"); go("#meta", "/api/meta");
  for (const x of document.querySelectorAll("[data-forget]")) x.onclick = async () => { try { await api("/api/settings", { [x.dataset.forget]: null }); toast("Chave apagada."); await refresh(); viewSettings(); } catch (e) { toast(e.message); } };
  api("/api/clips").then(st => {
    const box = $("#clipset"); if (!box) return;
    box.innerHTML = !st.supported ? '<p style="margin-top:10px">Gravar e abrir replay só funciona no Windows.</p>' : `<p style="margin:10px 0">${st.ready ? "Ligado. Serve para tirar clipe de partida que não foi filmada, se ela for do patch atual." : st.ready === false ? "Para tirar clipe de partida que não foi filmada, o app abre o replay e grava dele. O LoL deixa um programa fazer isso, mas a opção vem desligada. Só vale para replay, e o arquivo original fica guardado." : "Ainda não achei o <code>game.cfg</code> do LoL. Confira a pasta do LoL acima."}</p>
      <div class="row">${st.ready === false ? '<button class="btn" id="replayon">Ligar</button>' : ""}<button class="btn" id="clipdir">Abrir a pasta dos vídeos</button></div>`;
    if ($("#replayon")) $("#replayon").onclick = async () => { try { await api("/api/clips/enable", {}); toast("Ligado. Vale a partir do próximo replay que você abrir."); viewSettings(); } catch (x) { toast(x.message); } };
    $("#clipdir").onclick = () => api("/api/clips/folder", {}).catch(x => toast(x.message));
  }).catch(() => {});
  if ($("#with")) $("#with").onclick = async () => { try { const r = await api("/api/together", { on: !S.together.on }); S.together = r.together; toast(S.together.on ? "Combinado. Na próxima vez que o LoL abrir, eu abro junto." : "Desligado. Agora só abro quando você mandar."); viewSettings(); } catch (x) { toast(x.message); } };
  if ($("#filmtest")) $("#filmtest").onclick = async e => {
    const b = e.target, out = $("#filmout"); b.disabled = true; b.textContent = "Gravando quatro segundos"; out.innerHTML = "";
    try { const r = await api("/api/film/test", {}); out.innerHTML = `<video src="${esc(r.url)}" controls loop playsinline></video><p class="help">Gravado com ${r.how}${r.loud ? ", com som" : ""}. ${r.sound === false ? "O som não entrou: o detalhe está em fita.log. " : r.sound && !r.loud ? "Não tinha nada tocando durante o teste, então ele saiu em silêncio. " : ""}${r.window ? "É a janela do LoL." : "O LoL está fechado, então o teste gravou o seu monitor principal. Este vídeo é só para você conferir."}</p>`; loud.play(loud.set($("video", out))); S = await api("/api/state"); } catch (x) { out.innerHTML = `<p class="down" style="margin-top:10px">${esc(x.message)}</p>`; }
    b.disabled = false; b.textContent = "Testar de novo";
  };
  if ($("#upgo")) {
    $("#upmode").onchange = async e => { try { await api("/api/settings", { update: e.target.value }); S.config.update = e.target.value; toast("Ajuste salvo."); } catch (x) { toast(x.message); } };
    $("#upgo").onclick = async e => {
      const b = e.target, go = S.update.state === "pronta" || S.update.state === "marcada"; b.disabled = true; if (!go) $("#upsay").textContent = "Procurando.";
      try { S.update = await api("/api/update", { [go ? "go" : "check"]: true }); later.clear(); drawNews(); if (go) hurry(); } catch (x) { toast(x.message); }
      if ($("#upsay")) { $("#upsay").textContent = ""; $("#upsay").insertAdjacentHTML("beforeend", UPDATE_SAY()); b.textContent = ["pronta", "marcada"].includes(S.update.state) ? "Atualizar agora" : "Procurar agora"; b.disabled = false; }
    };
  }
  $("#lnk").onclick = async () => { try { await api("/api/shortcut", {}); toast("Atalho criado na área de trabalho e no menu Iniciar."); } catch (x) { toast(x.message); } };
  if ($("#place")) {
    $("#place").onclick = async () => { S.overlay = await api("/api/hud", { edit: !S.overlay.edit }); toast(S.overlay.edit ? "Arraste os painéis para onde quiser. Depois volte aqui e trave." : "Painéis travados."); viewSettings(); };
    $("#unplace").onclick = async () => { await api("/api/hud", { reset: true }); toast("Painéis de volta à posição padrão."); };
  }
}

// ---------- rotas ----------
async function route() {
  turn++;
  if ($("#picker").open) $("#picker").close();
  if ($("#stage").open) $("#stage").close();
  const [v, id] = (location.hash.slice(1) || (BASE ? "agora" : "inicio")).split("/"); main.onclick = main.onchange = null; if (v !== "agora") skyNow();
  if (BASE) window.PHONE.routed(v); else document.querySelectorAll("nav a").forEach(a => a.hash === "#" + (v === "partida" || v === "placar" ? "partidas" : v) ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try { await ({ inicio: viewHome, agora: viewNow, draft: viewSim, escolher: () => viewPick(id), coach: () => id === "fases" ? viewPhases() : viewCoach(), partidas: viewGames, partida: () => viewGame(id), placar: () => viewScore(id), highlights: viewHighlights, estilo: () => viewStyle(id), ajustes: viewSettings, ...window.PHONE?.views }[v] || viewHome)(); }
  catch (e) { main.innerHTML = `<div class="empty"><h2>Não foi possível abrir esta tela</h2><p>${esc(e.message)}</p></div>`; }
}
addEventListener("pagehide", () => { if (S?.windowed) fetch("/api/bye", { method: "POST", headers: { "X-Fita": "1" }, body: "{}", keepalive: true }); });
addEventListener("hashchange", () => { scrollTo(0, 0); route(); });
(async () => {
  if (window.PHONE && !BASE) return window.PHONE.door();               // celular que ainda não foi autorizado
  if (BASE) window.PHONE.begin();
  try { await refresh(); await route(); }
  catch (e) { main.textContent = "Não consegui falar com o Nome Banido: " + e.message; }
  setTimeout(loop, 1500);
})();
