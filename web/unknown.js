// nine devices to hide on four wires, each has one message and lists every word our chip should tell
// say gets a word and a letter if it stands for one of a visitor's
import { I2cController, I2cMemory, SpiController, SpiFlash, Uart } from "./devices.js";
import { ns } from "./sim.js";

const FIRST = 0x8000; // marks a first word of each message
const US = ns(1000), MS = ns(1e6);

const low = (v, n) => Array.from({ length: n }, (_, i) => v >>> i & 1);
const high = (v, n) => low(v, n).reverse();
const bytewise = (bytes) => bytes.flatMap((b) => low(b, 8));
const odd = (bits) => bits.reduce((a, b) => a ^ b, 0);
const chunks = (list, n) => Array.from({ length: Math.ceil(list.length / n) }, (_, i) => list.slice(i * n, i * n + n));
const letter = (b) => String.fromCharCode(b);

// rest of a division over bits in order of time, high bit first
function crc(bits, poly, start, width) {
  const mask = ~0 >>> (32 - width);
  let c = start;
  for (const b of bits) c = ((c << 1 ^ ((c >>> width - 1 & 1) === b ? 0 : poly)) & mask) >>> 0;
  return high(c, width);
}

// what a usb or ethernet packet carries at its end
const check = (...how) => crc(...how).map((b) => 1 - b);

// drives wires by their names in a choice
function wires(sim, choice, rest) {
  const who = {}, put = (name, v) => sim.drive(who, choice[name], v);
  for (const [name, v] of Object.entries(rest)) put(name, v);
  return put;
}

function uart(sim, choice, bytes, say) {
  const dev = new Uart(sim, choice);
  return function* () {
    for (const b of bytes) {
      say(b, letter(b));
      yield* dev.send([b]);
    }
  };
}

// writes a message to a memory, then reads it back
function i2c(sim, choice, bytes, say) {
  const dev = new I2cController(sim, choice);
  new I2cMemory(sim, choice);
  function* write(...all) {
    yield* dev.start();
    for (const [i, [b, text]] of all.entries()) {
      say(b << 1 | (i ? 0 : FIRST), text);
      yield* dev.write(b);
    }
  }
  return function* () {
    yield* write([0xa0], [0x10], ...bytes.map((b) => [b, letter(b)]));
    yield* dev.stop();
    yield* write([0xa0], [0x10]);
    yield* write([0xa1]);
    for (const [i, b] of bytes.entries()) {
      const last = i === bytes.length - 1; // a controller says no to end a read
      say(b << 1 | last, letter(b));
      yield* dev.read(!last);
    }
    yield* dev.stop();
  };
}

// asks a flash for its name, then writes a message in pages of 8 bytes
function spi(sim, choice, bytes, say) {
  const dev = new SpiController(sim, choice);
  new SpiFlash(sim, choice);
  function* frame(head, text = []) {
    [...head, ...text].forEach((b, i) => say(b | (i ? 0 : FIRST), i < head.length ? "" : letter(b)));
    yield* dev.frame([...head, ...text]);
  }
  return function* () {
    yield* frame([0x9f, 0, 0, 0]);
    for (const [i, page] of chunks(bytes, 8).entries()) {
      yield* frame([0x06]);
      yield* frame([0x02, 0, 0, i * 8], page);
      yield 400 * US; // a flash needs about this long to store a page
      yield* frame([0x05, 0]);
    }
  };
}

export const DEVICES = { uart, spi, i2c };
export const MOST = { uart: 40, spi: 48, i2c: 32 }; // letters of a message, others have none
export const PAUSE = 0.3 * MS; // before a device says its message again

// what a right name looks like
export function truth(c) {
  switch (c.kind) {
    case "uart": return { kind: "uart", wire: c.wire, baud: c.baud, inverted: c.inverted };
    case "spi": return { kind: "spi", cs: c.cs, sck: c.sck, data: c.mosi, rise: c.mode === 0 || c.mode === 3 };
    case "i2c": return { kind: "i2c", scl: c.scl, sda: c.sda };
    default: return null;
  }
}
