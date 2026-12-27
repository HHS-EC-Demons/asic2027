// lays our real form over our 3D sender, so a visitor types and clicks on a thing in our scene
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

// css that lays a flat sheet of w by h over four corners, clockwise from its top left one
function over([w, h], [[ax, ay], [bx, by], [cx, cy], [dx, dy]]) {
  const px = bx - cx, py = by - cy, qx = dx - cx, qy = dy - cy, sx = ax - bx + cx - dx, sy = ay - by + cy - dy, all = px * qy - qx * py;
  const g = (sx * qy - qx * sy) / all, k = (px * sy - sx * py) / all;
  const m = [(bx - ax + g * bx) / w, (by - ay + g * by) / w, 0, g / w, (dx - ax + k * dx) / h, (dy - ay + k * dy) / h, 0, k / h, 0, 0, 1, 0, ax, ay, 0, 1];
  return `matrix3d(${m.map((v) => +v.toFixed(7))})`;
}

export function pin(form, view, tall, size) {
  const place = over([SHEET, SHEET], corners(tall).map(seen(view, size)));
  if (place !== form.place) form.style.transform = form.place = place;
}
