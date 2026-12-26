// our chip, a package with a lid, gold wires and a die, blocks lie where our layout puts them
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { SLOTS } from "./asm.js";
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
const ROW = SLOTS / 2, STEP = 1404 / ROW; // guesses side by side
const BLOCK = { w: STEP - 5.5, h: 212, x: 26 };
export const DISTRICT = STEP * K; // width of one guess
const CAVITY = { w: 4.3, d: 2.5 };
const BODY = 5, TOP = 0.62, SHELF = 0.3;

// middle of one guess on our die
export const home = (slot) => new THREE.Vector3(
  dieX(BLOCK.x + (slot % ROW) * STEP + BLOCK.w / 2), DIE.top, dieZ(slot < ROW ? STREET + 14 + BLOCK.h / 2 : STREET - 14 - BLOCK.h / 2));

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

// die seen from above, power stripes and rows of cells under our blocks
function ground() {
  const rand = random(130);
  const map = label(2048, Math.round(2048 * CORE.h / CORE.w), (c, w, h) => {
    const g = c.createLinearGradient(0, 0, w, h);
    for (const [at, ink] of [[0, "#3b2a57"], [0.3, "#1f4a63"], [0.55, "#2b6a5e"], [0.8, "#6a5a35"], [1, "#5c2f4b"]]) g.addColorStop(at, ink);
    c.fillStyle = g;
    c.fillRect(0, 0, w, h);
    for (let y = 0; y < h; y += 5) {
      for (let x = 0; x < w;) {
        const n = 3 + rand() * 16;
        c.fillStyle = `rgba(${rand() < 0.5 ? "255,226,170" : "10,14,24"},${rand() * 0.28})`;
        c.fillRect(x, y, n, 4);
        x += n;
      }
    }
    c.fillStyle = "rgba(255,206,120,0.5)";
    for (let x = 20; x < w; x += 46) c.fillRect(x, 0, 5, h);
  });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(DIE.w + 0.06, DIE.top - 0.18, DIE.d + 0.06), new THREE.MeshPhysicalMaterial({
    map, metalness: 0.85, roughness: 0.3, iridescence: 1, iridescenceIOR: 1.9, iridescenceThicknessMaximum: 420,
  }));
  slab.position.y = (DIE.top + 0.18) / 2;
  return slab;
}

