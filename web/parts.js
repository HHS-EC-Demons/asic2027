// everything soldered onto our board except its main chip
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { CAN, COILS, CRYSTAL, HEADER, HOLES, ICS, LED_Z, SCREEN, SMALL, TALL, ledX, random } from "./board.js";

const metal = (color, roughness) => new THREE.MeshStandardMaterial({ color, roughness, metalness: 1 });
export const TIN = metal("#c4c9cc", 0.36);
export const GOLD = metal("#f0bd58", 0.24);
export const EPOXY = new THREE.MeshStandardMaterial({ color: "#101312", roughness: 0.5 });
const CERAMIC = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.45 });

const spot = new THREE.Object3D();
// one mesh for many copies, each place is x, y, z, turn and size
export function copies(shape, material, places) {
  const mesh = new THREE.InstancedMesh(shape, material, places.length);
  places.forEach(([x, y, z, turn = 0, sx = 1, sy = 1, sz = 1], i) => {
    spot.position.set(x, y, z);
    spot.rotation.set(0, turn, 0);
    spot.scale.set(sx, sy, sz);
    spot.updateMatrix();
    mesh.setMatrixAt(i, spot.matrix);
  });
  mesh.castShadow = mesh.receiveShadow = true;
  return mesh;
}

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

// picture with text for a part, drawn once
export function label(w, h, draw) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  draw(canvas.getContext("2d"), w, h);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

function chips(group) {
  const legs = [];
  for (const p of ICS) {
    const h = p.square ? 0.36 : 0.5;
    const body = new THREE.Mesh(new RoundedBoxGeometry(p.w, h, p.d, 3, 0.06), EPOXY);
    body.position.set(p.x, h / 2 + 0.06, p.z);
    group.add(body);
    const pitch = (p.w - 0.3) / p.pins;
    for (let i = 0; i < p.pins; i++) {
      const at = (i - (p.pins - 1) / 2) * pitch;
      legs.push([p.x + at, 0.01, p.z + p.d / 2, -Math.PI / 2], [p.x + at, 0.01, p.z - p.d / 2, Math.PI / 2]);
      if (p.square) legs.push([p.x + p.w / 2, 0.01, p.z + at, 0], [p.x - p.w / 2, 0.01, p.z + at, Math.PI]);
    }
  }
  group.add(copies(leg(0.11, 0.2, 0.46), TIN, legs));
}

function small(group) {
  const rand = random(7), bodies = [], ends = [];
  for (const p of SMALL) {
    const h = p.dark ? 0.16 : 0.3, turn = p.turned ? Math.PI / 2 : 0;
    bodies.push([p.x, h / 2 + 0.02, p.z, turn, 1, h, 1]);
    for (const s of [-1, 1]) ends.push([p.x + (p.turned ? 0 : s * 0.3), h / 2 + 0.02, p.z + (p.turned ? s * 0.3 : 0), turn, 1, h * 1.04, 1]);
  }
  const body = copies(new RoundedBoxGeometry(0.52, 1, 0.33, 2, 0.03), CERAMIC, bodies);
  const tint = new THREE.Color();
  SMALL.forEach((p, i) => body.setColorAt(i, p.dark ? tint.set("#101314") : tint.set("#b08f63").offsetHSL(0, 0, rand() * 0.06 - 0.03)));
  group.add(body, copies(new RoundedBoxGeometry(0.15, 1, 0.35, 2, 0.03), TIN, ends));
}

function tall(group) {
  const mark = label(256, 256, (c) => {
    c.fillStyle = "#d9dcdd";
    c.fillRect(0, 0, 256, 256);
    c.fillStyle = "#15191a";
    c.fillRect(0, 0, 70, 256);
  });
  for (const { x, z, r } of TALL) {
    const h = r * 1.9;
    const base = new THREE.Mesh(new RoundedBoxGeometry(r * 2.08, 0.24, r * 2.08, 2, 0.05), EPOXY);
    base.position.set(x, 0.13, z);
    const points = [[0, h], [r * 0.86, h], [r * 0.95, h - 0.03], [r * 0.95, h - 0.24], [r * 0.9, h - 0.3], [r * 0.95, h - 0.36], [r * 0.95, 0.24]];
    const can = new THREE.Mesh(new THREE.LatheGeometry(points.reverse().map(([a, b]) => new THREE.Vector2(a, b)), 48), TIN);
    const top = new THREE.Mesh(new THREE.CircleGeometry(r * 0.86, 40), new THREE.MeshStandardMaterial({ map: mark, metalness: 0.7, roughness: 0.35 }));
    top.rotation.x = -Math.PI / 2;
    can.position.set(x, 0, z);
    top.position.set(x, h + 0.003, z);
    group.add(base, can, top);
  }
}
