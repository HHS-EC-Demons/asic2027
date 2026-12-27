// lays our real form over our 3D sender, so a visitor types and clicks on a thing in our scene
import { over } from "./sheet.js";
import { seen } from "./shots.js";

export const CAN = { x: -9.8, z: 0, w: 4.6, d: 4.6, low: 0.45, high: 1.65 }; // our sender, low in front and high behind
const SIDE = 4.2, SHEET = 420; // a flat sheet over its top in units and in pixels, style.css puts parts of our form there
const RISE = 0.1; // keys stand this high

// corners of this sheet, clockwise from its top left one
function corners(tall) {
  const { x, z, d, low, high } = CAN, a = Math.atan((high - low) / d);
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([right, near]) => {
    const u = right * SIDE / 2, v = near * SIDE / 2;
    const up = (low + high) / 2 + RISE * Math.cos(a) - v * Math.sin(a), out = RISE * Math.sin(a) + v * Math.cos(a);
    return tall ? [x - out, up, z + u] : [x + u, up, z + out];
  });
}

// corners of a strip on bare board where our greeting stands, from a to b along our front and from far to near across
export function front(view, tall, size, [a, b, far, near]) {
  return [[a, far], [b, far], [b, near], [a, near]].map(([right, out]) => (tall ? [-out, 0, right] : [right, 0, out])).map(seen(view, size));
}

export function pin(form, view, tall, size) {
  const place = over([SHEET, SHEET], corners(tall).map(seen(view, size)));
  if (place !== form.place) form.style.transform = form.place = place;
}
