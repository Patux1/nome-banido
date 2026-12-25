"use strict";
// O que a IA pensa da mesa: qual campeão ela escolheria, qual evitaria e como o time ganha. E, nas builds, o que as pessoas mudam contra o seu rival.

/** a: { busy, error, list: [{ champ, why }], avoid, plan, by }. `act` devolve os botões de cada campeão. */
function adviceBox(a, act = () => "") {
  if (!S.config.ai || !a) return "";
  const l = a.list || [];
  if (!l.length) return `<section class="advice" aria-live="polite"><header><p class="dim">${a.error ? esc(a.error) : "A IA está lendo a mesa. Leva uns segundos."}</p>${a.error ? '<button class="btn" data-advise>Tentar de novo</button>' : ""}</header></section>`;
  return `<section class="advice" aria-live="polite"><header><h2>A IA iria de ${esc(cname(l[0].champ))}</h2>${a.busy ? '<span class="dim">Relendo a mesa</span>' : '<button class="btn" data-advise>Pedir outra</button>'}</header>${a.plan ? `<p>${esc(a.plan)}</p>` : ""}
    <ol class="picks">${l.map(x => `<li class="pick now">${champ(x.champ, 46)}<span><b>${esc(cname(x.champ))}</b><span class="why">${esc(upper(x.why))}</span></span><span class="act">${act(x.champ)}</span></li>`).join("")}</ol>
    <p class="help">${a.avoid ? `Ela evitaria ${esc(cname(a.avoid.champ))}: ${esc(low(a.avoid.why).replace(/\.$/, ""))}. ` : ""}Quem respondeu foi ${esc(a.by || "a IA")}, escolhendo entre os candidatos da lista abaixo. Ela pode errar.</p></section>`;
}

/** O que as pessoas mudam contra esse rival. Primeiro o que cresce; o que some só entra se nada do mesmo tipo cresceu. */
function shiftBox(l, foe, n) {
  if (!l?.length || !foe) return "";
  const kind = x => x.what + x.slot, up = l.filter(x => x.here > x.usual), runes = up.filter(x => x.what === "runa").sort((a, b) => b.key - a.key).slice(0, 2);
  const more = [...up.filter(x => x.what !== "runa" || runes.includes(x))].slice(0, 5), less = l.filter(x => x.here < x.usual && x.usual >= .12 && !up.some(y => kind(y) === kind(x))).slice(0, more.length > 3 ? 1 : 2);
  const face = x => x.ids.map(i => x.what === "runa" ? runePic(i, 28) : x.what === "feitico" ? spellPic(i, 26) : icon(i, 28)).join("");
  const name = x => list3(x.ids.map(i => (x.what === "runa" ? D.runes[i] : x.what === "feitico" ? D.spells[i] : D.items[i])?.name || i)), where = { runa: "runa", bota: "bota", inicio: "início", feitico: "feitiços" };
  const row = x => `<tr><td><span class="row">${face(x)}</span></td><td><b>${esc(name(x))}</b> <small class="dim">${x.what === "item" ? `${x.slot}º item` : where[x.what]}</small></td><td class="num ${x.here > x.usual ? "up" : "down"}">${pct0(x.here)}</td><td class="num dim">${pct0(x.usual)}</td></tr>`;
  return `<section class="shift"><h3>O que muda contra ${esc(cname(foe))}</h3><table><thead><tr><th></th><th></th><th>nesse confronto</th><th>nos outros</th></tr></thead><tbody>${[...more, ...less].map(row).join("")}</tbody></table>
    <p class="help">Quantos fazem cada coisa nessa rota contra ${esc(cname(foe))}, em ${games(n)}, e contra os outros rivais comuns.</p></section>`;
}
