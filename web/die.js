// our real layout in 3D, every cell, wire and stored bit in its place, lit by whatever switches
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { CORNER, boxes } from "./box.js";
import { done } from "./budget.js";
import { between, soften, spread } from "./letters.js";
import { Layer } from "./sight.js";
import { STEP } from "./tile.js";
import { BLOCK, ROW, SITE, X, Y } from "./unpack.js";

export const WIDE = 3.4; // die on our board
export const TOP = 0.27;
const ACROSS = 2048; // texels in one line of a wire table
const PER = 256; // nets in one line
const CROWD = 600; // nets that switch at once until each gives half its light
const FADE = 2.5; // how fast that light goes again
const RUN = 6300 / FADE; // micrometres light comes along its wire meanwhile
const HEIGHTS = [5, 14]; // and how high above our die
const LIT = Float32Array.from({ length: 256 }, (_, v) => (7 - Math.log(Math.max(0.004, v / 255)) * RUN) / STEP); // how far it is at each brightness, in steps
const DARK = 0.05; // and when nobody sees its rest
const GOLD = "vec3(1.0, 0.58, 0.14)", EMBER = "vec3(1.0, 0.36, 0.04)";
// a round place where a close look shows real shapes, 1 inside
const HOLE = "uniform vec3 hole; float inside(vec2 um) { return clamp((hole.z - distance(um, hole.xy)) / 12.0, 0.0, 1.0); }";
// towers under a sentence and under our numbers stay low and dark, so letters stand out, each of both places has a middle and half a size
const LOW = `uniform vec4 flat_[2]; uniform vec2 low;
  float quiet(vec2 um, vec4 place, float part) { vec2 d = abs(um - place.xy) - place.zw; return 1.0 - part * (1.0 - smoothstep(0.0, 30.0, max(d.x, d.y))); }
  float full(vec2 um) { return min(quiet(um, flat_[0], low.x), quiet(um, flat_[1], low.y)); }`;
export const HITS = 3; // most numbers which shake our city at once
// a ring of towers jumps and runs away from where a number fell, a hit has a middle, its age in seconds and its power
const SHAKE = `uniform vec4 hits[${HITS}];
  float shake(vec2 um) {
    float up = 0.0;
    for (int i = 0; i < ${HITS}; i++) {
      float d = distance(um, hits[i].xy), way = (d - 60.0 - hits[i].z * 900.0) / 34.0;
      up += hits[i].w * exp(-way * way - hits[i].z * 4.5);
    }
    return up;
  }`;

// numbers a shader can look up
function table(from, across, size, format, internal) {
  const high = Math.max(1, Math.ceil(from.length / size / across));
  const data = new Uint16Array(across * high * size);
  data.set(from);
  const map = new THREE.DataTexture(data, across, high, format, THREE.UnsignedShortType);
  map.internalFormat = internal;
  map.needsUpdate = true;
  return map;
}

const WIRES = `uniform highp usampler2D ends, about;
  const vec2 UNIT = vec2(${X}, ${Y});
  void wire(uint i, out vec4 at, out uvec4 of) {
    ivec2 t = ivec2(i & ${ACROSS - 1}u, i >> ${Math.log2(ACROSS)});
    at = vec4(texelFetch(ends, t, 0)) * UNIT.xyxy;
    of = texelFetch(about, t, 0);
  }`;
const NETS = `uniform sampler2D nets;
  vec4 net(uint i) { return texelFetch(nets, ivec2(i & ${PER - 1}u, i >> ${Math.log2(PER)}), 0); }`;
// what a microscope would see, metal layers over cells
const PHOTO = `uniform sampler2D photo; uniform vec2 size;
  vec3 seen(vec2 um) {
    vec4 m = texture2D(photo, um / size);
    vec2 at = um / size;
    vec3 c = mix(vec3(0.012, 0.05, 0.042), vec3(0.03, 0.15, 0.12), m.a);
    c = mix(c, vec3(0.30, 0.16, 0.42), m.r * 0.42);
    c = mix(c, vec3(0.08, 0.42, 0.44), m.g * 0.46);
    c = mix(c, vec3(1.0, 0.66, 0.27), m.b * 0.62);
    return c * (0.75 + 0.35 * sin(at.x * 5.0 + at.y * 3.0 + vec3(0.0, 1.4, 2.6)));
  }`;

