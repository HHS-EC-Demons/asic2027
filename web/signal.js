// light on wires, its shape is what a device really sent
import * as THREE from "three";
import { INPUTS, OUTPUTS, PIN } from "./board.js";
import { DIE, bond, finger } from "./chip.js";
import { TOP } from "./die.js";
import { COLUMNS } from "./story.js";

const DENSE = 24; // samples on one unit of board
const FLAT = 1, SMALL = 0.16; // how large a wave looks on board and on die

const VERTEX = `attribute vec4 way; varying vec4 vWay; varying vec2 vAt; varying float vFar;
  void main() { vWay = way; vAt = uv; vec4 p = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * p; }`;
const SHARED = `varying vec4 vWay; varying vec2 vAt; uniform sampler2D wave; uniform float head, front, back, columns, power;
  float level(float c) { return texture2D(wave, vec2((mod(c, columns) + 0.5) / ${COLUMNS}.0, (vWay.y + 0.5) / 4.0)).r; }
  float here() { return smoothstep(front, front - 1.2, vWay.x) * smoothstep(back - 1.2, back, vWay.x); }`;
const RIBBON = `${SHARED}
  void main() {
    float c = head - vWay.x * ${DENSE}.0, w = fwidth(c), on = 0.0;
    for (int i = 0; i < 5; i++) on += level(c + (float(i) - 2.0) * w * 0.3) * 0.2;
    float across = 1.0 - abs(vAt.y * 2.0 - 1.0);
    float line = smoothstep(0.0, 0.5, across);
    float a = here() * power * line;
    gl_FragColor = vec4(vec3(1.0, 0.52, 0.1) * (0.08 + on * 1.15) * a, 1.0);
  }`;
const WALL = `${SHARED}
  void main() {
    float c = head - vWay.x * ${DENSE}.0, now = level(c), y = vAt.y;
    float thick = 0.055 + fwidth(y) * 0.8, wide = 0.55 + fwidth(c);
    float line = 1.0 - smoothstep(thick * 0.6, thick, abs(y - mix(0.12, 0.88, now)));
    float jump = abs(level(c + wide * 0.5) - level(c - wide * 0.5)) * step(0.12, y) * step(y, 0.88);
    float sheet = now * step(y, 0.88) * (0.05 + 0.1 * y);
    float a = here() * power * vWay.w;
    gl_FragColor = vec4(vec3(1.0, 0.58, 0.16) * (max(line, jump) * 1.6 + sheet * 0.7) * a, 1.0);
  }`;

// points with y, plus width of light and wave size at each
function sample(points) {
  const out = [];
  let far = 0;
  for (let i = 0; i < points.length; i++) {
    const [p, width, size, wall] = points[i];
    if (!i) {
      out.push({ p, width, size, wall, far });
      continue;
    }
    const [q, w0, s0, h0] = points[i - 1];
    const long = p.distanceTo(q), n = Math.max(1, Math.ceil(long / (0.35 * s0)));
    for (let k = 1; k <= n; k++) {
      const f = k / n, s = s0 + (size - s0) * f;
      far += long / n / s;
      out.push({ p: q.clone().lerp(p, f), width: w0 + (width - w0) * f, size: s, wall: h0 + (wall - h0) * f, far });
    }
  }
  return out;
}

function strips(paths) {
  const flat = { position: [], uv: [], way: [], index: [] }, wall = { position: [], uv: [], way: [], index: [] };
  const dir = new THREE.Vector3(), side = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  paths.forEach((points, row) => {
    const line = sample(points);
    line.forEach((at, i) => {
      dir.subVectors(line[Math.min(line.length - 1, i + 1)].p, line[Math.max(0, i - 1)].p).normalize();
      side.crossVectors(up, dir).normalize().multiplyScalar(at.width / 2);
      for (const s of [-1, 1]) {
        flat.position.push(at.p.x + side.x * s, at.p.y + 0.006, at.p.z + side.z * s);
        flat.uv.push(0, (s + 1) / 2);
        flat.way.push(at.far, row, 0, 1);
        wall.position.push(at.p.x, at.p.y + 0.01 + (s + 1) / 2 * 0.42 * at.size, at.p.z);
        wall.uv.push(0, (s + 1) / 2);
        wall.way.push(at.far, row, 0, at.wall);
      }
      if (!i) return;
      for (const part of [flat, wall]) {
        const n = part.uv.length / 2;
        part.index.push(n - 4, n - 3, n - 2, n - 3, n - 1, n - 2);
      }
    });
    paths[row].far = line.at(-1).far;
  });
  return [flat, wall].map((part) => {
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.Float32BufferAttribute(part.position, 3));
    shape.setAttribute("uv", new THREE.Float32BufferAttribute(part.uv, 2));
    shape.setAttribute("way", new THREE.Float32BufferAttribute(part.way, 4));
    shape.setIndex(part.index);
    return shape;
  });
}

