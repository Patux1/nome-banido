// A Arena: a build, os itens prismáticos e as cartas de cada campeão. A conta é do app (fita/arena.py), porque ninguém publica esses números por campeão para outro app usar.
let arenaChamp = null, allPrisma = false;
const TOP_TIERS = ["S+", "S", "A"];
const itemRow = x => `<li>${seal(x.tier, 30)}${icon(x.id, 30)}<span>${esc(D.items[x.id]?.name || "Item " + x.id)}</span></li>`;
function arenaSheet(a, button) {
  if (!a) return "";
  if (!a.build) return `<div class="empty"><p>${a.busy ? "Baixando os números da Arena. Leva alguns segundos." : esc(a.error || `Ainda não há números suficientes de ${cname(a.champ)} para a Arena.`)}</p></div>`;
  const b = a.build, names = l => l.map(i => esc(D.items[i]?.name || "Item " + i)).join(", "), best = allPrisma ? a.prisma : a.prisma.filter(x => TOP_TIERS.includes(x.tier));
  return `<div class="cols arena"><section class="build"><div class="top">${champ(a.champ, 56)}<div><h2 style="font-size:23px">${esc(cname(a.champ))}</h2><p class="dim">Build para a Arena</p></div>${button ? `<button class="btn main" data-send="${a.champ}" data-role="ARENA">Enviar para o jogo</button>` : ""}</div>
      <section><div class="core first"><h3>O que comprar, na ordem</h3><div class="path">${[...b.boots.slice(0, 1), ...b.items].map(i => icon(i, 40)).join(ARROW)}</div><p class="names">${names([...b.boots.slice(0, 1), ...b.items])}</p></div>
      ${b.other.map(l => `<div class="core"><h3>Outro jeito de montar</h3><div class="path">${l.map(i => icon(i, 34)).join(ARROW)}</div><p class="names">${names(l)}</p></div>`).join("")}
      ${b.late.length ? `<div class="row"><span class="dim">Para trocar</span>${b.late.map(i => item(i)).join("")}</div>` : ""}${b.boots[1] ? `<div class="row" style="margin-top:10px"><span class="dim">Outra bota</span>${item(b.boots[1])}</div>` : ""}</section>
      <p class="help" style="margin-top:14px">Parte dos três itens que os jogadores mais fazem juntos com ele no ARAM: Desordem, na versão da Arena, e completa sem repetir família nem misturar jeitos de jogar. Se cair um prismático bom, ele entra no lugar do último.</p></section>
    <section class="panel"><div class="headline"><h2>Itens prismáticos</h2><button class="btn" data-allprisma>${allPrisma ? "Ver só os melhores" : "Ver todos"}</button></div><ul class="plist">${best.map(itemRow).join("")}</ul>
      <p class="help">Do melhor para o pior com ${esc(cname(a.champ))}. Na partida, o tier aparece em cima de cada item quando a bigorna abre, dos prismáticos e dos lendários.</p></section></div>${cardsBox(a, true)}`;
}
async function viewArena() {
  $("#out").innerHTML = `<div class="bar"><button class="btn main" id="who3">${arenaChamp ? "Trocar de campeão" : "Escolher campeão"}</button></div><div id="arena"></div>`;
  main.onclick = null;
  $("#who3").onclick = async () => { const id = await askChamp("Arena com qual campeão?"); if (id) { arenaChamp = id; viewArena(); } };
  if (!arenaChamp) { $("#arena").innerHTML = `<div class="empty"><h2>Arena, campeão por campeão</h2><p>Escolha um campeão e o Nome Banido mostra o que comprar, quais prismáticos rendem com ele e o tier de cada carta. Na seleção da Arena, isso aparece sozinho em ${LIVE_TAB}.</p></div>`; return; }
  const draw = async (left = 12) => {
    try {
      const a = await api("/api/arena?champ=" + arenaChamp); if (!$("#arena")) return;
      $("#arena").innerHTML = arenaSheet(a, true);
      if (a.busy && left) setTimeout(() => $("#arena") && draw(left - 1), 1500);
    } catch (e) { if ($("#arena")) $("#arena").innerHTML = `<div class="empty"><p>${esc(e.message)}</p></div>`; }
  };
  $("#arena").innerHTML = `<p class="dim">Fazendo a conta.</p>`; draw();
}
document.addEventListener("click", e => {
  if (!e.target.closest?.("[data-allprisma]")) return;
  allPrisma = !allPrisma; nowKey = null;
  if (location.hash.startsWith("#agora")) tickNow(); else viewArena();
});
