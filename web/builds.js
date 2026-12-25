"use strict";
// Escolha de build: cartões com taxa de vitória, o detalhe de cada uma e o envio para o cliente.
// É uma peça só, usada em Campeões, na seleção e na partida. As outras peças (api, icon, pic, seg...) vivem no app.js.
const SHARD_ICON = { 5008: "AdaptiveForce", 5005: "AttackSpeed", 5007: "CDRScaling", 5010: "MovementSpeed", 5001: "HealthScaling", 5011: "HealthPlus", 5013: "Tenacity" };
const SHARD_ROWS = [[5008, 5005, 5007], [5008, 5010, 5001], [5011, 5013, 5001]];
const AUTO_OK = ["medida", "ia", "popular", "vence", "elo", "mestre"];
// o brasão de cada elo vem do CommunityDragon; sem internet fica a letra na cor do elo
const CREST = { IRON: ["Fe", "#8B7F7A"], BRONZE: ["B", "#B87B55"], SILVER: ["P", "#A9B6BF"], GOLD: ["O", "#E0B04E"], PLATINUM: ["Pl", "#4FB3AE"], EMERALD: ["E", "#34B871"], DIAMOND: ["D", "#7C93F2"], MASTER: ["M", "#B86BE0"], GRANDMASTER: ["GM", "#E3605E"], CHALLENGER: ["C", "#F2D16B"] };
const crest = (r, size = 24) => { const c = r && CREST[r.tier]; return c ? `<span class="crest" style="--s:${size}px;--c:${c[1]}" title="${esc(eloText(r))}" role="img" aria-label="${esc(eloText(r))}">${c[0]}<img src="https://raw.communitydragon.org/latest/plugins/rcp-fe-lol-static-assets/global/default/images/ranked-mini-crests/${r.tier.toLowerCase()}.svg" alt="" onload="this.parentNode.classList.add('ok')" onerror="this.remove()"></span>` : ""; };
const eloText = r => `${TIER[r.tier] || r.tier}${["MASTER", "GRANDMASTER", "CHALLENGER"].includes(r.tier) || !r.div ? "" : " " + (["", "I", "II", "III", "IV"][r.div] || r.div)}, ${nf(r.lp)} PDL${SERVER[r.region] ? ` ${SERVER[r.region]}` : ""}`;
const SERVER = { BR: "no Brasil", KR: "na Coreia", EUW: "no oeste da Europa", EUNE: "no leste da Europa", NA: "na América do Norte", TW: "em Taiwan", JP: "no Japão", VN: "no Vietnã", LAN: "na América Latina", LAS: "na América Latina", OCE: "na Oceania", TR: "na Turquia", RU: "na Rússia" };
const DDIMG = "https://ddragon.leagueoflegends.com/cdn/img/";
const spellPic = (id, size = 34) => { const s = D.spells[id]; return pic(s ? `${cdn()}/spell/${s.id}.png` : "", s?.name || "Feitiço", size); };
const runePic = (id, size, cls = "") => { const r = D.runes[id] || D.trees[id] || { name: "Runa" }; return pic(r.icon ? DDIMG + r.icon : "", r.name, size, "rune " + cls); };
const shardPic = (id, size, cls = "") => pic(`${DDIMG}perk-images/StatMods/StatMods${SHARD_ICON[id]}Icon.png`, D.shards?.[id] || "", size, "rune " + cls);
const keysBox = (s, now = true) => `<span class="row keys">${["D", "F"].map((k, i) => `<span class="keyed" title="${esc(D.spells[s[i]]?.name || "")}">${spellPic(s[i], 34)}<b>${k}</b></span>`).join("")}${now ? '<button class="btn" data-swap title="Inverte os dois feitiços na seleção">Trocar D e F</button>' : ""}</span>`;
const dayOf = s => /^\d{4}-\d\d-\d\d/.test(s || "") ? `${s.slice(8, 10)}/${s.slice(5, 7)}` : "";

async function swapSpells(btn, ids) {
  btn.disabled = true;
  try { const r = await api("/api/spells", ids ? { ids } : { swap: true }); toast(`${D.spells[r.spells[0]]?.name || "Feitiço"} no D, ${D.spells[r.spells[1]]?.name || "feitiço"} no F.`); }
  catch (e) { toast(e.message); }
  btn.disabled = false;
}

const GROUPS = { medida: "Para esta partida", numeros: "Pelas estatísticas", pros: "Pro players", mains: "Monos" };

class BuildPicker {
  constructor() {
    this.el = document.createElement("section");
    this.el.className = "bp";
    this.parts = { runas: true, itens: true, feiticos: false };
    this.key = this.tab = this.id = null;
    this.open = {};                                 // pro players e monos: fechados até você abrir
    this.turn = 0;
    this.el.addEventListener("click", e => { e.stopPropagation(); this.click(e); });
    this.el.addEventListener("change", e => { const p = e.target.dataset.part; if (p) { this.parts[p] = e.target.checked; this.sendState(); } });
  }

