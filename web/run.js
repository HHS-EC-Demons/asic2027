// whole runs for a worker or a test, tell gets every trace part and queue word as it comes
import { SLOTS, assemble } from "./asm.js";
import { I2cController, I2cMemory, SpiController, SpiFlash, Uart } from "./devices.js";
import { guess } from "./names.js";
import { letters as spelled } from "./capture.js";
import { answer } from "./nine.js";
import { NONE } from "./number.js";
import { ns, Sim } from "./sim.js";
import { DEVICES, PAUSE, replay } from "./unknown.js";

const PART = 15000; // most clocks between two looks at a trace
const MS = ns(1e6);

export const MOST = { uart: 40, i2c: 32, spi: 48 }; // bytes of a message

// ---- unknown devices ----
// repeats a short message, since a guess needs 8 good bytes to win
function uart(sim, choice, bytes) {
  const dev = new Uart(sim, choice);
  const all = [...bytes];
  while (all.length < 12) all.push(...bytes);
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
      if (at) yield 3 * MS; // a flash may need this long to store a page
      yield* dev.frame([0x06]);
      yield* dev.frame([0x02, 0, 0, at, ...bytes.slice(at, at + 8)]);
      yield* dev.frame([0x05, 0]);
    }
  }
  return { dev, talk };
}

const UNKNOWN = { uart, i2c, spi };

// same three for a drawing of 32 bytes, each says how many bytes come before its dots
const DRAWN = {
  uart: { first: 8, *talk(dev, dots) { yield* dev.send([...new TextEncoder().encode("hi chip "), ...dots]); } },
  i2c: { first: 2, *talk(dev, dots) {
    yield* dev.start();
    for (const b of [0xa0, 0, ...dots]) yield* dev.write(b);
    yield* dev.stop();
  } },
  spi: { first: 11, *talk(dev, dots) {
    for (const bytes of [[0x9f, 0, 0, 0], [0x06], [0x05, 0]]) yield* dev.frame(bytes);
    yield 0.6 * MS; // our recorder holds 511 changes, and a page has more, so a guess must win first
    for (const bytes of [[0x02, 0, 0, 0, ...dots], [0x05, 0]]) yield* dev.frame(bytes);
  } },
};

// what a right verdict looks like
export function truth(c) {
  if (c.kind === "uart") return { kind: "uart", wire: c.wire, baud: c.baud, inverted: c.inverted };
  if (c.kind === "i2c") return { kind: "i2c", scl: c.scl, sda: c.sda };
  return { kind: "spi", cs: c.cs, sck: c.sck, data: c.mosi, rise: c.mode === 0 || c.mode === 3 };
}

// left tells how many clocks to run next, 0 once a run is over
async function drive(sim, left, tell, pause) {
  let busy = 0;
  const from = sim.clock;
  for (let n = left(); n > 0; n = left()) {
    const t = performance.now();
    sim.run(Math.min(n, PART));
    busy += performance.now() - t;
    tell({ trace: sim.take() });
    await pause?.();
  }
  return { clocks: sim.clock - from, seconds: busy / 1000 };
}

// loads a program that names devices, plays one to it and reads queue 1 until enough words are back
async function hear(core, prog, choice, bytes, talking, enough, tell, pause) {
  const sim = new Sim(core);
  const { dev, talk } = UNKNOWN[choice.kind](sim, choice, bytes);
  const words = [], at = []; // and a clock for each word
  let loaded = 0, began = 0;
  let quiet = null; // clock on which device had sent everything
  let status = null;

  function* device() {
    yield* talking ? talking(dev, bytes) : talk();
    quiet = sim.clock;
  }
  function* host() {
    yield* sim.load(prog);
    loaded = sim.clock;
    yield* sim.go();
    began = sim.clock;
    sim.start(device());
    while (quiet === null || (!enough(words, dev.sent) && sim.clock - quiet < 25 * MS)) {
      const w = yield* sim.pull(1);
      if (w === null) yield 2000;
      else {
        words.push(w);
        at.push(sim.clock);
        tell({ word: w, clock: sim.clock });
      }
    }
    status = yield* sim.status();
  }

  sim.start(host());
  const left = () => (status ? 0 : quiet === null ? PART : 3000);
  const speed = await drive(sim, left, tell, pause);
  const [round, copy, ...got] = words;
  return { ...speed, verdict: words.length < 2 ? null : guess(round, copy), got, sent: dev.sent,
    late: status?.[2], lost: status?.[6] >> 11 & 1, loaded, began, ended: sim.clock, at: at.slice(2), pins: Uint32Array.from(sim.pins) };
}

