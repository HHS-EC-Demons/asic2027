// turns strokes of a pen into 16 by 16 dots, as our chip gets a drawn number

export const SIZE = 16;
export const NONE = 10; // our chip says this or more for a drawing which is no digit
const LONG = 13.4; // dots from end to end of a path
const PEN = 0.9; // radius of our round pen in dots
const LEAN = 0.4; // most slant to take out, in dots to a side for each dot up
const WIDER = 1.5; // most a narrow drawing gets wider

// squared distance from a point to a line between a and b
function apart(x, y, [ax, ay], [bx, by]) {
  const dx = bx - ax, dy = by - ay, all = dx * dx + dy * dy;
  const t = all > 0 ? Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / all)) : 0;
  const u = ax + t * dx - x, v = ay + t * dy - y;
  return u * u + v * v;
}

// where a drawing begins and how far it goes, along x for 0 and y for 1
function reach(strokes, k) {
  const all = strokes.flat().map((p) => p[k]), low = Math.min(...all);
  return [low, Math.max(...all) - low];
}

// calls fn with length and both ends of every line
function lines(strokes, fn) {
  for (const stroke of strokes) for (let i = 1; i < stroke.length; i++) {
    const [ax, ay] = stroke[i - 1], [bx, by] = stroke[i];
    fn(Math.sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay)), ax, ay, bx, by);
  }
}

const part = (x) => Math.min(1, Math.max(0, x));

// takes slant out and makes a narrow drawing wider, since a pad may lie tilted, but leaves a single line as it is
function upright(drawing) {
  const [x0, y0] = drawing.flat()[0], near = drawing.map((s) => s.map(([x, y]) => [x - x0, y - y0]));
  let all = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
  lines(near, (far, ax, ay, bx, by) => {
    all += far;
    sx += far * (ax + bx) / 2;
    sy += far * (ay + by) / 2;
    sxx += far * (ax * ax + ax * bx + bx * bx) / 3;
    sxy += far * (2 * ax * ay + 2 * bx * by + ax * by + bx * ay) / 6;
    syy += far * (ay * ay + ay * by + by * by) / 3;
  });
  const mx = sx / all, my = sy / all, xx = sxx / all - mx * mx, xy = sxy / all - mx * my, yy = syy / all - my * my;
  if (!(yy > 0)) return drawing;
  // how far ink spreads off one straight line, 0 to 1, a plain 1 has less than 0.003
  const long = Math.sqrt((xx - yy) * (xx - yy) + 4 * xy * xy);
  const some = part(((xx + yy - long) / (xx + yy + long) - 0.003) / 0.027);
  const wide = reach(drawing, 0)[1], h = reach(drawing, 1)[1];
  const slope = some * part(wide > 0 ? 2 * h / wide - 1 : 1) * Math.min(LEAN, Math.max(-LEAN, xy / yy));
  const strokes = drawing.map((s) => s.map(([x, y]) => [x - slope * (y - y0), y])), w = reach(strokes, 0)[1];
  const wider = w > 0 ? 1 + some * (Math.min(WIDER, Math.max(1, Math.sqrt(h / w))) - 1) : 1;
  return strokes.map((s) => s.map(([x, y]) => [x * wider, y]));
}

// strokes hold points of any unit with y down, 32 bytes come back, or null for an empty drawing
// a row is two bytes from left to right, high bit first
export function dots(drawing) {
  if (!drawing.flat().length) return null;
  const strokes = upright(drawing), [left, w] = reach(strokes, 0), [top, h] = reach(strokes, 1);
  const scale = LONG / (Math.max(w, h) || 1);
  // middle of all ink goes to our middle, as far as ink stays inside
  let all = 0, right = 0, down = 0;
  lines(strokes, (far, ax, ay, bx, by) => {
    all += far;
    right += far * ((ax + bx) / 2 - left - w / 2);
    down += far * ((ay + by) / 2 - top - h / 2);
  });
  const room = (side) => Math.max(0, SIZE / 2 - PEN - side * scale / 2);
  const shift = (sum, most) => (all > 0 ? Math.min(most, Math.max(-most, -sum / all * scale)) : 0);
  const ox = SIZE / 2 + shift(right, room(w)), oy = SIZE / 2 + shift(down, room(h));
  const place = ([x, y]) => [(x - left - w / 2) * scale + ox, (y - top - h / 2) * scale + oy];
  const out = new Uint8Array(SIZE * SIZE / 8);
  for (const stroke of strokes) {
    const path = stroke.map(place);
    for (let i = 0; i < path.length; i++) {
      const a = path[Math.max(0, i - 1)], b = path[i];
      for (let row = 0; row < SIZE; row++) for (let col = 0; col < SIZE; col++) {
        if (apart(col + 0.5, row + 0.5, a, b) <= PEN * PEN) out[row * 2 + (col >> 3)] |= 128 >> (col & 7);
      }
    }
  }
  return out;
}

