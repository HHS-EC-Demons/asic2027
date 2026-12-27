// our whole layout from far above as one picture, each dot tells how much of it lies under wires of each metal and under cells
import { ROW, SITE, X, Y } from "./unpack.js";

const WIDE = 0.13; // half a wire in micrometres, a little more than a real one so thin wires stay in sight

const HALF = 32768; // rounds a sum before its lower 16 bits go

// for some places where boxes start or end, a first or last dot and how much of this dot a box covers, of 256
function rims(places, long, most, last) {
  const dot = new Uint16Array(places.length), share = new Uint16Array(places.length);
  places.forEach((place, i) => {
    const at = Math.min(most, Math.max(0, place * most / long));
    dot[i] = last ? Math.max(0, Math.ceil(at) - 1) : Math.min(most - 1, Math.floor(at));
    share[i] = 256 * (last ? at - dot[i] : dot[i] + 1 - at);
  });
  return { dot, share };
}
const steps = (unit, by, long) => Array.from({ length: Math.ceil(long / unit) + 2 }, (_, i) => i * unit + by);

// A graphics card could draw all of these pieces too, but nothing on a screen moves meanwhile,
// and a computer without one needs a minute for that.
export function photo({ width, height, stripes, kinds, cells, wires, nx, ny }, across) {
  const high = Math.round(across * height / width), n = across * high, dots = new Uint8Array(n * 4), sum = new Uint16Array(n);
  const plan = (x0, x1, y0, y1) => [rims(x0, width, across), rims(x1, width, across, true), rims(y0, height, high), rims(y1, height, high, true)];

  // a box adds as much of its tone to each dot as it covers of that dot
  const box = ([a, b, c, d], x0, y0, x1, y1, tone) => {
    const left = a.dot[x0], right = b.dot[x1], first = a.share[x0], last = b.share[x1], top = c.dot[y0], end = d.dot[y1];
    for (let y = top; y <= end; y++) {
      const part = tone * ((y === top ? c.share[y0] : 256) + (y === end ? d.share[y1] - 256 : 0)), from = y * across;
      if (left === right) {
        sum[from + left] += part * (first + last - 256) + HALF >> 16;
        continue;
      }
      sum[from + left] += part * first + HALF >> 16;
      const full = part >> 8;
      for (let i = from + left + 1, stop = from + right; i < stop; i++) sum[i] += full;
      sum[from + right] += part * last + HALF >> 16;
    }
  };
  const keep = (channel) => {
    for (let i = 0, k = channel; i < n; i++, k += 4) {
      const v = sum[i];
      dots[k] = v > 255 ? 255 : v;
    }
    sum.fill(0);
  };

  const rows = plan(steps(SITE, 0.1, width), steps(SITE, -0.1, width), steps(ROW, 0.3, height), steps(ROW, -0.3, height));
  for (let i = 0; i < cells.of.length * 4; i += 4) {
    const site = cells.at[i], row = cells.at[i + 1], { wide } = kinds[cells.at[i + 2]];
    box(rows, site, row, site + wide, row + 1, Math.round(255 * (0.45 + 0.5 * ((wide * SITE - 0.2) * 21.3 % 1))));
  }
  keep(3);
  const power = plan(...[-1, 1].map((way) => stripes.map(([, wide, x]) => (x + way * wide / 2) / 1000)), stripes.map(([, , , low]) => low / 1000), stripes.map(([, , , , top]) => top / 1000));
  stripes.forEach((_, i) => box(power, i, i, i, i, 255));
  const { ends, first } = wires, paths = plan(...[[X, width], [Y, height]].flatMap(([unit, long]) => [steps(unit, -WIDE, long), steps(unit, WIDE, long)]));
  for (let floor = 0; floor < 3; floor++) { // upper ones come first
    for (let i = first[floor * nx * ny] * 4, end = first[(floor + 1) * nx * ny] * 4; i < end; i += 4) box(paths, ends[i], ends[i + 1], ends[i + 2], ends[i + 3], 255);
    keep(2 - floor);
  }
  return { across, high, dots };
}
