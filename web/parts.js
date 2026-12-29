// everything soldered onto our board except its main chip
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { SLOTS } from "./asm.js";
import { COILS, CRYSTAL, HEADER, HOLES, ICS, LED_Z, SMALL, TALL, ledX, random } from "./board.js";
import { Copies } from "./copies.js";
import { picture } from "./picture.js";

const metal = (color, roughness) => new THREE.MeshStandardMaterial({ color, roughness, metalness: 1 });
export const TIN = metal("#c4c9cc", 0.36);
export const GOLD = metal("#f0bd58", 0.24);
export const EPOXY = new THREE.MeshStandardMaterial({ color: "#101312", roughness: 0.5 });
const CERAMIC = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.45 });

// a box with soft edges, one step around a corner looks round enough as light bends over it
export const soft = (w, h, d, r, steps = 1) => new RoundedBoxGeometry(w, h, d, steps, r);

// leg of a chip, bent from its body down to a pad
export function leg(width, height, reach) {
  const t = 0.05, s = new THREE.Shape();
  s.moveTo(-0.1, height + t).lineTo(reach * 0.3, height + t).lineTo(reach * 0.36, height + t * 0.7).lineTo(reach * 0.62, t + 0.02);
  s.lineTo(reach * 0.7, t).lineTo(reach, t).lineTo(reach, 0).lineTo(reach * 0.62, 0).lineTo(reach * 0.55, 0.02);
  s.lineTo(reach * 0.3, height).lineTo(-0.1, height);
  const shape = new THREE.ExtrudeGeometry(s, { depth: width, bevelEnabled: false });
  shape.translate(0, 0, -width / 2);
  return shape;
}

// case with a top that leans towards a visitor, and how far it leans
export const lean = (d, low, high) => Math.atan((high - low) / d);
export function wedge(w, d, low, high) {
  const r = 0.07, s = new THREE.Shape();
  s.moveTo(-d / 2, 0).lineTo(d / 2, 0).lineTo(d / 2, low).lineTo(-d / 2, high).closePath();
  const shape = new THREE.ExtrudeGeometry(s, { depth: w - 2 * r, bevelSize: r, bevelThickness: r, bevelOffset: -r, bevelSegments: 4 });
  return shape.translate(0, 0, r - w / 2).rotateY(-Math.PI / 2);
}

// each builder tells what its parts are, box holds a middle and a size seen from above and a height, pieces are meshes or one of many copies
function chips(group, all) {
  const legs = [], made = [];
  for (const p of ICS) {
    const h = p.square ? 0.36 : 0.5, first = legs.length;
    const body = new THREE.Mesh(soft(p.w, h, p.d, 0.06), EPOXY);
    body.position.set(p.x, h / 2 + 0.06, p.z);
    group.add(body);
    const pitch = (p.w - 0.3) / p.pins;
    for (let i = 0; i < p.pins; i++) {
      const at = (i - (p.pins - 1) / 2) * pitch;
      legs.push([p.x + at, 0.01, p.z + p.d / 2, -Math.PI / 2], [p.x + at, 0.01, p.z - p.d / 2, Math.PI / 2]);
      if (p.square) legs.push([p.x + p.w / 2, 0.01, p.z + at, 0], [p.x - p.w / 2, 0.01, p.z + at, Math.PI]);
    }
    made.push([p, h, body, first, legs.length]);
  }
  const feet = new Copies(leg(0.11, 0.2, 0.46), TIN, legs);
  group.add(feet);
  for (const [{ kind, x, z, w, d, square }, h, body, from, to] of made) {
    all.push({ kind, box: [x, z, w + (square ? 0.92 : 0), d + 0.92, h + 0.06], pieces: [body, ...Array.from({ length: to - from }, (_, i) => [feet, from + i])] });
  }
}

function small(group, all) {
  const rand = random(7), bodies = [], ends = [];
  for (const p of SMALL) {
    const h = p.dark ? 0.16 : 0.3, turn = p.turned ? Math.PI / 2 : 0;
    bodies.push([p.x, h / 2 + 0.02, p.z, turn, 1, h, 1]);
    for (const s of [-1, 1]) ends.push([p.x + (p.turned ? 0 : s * 0.3), h / 2 + 0.02, p.z + (p.turned ? s * 0.3 : 0), turn, 1, h * 1.04, 1]);
  }
  const body = new Copies(soft(0.52, 1, 0.33, 0.03), CERAMIC, bodies);
  const tint = new THREE.Color();
  SMALL.forEach((p, i) => body.setColorAt(i, p.dark ? tint.set("#101314") : tint.set("#b08f63").offsetHSL(0, 0, rand() * 0.06 - 0.03)));
  const end = new Copies(soft(0.15, 1, 0.35, 0.03), TIN, ends);
  group.add(body, end);
  SMALL.forEach(({ x, z, turned, dark }, i) => all.push({
    kind: dark ? "resistor" : "capacitor", box: [x, z, turned ? 0.35 : 0.75, turned ? 0.75 : 0.35, dark ? 0.18 : 0.32], pieces: [[body, i], [end, 2 * i], [end, 2 * i + 1]],
  }));
}

