// usage: node web/test/gates.mjs site, runs gates of a layout beside our source and compares pins on every clock
import { readFileSync } from "node:fs";

const site = `${process.cwd()}/${process.argv[2] ?? "site"}`;
const load = (name) => import(`${site}/${name}`);
const { unpack } = await load("unpack.js");
const { Gates } = await load("gates.js");
const { identify, play } = await load("run.js");
const core = await (await load("core.js")).default();

let t = performance.now();
const die = await unpack(readFileSync(`${site}/die.bin`));
console.log(`unpacked in ${Math.round(performance.now() - t)} ms, ${die.cells.n} cells, ${die.nets} nets, ${die.wire.n} wires, ${die.via.n} vias`);

// looks like one chip to run.js, but steps both
let chip, ui, pads, clocks, wrong, moved, busy;
const both = {
  ...core,
  _reset() {
    const t = performance.now();
    chip = new Gates(die);
    console.log(`  ready in ${Math.round(performance.now() - t)} ms, ${chip.flops.n} flip-flops, ${chip.gates.length} clock gates, ${chip.levels} gates deep`);
    [ui, pads, clocks, wrong, moved, busy] = [0x3f, 0xff, 0, 0, 0, 0];
    core._reset();
    for (let i = 0; i < 20; i++) chip.tick(ui, pads, Number(i >= 10));
  },
  _set_pins(a, b) {
    core._set_pins(a, b);
    [ui, pads] = [a, b];
  },
  _step(n, watch) {
    const before = core._pins(), t = performance.now();
    let i = 0, stop = false;
    while (i < n && !stop) {
      core._step(1, 0);
      chip.tick(ui, pads);
      i++;
      moved += chip.count;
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
  try {
    const got = await run(readFileSync(`${site}/programs/${name}`, "utf8"), () => {});
    if (got.got) console.log(`  read ${JSON.stringify(String.fromCharCode(...got.got))}`);
  } catch (e) {
    console.log(`  not run, ${e.message}`);
    continue;
  }
  const same = chip.memories.map((m) => m.data.reduce((n, v, i) => n + (v === core._data(i)), 0));
  console.log(`  ${clocks} clocks, ${wrong} differ, ${(moved / clocks).toFixed(1)} nets move per clock, ${(busy / clocks * 1000).toFixed(1)} us per clock, data words that match in each memory ${same}`);
  bad += wrong;
}
process.exit(bad ? 1 : 0);
