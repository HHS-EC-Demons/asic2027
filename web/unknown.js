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

// a real device keeps its own speed
export const paced = (choice, { baud, mode }) => ({ ...choice, baud, rate: baud, mode, inverted: false });

// plays what somebody recorded at a real device, steps hold clocks since a last change and then a level for each wire
export function replay(sim, choice, { wires, steps }) {
  const who = {}, put = (levels) => wires.forEach((name, i) => sim.drive(who, choice[name], levels >> i & 1));
  put(steps[1]);
  return function* () {
    for (let i = 2; i < steps.length; i += 2) {
      yield steps[i];
      put(steps[i + 1]);
    }
  };
}

// writes a message to a memory, then reads it back
const PAGE = 8;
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
  // a memory takes one page of eight bytes at a time
  const pages = Array.from({ length: Math.ceil(bytes.length / PAGE) }, (_, i) => [0x10 + i * PAGE, bytes.slice(i * PAGE, (i + 1) * PAGE)]);
  return function* () {
    for (const [at, page] of pages) {
      yield* write([0xa0], [at], ...page.map((b) => [b, letter(b)]));
      yield* dev.stop();
      yield PAUSE / 2;
    }
    for (const [at, page] of pages) {
      yield* write([0xa0], [at]);
      yield* write([0xa1]);
      for (const [i, b] of page.entries()) {
        const last = i === page.length - 1; // a controller says no to end a read
        say(b << 1 | last, letter(b));
        yield* dev.read(!last);
      }
      yield* dev.stop();
      if (at < pages.at(-1)[0]) yield PAUSE / 2;
    }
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

// a low speed keyboard, a host asks every 1 ms and gets up to 8 bytes
function usb(sim, choice, bytes, say) {
  const put = wires(sim, choice, { dp: 0, dm: 1 }), bit = ns(1e9 / 1.5e6);
  const line = (rest) => (put("dp", 1 - rest), put("dm", rest));
  let turn = 0;
  function* end() {
    put("dp", 0);
    put("dm", 0);
    yield 2 * bit;
    line(1);
    yield bit;
  }
  function* packet(name, body = [], text = "") {
    const all = [name | (name ^ 15) << 4, ...body];
    all.forEach((b, i) => say(b | (i ? 0 : FIRST), text[i - 1]));
    let level = 1, ones = 0;
    for (const b of [...low(0x80, 8), ...bytewise(all)]) {
      level ^= 1 - b;
      line(level);
      yield bit;
      ones = b ? ones + 1 : 0;
      if (ones < 6) continue;
      line(level ^= 1); // six ones in a row, so a change is stuffed in
      yield bit;
      ones = 0;
    }
    yield* end();
  }
  const pack = (bits) => chunks(bits, 8).map((part) => part.reduce((v, b, i) => v | b << i, 0));
  return function* () {
    for (const part of chunks(bytes, 8)) {
      yield* end(); // a pulse each 1 ms keeps a slow device awake
      yield 20 * US;
      const to = [...low(5, 7), ...low(1, 4)], bits = bytewise(part); // address 5, endpoint 1
      yield* packet(0x9, pack([...to, ...check(to, 0x05, 0x1f, 5)]));
      yield 5 * bit;
      yield* packet((turn ^= 1) ? 0x3 : 0xb, [...part, ...pack(check(bits, 0x8005, 0xffff, 16))], part.map(letter));
      yield 4 * bit;
      yield* packet(0x2);
      yield 900 * US;
    }
  };
}

// a computer that asks who has address 10.0.0.2, 10 million bits a second
function ethernet(sim, choice, bytes, say) {
  const put = wires(sim, choice, { rd: 0 }), half = ns(50);
  const from = [2, 0, 0, 0, 0, 1], all = Array(6).fill(255);
  const frame = [...all, ...from, 8, 6, 0, 1, 8, 0, 6, 4, 0, 1, ...from, 10, 0, 0, 1, 0, 0, 0, 0, 0, 0, 10, 0, 0, 2];
  while (frame.length < 60) frame.push(0);
  const bits = bytewise(frame);
  return function* () {
    for (const [a, b] of chunks(frame.slice(0, 14), 2)) say(a | b << 8);
    for (const b of [...Array(31).fill([1, 0]).flat(), 1, 1, ...bits, ...check(bits, 0x04c11db7, 0xffffffff, 32)]) {
      put("rd", 1 - b);
      yield half;
      put("rd", b);
      yield half;
    }
    put("rd", 1);
    yield 6 * half;
    put("rd", 0);
  };
}

// a debugger resets a chip and reads its id, both sides move their wires as a clock falls
function jtag(sim, choice, bytes, say) {
  const put = wires(sim, choice, { tck: 0, tms: 1, tdi: 1, tdo: 1 }), half = ns(250);
  let back = 1;
  function* clock(mode, next = 1) {
    put("tck", 0);
    yield ns(12);
    put("tdo", back);
    yield ns(8);
    put("tms", mode);
    yield half;
    put("tck", 1);
    yield half;
    back = next;
  }
  return function* () {
    const id = low(choice.id, 32);
    say(choice.id & 0xffff);
    say(choice.id >>> 16);
    for (const mode of [1, 1, 1, 1, 1, 1, 0, 1, 0]) yield* clock(mode);
    yield* clock(0, id[0]);
    for (let i = 1; i <= 32; i++) yield* clock(Number(i === 32), id[i]);
    yield* clock(1);
    yield* clock(0);
    put("tck", 0);
    put("tdo", 1);
  };
}

// a debugger wakes a chip, reads its id and picks a register
function swd(sim, choice, bytes, say) {
  const put = wires(sim, choice, { clk: 0, dio: 1 }), half = ns(250);
  function* host(bits) {
    for (const b of bits) {
      put("dio", b);
      yield half;
      put("clk", 1);
      yield half;
      put("clk", 0);
      yield ns(10);
    }
  }
  function* target(bits) {
    for (const b of bits) {
      yield half;
      put("clk", 1);
      yield ns(15);
      put("dio", b); // after a clock rose
      yield half - ns(15);
      put("clk", 0);
      yield ns(10);
    }
  }
  function* ask(read, at, v) {
    const what = [0, read, ...low(at >> 2, 2)], body = low(v, 32), full = [...body, odd(body)];
    const bits = [...what, odd(what), 0, 1];
    say(FIRST | bits.reduce((v, b) => v << 1 | b, 0));
    say(v & 0xffff);
    say(v >>> 16);
    yield* host([1, ...bits]);
    put("dio", 1); // let go, and a pull up holds this wire
    yield* target([1, 0, 0, ...(read ? full : []), 1, 1]);
    if (!read) yield* host(full);
    yield* host(Array(8).fill(0));
  }
  return function* () {
    const ones = Array(56).fill(1);
    yield* host([...ones, ...low(0xe79e, 16), ...ones, 0, 0, 0, 0]);
    yield* ask(1, 0, choice.id);
    yield* ask(0, 8, 0xf0);
    put("dio", 1);
  };
}

// keys of scan code set 2, a capital letter or a mark above a digit needs shift
const PLAIN = "abcdefghijklmnopqrstuvwxyz0123456789 -=,./;'";
const CODES = [0x1c, 0x32, 0x21, 0x23, 0x24, 0x2b, 0x34, 0x33, 0x43, 0x3b, 0x42, 0x4b, 0x3a, 0x31, 0x44, 0x4d, 0x15, 0x2d, 0x1b, 0x2c, 0x3c, 0x2a,
  0x1d, 0x22, 0x35, 0x1a, 0x45, 0x16, 0x1e, 0x26, 0x25, 0x2e, 0x36, 0x3d, 0x3e, 0x46, 0x29, 0x4e, 0x55, 0x41, 0x49, 0x4a, 0x4c, 0x52];
const SHIFTED = "ABCDEFGHIJKLMNOPQRSTUVWXYZ)!@#$%^&*( _+<>?:\"";
const SHIFT = 0x12, UP = 0xf0;
export const typed = (b) => PLAIN.includes(letter(b)) || SHIFTED.includes(letter(b));

function ps2(sim, choice, bytes, say) {
  const put = wires(sim, choice, { clk: 1, dat: 1 }), beat = 15 * US;
  function* send(code, text) {
    say(code, text);
    const bits = low(code, 8);
    for (const b of [0, ...bits, 1 - odd(bits), 1]) {
      put("dat", b);
      yield beat;
      put("clk", 0);
      yield 2 * beat;
      put("clk", 1);
      yield beat;
    }
    yield 150 * US;
  }
  return function* () {
    for (const b of bytes) {
      const i = PLAIN.indexOf(letter(b)), code = CODES[i < 0 ? SHIFTED.indexOf(letter(b)) : i];
      if (i < 0) yield* send(SHIFT);
      yield* send(code, letter(b));
      yield* send(UP);
      yield* send(code);
      if (i >= 0) continue;
      yield* send(UP);
      yield* send(SHIFT);
    }
  };
}

// one part of a car sends up to 8 bytes at a time, and another part answers
function can(sim, choice, bytes, say) {
  const put = wires(sim, choice, { rx: 1 }), bit = ns(1e9 / choice.rate);
  return function* () {
    for (const [i, part] of chunks(bytes, 8).entries()) {
      const id = 0x123 + i;
      say(FIRST | id);
      for (const b of part) say(b, letter(b));
      const bits = [0, ...high(id, 11), 0, 0, 0, ...high(part.length, 4), ...part.flatMap((b) => high(b, 8))];
      let run = 0, last = 2;
      for (const b of [...bits, ...crc(bits, 0x4599, 0, 15)]) {
        put("rx", b);
        yield bit;
        run = b === last ? run + 1 : 1;
        last = b;
        if (run < 5) continue;
        put("rx", last = 1 - b); // five alike, so an opposite one is stuffed in
        yield bit;
        run = 1;
      }
      for (const b of [1, 0, 1, 1, 1, 1, 1, 1, 1, 1]) { // a zero is an answer
        put("rx", b);
        yield bit;
      }
      yield 100 * US;
    }
  };
}

export const DEVICES = { uart, spi, i2c, usb, ethernet, jtag, swd, ps2, can };
export const MOST = { uart: 40, spi: 48, i2c: 32, usb: 32, ps2: 16, can: 32 }; // letters of a message, others have none
export const PAUSE = 0.3 * MS; // before a device says its message again

// what a right name looks like
export function truth(c) {
  switch (c.kind) {
    case "uart": return { kind: "uart", wire: c.wire, baud: c.baud, inverted: c.inverted };
    case "spi": return { kind: "spi", cs: c.cs, sck: c.sck, data: c[c.told ?? "mosi"], rise: c.mode === 0 || c.mode === 3 };
    case "i2c": return { kind: "i2c", scl: c.scl, sda: c.sda };
    case "usb": return { kind: "usb", dm: c.dm, dp: c.dp };
    case "ethernet": return { kind: "ethernet", wire: c.rd };
    case "jtag": return { kind: "jtag", tck: c.tck, tms: c.tms, tdo: c.tdo };
    case "swd": return { kind: "swd", clk: c.clk, dio: c.dio };
    case "ps2": return { kind: "ps2", clk: c.clk, dat: c.dat };
    default: return { kind: "can", wire: c.rx, baud: c.rate };
  }
}
