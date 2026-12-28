// draws samples and random strokes with web/number.js and names them with web/test/plain.mjs, for same.py
import { readFileSync } from "node:fs";
import { assemble } from "../web/asm.js";
import { dots, SAMPLES } from "../web/number.js";
import { sums } from "../web/test/plain.mjs";

const prog = assemble(readFileSync(new URL("../programs/number.s", import.meta.url), "utf8"));
let seed = 7;
const random = () => (seed = seed * 48271 % 2147483647) / 2147483647;
const near = (most) => (random() * 2 - 1) * most;

// one to three strokes which wander, some only along x or y, some in whole steps of a pad
function strokes(n) {
  const unit = [1, 100, 1e4, 0.01][n & 3], flat = n % 10, whole = unit > 1 && n % 3 === 0;
  return Array.from({ length: 1 + (random() * 3 | 0) }, () => {
    let x = random(), y = random(), dx = near(0.1), dy = near(0.1);
    return Array.from({ length: 1 + (random() * 30 | 0) }, () => {
      dx = dx * 0.8 + near(0.05);
      dy = dy * 0.8 + near(0.05);
      if (flat !== 8) x += dx;
      if (flat !== 9) y += dy;
      return [x * unit, y * unit].map((v) => (whole ? Math.round(v) : v));
    });
  });
}

const bent = (n) => {
  const slant = near(0.6), wide = 1 + near(0.4);
  return SAMPLES[n % 10].map((s) => s.map(([x, y]) => [x * wide - y * slant + near(0.02), y + near(0.02)]));
};

const drawings = [...SAMPLES, ...Array.from({ length: 300 }, (_, n) => strokes(n)), ...Array.from({ length: 300 }, (_, n) => bent(n))];
console.log(JSON.stringify(drawings.map((d) => {
  const bytes = dots(d), rows = Array.from({ length: 16 }, (_, i) => bytes[2 * i] << 8 | bytes[2 * i + 1]);
  return { strokes: d, rows, sums: sums(rows, prog) };
})));
