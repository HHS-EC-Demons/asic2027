// a large screen fills with our drawing, ten numbers stand up in front of it, each wrong one gets knocked flat, and light of what is left flies on
import * as THREE from "three";
import { Blocks } from "./blocks.js";
import { finger } from "./chip.js";
import { HITS, TOP } from "./die.js";
import { INK, digit } from "./digits.js";
import { NONE } from "./number.js";
import { away, clamp, ease, mix, shots } from "./shots.js";
import { FLIGHT, LANDED, LEAVES, TRIP, WAIT, late, part } from "./story.js";

export const FLY = 0.8; // seconds a dot flies from its wire to its place
const SIDE = 16, RIM = 2, ALL = SIDE + RIM * 2; // dots of a drawing on each side, a rim beside these and both
const THICK = 2.4; // of a case, in its own dots
const LARGE = NONE, CASES = LARGE + 1; // our large screen comes after ten numbers
const LEAN = 0.42, FLAT = Math.PI / 2; // how far a standing case leans back, and one on its back
const FEW = 70, POWER = 150; // so many dots shine with full power, more of them share this
const NEAR = 1.5, BESIDE = 1.5; // a drawing covers dots this near, and its own dots fit this near to a number
const COVERED = 85, MISSED = 170, OFF = 255;
const LIGHT = 0.55; // of ten numbers, as much as of our drawing
const UP = 0.34, STEP = 0.03; // seconds a number takes to stand up, and until its neighbour follows
const TIP = 0.26; // seconds a wrong number falls
const MOVE = 0.6; // seconds our last number takes to its place beside our drawing
const PULL = 4.4; // how fast loose dots fall
const HOVER = 0.3, HIGH = 0.45; // light flies this far in front of its screens, and this much higher halfway
const DROP = 0.2; // seconds a dot takes to lift off, or to come down
const SWEEP = 0.4, WAY = 0.15; // our large screen gets empty in this time before its scene starts anew, and each dot takes so long
const LOOSE = 2048; // most of these at once

// where all stand, a goes to a visitor's right and b comes nearer, dot is how large one dot is,
// first our drawing alone, then behind ten numbers, then left of our last one
const WIDE = {
  alone: { a: 0.35, b: 0, dot: 0.062 }, behind: { a: 0, b: -0.05, dot: 0.058 }, left: { a: -0.64, b: -0.05, dot: 0.056 }, right: { a: 0.64, b: -0.05, dot: 0.056 },
  row: (n) => ({ a: (n - 4.5) * 0.29, b: 0.33, dot: 0.0132 }),
  low: [-1.55, 0.02, 3.1, 0.34],
};
const TALL = {
  alone: { a: 0, b: 0.85, dot: 0.062 }, behind: { a: 0, b: 0.2, dot: 0.058 }, left: { a: -0.42, b: 0.3, dot: 0.04 }, right: { a: 0.42, b: 0.3, dot: 0.04 },
  row: (n) => ({ a: (n % 5 - 2) * 0.28, b: n < 5 ? 0.64 : 0.97, dot: 0.013 }),
  low: [-1.02, -0.7, 0.72, 1.4],
};

const between = (p, q, f) => ({ a: mix(p.a, q.a, f), b: mix(p.b, q.b, f), dot: p.dot * (q.dot / p.dot) ** f });
// a case stands and turns on its back edge
const STAND = `vec3 stand(vec3 v, float lean) {
    float c = cos(lean), s = sin(lean);
    v = vec3(v.x, v.y * c + v.z * s, v.z * c - v.y * s);
    c = cos(turn); s = sin(turn);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
  }`;

