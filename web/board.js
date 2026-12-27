// green circuit board, routed by a small lattice walk and painted onto a few textures
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { CAN } from "./form.js";
import { pen } from "./pen.js";
import { picture } from "./picture.js";

export const W = 32, D = 20;
export const PIN = 0.28; // distance between legs of our chip
export const SCREEN = { x: 10.2, z: 0, w: 6.4, d: 2.9 };
export const TURNED = { x: 8.45, z: 0, w: 2.9, d: 6.4 }; // same screen, turned for a tall window
export const LED_Z = 6;
const mid = (SLOTS - 1) / 2;
export const ledX = (i) => (i - mid) * 0.62;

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
export const LAMPS = Array.from({ length: SLOTS }, (_, i) => {
  const a = (i - mid) * PIN, b = ledX(i);
  return [[a, 3.25], [a, 3.35], [b, 3.35 + Math.abs(a - b)], [b, LED_Z - 0.22]];
});

// ---- router ----
const DIRS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]].map(([x, z]) => {
  const n = Math.hypot(x, z);
  return [x / n, z / n];
});
const CELL = 0.1, NX = W / CELL, NZ = D / CELL;
const used = new Uint8Array(NX * NZ);
const cell = (x, z) => {
  const i = Math.floor((x + W / 2) / CELL), k = Math.floor((z + D / 2) / CELL);
  return i < 0 || k < 0 || i >= NX || k >= NZ ? -1 : k * NX + i;
};

function block(x, z, w, d) {
  for (let a = x - w / 2; a <= x + w / 2; a += CELL) {
    for (let b = z - d / 2; b <= z + d / 2; b += CELL) {
      const c = cell(a, b);
      if (c >= 0) used[c] = 1;
    }
  }
}

function each(points, tell) {
  for (let i = 1; i < points.length; i++) {
    const [[ax, az], [bx, bz]] = [points[i - 1], points[i]];
    const n = Math.max(1, Math.ceil(Math.hypot(bx - ax, bz - az) / 0.08));
    for (let k = 0; k <= n; k++) if (tell(ax + (bx - ax) * k / n, az + (bz - az) * k / n) === false) return false;
  }
  return true;
}

const free = (points) => each(points, (x, z) => used[cell(x, z)] === 0); // none outside our board
const take = (points) => each(points, (x, z) => block(x, z, 0.2, 0.2));

// same path moved sideways, corners stay at 45 degrees
function beside(points, by) {
  return points.map(([x, z], i) => {
    const [px, pz] = points[Math.max(0, i - 1)], [nx, nz] = points[Math.min(points.length - 1, i + 1)];
    const la = Math.hypot(x - px, z - pz) || 1, lb = Math.hypot(nx - x, nz - z) || 1;
    let a = [(x - px) / la, (z - pz) / la], b = [(nx - x) / lb, (nz - z) / lb];
    if (i === 0) a = b;
    if (i === points.length - 1) b = a;
    const mx = -(a[1] + b[1]), mz = a[0] + b[0], m = Math.hypot(mx, mz);
    const reach = by / (m / 2);
    return [x + mx / m * reach, z + mz / m * reach];
  });
}

