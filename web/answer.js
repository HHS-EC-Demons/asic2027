// second screen, a drawing our chip gave back and behind an arrow its number, or that this is none
import { digit } from "./digits.js";
import { NONE } from "./number.js";
import { Screen } from "./screen.js";

const COLS = 160, ROWS = 60, SIZE = 3;
const NOT = ["Not a", "single", "digit", "number"], LINE = 14; // each on a line of its own

export class Answer extends Screen {
  constructor(group, how) {
    super(group, { ...how, cols: COLS, rows: ROWS });
  }

  // first n bytes of a drawing, then a number once it is known
  show(bytes, n, number) {
    const key = `${bytes?.slice(0, n)}|${number}`;
    if (key === this.key) return;
    this.key = key;
    this.dots.fill(0);
    if (bytes) this.drawing(bytes, 18, 6, SIZE, (r) => (r * 2 < n ? 255 : 0));
    if (number !== null) {
      for (let i = 0; i < 9; i++) this.fill(78 + i, 21 + i, 3, 19 - 2 * i);
      if (number === NONE) NOT.forEach((text, i) => this.lay(digit(text, 62, LINE + 4, 10, 11), 62, 96, 3 + i * LINE));
      else this.lay(digit(number, 48, ROWS, 44), 48, 98, 0);
    }
    this.map.needsUpdate = true;
  }
}