// a small town, one district per guess and three grids of memory
function town(light) {
  const rand = random(2027), at = [], tint = [], who = [];
  const color = new THREE.Color();
  for (let slot = 0; slot < SLOTS; slot++) {
    const { x, z } = home(slot), nx = Math.round(BLOCK.w / 13), nz = 16;
    const w = BLOCK.w * K / nx, d = BLOCK.h * K / nz;
    const taken = new Uint8Array(nx * nz);
    for (let k = 0; k < nz; k++) {
      for (let i = 0; i < nx; i++) {
        if (taken[k * nx + i] || rand() < 0.05) continue;
        const long = rand() < 0.3 && i + 1 < nx && !taken[k * nx + i + 1] ? 2 : 1, deep = rand() < 0.2 && k + 1 < nz ? 2 : 1;
        for (let a = 0; a < long; a++) for (let b = 0; b < deep; b++) taken[(k + b) * nx + i + a] = 1;
        const cx = (i + long / 2) / nx - 0.5, cz = (k + deep / 2) / nz - 0.5;
        const high = 0.02 + (0.03 + rand() ** 2 * 0.15) * Math.max(0.12, 1 - Math.hypot(cx, cz) * 1.5);
        at.push([x + cx * nx * w, DIE.top, z + cz * nz * d, 0, w * long * 0.84, high, d * deep * 0.84]);
        tint.push(color.setHSL(0.42 + rand() * 0.08, 0.25, 0.1 + rand() * 0.07).clone());
        who.push(slot, rand(), high, 0);
      }
    }
  }
  for (const m of MEMORY) {
    const w = m.w * K / m.nx, d = m.h * K / m.ny;
    for (let i = 0; i < m.nx; i++) {
      for (let k = 0; k < m.ny; k++) {
        const x = m.x + (i + 0.5) * m.w / m.nx, y = m.y + (k + 0.5) * m.h / m.ny;
        const edge = i === Math.floor(m.nx / 2) || k === 0;
        at.push([dieX(x), DIE.top, dieZ(y), 0, w * 0.86, edge ? 0.045 : 0.026, d * 0.86]);
        tint.push(color.setHSL((0.46 + i / m.nx * 0.24 + k / m.ny * 0.1) % 1, 0.62, edge ? 0.2 : 0.34).clone());
        who.push(-1, rand(), 0.026, 1);
      }
    }
  }
  // shared logic, low fields between our memories
  for (const [left, low, nx, ny] of [[440, 8, 74, 14], [1444, 206, 19, 23]]) {
    for (let i = 0; i < nx * ny; i++) {
      const x = left + (i % nx + 0.5) * 13.3, y = low + (Math.floor(i / nx) + 0.5) * 13.2;
      if (rand() < 0.1 || Math.abs(y - STREET) < 21) continue; // our street runs through
      const high = 0.014 + rand() ** 3 * 0.07;
      at.push([dieX(x), DIE.top, dieZ(y), 0, 0.022, high, 0.021]);
      tint.push(color.setHSL(0.08 + rand() * 0.06, 0.35, 0.12 + rand() * 0.08).clone());
      who.push(-1, rand(), high, 0.4);
    }
  }
  const shape = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
  shape.setAttribute("who", new THREE.InstancedBufferAttribute(new Float32Array(who), 4));
  const material = new THREE.MeshStandardMaterial({ metalness: 0.75, roughness: 0.3 });
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, light);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
      attribute vec4 who; uniform vec3 slots[${SLOTS}]; uniform float time;
      varying vec4 vWho; varying vec3 vLight; varying vec3 vAt; varying float vRoof;`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        vWho = who; vRoof = normal.y; vAt = position;
        vLight = who.x < 0.0 ? vec3(0.0) : slots[int(who.x + 0.5)];
        // a dead district falls down, a winner grows
        if (who.x >= 0.0) transformed.y *= 0.3 + 0.7 * smoothstep(who.y * 0.5, who.y * 0.5 + 0.5, vLight.x + vLight.y * 0.6) + vLight.z * 0.55;`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      uniform float time, busy; varying vec4 vWho; varying vec3 vLight; varying vec3 vAt; varying float vRoof;`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        float up = vAt.y * vWho.z, side = 1.0 - step(0.5, abs(vRoof));
        diffuseColor.rgb *= mix(1.0, 0.25 + 0.75 * vAt.y, side);
        float floors = smoothstep(0.55, 0.75, fract(up * 85.0 + vWho.y * 7.0)) * step(0.25, fract(vWho.y * 31.7 + floor(up * 85.0) * 0.37));
        float edge = smoothstep(0.38, 0.5, max(abs(vAt.x), abs(vAt.z)));
        float flick = 0.75 + 0.25 * sin(time * (3.0 + vWho.y * 9.0) + vWho.y * 40.0);
        vec3 warm = mix(vec3(1.0, 0.36, 0.04), vec3(1.0, 0.58, 0.14), vWho.y);
        float glow = side * floors * 2.2 + (1.0 - side) * (0.16 + edge * 0.8 + step(0.84, vWho.y) * 1.1);
        totalEmissiveRadiance += warm * glow * flick * vLight.x * (1.0 + vLight.z * 1.6);
        totalEmissiveRadiance += vec3(1.0, 0.24, 0.05) * vLight.y * (0.6 + side * 2.0);
        // memory cells blink while they are read
        float read = step(0.93, fract(vWho.y + floor(time * 9.0) * 0.618)) * busy * vWho.w;
        totalEmissiveRadiance += warm * read * (1.0 - side) * 0.9;`);
  };
  const mesh = copies(shape, material, at);
  tint.forEach((c, i) => mesh.setColorAt(i, c));
  mesh.castShadow = false;
  mesh.frustumCulled = false;
  return mesh;
}

export class Chip {
  constructor(group) {
    this.light = {
      slots: { value: Array.from({ length: SLOTS }, () => new THREE.Vector3()) },
      time: { value: 0 }, busy: { value: 1 },
    };
    this.lid = cover();
    this.inside = new THREE.Group();
    this.inside.add(...frame(), ground(), town(this.light));
    group.add(...shell(), this.inside, this.lid);
  }

  // 0 is shut, 1 is far away
  open(x) {
    const v = x * x * (3 - 2 * x);
    this.lid.visible = x < 0.995;
    this.inside.visible = x > 0.002;
    this.lid.position.set(v * 1.2, SHELF + 0.002 + v * 9, -v * 7);
    this.lid.rotation.set(-v * 1.5, v * 0.5, v * 0.35);
  }
}