function route() {
  const rand = random(20270118);
  const tracks = [], vias = [];
  block(0, 0, 6.8, 6.8);
  block(CAN.x, CAN.z, CAN.w + 0.6, CAN.d + 0.6);
  for (const p of [SCREEN, TURNED]) block(p.x, p.z, p.w + 0.6, p.d + 0.6);
  for (const p of ICS) block(p.x, p.z, p.w + (p.square ? 1.1 : 0.3), p.d + 1.1);
  for (const p of TALL) block(p.x, p.z, p.r * 2 + 0.3, p.r * 2 + 0.3);
  for (const p of COILS) block(p.x, p.z, p.w + 0.4, p.w + 0.4);
  for (const p of SMALL) block(p.x, p.z, p.turned ? 0.5 : 0.9, p.turned ? 0.9 : 0.5);
  for (const [x, z] of HOLES) block(x, z, 1.6, 1.6);
  block(CRYSTAL.x, CRYSTAL.z, CRYSTAL.w + 0.3, CRYSTAL.d + 0.4);
  block(HEADER.x, HEADER.z, HEADER.n * HEADER.pitch + 0.5, 1.5);
  block(0, LED_Z, 10.4, 0.9);
  for (const wire of [...INPUTS, ...OUTPUTS, ...LAMPS]) take(wire);
  const TRIES = 9000;
  for (let tries = 0; tries < TRIES; tries++) {
    const left = 1 - tries / TRIES; // long wide groups first, short ones fill gaps
    const n = 1 + Math.floor(rand() ** 1.3 * (1 + 6 * left)), pitch = 0.21;
    let dir = Math.floor(rand() * 8), x = (rand() - 0.5) * (W - 1), z = (rand() - 0.5) * (D - 1);
    const base = dir, points = [[x, z]];
    for (let legs = 1 + Math.floor(rand() * 4); legs > 0; legs--) {
      const long = 0.5 + n * 0.12 + rand() * (legs % 2 ? 0.8 + 3.2 * left : 0.5 + left);
      x += DIRS[dir][0] * long;
      z += DIRS[dir][1] * long;
      points.push([x, z]);
      const turn = rand() < 0.5 ? 1 : 7, next = (dir + turn) % 8;
      dir = [0, 1, 7].includes((next - base + 8) % 8) ? next : (dir + 8 - turn) % 8;
    }
    const lines = [];
    while (lines.length < n) { // most groups fail at their first line
      const line = beside(points, (lines.length - (n - 1) / 2) * pitch);
      if (!free(line)) break;
      lines.push(line);
    }
    if (lines.length < n) continue;
    lines.forEach(take);
    for (const line of lines) {
      tracks.push(line);
      for (const end of [line[0], line.at(-1)]) {
        vias.push(end);
        block(end[0], end[1], 0.3, 0.3);
      }
    }
  }
  for (let x = -W / 2 + 0.5; x < W / 2; x += 0.62) {
    for (let z = -D / 2 + 0.5; z < D / 2; z += 0.62) {
      if (used[cell(x, z)] || rand() < 0.35) continue;
      vias.push([x, z]);
    }
  }
  return { tracks, vias };
}

// ---- paint ----
const COPPER = "#196a40", GAP = "#0a3c25", TRACK = "#227f4c", GOLD = "#e9bd62", SILK = "#eef4ec";
// second picture, red holds height, green holds roughness and blue holds metal
const flat = (h, rough, metal) => `rgb(${h},${rough},${metal})`;

function line(c, points, width) {
  c.lineWidth = width;
  c.beginPath();
  points.forEach(([x, z], i) => (i ? c.lineTo(x, z) : c.moveTo(x, z)));
  c.stroke();
}

function pads(tall) {
  const all = []; // x, z, width, depth
  for (const s of [-1, 1]) {
    for (let i = -7.5; i <= 7.5; i++) all.push([s * 3.2, i * PIN, 0.62, 0.17], [i * PIN, s * 3.2, 0.17, 0.62]);
    for (let i = 0; i < SLOTS; i++) all.push([ledX(i), LED_Z + s * 0.2, 0.3, 0.2]);
    for (const p of ICS) {
      const pitch = (p.w - 0.3) / p.pins;
      for (let i = 0; i < p.pins; i++) {
        const at = (i - (p.pins - 1) / 2) * pitch;
        all.push([p.x + at, p.z + s * (p.d / 2 + 0.24), 0.15, 0.5]);
        if (p.square) all.push([p.x + s * (p.w / 2 + 0.24), p.z + at, 0.5, 0.15]);
      }
    }
    for (const p of SMALL) all.push(p.turned ? [p.x, p.z + s * 0.27, 0.36, 0.28] : [p.x + s * 0.27, p.z, 0.28, 0.36]);
    for (const p of COILS) all.push([p.x + s * p.w * 0.46, p.z, 0.5, p.w * 0.7]);
    for (const p of TALL) all.push([p.x, p.z + s * p.r * 0.75, 0.4, 0.9]);
    all.push([CRYSTAL.x, CRYSTAL.z + s * 0.75, 0.7, 0.6]);
    for (let i = -4; i <= 4; i++) {
      all.push([CAN.x + i * 0.48, CAN.z + s * (CAN.d / 2 + 0.05), 0.3, 0.3]);
      if (!tall) all.push([SCREEN.x + i * 0.65, SCREEN.z + s * (SCREEN.d / 2 + 0.05), 0.3, 0.3]);
      else if (s > 0) all.push([TURNED.x + TURNED.w / 2 + 0.05, TURNED.z + i * 0.65, 0.3, 0.3]);
    }
  }
  return all;
}