// a smooth path through some points
function curve(...points) {
  const at = (i) => points[Math.min(points.length - 1, Math.max(0, i))], out = [points[0]];
  for (let i = 1; i < points.length; i++) {
    const [a, b, c, d] = [at(i - 2), at(i - 1), at(i), at(i + 1)];
    for (let k = 1; k <= 6; k++) {
      const t = k / 6;
      out.push([0, 1].map((n) => b[n] + 0.5 * t * (c[n] - a[n] + t * (2 * a[n] - 5 * b[n] + 4 * c[n] - d[n] + t * (3 * (b[n] - c[n]) + d[n] - a[n])))));
    }
  }
  return out;
}

// digits 0 to 9 in a relaxed hand
export const SAMPLES = [
  [curve([0.6, 0.08], [0.42, 0.07], [0.26, 0.21], [0.18, 0.48], [0.24, 0.76], [0.42, 0.93], [0.62, 0.89], [0.77, 0.69], [0.8, 0.42], [0.72, 0.18], [0.57, 0.07], [0.46, 0.1])],
  [curve([0.36, 0.27], [0.47, 0.18], [0.57, 0.06], [0.56, 0.32], [0.54, 0.63], [0.52, 0.95])],
  [curve([0.23, 0.27], [0.31, 0.12], [0.49, 0.05], [0.68, 0.13], [0.72, 0.31], [0.61, 0.53], [0.41, 0.74], [0.22, 0.92], [0.42, 0.9], [0.62, 0.93], [0.82, 0.89])],
  [curve([0.24, 0.15], [0.43, 0.05], [0.64, 0.1], [0.7, 0.26], [0.59, 0.41], [0.42, 0.47], [0.62, 0.52], [0.76, 0.68], [0.69, 0.88], [0.46, 0.96], [0.23, 0.86])],
  [curve([0.37, 0.06], [0.3, 0.29], [0.18, 0.58], [0.45, 0.6], [0.83, 0.56]), curve([0.64, 0.3], [0.62, 0.6], [0.6, 0.96])],
  [curve([0.33, 0.1], [0.3, 0.27], [0.27, 0.46], [0.46, 0.4], [0.66, 0.47], [0.76, 0.66], [0.66, 0.87], [0.44, 0.95], [0.21, 0.86]), curve([0.33, 0.1], [0.54, 0.1], [0.77, 0.06])],
  [curve([0.67, 0.05], [0.47, 0.19], [0.31, 0.41], [0.23, 0.66], [0.32, 0.88], [0.52, 0.95], [0.71, 0.84], [0.73, 0.66], [0.58, 0.53], [0.4, 0.57], [0.26, 0.72])],
  [curve([0.2, 0.12], [0.42, 0.11], [0.62, 0.1], [0.79, 0.08], [0.68, 0.32], [0.54, 0.62], [0.43, 0.95])],
  [curve([0.68, 0.2], [0.5, 0.06], [0.3, 0.16], [0.32, 0.34], [0.52, 0.47], [0.72, 0.64], [0.7, 0.86], [0.5, 0.95], [0.28, 0.86], [0.27, 0.66], [0.48, 0.48], [0.67, 0.34], [0.69, 0.18])],
  [curve([0.72, 0.22], [0.55, 0.07], [0.34, 0.13], [0.25, 0.31], [0.36, 0.47], [0.56, 0.45], [0.7, 0.3], [0.73, 0.2], [0.72, 0.45], [0.66, 0.7], [0.57, 0.95])],
];
