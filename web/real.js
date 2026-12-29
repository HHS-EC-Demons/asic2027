// a real test board acted as our chip, here it lies beside ours, and its display shows what it read, docs/bench holds a raw log of this
import * as THREE from "three";
import { Copies } from "./copies.js";
import { digit } from "./digits.js";
import { PROOF } from "./form.js";
import { NONE } from "./number.js";
import { TIN, soft } from "./parts.js";
import { picture } from "./picture.js";
import { READ } from "./read.js";
import { Screen } from "./screen.js";
import { late, part } from "./story.js";

const CELL = [23, 47], DOWN = 20, RIM = 7; // dots from one drawing to a next one, from a drawing to its answer below, and around all of these
const FIRST = 0.45, NEXT = 0.11, ANSWER = 0.3; // seconds light needs to this display, until a next drawing comes, and until its answer stands below it
const ALL = FIRST + READ.length * NEXT + 0.6;
const HIGH = 0.5; // of its main chip
const WIRES = [-1.5, -0.5, 0.5, 1.5];

// how large it is, where its chip and its display stand, and wires between both, first for a wide window and then for a tall one
const HOW = {
  wide: { size: [17, 8.4], chip: [-4.9, -0.8], screen: { x: 3.2, z: -1.2, w: 8.8, d: 5.2, low: 0.35, high: 1.5 }, across: 7, from: [-3.15, -0.8], long: 1.95, turn: 0, name: [-6.8, -3.56], lamps: [-3.2, -3.7] },
  tall: { size: [8.6, 17.6], chip: [1.6, 1.6], screen: { x: 0, z: -4.9, w: 6.5, d: 7.1, low: 0.35, high: 1.6 }, across: 5, from: [1.6, -0.15], long: 1.2, turn: Math.PI / 2, name: [-3.9, 0.4], lamps: [-3.72, 0.9] },
};

// all drawings, each beside what our chip on this board said
class List extends Screen {
  constructor(group, { screen, across }) {
    super(group, { ...screen, cols: across * CELL[0] - CELL[0] + 16 + RIM * 2, rows: Math.ceil(READ.length / across) * CELL[1] - CELL[1] + DOWN + 16 + RIM * 2 });
    this.across = across;
    this.face(screen);
  }

  // t is how many seconds ago light came
  show(t) {
    const now = Math.round(Math.min(t, ALL) * 60);
    if (now === this.now) return;
    this.now = now;
    this.dots.fill(0);
    READ.forEach(({ bytes, said }, i) => {
      const x = RIM + i % this.across * CELL[0], y = RIM + Math.floor(i / this.across) * CELL[1], since = t - FIRST - i * NEXT;
      for (let k = 0; k < 256; k++) if (since >= late(k) && bytes[k >> 3] >> 7 - k % 8 & 1) this.fill(x + k % 16, y + (k >> 4), 1, 1, 120);
      if (since > ANSWER) this.lay(digit(said === NONE ? "no" : said ?? "?", 16, 16, said === NONE ? 10 : 15), 16, x, y + DOWN);
    });
    this.map.needsUpdate = true;
  }
}

// where small parts sit along both sides of its chip that have no light wires
const caps = [-1, 1].flatMap((s) => Array.from({ length: 9 }, (_, i) => [-1.6 + i * 0.4, 0.09, s * 2.05, Math.PI / 2]));

function paint(c, { size: [w, d], chip: [cx, cz], screen, from: [fx, fz], long, turn, name }, scale, colors) {
  const box = (x, z, bw, bd) => c.fillRect(x - bw / 2, z - bd / 2, bw, bd), ink = (color, body) => (c.fillStyle = c.strokeStyle = colors ? color : body);
  const line = (points, width) => {
    c.lineWidth = width;
    c.beginPath();
    points.forEach(([x, z], i) => (i ? c.lineTo(x, z) : c.moveTo(x, z)));
    c.stroke();
  };
  c.setTransform(scale, 0, 0, scale, w / 2 * scale, d / 2 * scale);
  // red holds nothing, green roughness and blue metal
  ink("#0b1213", "rgb(0,205,0)");
  c.fillRect(-w / 2, -d / 2, w, d);
  ink("#16211f", "rgb(0,190,0)");
  const [a, b] = turn ? [0, 1] : [-1, 0], edge = turn ? d / 2 : w / 2; // its connector lies at our left, or nearest to us
  for (let i = -11; i <= 11; i++) {
    const far = i * 0.3, near = i * 0.14, bend = edge - 1.2 - Math.abs(far - near);
    const at = (out, side) => (a ? [-out, cz + side] : [cx + side, out]);
    line([at(edge, far), at(edge - 1.2, far), at(bend, near), at(turn ? cz : -cx, near)], 0.07);
  }
  ink("#e9bd62", "rgb(0,70,255)");
  for (let i = -11; i <= 11; i++) (a ? box(-edge + 0.35, cz + i * 0.3, 0.7, 0.19) : box(cx + i * 0.3, edge - 0.35, 0.19, 0.7));
  for (const k of WIRES) turn ? line([[fx + k * 0.5, fz + 0.2], [fx + k * 0.5, fz - long - 0.2]], 0.13) : line([[fx - 0.2, fz + k * 0.5], [fx + long + 0.2, fz + k * 0.5]], 0.13);
  for (const [u, , v] of caps) for (const s of [0.12, -0.12]) turn ? box(cx + v + s, cz + u, 0.12, 0.24) : box(cx + u, cz + v + s, 0.24, 0.12);
  ink("#dfe8e4", "rgb(0,190,0)");
  c.lineWidth = 0.05;
  c.strokeRect(cx - 1.9, cz - 1.9, 3.8, 3.8);
  c.font = "600 0.42px Saira, sans-serif";
  c.fillText("Acorn CLE-215+", ...name);
  if (!colors) return;
  // soft shades below what stands on it, our lamp throws none here
  Object.assign(c, { fillStyle: "#04080a", shadowColor: "#020506", shadowBlur: 0.7 * scale });
  box(cx, cz, 3.3, 3.3);
  box(screen.x, screen.z, screen.w - 0.1, screen.d - 0.1);
}

