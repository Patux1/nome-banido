"use strict";
// Escolher e confirmar o campeão sem ir para o cliente. São dois cliques seus: o primeiro mostra o campeão para o time, o segundo confirma.
// A peça é uma só e nunca é redesenhada do zero: a tela em volta muda a cada segundo, e o que você está digitando não pode se perder.
const locker = {
  el: Object.assign(document.createElement("section"), { className: "panel locker" }),
  d: null, busy: false,

  show(slot, d) {
    if (!this.el.firstChild) this.build();
    if (this.el.parentNode !== slot) slot.append(this.el);
    this.d = d; this.draw();
  },

  build() {
    this.el.innerHTML = `<div class="lk-who"></div><div class="lk-say"><h2></h2><p class="dim"></p></div>
      <div class="lk-find"><input type="search" placeholder="Buscar campeão" aria-label="Buscar campeão" autocomplete="off" spellcheck="false"><div class="lk-list" hidden></div></div>
      <button class="btn main lk-go"></button>`;
    const box = $("input", this.el);
    box.oninput = () => this.find();
    box.onkeydown = e => { if (e.key === "Escape") { box.value = ""; this.find(); } else if (e.key === "Enter") { e.preventDefault(); $(".lk-list button", this.el)?.click(); } };
    this.el.addEventListener("click", e => {
      e.stopPropagation();
      const b = e.target.closest("[data-take]");
      if (b) this.take(+b.dataset.take); else if (e.target.closest(".lk-go") && this.d.hover) this.take(this.d.hover, true);
    });
  },

  free(id) { const d = this.d; return !d.taken.includes(id) && (!d.free || d.free.includes(id)); },

  draw() {
    const { hover, turn } = this.d, name = hover ? cname(hover) : "", put = (at, html) => { const x = $(at, this.el); if (x.dataset.now !== html) { x.dataset.now = html; x.innerHTML = html; } };
    this.el.classList.toggle("now", turn.now);
    put(".lk-who", hover ? champ(hover, 54) : '<span class="pic" style="--s:54px">?</span>');
    put("h2", turn.now ? `Sua vez de escolher<span class="num" data-left></span>` : hover ? esc(name) : "Escolha o seu campeão");
    put(".lk-say p", turn.now ? (hover ? `Falta só confirmar ${esc(name)}.` : "Escolha na lista abaixo ou busque pelo nome.") : hover ? "O seu time já está vendo. Quando chegar a sua vez, é só confirmar aqui." : "O time vê quem você quer. Quando chegar a sua vez, é só confirmar aqui.");
    const go = $(".lk-go", this.el); go.textContent = hover ? `Confirmar ${name}` : "Confirmar"; go.disabled = this.busy || !turn.now || !hover;
    this.left(); this.find();
  },

  // o relógio anda sozinho entre uma leitura e outra
  left() {
    const x = $("[data-left]", this.el), s = this.d?.ends ? Math.ceil(this.d.ends - Date.now() / 1000) : 0;
    if (x) x.textContent = s > 0 && s < 200 ? ` ${s} s` : "";
  },

  find() {
    const q = plain($("input", this.el).value), out = $(".lk-list", this.el);
    const hit = !q ? [] : Object.entries(D.champs).map(([id, c]) => [+id, c.name, plain(c.name).indexOf(q)]).filter(x => x[2] >= 0).sort((a, b) => a[2] - b[2] || a[1].localeCompare(b[1], "pt-BR")).slice(0, 6);
    const html = hit.map(([id, name]) => this.free(id) ? `<button type="button" data-take="${id}">${champ(id, 28)}${esc(name)}</button>` : `<span class="dim">${champ(id, 28)}${esc(name)}, indisponível</span>`).join("") || (q ? '<span class="dim">Nenhum campeão com esse nome</span>' : "");
    if (out.dataset.now !== html) { out.dataset.now = html; out.innerHTML = html; }
    out.hidden = !q;
  },

  async take(id, lock = false) {
    if (this.busy) return;
    this.busy = true; this.draw();
    try {
      await api("/api/pick", { champ: id, lock });
      $("input", this.el).value = "";
      if (lock) toast(`${cname(id)} confirmado.${S.config.auto_build ? " A build já está indo." : ""}`); else this.d = { ...this.d, hover: id };
    } catch (e) { toast(e.message); }
    this.busy = false; this.draw(); nowKey = null; setTimeout(tickNow, 250);
  },
};
const plain = s => s.normalize("NFD").replace(/[^\p{L}\p{N}]/gu, "").toLowerCase();
setInterval(() => locker.el.isConnected && locker.left(), 250);
