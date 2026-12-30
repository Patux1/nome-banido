"use strict";
// Ajustes, no PC: ligar o celular, mostrar o código que ele lê e cuidar da lista de aparelhos. A página que abre no celular é outra (celular.js).
const fone = { v: null, ip: 0, timer: 0 };
const pinOf = p => `${p.slice(0, 3)} ${p.slice(3)}`;
const seenAgo = d => d.here ? "aberto agora" : `usado ${ago(d.seen * 1000)}`;
function phoneHtml(v) {
  if (!v) return '<p class="dim">Conferindo</p>';
  const err = v.why ? `<p class="down">${esc(v.why)}</p>` : "", ip = v.ips[fone.ip] || v.ips[0], at = ip && `http://${ip}:${v.port}`;
  if (!v.on) return `<p>Abre o Nome Banido no navegador do celular, pela rede da sua casa: aceitar a partida com aviso sonoro, banir, escolher e as anotações da rota sempre à mão. Nada passa por servidor de fora, e só entra o celular que você autorizar aqui.</p>${err}
    <div class="row"><button class="btn" data-fone="on">Ligar</button>${v.why && v.port ? '<button class="btn" data-fone="fresh">Tentar outra porta</button>' : ""}</div>`;
  const door = v.door && ip ? `<div class="pairing">${qr(`${at}/p/${v.door.code}`)}<div><p>Aponte a câmera do celular para o código. Ele precisa estar no mesmo Wi-Fi deste PC.</p><p class="dim">Se preferir digitar, abra <b class="num">${ip}:${v.port}</b> no navegador dele e use</p><p class="pin num">${pinOf(v.door.pin)}</p><p class="dim num">Vale uma vez, por mais ${clock(v.door.left)}.</p></div></div>
      ${v.ips.length > 1 ? `<p class="help">Não abriu? Este PC tem mais de um endereço, por causa de VPN ou máquina virtual. Tente outro: ${v.ips.map((x, i) => `<button class="linkish num" data-ip="${i}" ${x === ip ? 'aria-current="true"' : ""}>${x}</button>`).join(" ")}</p>` : ""}` : v.door ? '<p class="down">Este PC está sem rede. Ligue o Wi-Fi ou o cabo e tente de novo.</p>' : "";
  const wall = v.windows && v.wall === false ? `<div class="gate"><p><b>Uma vez só:</b> o firewall do Windows costuma barrar o celular. Libere e responda Sim quando ele perguntar. Vale só para quem está na sua rede.</p><button class="btn" data-fone="wall">Liberar no firewall</button></div>` : "";
  return `${err}${wall}${door}${v.list.length ? `<ul class="fones">${v.list.map(d => `<li><span><b>${esc(d.name)}</b><small>${seenAgo(d)}, desde ${new Date(d.since * 1000).toLocaleDateString("pt-BR")}</small></span><button class="linkish" data-forget-fone="${d.id}">Tirar</button></li>`).join("")}</ul>` : door ? "" : "<p>Ligado, e ainda sem celular na lista.</p>"}
    <div class="row">${v.door ? "" : `<button class="btn main" data-fone="invite">Conectar um celular</button>`}<button class="btn" data-fone="off">Desligar</button></div>`;
}
async function drawPhone(v) {
  const box = $("#fone"); clearTimeout(fone.timer); if (!box) return;
  if (v) { const news = v.joined && v.joined !== fone.v?.joined && fone.v?.door; if (v.wall === undefined) v.wall = fone.v?.wall; fone.v = v; if (news) toast(`${v.joined} conectado.`); }
  const html = phoneHtml(fone.v); if (box.dataset.now !== html) { const held = document.activeElement?.closest?.("#fone") ? document.activeElement.dataset.fone : null; box.dataset.now = html; box.innerHTML = html; if (held) $(`[data-fone="${held}"]`, box)?.focus({ preventScroll: true }); }
  if (fone.v?.on) fone.timer = setTimeout(() => api("/api/phone").then(drawPhone).catch(() => drawPhone()), fone.v.door ? 1500 : 6000);       // o celular entrou, saiu ou o código venceu
}
function wirePhone() {
  const box = $("#fone"); if (!box) return;
  drawPhone(); api("/api/phone?wall=1").then(drawPhone).catch(() => {});
  box.onclick = async e => {
    const b = e.target.closest("[data-fone]"), ip = e.target.closest("[data-ip]"), out = e.target.closest("[data-forget-fone]");
    if (ip) { fone.ip = +ip.dataset.ip; return drawPhone(); }
    const body = out ? { forget: out.dataset.forgetFone } : b && { on: { on: true, invite: true }, fresh: { on: true, fresh: true, invite: true }, off: { on: false }, invite: { invite: true }, wall: { wall: true } }[b.dataset.fone]; if (!body) return;
    if (b) b.disabled = true;
    try { const v = await api("/api/phone", body); drawPhone(v); if (body.wall) toast(v.wall ? "Liberado, só para quem está na sua rede." : "O Windows não confirmou a liberação. Tente de novo e responda Sim."); if (body.on) api("/api/phone?wall=1").then(drawPhone).catch(() => {}); }
    catch (x) { toast(x.message); if (b) b.disabled = false; api("/api/phone").then(drawPhone).catch(() => {}); }
  };
}
