// letters with a body, they lie on whatever is there and bend over it
import * as THREE from "three";
import { picture } from "./picture.js";
import { clamp } from "./shots.js";

const EM = 96; // dots of one letter's size
const PAD = 0.15, BASE = 0.35; // empty rim beside letters, and how far a line stands above its lowest edge
const LEAD = 1.12; // from one line to its next one
const SOFT = EM * 0.04; // how far an edge is blurred in our picture, a sharp edge comes back at any size
const DOWN = 18; // squares of our grid from top to bottom, one count for all words, so these share one list of corners
const LAYERS = 18; // most sheets that make up a body
const RISE = 0.14, SINK = 0.08; // seconds to come up and to go

// corners of each square in a grid, column after column, so words of any length share one list
// (a Mac stops for about 30 ms at each new list)
const corners = [];
function grid(nx, ny) {
  if (!(corners[ny]?.count >= nx * ny * 6)) {
    const list = [];
    for (let k = 0; k < 2 * nx; k++) {
      for (let j = 0; j < ny; j++) {
        const a = k * (ny + 1) + j, d = a + ny + 1;
        list.push(a, a + 1, d, a + 1, d + 1, d);
      }
    }
    corners[ny] = new THREE.Uint16BufferAttribute(list, 1);
  }
  return corners[ny];
}

// one or more lines as one soft picture
function soft(lines) {
  const font = `700 ${EM}px Saira, sans-serif`, ruler = document.createElement("canvas").getContext("2d");
  ruler.font = font;
  const long = Math.max(...lines.map((line) => ruler.measureText(line).width)), fall = LEAD * (lines.length - 1);
  const w = Math.ceil(long + EM * PAD * 2), h = Math.ceil(EM * (1.3 + fall));
  const map = picture(w, h, (c) => {
    c.font = font;
    c.fillRect(0, 0, w, h);
    c.fillStyle = c.shadowColor = "#fff";
    c.shadowBlur = SOFT * 2;
    c.shadowOffsetX = w * 2;
    for (const [i, line] of lines.entries()) c.fillText(line, EM * PAD - w * 2, h - EM * (BASE + fall - LEAD * i));
  }, false);
  return { map, fall, long: long / EM, wide: w / EM, high: h / EM };
}

const here = new THREE.Vector3();