// feet are places and sizes of all cases, how is a lean, a light, if our drawing lies on a number and how hot a case is
function cases(uniforms) {
  const shape = new THREE.InstancedBufferGeometry().copy(new THREE.BoxGeometry(1, 1, 1)), material = new THREE.MeshStandardMaterial({ color: "#1b2521", roughness: 0.42, metalness: 0.35 });
  shape.setAttribute("one", new THREE.InstancedBufferAttribute(Float32Array.from({ length: CASES }, (_, i) => i), 1));
  shape.instanceCount = CASES;
  shape.boundingSphere = new THREE.Sphere();
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
      attribute float one; uniform vec4 feet[${CASES}], how[${CASES}]; uniform float turn; varying vec2 vAt; varying vec4 vHow; varying float vOne, vFront; ${STAND}`)
      .replace("#include <beginnormal_vertex>", `int id = int(one + 0.5);
        vAt = uv; vOne = one; vHow = how[id]; vFront = step(0.5, normal.z);
        vec3 objectNormal = stand(normal, vHow.x);`)
      .replace("#include <begin_vertex>", `vec3 transformed = feet[id].xyz + stand((position + vec3(0.0, 0.5, 0.5)) * vec3(${ALL}.0, ${ALL}.0, ${THICK}) * feet[id].w, vHow.x);`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
        varying vec2 vAt; varying vec4 vHow; varying float vOne, vFront; uniform sampler2D dots;
        // light of our dot here, how it fits and how much of this place a dot covers
        vec3 lit() {
          vec2 grid = vec2(vAt.x, 1.0 - vAt.y) * ${ALL}.0, spot = grid - ${RIM}.0, cell = fract(spot) - 0.5;
          float small = clamp(fwidth(grid.x) * 3.0 - 0.3, 0.0, 1.0), edge = mix(0.43, 0.5, small);
          float cover = mix(1.0 - smoothstep(edge - 0.08, edge, max(abs(cell.x), abs(cell.y))), 0.92, small);
          if (min(spot.x, spot.y) < 0.0 || max(spot.x, spot.y) >= ${SIDE}.0) return vec3(0.0);
          spot = floor(spot) + 0.5;
          vec2 ink = texture2D(dots, (spot + vec2(0.0, floor(vOne + 0.5) * ${SIDE}.0)) / vec2(${SIDE}.0, ${SIDE * CASES}.0)).rg;
          return vec3(ink.r * cover, ink.g * 3.0, cover);
        }`)
      .replace("#include <color_fragment>", "diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.003, 0.008, 0.006), vFront);")
      .replace("#include <emissivemap_fragment>", `if (vFront > 0.5) {
        vec3 ink = lit(), red = vec3(5.0, 0.6, 0.12), c = vec3(4.4, 2.3, 0.55) * ink.x;
        // ink below our drawing shines, all other ink goes dim, and dots beside this ink are red
        if (vHow.z > 0.5 && ink.y > 0.5) c = ink.y < 1.5 ? c * 1.15 : ink.y < 2.5 ? c * 0.2 : red * ink.z;
        c = mix(c, red * max(ink.x, step(2.5, ink.y) * ink.z) * 2.2, vHow.w);
        totalEmissiveRadiance += c * vHow.y + vec3(0.016, 0.018, 0.015) * ink.z;
      }`);
  };
  const mesh = new THREE.Mesh(shape, material);
  mesh.visible = false;
  mesh.renderOrder = -4; // cases stand before everything else
  return mesh;
}

// how far a number has fallen by a time after its slam, it speeds up, then bounces twice
function tip(t) {
  if (t < 0) return clamp(1 + t / TIP) ** 2.4;
  const [first, next] = [t / 0.15, (t - 0.15) / 0.09];
  return 1 - (first < 1 ? 0.13 * 4 * first * (1 - first) : next < 1 ? 0.035 * 4 * next * (1 - next) : 0);
}

const power = (lit) => POWER * Math.min(1, (FEW / lit.length) ** 0.7);
const spring = (x) => 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2; // goes a little too far, then settles
const some = (n) => { const v = Math.sin(n * 127.1) * 43758.5453; return v - Math.floor(v); };
const far = ([x, y], list) => list.reduce((least, [u, v]) => Math.min(least, Math.hypot(x - u, y - v)), 99);

export class Signs {
  constructor(group, die, screen) {
    const vectors = () => Array.from({ length: CASES }, () => new THREE.Vector4());
    Object.assign(this, { die, screen, dots: new Uint8Array(CASES * SIDE * SIDE * 2), shown: [], feet: vectors(), how: vectors(), turn: { value: 0 }, large: { value: 0 } });
    this.map = new THREE.DataTexture(this.dots, SIDE, SIDE * CASES, THREE.RGFormat);
    this.map.needsUpdate = true;
    this.mesh = cases({ dots: { value: this.map }, feet: { value: this.feet }, how: { value: this.how }, turn: this.turn });
    // loose dots lean as our cases do
    this.air = new THREE.Group();
    this.loose = new Blocks(this.air, LOOSE);
    group.add(this.mesh, this.air);
  }

