// draws wire protocols nobody has planned, a port of invented/draw.py, so equal seeds give equal descriptions

const ROUND = [1, 1.2, 1.25, 1.5, 1.6, 2, 2.4, 2.5, 3, 3.2, 4, 4.8, 5, 6, 6.4, 7.5, 8, 9.6];
const BAUD = [1200, 2400, 4800, 9600, 19200, 31250, 38400, 57600, 115200, 230400, 250000, 460800, 500000, 921600,
  1000000, 1500000, 2000000, 3000000];
const POLYS = { 4: [0x3, 0xf], 5: [0x05, 0x15, 0x09], 6: [0x03, 0x27, 0x2f], 7: [0x09, 0x65], 8: [0x07, 0x1d, 0x2f, 0x31, 0x9b, 0xd5],
  10: [0x233], 11: [0x385], 12: [0x80f], 14: [0x0805], 15: [0x4599], 16: [0x1021, 0x8005, 0x3d65, 0xc867] };
const RATES = [1000, 4_000_000];

const { floor, max, min } = Math;
const range = (a, b) => Array.from({ length: max(0, b - a) }, (_, i) => a + i);

// ---- sha256 ----
const primes = range(2, 312).filter((n) => range(2, n).every((d) => n % d));
const part = (x) => floor((x - floor(x)) * 2 ** 32); // first 32 bits behind a point
const KEYS = primes.slice(0, 64).map((p) => part(Math.cbrt(p))), START = primes.slice(0, 8).map((p) => part(Math.sqrt(p)));
const turn = (x, n) => x >>> n | x << 32 - n;

export function sha256(text) {
  const bytes = [...new TextEncoder().encode(text)], bits = bytes.length * 8;
  bytes.push(128);
  while (bytes.length % 64 !== 56) bytes.push(0);
  bytes.push(0, 0, 0, 0, ...[24, 16, 8, 0].map((n) => bits >>> n & 255));
  const state = [...START];
  for (let at = 0; at < bytes.length; at += 64) {
    const w = range(0, 16).map((i) => bytes[at + 4 * i] << 24 | bytes[at + 4 * i + 1] << 16 | bytes[at + 4 * i + 2] << 8 | bytes[at + 4 * i + 3]);
    let [a, b, c, d, e, f, g, h] = state;
    for (let i = 0; i < 64; i++) {
      if (i > 15) {
        const x = w[i - 15], y = w[i - 2];
        w[i] = w[i - 16] + w[i - 7] + (turn(x, 7) ^ turn(x, 18) ^ x >>> 3) + (turn(y, 17) ^ turn(y, 19) ^ y >>> 10) | 0;
      }
      const one = h + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + (e & f ^ ~e & g) + KEYS[i] + w[i] | 0;
      const two = (turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
      [a, b, c, d, e, f, g, h] = [one + two | 0, a, b, c, d + one | 0, e, f, g];
    }
    [a, b, c, d, e, f, g, h].forEach((v, i) => (state[i] = state[i] + v | 0));
  }
  return state.map((v) => v >>> 0);
}

// random numbers from sha256, alike on every machine
class Dice {
  constructor(seed) {
    Object.assign(this, { seed, n: 0, pool: [] });
  }

  below(n) {
    if (!this.pool.length) this.pool = sha256(`${this.seed}/${this.n++}`);
    const [high, low] = this.pool.splice(0, 2);
    return Number((BigInt(high) << 32n | BigInt(low)) % BigInt(n));
  }

  pick(...of) {
    return of[this.below(of.length)];
  }

  between(a, b) {
    return a + this.below(b - a + 1);
  }

  chance(percent) {
    return this.below(100) < percent;
  }

  weigh(of) {
    let k = this.below(Object.values(of).reduce((a, b) => a + b));
    for (const [name, w] of Object.entries(of)) {
      if (k < w) return name;
      k -= w;
    }
    return null;
  }

  mix(list) {
    return list.map((v) => [this.below(1 << 20), v]).sort((a, b) => a[0] - b[0]).map(([, v]) => v);
  }

  // on a log scale, mostly round numbers
  rate(low, high) {
    const r = low * (high / low) ** (this.below(2 ** 30) / 2 ** 30);
    if (this.chance(30)) return Math.trunc(Number(r.toExponential(2)));
    const step = 10 ** floor(Math.log10(r)), far = (v) => Math.abs(Math.log(v / r));
    return Math.trunc(ROUND.flatMap((k) => [k * step, k * step * 10]).reduce((a, b) => (far(b) < far(a) ? b : a)));
  }

  // size of a field, whole characters behind start bits
  field(char, few, many) {
    return char ? char * this.between(1, max(1, floor(min(many, 16) / char))) : this.between(few, many);
  }
}

// ---- one protocol ----
// drawn anew until it makes sense to anybody who builds it
