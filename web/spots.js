// where words lie beside a part, and where our camera stands to see both
import { D, W } from "./board.js";
import { RAD, lens, mix, seen, shot } from "./shots.js";

const LETTERS = 27; // most of these in one line
const RIM = 0.35; // words stay this far away from our board's edge
export const HIDDEN = 40; // price of words behind or on a large part
const LINED = { memory: 1, usb: 1, display: 1, touch: 1, power: 1, guard: 1, can: 1, coil: 1, crystal: 1, hole: 1, pins: 1 };
const HEAD = 76, FOOT = 104, SIDE = 24; // pixels our header, our buttons and an empty rim take
const SHARE = [0.145, 0.165]; // but header and buttons get no more than this share of a low window

// lines of about equal length
export function wrap(text) {
  const words = text.split(" "), out = [];
  for (let left = Math.ceil(text.length / LETTERS); left > 0; left--) {
    const long = words.join(" ").length / left;
    let line = words.shift() ?? "";
    while (words.length && (left === 1 || line.length + 1 + words[0].length / 2 <= long)) line += ` ${words.shift()}`;
    out.push(line);
  }
  return out.join("\n");
}

// a tall window sees our board from its left side, so a runs to a visitor's right and b comes nearer
export const turned = (tall, a, b) => (tall ? [-b, a] : [a, b]);
export const back = (tall, x, z) => (tall ? [z, -x] : [x, z]);

// what each part hides for a visitor, from a far left corner to a near right one, flat is how far one unit of height reaches over what lies behind
const hides = (things, own, flat, tall) => things.filter((thing) => thing.box ?? thing.area).map((thing) => {
  const [x, z, w, d, high] = thing.box ?? thing.area, [a, b] = back(tall, x, z), [wide, deep] = tall ? [d, w] : [w, d];
  return { thing, x0: a - wide / 2 - 0.1, x1: a + wide / 2 + 0.1, y0: b - deep / 2 - 0.1 - (thing === own ? 0 : high * flat), y1: b + deep / 2 + 0.1 };
});
const share = ({ x0, x1, y0, y1 }, [left, top, long, high]) => Math.max(0, Math.min(x1, left + long) - Math.max(x0, left)) * Math.max(0, Math.min(y1, top + high) - Math.max(y0, top));

// parts which cover an area for a visitor
export const covers = (things, own, area, flat, tall) => hides(things, own, flat, tall).filter((one) => share(one, area)).map(({ thing }) => thing);

const steps = (n, by) => Array.from({ length: 2 * n + 1 }, (_, i) => (i - n) * by);

// far left corner of an area for words beside a part, room is what this part hides to each side of its middle, behind and in front of it,
// a wide window likes its sides best and a tall one its front, small parts make room, and its price says if words have to cover a large one
export function beside(things, own, [a, b], { side, behind, front }, [long, high], flat, tall) {
  const [far, near] = (tall ? [D, W] : [W, D]).map((v) => v / 2 - RIM), tries = [];
  for (const out of [0, 0.4, 0.8, 1.2]) {
    for (const db of steps(6, 0.35)) {
      const top = b - high / 2 + db, more = Math.abs(db) * 0.4 + out + (tall ? 2.5 : 0);
      tries.push([a + side + out, top, more], [a - side - out - long, top, more + 0.3]);
    }
    for (const da of steps(7, 0.4)) {
      const left = a - long / 2 + da, more = Math.abs(da) * 0.3 + out + (tall ? 0 : 1.2);
      tries.push([left, b + front + out, more], [left, b - behind - out - high, more + 2.5]);
    }
  }
  // an outline around a chip or a can stays on our board, so words there read badly
  const cost = ({ kind, large, area }, part) => (large ? HIDDEN : kind in LINED ? 1.5 + part : area ? 0.5 + part * 0.2 : 0.3 + part * 0.5);
  const all = hides(things, own, flat, tall);
  let best = null, least = Infinity;
  for (const [left, top, more] of tries.sort((p, q) => p[2] - q[2])) {
    if (more >= least) break; // no later place can be better
    if (left < -far || left + long > far || top < -near || top + high > near) continue;
    let sum = more;
    for (const one of all) {
      const part = share(one, [left, top, long, high]);
      if (part) sum += one.thing === own ? HIDDEN : cost(one.thing, part);
    }
    if (sum < least) [best, least] = [[left, top, sum], sum];
  }
  return best ?? [...tries[0].slice(0, 2), HIDDEN];
}

// stands as near as it can while all these points are in view, but no nearer than least
export function view(points, { turn, up, fov }, least, [w, h], blur, lid) {
  const open = lens(fov, w / h), side = Math.max(SIDE, w * 0.06), [head, foot] = [HEAD, FOOT].map((v, i) => Math.min(v, h * SHARE[i])), [s, c] = [Math.sin(turn * RAD), Math.cos(turn * RAD)];
  let to = [0, 1, 2].map((k) => points.reduce((sum, p) => sum + p[k], 0) / points.length), far = least * 1.5, one;
  for (let i = 0; i < 14; i++) {
    one = shot(to, [far, turn, up], fov, blur, lid);
    const at = points.map(seen({ ...one, fov: open }, [w, h])), [x0, x1, y0, y1] = [0, 1].flatMap((k) => [Math.min, Math.max].map((most) => most(...at.map((p) => p[k]))));
    const unit = h / 2 / Math.tan(open * RAD / 2) / far, dx = ((x0 + x1) / 2 - w / 2) / unit, dy = ((y0 + y1) / 2 - mix(head, h - foot, 0.5)) / unit / Math.sin(up * RAD);
    to = [to[0] + c * dx + s * dy, to[1], to[2] - s * dx + c * dy];
    far = Math.max(least, far * Math.max((x1 - x0) / (w - 2 * side), (y1 - y0) / (h - head - foot)));
  }
  return one;
}
