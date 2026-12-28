// plain copy of how programs/number.s names a drawing, with weights out of its own data words
const ALL = 0xffff, MOST = 0xeeee;
const PLACES = 452, EXTRA = 468, CHOSEN = 504; // as in number.s
const ORDER = ["ink", "across", "down", "falling", "rising", "top", "side", "corner", "ledge", "bay", "cup", "hole", "sky", "nook"];

// dots of each kind in row i
function kinds(rows, i) {
  const at = (n, c) => (c >= 0 && c < 16 ? (rows[n] ?? 0) >> 15 - c & 1 : 0);
  const any = (from, to, see) => { for (let k = from; k < to; k++) if (see(k)) return true; return false; };
  const out = Object.fromEntries(ORDER.map((k) => [k, 0]));
  for (let c = 0; c < 16; c++) {
    const ink = at(i, c), left = any(0, c, (k) => at(i, k)), right = any(c + 1, 16, (k) => at(i, k));
    const above = any(0, i, (k) => at(k, c)), below = any(i + 1, 16, (k) => at(k, c));
    const see = {
      ink,
      across: !any(0, 4, (k) => !at(i, c + k)),
      down: !any(0, 3, (k) => !at(i + k, c)),
      falling: !any(0, 3, (k) => !at(i + k, c + k)),
      rising: !any(0, 3, (k) => !at(i + k, c - k)),
      top: ink && !at(i - 1, c),
      side: ink && !at(i, c - 1),
      corner: ink && !at(i - 1, c) && !at(i, c - 1),
      ledge: !ink && !right && above && !below,
      bay: !ink && !right && above && below,
      cup: !ink && left && right && !above && below,
      hole: !ink && left && right && above && below,
      sky: !ink && !left && !right && !above && below,
      nook: !ink && at(i - 1, c) && at(i, c - 1),
    };
    for (const k of ORDER) if (see[k]) out[k] |= 0x8000 >> c;
  }
  for (const k of ["ink", "ledge", "bay", "cup", "hole", "sky"]) out[k] &= MOST;
  return ORDER.map((k) => out[k]);
}

// a sum for each digit, and one a drawing has to reach to be a digit, prog comes from assemble
export function sums(rows, prog) {
  const word = (at) => prog.data.get(at);
  const counts = ORDER.map(() => [0, 0, 0, 0]); // a word for zones beside each other, 4 bits each
  for (let i = 0; i < 16; i++) kinds(rows, i).forEach((v, k) => {
    for (let c = 0; c < 16; c++) counts[k][i >> 2] = counts[k][i >> 2] + (v >> 15 - c & 1) * (0x1000 >> (c >> 2) * 4) & ALL;
  });
  return Array.from({ length: 11 }, (_, digit) => {
    let sum = word(EXTRA + digit), n = 0;
    for (let level = 0; level < 4; level++) ORDER.forEach((_, k) => {
      if (!(word(CHOSEN + level) >> k & 1)) return;
      let at = n < 12 ? 260 + 16 * digit + n : word(PLACES + digit) + n;
      if (n >= 12 && at >= 432 && at < 480) at += 4;
      for (let zone = 0; zone < 16; zone += 4) sum += (counts[k][level] >> zone & 15) * (digit < 10 ? word(at) >> zone & 15 : 8);
      n++;
    });
    return sum & ALL;
  });
}
