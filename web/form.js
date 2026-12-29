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

// large keys along our board's front edge, four in a row or two by two
export const LINKS = {
  wide: { x: 0.38, z: 8.3, w: 2.4, d: 1.7, across: 4 },
  tall: { x: 0.38, z: 8.15, w: 3.6, d: 1.5, across: 2 },
};
// one key on a second board right of ours, which holds a real test of our chip
export const PROOF = { x: 29, wide: { x: 34.6, z: 2.85, w: 4, d: 1.3, across: 1 }, tall: { x: 28.55, z: 7.1, w: 5.9, d: 1.25, across: 1 } };
export const GAP = 0.2, HIGH = 0.36; // between two of these, and how high one stands

// middle of each key
export function places({ x, z, w, d, across }, n) {
  const down = Math.ceil(n / across);
  return Array.from({ length: n }, (_, i) => [x + (i % across - (across - 1) / 2) * (w + GAP), z + (Math.floor(i / across) - (down - 1) / 2) * (d + GAP)]);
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

export function link(nav, view, tall, size, all = LINKS) {
  const { x, z, w, d, across } = all[tall ? "tall" : "wide"], down = Math.ceil(nav.children.length / across);
  const [wide, deep] = [across * (w + GAP) - GAP, down * (d + GAP) - GAP];
  nav.style.grid = `repeat(${down}, ${d * 100}px) / repeat(${across}, ${w * 100}px)`; // each link is as large as its key
  lay(nav, [wide * 100, deep * 100], [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([right, near]) => [x + right * wide / 2, HIGH, z + near * deep / 2]).map(seen(view, size)));
}
