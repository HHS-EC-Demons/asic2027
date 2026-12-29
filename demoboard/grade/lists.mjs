// turns a packed layout into lists for grade.cpp, node lists.mjs die.bin out-folder
import { readFileSync, writeFileSync } from "node:fs";
import { NONE, unpack } from "../../web/unpack.js";

const [packed, folder] = process.argv.slice(2);
const die = await unpack(readFileSync(packed));
const { cells, kinds, nets } = die;
const at = (cell, i) => cells.in[cells.firstIn[cell] + i];
const role = (cell) => kinds[cells.kind[cell]].role;

const driver = new Int32Array(nets).fill(-1), logic = [], flops = [];
for (let c = 0; c < cells.n; c++) {
  for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) driver[o] = c;
  if (role(c) === "gate" || role(c) === "tie") logic.push(c);
  if (role(c) === "flop") flops.push(c);
}

// ---- clock tree, each clock net knows its clock gate and all clock nets above
const gates = [[NONE, 0]], clocks = new Map(); // enable and clock gate above, number 0 is always open
function climb(net) {
  if (!clocks.has(net)) {
    const cell = driver[net], up = cell < 0 ? { gate: 0, path: [] } : climb(at(cell, 0));
    const gate = cell >= 0 && role(cell) === "clock gate" ? gates.push([at(cell, 1), up.gate]) - 1 : up.gate;
    clocks.set(net, { gate, path: [...up.path, net] });
  }
  return clocks.get(net);
}
const leaves = [...new Set([...flops.map((c) => at(c, 0)), ...die.blocks.map((b) => b.pins.A_CLK[0])])];
leaves.forEach(climb);
const leaf = new Map(leaves.map((net, i) => [net, i]));
flops.sort((a, b) => leaf.get(at(a, 0)) - leaf.get(at(b, 0)));

// ---- logic by depth, a cell on our clock which feeds nothing is left out
const deep = new Int32Array(cells.n).fill(-1);
function depth(cell) {
  const path = [cell];
  while (path.length) {
    const c = path.at(-1);
    let most = 0, more = false;
    for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) {
      const up = cells.in[i] === NONE ? -1 : driver[cells.in[i]];
      if (up < 0 || role(up) !== "gate") continue;
      if (deep[up] < 0) more = path.push(up) > 0;
      else most = Math.max(most, deep[up] + 1);
    }
    if (more) continue;
    deep[c] = most;
    path.pop();
  }
}
const real = logic.filter((c) => !clocks.has(cells.firstOut[c]));
real.forEach((c) => deep[c] < 0 && depth(c));
real.sort((a, b) => deep[a] - deep[b]);

const list = (some, n) => Array.from({ length: n }, (_, i) => some[i] ?? NONE);
const used = new Uint8Array(65536); // nets which something reads
for (const c of real) for (let i = 0; i < kinds[cells.kind[c]].ins; i++) used[at(c, i)] = 1;
const blocks = die.blocks.map(({ pins: p }) => {
  const inputs = [p.A_MEN[0], p.A_WEN[0], p.A_REN[0], ...list(p.A_ADDR, 9), ...list(p.A_DIN, 32), ...list(p.A_BM, 32)];
  inputs.forEach((net) => (used[net] = 1));
  return [...inputs, ...list(p.A_DOUT, 32), leaf.get(p.A_CLK[0])];
});
const wires = flops.map((c) => {
  const q = cells.firstOut[c];
  used[at(c, 1)] = used[at(c, 2)] = 1;
  return [at(c, 1), at(c, 2), q, cells.firstOut[c + 1] - q > 1 ? q + 1 : NONE];
});
gates.forEach(([net]) => (used[net] = 1));
clocks.forEach((_, net) => (used[net] = 1));
const p = die.pins, pins = [...p.ui_in, ...p.uio_in, ...p.rst_n, ...p.ena, ...p.uo_out, ...p.uio_out, ...p.uio_oe];
pins.slice(18).forEach((net) => (used[net] = 1));
used[NONE] = 0;

const first = leaves.map(() => 0).concat(0);
flops.forEach((c) => first[leaf.get(at(c, 0)) + 1]++);
for (let i = 1; i < first.length; i++) first[i] += first[i - 1];
const parts = [
  [nets],
  real.flatMap((c) => [cells.kind[c], cells.firstOut[c], deep[c], ...list([...cells.in.subarray(cells.firstIn[c], cells.firstIn[c + 1])], 6)]),
  wires.flat(),
  first,
  leaves.map((net) => climb(net).gate),
  leaves.flatMap((net, i) => climb(net).path.flatMap((up) => [i, up])),
  gates.flat(),
  blocks.flat(),
  pins,
];
writeFileSync(`${folder}/lists.bin`, Buffer.concat(parts.map((some) => Buffer.from(Uint32Array.from([some.length, ...some]).buffer))));

// ---- what each kind of cell computes, as short C++
function code(table, names) {
  const known = new Map();
  const go = (t, left) => {
    const key = `${t} ${left}`, bits = 1 << left.length, every = (1n << BigInt(bits)) - 1n;
    if (t === 0n) return "zero";
    if (t === every) return "ones";
    if (known.has(key)) return known.get(key);
    let best = null;
    for (let i = 0; i < left.length; i++) {
      let low = 0n, high = 0n, a = 0n, b = 0n;
      for (let m = 0n; m < BigInt(bits); m++) {
        const bit = t >> m & 1n;
        if (m >> BigInt(i) & 1n) high |= bit << b++;
        else low |= bit << a++;
      }
      const rest = left.filter((_, j) => j !== i), half = (1n << BigInt(bits / 2)) - 1n, v = left[i];
      const x = go(low, rest), y = go(high, rest);
      const text = low === high ? x : low === 0n ? (high === half ? v : `(${v} & ${y})`) : low === half ? (high === 0n ? `~${v}` : `(~${v} | ${y})`)
        : high === 0n ? `(~${v} & ${x})` : high === half ? `(${v} | ${x})` : (low ^ high) === half ? `(${v} ^ ${x})` : `((${v} & ${y}) | (~${v} & ${x}))`;
      if (best === null || text.length < best.length) best = text;
    }
    known.set(key, best);
    return best;
  };
  return go(table, names);
}
const letters = ["a", "b", "c", "d", "e", "f"];
writeFileSync(`${folder}/kinds.h`, kinds.flatMap(({ name, role: r, ins, tables: [t] }, k) =>
  r === "gate" || r === "tie" ? [`case ${k}: return ${code(t ?? 0n, letters.slice(0, ins))};  // ${name}\n`] : []).join(""));

// ---- each net at both levels, but for nets which nothing reads
const faults = [];
for (let net = 0; net < nets; net++) if (used[net]) faults.push(`${net} 0\n${net} 1\n`);
writeFileSync(`${folder}/faults.txt`, faults.join(""));
console.log(`${real.length} gates up to ${Math.max(...real.map((c) => deep[c])) + 1} deep, ${flops.length} flip-flops on ${leaves.length} clock nets, `
  + `${gates.length - 1} clock gates, ${clocks.size} nets of our clock, ${faults.length} of ${nets} nets have a reader`);