const v = (x, y, z) => new THREE.Vector3(x, y, z);
// one way through board, leg, gold wire and along an edge of our die to a pin of its layout
function inward(trace, i, s, port) {
  const { leg: [lx, lz], tip, pad } = finger(s < 0 ? "left" : "right", i);
  const ends = trace.map(([x, z]) => [v(x, 0.004, z), 0.2, FLAT, 1]);
  const legs = [[v(s * 3.05, 0.09, i * PIN), 0.12, FLAT, 0], [v(s * 2.86, 0.31, i * PIN), 0.12, FLAT, 0], [v(s * 2.52, 0.31, i * PIN), 0.12, FLAT, 0]];
  const gold = [[v(lx, 0.305, lz), 0.1, 0.5, 0], [v(tip[0], 0.305, tip[1]), 0.06, 0.4, 0]];
  const wire = bond(tip, pad).getPoints(14).map((p) => [p, 0.035, SMALL * 1.6, 0]);
  const edge = s * (DIE.w / 2 + 0.024 - (i + 1.5) * 0.008), back = -DIE.d / 2 - 0.024 + (i + 1.5) * 0.008, y = TOP + 0.004;
  const die = [[v(pad[0], y, pad[1]), 0.016, SMALL, 0], [v(edge, y, pad[1]), 0.01, SMALL, 0], [v(edge, y, back), 0.01, SMALL, 0],
    [v(port.x, y, back), 0.01, SMALL, 0], [v(port.x, y, port.z), 0.008, SMALL, 0]];
  return [...ends, ...legs, ...gold, ...wire, ...die];
}

export class Signals {
  constructor(group, die) {
    this.map = new THREE.DataTexture(new Uint8Array(COLUMNS * 4).fill(255), COLUMNS, 4, THREE.RedFormat);
    this.map.unpackAlignment = 1;
    this.map.minFilter = this.map.magFilter = THREE.NearestFilter;
    this.map.needsUpdate = true;
    this.shared = { wave: { value: this.map }, head: { value: 0 }, columns: { value: 64 } };
    const port = (name) => die.at(...die.die.ports[name].map((v) => v / 1000));
    const ins = INPUTS.map((trace, k) => inward(trace, k - 1.5, -1, port(`uio_in[${k}]`)));
    const outs = OUTPUTS.map((trace, k) => inward([...trace].reverse(), k - 1.5, 1, port(`uo_out[${7 - k}]`)).reverse());
    this.in = this.make(group, ins);
    this.out = this.make(group, outs);
  }

  make(group, paths) {
    const own = { front: { value: 0 }, back: { value: -10 }, power: { value: 1 } };
    const uniforms = { ...this.shared, ...own };
    const shapes = strips(paths);
    const meshes = [RIBBON, WALL].map((fragmentShader, i) => {
      const mesh = new THREE.Mesh(shapes[i], new THREE.ShaderMaterial({
        uniforms, vertexShader: VERTEX, fragmentShader, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      }));
      mesh.renderOrder = 2 + i;
      return mesh;
    });
    group.add(...meshes);
    return { ...own, meshes, far: Math.max(...paths.map((p) => p.far)) };
  }

  // wires without light need no picture
  act() {
    for (const { meshes, front, back, power, far } of [this.in, this.out]) {
      for (const mesh of meshes) mesh.visible = power.value > 0 && front.value > 0 && back.value < far + 1.2;
    }
  }

  load({ data, columns }) {
    this.map.image.data.set(data);
    this.map.needsUpdate = true;
    this.shared.columns.value = columns;
  }
}