function tall(group, all) {
  const mark = picture(256, 256, (c) => {
    c.fillStyle = "#d9dcdd";
    c.fillRect(0, 0, 256, 256);
    c.fillStyle = "#15191a";
    c.fillRect(0, 0, 70, 256);
  });
  for (const { x, z, r } of TALL) {
    const h = r * 1.9;
    const base = new THREE.Mesh(soft(r * 2.08, 0.24, r * 2.08, 0.05), EPOXY);
    base.position.set(x, 0.13, z);
    const points = [[0, h], [r * 0.86, h], [r * 0.95, h - 0.03], [r * 0.95, h - 0.24], [r * 0.9, h - 0.3], [r * 0.95, h - 0.36], [r * 0.95, 0.24]];
    const can = new THREE.Mesh(new THREE.LatheGeometry(points.reverse().map(([a, b]) => new THREE.Vector2(a, b)), 48), TIN);
    const top = new THREE.Mesh(new THREE.CircleGeometry(r * 0.86, 40), new THREE.MeshStandardMaterial({ map: mark, metalness: 0.7, roughness: 0.35 }));
    top.rotation.x = -Math.PI / 2;
    can.position.set(x, 0, z);
    top.position.set(x, h + 0.003, z);
    group.add(base, can, top);
    all.push({ kind: "can", box: [x, z, r * 2.08, r * 2.08, h], pieces: [base, can, top] });
  }
}

function rest(group, all) {
  const add = (shape, material, x, y, z) => {
    const mesh = new THREE.Mesh(shape, material);
    mesh.position.set(x, y, z);
    group.add(mesh);
    return mesh;
  };
  const ferrite = new THREE.MeshStandardMaterial({ color: "#2c2f31", roughness: 0.8 });
  for (const { x, z, w } of COILS) {
    const pieces = [add(soft(w, 0.8, w, 0.16, 3), ferrite, x, 0.42, z), add(new THREE.CylinderGeometry(w * 0.3, w * 0.3, 0.02, 40), EPOXY, x, 0.825, z)];
    all.push({ kind: "coil", box: [x, z, w, w, 0.84], pieces });
  }
  all.push({ kind: "crystal", box: [CRYSTAL.x, CRYSTAL.z, CRYSTAL.w, CRYSTAL.d, 0.53], pieces: [add(soft(CRYSTAL.w, 0.5, CRYSTAL.d, 0.24, 5), TIN, CRYSTAL.x, 0.28, CRYSTAL.z)] });
  for (const [x, z] of HOLES) {
    const ring = add(new THREE.TorusGeometry(0.49, 0.06, 8, 40), GOLD, x, -0.02, z);
    ring.rotation.x = Math.PI / 2;
    all.push({ kind: "hole", box: [x, z, 1.5, 1.5, 0], pieces: [] });
  }
  const { n, pitch } = HEADER, pins = [], blocks = [];
  for (let i = 0; i < n; i++) {
    blocks.push([HEADER.x + (i - (n - 1) / 2) * pitch, 0.24, HEADER.z]);
    for (const s of [-1, 1]) pins.push([HEADER.x + (i - (n - 1) / 2) * pitch, 0.7, HEADER.z + s * 0.25]);
  }
  const [block, pin] = [new Copies(soft(0.49, 0.46, 0.98, 0.05), EPOXY, blocks), new Copies(soft(0.12, 1.3, 0.12, 0.03), GOLD, pins)];
  group.add(block, pin);
  blocks.forEach(([x, , z], i) => all.push({ kind: "pins", box: [x, z, pitch, 1, 1.35], pieces: [[block, i], [pin, 2 * i], [pin, 2 * i + 1]] }));
}

// lamps in front of our chip, one for each thread
export class Lamps {
  constructor(group) {
    const at = Array.from({ length: SLOTS }, (_, i) => [ledX(i), 0.1, LED_Z]);
    const base = this.base = new Copies(soft(0.3, 0.12, 0.52, 0.02), new THREE.MeshStandardMaterial({ color: "#e9e6da", roughness: 0.5 }), at);
    this.glass = new Copies(soft(0.24, 0.14, 0.3, 0.05, 2), new THREE.MeshBasicMaterial(), at.map(([x, , z]) => [x, 0.18, z]));
    this.halo = new Copies(new THREE.PlaneGeometry(2.6, 2.6).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      map: picture(128, 128, (c) => {
        const g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
        for (const [stop, a] of [[0, 0.5], [0.2, 0.22], [0.5, 0.05], [1, 0]]) g.addColorStop(stop, `rgba(255,255,255,${a})`);
        c.fillStyle = "#000";
        c.fillRect(0, 0, 128, 128);
        c.fillStyle = g;
        c.fillRect(0, 0, 128, 128);
      }),
    }), at.map(([x, , z]) => [x, 0.012, z]));
    this.halo.castShadow = this.halo.receiveShadow = this.glass.castShadow = false;
    this.tint = new THREE.Color();
    group.add(base, this.glass, this.halo);
    for (let i = 0; i < SLOTS; i++) this.set(i, 0, 0, 0); // shaders get made for lamps with colours
  }

  set(i, light, spark, glory) {
    const power = Math.min(1, light) * (1 + glory * 1.4);
    this.glass.setColorAt(i, this.tint.setRGB(0.05 + power * 4.6 + spark * 5, 0.04 + power * 2.3 + spark * 1.1, 0.03 + power * 0.45 + spark * 0.3));
    this.halo.setColorAt(i, this.tint.setRGB(power * 1.2 + spark, power * 0.62 + spark * 0.2, power * 0.12));
    this.glass.instanceColor.needsUpdate = this.halo.instanceColor.needsUpdate = true;
  }
}

export function parts() {
  const group = new THREE.Group(), all = [];
  for (const build of [chips, small, tall, rest]) build(group, all);
  group.traverse((o) => (o.castShadow = o.receiveShadow = true));
  return { group, all };
}

// all pieces of one part move this way from their home, or go back there
export function carry(pieces, way) {
  for (const piece of pieces) {
    if (Array.isArray(piece)) {
      piece[0].put(piece[1], way);
      continue;
    }
    piece.updateMatrix();
    if (way) piece.matrix.premultiply(way);
    piece.matrixAutoUpdate = !way;
    piece.matrixWorldNeedsUpdate = true;
  }
}