export class Real {
  constructor(scene, small) {
    const group = this.group = new THREE.Group(), add = (shape, material) => group.add(new THREE.Mesh(shape, material)).children.at(-1);
    group.position.x = PROOF.x; // right of our own board
    this.scale = small ? 40 : 76;
    this.t = 0;
    this.body = add(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ color: "#10181a", roughness: 0.7 }));
    this.top = add(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ roughness: 1, metalness: 1 }));
    this.chip = add(soft(3.4, 0.16, 3.4, 0.03), new THREE.MeshStandardMaterial({ color: "#1d4a33", roughness: 0.6 }));
    this.lid = add(soft(3, HIGH - 0.12, 3, 0.07, 3), new THREE.MeshStandardMaterial({ color: "#3a4144", roughness: 0.42, metalness: 0.85 }));
    this.caps = new Copies(soft(0.36, 0.16, 0.2, 0.03), new THREE.MeshStandardMaterial({ color: "#b08f63", roughness: 0.45 }), caps);
    // four green lamps in one row, as on this real card
    this.lamps = new Copies(soft(0.3, 0.16, 0.2, 0.03), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.35, 2.6, 0.6) }), [0, 1, 2, 3].map((i) => [i * 0.5, 0.09, 0, 0]));
    group.add(this.caps, this.lamps);
    this.lists = Object.fromEntries(Object.entries(HOW).map(([name, how]) => [name, new List(group, how)]));
    // light on its four wires, one long side of each strip goes from its chip to its display
    const strips = new THREE.BufferGeometry(), at = [], along = [];
    for (const k of WIRES) for (const [u, v] of [[0, -1], [0, 1], [1, 1], [0, -1], [1, 1], [1, -1]]) {
      at.push(u, 0, k * 0.5 + v * 0.075);
      along.push(u);
    }
    strips.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
    strips.setAttribute("along", new THREE.Float32BufferAttribute(along, 1));
    this.front = { value: 0 };
    this.light = add(strips, new THREE.ShaderMaterial({
      uniforms: { front: this.front }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
      vertexShader: "attribute float along; varying float at; void main() { at = along; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: "varying float at; uniform float front; void main() { gl_FragColor = vec4(vec3(3.2, 1.6, 0.36) * smoothstep(0.0, 0.25, front * 1.25 - at), 1.0); }",
    }));
    group.traverse((o) => (o.castShadow = o.receiveShadow = false)); // our lamp's shadows end before it
    scene.add(group);
  }

  face(tall) {
    const how = HOW[tall ? "tall" : "wide"], { size: [w, d], chip: [x, z], from, long, turn, lamps } = how, { scale, top: { material } } = this;
    this.list = this.lists[tall ? "tall" : "wide"];
    for (const list of Object.values(this.lists)) list.group.visible = list === this.list;
    this.body.geometry.dispose();
    this.body.geometry = soft(w, 0.5, d, 0.12, 2);
    this.body.position.y = -0.256;
    this.top.scale.set(w - 0.2, 1, d - 0.2);
    this.top.position.y = 0.002;
    this.chip.position.set(x, 0.08, z);
    this.lid.position.set(x, HIGH - (HIGH - 0.12) / 2, z);
    this.caps.position.set(x, 0, z);
    this.caps.rotation.y = turn;
    this.lamps.position.set(lamps[0], 0, lamps[1]);
    this.light.position.set(from[0], 0.012, from[1]);
    this.light.scale.x = long;
    this.light.rotation.y = turn;
    const [map, body] = [true, false].map((colors) => picture(Math.round(w * scale), Math.round(d * scale), (c) => paint(c, how, scale, colors), colors));
    for (const old of [material.map, material.roughnessMap]) old?.dispose();
    Object.assign(material, { map, roughnessMap: body, metalnessMap: body });
  }

  // here says if a visitor looks at it, drawings come in once and stay as long as a visitor is near
  act(dt, here, near, calm) {
    this.group.visible = near;
    if (!near) this.t = 0;
    else if (calm) this.t = ALL;
    else if (here || this.t) this.t = Math.min(ALL, this.t + dt);
    this.front.value = part(this.t, 0, FIRST);
    this.list.show(this.t);
  }
}
