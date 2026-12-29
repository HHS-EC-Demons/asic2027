// line codes of describe.js, how bits of each go out and come in on our chip, a port of tools/lines.py

const CLK = 60e6;
const LONGEST = 65000; // clocks one delay may last, longer waits are cut in parts
export const WINDOW = 60000; // and in parts of this where our chip counts bits

// a protocol our program cannot run, with a reason
export class Limit extends Error {
  limit = true;
}
const stop = (text) => {
  throw new Limit(text);
};

const { ceil, floor, max, min } = Math;
const half = (n) => floor(n / 2);
const twice = (v) => [v, v];

// python rounds a half to its even neighbour
export function round(x) {
  const low = floor(x), off = x - low;
  return off < 0.5 || (off === 0.5 && low % 2 === 0) ? low : low + 1;
}

// x with so many digits, and python takes an even one if two are as near
export function fixed(x, digits = 0) {
  const text = x.toFixed(digits), long = x.toFixed(60), at = long.indexOf(".") + (digits ? 1 + digits : 0);
  const rest = long.slice(at).replace(".", "");
  return /^50*$/.test(rest) && Number(long[at - 1]) % 2 === 0 ? long.slice(0, at) : text;
}

function delay(clocks, what) {
  if (clocks > LONGEST) stop(`too slow, ${what} lasts ${fixed(clocks)} clocks and one delay of our chip ends at ${LONGEST}`);
  return max(2, round(clocks));
}

export function chunks(n, most = 16) {
  const out = [];
  for (; n > 0; n -= most) out.push(min(n, most));
  return out;
}

// bits in order of time as a number
const pack = (bits, lowFirst) => bits.reduce((v, b, i) => v + (b << (lowFirst ? i : bits.length - 1 - i)), 0);

const times = (list, n) => Array.from({ length: n }, () => list).flat();

// a line code, b collects lines of a program