  // ctx: { champ, role, enemy, foes, where: "campeao" | "selecao" | "partida", spells, sent }
  show(slot, ctx) {
    const key = JSON.stringify([ctx.champ, ctx.role]), all = JSON.stringify([ctx.champ, ctx.role, ctx.enemy || 0, ctx.foes || [], ctx.where, S.elo_now]);
    if (this.el.parentNode !== slot) slot.append(this.el);
    const live = JSON.stringify([ctx.spells, ctx.sent]);
    this.ctx = ctx;
    if (key !== this.key) { this.key = key; this.data = this.pros = this.mains = this.id = this.tab = this.how = null; this.open = {}; this.ranks = {}; this.parts.feiticos = !!S.config.send_spells; }
    const ai = ctx.ai ? JSON.stringify([ctx.ai.busy, ctx.ai.at, ctx.ai.error]) : "";      // a IA começou ou terminou por conta própria: busca a lista de novo
    const news = ai !== this.aiKey && this.data && ctx.ai?.champ === ctx.champ && !ctx.ai.busy && !ctx.ai.error;
    if (ai !== this.aiKey) { this.aiKey = ai; if (!news) this.live = null; }
    // a tela trocou no meio de um pedido: aquele não volta mais, então pede de novo
    for (const k of ["pros", "mains"]) if (this[k]?.wait && this[k].born !== turn) this[k] = null;
    if (all !== this.all || news || !this.data && this.born !== turn) { this.all = all; this.live = live; return this.load(); }
    if (ctx.where === "selecao") { this.need("pros"); this.need("mains"); }
    if (live !== this.live) { this.live = live; this.draw(); }
  }

  async load(now = false) {
    const c = this.ctx, mine = ++this.turn, q = `champ=${c.champ}&role=${c.role}`;
    this.born = turn;
    if (!this.data) this.el.innerHTML = `<p class="dim wait">Somando os confrontos no OP.GG. Na primeira vez, leva alguns segundos.</p>`;
    try {
      const d = await api(`/api/builds?${q}${c.enemy ? "&enemy=" + c.enemy : ""}${c.foes?.length ? "&foes=" + c.foes : ""}${now ? "&live=1" : ""}${this.how ? "&how=" + this.how : ""}`);
      if (mine !== this.turn) return;
      this.data = d; this.error = null;
    } catch (e) { if (mine !== this.turn) return; this.error = e.message; if (!this.data) { this.el.innerHTML = `<div class="empty"><p>${esc(e.message)}</p><button class="btn" data-again>Tentar de novo</button></div>`; return; } }
    if (!this.all4().some(o => o.id === this.id)) {
      const at = c.sent?.inside?.itens?.id, l = this.all4(), o = l.find(x => x.id === at) || (c.where === "campeao" ? l.find(x => x.id === this.data.goes) : l[0]) || l[0];
      this.id = o?.id; this.tab = o?.group || "numeros";
    }
    this.draw();
    if (c.where === "selecao") { this.need("pros"); this.need("mains"); }
  }
  foes() { const c = this.ctx; return [...new Set([c.enemy, ...(c.foes || [])].filter(Boolean).map(Number))]; }
  list(tab) {
    if (tab === "pros" || tab === "mains") return this[tab]?.list || [];
    return (this.data?.options || []).filter(o => o.group === tab);
  }
  all4() { return Object.keys(GROUPS).flatMap(t => this.list(t)); }
  pickFirst() { const l = this.list(this.tab); if (l.length && !l.some(o => o.id === this.id)) this.id = l[0].id; }

  // pros e mains chegam depois: são pedidos mais demorados
  async need(tab) {
    if (this[tab]) return;
    const { champ, role } = this.ctx, q = `champ=${champ}&role=${role}`, key = this.key, set = v => { if (key === this.key) { this[tab] = v; if (this.tab === tab) this.pickFirst(); this.draw(); } };
    this[tab] = { list: [], wait: true, born: turn };
    this.draw();
    try {
      let r = await api(`/api/${tab}?${q}`);
      for (const url of r.ask || []) {                 // a consulta da Leaguepedia sai daqui da janela, pela porta que o site abre para páginas
        const j = await (await fetch(url, { signal: AbortSignal.timeout(20000) })).json();
        if (j.error) { if (j.error.code === "ratelimited") { await api("/api/pros", { error: j.error.code }); throw new Error("A Leaguepedia pediu para esperar cerca de meia hora. As outras builds continuam disponíveis."); } throw new Error("A Leaguepedia recusou a consulta. Tente mais tarde."); }
        const rows = (j.cargoquery || []).map(x => x.title);
        if (rows.length || url === r.ask.at(-1)) { r = await api("/api/pros", { champ, role, rows }); if (r.list.length) break; }
      }
      set({ list: r.list, slow: r.wait });
      for (let more = tab === "pros" && r.list.length > 0; more;) {      // o elo de cada pro são mais alguns pedidos por jogador: chega por último, em levas
        const a = await api(`/api/ranks?${q}`).catch(() => null);
        if (!a || key !== this.key) break;
        this.ranks = a.ranks; more = a.more; this.draw();
      }
    } catch (e) { set({ list: [], error: e.name === "TimeoutError" || e instanceof TypeError ? "A Leaguepedia não respondeu agora. Tente de novo daqui a pouco." : e.message }); }
  }