function outlines(c, screen) {
  const box = (x, z, w, d) => c.strokeRect(x - w / 2, z - d / 2, w, d);
  const corner = (x, z, w, d, n) => {
    for (const a of [-1, 1]) for (const b of [-1, 1]) {
      line(c, [[x + a * (w / 2 - n), z + b * d / 2], [x + a * w / 2, z + b * d / 2], [x + a * w / 2, z + b * (d / 2 - n)]], 0.05);
    }
  };
  corner(0, 0, 5.5, 5.5, 0.5);
  corner(CAN.x, CAN.z, CAN.w + 0.5, CAN.d + 0.6, 0.6);
  corner(screen.x, screen.z, screen.w + 0.5, screen.d + 0.6, 0.6);
  c.lineWidth = 0.05;
  for (const p of ICS) {
    if (!p.square) box(p.x, p.z, p.w + 0.12, p.d - 0.16);
    c.beginPath();
    c.arc(p.x - p.w / 2 - 0.35, p.z + p.d / 2 + 0.35, 0.08, 0, 7);
    c.fill();
  }
  for (const p of COILS) box(p.x, p.z, p.w + 0.36, p.w + 0.24);
  for (const p of TALL) {
    c.beginPath();
    c.arc(p.x, p.z, p.r + 0.14, 0, 7);
    c.stroke();
  }
  box(HEADER.x, HEADER.z, HEADER.n * HEADER.pitch + 0.2, 1.2);
  box(CRYSTAL.x, CRYSTAL.z, CRYSTAL.w + 0.2, CRYSTAL.d + 0.2);
  c.beginPath();
  c.arc(-3.05, 3.05, 0.1, 0, 7);
  c.fill();
}

// soft dark patches under parts, on a small picture of one region
function shadows(screen, [left, top, wide, deep]) {
  const scale = 40, canvas = document.createElement("canvas");
  canvas.width = Math.round(wide * scale);
  canvas.height = Math.round(deep * scale);
  const c = pen(canvas);
  c.fillStyle = "#fff";
  c.fillRect(0, 0, canvas.width, canvas.height);
  c.setTransform(scale, 0, 0, scale, -left * scale, -top * scale);
  c.fillStyle = "#04170c";
  c.shadowColor = "#03130a";
  const soft = (x, z, w, d, blur) => {
    c.shadowBlur = blur * scale;
    c.fillRect(x - w / 2, z - d / 2, w, d);
  };
  soft(0, 0, 5, 5, 0.9);
  soft(CAN.x, CAN.z, CAN.w - 0.1, CAN.d - 0.1, 0.9);
  soft(screen.x, screen.z, screen.w - 0.1, screen.d - 0.1, 0.9);
  for (const p of ICS) soft(p.x, p.z, p.w - 0.1, p.d - 0.1, 0.5);
  for (const p of COILS) soft(p.x, p.z, p.w - 0.1, p.w - 0.1, 0.5);
  for (const p of TALL) soft(p.x, p.z, p.r * 1.7, p.r * 1.7, 0.6);
  for (const p of SMALL) soft(p.x, p.z, p.turned ? 0.3 : 0.7, p.turned ? 0.7 : 0.3, 0.2);
  soft(CRYSTAL.x, CRYSTAL.z, CRYSTAL.w, CRYSTAL.d, 0.3);
  soft(HEADER.x, HEADER.z, HEADER.n * HEADER.pitch, 0.9, 0.4);
  return canvas;
}

// one region of our board, either its colours or its body
function paint(c, net, region, scale, colors) {
  const [x, z, w, d] = region;
  c.setTransform(scale, 0, 0, scale, -x * scale, -z * scale);
  c.lineJoin = c.lineCap = "round";
  const ink = (color, body) => (c.strokeStyle = c.fillStyle = colors ? color : body);
  const circle = ([px, pz], r) => {
    c.beginPath();
    c.arc(px, pz, r, 0, 7);
    c.fill();
  };
  const wires = [...INPUTS, ...OUTPUTS];
  ink(COPPER, flat(150, 92, 0));
  c.fillRect(x, z, w, d);
  ink(GAP, flat(96, 100, 0));
  for (const t of [...net.tracks, ...LAMPS]) line(c, t, 0.17);
  for (const t of wires) line(c, t, 0.3);
  for (const v of net.vias) circle(v, 0.135);
  ink(TRACK, flat(158, 86, 0));
  for (const t of [...net.tracks, ...LAMPS]) line(c, t, 0.085);
  for (const v of net.vias) circle(v, 0.1);
  ink(GAP, flat(80, 110, 0));
  for (const [px, pz, pw, pd] of net.pads) c.fillRect(px - pw / 2 - 0.05, pz - pd / 2 - 0.05, pw + 0.1, pd + 0.1);
  for (const h of HOLES) circle(h, 0.82);
  ink(GOLD, flat(140, 62, 255));
  for (const [px, pz, pw, pd] of net.pads) c.fillRect(px - pw / 2, pz - pd / 2, pw, pd);
  for (const t of wires) line(c, t, 0.13);
  for (const v of net.vias) circle(v, 0.078);
  for (const h of HOLES) circle(h, 0.75);
  ink("#04100a", flat(0, 230, 0));
  for (const v of net.vias) circle(v, 0.04);
  for (const h of HOLES) circle(h, 0.46);
  ink(SILK, flat(172, 190, 0));
  outlines(c, net.screen);
  if (!colors) return;
  c.globalCompositeOperation = "multiply";
  c.drawImage(shadows(net.screen, region), x, z, w, d);
}

