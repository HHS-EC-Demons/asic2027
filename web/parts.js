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

function rest(group) {
  const add = (shape, material, x, y, z) => {
    const mesh = new THREE.Mesh(shape, material);
    mesh.position.set(x, y, z);
    group.add(mesh);
    return mesh;
  };
  const ferrite = new THREE.MeshStandardMaterial({ color: "#2c2f31", roughness: 0.8 });
  for (const { x, z, w } of COILS) {
    add(new RoundedBoxGeometry(w, 0.8, w, 4, 0.16), ferrite, x, 0.42, z);
    add(new THREE.CylinderGeometry(w * 0.3, w * 0.3, 0.02, 40), EPOXY, x, 0.825, z);
  }
  add(new RoundedBoxGeometry(CRYSTAL.w, 0.5, CRYSTAL.d, 8, 0.24), TIN, CRYSTAL.x, 0.28, CRYSTAL.z);
  for (const [x, z] of HOLES) {
    const ring = add(new THREE.TorusGeometry(0.49, 0.06, 8, 40), GOLD, x, -0.02, z);
    ring.rotation.x = Math.PI / 2;
  }
  const { n, pitch } = HEADER, pins = [], blocks = [];
  for (let i = 0; i < n; i++) {
    blocks.push([HEADER.x + (i - (n - 1) / 2) * pitch, 0.24, HEADER.z]);
    for (const s of [-1, 1]) pins.push([HEADER.x + (i - (n - 1) / 2) * pitch, 0.7, HEADER.z + s * 0.25]);
  }
  group.add(copies(new RoundedBoxGeometry(0.49, 0.46, 0.98, 2, 0.05), EPOXY, blocks));
  group.add(copies(new RoundedBoxGeometry(0.12, 1.3, 0.12, 2, 0.03), GOLD, pins));
}

// metal box with a question mark, nobody knows how its device talks
export class Mystery {
  constructor(group) {
    this.group = new THREE.Group();
    this.group.position.set(CAN.x, 0, CAN.z);
    const steel = metal("#b9bfc2", 0.34);
    const wall = new THREE.Mesh(new RoundedBoxGeometry(CAN.w, 1.05, CAN.d, 4, 0.09), steel);
    wall.position.y = 0.54;
    const lid = new THREE.Mesh(new RoundedBoxGeometry(CAN.w - 0.24, 0.08, CAN.d - 0.24, 3, 0.04), steel);
    lid.position.y = 1.08;
    const dots = [];
    for (let i = 0; i < 9; i++) for (const s of [-1, 1]) dots.push([(i - 4) * 0.42, 1.121, s * 1.32]);
    const holes = copies(new THREE.CircleGeometry(0.075, 16).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: "#050807" }), dots);
    this.faces = new Map();
    this.sign = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 2.1), new THREE.MeshStandardMaterial({ transparent: true, roughness: 0.7, metalness: 0.2 }));
    this.sign.rotation.x = -Math.PI / 2;
    this.sign.position.y = 1.124;
    this.group.add(wall, lid, holes, this.sign);
    group.add(this.group);
    this.show("?");
  }

  show(text) {
    if (this.text === text) return;
    this.text = text;
    if (!this.faces.has(text)) {
      this.faces.set(text, label(1024, 598, (c, w, h) => {
        c.fillStyle = "#0b1210";
        c.textAlign = "center";
        c.textBaseline = "middle";
        c.font = `800 ${text.length > 1 ? 330 : 560}px Saira, sans-serif`;
        c.fillText(text, w / 2, h / 2 + 24);
      }));
    }
    this.sign.material.map = this.faces.get(text);
    this.sign.material.needsUpdate = true;
  }
}

// 16 lamps in front of our chip, one for each guess
export class Lamps {
  constructor(group) {
    const at = Array.from({ length: 16 }, (_, i) => [ledX(i), 0.1, LED_Z]);
    const base = copies(new RoundedBoxGeometry(0.3, 0.12, 0.52, 2, 0.02), new THREE.MeshStandardMaterial({ color: "#e9e6da", roughness: 0.5 }), at);
    this.glass = copies(new RoundedBoxGeometry(0.24, 0.14, 0.3, 3, 0.05), new THREE.MeshBasicMaterial(), at.map(([x, , z]) => [x, 0.18, z]));
    this.halo = copies(new THREE.PlaneGeometry(2.6, 2.6).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      map: label(128, 128, (c) => {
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
  }

  set(i, light, spark, glory) {
    const power = light * (1 + glory * 1.4);
    this.glass.setColorAt(i, this.tint.setRGB(0.05 + power * 4.6 + spark * 5, 0.04 + power * 2.3 + spark * 1.1, 0.03 + power * 0.45 + spark * 0.3));
    this.halo.setColorAt(i, this.tint.setRGB(power * 1.2 + spark, power * 0.62 + spark * 0.2, power * 0.12));
    this.glass.instanceColor.needsUpdate = this.halo.instanceColor.needsUpdate = true;
  }
}

export function parts() {
  const group = new THREE.Group();
  chips(group);
  small(group);
  tall(group);
  rest(group);
  group.traverse((o) => (o.castShadow = o.receiveShadow = true));
  return group;
}
export { SCREEN };
