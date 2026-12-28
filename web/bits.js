// finds clocks on which our chip stores each bit of one byte, and all that switches around these
import { NONE } from "./unpack.js";

const BEFORE = 1, AFTER = 2; // clocks we show around a stored bit
const QUEUE = [144, 160]; // words of queue 1 in our data memory

// counts words a winner hands over, each is one write into queue 1
export function handed(die, { about, wrote }) {
  const memory = die.blocks.findIndex(({ name }) => name.includes("dmem"));
  let n = 0;
  for (let i = 0; i < about[1]; i += 2) n += wrote[i] >> 9 === memory && (wrote[i] & 511) >= QUEUE[0] && (wrote[i] & 511) < QUEUE[1];
  return n;
}

// flip-flops that take each bit of a byte, a device without a second edge brings its last bit when a word is whole
export const homes = (die, { slot, first, single }) => Array.from({ length: 8 }, (_, b) => (single && !b ? die.whole : die.letters)[slot][first + b]);

// a word starts right after one before was handed over, mark holds a state before that and how many were handed over by then
export async function bits(chip, die, { mark, word, slot, first, up, single }, rest) {
  const { value, about } = chip, letter = homes(die, { slot, first, single }), count = die.missing[slot];
  const missing = () => count.reduce((n, net, i) => n | (net === NONE ? 0 : value[net]) << i, 0);
  chip.load(mark.state);
  about[1] = 0;
  let n = mark.n, last = missing(), came = [], ones = new Map(), whole = null;
  for (let step = 1; n <= word && step < 200000; step++) {
    const clock = chip.time[0], held = letter.map((net) => value[net]);
    chip.run(clock + 1);
    if (about[1]) {
      n += handed(die, chip);
      about[1] = 0;
    }
    letter.forEach((net, b) => value[net] && !held[b] && ones.set(b, clock));
    const now = missing();
    if (now !== last) {
      if (last > 1 && now === last - 1) came.push(clock); // one more bit is in
      else {
        if (last === 1 && came.length > 6 && now === came.length + 1) whole = { came: [...came, clock], ones: new Map(ones) };
        came = [];
        ones = new Map();
      }
      last = now;
    }
    if (step % 3000 === 0) await rest();
  }
  if (!whole) return null;

  // a one is stored as its flip-flop turns on, a zero at a like moment before its bit is counted
  const place = (i) => (up ? i : whole.came.length - 1 - i) - first;
  const order = whole.came.map((clock, i) => ({ bit: place(i), clock })).filter(({ bit }) => bit >= 0 && bit < 8);
  const early = order.filter(({ bit }) => whole.ones.has(bit)).map(({ bit, clock }) => clock - whole.ones.get(bit));
  const lead = early.length ? Math.min(...early) : 0;
  for (const one of order) one.clock = whole.ones.get(one.bit) ?? one.clock - lead;

  chip.load(mark.state);
  const out = [];
  for (const { bit, clock } of order.sort((a, b) => a.clock - b.clock)) {
    while (chip.time[0] < clock - BEFORE) {
      chip.run(Math.min(clock - BEFORE, chip.time[0] + 3000));
      await rest();
    }
    // our look ends with a last bit, a device without a second edge clears all others on this very clock
    const levels = value.slice(), ticks = [], end = clock + (out.length < order.length - 1 ? AFTER : single ? -1 : 0);
    while (chip.time[0] <= clock + AFTER) {
      const shown = chip.time[0] <= end;
      chip.run(chip.time[0] + 1);
      if (shown) ticks.push({ moved: chip.moved.slice(0, about[0]), open: chip.open.slice() });
    }
    out.push({ bit, clock, value: value[letter[bit]], levels, ticks });
  }
  return out;
}
