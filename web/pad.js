// a drawing as strokes of a pen on a pad of COLS by ROWS dots, each stroke is a list of points and y goes down
import { SAMPLES } from "./number.js";

export const COLS = 128, ROWS = 96;
export const PEN = 4.4; // half of what a stroke measures across

// one of our own numbers in a relaxed hand
export const written = (digit) => SAMPLES[digit].map((stroke) => stroke.map(([x, y]) => [COLS / 2 + (x - 0.5) * 80, ROWS / 2 + (y - 0.5) * 80]));

const far = ([a, b], [c, d]) => Math.hypot(c - a, d - b);
const long = (stroke) => stroke.reduce((sum, p, i) => sum + (i ? far(stroke[i - 1], p) : 0), 1); // a point counts too

// first part of a drawing, as if a hand were still at it
export function part(strokes, share) {
  let left = strokes.reduce((sum, s) => sum + long(s), 0) * Math.min(1, Math.max(0, share));
  const out = [];
  for (const stroke of strokes) {
    if (left <= 0) break;
    const all = long(stroke);
    if (all <= left) out.push(stroke);
    else {
      const some = [stroke[0]];
      let way = left - 1;
      for (let i = 1; i < stroke.length && way > 0; i++) {
        const [a, b] = [stroke[i - 1], stroke[i]], step = far(a, b), f = Math.min(1, way / (step || 1));
        some.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]);
        way -= step;
      }
      out.push(some);
    }
    left -= all;
  }
  return out;
}

// how much ink lies on each dot, from 0 to 255 and from our top left dot on
export function ink(strokes, out = new Uint8Array(COLS * ROWS)) {
  out.fill(0);
  for (const stroke of strokes) {
    stroke.forEach((b, i) => {
      const a = stroke[i - 1] ?? b, [dx, dy] = [b[0] - a[0], b[1] - a[1]], all = dx * dx + dy * dy || 1, reach = PEN + 1;
      const [x0, x1] = [Math.max(0, Math.floor(Math.min(a[0], b[0]) - reach)), Math.min(COLS - 1, Math.ceil(Math.max(a[0], b[0]) + reach))];
      const [y0, y1] = [Math.max(0, Math.floor(Math.min(a[1], b[1]) - reach)), Math.min(ROWS - 1, Math.ceil(Math.max(a[1], b[1]) + reach))];
      for (let y = y0; y <= y1; y++) {
        for (let x = x0; x <= x1; x++) {
          const f = Math.min(1, Math.max(0, ((x + 0.5 - a[0]) * dx + (y + 0.5 - a[1]) * dy) / all));
          const v = (PEN + 0.5 - Math.hypot(x + 0.5 - a[0] - f * dx, y + 0.5 - a[1] - f * dy)) * 255, at = y * COLS + x;
          if (v > out[at]) out[at] = Math.min(255, v);
        }
      }
    });
  }
  return out;
}
