"use strict";
// O código QR que o celular lê em Ajustes. Feito aqui mesmo, sem pedir a imagem para site nenhum, porque o convite vai dentro dele.
// Modo de bytes, correção M, versões 1 a 6: cabem até 106 letras, e o endereço do celular tem umas 45.
const qr = (() => {
  const EXP = [], LOG = [];
  for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 285; }
  const mul = (a, b) => a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0;
  const SIZE = [null, [1, 16, 10], [1, 28, 16], [1, 44, 26], [2, 32, 18], [2, 43, 24], [4, 27, 16]];          // por versão: quantos blocos, quantos bytes em cada e quantos de correção
  const MASK = [(r, c) => (r + c) % 2, r => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => ((r >> 1) + Math.floor(c / 3)) % 2, (r, c) => r * c % 2 + r * c % 3, (r, c) => (r * c % 2 + r * c % 3) % 2, (r, c) => ((r + c) % 2 + r * c % 3) % 2];

  // os bytes de correção de um bloco (Reed-Solomon)
  function check(data, n) {
    let g = [1];
    for (let i = 0; i < n; i++) { const h = [...g, 0]; g.forEach((v, j) => { h[j + 1] ^= mul(v, EXP[i]); }); g = h; }
    const r = [...data, ...Array(n).fill(0)];
    data.forEach((_, i) => { const f = r[i]; if (f) g.forEach((v, j) => { r[i + j] ^= mul(v, f); }); });
    return r.slice(data.length);
  }

  function words(text) {
    const raw = [...new TextEncoder().encode(text)], v = SIZE.findIndex(s => s && s[0] * s[1] >= raw.length + 2);
    if (v < 0) throw new Error("Endereço comprido demais para o código.");
    const [blocks, each, fix] = SIZE[v], bits = [0, 1, 0, 0], put = (x, n) => { while (n--) bits.push(x >> n & 1); };
    put(raw.length, 8); raw.forEach(b => put(b, 8));
    const room = blocks * each * 8;
    for (let i = 0; i < 4 && bits.length < room; i++) bits.push(0);
    while (bits.length % 8) bits.push(0);
    const all = []; for (let i = 0; i < bits.length; i += 8) all.push(parseInt(bits.slice(i, i + 8).join(""), 2));
    for (let i = 0; all.length < blocks * each; i++) all.push(i % 2 ? 17 : 236);
    const rows = Array.from({ length: blocks }, (_, i) => all.slice(i * each, (i + 1) * each)), tail = rows.map(r => check(r, fix)), out = [];
    for (let i = 0; i < each; i++) rows.forEach(r => out.push(r[i]));
    for (let i = 0; i < fix; i++) tail.forEach(r => out.push(r[i]));
    return [v, out];
  }

  // o quanto um desenho atrapalha o leitor: filas compridas, blocos de uma cor, falsos cantos e cor demais de um lado
  function bad(m) {
    const n = m.length; let score = 0, dark = 0;
    for (const at of [(a, b) => m[a][b], (a, b) => m[b][a]]) for (let a = 0; a < n; a++) {
      let run = 0, last = -1, line = "";
      for (let b = 0; b < n; b++) { const x = at(a, b); line += x; if (x === last) { run++; if (run === 5) score += 3; else if (run > 5) score++; } else { run = 1; last = x; } }
      for (const p of ["10111010000", "00001011101"]) for (let i = line.indexOf(p); i >= 0; i = line.indexOf(p, i + 1)) score += 40;
    }
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) { dark += m[r][c]; if (r && c && m[r][c] === m[r - 1][c] && m[r][c] === m[r][c - 1] && m[r][c] === m[r - 1][c - 1]) score += 3; }
    return score + Math.floor(Math.abs(dark * 20 / (n * n) - 10)) * 10;
  }

  function matrix(text) {
    const [v, data] = words(text), n = 17 + 4 * v, m = Array.from({ length: n }, () => Array(n).fill(null)), box = (r, c, f) => { for (let i = -4; i <= 4; i++) for (let j = -4; j <= 4; j++) if (m[r + i]?.[c + j] !== undefined) { const x = f(Math.max(Math.abs(i), Math.abs(j))); if (x !== null) m[r + i][c + j] = x; } };
    for (const [r, c] of [[3, 3], [3, n - 4], [n - 4, 3]]) box(r, c, d => d === 2 || d === 4 ? 0 : 1);
    if (v > 1) box(n - 7, n - 7, d => d > 2 ? null : d === 1 ? 0 : 1);
    for (let i = 8; i < n - 8; i++) m[6][i] = m[i][6] = i % 2 ? 0 : 1;
    const keep = []; for (let i = 0; i < 9; i++) keep.push([8, i], [i, 8]); for (let i = 1; i < 9; i++) keep.push([8, n - i], [n - i, 8]);
    keep.forEach(([r, c]) => { if (m[r][c] === null) m[r][c] = 0; });
    const free = m.map(r => r.map(x => x === null)); let k = 0;
    for (let c = n - 1, up = true; c > 0; c -= 2, up = !up) {
      if (c === 6) c--;
      for (let i = 0; i < n; i++) for (const x of [c, c - 1]) { const r = up ? n - 1 - i : i; if (free[r][x]) { m[r][x] = (data[k >> 3] ?? 0) >> 7 - k % 8 & 1; k++; } }
    }
    let best = null;
    MASK.forEach((f, id) => {
      const t = m.map((r, i) => r.map((x, j) => free[i][j] && f(i, j) === 0 ? x ^ 1 : x));
      let e = id << 10; for (let i = 4; i >= 0; i--) if (e >> i + 10 & 1) e ^= 0x537 << i;                              // a correção M é 00, então só o número da máscara conta
      const say = (id << 10 | e) ^ 0x5412, bit = i => say >> i & 1;
      for (let i = 0; i < 15; i++) {
        const [r, c] = i < 6 ? [i, 8] : i < 8 ? [i + 1, 8] : i === 8 ? [8, 7] : [8, 14 - i]; t[r][c] = bit(i);
        if (i < 8) t[8][n - 1 - i] = bit(i); else t[n - 15 + i][8] = bit(i);
      }
      t[n - 8][8] = 1;
      const s = bad(t); if (!best || s < best[0]) best = [s, t];
    });
    return best[1];
  }

  /** O desenho, com a borda branca que o leitor precisa. */
  return text => {
    const m = matrix(text), n = m.length + 8;
    return `<svg class="qr" viewBox="0 0 ${n} ${n}" shape-rendering="crispEdges" role="img" aria-label="Código QR para o celular"><path fill="#fff" d="M0 0h${n}v${n}H0z"/><path fill="#0B1013" d="${m.map((r, i) => r.map((x, j) => x ? `M${j + 4} ${i + 4}h1v1h-1z` : "").join("")).join("")}"/></svg>`;
  };
})();
