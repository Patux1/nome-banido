// As cartas do ARAM: Desordem: o tier de cada uma para o campeão, por cor. Só a letra: a Riot não deixa app mostrar taxa de vitória de aprimoramento.
const COLOR = { prisma: "Prismáticas", ouro: "Ouro", prata: "Prata" };
let allCards = false;                           // mostrar também B, C e D
const cardRow = c => `<li class="${c.own ? "own" : ""}">${seal(c.tier, 30)}${c.icon ? pic(c.icon, "", 26) : ""}<span>${esc(c.name)}</span></li>`;
function cardsBox(k) {
  if (!k) return "";
  const head = `<div class="headline"><h2>Cartas do Desordem com ${esc(cname(k.champ))}</h2>${k.groups.length ? `<button class="btn" data-allcards>${allCards ? "Ver só as melhores" : "Ver todas"}</button>` : ""}</div>`;
  if (!k.groups.length) return `<section class="panel caos">${head}<p class="dim">${k.busy ? "Baixando o tier das cartas. Leva alguns segundos." : esc(k.error || "Ainda não há tier das cartas para este campeão.")}</p></section>`;
  const cols = k.groups.map(g => { const l = allCards ? g.list : g.list.filter(c => ["S+", "S", "A"].includes(c.tier)); return `<div class="${g.color}"><h3>${COLOR[g.color]}</h3><ul>${l.map(cardRow).join("")}</ul></div>`; }).join("");
  return `<section class="panel caos">${head}<div class="ccols">${cols}</div>
    <p class="help"><b class="own">Nome em dourado</b>: a carta rende mais com ${esc(cname(k.champ))} do que com os outros campeões. A letra compara a carta com as outras da mesma cor neste campeão e, na partida, aparece em cima de cada uma na hora de escolher, com a posição dela na lista.
      A conta é do app, campeão por campeão, e nenhuma escolha sua entra nela. A taxa de vitória não aparece porque a Riot não permite. Dados do <a href="${esc(k.credit)}" target="_blank" rel="noopener">AramHex, de czgreat</a>, CC BY-NC 4.0: ${k.matches ? `${nf(Math.round(k.matches / 1e6))} milhões de partidas` : "partidas"} do servidor chinês no patch ${esc(patchName(k.patch) || "?")}${k.until ? `, até ${k.until.split("-").reverse().slice(0, 2).join("/")}` : ""}.</p></section>`;
}
document.addEventListener("click", e => {
  const b = e.target.closest?.("[data-allcards]"); if (!b) return;
  allCards = !allCards; nowKey = null;                          // a tela Ao vivo se redesenha na próxima olhada
  if (location.hash.startsWith("#agora")) tickNow(); else viewAram();
});
