// O que muda de um modo para outro: o resumo da luta e a sob medida onde não há rota, os combos do treino e a seleção dos modos sem rota fixa.
function fightBox(b) {
  const mix = b.mix ? `<p class="dim num">O dano deles: ${b.mix[0]}% físico, ${b.mix[1]}% mágico${b.mix[2] >= 8 ? `, ${b.mix[2]}% verdadeiro` : ""}</p>` : "";
  return `<section class="panel brief"><div class="briefgrid"><div><div class="brieftop"><span class="row">${champ(b.me[0], 36)}<span class="dim">contra</span>${b.foe.map(c => champ(c, 36)).join("")}</span></div>
      <h2 class="${STANCE_TONE[b.stance]}" style="margin-top:10px">${esc(b.title)}</h2>${mix}<p class="lead" style="margin-top:8px">${esc(b.do)}</p><p>${esc(b.say)}</p>${b.late ? `<p>${esc(b.late)}</p>` : ""}</div>
    ${b.watch.length ? `<div><h3>O que respeitar</h3><ul class="mini">${b.watch.map(w => `<li>${champ(w.champ, 40)}<span><b>${esc(cname(w.champ))}</b><small>${esc(w.text)}</small></span></li>`).join("")}</ul></div>` : ""}</div>
    <p class="help">Sai só da composição dos dois times. Fica pronto no carregamento e não muda com o que acontece na partida.</p></section>`;
}
// a build contra o time deles. No ARAM, os primeiros itens são os que mais se jogam com o campeão lá
function madeBox(m) {
  if (!m?.full?.length) return "";
  const name = i => esc(D.items[i]?.name || "Item " + i);
  return `<section class="panel"><h2>Sob medida</h2><p class="dim">${esc(upper(m.sub || "contra o time deles"))}</p><div class="path" style="margin:12px 0 4px">${m.full.map(i => icon(i, 40)).join(ARROW)}</div>
    <ul class="mini made">${m.full.map(i => `<li>${icon(i, 34)}<span><b>${name(i)}</b><small>${esc(upper(m.why?.[i] || ""))}</small></span></li>`).join("")}</ul>${m.boots ? `<div class="row" style="margin-bottom:14px"><span class="dim">Bota</span>${item(m.boots)}</div>` : ""}
    <p class="help">${m.core?.length ? "Começa pelo que mais se joga com ele no ARAM. O resto é a conta contra estes cinco, item por item." : "Ninguém publica estatística deste modo, então a base é a do Rift, na rota mais comum do campeão. A conta é contra o time inteiro."}</p></section>`;
}
const step = k => `<b class="kcap ${k.length > 2 ? "wide" : ""}">${esc(k)}</b>`;
function drillBox(l, id) {
  if (!l?.length) return "";
  return `<section class="panel"><h2>Combos para treinar com ${esc(cname(id))}</h2><ul class="combos">${l.map(c => `<li><span>${c.steps ? c.steps.map(step).join("") : ""}${c.name ? `<span class="${c.steps ? "dim" : ""}">${esc(c.name)}</span>` : ""}</span><a class="btn" href="${esc(c.video)}" target="_blank" rel="noopener">Ver o vídeo</a></li>`).join("")}</ul>
    <p class="help">Do mais curto para o mais comprido. A lista e os vídeos são do OP.GG. Cinto é o Cinto-foguete, e ataque é o ataque básico.</p></section>`;
}
const outBox = d => `<h1>${d.old ? "Clássico" : "Seleção aberta"}</h1><div class="empty"><p>${d.old
  ? "Aqui os itens, as runas e as habilidades são os de antigamente, e a Riot não divulga estatística nenhuma deste modo. Então não há build para mandar. Na partida, os painéis de farm, ouro, rota e tipo de dano funcionam."
  : `${esc(d.mode || "Este modo")} é outro jogo, então o Nome Banido fica de fora e não mexe em nada.`}</p></div>`;
// Jogo Dinâmico: os dois campeões são escolhidos no saguão
const pairBox = l => !l?.length ? "" : `<h2 style="margin:22px 0 10px">Os seus dois campeões</h2><div class="pair">${l.map(x => `<section class="panel"><div class="row" style="gap:12px">${champ(x.champ, 46)}<div><h3>${esc(cname(x.champ))}</h3><p class="dim">${upper(AT[x.role])}${x.sent ? ", já na loja" : ""}</p></div></div>
    <div class="path" style="margin:12px 0 6px">${[...(x.boots ? [x.boots] : []), ...x.full.filter(i => i !== x.boots)].map(i => icon(i, 34)).join(ARROW)}</div>${x.page ? `<div class="runes">${x.page[0].slice(1).concat(x.page[1].slice(1)).map(rune).join("")}</div>` : ""}</section>`).join("")}</div>
  <p class="help" style="margin-top:12px">No Jogo Dinâmico não existe seleção de campeões, então a build dos dois vai para a loja agora. As runas o LoL guarda em cada escolha do saguão: confira se são estas.</p>`;
const looseDraft = d => `<h1>Seleção: ${esc(d.loose)}</h1><p class="dim" style="margin-top:6px">${d.champ ? `Ninguém publica estatística deste modo. A build é a do Rift, com ${esc(cname(d.champ))} ${AT[d.role]}, que é a rota mais comum.` : "Mostre ou confirme um campeão, e a build aparece aqui."}</p>
  ${d.sure ? `<div id="bpslot" class="panel bpslot" style="margin-top:16px"></div>` : ""}${spellBar(d)}`;