// one quad for many copies, and all of these share one list of corners
const QUAD = new THREE.PlaneGeometry(1, 1);
function quads(n) {
  const shape = new THREE.InstancedBufferGeometry().copy(QUAD);
  shape.setIndex(QUAD.index);
  shape.instanceCount = n;
  return shape;
}

// ---- one picture of all wires and cells from above, a channel for each metal and one for cells ----
const STRIPS = 8; // each is a drawing of its own
// which of n things lie in each strip, and one that lies in several is in all of these
function sorted(n, wide, low, high) {
  const first = new Uint8Array(n), last = new Uint8Array(n), many = new Uint32Array(STRIPS);
  for (let i = 0; i < n; i++) {
    first[i] = Math.max(0, (low(i) - 0.3) / wide);
    last[i] = Math.min(STRIPS - 1, (high(i) + 0.3) / wide);
    for (let s = first[i]; s <= last[i]; s++) many[s]++;
  }
  const lists = Array.from(many, (m) => new Uint32Array(m));
  many.fill(0);
  for (let i = 0; i < n; i++) for (let s = first[i]; s <= last[i]; s++) lists[s][many[s]++] = i;
  return lists;
}
class Photo {
  constructor(renderer, die, tables, across) {
    Object.assign(this, { renderer, across, down: Math.round(across * die.height / die.width), scene: new THREE.Scene(), eye: new THREE.Camera(), value: null });
    this.renew();
    this.strips = Array.from({ length: STRIPS }, () => new THREE.Group());
    this.scene.add(...this.strips);
    const size = { value: new THREE.Vector2(die.width, die.height) }, wide = die.width / STRIPS;
    const ink = (uniforms, vertexShader, fragmentShader) => new THREE.ShaderMaterial({ uniforms: { size, ...uniforms }, vertexShader, fragmentShader, depthTest: false,
      transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, side: THREE.DoubleSide });
    const add = (name, lists, each, material) => {
      for (const [s, list] of lists.entries()) {
        const mesh = new THREE.Mesh(quads(list.length / each).translate(0.5, 0.5, 0).setAttribute(name, new THREE.InstancedBufferAttribute(list, each)), material);
        mesh.frustumCulled = false;
        this.strips[s].add(mesh);
      }
    };
    const metal = ink(tables, `attribute uint seg; uniform vec2 size; varying vec4 vInk; ${WIRES}
      void main() {
        vec4 at; uvec4 of;
        wire(seg, at, of);
        vec2 low = min(at.xy, at.zw) - 0.13, high = max(at.xy, at.zw) + 0.13;
        vInk = vec4(of.y == 2u, of.y == 3u, of.y == 4u, 0.0);
        gl_Position = vec4(mix(low, high, position.xy) / size * 2.0 - 1.0, 0.0, 1.0);
      }`, "varying vec4 vInk; void main() { gl_FragColor = vInk; }");
    const { n, ends } = die.wire;
    add("seg", sorted(n, wide, (i) => Math.min(ends[i * 4], ends[i * 4 + 2]) * X, (i) => Math.max(ends[i * 4], ends[i * 4 + 2]) * X), 1, metal);
    const flat = `uniform vec2 size; attribute vec4 box; varying float vTone;
      void main() { vTone = box.z * box.w; gl_Position = vec4((box.xy + position.xy * box.zw) / size * 2.0 - 1.0, 0.0, 1.0); }`;
    const { cells, kinds } = die, places = new Float32Array(cells.n * 4);
    for (let c = 0, i = 0; c < cells.n; c++) {
      places[i++] = cells.site[c] * SITE + 0.1;
      places[i++] = cells.row[c] * ROW + 0.3;
      places[i++] = kinds[cells.kind[c]].wide * SITE - 0.2;
      places[i++] = ROW - 0.6;
    }
    const power = Float32Array.from(die.stripes.flatMap(([, wide, x, low, high]) => [x - wide / 2, low, wide, high - low]), (v) => v / 1000);
    const part = (from) => sorted(from.length / 4, wide, (i) => from[i * 4], (i) => from[i * 4] + from[i * 4 + 2]).map((list) => {
      const some = new Float32Array(list.length * 4);
      list.forEach((i, k) => some.set(from.subarray(i * 4, i * 4 + 4), k * 4));
      return some;
    });
    add("box", part(places), 4, ink({}, flat, "varying float vTone; void main() { gl_FragColor = vec4(0.0, 0.0, 0.0, 0.45 + 0.5 * fract(vTone * 7.31)); }"));
    add("box", part(power), 4, ink({}, flat, "void main() { gl_FragColor = vec4(0.0, 0.0, 1.0, 0.0); }"));
  }