  async askAi(btn) {
    const c = this.ctx;
    btn.disabled = true; btn.textContent = "A IA está pensando";
    try { await api("/api/ai", { champ: c.champ, role: c.role, enemy: c.enemy || null, foes: this.foes() }); this.tab = "medida"; this.id = "ia"; await this.load(); }
    catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Pedir para a IA"; }
  }

  async click(e) {
    const hit = s => e.target.closest(s), t = hit("[data-tab]"), fold = hit("[data-fold]"), card = hit("[data-id]"), slot = hit("[data-foe]"), sw = hit("[data-swap]"), wear = hit("[data-wear]");
    if (t) { this.tab = t.dataset.tab; if (this.tab === "pros" || this.tab === "mains") this.need(this.tab); this.pickFirst(); return this.draw(); }
    if (fold) { const k = fold.dataset.fold; this.open[k] = !this.open[k]; if (this.open[k]) this.need(k); this.draw(); return $(`[data-fold="${k}"]`, this.el)?.focus({ preventScroll: true }); }
    if (card) {
      this.id = card.dataset.id; this.tab = this.all4().find(o => o.id === this.id)?.group || this.tab; this.draw();
      const box = $(".bp-detail", this.el), top = box?.getBoundingClientRect().top;
      if (this.el.clientWidth < 900 && top > innerHeight * .6) box.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
      return $(`[data-id="${CSS.escape(this.id)}"]`, this.el)?.focus({ preventScroll: true });
    }
    if (sw) return swapSpells(sw);
    if (wear) return swapSpells(wear, wear.dataset.wear.split(",").map(Number));
    if (hit("[data-lane]")) return seekGo(this.ctx.champ, hit("[data-lane]").dataset.lane);
    if (hit("[data-again]")) return this.load();
    if (hit("[data-retry]")) { const k = hit("[data-retry]").dataset.retry; this[k] = null; return this.need(k); }
    if (hit("[data-redo]")) { this.id = this.tab = "medida"; return this.load(true); }
    if (hit("[data-how]")) { this.how = hit("[data-how]").dataset.how; this.id = this.tab = "medida"; return this.load(); }
    if (hit("[data-ai]")) return this.askAi(hit("[data-ai]"));
    if (hit("[data-send]")) return this.send(hit("[data-send]"));
    if (hit("[data-follow]")) return this.follow(hit("[data-follow]"));
    if (hit("[data-auto]")) {
      try { await api("/api/settings", { auto_pick: this.id }); S = await api("/api/state"); this.data.auto = this.data.goes = this.id; toast("Combinado. Ao confirmar o campeão, esta é a build enviada."); this.draw(); } catch (x) { toast(x.message); }
      return;
    }
    if (slot && this.ctx.onFoes) {
      const n = +slot.dataset.foe, l = this.foes(), id = await askChamp("Quem está no time deles?", { clear: !!l[n], off: l });
      if (id === null) return;
      if (id) l[n] = id; else l.splice(n, 1);
      this.ctx.onFoes(l.filter(Boolean));
    }
  }

  async send(btn) {
    const c = this.ctx, parts = Object.keys(this.parts).filter(k => this.parts[k]);
    if (!parts.length) return toast("Marque pelo menos uma opção para enviar: runas, itens ou feitiços.");
    btn.disabled = true;
    try { this.ctx.sent = await api("/api/send", { champ: c.champ, role: c.role, enemy: +c.enemy || null, foes: this.foes(), id: this.id, parts }); this.live = JSON.stringify([c.spells, this.ctx.sent]); toast(sentText(this.ctx.sent)); this.draw(); }
    catch (e) { toast(e.message); }
    btn.disabled = false;
  }
  async follow(btn) {
    const c = this.ctx;
    btn.disabled = true;
    try { await api("/api/follow", { champ: c.champ, role: c.role, enemy: +c.enemy || null, id: this.id }); toast("O painel de próximo item agora segue esta build."); } catch (e) { toast(e.message); }
    btn.disabled = false;
  }
  sendState() { const b = $("[data-send]", this.el); if (b) b.textContent = this.sendLabel(); }
  sendLabel() {
    const n = { runas: "runas", itens: "itens", feiticos: "feitiços" }, l = Object.keys(this.parts).filter(k => this.parts[k]).map(k => n[k]);
    return l.length === 3 || l.length === 2 && !this.parts.feiticos ? "Importar para o jogo" : l.length ? "Importar só " + list3(l) : "Nada marcado";
  }