export class Word {
  // a new line starts at each \n, text may come later, and flat says that ground below never bends
  constructor(group, text, { em, deep, flat }) {
    const thick = this.thick = { value: 0 }, last = this.last = { value: LAYERS - 1 };
    Object.assign(this, { flat, em, deep, grow: 0, out: 0, mid: new THREE.Vector3(), ball: new THREE.Sphere() });
    const material = this.material = new THREE.MeshStandardMaterial({
      color: "#eef4ec", roughness: 0.5, alphaTest: 1, alphaToCoverage: true, bumpScale: 2, side: THREE.DoubleSide,
    });
    material.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { thick, last });
      // from top to bottom, so hidden dots cost nothing
      s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nuniform float thick, last; varying float vLayer;")
        .replace("#include <begin_vertex>", "vLayer = 1.0 - float(gl_InstanceID) / last;\nvec3 transformed = position + normal * vLayer * thick;");
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vLayer;")
        .replace("#include <map_fragment>", "diffuseColor.rgb *= mix(0.22, 1.0, step(0.99, vLayer));");
    };
    this.mesh = new THREE.Mesh(undefined, material);
    this.mesh.receiveShadow = true;
    // where letters touch ground they keep light away
    this.shade = new THREE.Mesh(undefined, new THREE.MeshBasicMaterial({ color: "#010a05", transparent: true, depthWrite: false }));
    this.shade.renderOrder = 1;
    this.mesh.renderOrder = -4; // nothing lies on a word
    for (const mesh of [this.shade, this.mesh]) {
      mesh.visible = false;
      group.add(mesh);
    }
    if (text) this.write(text);
  }

  // other words, or other lines on a phone, its caller lays our new letters down
  write(text) {
    if (text === this.text) return;
    const { material, mesh, shade, flat, em, deep, one: old } = this, { map, wide, high } = this.one = soft(text.split("\n"));
    const ny = this.ny = flat ? 1 : DOWN, nx = this.nx = flat ? 1 : Math.ceil(wide / high * ny), n = (nx + 1) * (ny + 1), index = grid(nx, ny);
    this.text = text;
    this.ys = new Float32Array(n);
    material.alphaMap = material.bumpMap = shade.material.alphaMap = map;
    old?.map.dispose();
    const [at, up] = [0, 1].map(() => new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    const uv = new THREE.BufferAttribute(new Float32Array(n * 2).map((_, i) => i % 2 ? 1 - (i >> 1) % (ny + 1) / ny : Math.floor((i >> 1) / (ny + 1)) / nx), 2);
    for (const [part, count] of [[mesh, LAYERS], [shade, 1]]) {
      const shape = new THREE.InstancedBufferGeometry();
      for (const [name, list] of Object.entries({ position: at, normal: up, uv })) shape.setAttribute(name, list);
      shape.setIndex(index);
      shape.setDrawRange(0, nx * ny * 6);
      shape.instanceCount = count;
      shape.boundingSphere = this.ball;
      part.geometry.dispose();
      part.geometry = shape;
    }
    this.shape = mesh.geometry;
    this.size(em, deep);
  }

  // em is how large letters are and deep is how thick, and fall is how far our last line lies below our first one
  size(em, deep) {
    const { long, wide, high, fall } = this.one;
    Object.assign(this, { em, deep, long: long * em, wide: wide * em, high: high * em, fall: fall * em });
    this.thick.value = deep * this.out;
  }

  // one point of our last line lies at x and z, part tells which, from 0 at its left end to 1 at its right end,
  // turn is how far this line turns from left to right, ground tells how high things are
  lay({ x, z, turn = 0, part = 0 }, ground) {
    const { nx, ny, wide, high, em, long, ys, ball, shape: { attributes: { position: at, normal: up } } } = this;
    const [c, s] = [Math.cos(turn), Math.sin(turn)], n = ny + 1, left = em * PAD + long * part, mid = (0.5 - part) * long;
    this.mid.set(x + mid * c, ground(x, z), z + mid * s);
    let low = Infinity, top = -Infinity;
    for (let k = 0, i = 0; k <= nx; k++) {
      for (let j = 0; j <= ny; j++, i++) {
        const u = k / nx * wide - left, v = (j / ny - 1) * high + em * BASE;
        const px = x + u * c - v * s, pz = z + u * s + v * c;
        const y = ys[i] = ground(px, pz);
        at.setXYZ(i, px, y, pz);
        low = Math.min(low, y);
        top = Math.max(top, y);
      }
    }
    // a ball around all letters, so nothing is drawn while these are out of view
    const u = wide / 2 - left, v = em * BASE - high / 2;
    ball.center.set(x + u * c - v * s, (low + top) / 2, z + u * s + v * c);
    ball.radius = Math.hypot(wide, high, top - low) / 2 + this.deep;
    const [du, dv] = [wide / nx, high / ny];
    for (let k = 0, i = 0; k <= nx; k++) {
      for (let j = 0; j <= ny; j++, i++) {
        const a = (ys[k < nx ? i + n : i] - ys[k ? i - n : i]) / du / (k && k < nx ? 2 : 1), b = (ys[j < ny ? i + 1 : i] - ys[j ? i - 1 : i]) / dv / (j && j < ny ? 2 : 1);
        const gx = a * c - b * s, gz = a * s + b * c, l = Math.hypot(gx, gz, 1);
        up.setXYZ(i, -gx / l, 1 / l, -gz / l);
      }
    }
    at.needsUpdate = up.needsUpdate = true;
  }

  // no more sheets than our screen can show
  fit(camera, height) {
    const { mesh: { matrixWorld: world }, deep, shape, last } = this, far = here.copy(this.mid).applyMatrix4(world).distanceTo(camera.position);
    const dots = deep * world.getMaxScaleOnAxis() * height / (2 * Math.tan(camera.fov * Math.PI / 360) * Math.max(far, 1e-4));
    shape.instanceCount = clamp(Math.ceil(dots * 1.3) + 1, 2, LAYERS);
    last.value = shape.instanceCount - 1;
  }

  // letters swell out of their ground, or sink back
  show(on, dt) {
    const grow = clamp(this.grow + (on ? dt / RISE : -dt / SINK));
    if (grow === this.grow) return;
    this.grow = grow;
    const out = this.out = 1 - (1 - grow) ** 3;
    this.thick.value = this.deep * out;
    this.material.alphaTest = 0.95 - 0.45 * out;
    this.shade.material.opacity = 0.8 * out;
    this.mesh.visible = this.shade.visible = grow > 0;
  }
}

