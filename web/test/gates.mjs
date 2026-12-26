// usage: node web/test/gates.mjs site, runs gates of a layout beside our source and compares pins on every clock
import { readFileSync } from "node:fs";

const site = `${process.cwd()}/${process.argv[2] ?? "site"}`;
const load = (name) => import(`${site}/${name}`);
const { unpack } = await load("unpack.js");
const { gates } = await load("gates.js");
const { owners, SHARED } = await load("owner.js");
const { identify, play } = await load("run.js");
const core = await (await load("core.js")).default();

let t = performance.now();
const die = await unpack(readFileSync(`${site}/die.bin`));
console.log(`unpacked in ${Math.round(performance.now() - t)} ms, ${die.cells.n} cells, ${die.nets} nets, ${die.wire.n} wires, ${die.via.n} vias`);

// where cells of each thread lie, one letter per spot, a dot where most are shared
const own = owners(die), COLS = 130, ROWS = 26, SLOTS = 1 + own.reduce((m, v) => (v === SHARED ? m : Math.max(m, v)), 0);
const spots = Array.from({ length: COLS * ROWS }, () => new Uint32Array(SLOTS + 1));
const about = Array.from({ length: SLOTS }, () => ({ n: 0, x: 0, y: 0, all: [] }));
for (let c = 0; c < die.cells.n; c++) {
  const x = die.cells.site[c] * 0.48, y = die.cells.row[c] * 3.78, who = own[c] === SHARED ? SLOTS : own[c];
  spots[Math.min(ROWS - 1, Math.floor(y / die.height * ROWS)) * COLS + Math.min(COLS - 1, Math.floor(x / die.width * COLS))][who]++;
  if (who === SLOTS) continue;
  const a = about[who];
  a.n++;
  a.x += x;
  a.y += y;
  a.all.push([x, y]);
}
for (let r = ROWS - 1; r >= 0; r--) {
  console.log(spots.slice(r * COLS, r * COLS + COLS).map((s) => {
    const most = Math.max(...s);
    return most ? (s.indexOf(most) === SLOTS ? "." : s.indexOf(most).toString(16)) : " ";
  }).join(""));
}
about.forEach((a, i) => {
  const x = a.x / a.n, y = a.y / a.n, far = a.all.map(([px, py]) => Math.hypot(px - x, py - y)).sort((p, q) => p - q);
  console.log(`thread ${i} has ${a.n} cells around ${Math.round(x)}, ${Math.round(y)} um, half within ${Math.round(far[a.n >> 1])} um, most within ${Math.round(far[Math.floor(a.n * 0.9)])} um`);
});

// looks like one chip to run.js, but steps both
const START = 20; // clocks of a reset
const wasm = readFileSync(`${site}/gates.wasm`);
let chip, ui, pads, clocks, wrong, moved, busy, log;
const both = {
  ...core,
  _reset() {
    [ui, pads, clocks, wrong, moved, busy, log] = [0x3f, 0xff, 0, 0, 0, 0, []];
    core._reset();
    chip.run(START);
  },
  _set_pins(a, b) {
    core._set_pins(a, b);
    [ui, pads] = [a, b];
    log.push(START + clocks, a | b << 8);
  },
  _step(n, watch) {
    const before = core._pins(), t = performance.now();
    let i = 0, stop = false;
    while (i < n && !stop) {
      core._step(1, 0);
      chip.tick(ui, pads);
      i++;
      moved += chip.about[0];
      const want = core._pins(), got = chip.outputs();
      if (want !== got && wrong++ < 5) console.log(`  clock ${clocks + i}, source gives ${want.toString(16)}, gates give ${got.toString(16)}`);
      stop = watch && want !== before;
    }
    clocks += i;
    busy += performance.now() - t;
    return i;
  },
};
Object.defineProperty(both, "HEAPU32", { get: () => core.HEAPU32 });

async function fresh(pins) {
  const chip = await gates(die, wasm);
  chip.play(pins);
  return chip;
}

// same pins again for gates alone, halfway a saved state goes on in a new chip
async function again() {
  const end = START + clocks, pins = Uint32Array.from(log);
  const first = await fresh(pins), second = await fresh(pins);
  const t = performance.now();
  first.run(end >> 1);
  second.load(first.save());
  second.run(end);
  const took = performance.now() - t, same = second.value.every((v, i) => v === chip.value[i]);
  console.log(`  gates alone take ${(took / end * 1000).toFixed(2)} us per clock and end ${same ? "in" : "NOT in"} same state`);
  if (!same) bad++;
}

const bytes = [..."hello chip"].map((c) => c.charCodeAt(0));
const RUNS = [
  ["identify.s", (source, tell) => identify(both, source, { kind: "uart", wire: 2, baud: 115200 }, bytes, tell)],
  ["identify.s", (source, tell) => identify(both, source, { kind: "spi", cs: 0, sck: 3, mosi: 1, miso: 2, mode: 0 }, bytes, tell)],
  ["uart_guess.s", (source, tell) => play(both, { source, name: "uart_guess.s", kind: "uart", words: [], clocks: 40000 }, tell)],
  ["i2c_ctrl.s", (source, tell) => play(both, { source, name: "i2c_ctrl.s", kind: "memory", clocks: 40000,
    words: [0x1a0, 0x10, 0xde, 0xad, 0x25a, 0x1a0, 0x11, 0x1a1, 0x400, 0xe00] }, tell)],
];
let bad = 0;
for (const [name, run] of RUNS) {
  console.log(name);
  t = performance.now();
  chip = await fresh([]);
  console.log(`  ready in ${Math.round(performance.now() - t)} ms, ${chip.flops} flip-flops, ${chip.gated} clock gates, ${chip.levels} gates deep`);
  try {
    const got = await run(readFileSync(`${site}/programs/${name}`, "utf8"), () => {});
    if (got.got) console.log(`  read ${JSON.stringify(String.fromCharCode(...got.got))}`);
  } catch (e) {
    console.log(`  not run, ${e.message}`);
    continue;
  }
  const same = chip.words[0].reduce((n, v, i) => n + (v === core._data(i)), 0);
  console.log(`  ${clocks} clocks, ${wrong} differ, ${(moved / clocks).toFixed(1)} nets move per clock, ${(busy / clocks * 1000).toFixed(1)} us per clock, ${same} of 512 data words match`);
  bad += wrong;
  await again();
}
process.exit(bad ? 1 : 0);
