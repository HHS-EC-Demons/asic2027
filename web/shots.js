// where our camera stands and looks, how it moves from one shot to a next one
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a, b, f) => a + (b - a) * f;
export const ease = (x) => { const v = clamp(x); return v * v * v * (v * (v * 6 - 15) + 10); };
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
    shot([-0.6, 0.7, 0], [5, -20, 27], 30, 0.7, 1),
    shot([-0.04, 0.55, -0.05], [4.35, -21, 33], 30, 0.7, 1),
  ],
  pad: shot([-9.4, 1, 0.3], [10.5, -20, 46], 34, 0.7, 0),
  both: shot([0, 0.62, -0.1], [3.9, -14, 26], 30, 0.7, 1),
  screen: shot([9.8, 0.2, 0.7], [10.4, -16, 40], 34, 0.8, 1),
  real: shot([28.9, 0, 0.2], [20.6, -10, 46], 34, 0.6, 0),
  end: shot([0.38, 0, 4.6], [14.2, -9, 39], 39, 0.8, 0),
};
// a tall window looks along our wires, so words run along z there
const TALL = {
  scroll: [
    shot([-3.8, 0, 0.3], [23.5, -95, 42], 50, 0.8, 0),
    shot([-4.3, 0.2, 0.1], [10.5, -98, 46], 50, 2.2, 0),
    shot([-1.1, 0.45, -0.05], [4.2, -104, 36], 48, 0.8, 1),
    shot([-0.55, 0.3, 0.04], [5.1, -101, 46], 48, 0.8, 1),
  ],
  pad: shot([-9.6, 1, 0], [13.5, -98, 50], 50, 0.7, 0),
  both: shot([-0.45, 0.42, 0.02], [4.7, -97, 40], 48, 0.8, 1),
  screen: shot([8.7, 0.2, 0], [15, -98, 50], 50, 0.8, 1),
  real: shot([29, 0, 0.3], [20, -4, 54], 50, 0.6, 0),
  end: shot([0.6, 0, 3.4], [23.6, -3, 48], 50, 0.6, 0),
  night: shot([-3.8, 0, 1.3], [26.3, -95, 42], 50, 0.8, 0), // while our page loads a phone shows all of our lamps
};
export const isTall = (aspect) => aspect < 0.85;
export const shots = (tall) => (tall ? TALL : WIDE);

// how far away our camera stands
export const away = ({ from, to }) => Math.hypot(...from.map((v, i) => v - to[i]));

// our page with a board to touch, night is for a tall window here too
export const HOME = { wide: shot([0.5, 0, 1.3], [33.5, -13, 47], 39, 0.6, 0), tall: shot([-1, 0, 0], [30, -95, 46], 50, 0.6, 0), night: shot([-1, 0, 1.4], [31, -95, 46], 50, 0.6, 0) };

// on its way from one shot to another a distance shrinks or grows by even shares, so a dive never rushes
export function between(a, b, f) {
  const ways = [a, b].map(({ from, to }) => from.map((v, i) => v - to[i])), [p, q] = ways.map((w) => Math.hypot(...w));
  const far = p * (q / p) ** f, left = Math.abs(q / p - 1) < 1e-3 ? 1 - f : (far - q) / (p - q);
  const way = ways[0].map((v, i) => mix(v / p, ways[1][i] / q, f)), long = Math.hypot(...way);
  const to = b.to.map((v, i) => v + (a.to[i] - v) * left);
  return { from: to.map((v, i) => v + way[i] / long * far), to, fov: mix(a.fov, b.fov, f), blur: mix(a.blur, b.blur, f), lid: mix(a.lid, b.lid, f) };
}

// a camera further away sees more, so between two boards it draws back and shows both
export const back = (a, more) => ({ ...a, from: a.to.map((v, i) => v + (a.from[i] - v) * (1 + more)) });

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
