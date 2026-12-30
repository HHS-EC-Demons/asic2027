// lays our real form and our real links over things in our scene, so a visitor draws on a pad and presses keys there
import { over, under } from "./sheet.js";
import { seen } from "./shots.js";

export const CAN = { x: -10.3, z: 0, w: 5.8, d: 5.8, low: 0.45, high: 1.95 }; // our sender, low in front and high behind
export const DOT = 5 / 128; // one dot of its pad in units
const SIDE = 5.4, SHEET = 540; // a flat sheet over its top in units and in pixels, style.css puts parts of our form there
const RISE = 0.05; // our pad lies on this top and keys stand a bit higher

export const SCREEN = { x: 10.2, z: 0, w: 6.4, d: 2.9, low: 0.35, high: 1.15 }; // our second screen
export const TURNED = { ...SCREEN, x: 8.45, w: 2.9, d: 6.4 }; // same screen, turned for a tall window
export const GLASS = [6, 2.25]; // its glass in units, style.css has 100 pixels for each unit there

// large keys along our board's front edge, each row says how wide its keys are, and our first one leads to our chip and is our largest
export const LINKS = {
  wide: { x: 0.38, z: 8.3, d: 1.7, rows: [[3.4, 2.1, 2.1, 2.1]] },
  tall: { x: 0.38, z: 8.15, d: 1.5, rows: [[7.4], [2.34, 2.34, 2.32]] },
};
// one key on a second board right of ours, which holds a real test of our chip
export const PROOF = { x: 29, wide: { x: 34.6, z: 2.85, d: 1.3, rows: [[4]] }, tall: { x: 28.55, z: 7.1, d: 1.25, rows: [[5.9]] } };
export const GAP = 0.2, HIGH = 0.36; // between two of these, and how high one stands
export const CHIP = 6.9; // our chip from leg to leg, in our board's middle

const long = (row) => row.reduce((sum, w) => sum + w + GAP, -GAP);

// middle of each key and how wide it is
export function places({ x, z, d, rows }) {
  return rows.flatMap((row, k) => row.map((w, i) => [x - long(row) / 2 + long([...row.slice(0, i), w]) - w / 2, z + (k - (rows.length - 1) / 2) * (d + GAP), w]));
}

// corners of a sheet of w by h over a thing which leans towards us, clockwise from its top left one
function top({ x, z, d, low, high }, [w, h], rise, tall) {
  const a = Math.atan((high - low) / d);
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([right, near]) => {
    const u = right * w / 2, v = near * h / 2;
    const up = (low + high) / 2 + rise * Math.cos(a) - v * Math.sin(a), out = rise * Math.sin(a) + v * Math.cos(a);
    return tall ? [x - out, up, z + u] : [x + u, up, z + out];
  });
}

// corners of a strip on bare board where our greeting stands, from a to b along our front and from far to near across
export function front(view, tall, size, [a, b, far, near]) {
  return [[a, far], [b, far], [b, near], [a, near]].map(([right, out]) => (tall ? [-out, 0, right] : [right, 0, out])).map(seen(view, size));
}

function lay(part, size, spots) {
  const place = over(size, spots);
  if (place === part.place) return;
  part.style.transform = part.place = place;
  part.at = under(size, spots); // from a point of our window to one on this sheet
}

export function pin(form, view, tall, size) {
  lay(form, [SHEET, SHEET], top(CAN, [SIDE, SIDE], RISE, tall).map(seen(view, size)));
}

// without 3D our answer is text on a picture of our second screen
export function print(text, view, tall, size) {
  lay(text, GLASS.map((v) => v * 100), top({ ...SCREEN, x: (tall ? TURNED : SCREEN).x }, GLASS, 0, tall).map(seen(view, size)));
}

export function cover(lid, view, tall, size) {
  lay(lid, [CHIP * 100, CHIP * 100], top({ x: 0, z: 0, d: CHIP, low: 0.2, high: 0.2 }, [CHIP, CHIP], 0, tall).map(seen(view, size)));
}

export function link(nav, view, tall, size, all = LINKS) {
  const how = all[tall ? "tall" : "wide"], { x, z, d, rows } = how, [wide, deep] = [long(rows[0]), rows.length * (d + GAP) - GAP];
  if (nav.how !== how) {
    nav.how = how;
    nav.style.width = `${wide * 100}px`;
    places(how).forEach(([, , w], i) => Object.assign(nav.children[i].style, { width: `${w * 100}px`, height: `${d * 100}px` })); // each link is as large as its key
  }
  lay(nav, [wide * 100, deep * 100], [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([right, near]) => [x + right * wide / 2, HIGH, z + near * deep / 2]).map(seen(view, size)));
}
