// outside devices written from public specifications, each keeps a list of what it sent
import { ns } from "./sim.js";

export const BAUDS = [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600];

// ---- uart, 8 data bits, no parity, 1 stop bit ----
export class Uart {
  constructor(sim, { wire, baud, inverted = false }) {
    Object.assign(this, { sim, wire, flip: Number(inverted), bit: ns(1e9 / baud), sent: [] });
    this.set(1);
  }

  set(v) {
    this.sim.drive(this, this.wire, v ^ this.flip);
  }

  *send(bytes) {
    for (const b of bytes) {
      for (const v of [0, ...bits(b).reverse(), 1]) {
        this.set(v);
        yield this.bit;
      }
      this.sent.push(b);
    }
  }
}

// high bit first
const bits = (b) => [7, 6, 5, 4, 3, 2, 1, 0].map((i) => b >> i & 1);

// ---- i2c, open drain, timing meets standard and fast mode ----
export class I2cController {
  constructor(sim, { scl, sda, khz }) {
    const bit = ns(1e6 / khz);
    Object.assign(this, { sim, scl, sda, low: bit * 0.6, high: bit * 0.4, sent: [], fresh: false });
  }

  *set(wire, v, wait) {
    this.sim.drive(this, wire, v);
    yield wait;
  }

  *start() {
    yield* this.set(this.sda, 1, this.low / 2);
    yield* this.set(this.scl, 1, this.low);
    yield* this.set(this.sda, 0, this.high);
    yield* this.set(this.scl, 0, this.low / 4);
    this.fresh = true;
  }

  *stop() {
    yield* this.set(this.sda, 0, this.low * 0.75);
    yield* this.set(this.scl, 1, this.high);
    yield* this.set(this.sda, 1, this.low * 2);
  }

  *bit(v) {
    yield* this.set(this.sda, v, this.low * 0.75);
    this.sim.drive(this, this.scl, 1);
    while (!this.sim.level(this.scl)) yield ns(100); // target may hold scl low
    yield this.high / 2;
    const got = this.sim.level(this.sda);
    yield this.high / 2;
    yield* this.set(this.scl, 0, this.low / 4);
    return got;
  }

  // keeps 8 data bits and ack, plus 0x200 on a first byte after a start
  *byte(v, ack) {
    let word = 0;
    for (const b of [...bits(v), ack]) word = word << 1 | (yield* this.bit(b));
    this.sent.push(word | this.fresh << 9);
    this.fresh = false;
    return word;
  }

  *write(v) {
    return ((yield* this.byte(v, 1)) & 1) === 0;
  }

  *read(more) {
    return (yield* this.byte(0xff, more ? 0 : 1)) >> 1;
  }
}

// 256 byte memory, answers one address
export class I2cMemory {
  constructor(sim, { scl, sda, addr = 0x50 }) {
    Object.assign(this, { sim, scl, sda, addr, state: "idle", n: 0, v: 0, at: 0 });
    this.mem = Uint8Array.from({ length: 256 }, (_, i) => i * 7 + 3);
    sim.watch((now, before) => this.see(now >> scl & 1, now >> sda & 1, before >> scl & 1, before >> sda & 1));
  }

  set(v) {
    this.sim.after(ns(100), () => this.sim.drive(this, this.sda, v));
  }

  see(c, d, pc, pd) {
    if (c && pc && d !== pd) {
      this.state = d ? "idle" : "addr";
      this.n = this.v = 0;
      this.set(1);
    } else if (this.state === "idle") return;
    else if (c && !pc) {
      if (this.n < 8) this.v = (this.v << 1 | d) & 255;
      else if (this.state === "read" && d) this.state = "idle";
      this.n += 1;
    } else if (!c && pc) this.fall();
  }

  fall() {
    const reading = this.state === "read";
    if (this.n === 8) {
      if (reading) this.set(1);
      else this.take();
    } else {
      if (this.n === 9) {
        this.n = 0;
        this.state = this.next;
        if (this.state === "read") this.out = this.mem[this.at++ & 255];
        else this.set(1);
      }
      if (this.state === "read") this.set(this.out >> (7 - this.n) & 1);
    }
  }

  take() {
    if (this.state === "addr") {
      if (this.v >> 1 !== this.addr) {
        this.state = "idle";
        return;
      }
      this.next = this.v & 1 ? "read" : "point";
    } else if (this.state === "point") {
      this.at = this.v;
      this.next = "write";
    } else {
      this.mem[this.at++ & 255] = this.v;
      this.next = "write";
    }
    this.set(0);
  }
}

// ---- spi, high bit first ----
export class SpiController {
  constructor(sim, { cs, sck, mosi, mode, half = ns(250) }) {
    Object.assign(this, { sim, cs, sck, mosi, idle: mode >> 1, late: mode & 1, half, sent: [] });
    sim.drive(this, sck, this.idle);
  }

  *frame(bytes) {
    const { sim, idle, late, half } = this;
    sim.drive(this, this.cs, 0);
    yield half;
    for (const b of bytes) {
      for (const v of bits(b)) {
        if (late) sim.drive(this, this.sck, 1 - idle);
        sim.drive(this, this.mosi, v);
        yield half;
        sim.drive(this, this.sck, late ? idle : 1 - idle);
        yield half;
        if (!late) sim.drive(this, this.sck, idle);
      }
      this.sent.push(b);
    }
    yield half;
    sim.drive(this, this.cs, 1);
    yield half * 4;
  }
}

const FLASH = { write: 0x02, read: 0x03, status: 0x05, enable: 0x06, id: 0x9f };

// flash memory, releases its data wire until it has something to say
export class SpiFlash {
  constructor(sim, { cs, sck, mosi, miso, mode }) {
    Object.assign(this, { sim, cs, sck, mosi, miso, edge: mode === 0 || mode === 3 ? 1 : 0 });
    this.mem = new Uint8Array(256).fill(0xff);
    this.writable = false;
    this.clear();
    sim.watch((now, before) => this.see(now, now ^ before));
  }

  clear() {
    Object.assign(this, { n: 0, v: 0, bytes: 0, cmd: 0, at: 0, out: null });
  }

  see(now, changed) {
    if (changed >> this.cs & 1) {
      if (this.cmd === FLASH.write) this.writable = false;
      this.clear();
      this.sim.drive(this, this.miso, 1);
    } else if (!(now >> this.cs & 1) && changed >> this.sck & 1) {
      if ((now >> this.sck & 1) === this.edge) this.sample(now >> this.mosi & 1);
      else if (this.out !== null) this.sim.drive(this, this.miso, this.out >> (7 - this.n) & 1);
    }
  }

  sample(bit) {
    this.v = (this.v << 1 | bit) & 255;
    this.n = (this.n + 1) % 8;
    if (this.n) return;
    this.take(this.v, this.bytes);
    this.bytes += 1;
  }

  take(v, i) {
    if (i === 0) {
      this.cmd = v;
      if (v === FLASH.enable) this.writable = true;
    } else if (i < 4) this.at = (this.at << 8 | v) & 255;
    else if (this.cmd === FLASH.write && this.writable) this.mem[this.at++ & 255] = v;

    if (this.cmd === FLASH.id) this.out = [0xef, 0x40, 0x18][i] ?? 0xff;
    else if (this.cmd === FLASH.status) this.out = this.writable ? 2 : 0;
    else if (this.cmd === FLASH.read && i >= 3) this.out = this.mem[this.at++ & 255];
  }
}
