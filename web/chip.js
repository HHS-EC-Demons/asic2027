// our chip, a package with a lid, gold wires and a die, blocks lie where our layout puts them
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { PIN, random } from "./board.js";
import { EPOXY, GOLD, TIN, copies, label, leg } from "./parts.js";

// die in micrometres, sizes from src/config.json and its memory blocks
const CORE = { w: 1718.4, h: 703.08 };
const MEMORY = [
  { x: 3.36, y: 3.78, w: 416.64, h: 191.34, nx: 44, ny: 20 }, // program
  { x: 1442.08, y: 3.78, w: 236.8, h: 191.34, nx: 25, ny: 20 }, // data
  { x: 1442.08, y: 514.08, w: 236.8, h: 191.34, nx: 25, ny: 20 }, // tape
];
export const DIE = { w: 3.4, d: 3.4 * CORE.h / CORE.w, top: 0.27 };
const K = DIE.w / CORE.w;
export const dieX = (x) => (x - CORE.w / 2) * K;
export const dieZ = (y) => (CORE.h / 2 - y) * K;
export const STREET = 455; // free lane between both rows of guesses
const BLOCK = { w: 170, h: 212, x: 26, step: 175.5 };
const CAVITY = { w: 4.3, d: 2.5 };
const BODY = 5, TOP = 0.62, SHELF = 0.3;

// middle of one guess on our die
export const home = (slot) => new THREE.Vector3(
  dieX(BLOCK.x + (slot % 8) * BLOCK.step + BLOCK.w / 2), DIE.top, dieZ(slot < 8 ? STREET + 14 + BLOCK.h / 2 : STREET - 14 - BLOCK.h / 2));

// where one leg meets gold inside, i counts along a side from -7.5 to 7.5
export function finger(side, i) {
  const wide = side === "front" || side === "back", s = side === "front" || side === "right" ? 1 : -1;
  const rim = i / 7.5 * (wide ? 2 : 1.1), pad = i / 7.5 * (wide ? 1.58 : 0.58);
  return wide
    ? { leg: [i * PIN, s * 2.42], tip: [rim, s * (CAVITY.d / 2 + 0.05)], pad: [pad, s * (DIE.d / 2 - 0.03)] }
    : { leg: [s * 2.42, i * PIN], tip: [s * (CAVITY.w / 2 + 0.05), rim], pad: [s * (DIE.w / 2 - 0.03), pad] };
}

// gold wire from a finger to a pad
export const bond = ([ax, az], [bx, bz]) => new THREE.CubicBezierCurve3(
  new THREE.Vector3(ax, SHELF + 0.01, az), new THREE.Vector3(ax * 0.97 + bx * 0.03, SHELF + 0.2, az * 0.97 + bz * 0.03),
  new THREE.Vector3(ax * 0.3 + bx * 0.7, SHELF + 0.16, az * 0.3 + bz * 0.7), new THREE.Vector3(bx, DIE.top + 0.004, bz));

function frame() {
  const at = [], wires = [];
  for (const side of ["front", "back", "left", "right"]) {
    const wide = side === "front" || side === "back";
    for (let i = -7.5; i <= 7.5; i++) {
      const { leg: [ax, az], tip: [bx, bz], pad } = finger(side, i);
      const [dx, dz] = wide ? [1, 0] : [0, 1], a = 0.07, b = wide ? 0.055 : 0.042;
      const y = SHELF + 0.006;
      const p = [[ax - dx * a, az - dz * a], [ax + dx * a, az + dz * a], [bx + dx * b, bz + dz * b], [bx - dx * b, bz - dz * b]];
      const up = (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[1][1] - p[0][1]) * (p[2][0] - p[0][0]) < 0;
      for (const k of up ? [0, 1, 2, 0, 2, 3] : [0, 2, 1, 0, 3, 2]) at.push(p[k][0], y, p[k][1]);
      wires.push(new THREE.TubeGeometry(bond([bx, bz], pad), 18, 0.0085, 6));
    }
  }
  const flat = new THREE.BufferGeometry();
  flat.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  flat.computeVertexNormals();
  return [new THREE.Mesh(flat, GOLD), new THREE.Mesh(mergeGeometries(wires), GOLD)];
}

function rounded(w, d, r) {
  const s = new THREE.Shape(), a = w / 2, b = d / 2;
  s.moveTo(-a + r, -b).lineTo(a - r, -b).quadraticCurveTo(a, -b, a, -b + r).lineTo(a, b - r).quadraticCurveTo(a, b, a - r, b);
  return s.lineTo(-a + r, b).quadraticCurveTo(-a, b, -a, b - r).lineTo(-a, -b + r).quadraticCurveTo(-a, -b, -a + r, -b);
}

function shell() {
  const ring = rounded(BODY, BODY, 0.12);
  ring.holes.push(rounded(CAVITY.w, CAVITY.d, 0.1));
  const shape = new THREE.ExtrudeGeometry(ring, { depth: SHELF - 0.06, bevelEnabled: false }).rotateX(-Math.PI / 2);
  const base = new THREE.Mesh(shape, EPOXY);
  base.position.y = 0.06;
  const floor = new THREE.Mesh(new THREE.BoxGeometry(CAVITY.w + 0.1, 0.06, CAVITY.d + 0.1), GOLD);
  floor.position.y = 0.15;
  const legs = [];
  for (let i = -7.5; i <= 7.5; i++) {
    legs.push([i * PIN, 0.012, BODY / 2, -Math.PI / 2], [i * PIN, 0.012, -BODY / 2, Math.PI / 2]);
    legs.push([BODY / 2, 0.012, i * PIN, 0], [-BODY / 2, 0.012, i * PIN, Math.PI]);
  }
  return [base, floor, copies(leg(0.12, 0.24, 0.92), TIN, legs)];
}

function cover() {
  const group = new THREE.Group();
  const h = TOP - SHELF;
  const body = new THREE.Mesh(new THREE.ExtrudeGeometry(rounded(BODY - 0.1, BODY - 0.1, 0.1),
    { depth: h - 0.05, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 3 }).rotateX(-Math.PI / 2), EPOXY);
  const mark = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 4.6).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({
    transparent: true, roughness: 0.9,
    map: label(1024, 1024, (c) => {
      c.fillStyle = "#b9c0bd";
      c.font = "700 156px Saira, sans-serif";
      c.fillText("asic2027", 90, 560);
      c.beginPath();
      c.arc(130, 890, 34, 0, 7);
      c.fill();
    }),
  }));
  mark.position.y = h + 0.003;
  group.add(body, mark);
  group.position.y = SHELF + 0.002;
  return group;
}