  face(tall) {
    this.tall = tall;
    this.places = tall ? TALL : WIDE;
    this.turn.value = tall ? -Math.PI / 2 : 0;
    const { both, screen } = shots(tall);
    this.grows = away(screen) / away(both);
    this.tip(LEAN);
  }

  // loose dots lean back as far as what these come from
  tip(lean) {
    this.air.rotation.set(-lean - Math.PI / 2, this.turn.value, 0, "YXZ");
    this.back = this.air.quaternion.clone().invert();
  }

  // a goes to a visitor's right, b comes nearer
  at(a, b, y = 0) {
    return this.tall ? new THREE.Vector3(-b, TOP + y, a) : new THREE.Vector3(a, TOP + y, b);
  }

  // one dot on a case, over says how many dots it lies in front
  spot(id, i, over = 0.5, foot = this.feet[id], lean = this.how[id].x) {
    const { w: dot } = foot, c = Math.cos(lean), s = Math.sin(lean);
    const a = (i % SIDE - 7.5) * dot, up = (ALL - RIM - 0.5 - (i >> 4)) * dot, front = (THICK + over) * dot, b = front * c - up * s;
    return this.at(a, b, up * c + front * s - TOP).add(foot);
  }

  // where a case looks to
  front(id) {
    return this.spot(id, 0, 1).sub(this.spot(id, 0, 0)).normalize();
  }

  // dots of one case, first how bright each is, then how it fits
  put(id, key, fill) {
    if (this.shown[id] === key) return;
    this.shown[id] = key;
    const from = id * SIDE * SIDE * 2;
    fill(this.dots.subarray(from, from + SIDE * SIDE * 2));
    this.map.needsUpdate = true;
  }

  // ten numbers for one drawing, a dot of a number is covered or not, and a dot of our drawing may lie beside a number
  compare({ drawing, lit }, gone) {
    const at = (i) => [i % SIDE, i >> 4], mine = lit.map(at);
    for (let k = 0; k < NONE; k++) {
      if (k !== gone) this.put(k, drawing.n, (dots) => {
        const number = digit(k, SIDE, SIDE, INK), ink = [...number.keys()].filter((i) => number[i] > 127), its = ink.map(at);
        for (let i = 0; i < SIDE * SIDE; i++) dots.set([number[i], 0], i * 2);
        for (const i of ink) dots[i * 2 + 1] = far(at(i), mine) > NEAR ? MISSED : COVERED;
        for (const i of lit) if (far(at(i), its) > BESIDE) dots[i * 2 + 1] = OFF;
      });
    }
  }

