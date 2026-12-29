// second screen, a drawing our chip gave back and behind an arrow its number, or that this is none
import { INK, digit } from "./digits.js";
import { NONE } from "./number.js";
import { Screen } from "./screen.js";
import { clamp } from "./shots.js";
import { LEAVES, late, part } from "./story.js";

const COLS = 160, ROWS = 60, SIZE = 3, X = 18, Y = 6; // our drawing begins there
const LEFT = 98, WIDE = 48, TALL = 44, BIG = TALL / INK; // and our number on a picture so wide, itself so tall, each of its large dots so wide
const NOT = ["Not a", "single", "digit", "number"], LINE = 14; // each on a line of its own

// a small dot belongs to one of 16 large ones
const large = (at, all) => clamp(Math.round((at + 0.5 - all / 2) / BIG + 7.5), 0, 15);

export class Answer extends Screen {
  constructor(group, how) {
    super(group, { ...how, cols: COLS, rows: ROWS });
  }

  // where a dot of our drawing lies and how large it is, or a large dot of our number
  dot(i, number) {
    const [c, r] = [i % 16, i >> 4];
    return number ? [LEFT + WIDE / 2 + (c - 7.5) * BIG, ROWS / 2 + (r - 7.5) * BIG, BIG] : [X + c * SIZE + 1, Y + r * SIZE + 1, SIZE - 1];
  }

  // a drawing, then an arrow and its number, seconds tell how long ago a first dot of our drawing landed, and one of our number
  show(bytes, first, number, next = first) {
    const key = `${bytes}|${number}|${[first, next].map((s) => Math.round(clamp(s, -0.01, LEAVES) * 250))}`;
    if (key === this.key) return;
    this.key = key;
    this.dots.fill(0);
    if (bytes) this.drawing(bytes, X, Y, SIZE, (r, c) => (first >= late(r * 16 + c) ? 255 : 0));
    if (number !== null) {
      for (let i = 0; i < 9 * part(first, 0.05, LEAVES); i++) this.fill(78 + i, 21 + i, 3, 19 - 2 * i);
      // words come from left to right, and each part of a number with its own large dot
      if (number === NONE) NOT.forEach((text, i) => this.lay(digit(text, 62, LINE + 4, 10, 11).map((v, k) => (k % 62 < 62 * part(next, 0, LEAVES) ? v : 0)), 62, 96, 3 + i * LINE));
      else this.lay(digit(number, WIDE, ROWS, TALL).map((v, k) => (next >= late(large(k % WIDE, WIDE) + large(Math.floor(k / WIDE), ROWS) * 16) ? v : 0)), WIDE, LEFT, 0);
    }
    this.map.needsUpdate = true;
  }
}
