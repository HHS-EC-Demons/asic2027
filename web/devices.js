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
