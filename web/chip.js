// our chip, a package with a lid, gold wires and a die
import * as THREE from "three";
import { PIN } from "./board.js";
import { Copies } from "./copies.js";
import { TOP, WIDE } from "./die.js";
import { EPOXY, GOLD, TIN, leg } from "./parts.js";
import { picture } from "./picture.js";
import { clamp } from "./shots.js";
import { sees } from "./sight.js";

export const DIE = { w: WIDE, d: WIDE * 710.64 / 1724.16 }; // same size for every layout, 8 by 4 tiles
const CAVITY = { w: 4.3, d: 2.5 };
const BODY = 5, LID = 0.62, SHELF = 0.3;
const THIN = 0.0085; // half of what a gold wire measures across
const AWAY = 0.1; // seconds until a wire is out of sight
const STEPS = 18, SIDES = 6, CORNERS = STEPS * SIDES * 6; // of each gold wire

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
  new THREE.Vector3(ax * 0.3 + bx * 0.7, SHELF + 0.16, az * 0.3 + bz * 0.7), new THREE.Vector3(bx, TOP + 0.004, bz));

// thin tubes in one shape, each path stays in a plane that stands upright, so one side of its tube always looks across
export function tubes(paths, first, thin = THIN) {
  const at = [], up = [], wire = [], index = [], p = new THREE.Vector3(), way = new THREE.Vector3(), side = new THREE.Vector3(), over = new THREE.Vector3(), out = new THREE.Vector3();
  for (const [i, path] of paths.entries()) {
    side.subVectors(path.v3, path.v0).setY(0).normalize().set(-side.z, 0, side.x);
    for (let k = 0; k <= STEPS; k++) {
      path.getPoint(k / STEPS, p);
      path.getTangent(k / STEPS, way);
      over.crossVectors(way, side);
      for (let j = 0; j < SIDES; j++) {
        const a = j / SIDES * Math.PI * 2, n = at.length / 3, m = j + 1 < SIDES ? n + 1 : n + 1 - SIDES;
        out.copy(side).multiplyScalar(Math.cos(a)).addScaledVector(over, Math.sin(a));
        at.push(p.x + out.x * thin, p.y + out.y * thin, p.z + out.z * thin);
        up.push(out.x, out.y, out.z);
        wire.push(first + i);
        if (k < STEPS) index.push(n, m, n + SIDES, m, m + SIDES, n + SIDES);
      }
    }
  }
  const shape = new THREE.BufferGeometry();
  shape.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  shape.setAttribute("normal", new THREE.Float32BufferAttribute(up, 3));
  shape.setAttribute("wire", new THREE.Float32BufferAttribute(wire, 1));
  shape.setIndex(index);
  return shape;
}

// gold wires, one that comes between our camera and a close look, or too near our lens, turns thin until none of it is left
class Wires {
  constructor(paths) {
    const full = this.full = Array.from({ length: Math.ceil(paths.length / 4) }, () => new THREE.Vector4(1, 1, 1, 1)), gold = GOLD.clone();
    gold.emissive.set("#ffb43a");
    gold.emissiveIntensity = 0;
    gold.onBeforeCompile = (s) => {
      s.uniforms.full = { value: full };
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float wire; uniform vec4 full[${full.length}];`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
        int id = int(wire + 0.5);
        transformed -= normal * ${THIN} * (1.0 - dot(full[id >> 2], vec4(equal(ivec4(id & 3), ivec4(0, 1, 2, 3)))));`);
    };
    this.gold = gold;
    this.points = paths.map((path) => path.getPoints(12));
    // from each side of our chip only wires in view are drawn, from a first one to a last one
    this.sides = [0, 16, 32, 48].map((i) => {
      const mesh = new THREE.Mesh(tubes(paths.slice(i, i + 16), i), gold), { geometry } = mesh, balls = this.points.slice(i, i + 16).map((points) => new THREE.Sphere().setFromPoints(points));
      for (const ball of balls) ball.radius += THIN * 2;
      mesh.see = (view) => {
        const on = balls.map(sees(view, mesh)), first = on.indexOf(true), last = on.lastIndexOf(true);
        mesh.visible = first >= 0;
        geometry.setDrawRange(first * CORNERS, (last - first + 1) * CORNERS);
        geometry.boundingSphere = balls.slice(first, last + 1).reduce((all, ball) => all.union(ball), new THREE.Sphere().makeEmpty());
      };
      return mesh;
    });
  }

  act(pace, camera, far) {
    const reach = far < 1.2 ? far * 1.25 : 0, eye = camera.position, p = new THREE.Vector3();
    const covers = (q) => {
      const away = q.distanceTo(eye);
      return away < 0.5 || away < reach && Math.max(Math.abs(p.copy(q).project(camera).x), Math.abs(p.y)) < 1.1;
    };
    for (const [i, points] of this.points.entries()) {
      const was = this.full[i >> 2].getComponent(i & 3), step = pace / AWAY;
      this.full[i >> 2].setComponent(i & 3, clamp(Number(!points.some(covers)), was - step, was + step));
    }
  }
}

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
      wires.push(bond([bx, bz], pad));
    }
  }
  const flat = new THREE.BufferGeometry();
  flat.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  flat.computeVertexNormals();
  return [new THREE.Mesh(flat, GOLD), new Wires(wires)];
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
  floor.renderOrder = 2; // our die hides most of it
  const legs = [];
  for (let i = -7.5; i <= 7.5; i++) {
    legs.push([i * PIN, 0.012, BODY / 2, -Math.PI / 2], [i * PIN, 0.012, -BODY / 2, Math.PI / 2]);
    legs.push([BODY / 2, 0.012, i * PIN, 0], [-BODY / 2, 0.012, i * PIN, Math.PI]);
  }
  return [base, floor, new Copies(leg(0.12, 0.24, 0.92), TIN, legs)];
}

