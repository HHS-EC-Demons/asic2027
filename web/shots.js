// where our camera stands and looks, how it moves from one shot to a next one
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a, b, f) => a + (b - a) * f;
export const ease = (x) => { const v = clamp(x); return v * v * v * (v * (v * 6 - 15) + 10); };
// a cut between two shots of our film, quick in its middle and soft at both ends
export const swift = (x) => { const v = clamp(x); return v < 0.5 ? 8 * v ** 4 : 1 - 8 * (1 - v) ** 4; };
export const RAD = Math.PI / 180;

// looks at one place from far away, turned around it and up in degrees, blur is how open a lens is and lid how far our lid is off
export function shot(to, [far, turn, up], fov, blur, lid) {
  const flat = Math.cos(up * RAD) * far;
  return { from: [to[0] + Math.sin(turn * RAD) * flat, to[1] + Math.sin(up * RAD) * far, to[2] + Math.cos(turn * RAD) * flat], to, fov, blur, lid };
}

const WIDE = {
  scroll: [
    shot([-1.7, 0, 2.3], [23.6, -18, 35], 39, 1, 0),
    shot([-4, 0.2, 0.3], [10.7, -34, 27], 30, 1.1, 0),
    shot([-0.12, 0.4, 0.12], [4.3, -23, 36], 30, 0.7, 1),
  ],
  pad: shot([-9.4, 1, 0.3], [10.5, -20, 46], 34, 0.7, 0),
  low: shot([-0.14, 0.42, -0.16], [2.7, -37, 27], 32, 1, 1),
  screen: shot([9.8, 0.2, 0.7], [10.4, -16, 40], 34, 0.8, 1),
  end: shot([0.38, 0, 4.6], [14.2, -9, 39], 39, 0.8, 0),
};
// a tall window looks along our wires, so words run along z there
const TALL = {
  scroll: [
    shot([-3.8, 0, 0.3], [23.5, -95, 42], 50, 0.8, 0),
    shot([-4.3, 0.2, 0.1], [10.5, -98, 46], 50, 2.2, 0),
    shot([-0.05, 0.1, 0], [6.3, -104, 48], 48, 0.8, 1),
  ],
  pad: shot([-9.6, 1, 0], [13.5, -98, 50], 50, 0.7, 0),
  low: shot([-0.3, 0.3, 0], [3.9, -108, 40], 44, 1, 1),
  screen: shot([8.7, 0.2, 0], [15, -98, 50], 50, 0.8, 1),
  end: shot([0.6, 0, 3.4], [23.6, -3, 48], 50, 0.6, 0),
};
export const isTall = (aspect) => aspect < 0.85;
export const shots = (tall) => (tall ? TALL : WIDE);

// on its way from one shot to another a distance shrinks or grows by even shares, so a dive never rushes
export function between(a, b, f) {
  const ways = [a, b].map(({ from, to }) => from.map((v, i) => v - to[i])), [p, q] = ways.map((w) => Math.hypot(...w));
  const far = p * (q / p) ** f, left = Math.abs(q / p - 1) < 1e-3 ? 1 - f : (far - q) / (p - q);
  const way = ways[0].map((v, i) => mix(v / p, ways[1][i] / q, f)), long = Math.hypot(...way);
  const to = b.to.map((v, i) => v + (a.to[i] - v) * left);
  return { from: to.map((v, i) => v + way[i] / long * far), to, fov: mix(a.fov, b.fov, f), blur: mix(a.blur, b.blur, f), lid: mix(a.lid, b.lid, f) };
}

// one guess and its sign, seen from nearer
export function near({ low: { from, to, ...rest } }, { x, y, z }, up = 0.24) {
  const mid = [x, y + up, z];
  return { ...rest, from: mid.map((v, i) => v + (from[i] - to[i]) * 0.72), to: mid };
}

// same shot moved sideways, part of its way toward one place
export function aside({ from, to, ...rest }, { x, z }, part) {
  const move = [(x - to[0]) * part, 0, (z - to[2]) * part];
  return { ...rest, from: from.map((v, i) => v + move[i]), to: to.map((v, i) => v + move[i]) };
}

// how wide a lens opens up and down, a narrow window keeps its sides, so it sees more above and below
export const lens = (fov, aspect) => 2 / RAD * Math.atan(Math.tan(fov * RAD / 2) * Math.max(1, (isTall(aspect) ? 0.46 : 1.6) / aspect));

// where a point of our world is seen in a window, in pixels
export function seen({ from, to, fov }, [w, h]) {
  const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0), unit = (v) => { const l = Math.hypot(...v); return v.map((n) => n / l); };
  const way = unit(to.map((v, i) => v - from[i])), side = unit([-way[2], 0, way[0]]);
  const up = [0, 1, 2].map((i) => side[(i + 1) % 3] * way[(i + 2) % 3] - side[(i + 2) % 3] * way[(i + 1) % 3]);
  const size = h / 2 / Math.tan(fov * RAD / 2);
  return (p) => {
    const d = p.map((v, i) => v - from[i]), near = size / dot(d, way);
    return [w / 2 + dot(d, side) * near, h / 2 - dot(d, up) * near];
  };
}