// runs identify.s until every byte of a message is back
export const identify = (core, source, choice, bytes, tell, pause) =>
  hear(core, assemble(source, "identify.s"), choice, bytes, null, (words, sent) => words.length >= sent.length + 2, tell, pause);

// runs number.s until it names a drawing, whose bytes start at first in got
export async function number(core, source, choice, dots, tell, pause) {
  const { first, talk } = DRAWN[choice.kind];
  const out = await hear(core, assemble(source, "number.s"), choice, dots, talk, (words) => words.at(-1) >> 15 === 1, tell, pause);
  const digit = out.got.at(-1) >> 15 === 1 ? Math.min(NONE, out.got.pop() & 15) : null;
  return { ...out, first, digit, named: digit === null ? null : out.at.pop() };
}

// ---- nine devices ----
const LONGEST = 90 * MS; // until we give up on a name
const AFTER = 12 * MS, ENOUGH = 96; // clocks we go on once a visitor's own recording has a name, and words we read of this at most
const ending = (name) => (name.kind === "uart" ? 12 * 60e6 / name.baud : MS); // a last word may take this long

// how many first words of a message end what a chip told
function heard(got, sent) {
  for (let n = Math.min(got.length, sent.length); n > 0; n--) {
    const from = got.length - n;
    if (got[from] === sent[0] && sent.slice(0, n).every((w, i) => w === got[from + i])) return n;
  }
  return 0;
}

// runs nine.s until every word of one message is back in order, a record holds what a real device sent
// nobody knows what a visitor's own recording says, so this has no words of its own
export async function hide(core, prog, choice, bytes, tell, pause, record = null) {
  const sim = new Sim(core), sent = [], letters = [], got = [], starts = [];
  const talk = record ? replay(sim, choice, record) : DEVICES[choice.kind](sim, choice, bytes, (word, letter = "") => {
    sent.push(word);
    letters.push(letter);
  });
  let whole = Infinity; // words of one message
  let first = null, name = null, status = null, began = 0, back = 0, seed = 7;

  function* device() {
    yield 0.2 * MS; // wires rest before a first edge
    for (;;) {
      starts.push(sim.clock + (record?.steps[2] ?? 0));
      yield* talk();
      if (record) return; // nobody can ask for more of a recording
      if (whole === Infinity) whole = sent.length;
      yield PAUSE * (0.6 + (seed = seed * 48271 % 2147483647) / 2147483647); // no real device keeps in step with our rounds
    }
  }
  function* host() {
    yield* sim.load(prog);
    yield* sim.frame(10, { addr: 2, words: [0x4cd1, 0] }); // crc 15 of can, low bit first
    yield* sim.go();
    began = sim.clock;
    sim.start(device());
    const over = began + (record ? record.steps.reduce((sum, v, i) => (i % 2 ? sum : sum + v), 0) : LONGEST);
    let end = record ? over + 8 * MS : over; // a recording is over soon
    while (back < whole && sim.clock < end) {
      const word = yield* sim.pull(1);
      if (word === null) yield 2000;
      else if (first === null) first = word;
      else if (name === null) {
        name = answer(first, word);
        const wire = record?.words?.any ? "any" : name.data === choice.miso ? "miso" : "mosi"; // two wires may talk at once
        tell({ name, wire, clock: sim.clock });
        // our tape plays 8 clocks in one until it is back at real time
        if (record && !record.words) end = Math.min(sim.clock + AFTER, Math.max(over, sim.clock + (sim.clock - began) / 7) + ending(name));
        if (!record?.words) continue;
        sent.push(...record.words[wire] ?? [null]);
        letters.push(...record.letters[wire] ?? []);
        whole = sent.length;
      } else {
        got.push(word);
        if (record && !record.words) {
          tell({ words: got.slice(), letters: spelled(name.kind, got), clock: sim.clock });
          if (got.length >= ENOUGH) end = sim.clock;
          continue;
        }
        back = heard(got, sent.slice(0, whole));
        tell({ words: sent.slice(0, back), letters: letters.slice(0, back), clock: sim.clock });
      }
    }
    status = yield* sim.status();
  }

  sim.start(host());
  const speed = await drive(sim, () => (status ? 0 : PART), tell, pause);
  return { ...speed, name, got, starts, sent: sent.slice(0, whole), whole: back === whole, late: status[2] };
}

