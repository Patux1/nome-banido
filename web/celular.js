"use strict";
// O Nome Banido no celular. As telas são as mesmas do PC. O que é só daqui: as abas embaixo, o aviso com som, a tela acesa e a tela Agora, feita para o polegar.
// Este arquivo vem antes do app.js e só define as peças. Quem abre a página é o app.js, que pergunta por window.PHONE.
const PHONE = window.PHONE = {
  base: (location.pathname.match(/^\/c\/[\w-]{10,60}/) || [""])[0],           // o endereço deste aparelho: todo pedido sai daqui
  now: null, off: 0, fails: 0, timer: 0, dead: false,                         // off: quanto o relógio do PC está à frente do do celular
  mark: 0, peek: false, spell: null, find: "", rival: 0, book: null, last: null, was: {}, fold: {}, typed: {}, zero: {}, rung: 0,       // typed: o que você escreveu e o PC ainda não devolveu, {campeão: [texto, quando]}

  // ---------- entrar ----------
  token() { try { return localStorage.getItem("fone") || ""; } catch { return ""; } },
  opt(k, v) { try { if (v !== undefined) localStorage.setItem("fone." + k, v ? "1" : "0"); return localStorage.getItem("fone." + k) !== "0"; } catch { return true; } },
  async knock(body) {
    const r = await fetch("/entrar", { method: "POST", headers: { "Content-Type": "application/json", "X-Fita": "1" }, body: JSON.stringify(body) }), j = await r.json();
    if (!r.ok) throw new Error(j.error || "O PC não respondeu como devia.");
    try { localStorage.setItem("fone", j.token); } catch { /* sem guardar, o endereço da página já basta */ }
    location.replace(`/c/${j.token}/`);
  },
  /** A porta de entrada: o QR traz o convite no endereço, e quem não leu o QR digita os seis números. */
  async door(why = "") {
    const code = (location.pathname.match(/^\/p\/([\w-]+)/) || [])[1], old = this.token(), top = '<img src="/logo.svg" alt="" width="76" height="76"><h1>Nome Banido</h1>';
    if (code && !why) {
      main.innerHTML = `<div class="door">${top}<p class="dim">Conectando ao seu PC.</p></div>`;
      try { return await this.knock({ code, old }); } catch (e) { why = e instanceof TypeError ? "Não consegui falar com o PC. Confira se o celular está no mesmo Wi-Fi." : e.message; }
    }
    if (old && (!why || code)) {                                               // abriu o endereço puro, ou um convite velho, mas este celular já entrou antes
      const r = await fetch(`/c/${old}/api/now`).catch(() => null);
      if (r?.ok) return location.replace(`/c/${old}/`);
    }
    main.innerHTML = `<div class="door">${top}${why ? `<p class="down" role="alert">${esc(why)}</p>` : ""}
      <p>No PC, abra o Nome Banido, vá em <b>Ajustes</b>, <b>No celular</b>, e clique em <b>Conectar um celular</b>. Aponte a câmera para o código que aparece, ou digite aqui os seis números.</p>
      <form><input inputmode="numeric" autocomplete="one-time-code" maxlength="7" aria-label="Os seis números" placeholder="000 000"><button class="btn main big">Entrar</button></form></div>`;
    const box = $("input", main), form = $("form", main);
    form.onsubmit = async e => { e.preventDefault(); if (box.value.replace(/\D/g, "").length !== 6) return toast("São seis números."); try { await this.knock({ pin: box.value, old }); } catch (x) { box.value = ""; toast(x instanceof TypeError ? "Não consegui falar com o PC." : x.message); } };
    box.oninput = () => { if (box.value.replace(/\D/g, "").length === 6) form.requestSubmit(); };
  },
  /** O PC tirou este celular da lista. */
  gone(why) {
    if (this.dead) return; this.dead = true; clearTimeout(this.timer); const other = this.token();
    if (other && `/c/${other}` !== this.base) return location.replace(`/c/${other}/`);             // o ícone guarda o endereço antigo, e este celular já entrou de novo depois dele
    try { localStorage.removeItem("fone"); } catch { /* nada a limpar */ }
    document.body.classList.remove("in"); $("nav").hidden = true; for (const k of ["#act", "#found", "#hush", "#lost"]) $(k).hidden = true;
    this.awake(false); this.door(why);
  },

  // ---------- o laço ----------
  begin() {
    document.body.classList.add("in"); $("nav").hidden = false;
    for (const k of ["click", "touchend"]) document.addEventListener(k, () => this.wake(), { passive: true });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { this.audio?.resume?.().catch(() => {}); this.tick(); } });
    document.addEventListener("click", e => { const b = e.target.closest?.("[data-queue]"); if (b) this.queue(b); });
    document.addEventListener("toggle", e => { const k = e.target.dataset?.fold; if (k) { this.fold[k] = e.target.open; if (this.now && k === "build") this.draw(); } }, true);
    document.addEventListener("input", e => { const t = e.target; if (t.dataset?.jot) { this.typed[t.dataset.jot] = [t.value, Date.now()]; grow(t); } });
    document.addEventListener("pointerdown", e => { if (e.target.closest?.("[data-phrase]")) e.preventDefault(); });      // o teclado não some quando você toca numa frase pronta
    setInterval(() => this.beat(), 500);
    this.hush(); this.tick();
  },
  async tick() {
    if (this.dead) return;
    clearTimeout(this.timer);
    const mine = this.turn = (this.turn || 0) + 1; let n = null;
    try { n = await api("/api/now"); } catch { /* conta como falta */ }
    if (mine !== this.turn || this.dead) return;                               // outra olhada já saiu na frente desta
    this.fails = n ? 0 : this.fails + 1;
    const lost = $("#lost"), gone = this.fails > 1;
    if (lost.hidden === gone) { lost.hidden = !gone; lost.innerHTML = gone ? "<p><b>Perdi o contato com o PC.</b> Confira se ele está ligado, com o Nome Banido aberto, e se o celular está no mesmo Wi-Fi. Eu continuo tentando.</p>" : ""; if (gone) this.found(null); }
    if (n) {
      this.off = n.at - Date.now() / 1000; delete n.at; this.now = n;
      try { this.feel(n); if (HERE()) this.draw(); } catch (e) { setTimeout(() => { throw e; }); }          // um tropeço no desenho não pode calar o apito: o laço continua
    }
    const hot = n && ["Matchmaking", "ReadyCheck", "ChampSelect", "GameStart"].includes(n.phase);
    this.timer = setTimeout(() => this.tick(), document.hidden ? 5000 : this.fails ? 2000 : hot ? 800 : n?.hud ? 1500 : 2500);
  },
  /** O que mudou desde a última olhada e merece um aviso. */
  feel(n) {
    const d = n.draft, is = { phase: n.phase, ban: !!d?.ban?.now, turn: !!(d?.turn?.now && !d.ban) };
    if (is.phase === "ChampSelect" && this.was.phase !== "ChampSelect") {
      Object.assign(this, { mark: 0, peek: false, spell: null, find: "", rival: 0, book: null, wrote: null });
      if (this.was.phase && !HERE()) location.hash = "#agora";
    }
    if (is.ban && !this.was.ban || is.turn && !this.was.turn) this.ring("vez");
    if (d?.ban?.champ && !this.mark) this.mark = d.ban.champ;
    document.body.classList.toggle("playing", !!n.hud);
    if (n.lobby && S && D && !this.ready) { this.ready = document.createElement("div"); if (S.icon != null) this.ready.innerHTML = FACE(); }        // o ícone já baixa enquanto você está no saguão
    this.was = is; this.found(n.phase === "ReadyCheck" ? n.lobby : null); this.awake(BUSY.has(n.phase)); this.hush();           // bloquear o celular corta o som: se ele não voltou sozinho, o pedido de toque reaparece
  },
  /** A partida encontrada passa por cima de qualquer tela, porque ela só espera uns segundos. No meio, o ícone da sua conta; em volta, os riscos que vão apagando são o tempo que resta. */
  found(q) {
    const box = $("#found"), is = !q ? "" : q.answer || "achou";
    if (is === "achou") { if (Date.now() - this.rung > 1700) { this.rung = Date.now(); this.ring("achou"); } } else this.rung = 0;
    const known = S && D && S.icon != null, face = $(".mface", box);           // aberta bem na hora, a página pode achar a partida antes de saber qual é o ícone
    if (known && face && $(".lion", face)) face.innerHTML = FACE();
    if ((box.dataset.is || "") === is) return;
    box.dataset.is = is; box.hidden = !is; if (!is) { box.innerHTML = ""; return; }
    if (!box.firstChild) {
      this.born = Date.now();
      const round = "M155 19a136 136 0 1 1 0 272a136 136 0 1 1 0-272", tick = `d="${round}" pathLength="72" stroke-dasharray=".2 .8" stroke-dashoffset=".1"`, rhomb = 'd="M155-14 324 155 155 324-14 155z"';
      box.innerHTML = `<div class="medal"><span class="mface">${known ? FACE() : '<img class="lion" src="/logo.svg" alt="">'}</span><svg viewBox="0 0 310 310" aria-hidden="true">
          <mask id="resta" maskUnits="userSpaceOnUse" x="0" y="0" width="310" height="310"><path class="fuse" d="${round}" fill="none" stroke="#fff" stroke-width="22" pathLength="1" stroke-dasharray="1" style="animation-delay:-${Math.min(11, q.time || 0)}s"/></mask>
          <path class="mwave" ${rhomb}/><path class="mframe" ${rhomb}/><path class="mrim" d="M155 33a122 122 0 1 1 0 244a122 122 0 1 1 0-244"/><path class="ticks" ${tick}/><path class="ticks lit" ${tick} mask="url(#resta)"/>
          <path class="yes" d="m116 159 28 29 54-62" pathLength="1"/><path class="no" d="m126 126 58 58m0-58-58 58" pathLength="1"/></svg></div>
        <h1></h1><p></p><div class="choice"><button class="nope" data-queue="recusar">Recusar</button><button class="yep" data-queue="aceitar"><span>Aceitar</span></button></div>`;
    }
    const [title, text] = { achou: ["Partida encontrada", q.queue], sim: ["Aceita", "Esperando os outros"], nao: ["Recusada", "Você saiu desta"] }[is];
    $("h1", box).textContent = title; $("p", box).textContent = text || ""; box.querySelectorAll("button").forEach(b => { b.disabled = is !== "achou"; });
  },
  async queue(b) {
    if (b.dataset.queue === "recusar" && Date.now() - this.born < 700) return;                        // a tela apareceu debaixo do seu dedo: isso não foi uma recusa
    b.disabled = true;
    try { await api("/api/queue", { do: b.dataset.queue }); } catch (e) { toast(e.message); }
    b.disabled = false; this.tick();
  },

  // ---------- som e tela acesa ----------
  // O navegador só solta som e vídeo depois de um toque na página, então o primeiro toque em qualquer lugar liga os dois
  wake() {
    if (this.opt("som")) { const A = window.AudioContext || window.webkitAudioContext; if (A) { this.audio ||= new A(); if (this.audio.state !== "running") this.audio.resume().then(() => this.hush()).catch(() => {}); } }
    this.touched = true; this.awake(BUSY.has(this.now?.phase)); this.hush();
  },
  hush() {
    const box = $("#hush"), off = this.opt("som") && this.audio?.state !== "running";
    if (box.hidden === off) { box.hidden = !off; box.innerHTML = off ? "<p>Toque em qualquer lugar para eu poder apitar.</p>" : ""; }
  },
  ring(kind) {
    navigator.vibrate?.(kind === "achou" ? [320, 110, 320] : [160, 80, 160]);
    const c = this.audio; if (!this.opt("som") || c?.state !== "running") return;
    const t = c.currentTime + .02;
    for (const [at, f] of kind === "achou" ? [[0, 784], [.15, 988], [.3, 1319], [.6, 1319]] : [[0, 659], [.17, 988]]) {
      const o = c.createOscillator(), g = c.createGain(); o.type = "triangle"; o.frequency.value = f;
      g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(.7, t + at + .015); g.gain.exponentialRampToValueAtTime(.001, t + at + .42);
      o.connect(g).connect(c.destination); o.start(t + at); o.stop(t + at + .45);
    }
  },
  /** Sem https o navegador não tem o comando de manter a tela acesa. O que segura é um vídeo tocando: liso, da cor do fundo, atrás de tudo. O iPhone só aceita vídeo com faixa de som. */
  awake(on) {
    on = on && this.touched && this.opt("aceso");
    if (navigator.wakeLock) { if (on && !this.lock && !document.hidden) navigator.wakeLock.request("screen").then(l => { this.lock = l; l.onrelease = () => { this.lock = null; }; }).catch(() => {}); else if (!on) this.lock?.release(); return; }
    if (!on) return this.vid?.pause();
    if (!this.vid) {
      const v = this.vid = Object.assign(document.createElement("video"), { id: "awake", src: APPLE ? "/aceso-som.mp4" : "/aceso.mp4", muted: !APPLE, loop: !APPLE, playsInline: true, disablePictureInPicture: true, ariaHidden: "true" });
      v.setAttribute("playsinline", ""); if (APPLE) v.ontimeupdate = () => { if (v.currentTime > 9) v.currentTime = .1; };
      document.body.prepend(v);
    }
    if (this.vid.paused) this.vid.play().catch(() => {});
  },

  // ---------- a tela Agora ----------
  views: {
    agora: async () => { if (!$("#ph")) main.innerHTML = ""; main.onclick = e => PHONE.click(e) || nowClick(e); if (PHONE.now) PHONE.draw(); await PHONE.tick(); },
    caderno: async () => { main.innerHTML = '<h1>Caderno</h1><div id="out"></div>'; await viewDuels(); document.querySelectorAll("[data-jot]").forEach(grow); },
    mais: async () => PHONE.more(),
    ajustes: async () => PHONE.more(),
  },
  routed(v) {
    const own = { partida: "partidas", placar: "partidas" }[v] || v, tabs = [...document.querySelectorAll(".tabbar a")], at = tabs.find(a => a.hash === "#" + own) || tabs.at(-1);
    tabs.forEach(a => a === at ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")); this.bar();
  },
  /** Troca só o pedaço que mudou: quem está digitando não perde o teclado, e a lista não pula. */
  draw() {
    const n = this.now; if (!n || !S || !D || !HERE()) return;                 // a primeira olhada pode chegar antes do resto do app
    let root = $("#ph"); if (!root) { main.innerHTML = '<div id="ph"></div>'; root = $("#ph"); }
    let prev = null;
    for (const [id, what] of [...(S.demo ? [["cena", this.scenes(n)]] : []), ...this.compose(n)]) {
      if (!what) continue;
      let el = [...root.children].find(x => x.dataset.p === id); if (!el) { el = document.createElement("div"); el.dataset.p = id; }
      const want = prev ? prev.nextSibling : root.firstChild; if (el !== want) root.insertBefore(el, want);
      if (typeof what === "function") what(el); else if (el.now !== what) { el.now = what; el.innerHTML = what; }
      prev = el;
    }
    while (prev ? prev.nextSibling : root.firstChild) (prev ? prev.nextSibling : root.firstChild).remove();
    this.bar(); this.beat();
  },
  scenes: n => `<label class="field scene"><span>Cena do modo demo</span><select data-scene>${Object.entries({ saguao: "Saguão", fila: "Na fila", achou: "Partida encontrada", ...SCENES, aramcartas: "ARAM com cartas de campeão" }).map(([k, t]) => `<option value="${k}" ${k === n.scene ? "selected" : ""}>${t}</option>`).join("")}</select></label>`,
  compose(n) { return n.hud ? this.game(n) : n.draft ? this.select(n) : n.waits ? [["arena", arenaWait(n)]] : n.load ? this.load(n) : this.idle(n); },

  idle(n) {
    const q = n.lobby || {}, over = ["EndOfGame", "WaitingForStats", "PreEndOfGame"].includes(n.phase); this.recent();
    const head = n.phase === "Matchmaking" ? `<div class="resting"><h1>Procurando partida</h1><b class="num huge" data-since="${this.steady("fila", this.pc() - (q.time || 0))}"></b><p class="dim">${esc(q.queue || "")}${q.eta ? `. O LoL estima ${clock(q.eta)}` : ""}</p><p>Pode largar o PC. Quando achar, eu apito aqui, desde que esta tela fique aberta.</p><button class="btn big" data-queue="sair">Sair da fila</button></div>`
      : n.phase === "Lobby" ? `<div class="resting"><h1>No saguão</h1><p class="dim">${esc(q.queue || "")}${q.n > 1 ? `, ${q.n} no grupo` : ""}</p>${q.able ? '<button class="btn main big" data-queue="entrar">Entrar na fila</button>' : `<p>${q.custom ? "Partida personalizada começa pelo PC." : q.leader === false ? "Quem começa a fila é o dono do grupo. Quando a partida aparecer, eu aviso aqui." : "O LoL ainda não deixa começar. Confira no PC se falta escolher as rotas ou alguém entrar."}</p>`}</div>`
      : n.phase === "ReadyCheck" ? "<div class='resting'><h1>Partida encontrada</h1></div>"
      : `<div class="resting"><h1>${over ? "Partida encerrada" : n.phase === "InProgress" ? "Partida em andamento" : S.client_open ? "Sem saguão aberto" : "O LoL está fechado"}</h1><p>${over ? "A análise abre aqui sozinha, assim que a partida entrar no histórico." : n.phase === "InProgress" ? "Esperando o jogo liberar os dados." : S.client_open ? "Abra um saguão no PC. Fila, ban, pick e as anotações da rota aparecem aqui." : "Abra o cliente no PC. Fila, ban, pick e as anotações da rota aparecem aqui."}</p></div>`;
    return [["topo", head], ["treino", focusLine(n.focus)], ["par", pairBox(n.pair)], ["ultima", this.last?.length ? `<section class="panel"><div class="headline"><h2>Última partida</h2><a href="#partidas">Ver todas</a></div><div class="games short" style="margin:0">${gameRow(this.last[0])}</div></section>` : ""]];
  },
  async recent() { if (this.asked && this.count === S.mine && Date.now() - this.asked < 600000) return; this.asked = Date.now(); this.count = S.mine; try { this.last = await fetch(this.base + "/api/matches").then(r => r.json()); if (HERE()) this.draw(); } catch { /* fica sem ela */ } },

  // ---------- seleção ----------
  /** O que o seu dedo faz agora: banir, escolher, ou nada. */
  pad(d) {
    if (!d || d.other) return null;
    if (d.ban && !this.peek && d.phase !== "PLANNING") return { kind: "ban", now: d.ban.now, id: d.bans?.includes(this.mark) ? 0 : this.mark };
    return d.turn ? { kind: "pick", now: d.turn.now && !d.ban, id: d.hover } : null;
  },
  select(n) {
    const d = n.draft, p = this.pad(d), ends = d.ends ? `<b class="num left" data-ends="${d.ends}"></b>` : "", role = d.role && !d.aram && !d.arena && !d.loose ? `Você joga ${AT[d.role]}${d.foe ? `, contra ${esc(cname(d.foe))}` : ""}.` : d.loose ? esc(d.loose) : d.arena ? "Arena" : d.aram ? "ARAM" : "";
    if (d.other) return [["fora", outBox(d)]];
    const mine = d.locked || d.aram && d.hover || d.arena && d.champ || d.sure && d.champ;
    const title = p?.kind === "ban" ? p.now ? "Sua vez de banir" : "Banimentos" : p ? p.now ? "Sua vez de escolher" : d.ban || d.phase === "PLANNING" ? "Mostre quem você quer jogar" : "Sua vez já vem" : mine ? d.locked ? `${esc(cname(mine))} confirmado` : `Você está de ${esc(cname(mine))}` : d.brave ? "Bravura confirmada" : "Seleção aberta";
    const out = [["topo", `<header class="stagehead ${p?.now ? "hot" : ""}"><div><h1>${title}</h1><p class="dim">${role}</p></div>${ends}</header>`]];
    if (d.error) out.push(["erro", `<p class="down">${esc(d.error)}</p>`]);
    const sides = [["Seu time", d.allies], ["Eles", d.enemies], ["Banidos", d.bans]].filter(x => x[1]?.length);
    if (p) {
      if (d.ban && d.turn && d.phase !== "PLANNING") out.push(["modo", seg("oque", { ban: "Banir", pick: "Mostrar meu pick" }, p.kind)]);
      out.push(["mesa", sides.length ? `<div class="sides">${sides.map(([t, l]) => `<div><small>${t}</small><span class="row">${l.map(c => champ(c, 30)).join("")}</span></div>`).join("")}</div>` : ""]);
      if (d.given?.length) out.push(["dadas", `<div class="cards3">${d.given.map(c => `<button data-take="${c.champ}" aria-pressed="${c.champ === d.hover}">${champ(c.champ, 72)}<b>${esc(cname(c.champ))}</b><small class="num">${c.wr ? `${pct(c.wr)} no ARAM` : "sem dado"}</small></button>`).join("")}</div>`]);
      else { out.push(["ideias", this.ideas(n, d, p)]); out.push(["todos", el => this.grid(el, d, p)]); }
      return out;
    }
    if (d.aram) out.push(["banco", this.bench(d)]);
    const lane = d.locked && d.role && !d.loose;                               // só onde existe rota
    if (lane) {
      const foes = this.others(d.foe, d.enemies);
      out.push(...this.reading(briefBox(d.brief, n.ai) || (d.foe ? "" : '<p class="note">O seu rival ainda não apareceu. O resumo da rota entra aqui quando ele aparecer.</p>'), foes, d.foe, d.duel));
    }
    out.push(["feiticos", this.spells(d)]);
    if (mine) out.push(["mandou", d.arena ? sentBox(d, d.champ, "ARENA", null, n) + arenaSheet(d.sheet) : d.aram ? sentBox(d, d.hover, "ARAM", null, n) : `<p class="said">${n.sent?.champ === mine ? esc(sentText(n.sent)) : S.config.auto_build ? "Enviando a build." : "O envio automático está desligado no PC. Escolha uma e importe."}</p>`]);
    if (d.brave) out.push(["brava", braveBox(n)]);
    if (mine && !d.aram && !d.arena) out.push(["build", el => this.build(el, { champ: mine, role: d.role, enemy: d.foe, foes: d.enemies, where: "selecao", spells: d.spells, sent: n.sent, ai: n.ai })]);
    if (d.aram && d.hover) out.push(["fichas", `<p><a class="btn big" href="#escolher/aram" data-aram="${d.hover}">Builds e cartas de ${esc(cname(d.hover))}</a></p>`]);
    if (d.seats) out.push(["rotas", this.more1("rotas", "Quem joga em cada rota", seatsBox(d.seats))]);
    if (lane) out.push(["draft", this.more1("draft", "O draft inteiro", chanceBox(d.chance) + edgeBox(d.chance) + mixBox(d.teams?.ours, d.teams?.theirs) + pairsBox(d.teams) + spareBox(d.spare) + planBox(d.plan, d.brief) + notesBox(d.plan?.notes))]);
    return out;
  },
  /** As sugestões, no tamanho do dedo. Tocar mostra para o time; quem confirma é o botão de baixo. */
  ideas(n, d, p) {
    const row = (id, name, why, seal = "", off = "") => `<li><button class="sug" data-take="${id}" aria-pressed="${id === p.id}" ${off ? "disabled" : ""}>${champ(id, 50)}<span><b>${name}</b><small>${off || why}</small></span>${seal}</button></li>`;
    if (p.kind === "ban") {
      const want = new Set(d.allies || []), l = (d.ban_ideas || []).filter(b => !d.bans.includes(b.champ)).slice(0, 6);
      return l.length ? `<h2>Os que mais atrapalham você</h2><ul class="sugs">${l.map(b => row(b.champ, esc(cname(b.champ)), want.has(b.champ) ? '<em class="down">alguém do seu time quer jogar com ele</em>' : esc(upper(b.why)) + ".")).join("")}</ul>` : d.loose || d.arena ? "" : '<p class="dim">Vendo quem mais atrapalha você.</p>';
    }
    if (d.loose || d.arena || !d.picks) return "";
    const l = (anyPick ? d.any : d.picks) || [];
    return `<div class="headline"><h2>Melhores para esta partida</h2>${seg("who", { meus: "Meus", todos: "Todos" }, anyPick ? "todos" : "meus")}</div>${d.busy && !l.length ? '<p class="dim">Fazendo a conta com quem está na mesa.</p>' : ""}
      <ul class="sugs">${l.slice(0, 8).map(c => row(c.champ, `${esc(cname(c.champ))}${c.new ? ' <span class="tag quiet">novo para você</span>' : ""}`, `${esc(upper(c.why.slice(0, 2).join("; ")))}.${c.but?.length ? ` <em class="down">Contra: ${esc(c.but[0])}.</em>` : ""}`, gauge(c.score, 42), d.free?.length && !d.free.includes(c.champ) ? "Não está na sua conta" : "")).join("")}</ul>
      ${n.ai?.pick ? adviceBox(n.ai.pick, id => `<button class="btn" data-take="${id}">Mostrar</button>`) : S.config.ai && !d.ban ? '<button class="btn" data-advise>Pedir a opinião da IA</button>' : ""}`;
  },
  /** Todos os campeões. É montada uma vez por seleção, e depois só acende e apaga: assim o que você digitou na busca fica. */
  grid(el, d, p) {
    if (!el.firstChild) {
      const all = Object.entries(D.champs).map(([id, c]) => [+id, c.name]).sort((a, b) => a[1].localeCompare(b[1], "pt-BR"));
      el.innerHTML = `<h2>Todos os campeões</h2><input type="search" class="seek" placeholder="Buscar campeão" aria-label="Buscar campeão" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search"><div class="champs">${all.map(([id, name]) => `<button type="button" data-take="${id}" data-name="${plain(name)}">${champ(id, 56)}<small>${esc(name)}</small></button>`).join("")}</div><p class="dim none" hidden>Nenhum campeão com esse nome.</p>`;
      const box = $("input", el); box.value = this.find; box.oninput = () => { this.find = box.value; this.sift(el); }; box.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); box.blur(); } };
      this.sift(el);
    }
    const out = new Set(p.kind === "ban" ? d.bans : d.taken), free = p.kind === "pick" && d.free?.length ? new Set(d.free) : null;
    for (const b of el.querySelectorAll("[data-take]")) { const id = +b.dataset.take, off = out.has(id) || free && !free.has(id); if (b.disabled !== !!off) b.disabled = !!off; const on = String(id === p.id); if (b.getAttribute("aria-pressed") !== on) b.setAttribute("aria-pressed", on); }
  },
  sift(el) { const q = plain(this.find); let any = false; for (const b of el.querySelectorAll("[data-name]")) { b.hidden = !!q && !b.dataset.name.includes(q); any ||= !b.hidden; } $(".none", el).hidden = any; },
  /** A barra do polegar: quem está marcado e o botão que decide. */
  bar() {
    const box = $("#act"), d = HERE() && this.now && !this.now.hud ? this.now.draft : null, p = this.pad(d); let html = "";
    if (p) {
      const name = p.id ? esc(cname(p.id)) : "", ban = p.kind === "ban";
      html = `${p.id ? champ(p.id, 48) : '<span class="pic" style="--s:48px">?</span>'}<span><b>${name || (ban ? "Quem sai?" : "Quem vai?")}</b><small>${!p.id ? "Toque em um campeão" : p.now ? ban ? "Marcado para o banimento" : "Falta só confirmar" : ban ? "Espere a hora do ban" : "O time já está vendo"}</small></span><button class="btn main ${ban ? "ban" : ""}" data-lock ${!p.id || !p.now || this.acting ? "disabled" : ""}>${ban ? "Banir" : "Confirmar"}</button>`;
    }
    skyNow(p?.kind, p?.now);                                                     // no celular quem manda na cor é o que o dedo está fazendo: até na fase de ban, mostrar o pick é azul
    if (box.dataset.now !== html) { box.dataset.now = html; box.innerHTML = html; box.hidden = !html; document.body.classList.toggle("acting", !!html); }
    if (!box.onclick) box.onclick = e => { if (e.target.closest("[data-lock]")) this.lockIn(); };
  },
  async take(id) {
    const d = this.now?.draft, p = this.pad(d); if (!p || this.acting) return;
    if (p.kind === "ban") { this.mark = id; this.draw(); if (!p.now) return; } else d.hover = id;
    this.draw();
    try { await api(p.kind === "ban" ? "/api/ban" : "/api/pick", { champ: id }); } catch (e) { toast(e.message); }
    this.tick();
  },
  async lockIn() {
    const p = this.pad(this.now?.draft); if (!p?.id || !p.now || this.acting) return;
    this.acting = true; this.bar();
    try { await api(p.kind === "ban" ? "/api/ban" : "/api/pick", { champ: p.id, lock: true }); toast(p.kind === "ban" ? `${cname(p.id)} banido.` : `${cname(p.id)} confirmado.${S.config.auto_build ? " A build já está indo." : ""}`); if (p.kind === "ban") this.mark = 0; } catch (e) { toast(e.message); }
    this.acting = false; this.bar(); setTimeout(() => this.tick(), 200);
  },
  bench(d) {
    const l = d.bench_power || [];
    return `<ul class="benched">${l.map(b => `<li class="${b.mine ? "mine" : ""}">${champ(b.champ, 54)}<span><b>${esc(cname(b.champ))}</b><small class="num ${b.wr >= .51 ? "up" : b.wr && b.wr < .49 ? "down" : ""}">${b.wr ? `${pct(b.wr)} de vitória no ARAM` : "sem dado no ARAM"}</small></span>${b.mine ? '<span class="tag">com você</span>' : `<button class="btn" data-grab="${b.champ}">Pegar</button>`}</li>`).join("")}</ul>${d.rolls ? `<button class="btn big" data-roll>Sortear outro${d.rolls > 1 ? ` (${d.rolls})` : ""}</button>` : ""}`;
  },
  spells(d) {
    if (!d.spells?.every(Boolean) || d.arena) return "";                       // na Arena eles são fixos
    const set = (d.aram ? [4, 32, 14, 3, 6, 7, 21, 1, 13] : [4, 14, 12, 11, 7, 3, 6, 21, 1]).filter(id => D.spells[id]);
    return `<section class="panel"><h2>Feitiços</h2><div class="spellrow">${["D", "F"].map((k, i) => `<button data-spell="${i}" aria-expanded="${this.spell === i}">${spellPic(d.spells[i], 46)}<span><b>${esc(D.spells[d.spells[i]]?.name || "")}</b><small>na tecla ${k}</small></span></button>`).join("")}<button class="btn" data-swap>Inverter</button></div>
      ${this.spell == null ? "" : `<div class="spellset">${set.map(id => `<button data-put="${id}" aria-pressed="${id === d.spells[this.spell]}">${spellPic(id, 46)}<small>${esc(D.spells[id].name)}</small></button>`).join("")}</div>`}</section>`;
  },
  /** A escolha de build, dobrada: ela é comprida, e pergunta muita coisa ao PC. Só trabalha aberta. */
  build(el, ctx) { if (!el.firstChild) el.innerHTML = `<details class="fold" data-fold="build" ${this.fold.build ? "open" : ""}><summary>Builds e runas</summary><div class="panel bpslot"></div></details>`; if (this.fold.build && ctx.champ && ctx.role) picker.show($(".bpslot", el), ctx); },
  more1(k, title, html) { return html ? `<details class="fold" data-fold="${k}" ${this.fold[k] ? "open" : ""}><summary>${title}</summary>${html}</details>` : ""; },

  // ---------- a rota: carregando e em partida ----------
  others: (foe, l) => [...new Set([foe, ...(l || [])].filter(Boolean).map(Number))],
  load(n) {
    const l = n.load, foes = this.others(l.foe, l.theirs);
    return [["topo", this.versus(l.champ, l.foe, "Carregando", "A hora boa de ler com calma.")], ...this.reading(briefBox(l.brief, n.ai), l.foe ? foes : [], l.foe, l.duel)];
  },
  /** O resumo da rota e as suas anotações. Já anotou algo sobre ele? Então a sua letra vem primeiro. A ordem é decidida uma vez por partida, para a caixa não fugir do dedo enquanto você escreve. */
  reading(brief, foes, foe, duel) {
    if (foe && this.wrote?.foe !== foe) this.wrote = { foe, yes: !!duel?.text };
    const two = [["resumo", brief], ...(foes.length ? [["notas", el => this.notes(el, foes, foe, duel)]] : [])]; return this.wrote?.yes ? two.reverse() : two;
  },
  versus: (me, foe, title, text) => `<header class="versushead">${champ(me, 56)}<div><h1>${title}</h1><p class="dim">${text}</p></div>${foe ? champ(foe, 56) : ""}</header>`,
  game(n) {
    const h = n.hud, m = n.game || {}, at = this.steady("jogo", this.pc() - h.t), clockOf = `<span class="num" data-since="${at}"></span>`;
    if (!h.rift) return [["topo", this.versus(m.champ, 0, clockOf, esc(h.name || ""))], ["tudo", inGame(n)]];            // ARAM, Arena e os outros já cabem bem no celular do jeito que são
    const { farm: f, gold: g, skill, item: it, objs: o } = h, tone = v => v < 0 ? "down" : v > 0 ? "up" : "", foes = this.others(m.foe, Object.values(m.theirs || {}));
    const until = x => `<span class="num" data-until="${this.steady("o" + x, at + x)}" data-done="no mapa"></span>`;
    const next = skill || it ? `<section class="panel nextup"><h2>Seu próximo passo</h2>${skill ? `<div class="row"><b class="keycap ${skill.free ? "on" : ""}">${skill.key}</b><span>${skill.free ? "Suba agora" : "Próximo ponto"}<small class="dim">${skill.order.length ? "Maximize " + skill.order.join(", ") : ""}</small></span></div>` : ""}${it ? it.list.map(i => `<div class="row">${icon(i.id, 44)}<span>${esc(i.name)}<small class="dim">${i.miss ? `faltam ${nf(i.miss)} de ouro` : "já dá para comprar"}</small></span></div>`).join("") : ""}</section>` : "";
    const objs = o ? `<section class="panel"><h2>Objetivos</h2>${o.buff ? `<p class="buff ${o.buff.ours ? "up" : "down"}"><b>${esc(o.buff.name)} ${o.buff.ours ? "de vocês" : "deles"}</b> por mais ${until(o.buff.until)}</p>` : ""}<ul class="mini one">${o.next.map(x => `<li><span><b>${esc(x.name)}</b></span>${until(x.at)}</li>`).join("")}${o.down.map(x => `<li><span class="dim">${esc(x.name)} volta</span>${until(x.at)}</li>`).join("")}${o.drakes ? `<li><span class="dim">Dragões</span><span class="num">${o.drakes[0]} a ${o.drakes[1]}</span></li>` : ""}</ul></section>` : "";
    const nums = [f && [f.diff ? sign(f.diff) : "0", `${Math.abs(f.diff) < 2 ? "farm na meta" : f.diff < 0 ? "de farm abaixo da meta" : "de farm acima da meta"}`, Math.abs(f.diff) < 2 ? "" : tone(f.diff)], g && [g.team ? sign(g.team) : "0", g.team ? `de ouro em itens, seu time ${g.team > 0 ? "na frente" : "atrás"}` : "ouro em itens igual", tone(g.team)]].filter(Boolean);
    return [["topo", this.versus(m.champ, m.foe, clockOf, `${h.level ? `Nível ${h.level}` : "Em partida"}${m.foe ? `, contra ${esc(cname(m.foe))}` : ""}`)], ["tilt", soreBox(h.tilt)], ["erro", m.error ? `<p class="down">${esc(m.error)}</p>` : ""],
      ...(m.drill ? [["treino", drillBox(m.combos, m.champ)]] : []), ...(foes.length ? [["notas", el => this.notes(el, foes, m.foe, m.duel)]] : []),
      ["resumo", briefBox(m.brief, n.ai, h.level)], ["passo", next], ["objetivos", objs],
      ["numeros", nums.length ? `<div class="nums2">${nums.map(([v, t, c]) => `<div><b class="num ${c}">${v}</b><small>${t}</small></div>`).join("")}</div>` : ""],
      ["build", el => this.build(el, { champ: m.champ, role: m.role, enemy: m.foe, foes, where: "partida", sent: n.sent, ai: n.ai })],
      ["respostas", this.more1("respostas", "Se alguém deles crescer", spareBox(m.spare) + (m.needs ? answersBox(m.answers, m.needs) : ""))],
      ["rotas", m.seats ? this.more1("rotas", "Quem joga em cada rota", seatsBox(m.seats)) : ""],
      ["times", this.more1("times", "Os dois times", (h.damage ? mixBox(h.damage.ours, h.damage.theirs, { hold: h.damage.hold }) : "") + pairsBox(m.teams) + scoutBox(n.scout))]];
  },
  /** As anotações: sempre abertas, do rival da rota ou de qualquer um dos cinco. Guardam sozinhas, no mesmo caderno do PC. */
  notes(el, foes, foe, duel) {
    const who = foes.includes(this.rival) ? this.rival : foe || foes[0], key = `${who}|${foes}`;
    const page = { ...(who === foe && duel || this.book?.find(d => d.champ === who) || { champ: who, n: 0, w: 0, gd: null, games: [], text: "" }) }; if (this.typed[who]) page.text = this.typed[who][0];
    if (el.key !== key) {
      el.key = key;
      el.innerHTML = `<section class="panel notes"><h2>Contra ${esc(cname(who))}</h2><p class="dim rec"></p>${jotBox(page, "O que lembrar")}
        <div class="phrases">${PHRASES.map(t => `<button type="button" data-phrase="${t}">${t}</button>`).join("")}</div>
        ${foes.length > 1 ? `<div class="whos"><small class="dim">Anotar sobre outro deles</small><span class="row">${foes.map(c => `<button type="button" data-rival="${c}" aria-pressed="${c === who}" aria-label="${esc(cname(c))}">${champ(c, 40)}</button>`).join("")}</span></div>` : ""}</section>`;
      grow($("textarea", el));
    }
    const rec = $(".rec", el), say = `${upper(record(page))}${page.gd == null ? "" : `, ${goldAt14(page)}`}.`; if (rec.textContent !== say) rec.textContent = say;
    const box = $("textarea", el), mine = this.typed[who];                     // anotou no PC enquanto isso? O texto novo entra, se você não estiver escrevendo aqui
    if (document.activeElement !== box && !jots[who] && box.value !== page.text) { box.value = page.text; grow(box); }
    if (mine && !jots[who] && Date.now() - mine[1] > 6000) { if (who === foe) delete this.typed[who]; else this.pages(); }        // já foi guardado: daqui em diante vale o que o PC disser
  },
  /** O caderno inteiro, para anotar sobre quem não é o seu rival. */
  async pages() {
    if (this.asking) return; this.asking = true; const at = Date.now();
    try { this.book = await fetch(this.base + "/api/duels").then(r => r.json()); for (const k in this.typed) if (!jots[k] && at - this.typed[k][1] > 3000) delete this.typed[k]; const el = $('[data-p="notas"]'); if (el && !el.contains(document.activeElement)) el.key = null; this.draw(); } catch { /* na próxima */ }
    this.asking = false;
  },
  phrase(b) {
    const box = $("textarea", b.closest(".notes")), t = b.dataset.phrase; if (box.value.includes(t)) return;
    box.value = box.value.trimEnd() + (box.value.trim() ? "\n" : "") + t; box.dispatchEvent(new Event("input", { bubbles: true }));
  },

  // ---------- os toques da tela Agora ----------
  /** Devolve true quando o toque era daqui. O resto é das peças do PC. */
  click(e) {
    const hit = s => e.target.closest(s), take = hit("[data-take]"), what = hit('[data-seg="oque"] button'), grab = hit("[data-grab]"), put = hit("[data-put]"), sp = hit("[data-spell]"), who = hit("[data-rival]"), say = hit("[data-phrase]");
    if (take) return this.take(+take.dataset.take), true;
    if (what) return this.peek = what.dataset.v === "pick", this.draw(), true;
    if (sp) return this.spell = this.spell === +sp.dataset.spell ? null : +sp.dataset.spell, this.draw(), true;
    if (put) { const d = this.now.draft, id = +put.dataset.put, i = this.spell, both = d.spells.includes(id); this.spell = null; if (id !== d.spells[i]) this.send("/api/spells", both ? { swap: true } : { ids: d.spells.map((s, k) => k === i ? id : s) }); else this.draw(); return true; }
    if (grab) return this.send("/api/bench", { champ: +grab.dataset.grab }, grab), true;
    if (hit("[data-roll]")) return this.send("/api/reroll", {}, hit("[data-roll]")), true;
    if (say) return this.phrase(say), true;
    if (who) { this.rival = +who.dataset.rival; this.draw(); if (!this.book) this.pages(); return true; }
    return false;
  },
  async send(path, body, b) { if (b) b.disabled = true; try { await api(path, body); } catch (e) { toast(e.message); } if (b) b.disabled = false; setTimeout(() => this.tick(), 250); },

  // ---------- relógios ----------
  pc() { return Date.now() / 1000 + this.off; },
  /** Um relógio que não treme a cada leitura: só anda quando a diferença é de verdade. */
  steady(k, v) { const was = this.zero[k]; return this.zero[k] = was !== undefined && Math.abs(was - v) < 2.2 ? was : Math.round(v * 10) / 10; },
  beat() {
    const t = this.pc(), put = (x, s) => { if (x.textContent !== s) x.textContent = s; };
    for (const x of document.querySelectorAll("[data-ends]")) { const s = Math.ceil(+x.dataset.ends - t); put(x, s > 0 && s < 200 ? String(s) : ""); x.classList.toggle("low", s <= 10); }
    for (const x of document.querySelectorAll("[data-since]")) put(x, clock(Math.max(0, t - x.dataset.since)));
    for (const x of document.querySelectorAll("[data-until]")) { const s = x.dataset.until - t; put(x, s > 0 ? clock(s) : x.dataset.done || ""); }
  },

  // ---------- mais ----------
  more() {
    const link = (h, t, s) => `<li><a href="#${h}"><b>${t}</b><small>${s}</small></a></li>`, solo = matchMedia("(display-mode:standalone)").matches || navigator.standalone;
    main.innerHTML = `<h1>Mais</h1><ul class="links">${link("inicio", "Início", "Elo, calendário e com quem você ganha")}${link("escolher", "Campeões", "Picks, builds, tier list, ARAM e Arena")}${link("draft", "Simulador", "Monte um draft e veja a chance")}${link("highlights", "Highlights", "Os seus clipes")}${link("estilo", "Meu estilo", "Como você joga perto dos outros")}</ul>
      <section class="panel thisfone"><h2>Este celular</h2>
        <label><input type="checkbox" data-opt="som" ${this.opt("som") ? "checked" : ""}><span>Apitar<small>quando achar partida e quando chegar a sua vez</small></span></label>
        <label><input type="checkbox" data-opt="aceso" ${this.opt("aceso") ? "checked" : ""}><span>Manter a tela acesa<small>da fila até o fim da partida${APPLE ? ". No iPhone, isso pausa a música que estiver tocando nele" : ""}</small></span></label>
        <div class="row"><button class="btn" data-beep>Testar o apito</button><button class="btn" data-leave>Desconectar este celular</button></div>
        <p class="help">Com o celular bloqueado, ou em outro aplicativo, o navegador para tudo e ele não apita.</p></section>
      ${solo ? "" : `<section class="panel"><h2>Ícone na tela de início</h2><p>${APPLE ? "No Safari, toque em Compartilhar e depois em Adicionar à Tela de Início." : "No menu do navegador, toque em Adicionar à tela inicial."} Na próxima vez, é só abrir pelo ícone, com o PC ligado.</p></section>`}
      <p class="help">Nome Banido ${esc(S.app)}, ligado ao seu PC${S.riot_id ? `, na conta ${esc(myName())}` : ""}. O resto dos ajustes fica nele.</p>`;
    main.onclick = async e => {
      if (e.target.closest("[data-beep]")) { this.wake(); await this.audio?.resume?.().catch(() => {}); this.ring("achou"); if (!this.opt("som")) toast("O apito está desligado."); }
      if (e.target.closest("[data-leave]") && confirm("Desconectar este celular? Para voltar, é preciso ler o código de novo no PC.")) { await fetch(this.base + "/sair", { method: "POST", headers: { "X-Fita": "1" }, body: "{}" }).catch(() => {}); this.gone("Celular desconectado."); }
    };
    main.onchange = e => { const k = e.target.dataset.opt; if (k) { this.opt(k, e.target.checked); this.awake(BUSY.has(this.now?.phase)); this.hush(); } };
  },
};
const FACE = () => mePic(0).replace(/^<span[^>]*>[^<]*/, "").replace(/<\/span>$/, "");               // só a imagem do ícone da conta, com o mesmo plano B do PC para ícone recém-lançado
const HERE = () => (location.hash.slice(1) || "agora").split("/")[0] === "agora";
const BUSY = new Set(["Lobby", "Matchmaking", "ReadyCheck", "ChampSelect", "GameStart", "InProgress", "Reconnect"]);          // enquanto for uma destas, a tela fica acesa
const APPLE = /iPhone|iPad|iPod/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
const PHRASES = ["Forte no nível 2", "Cuidado no nível 6", "Jogar recuado", "Dá para trocar", "Guardar o Flash", "Só farmar", "Pedir ajuda cedo", "Fica fraco se perder a rota"];
const grow = t => { t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; };          // a caixa cresce com o texto: anotação com barra de rolagem ninguém lê
document.addEventListener("change", async e => { const s = e.target.closest?.("[data-scene]"); if (!s) return; try { await api("/api/demo", { scene: s.value }); } catch (x) { toast(x.message); } s.blur(); setTimeout(() => PHONE.tick(), 900); });