  // every case and every loose dot at one moment of our film, up is how far our large screen is out, side how far on its way behind ten numbers, open how far our lid is off,
  // goes tells that light flies on to our second screen, else all sinks again and starts anew, and ends is when a drawing has left our large screen to come in once more
  act({ up, side, open, goes, ends }, story, t) {
    this.large.value = up;
    this.tip(LEAN);
    const { die, places } = this, air = [], out = [], hits = [];
    let quiet = 0;
    for (const foot of this.feet) foot.w = 0;
    const stand = (id, { a, b, dot }, y, ...rest) => {
      const { x, y: high, z } = this.at(a, b, y);
      this.feet[id].set(x, high, z, dot);
      this.how[id].set(...rest);
      out.push(id);
    };
    if (story && up) {
      const { name, named, leave, slams, none } = story, last = none ? 0 : ease(part(t, named, named + MOVE)), sink = leave + (goes ? LEAVES : 0.1);
      const gone = part(t, sink, sink + 0.3) ** 2, back = goes ? 0 : ease(part(t, sink, sink + 0.5));
      const mine = between(between(places.alone, places.behind, side), places.left, last * side * (1 - back));
      stand(LARGE, mine, ((goes ? 1 - gone : 1) * up - 1) * mine.dot * ALL, LEAN, 1, 0, 0);
      this.arrive(air, story, t, goes, ends);
      if (t > name && open && side) {
        quiet = 0.9 * open * (1 - gone);
        this.compare(story, goes ? story.digit : null);
        const laid = t - name - LANDED, on = laid >= 0, knock = on ? Math.exp(-laid * 13) * Math.sin(laid * 24) * 0.2 : 0, flash = on ? Math.exp(-laid * 9) * 1.4 : 0;
        for (const [k, slam] of slams) {
          const since = t - slam, won = slam === Infinity, move = won ? last : 0, place = between(places.row(k), places.right, move);
          const rise = open * spring(part(t, name + k * STEP, name + k * STEP + UP)) - gone;
          if (rise <= 0) continue;
          const heat = won ? 0 : clamp(1 + (since + TIP) / 0.1); // a last glow before it falls
          const down = won ? 0 : tip(since), lean = mix(LEAN + knock, FLAT, down), light = since < 0 ? 1 + flash : Math.max(0.05, Math.exp(-since * 45));
          stand(k, place, (rise - 1) * place.dot * mix(ALL, THICK * 1.4, down) + Math.sin(move * Math.PI) * 0.2, lean, LIGHT * light, Number(on && !(won && t > named)), heat);
          if (since < 0) continue;
          this.burst(air, k, since);
          if (since < 0.8) hits.push([...die.under(this.at(place.a, place.b - place.dot * ALL * 0.5)), since, 46]);
        }
        this.split(air, story, t);
      }
    }
    if (goes) this.leave(air, story, t);
    for (const [i, hit] of die.light.hits.value.entries()) hit.set(...hits.slice(-HITS)[i] ?? [0, 0, 9, 0]);
    die.hush(places.low, quiet, 1);
    this.bound(out);
    this.loose.write(air);
    this.loose.show(air.length ? 1 : 0);
  }

  // one ball around all cases which are out, so nothing is drawn while our camera sees none of these
  bound(out) {
    const { mesh, feet } = this, ball = mesh.geometry.boundingSphere, all = out.map((id) => [this.spot(id, 119), feet[id].w * ALL * 0.75]);
    mesh.visible = out.length > 0;
    ball.center.set(0, 0, 0);
    for (const [at] of all) ball.center.addScaledVector(at, 1 / all.length);
    ball.radius = Math.max(0, ...all.map(([at, reach]) => at.distanceTo(ball.center) + reach));
  }

  loosen(air, at, size, lit, heat = 0) {
    if (air.length < LOOSE) air.push({ ...at.applyQuaternion(this.back), size, lit, heat });
  }

  // dots come from their gold wire into our large screen, whoever has landed shines there
  arrive(air, story, t, goes, ends) {
    const { lit } = story, off = (i) => (goes ? story.trip(i)[0] : ends - SWEEP - WAY + late(i) / LEAVES * SWEEP), dot = this.feet[LARGE].w, { tip: [x, z] } = finger("left", story.wire - 1.5), way = new THREE.CubicBezierCurve3(), front = this.front(LARGE);
    way.v0.set(x, 0.31, z);
    way.v1.set(x + 0.4, 1.1, this.tall ? 0.45 : z); // on a phone all go past our words
    let n = 0;
    for (const [k, i] of lit.entries()) {
      const f = 1 - (story.lands(k) - t) / FLY;
      if (f >= 1) n = k + 1;
      if (f <= 0 || f >= 1) continue;
      way.v3.copy(this.spot(LARGE, i));
      way.v2.copy(way.v3).addScaledVector(front, 0.7); // each comes from a visitor's side
      this.loosen(air, way.getPoint(f), dot * (0.5 + 0.4 * f), 1);
    }
    const here = lit.slice(0, n).filter((i) => t < off(i));
    if (!goes) for (const i of lit.slice(0, n)) { // dots lift off row after row and go out
      const f = (t - off(i)) / WAY;
      if (f >= 0 && f < 1) this.loosen(air, this.spot(LARGE, i).addScaledVector(front, HOVER * f), dot * 0.84 * (1 - f * f), power(lit) / 255);
    }
    this.put(LARGE, `${story.drawing.n} ${n} ${here.length}`, (dots) => {
      dots.fill(0);
      for (const i of here) dots[i * 2] = power(lit);
    });
  }