  // ---------- desenho ----------
  // o número que vale: contra o rival quando há jogos para isso, senão o geral
  num(r) { return !r ? null : r.vs && r.vs.n >= 80 ? { wr: r.vs.wr, n: r.vs.n, vs: true } : r.wr == null || r.n < 20 ? null : { wr: r.wr, n: r.n, vs: false }; }
  both(r, what = "") {
    if (!r || r.wr == null && !r.vs) return "";
    const bits = [];
    if (r.vs) bits.push(`<b>${pct(r.vs.wr)}</b> contra ${esc(cname(this.data.enemy))} em ${games(r.vs.n)}`);
    if (r.wr != null) bits.push(`<b>${pct(r.wr)}</b>${r.vs ? " no geral" : what} em ${games(r.n)}`);
    return `<p class="facts num">${bits.map(b => `<span>${b}</span>`).join("")}</p>`;
  }
  // uma build em duas linhas: o nome com a vitória das runas, os itens com a vitória deles. O resto está no detalhe, ao lado
  card(o) {
    if (o.who) return this.player(o);
    const [main, second] = o.page || [[], []], inside = this.ctx.sent?.inside || {}, here = Object.entries(inside).filter(([k, v]) => v.id === o.id && v.champ === this.ctx.champ).map(([k]) => ({ runas: "runas", itens: "itens", feiticos: "feitiços" })[k]);
    const next = o.id === this.data?.goes && this.ctx.where !== "partida" && S.config.auto_build, r = this.num(o.runes), p = this.num(o.path);
    const rate = (x, t, tip) => x ? `<span class="rate num" title="${tip} em ${games(x.n)}${x.vs ? ` contra ${esc(cname(this.data.enemy))}` : ""}"><b>${pct(x.wr)}</b><small>${t}</small></span>` : "<span></span>";
    return `<button class="bp-card" data-id="${esc(o.id)}" aria-pressed="${o.id === this.id}" title="${esc(upper(o.sub || ""))}"><span class="stackrune">${main.length ? runePic(main[1], 34) + runePic(second[0], 16, "tree") : ""}</span>
      <b class="named">${esc(o.title)}${here.length ? `<small title="No cliente: ${list3(here)}">no jogo</small>` : next ? '<small title="Enviada sozinha quando você confirma o campeão">vai sozinha</small>' : ""}</b>${rate(r, "runas", "Vitória de quem usou essas runas,")}
      <span class="path">${[...o.items, ...(o.boots ? [o.boots] : [])].map(i => icon(i, 22)).join("")}</span>${rate(p, "itens", "Vitória de quem fechou esses três itens,")}</button>`;
  }
  // pro player ou mono: uma linha só
  player(o) {
    const w = o.who, pro = o.group === "pros";
    const tip = pro ? `${o.sub}${w.foe ? `, contra ${cname(w.foe)}` : ""}, ${dayOf(w.at)}. ${w.win ? "Venceu" : "Perdeu"}` : `${eloText(w)}. ${w.w} vitórias nas últimas ${w.n}`;
    return `<button class="pro" data-id="${esc(o.id)}" aria-pressed="${o.id === this.id}" title="${esc(upper(tip))}">${crest(this.elo(o), 20) || "<span></span>"}<b>${esc(o.title)}</b><span class="its">${o.items.slice(0, 3).map(i => icon(i, 22)).join("")}</span>
      <span class="num ${pro ? w.win ? "up" : "down" : ""}">${pro ? w.kda.join(" / ") : `${w.w} de ${w.n}`}</span></button>`;
  }
  // os itens que mais se repetem entre eles: é o que a linha fechada mostra
  common(l) {
    const n = {};
    l.forEach(o => o.items.forEach((i, at) => { const x = n[i] ||= [0, 0]; x[0]++; x[1] += at; }));
    return Object.entries(n).sort((a, b) => b[1][0] - a[1][0] || a[1][1] / a[1][0] - b[1][1] / b[1][0]).slice(0, 3).sort((a, b) => a[1][1] / a[1][0] - b[1][1] / b[1][0]).map(([i]) => +i);
  }
  // o elo de quem jogou essa build: nos pros chega depois, em quem vive do campeão já vem junto
  elo(o) { return o.group === "pros" ? this.ranks?.[o.id] : o.group === "mains" ? o.who : null; }
  tree(o) {
    const [[a, ...first], [b, ...second]] = o.page, ta = D.trees[a], tb = D.trees[b];
    const row = (ids, on, size) => `<div class="runerow">${ids.map(id => runePic(id, size, on.includes(id) ? "on" : "off")).join("")}</div>`;
    const used = [...o.shards];
    return `<div class="trees"><div><h4>${runePic(a, 22, "tree")}${esc(ta?.name || "")}</h4>${(ta?.slots || []).map((s, i) => row(s, first, i ? 30 : 40)).join("")}</div>
      <div><h4>${runePic(b, 22, "tree")}${esc(tb?.name || "")}</h4>${(tb?.slots || []).slice(1).map(s => row(s, second, 30)).join("")}
        <div class="shards">${SHARD_ROWS.map((s, i) => `<div class="runerow">${s.map(id => shardPic(id, 22, used[i] === id ? "on" : "off")).join("")}</div>`).join("")}</div></div></div>
      <p class="help">${first.concat(second).map(r => esc(D.runes[r]?.name || r)).join(", ")}</p>`;
  }
  detail(o) {
    const c = this.ctx, count = {}, why = o.why || {}, w = o.who, sp = o.spells || [], draft = c.where === "selecao";
    (o.start || []).forEach(i => count[i] = (count[i] || 0) + 1);
    const pickRow = (row, n) => `<div class="slotrow"><span class="dim">${n}º item</span><div class="items">${row.map((x, k) => `<span class="item ${k ? "" : "best"}">${icon(x.id, 34)}<span>${esc(D.items[x.id]?.name || x.id)}<small class="num">${this.num(x) ? `${pct(this.num(x).wr)} em ${games(this.num(x).n)}` : "poucos jogos nessa posição"}</small></span></span>`).join("")}</div></div>`;
    const about = o.group === "pros" ? `<p>${esc(o.sub)}. ${w.win ? "Venceu" : "Perdeu"} contra ${esc(w.versus)}${w.foe ? `, na rota contra ${esc(cname(w.foe))}` : ""}, com ${w.kda.join("/")}, em ${dayOf(w.at)}${w.patch ? ` (patch ${esc(w.patch)})` : ""}. ${w.games[0] > 1 ? `Nas partidas oficiais recentes com este campeão: ${w.games[1]} ${w.games[1] === 1 ? "vitória" : "vitórias"} em ${w.games[0]}.` : ""}${this.elo(o) ? ` Na solo/duo: ${esc(eloText(this.elo(o)))}.` : ""}</p>`
      : o.group === "mains" ? `<p>${esc(eloText(w))}. ${games(w.total)} com ele na temporada, ${w.w} vitórias nas últimas ${w.n}, média de ${w.kda.map(x => nf(x, 1)).join(" / ")}.</p>` : "";
    const reasons = Object.keys(why).length ? `<section><h3>Por que cada item</h3><ul class="whys">${[...o.full, o.boots].filter(i => why[i]).map(i => `<li>${icon(i, 34)}<span><b>${esc(D.items[i]?.name || i)}</b><small>${esc(upper(why[i]))}.</small></span>${o.swap?.includes(i) ? '<span class="tag" title="Diferente do caminho mais popular">diferente</span>' : ""}</li>`).join("")}</ul></section>` : "";
    const send = c.where === "partida" ? `<button class="btn main" data-follow title="O painel de próximo item passa a seguir esta build">Seguir no painel</button>`
      : `<button class="btn main" data-send title='Chega com o nome "Nome Banido". As suas páginas e conjuntos ficam como estão.'>${this.sendLabel()}</button>`;
    const more = this.think(o);
    const tags = (o.tags || []).map(t => upper(t)), sub = o.who ? "" : [upper(o.sub || ""), ...tags].filter(Boolean).join(". ");
    return `<div class="bp-detail"><header><div><h3 class="named">${esc(o.title)}${crest(this.elo(o), 28)}</h3>${sub ? `<p class="dim">${esc(sub)}</p>` : ""}</div>${send}</header><div class="bp-body">
      ${c.where === "partida" ? `<p class="help">Runas e feitiços não podem mais ser trocados. O que você pode mudar agora é a build que o painel de próximo item acompanha.</p>` : `<div class="checks">${[["runas", "Runas"], ["itens", "Itens"], ["feiticos", "Feitiços"]].map(([k, t]) => `<label><input type="checkbox" data-part="${k}" ${this.parts[k] ? "checked" : ""} ${k === "feiticos" && !draft ? "disabled title='Só com a seleção de campeões aberta'" : ""}> ${t}</label>`).join("")}
        <span class="help">Dá para misturar: importe só as runas de uma e só os itens de outra.</span></div>`}
      ${o.ways?.length > 1 ? `<div class="bar" style="margin:0"><div class="field"><span>Jeito de jogar</span><div class="seg" role="group" aria-label="Jeito de jogar">${o.ways.map(([k, t]) => `<button type="button" data-how="${k}" aria-pressed="${k === o.how}">${esc(upper(t.replace(/^de /, "")))}</button>`).join("")}</div></div></div>` : ""}
      ${o.turn ? `<p class="help">Desta vez ${esc(o.how_name)}, e não do jeito mais comum: ${esc(o.turn)}.</p>` : ""}${o.group === "medida" || o.group === "numeros" ? shiftBox(this.data.shift, this.data.enemy, this.data.duel) : ""}
      ${about}${o.note ? `<p>${esc(o.note)}</p>` : ""}${o.fit ? `<p class="help">${esc(o.fit)}</p>` : ""}${o.mine ? `<p class="help">Você já começou assim com ele: ${o.mine[1]} ${o.mine[1] === 1 ? "vitória" : "vitórias"} em ${o.mine[0]}.</p>` : ""}
      <section><h3>Runas</h3>${this.both(o.runes, " de vitória")}${o.rune_why ? `<p class="help">Por que essas: ${esc(o.rune_why)}.</p>` : ""}${o.page ? this.tree(o) : ""}</section>
      <section><h3>Itens</h3>${o.items.length ? `<div class="path big3">${o.items.map(i => icon(i, 46)).join(ARROW)}</div><p class="names">${o.items.map(i => esc(D.items[i]?.name || i)).join(", ")}</p>${this.both(o.path, " de vitória para quem completa os três")}` : '<p class="dim">Não há jogos suficientes para apontar um caminho.</p>'}
        ${(o.later || []).map((row, n) => pickRow(row, o.items.length + n + 1)).join("")}
        ${!o.later?.length && o.full.length > o.items.length ? `<div class="slotrow"><span class="dim">Depois</span><div class="items">${o.full.slice(o.items.length).map(i => item(i)).join("")}</div></div>` : ""}
        <div class="slotrow"><span class="dim">Botas</span><div class="items">${o.boots ? item(o.boots) : '<span class="dim">sem dado</span>'}</div></div>
        <div class="slotrow"><span class="dim">Início</span><div class="items">${Object.entries(count).map(([i, n]) => item(i, n > 1 ? "x" + n : "")).join("") || '<span class="dim">sem dado</span>'}</div></div></section>
      ${reasons}${more}
      <div class="two"><section><h3>Habilidades</h3>${o.skills?.length ? `<div class="skills" title="Ordem para maximizar">${o.skills.map(k => `<b>${esc(k)}</b>`).join(ARROW)}</div>` : ""}${o.order?.length ? `<p class="help">Nível a nível: ${o.order.map(esc).join(" ")}</p>` : ""}</section>
        <section><h3>Feitiços</h3><div class="row">${sp.map(i => `<span class="item">${spellPic(i, 34)}${esc(D.spells[i]?.name || i)}</span>`).join("")}</div>${draft && sp.length === 2 && c.spells?.every(Boolean) && [...sp].sort().join() !== [...c.spells].sort().join() ? `<button class="btn" data-wear="${sp}">Usar estes dois</button>` : ""}</section></div>
      ${AUTO_OK.includes(o.id) && c.where !== "partida" && o.id !== this.data.auto ? `<p><button class="btn" data-auto>Enviar sempre esta quando eu confirmar</button></p>` : ""}
      <p class="help">${o.group === "pros" ? 'Partidas oficiais: <a href="https://lol.fandom.com" target="_blank" rel="noopener">Leaguepedia</a>, CC BY-SA 3.0. Os itens são os do fim da partida, na ordem em que costumam ser comprados.' : o.group === "mains" ? 'Ranking e histórico público do <a href="https://op.gg" target="_blank" rel="noopener">OP.GG</a>. Os itens com que ele mais termina as partidas vêm primeiro.' : o.id === "ia" ? "Escolha feita por um modelo de linguagem com base nos números do OP.GG. Ele pode errar: confira antes de comprar." : o.id === "medida" ? "A rota vem primeiro: runas, início, feitiços, bota e os dois primeiros itens partem do que as pessoas mudam contra o seu rival. Depois o app calcula, inimigo por inimigo, quanto cada item aumenta o seu dano e o tempo que você fica de pé, e olha o que falta no seu time. É um modelo: habilidade por habilidade ele não simula. A taxa é de quem usou essas runas e esse caminho, não uma previsão desta partida." : this.source()}</p></div></div>`;
  }
  // o raciocínio: jeito de jogar, plano da IA, inimigo por inimigo e o que ficou de fora
  think(o) {
    if (!o.foes) return "";
    const P = { rota: "Na rota", meio: "No meio da partida", luta: "Na luta" };
    const plan = o.plan ? `<section><h3>Como jogar com essa build</h3><dl class="planlist">${Object.entries(P).filter(([k]) => o.plan[k]).map(([k, t]) => `<div><dt>${t}</dt><dd>${esc(o.plan[k])}</dd></div>`).join("")}</dl>${o.care ? `<p><b>Cuidado:</b> ${esc(o.care)}</p>` : ""}</section>` : "";
    const spare = o.spare?.length ? `<section><h3>Se a partida mudar</h3><ul class="whys">${o.spare.map(x => `<li>${icon(x.id, 34)}<span><b>${esc(D.items[x.id]?.name || x.id)}</b><small>${esc(upper(x.when))}</small></span></li>`).join("")}</ul></section>` : "";
    const foes = `<section><h3>Inimigo por inimigo</h3><ul class="foelist">${o.foes.map(f => `<li class="${f.lane ? "lane" : ""}">${champ(f.champ, 40)}<span><b>${esc(cname(f.champ))}</b>${f.lane ? ' <span class="tag">seu rival</span>' : f.role ? ` <span class="dim">${ROLE[f.role]}</span>` : ""}<small>${esc(upper(f.says))}. Com quatro itens: ${nf(Math.round(f.hp / 50) * 50)} de vida, ${nf(f.ar)} de armadura e ${nf(f.mr)} de resistência mágica${f.known ? "" : " (média da classe dele)"}.</small></span>
      <span class="answers3">${f.answer.map(i => icon(i, 30)).join("") || '<small class="dim">nenhum item só para ele</small>'}</span></li>`).join("")}</ul><p class="help">Junto de cada inimigo, os itens desta build que respondem a ele. A vida e as resistências são estimadas pelos itens que ele costuma fazer.</p></section>`;
    const out = o.out?.length ? `<section><h3>Populares que ficaram de fora</h3><ul class="whys">${o.out.map(x => `<li>${icon(x.id, 34)}<span><b>${esc(D.items[x.id]?.name || x.id)}</b><small>${esc(upper(x.why))}.</small></span></li>`).join("")}</ul></section>` : "";
    return plan + spare + foes + out;
  }
  source() {
    const f = this.data.from; if (!f) return "";
    const e = this.data.elo, only = !e ? "" : this.data.thin ? `O OP.GG tem poucos jogos dele ${bandOf(e)[2]}, então a lista é a de Esmeralda para cima. ` : `A mais popular ${bandOf(e)[2]} usa só jogos desse elo, e o OP.GG divulga uma por elo. O resto da lista, inclusive a sob medida, vem de Esmeralda para cima, porque confronto ele não separa por elo. `;
    return `${only}Números do <a href="https://op.gg" target="_blank" rel="noopener">OP.GG</a>, de Esmeralda para cima, ${f.foes.length ? `somando ${f.foes.length === 1 ? "o confronto mais comum" : `os ${f.foes.length} confrontos mais comuns`} dele ${AT[this.ctx.role]} (${esc(list3(f.foes.map(x => cname(x.champ))))}), ${games(f.n)}` : `do resumo dele ${AT[this.ctx.role]}`}. Jogo de outra rota não entra. Runas e itens vêm separados: a taxa dos itens é mais alta porque só conta quem completou os três.`;
  }
  // o que a IA está fazendo agora, ou como chamar ela
  aiBox(l) {
    const a = this.ctx.ai, has = l.some(o => o.id === "ia"), mine = a?.champ === this.ctx.champ;
    if (!S.config.ai) return '<div class="bp-ai"><p>Com uma chave em Ajustes, uma IA de verdade monta a build da partida sozinha. A do Gemini tem cota gratuita.</p><a class="btn" href="#ajustes">Abrir Ajustes</a></div>';
    if (mine && a.busy) return `<div class="bp-ai busy"><p><b>A IA está pensando na sua build.</b> ${has ? "Ela vai refazer com quem acabou de aparecer." : "Leva de 10 a 30 segundos. Enquanto isso, a sob medida já vale."}</p></div>`;
    if (mine && a.error && !has) return `<div class="bp-ai"><p>${esc(a.error)}</p><button class="btn" data-ai>Tentar de novo</button></div>`;
    return `<div class="bp-ai"><p>${has ? "Mudou alguma coisa? A IA refaz com o que está na mesa agora." : this.ctx.where === "selecao" && a?.auto ? "A IA entra sozinha assim que o seu rival, ou dois inimigos, aparecerem." : "Quer uma segunda opinião? A IA analisa os dois times e escolhe entre os mesmos itens."}</p><button class="btn" data-ai>${has ? "Pedir outra" : "Pedir para a IA"}</button></div>`;
  }
  // um grupo da lista: cartões, ou o que dizer quando ainda não tem nenhum
  group(k) {
    const l = this.list(k), st = this[k], c = this.ctx, later = k === "pros" || k === "mains";
    const none = k === "medida" ? `<p class="dim">${!this.data.from ? "Sem jogos dele nessa rota, não há de onde tirar uma build sob medida." : c.onFoes ? "Coloque pelo menos um inimigo ali em cima para montar a build contra ele. Com o time inteiro, fica bem melhor." : "Assim que o primeiro inimigo aparecer, a build contra eles aparece aqui."}</p>`
      : later && !st ? `<button class="btn" data-tab="${k}">${k === "pros" ? "Procurar partidas oficiais" : "Procurar monos"}</button>`
      : st?.wait ? `<p class="dim">${k === "pros" ? "Procurando partidas oficiais recentes." : "Procurando quem mais joga com ele no Brasil, na Coreia e na Europa. Leva uns dez segundos."}</p>`
      : st?.error ? `<p class="dim">${esc(st.error)}</p><button class="btn" data-retry="${k}">Tentar de novo</button>`
      : k === "numeros" && this.data.home && this.data.home !== c.role ? `<p class="dim">Ninguém joga com ${esc(cname(c.champ))} ${AT[c.role]} no OP.GG, então não existe build dessa rota.</p><button class="btn" data-lane="${this.data.home}">Ver a build dele ${AT[this.data.home]}</button>`
      : `<p class="dim">${k === "pros" ? (st?.slow ? "A Leaguepedia pediu para esperar. Tente de novo daqui a pouco." : "Nenhum pro player jogou com ele nessa rota em partidas oficiais no último ano.") : k === "mains" ? "Os especialistas dele não apareceram nessa rota nas últimas partidas." : "O OP.GG não tem jogos suficientes dele nessa rota."}</p>`;
    const ai = k === "medida" && l.length ? this.aiBox(l) : "", open = !!this.open[k];
    const fold = later ? `<button class="bp-fold" data-fold="${k}" aria-expanded="${open}">${ARROW}<span>${GROUPS[k]}</span><small>${st?.wait ? "procurando" : l.length || (st ? "nenhum" : "")}</small><span class="its" title="Os itens que mais aparecem nas builds deles">${open ? "" : this.common(l).map(i => icon(i, 22)).join("")}</span></button>` : "";
    return `<section class="bp-group ${later ? "fold" : ""} ${k === this.tab ? "on" : ""}"><h3>${GROUPS[k]}</h3>${fold}<div class="bp-list">${l.map(x => this.card(x)).join("") || `<div class="bp-none">${none}</div>`}${ai}</div></section>`;
  }
  draw() {
    if (!this.data) return;
    const c = this.ctx, foes = this.foes(), o = this.all4().find(x => x.id === this.id);
    const tabs = Object.entries(GROUPS).map(([k, t]) => `<button data-tab="${k}" aria-pressed="${k === this.tab}">${t}<small>${this[k]?.wait ? "…" : this.list(k).length || ""}</small></button>`).join("");
    const slots = c.onFoes ? Array.from({ length: 5 }, (_, i) => `<button class="chip" data-foe="${i}" title="${foes[i] ? `Trocar ${esc(cname(foes[i]))}` : "Adicionar um inimigo"}">${foes[i] ? champ(foes[i], 34) : '<span class="pic" style="--s:34px">+</span>'}</button>`).join("") : foes.map(f => champ(f, 34)).join("") || '<span class="dim">ninguém apareceu ainda</span>';
    this.el.innerHTML = `<header class="bp-head"><h2>${c.where === "partida" ? "Builds para esta partida" : "Escolha a build"}</h2>${c.where === "campeao" ? "" : eloPick()}<div class="row foes"><span class="dim">Contra</span>${slots}${c.where === "partida" ? '<button class="btn" data-redo title="Considera o que está na sua mochila e quem está mais forte agora">Refazer com a partida atual</button>' : ""}</div></header>
      ${this.data.rare ? `<p class="help">Quase ninguém joga com ${esc(cname(c.champ))} ${AT[c.role]}. A build é de quem joga ali, mas a página mais usada tem só ${games(this.data.rare)}.</p>` : ""}
      <div class="bp-tabs" role="group" aria-label="De onde vem a build">${tabs}</div>
      <div class="bp-grid"><div class="bp-groups">${Object.keys(GROUPS).map(k => this.group(k)).join("")}</div>${o ? this.detail(o) : ""}</div>`;
  }
}
const picker = new BuildPicker();