// what touches one region
function cut(net, [x, z, w, d]) {
  const near = (px, pz, a = 0.14, b = a) => px + a > x && px - a < x + w && pz + b > z && pz - b < z + d;
  return {
    ...net, vias: net.vias.filter(([px, pz]) => near(px, pz)), pads: net.pads.filter(([px, pz, pw, pd]) => near(px, pz, pw / 2 + 0.05, pd / 2 + 0.05)),
    tracks: net.tracks.filter((track) => track.some(([px, pz], i) => {
      const [qx, qz] = track[i - 1] ?? [px, pz];
      return near((px + qx) / 2, (pz + qz) / 2, Math.abs(px - qx) / 2 + 0.1, Math.abs(pz - qz) / 2 + 0.1);
    })),
  };
}

function material(all, region, scale) {
  const net = cut(all, region);
  const [map, body] = [true, false].map((colors) =>
    picture(Math.round(region[2] * scale), Math.round(region[3] * scale), (c) => paint(c, net, region, scale, colors), colors));
  return new THREE.MeshStandardMaterial({
    map, roughnessMap: body, metalnessMap: body, bumpMap: body, bumpScale: 2.2, roughness: 1, metalness: 1,
  });
}

function outline(r) {
  const s = new THREE.Shape(), a = W / 2, b = D / 2;
  s.moveTo(-a + r, -b).lineTo(a - r, -b).absarc(a - r, -b + r, r, -Math.PI / 2, 0);
  s.lineTo(a, b - r).absarc(a - r, b - r, r, 0, Math.PI / 2);
  s.lineTo(-a + r, b).absarc(-a + r, b - r, r, Math.PI / 2, Math.PI);
  s.lineTo(-a, -b + r).absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5);
  for (const [x, z] of HOLES) s.holes.push(new THREE.Path().absarc(x, -z, 0.45, 0, Math.PI * 2, true));
  return s;
}

// detail is how many texture dots cover one unit near our chip, one piece at a time
export function* board(detail, tall) {
  const net = { ...route(), pads: pads(tall), screen: tall ? TURNED : SCREEN };
  const shape = outline(0.9);
  const top = new THREE.ShapeGeometry(shape, 12);
  const at = top.attributes.position, uv = top.attributes.uv;
  for (let i = 0; i < at.count; i++) uv.setXY(i, at.getX(i) / W + 0.5, at.getY(i) / D + 0.5);
  const face = new THREE.Mesh(top, material(net, [-W / 2, -D / 2, W, D], detail * 0.4));
  face.rotation.x = -Math.PI / 2;
  const body = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: 0.5, bevelEnabled: false, curveSegments: 12 }),
    new THREE.MeshStandardMaterial({ color: "#b9a45c", roughness: 0.7 }));
  body.rotation.x = -Math.PI / 2;
  body.position.y = -0.51;
  body.receiveShadow = face.receiveShadow = true;
  [face.renderOrder, body.renderOrder] = [4, 5]; // under everything else, so dots that others hide cost nothing
  yield body;
  yield face;
  // sharper pictures lie where a camera comes close
  for (const [x, z, w, d] of [[-12.4, -4, 8.2, 8], [-4.2, -4.2, 8.4, 8.4], [4.2, -4, 9.4, 8]]) {
    const near = new THREE.Mesh(new THREE.PlaneGeometry(w, d), material(net, [x, z, w, d], detail));
    near.rotation.x = -Math.PI / 2;
    near.position.set(x + w / 2, 0.002, z + d / 2);
    near.receiveShadow = true;
    near.renderOrder = 3;
    yield near;
  }
}
