// green circuit board, routed by a small lattice walk and painted onto a few textures
import * as THREE from "three";

export const W = 32, D = 20;
export const PIN = 0.28; // distance between legs of our chip
export const CAN = { x: -9.8, z: 0, w: 4.4, d: 3.6 };
export const SCREEN = { x: 10.2, z: 0, w: 6.4, d: 2.9 };
export const LED_Z = 6;
export const ledX = (i) => (i - 7.5) * 0.62;

export function random(seed) {
  return () => {
    seed = seed + 0x6d2b79f5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

// ---- parts, each with a centre and a size seen from above ----
export const ICS = [
  { x: -5.4, z: -6.2, w: 3.1, d: 1.6, pins: 10 }, { x: 5.9, z: -5.9, w: 2.5, d: 2.5, pins: 8, square: true },
  { x: 11.9, z: 6, w: 3.1, d: 1.6, pins: 10 }, { x: -8.6, z: 6.1, w: 2.5, d: 2.5, pins: 8, square: true },
  { x: 0.4, z: -6.6, w: 2, d: 1.4, pins: 5 }, { x: 13.4, z: -6.4, w: 1.6, d: 1.4, pins: 4 },
];
export const TALL = [
  { x: -13.3, z: -7.2, r: 0.95 }, { x: -11, z: -7.3, r: 0.95 }, { x: -13.4, z: 6.4, r: 0.75 }, { x: 9.6, z: -7, r: 0.8 },
];
export const COILS = [{ x: -13.1, z: -4.2, w: 1.9 }, { x: 7.8, z: 6.6, w: 1.5 }];
export const CRYSTAL = { x: -4.3, z: 4.5, w: 0.9, d: 2 };
export const HOLES = [[-14.9, -8.9], [14.9, -8.9], [-14.9, 8.9], [14.9, 8.9]];
export const HEADER = { x: 0, z: -9.1, n: 24, pitch: 0.5 };
export const SMALL = []; // tiny parts, lie along x unless turned

const bank = (x, z, nx, nz, dx, dz, turned, dark) => {
  for (let i = 0; i < nx; i++) for (let k = 0; k < nz; k++) SMALL.push({ x: x + i * dx, z: z + k * dz, turned, dark });
};
bank(-7.6, -7.7, 5, 1, 1.05, 1, false, false);
bank(-7.3, -4.7, 6, 1, 0.62, 1, true, false);
bank(3.5, -7.9, 6, 1, 0.62, 1, true, true);
bank(3.7, -4.1, 7, 1, 0.62, 1, true, false);
bank(9, 4.4, 9, 1, 0.62, 1, true, true);
bank(10, 7.8, 7, 1, 0.62, 1, true, false);
bank(-11.4, 4.4, 8, 1, 0.62, 1, true, false);
bank(-11.2, 7.9, 7, 1, 0.85, 1, false, true);
bank(-3.4, -3.75, 2, 1, 1.05, 1, false, false);
bank(2.3, -3.75, 1, 1, 1.05, 1, false, false);
bank(-3.6, 3.1, 1, 1, 1, 1, true, false);
bank(3.6, 3.1, 1, 1, 1, 1, true, false);
bank(11.9, -4.2, 5, 1, 0.62, 1, true, true);
bank(-13.9, 0.6, 1, 4, 1, 0.55, false, true);
bank(-13.9, -2.2, 1, 4, 1, 0.55, false, false);
bank(5.6, 4.3, 3, 2, 1, 0.6, false, true);
bank(-1.6, -4.6, 6, 1, 0.62, 1, true, true);
bank(14.6, 1.8, 1, 4, 1, 0.6, false, false);

// ---- wires with a job, from our four device pins to four chip legs and on to a screen ----
const four = [-1.5, -0.5, 0.5, 1.5];
export const INPUTS = four.map((k) => {
  const a = k * 0.62, b = k * PIN, bend = Math.abs(a - b);
  return [[CAN.x + CAN.w / 2 + 0.1, a], [-5.2 - bend, a], [-5.2, b], [-3.25, b]];
});
export const OUTPUTS = four.map((k) => {
  const a = k * PIN, b = k * 0.5, bend = Math.abs(a - b);
  return [[3.25, a], [5, a], [5 + bend, b], [SCREEN.x - SCREEN.w / 2 - 0.1, b]];
});
export const LAMPS = Array.from({ length: 16 }, (_, i) => {
  const a = (i - 7.5) * PIN, b = ledX(i);
  return [[a, 3.25], [a, 3.35], [b, 3.35 + Math.abs(a - b)], [b, LED_Z - 0.22]];
});

