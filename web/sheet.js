// lays a flat sheet of w by h over four corners in a window, clockwise from its top left one
function solve([w, h], [[ax, ay], [bx, by], [cx, cy], [dx, dy]]) {
  const px = bx - cx, py = by - cy, qx = dx - cx, qy = dy - cy, sx = ax - bx + cx - dx, sy = ay - by + cy - dy, all = px * qy - qx * py;
  const g = (sx * qy - qx * sy) / all, k = (px * sy - sx * py) / all;
  return [(bx - ax + g * bx) / w, (by - ay + g * by) / w, g / w, (dx - ax + k * dx) / h, (dy - ay + k * dy) / h, k / h, ax, ay];
}

// css for this
export function over(size, corners) {
  const [a, b, g, c, d, k, e, f] = solve(size, corners);
  return `matrix3d(${[a, b, 0, g, c, d, 0, k, 0, 0, 1, 0, e, f, 0, 1].map((v) => +v.toFixed(7))})`;
}

// and a way back, from a place in our window to one on our sheet
export function under(size, corners) {
  const [a, b, g, c, d, k, e, f] = solve(size, corners);
  return (x, y) => {
    const far = (b * k - d * g) * x + (c * g - a * k) * y + a * d - b * c;
    return [((d - f * k) * x + (e * k - c) * y + c * f - e * d) / far, ((f * g - b) * x + (a - e * g) * y + b * e - a * f) / far];
  };
}
