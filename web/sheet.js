// css that lays a flat sheet of w by h over four corners in a window, clockwise from its top left one
export function over([w, h], [[ax, ay], [bx, by], [cx, cy], [dx, dy]]) {
  const px = bx - cx, py = by - cy, qx = dx - cx, qy = dy - cy, sx = ax - bx + cx - dx, sy = ay - by + cy - dy, all = px * qy - qx * py;
  const g = (sx * qy - qx * sy) / all, k = (px * sy - sx * py) / all;
  const m = [(bx - ax + g * bx) / w, (by - ay + g * by) / w, 0, g / w, (dx - ax + k * dx) / h, (dy - ay + k * dy) / h, 0, k / h, 0, 0, 1, 0, ax, ay, 0, 1];
  return `matrix3d(${m.map((v) => +v.toFixed(7))})`;
}