  // also after a phone took our graphics memory
  renew() {
    this.target = new THREE.WebGLRenderTarget(this.across, this.down, { samples: 4, depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
    this.value = this.target.texture; // so our shaders can take all of this as a uniform
    this.value.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
  }

  // strip by strip, and with time after each if wanted, since nothing else on a screen moves while our card works on one large drawing
  async draw(rest) {
    const { renderer, target, scene, eye, across, down, strips } = this, clear = renderer.getClearColor(new THREE.Color()), alpha = renderer.getClearAlpha(), wide = Math.ceil(across / STRIPS);
    target.scissorTest = true;
    for (let s = 0; s < STRIPS; s++) {
      for (const [k, strip] of strips.entries()) strip.visible = k === s;
      target.scissor.set(s * wide, 0, wide, down);
      target.texture.generateMipmaps = s === STRIPS - 1;
      renderer.setClearColor(0, 0);
      renderer.setRenderTarget(target);
      renderer.render(scene, eye);
      renderer.setRenderTarget(null);
      renderer.setClearColor(clear, alpha);
      if (rest && !document.hidden) await done(renderer.getContext()); // a tab in our background gets time only once a second
    }
  }
}

// ---- cells, low blocks that rise where much is going on ----
const EAST = 8, NORTH = 4, PARTS = EAST * NORTH; // our city in 32 parts, so a near view draws only those it sees
const TALLEST = 112, EDGE = 16; // micrometres a tower can reach, and a cell can stand out of its part
function city(die, light) {
  const { cells, kinds, own, width, height } = die, n = cells.n, seeds = die.seeds = new Uint8Array(n);
  const part = new Uint8Array(n), many = new Uint16Array(PARTS), group = new THREE.Group();
  for (let c = 0; c < n; c++) {
    seeds[c] = Math.imul(cells.site[c] * 73 + cells.row[c] * 1031 + 7, 0x9e3779b1) >>> 24;
    const x = (cells.site[c] + kinds[cells.kind[c]].wide / 2) * SITE / width, y = (cells.row[c] + 0.5) * ROW / height;
    many[part[c] = Math.min(NORTH - 1, Math.floor(y * NORTH)) * EAST + Math.min(EAST - 1, Math.floor(x * EAST))]++;
  }
  const spots = Array.from(many, (m) => new Uint16Array(m * 4)), tints = Array.from(many, (m) => new Uint8Array(m));
  many.fill(0);
  for (let c = 0; c < n; c++) {
    const p = part[c], k = many[p]++, kind = kinds[cells.kind[c]], spot = spots[p];
    spot[k * 4] = cells.site[c];
    spot[k * 4 + 1] = cells.row[c];
    spot[k * 4 + 2] = kind.outs ? cells.firstOut[c] : cells.in[cells.firstIn[c]];
    spot[k * 4 + 3] = kind.wide | own[c] << 8;
    tints[p][k] = seeds[c];
  }
  const material = new THREE.MeshStandardMaterial({ metalness: 0.7, roughness: 0.34 });
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, light);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
      attribute uvec4 spot; attribute float seed; uniform vec3 slots[${SLOTS}], eye; uniform float rise, dim; ${NETS} ${HOLE} ${LOW} ${SHAKE} ${CORNER}
      varying vec4 vNet; varying vec3 vMe, vUm; varying vec2 vRoof;`)
      .replace("#include <beginnormal_vertex>", `
        float wide = float(spot.w & 255u);
        vec2 mid = (vec2(spot.xy) + vec2(wide * 0.5, 0.5)) * vec2(${SITE}, ${ROW});
        vec3 objectNormal, part = corner(mid, eye.xy, objectNormal);`)
      .replace("#include <begin_vertex>", `
        uint own = spot.w >> 8;
        vNet = net(spot.z);
        vMe = own < ${SLOTS}u ? slots[own] : vec3(0.0);
        float high = 1.6 + seed * 2.6 + rise * dim * full(mid) * (vNet.g * vNet.g * 60.0 + vNet.r * 7.0 + vMe.x * (2.0 + seed * seed * 13.0) + vMe.z * seed * 26.0) + shake(mid) * (0.4 + seed) * pow(full(mid), 4.0);
        float sunk = inside(mid);
        vec3 transformed = vec3((float(spot.x) + mix(0.12, wide - 0.12, part.x)) * ${SITE},
          (float(spot.y) + mix(0.06, 0.94, part.y)) * ${ROW}, part.z * high * (1.0 - sunk) - sunk);
        vUm = transformed;
        vRoof = vec2(objectNormal.z, seed);`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      ${PHOTO} ${LOW} varying vec4 vNet; varying vec3 vMe, vUm; varying vec2 vRoof; uniform float dim, gain;`)
      .replace("#include <map_fragment>", `
        float side = 1.0 - step(0.5, vRoof.x);
        diffuseColor.rgb = seen(vUm.xy) * mix(1.5, 0.5, side);`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        vec3 warm = mix(${EMBER}, ${GOLD}, vRoof.y);
        float lit = vMe.x * (0.1 + vNet.g * 0.9 + step(0.86, vRoof.y) * 0.5) * (1.0 + vMe.z * 1.4) + vNet.g * 0.5;
        totalEmissiveRadiance += (warm * (lit * mix(1.0, 0.55, side) + vNet.r * vNet.r * 2.6 * gain) * dim + vec3(1.0, 0.2, 0.04) * vMe.y * (0.5 + side)) * full(vUm.xy);`)
      .replace("#include <opaque_fragment>", "outgoingLight *= dim; // our city goes dark around a close look\n#include <opaque_fragment>");
  };
  for (const [i, spot] of spots.entries()) {
    const shape = boxes(many[i]), at = new THREE.InstancedBufferAttribute(spot, 4);
    at.gpuType = THREE.IntType;
    shape.setAttribute("spot", at);
    shape.setAttribute("seed", new THREE.InstancedBufferAttribute(tints[i], 1, true));
    shape.setDrawRange(0, shape.index.count); // all parts share one list of corners
    const [w, h] = [width / EAST, height / NORTH];
    shape.boundingSphere = new THREE.Sphere(new THREE.Vector3((i % EAST + 0.5) * w, (Math.floor(i / EAST) + 0.5) * h, TALLEST / 2), Math.hypot(w / 2 + EDGE, h / 2, TALLEST / 2));
    const mesh = new THREE.Mesh(shape, material);
    mesh.renderOrder = -1; // hides most of what lies below, so that comes later
    group.add(mesh);
  }
  return group;
}

// a box around all wires of each net, in steps of their ends, and how far its last wire is from where light starts
function around({ nets, from, wire: { ends, about } }) {
  const boxes = new Uint16Array(nets * 4), long = new Uint16Array(nets);
  for (let net = 0; net < nets; net++) {
    let x0 = 65535, y0 = 65535, x1 = 0, y1 = 0;
    for (let i = from[net] * 4; i < from[net + 1] * 4; i += 4) {
      x0 = Math.min(x0, ends[i], ends[i + 2]);
      y0 = Math.min(y0, ends[i + 1], ends[i + 3]);
      x1 = Math.max(x1, ends[i], ends[i + 2]);
      y1 = Math.max(y1, ends[i + 1], ends[i + 3]);
      long[net] = Math.max(long[net], about[i + 2]);
    }
    boxes.set([x0, y0, x1, y1], net * 4);
  }
  return { boxes, long };
}

// ---- light that runs along wires of nets that switched ----
function trails(die, light, most) {
  const shape = quads(0), list = new THREE.InstancedBufferAttribute(new Uint32Array(most), 1);
  list.setUsage(THREE.DynamicDrawUsage);
  shape.setAttribute("seg", list);
  const mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
    uniforms: light, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `attribute uint seg; uniform float pixel, k; varying vec2 vAt, vUm; varying float vFar, vGlow; ${WIRES} ${NETS}
      void main() {
        vec4 at; uvec4 of;
        wire(seg, at, of);
        vGlow = net(of.x).r;
        vec2 way = at.zw - at.xy;
        float reach = max(length(way), 0.01);
        way /= reach;
        float high = 5.0 + float(of.y) * 2.2;
        vec4 mid = modelViewMatrix * vec4((at.xy + at.zw) * 0.5, high, 1.0);
        float thick = max(0.24, -mid.z * pixel / k * 1.7) * 0.5;
        vec2 um = mix(at.xy, at.zw, position.x + 0.5) + way * thick * position.x * 2.0 + vec2(-way.y, way.x) * thick * position.y * 2.0;
        vAt = vec2(position.y * 2.0, 0.0);
        vUm = um;
        vFar = float(of.z) * ${STEP} + (position.x + 0.5) * reach;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(um, high, 1.0);
      }`,
    fragmentShader: `varying vec2 vAt, vUm; varying float vFar, vGlow; uniform float dim, gain; ${HOLE} ${LOW}
      void main() {
        float age = -log(max(vGlow, 0.004)); // 0 as a net switches, light needs time to get along its wire
        float front = age * ${RUN.toFixed(1)}, on = smoothstep(vFar - 6.0, vFar, front) * vGlow;
        float edge = 1.0 - vAt.x * vAt.x;
        gl_FragColor = vec4(mix(${EMBER}, ${GOLD}, on) * on * edge * 1.7 * gain * dim * (1.0 - inside(vUm)) * full(vUm), 1.0);
      }`,
  }));
  const { width, height } = die, middle = new THREE.Vector3(width / 2, height / 2, 0);
  shape.boundingSphere = new THREE.Sphere(middle, middle.length() + HEIGHTS[1]);
  mesh.renderOrder = 3;
  return { mesh, list, ...around(die), layer: new Layer() };
}

// ---- memories, one tile for each stored bit ----
const WAYS = 4; // words side by side in one row of a memory
function memory(block, light) {
  const [w, h] = block.size, bits = block.pins.A_DOUT.length, rows = (1 << block.pins.A_ADDR.length) / WAYS;
  const data = new Uint8Array(bits * WAYS * rows);
  const map = new THREE.DataTexture(data, bits * WAYS, rows, THREE.RedFormat);
  map.unpackAlignment = 1;
  map.needsUpdate = true;
  const row = { value: new THREE.Vector2(0, 0) }, plan = { value: new THREE.Vector4(w, h, bits * WAYS, rows) };
  const flip = { value: Number(block.turn === "FS" || block.turn === "S") };
  const material = new THREE.MeshStandardMaterial({ metalness: 0.75, roughness: 0.3 });
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, light, { stored: { value: map }, row, plan, flip });
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vUm; varying float vRoof;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvUm = position; vRoof = normal.z;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      uniform sampler2D stored; uniform vec2 row; uniform vec4 plan; uniform float flip; varying vec3 vUm; varying float vRoof;
      vec3 hue(float h) { return clamp(abs(fract(h + vec3(0.0, 0.667, 0.333)) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }`)
      .replace("#include <map_fragment>", `
        vec2 at = vUm.xy / plan.xy + 0.5;
        at.y = mix(at.y, 1.0 - at.y, flip);
        // decoders in its middle, amplifiers where its pins are
        float half_ = at.x < 0.5 ? 0.0 : 1.0, u = (at.x - half_ * 0.52) / 0.48, v = (at.y - 0.13) / 0.85;
        bool cell = u > 0.02 && u < 0.98 && v > 0.0 && v < 1.0;
        vec2 grid = vec2((u + half_) * plan.z * 0.5, v * plan.w), f = abs(fract(grid) - 0.5);
        float wide = clamp(max(fwidth(grid.x), fwidth(grid.y)) * 1.5 - 0.4, 0.0, 1.0);
        float tile = mix(step(f.x, 0.4) * step(f.y, 0.36), 0.6, wide);
        vec3 tint = mix(vec3(0.62), hue(0.44 + at.x * 0.26 + at.y * 0.12), 0.7);
        float bit = cell ? texture2D(stored, (floor(grid) + 0.5) / plan.zw).r : 0.0;
        diffuseColor.rgb = cell ? tint * (0.1 + 0.3 * tile) : tint * (0.09 + 0.1 * step(0.5, fract(at.x * plan.z * 0.5)));
        diffuseColor.rgb *= mix(0.4, 1.0, step(0.5, vRoof));`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        float read = cell ? row.y * (1.0 - smoothstep(0.5, 1.5, abs(grid.y - row.x - 0.5))) : 0.0;
        totalEmissiveRadiance += step(0.5, vRoof) * tile * ${GOLD} * (bit * (0.75 + read * 4.0) + read * 0.5);`);
  };
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, BLOCK), material);
  mesh.position.set(block.x / 1000 + w / 2, block.y / 1000 + h / 2, BLOCK / 2);
  mesh.renderOrder = -1;
  const put = (at, word) => {
    for (let b = 0; b < bits; b++) data[(at >> 2) * bits * WAYS + b * WAYS + (at & 3)] = (word >>> b & 1) * 255;
    map.needsUpdate = true;
  };
  return {
    mesh, write: put, fill: (words) => words.forEach((word, at) => put(at, word)),
    // a row lights up as our chip reads from there
    look: (at) => at >= 0 && row.value.set(at >> 2, 1),
    act: (dt) => (row.value.y *= Math.exp(-dt * 6)),
  };
}

// ---- where each thread lives, middle of its bigger half ----
function middles({ cells, own }) {
  const all = Array.from({ length: SLOTS }, () => [[], []]);
  for (let c = 0; c < cells.n; c++) {
    if (own[c] >= SLOTS) continue;
    all[own[c]][0].push(cells.site[c] * SITE);
    all[own[c]][1].push(cells.row[c] * ROW);
  }
  return all.map(([x, y]) => {
    if (!x.length) return null;
    let low = 0, high = 0, na, nb;
    for (let i = 1; i < y.length; i++) {
      if (y[i] < y[low]) low = i;
      if (y[i] > y[high]) high = i;
    }
    let [ax, ay, bx, by] = [x[low], y[low], x[high], y[high]];
    for (let round = 0; round < 12; round++) {
      let sx = 0, sy = 0, tx = 0, ty = 0;
      na = nb = 0;
      for (let i = 0; i < x.length; i++) {
        if ((x[i] - ax) ** 2 + (y[i] - ay) ** 2 > (x[i] - bx) ** 2 + (y[i] - by) ** 2) {
          tx += x[i];
          ty += y[i];
          nb++;
        } else {
          sx += x[i];
          sy += y[i];
          na++;
        }
      }
      if (na) [ax, ay] = [sx / na, sy / na];
      if (nb) [bx, by] = [tx / nb, ty / nb];
    }
    return na > nb ? [[ax, ay], [bx, by]] : [[bx, by], [ax, ay]];
  });
}

const LOWEST = 5; // micrometres, about as high as a quiet city and our memories
// a soft sheet over one part of our city, it rises and falls with towers below
export class Roof {
  constructor(die, [x, z, w, d], step = 0.03) {
    const { die: { cells, kinds, own, seeds }, k, deep } = die, nx = Math.ceil(w / step) + 1, nz = Math.ceil(d / step) + 1;
    Object.assign(this, { die, nx, nz, low: 0, fall: 0.36 * step / k, high: new Float32Array(nx * nz).fill(LOWEST), soft: new Float32Array(nx * nz), under: [] });
    for (let c = 0; c < cells.n; c++) {
      const kind = kinds[cells.kind[c]];
      const i = Math.round(((cells.site[c] + kind.wide / 2) * SITE * k - WIDE / 2 - x) / step), j = Math.round((deep / 2 - (cells.row[c] + 0.5) * ROW * k - z) / step);
      if (i >= 0 && j >= 0 && i < nx && j < nz) this.under.push([j * nx + i, kind.outs ? cells.firstOut[c] : cells.in[cells.firstIn[c]], own[c], seeds[c] / 255]);
    }
    const at = between(this.high, nx, nz, x, z, step);
    this.at = (px, pz) => TOP + at(px, pz) * k;
  }

  act(dt) {
    const { die: { glow, busy, light: { slots, dim } }, soft, high, nx, nz, fall } = this;
    soft.fill(LOWEST);
    for (const [i, net, own, seed] of this.under) {
      const me = slots.value[own];
      const tower = 1.6 + seed * 2.6 + dim.value * (1 - this.low) * (busy[net] ** 2 * 60 + glow[net] * 7 + (me ? me.x * (2 + seed * seed * 13) + me.z * seed * 26 : 0));
      if (tower > soft[i]) soft[i] = tower;
    }
    spread(soft, nx, nz, fall);
    for (let i = 0; i < 3; i++) soften(soft, nx, nz);
    const f = 1 - Math.exp(-dt * 14);
    for (let i = 0; i < high.length; i++) high[i] += (soft[i] - high[i]) * f;
  }
}
export class Die {
  constructor(renderer, die, { small, slots }) {
    this.die = die;
    this.k = WIDE / die.width;
    this.deep = die.height * this.k;
    const n = die.nets;
    this.glow = new Float32Array(n);
    this.busy = new Float32Array(n);
    this.dots = new Uint8Array(PER * Math.ceil(n / PER) * 4);
    this.nets = new THREE.DataTexture(this.dots, PER, this.dots.length / 4 / PER);
    this.nets.needsUpdate = true;
    this.live = new Uint16Array(n);
    this.lives = 0;
    this.warm = true; // something still glows
    const tables = { ends: { value: table(die.wire.ends, ACROSS, 4, THREE.RGBAIntegerFormat, "RGBA16UI") },
      about: { value: table(die.wire.about, ACROSS, 4, THREE.RGBAIntegerFormat, "RGBA16UI") } };
    this.photo = new Photo(renderer, die, tables, Math.min(small ? 2048 : 4096, renderer.capabilities.maxTextureSize));
    this.light = {
      ...tables, slots, nets: { value: this.nets }, size: { value: new THREE.Vector2(die.width, die.height) }, rise: { value: 1 },
      pixel: { value: 0.001 }, eye: { value: new THREE.Vector3() }, k: { value: this.k }, hole: { value: new THREE.Vector3(0, 0, -99) }, flat_: { value: [0, 1].map(() => new THREE.Vector4()) }, low: { value: new THREE.Vector2() },
      hits: { value: Array.from({ length: HITS }, () => new THREE.Vector4(0, 0, 9, 0)) }, dim: { value: 1 }, gain: { value: 1 },
      photo: this.photo,
    };
    this.group = new THREE.Group();
    this.group.position.set(-WIDE / 2, TOP, this.deep / 2);
    this.group.rotation.x = -Math.PI / 2;
    this.group.scale.setScalar(this.k);
    this.trails = trails(die, this.light, small ? 60000 : 160000);
    this.trails.mesh.see = (view) => this.see(view);
    this.memories = die.blocks.map((b) => memory(b, this.light));
    this.group.add(this.floor(), city(die, this.light), this.trails.mesh, ...this.memories.map((m) => m.mesh));
    this.homes = middles(die).map((m) => m && m.map(([x, y]) => this.at(x, y)));
  }

  // place on our board of a point in micrometres
  at(x, y, high = 0) {
    return new THREE.Vector3(x * this.k - WIDE / 2, TOP + high * this.k, this.deep / 2 - y * this.k);
  }

  // and a point in micrometres below a place on our board
  under({ x, z }) {
    return [(x + WIDE / 2) / this.k, (this.deep / 2 - z) / this.k];
  }

  // our city stays low in two places on our board, first below words and then below numbers, from 0 not at all to 1 flat
  hush([x, z, w, d], part, which = 0) {
    this.light.flat_.value[which].set(...this.under({ x: x + w / 2, z: z + d / 2 }), w / 2 / this.k, d / 2 / this.k);
    this.light.low.value.setComponent(which, part);
  }

  floor() {
    const { width: w, height: h } = this.die;
    const material = new THREE.MeshPhysicalMaterial({ metalness: 0.85, roughness: 0.32, iridescence: 1, iridescenceIOR: 1.9, iridescenceThicknessMaximum: 420 });
    material.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, this.light);
      s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec2 vUm;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvUm = position.xy;");
      s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>\nvarying vec2 vUm; uniform float dim; ${PHOTO} ${HOLE}`)
        .replace("#include <map_fragment>", "diffuseColor.rgb = seen(vUm) * 1.5;")
        .replace("#include <opaque_fragment>", "outgoingLight = mix(outgoingLight * dim * dim, vec3(0.004, 0.02, 0.013), inside(vUm));\n#include <opaque_fragment>");
    };
    return new THREE.Mesh(new THREE.PlaneGeometry(w, h).translate(w / 2, h / 2, 0), material);
  }

  // nets that switched on one clock
  switched(nets, from = 0, to = nets.length) {
    for (let i = from; i < to; i++) {
      const net = nets[i];
      if (this.glow[net] < DARK) this.live[this.lives++] = net;
      this.glow[net] = 1;
      this.busy[net] += (1 - this.busy[net]) * 0.1;
    }
    this.warm ||= to > from;
  }

  act(dt, height, camera) {
    const { glow, busy, dots, live, light } = this;
    light.pixel.value = 2 * Math.tan(camera.fov * Math.PI / 360) / height; // size of one pixel one step away
    this.group.worldToLocal(light.eye.value.copy(camera.position));
    for (const m of this.memories) m.act(dt);
    if (!this.warm) return;
    const fade = Math.exp(-dt * FADE), slow = Math.exp(-dt * 0.9);
    let fresh = 0, most = 0;
    for (let i = 0, j = 0; i < glow.length; i++, j += 4) {
      fresh += (glow[i] *= fade) ** 2;
      busy[i] *= slow;
      if (busy[i] > most) most = busy[i];
      dots[j] = glow[i] * 255;
      dots[j + 1] = busy[i] * 255;
    }
    this.warm = most * 255 > 0.5;
    light.gain.value = 1 / (1 + fresh / CROWD); // many lights at once share our brightness, so a busy clock never flashes
    this.nets.needsUpdate = true;
    let kept = 0;
    for (let i = 0; i < this.lives; i++) if (glow[live[i]] >= DARK) live[kept++] = live[i];
    this.lives = kept;
  }

  // wires with light on them which our camera sees, newest first, since a busy clock can bring more than fits
  see(view) {
    const { dots, live, light, trails: { mesh, list, boxes, long, layer }, die: { from, wire: { ends, about } } } = this, { array } = list, most = array.length;
    const { x, y, z } = light.hole.value, inner = Math.max(0, z - 12) ** 2, gone = (a, b) => (a * X - x) ** 2 + (b * Y - y) ** 2 < inner; // a close look hides these
    layer.aim(view, this.group, ...HEIGHTS, X, Y);
    let n = 0;
    for (let i = this.lives - 1; i >= 0 && n < most; i--) {
      const net = live[i], b = net * 4, left = boxes[b], low = boxes[b + 1], right = boxes[b + 2], high = boxes[b + 3];
      if (inner && gone(left, low) && gone(right, high) && gone(left, high) && gone(right, low)) continue;
      const sides = layer.box(left, low, right, high);
      if (sides < 0) continue;
      const lit = LIT[dots[b]], end = Math.min(from[net + 1], from[net] + most - n);
      if (!sides && !inner && long[net] <= lit) {
        for (let s = from[net]; s < end; s++) array[n++] = s;
        continue;
      }
      for (let s = from[net], k = s * 4; s < end; s++, k += 4) {
        if (about[k + 2] > lit) continue;
        const x0 = ends[k], y0 = ends[k + 1], x1 = ends[k + 2], y1 = ends[k + 3];
        if (sides && layer.box(Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1), sides) < 0) continue;
        if (inner && gone(x0, y0) && gone(x1, y1)) continue;
        array[n++] = s;
      }
    }
    mesh.visible = n > 0;
    mesh.geometry.instanceCount = n;
    list.clearUpdateRanges();
    list.addUpdateRange(0, n);
    list.needsUpdate = true;
  }
}