  // light of our drawing and of its number lifts off, flies over our board in one piece and comes down on our second screen, dot after dot
  leave(air, story, t) {
    const { leave, lit, digit: k, none } = story, { screen, places } = this, [o, x, y] = [[0, 0], [1, 0], [0, 1]].map((at) => screen.spot(...at)), wide = x.distanceTo(o);
    // as far on its way as our camera, which never rushes
    const far = this.grows ** ease(part(t, leave + WAIT, leave + WAIT + TRIP)), f = (far - 1) / (this.grows - 1), lean = mix(LEAN, Math.PI / 2 - screen.slope, f);
    const front = this.at(0, Math.cos(lean), Math.sin(lean) - TOP);
    const send = ({ a, b, dot }, dots, number) => {
      const foot = Object.assign(this.at(a, b), { w: dot });
      for (const [i, light] of dots) {
        const [up, down] = story.trip(i, number);
        if (t < up || t >= down) continue;
        const [u, v, size] = screen.dot(i, number), to = o.clone().addScaledVector(x, u).addScaledVector(o, -u).addScaledVector(y, v).addScaledVector(o, -v);
        const at = this.spot(0, i, 0.5, foot, LEAN).lerp(to, f).addScaledVector(front, HOVER * ease(part(t, up, up + DROP)) * (1 - part(t, down - DROP, down) ** 2));
        at.y += HIGH * Math.sin(f * Math.PI);
        this.loosen(air, at, 0.84 * mix(dot, size * wide, f), mix(light, number ? 0.6 : 0.8, f));
      }
    };
    this.tip(lean);
    send(none ? places.behind : places.left, lit.map((i) => [i, power(lit) / 255]));
    if (none) return;
    const number = [...digit(k, SIDE, SIDE, INK)].map((v, i) => [i, v / 255 * LIGHT]);
    send(places.right, number.filter(([, light]) => light > 0.1), true);
    this.put(k, `${k} ${number.findLastIndex(([i]) => t >= story.trip(i)[0])}`, (dots) => number.forEach(([i, light]) => dots.set([t < story.trip(i)[0] ? light / LIGHT * 255 : 0, 0], i * 2)));
  }

  // ten copies of our drawing leave at once, one for each number, each shrinks first so nobody sees these cross
  split(air, story, t) {
    const f = part(t, story.name + LANDED - FLIGHT, story.name + LANDED);
    if (f <= 0 || f >= 1) return;
    const mid = (id) => this.spot(id, 119).lerp(this.spot(id, 136), 0.5), front = this.front(LARGE), { w: dot } = this.feet[LARGE];
    const [right, down] = [1, SIDE].map((i) => this.spot(LARGE, i).sub(this.spot(LARGE, 0)).divideScalar(dot)), way = new THREE.CubicBezierCurve3();
    way.v0.copy(mid(LARGE));
    way.v1.copy(way.v0).addScaledVector(front, 0.35);
    for (const k of story.slams.keys()) {
      const size = dot * (this.feet[k].w / dot) ** (1 - (1 - f) ** 3);
      way.v3.copy(mid(k));
      way.v2.copy(way.v3).addScaledVector(front, 0.5);
      const at = way.getPoint(ease(f));
      for (const i of story.lit) this.loosen(air, at.clone().addScaledVector(right, (i % SIDE - 7.5) * size).addScaledVector(down, ((i >> 4) - 7.5) * size), size * 0.9, 0.6 + 0.4 * f);
    }
  }

  // a slam throws all dots off a number, and each goes out where it lands
  burst(air, k, t) {
    if (t > 0.75) return;
    const from = k * SIDE * SIDE * 2, { w: dot } = this.feet[k];
    for (let i = 0; i < SIDE * SIDE; i++) {
      if (!this.dots[from + i * 2 + 1]) continue;
      const [p, q, r] = [0, 0.3, 0.7].map((v) => some(i + k * 300 + v)), v = 0.35 + 0.85 * r * r + 0.2 * p, down = 2 * v / PULL, age = Math.min(t, down);
      const small = 1 - part(t, down, down + 0.12), [u, w] = [i % SIDE, i >> 4].map((n) => (n - 7.5) / 8 * 0.22);
      if (!small) continue;
      const at = this.spot(k, i).add(this.at((u + (p - 0.5) * 0.3) * age, (w + (q - 0.5) * 0.3) * age, v * age - PULL * age * age / 2 - TOP));
      this.loosen(air, at, dot * 1.05 * small, 1 - 0.7 * part(t, 0.1, down), 1);
    }
  }
}