// a soft sheet over boxes, each with a middle, a size and a top, steep is how fast it can fall beside them
export function drape(boxes, [x0, z0, w, d], step, steep) {
  const nx = Math.ceil(w / step) + 1, nz = Math.ceil(d / step) + 1, field = new Float32Array(nx * nz);
  // points of our grid that a box covers, a thin one takes its nearest point
  const covers = (mid, size, from, n) => {
    const a = (mid - size / 2 - from) / step, b = (mid + size / 2 - from) / step, thin = Math.ceil(a) > Math.floor(b), near = Math.round((a + b) / 2);
    return [Math.max(0, thin ? near : Math.ceil(a)), Math.min(n - 1, thin ? near : Math.floor(b))];
  };
  for (const [x, z, bw, bd, top] of boxes) {
    const [a, b] = covers(x, bw, x0, nx), [e, f] = covers(z, bd, z0, nz);
    for (let k = e; k <= f; k++) for (let i = a; i <= b; i++) field[k * nx + i] = Math.max(field[k * nx + i], top);
  }
  spread(field, nx, nz, steep * step);
  for (let i = 0; i < 4; i++) soften(field, nx, nz);
  return between(field, nx, nz, x0, z0, step);
}

// a high point of a grid lifts all points around it, less by one fall for each step
export function spread(field, nx, nz, fall) {
  const long = fall * Math.SQRT2;
  const pull = (i, k, di, dk, by) => {
    const a = i + di, b = k + dk;
    if (a >= 0 && b >= 0 && a < nx && b < nz) field[k * nx + i] = Math.max(field[k * nx + i], field[b * nx + a] - by);
  };
  for (const way of [1, -1]) {
    for (let k = way > 0 ? 0 : nz - 1; k >= 0 && k < nz; k += way) {
      for (let i = way > 0 ? 0 : nx - 1; i >= 0 && i < nx; i += way) {
        pull(i, k, -way, 0, fall);
        pull(i, k, 0, -way, fall);
        pull(i, k, -way, -way, long);
        pull(i, k, way, -way, long);
      }
    }
  }
}

const spare = [];
// takes corners off, each point of a grid moves towards its neighbours
export function soften(field, nx, nz) {
  if (!(spare[0]?.length >= field.length)) spare[0] = new Float32Array(field.length);
  const next = spare[0];
  for (const [dx, dz] of [[1, 0], [0, 1]]) {
    for (let k = 0, at = 0; k < nz; k++) {
      for (let i = 0; i < nx; i++, at++) {
        const a = field[Math.max(0, k - dz) * nx + Math.max(0, i - dx)], b = field[Math.min(nz - 1, k + dz) * nx + Math.min(nx - 1, i + dx)];
        next[at] = field[at] * 0.5 + (a + b) * 0.25;
      }
    }
    field.set(next.subarray(0, field.length));
  }
}

// height at any place between points of a grid
export const between = (field, nx, nz, x0, z0, step) => (x, z) => {
  const u = clamp((x - x0) / step, 0, nx - 1.001), v = clamp((z - z0) / step, 0, nz - 1.001);
  const i = Math.floor(u), k = Math.floor(v), f = u - i, g = v - k, at = k * nx + i;
  return (field[at] * (1 - f) + field[at + 1] * f) * (1 - g) + (field[at + nx] * (1 - f) + field[at + nx + 1] * f) * g;
};