// ---- any program ----
export const GUESTS = {
  none: "nothing",
  uart: "UART sender on ui0, 115200 baud",
  memory: "I2C memory on uio2 and uio3",
  controller: "I2C controller on uio2 and uio3",
  flash: "SPI flash on uio0 to uio3",
  host: "SPI controller on uio0 to uio3",
};

function guest(sim, kind) {
  const bus = { scl: 2, sda: 3, khz: 400 };
  const pins = { cs: 0, mosi: 1, miso: 2, sck: 3, mode: 0 };
  const text = [...new TextEncoder().encode("hello chip")];
  if (kind === "memory") new I2cMemory(sim, bus);
  else if (kind === "flash") new SpiFlash(sim, pins);
  else if (kind === "uart") return new Uart(sim, { wire: 8, baud: 115200 }).send(text);
  else if (kind === "controller") return i2c(sim, bus, [0x99, 0x88, 0x77]).talk();
  else if (kind === "host") {
    const dev = new SpiController(sim, pins);
    return (function* () {
      yield* dev.frame([0x05, 0xaa, 0xbb, 0xcc]);
      yield* dev.frame([0x85, 0, 0, 0]);
    })();
  }
  return null;
}

// runs a program for some clocks with one guest attached and words waiting in queue 0
export async function play(core, { source, name, kind, words, clocks }, tell, pause) {
  const sim = new Sim(core);
  const prog = assemble(source, name);
  sim.live = true;
  const talk = guest(sim, kind);
  let from = null;
  function* host() {
    yield* sim.load(prog);
    yield* sim.go();
    from = sim.clock;
    if (talk) sim.start(talk);
    for (const w of words) {
      while (((yield* sim.status())[3] >> 8 & 1) === 0) yield 500; // room in queue 0
      yield* sim.push(0, [w]);
    }
  }
  sim.start(host());
  const left = () => (from === null ? 1000 : from + clocks - sim.clock);
  const speed = await drive(sim, left, tell, pause);
  return { ...speed, from, ...state(core) };
}

// queues and threads as they stand now
function state(core) {
  const queues = Array.from({ length: 8 }, (_, q) => {
    const both = core._queue(q), wp = both >> 5, rp = both & 31;
    return Array.from({ length: (wp - rp) & 31 }, (_, i) => core._data(128 + q * 16 + ((rp + i) & 15)));
  });
  const NAMES = ["alive", "alone", "x", "y", "z", "p", "q", "pc", "late"];
  const threads = Array.from({ length: SLOTS }, (_, n) => ({
    ...Object.fromEntries(NAMES.map((k, i) => [k, core._slot(n, i)])),
    page: Array.from({ length: 16 }, (_, i) => core._data(256 + n * 16 + i)),
  }));
  return { queues, threads };
}
