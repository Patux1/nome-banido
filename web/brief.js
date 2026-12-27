// O resumo da rota: como jogar, em que níveis você é mais forte e o que respeitar. Sai assim que você confirma o campeão e o rival aparece.
const STANCE_TONE = { avancado: "up", recuado: "down", parelho: "" }, CELL = { "2": "u2", "1": "u1", "0": "z", "-1": "d1", "-2": "d2" };
function briefBox(b, ai, level) {
  if (!b) return "";
  if (b.fight) return fightBox(b);
  const two = b.me.length > 1, faces = l => l.map(c => champ(c, 36)).join(""), said = ai?.lane && ai.lane.champ === b.me[0] && ai.lane.foe === b.foe[0] ? ai.lane.text : "";
  return `<section class="panel brief"><div class="briefgrid"><div><div class="brieftop"><span class="row">${faces(b.me)}<span class="dim">contra</span>${faces(b.foe)}</span><h2 class="${STANCE_TONE[b.stance]}">${esc(b.title)}</h2></div>
      <ol class="lvls num" aria-hidden="true">${b.cells.map((e, i) => `<li class="${CELL[e]} ${level && Math.min(11, level) === i + 1 ? "now" : ""}">${i + 1}${i === 10 ? "+" : ""}</li>`).join("")}</ol>
      ${b.doubt ? `<p class="doubt">${esc(b.doubt)}</p>` : ""}<p class="lead">${esc(b.say)}</p>${b.do ? `<p>${esc(b.do)}</p>` : ""}${b.late ? `<p>${esc(b.late)}</p>` : ""}${said ? `<p class="aisaid"><b>A IA acrescenta:</b> ${esc(said)}</p>` : ""}</div>
    ${b.watch.length ? `<div><h3>O que respeitar</h3><ul class="mini">${b.watch.map(w => `<li>${champ(w.champ, 40)}<span><b>${esc(cname(w.champ))}</b><small>${esc(w.text)}</small></span></li>`).join("")}</ul></div>` : ""}</div>
    <p class="help"><span class="swatch up">${two ? "Vocês são mais fortes" : "Você é mais forte"}</span><span class="swatch down">${two ? "Eles são" : "O rival é"}</span> Nível por nível, quanto mais cheia a cor, maior a diferença. É uma estimativa pelo que cada campeão faz, corrigida pelo confronto no OP.GG.</p></section>`;
}