function cover() {
  const group = new THREE.Group();
  const h = LID - SHELF;
  const body = new THREE.Mesh(new THREE.ExtrudeGeometry(rounded(BODY - 0.1, BODY - 0.1, 0.1),
    { depth: h - 0.05, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 3 }).rotateX(-Math.PI / 2), EPOXY);
  const mark = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 4.6).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({
    transparent: true, roughness: 0.9,
    map: picture(1024, 1024, (c) => {
      c.fillStyle = c.strokeStyle = "#b9c0bd";
      c.font = "700 110px Saira, sans-serif";
      c.fillText("asic2027", 268, 152);
      // our mark in one colour, as a laser would write it, web/icon.svg has all of them
      c.translate(40, 10);
      c.scale(6.4, 6.4);
      c.lineWidth = 2.6;
      c.stroke(new Path2D("M14.5 2.7Q16 1.5 17.5 2.7L29.2 11.2Q30.7 12.3 29.2 13.4L17.5 21.9Q16 23.1 14.5 21.9L2.8 13.4Q1.3 12.3 2.8 11.2z"));
      c.fill(new Path2D("M16 7 23.2 12.3 16 17.6 8.8 12.3zM2 16.6 5 18.8V23.6L2 21.4zM6.6 20 9.6 22.2V27L6.6 24.8zM11.2 23.4 14.2 25.6V30.4L11.2 28.2zM30 16.6 27 18.8V23.6L30 21.4zM25.4 20 22.4 22.2V27L25.4 24.8zM20.8 23.4 17.8 25.6V30.4L20.8 28.2z"));
    }),
  }));
  mark.position.y = h + 0.003;
  group.add(body, mark);
  group.position.y = SHELF + 0.002;
  return [group, mark];
}

// silicon under our wires, dark around a close look like everything else
function slab({ dim }) {
  const silicon = new THREE.MeshStandardMaterial({ color: "#2a3f49", metalness: 0.85, roughness: 0.3 });
  silicon.onBeforeCompile = (s) => {
    s.uniforms.dim = dim;
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nuniform float dim;")
      .replace("#include <opaque_fragment>", "outgoingLight *= dim * dim;\n#include <opaque_fragment>");
  };
  const body = new THREE.Mesh(new THREE.BoxGeometry(DIE.w + 0.06, TOP - 0.182, DIE.d + 0.06), silicon);
  body.position.y = (TOP + 0.178) / 2;
  body.renderOrder = 1;
  return body;
}

export class Chip {
  constructor(group, die) {
    [this.lid, this.mark] = cover();
    this.inside = new THREE.Group();
    const [fingers, wires] = frame();
    this.wires = wires;
    this.inside.add(fingers, ...wires.sides, slab(die.light), die.group);
    const [base, floor, legs] = shell();
    this.legs = legs;
    group.add(base, floor, legs, this.inside, this.lid);
  }

  // print on our lid reads well from our side, or from our left side for a tall window
  face(tall) {
    this.mark.rotation.y = tall ? -Math.PI / 2 : 0;
  }

  // 0 is shut, 1 is far away
  open(x) {
    const v = x * x * x; // slow while it leaves its seat, and while it lands
    this.lid.visible = x < 0.995;
    this.inside.visible = x > 0.002;
    this.lid.position.set(v * 1.2, SHELF + 0.002 + v * 9, -v * 7);
    this.lid.rotation.set(-v * 1.5, v * 0.5, v * 0.35);
  }
}
