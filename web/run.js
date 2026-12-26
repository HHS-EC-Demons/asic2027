// whole runs for a worker or a test, tell gets every trace part and queue word as it comes
import { assemble } from "./asm.js";
import { I2cController, I2cMemory, SpiController, SpiFlash, Uart } from "./devices.js";
import { guess } from "./names.js";
import { ns, Sim } from "./sim.js";

const PART = 40000; // clocks between two looks at a trace
const MS = ns(1e6);

export const MOST = { uart: 48, i2c: 32, spi: 48 }; // bytes of a message

// ---- unknown devices ----
function uart(sim, choice, bytes) {
  const dev = new Uart(sim, choice);
  const all = [...bytes];
  while (all.length < 12) all.push(...bytes); // 8 good bytes settle a race
  return { dev, talk: () => dev.send(all) };
}

// writes a message to a memory, then reads it back
function i2c(sim, choice, bytes) {
  const dev = new I2cController(sim, choice);
  new I2cMemory(sim, choice);
  function* talk() {
    yield* dev.start();
    for (const b of [0xa0, 0x10, ...bytes]) yield* dev.write(b);
    yield* dev.stop();
    yield* dev.start();
    for (const b of [0xa0, 0x10]) yield* dev.write(b);
    yield* dev.start();
    yield* dev.write(0xa1);
    for (let i = 1; i <= bytes.length; i++) yield* dev.read(i < bytes.length);
    yield* dev.stop();
  }
  return { dev, talk };
}

// asks a flash for its name, then writes a message in pages of 8 bytes
function spi(sim, choice, bytes) {
  const dev = new SpiController(sim, choice);
  new SpiFlash(sim, choice);
  function* talk() {
    yield* dev.frame([0x9f, 0, 0, 0]);
    for (let at = 0; at < bytes.length; at += 8) {
      if (at) yield 4 * MS; // a real flash needs this long to store a page
      yield* dev.frame([0x06]);
      yield* dev.frame([0x02, 0, 0, at, ...bytes.slice(at, at + 8)]);
      yield* dev.frame([0x05, 0]);
    }
  }
  return { dev, talk };
}

const UNKNOWN = { uart, i2c, spi };

// what a right verdict looks like
export function truth(c) {
  if (c.kind === "uart") return { kind: "uart", wire: c.wire, baud: c.baud, inverted: c.inverted };
  if (c.kind === "i2c") return { kind: "i2c", scl: c.scl, sda: c.sda };
  return { kind: "spi", cs: c.cs, sck: c.sck, data: c.mosi, rise: c.mode === 0 || c.mode === 3 };
}

async function drive(sim, over, limit, tell, pause) {
  let busy = 0;
  const from = sim.clock;
  while (!over() && sim.clock - from < limit) {
    const t = performance.now();
    sim.run(PART);
    busy += performance.now() - t;
    tell({ trace: sim.take() });
    await pause?.();
  }
  return { clocks: sim.clock - from, seconds: busy / 1000 };
}

// loads identify.s, plays one unknown device to it and reads queue 1 until every byte is back
export async function identify(core, source, choice, bytes, tell, pause) {
  const sim = new Sim(core);
  const prog = assemble(source, "identify.s");
  const { dev, talk } = UNKNOWN[choice.kind](sim, choice, bytes);
  const words = [];
  let quiet = null; // clock on which device had sent everything
  let status = null;

  function* device() {
    yield* talk();
    quiet = sim.clock;
  }
  function* host() {
    yield* sim.load(prog);
    yield* sim.go();
    sim.start(device());
    const enough = () => words.length >= dev.sent.length + 2;
    while (quiet === null || (!enough() && sim.clock - quiet < 25 * MS)) {
      const w = yield* sim.pull(1);
      if (w === null) yield 2000;
      else {
        words.push(w);
        tell({ word: w, clock: sim.clock });
      }
    }
    status = yield* sim.status();
  }

  sim.start(host());
  const speed = await drive(sim, () => status, 400 * MS, tell, pause);
  const [round, copy, ...got] = words;
  return { ...speed, verdict: words.length < 2 ? null : guess(round, copy), got, sent: dev.sent,
    late: status?.[2], lost: status?.[6] >> 11 & 1 };
}
