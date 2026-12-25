"use strict";
// Campeões, aba Builds: você diz o campeão e a rota, e aparecem só as builds de quem joga com ele naquela rota.
const finder = { lane: null, turn: 0 };             // `lane` é a rota em que você clicou: ela continua quando você troca de campeão, se ele aparece nela

async function viewBuilds() {
  const all = Object.entries(D.champs).map(([id, c]) => ({ id: +id, name: c.name })).sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
  $("#out").innerHTML = `<div class="bar">
      <label class="field seekbox"><span>Campeão</span><input id="seekname" type="search" placeholder="Digite o nome" autocomplete="off" spellcheck="false" aria-controls="hits"></label>
      <div class="field"><span>Rota</span><div id="lanes"></div></div>
      <label class="field"><span>Contra quem (opcional)</span><select id="enemy"><option value="">Ainda não sei</option>${all.map(c => `<option value="${c.id}" ${String(c.id) === pick.enemy ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>${eloPick()}
    </div><div id="hits" class="hits" role="group" aria-label="Campeões encontrados"></div><div id="build"></div>`;
  const inp = $("#seekname"), hits = $("#hits"), face = (id, more = "", role = "") => `<button data-who="${id}" data-role="${role}">${champ(id, 34)}<span><b>${esc(cname(id))}</b>${more ? `<small>${more}</small>` : ""}</span></button>`;
  inp.oninput = () => {
    const q = fold(inp.value), l = q ? all.filter(c => fold(c.name).includes(q)).sort((a, b) => fold(b.name).startsWith(q) - fold(a.name).startsWith(q)).slice(0, 8) : [];
    hits.innerHTML = l.map(c => face(c.id)).join("") || (q ? '<p class="dim">Ninguém com esse nome.</p>' : "");
  };
  inp.onkeydown = e => { if (e.key === "Enter") $("[data-who]", hits)?.click(); };
  $("#enemy").onchange = e => { pick.enemy = e.target.value; pick.foes = []; if (pick.champ) openBuild(pick.champ, false); };
  main.onclick = e => {
    const w = e.target.closest("[data-who]"), l = e.target.closest("#lanes [data-lane]");
    if (w) { inp.value = ""; hits.innerHTML = ""; if (w.dataset.role) finder.lane = w.dataset.role; pick.role = null; pick.foes = []; return seekShow(+w.dataset.who); }
    if (l) { finder.lane = pick.role = l.dataset.lane; return pick.champ ? seekShow(pick.champ) : seekLanes([]); }
  };
  if (pick.champ) return seekShow(pick.champ);
  seekLanes([]);
  inp.focus({ preventScroll: true });
  const mine = (await api("/api/spots").catch(() => ({ mine: [] }))).mine;
  if (mine.length && $("#hits") === hits && !inp.value && !pick.champ) hits.innerHTML = `<p class="dim">Os que você mais joga</p>${mine.map(m => face(m.champ, `${AT[m.role]}, ${games(m.n)}`, m.role)).join("")}`;
}
/** A rota do campeão: a que já veio pedida, a em que você clicou, se ele aparece nela, ou a mais comum dele. */
async function seekShow(id) {
  const turn = ++finder.turn;
  pick.champ = id;
  let l = [];
  try { l = (await api("/api/spots?champ=" + id)).spots; } catch { /* sem os números de cada rota, a build ainda abre */ }
  if (turn !== finder.turn || !$("#lanes")) return;
  pick.role ||= l.some(x => x.role === finder.lane && x.n) ? finder.lane : l[0]?.n ? l[0].role : finder.lane || S.role;
  seekLanes(l);
  openBuild(id, false);
}
function seekLanes(l) {
  const of = r => l.find(x => x.role === r), now = pick.champ ? pick.role : finder.lane;
  const say = x => !x ? "" : `<small class="num">${x.n ? pct0(x.share) : "raro"}</small>`;
  $("#lanes").innerHTML = `<div class="seg icons seeklanes" role="group" aria-label="Rota">${Object.keys(ROLE).map(r => { const x = of(r); return `<button type="button" data-lane="${r}" aria-pressed="${r === now}" class="${x && !x.n ? "off" : ""}" title="${x ? x.n ? `${pct0(x.share)} dos jogos dele são ${AT[r]}, com ${pct(x.wr)} de vitória${x.mine[0] ? `. Você: ${x.mine[1]} de ${x.mine[0]}` : ""}` : `O OP.GG quase não vê ele ${AT[r]}` : ROLE[r]}">${ROLES_UI[r]}${say(x)}</button>`; }).join("")}</div>`;
}
/** Abre a busca já no campeão e na rota: é para cá que levam a tier list, a tabela e os melhores picks. */
function seekGo(id, role, enemy = "", foes = []) {
  pick.champ = id; pick.role = finder.lane = role; pick.enemy = enemy; pick.foes = foes;
  if (location.hash === "#escolher/builds") viewPick("builds"); else location.hash = "#escolher/builds";
}
