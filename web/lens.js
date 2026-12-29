// one camera lens, light goes through a blur pyramid for soft focus and glow
import * as THREE from "three";
import { hills } from "./hills.js";
import { mix } from "./shots.js";

const LEVELS = 5;
const LIGHT = { type: THREE.UnsignedInt101111Type, format: THREE.RGBFormat }; // small dots, bright colours
const WHOLE = new THREE.Vector4(1, 1, 1, 1);
const VERTEX = "out vec2 at; void main() { at = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }";
const HALF = `in vec2 at; out vec4 ink; uniform sampler2D from; uniform vec2 texel; uniform vec4 part;
  vec3 tap(float x, float y) { return min(texture(from, min(at * part.xy + texel * vec2(x, y), part.zw)).rgb, vec3(24.0)); }
  void main() {
    vec3 mid = tap(-1.0, -1.0) + tap(1.0, -1.0) + tap(-1.0, 1.0) + tap(1.0, 1.0);
    vec3 far = tap(-2.0, -2.0) + tap(2.0, -2.0) + tap(-2.0, 2.0) + tap(2.0, 2.0);
    vec3 near = tap(0.0, -2.0) + tap(0.0, 2.0) + tap(-2.0, 0.0) + tap(2.0, 0.0);
    ink = vec4(mid * 0.125 + far * 0.03125 + near * 0.0625 + tap(0.0, 0.0) * 0.125, 1.0);
  }`;
const GLOW = `in vec2 at; out vec4 ink; uniform sampler2D from, wide; uniform vec2 texel; uniform float keep;
  vec3 tap(float x, float y) { return texture(wide, at + texel * vec2(x, y)).rgb; }
  void main() {
    vec3 soft = tap(0.0, 0.0) * 4.0 + (tap(-1.0, 0.0) + tap(1.0, 0.0) + tap(0.0, -1.0) + tap(0.0, 1.0)) * 2.0
      + tap(-1.0, -1.0) + tap(1.0, -1.0) + tap(-1.0, 1.0) + tap(1.0, 1.0);
    vec3 own = texture(from, at).rgb;
    float light = max(own.r, max(own.g, own.b));
    ink = vec4(own * smoothstep(0.9, 2.4, light) + soft / 16.0 * keep, 1.0);
  }`;
// from light to what a screen shows
const SHOWN = `
  vec3 film(vec3 c) {
    c = mat3(0.59719, 0.076, 0.0284, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777) * c;
    c = (c * (c + 0.0245786) - 0.000090537) / (c * (0.983729 * c + 0.432951) + 0.238081);
    c = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602) * c;
    return clamp(c, 0.0, 1.0);
  }
  vec3 shown(vec3 c, vec2 off) {
    c = film(c * 1.25 * (1.0 - dot(off, off) * 0.55));
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  }`;
// once our page is loaded our board gets lit by grains of light, they stream out of our die, lie down and light what is below them
const FLIGHT = 4; // units our front runs on while one grain is in the air
const WAY = [-FLIGHT - 1, 22]; // from where our front starts, when no grain has left yet, to where all of our board is lit
const GRAIN = 2.6; // pixels of our window from one flying grain to its next one
const SPREAD = `
  const float FLIGHT = ${FLIGHT.toFixed(1)};
  uniform sampler2D noise, depth; uniform mat4 back; uniform vec3 eye; uniform float front, cell; uniform vec2 size; uniform vec4 part;
  // which place a dot shows, and beside our board where its ray meets a ground around it
  vec3 place(vec2 at, float d) {
    vec4 p = back * vec4(at * 2.0 - 1.0, d, 1.0);
    vec3 way = p.xyz / p.w - eye;
    return eye + (d < 0.99999 ? way : way * eye.y / max(-way.y, 1e-3));
  }
  vec3 chance(uvec3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v >> 8u) / 16777216.0;
  }
  // how far our front has to run until a first grain lies down at a place, it runs in streams and not in a ring, and how wide it is there
  vec2 due(vec3 p) {
    vec2 q = p.xz + p.y * vec2(0.35, 0.2), stream = q / (3.0 + length(q));
    float away = length(max(abs(p.xz) - vec2(1.73, 0.73), 0.0));
    float wide = texture(noise, stream * 0.5 + vec2(0.13, 0.57)).r - 0.5, fine = texture(noise, stream * 1.6 + vec2(0.71, 0.29) + wide * 0.1).g - 0.5, near = texture(noise, q * 0.13).b - 0.5;
    away *= 1.0 - 0.55 * wide - 0.3 * fine;
    return min(vec2(away + near * 1.6 * min(1.0, away * 0.3), 1.0 + away * 0.2), vec2(${(WAY[1] - 5).toFixed(1)}, 4.4)); // so all of it is over in time
  }`;
const FINAL = `in vec2 at; out vec4 ink;
  uniform sampler2D sharp, glow, l0, l1, l2, l3;
  uniform float near, far, focus, open, shine, edges, power, spread;
  const vec3 PAGE = vec3(0.0157, 0.0706, 0.0431);
  ${SPREAD}${SHOWN}
  // a dot with its weight, so a bright one never wins over its dark neighbours
  vec4 tame(vec2 p) {
    vec3 c = texture(sharp, clamp(p, 0.5 / size, part.zw)).rgb;
    float weight = 1.0 / (1.0 + dot(c, vec3(0.3, 0.6, 0.1)));
    return vec4(c * weight, weight);
  }
  float lit(vec4 dot_) { return sqrt(dot(dot_.rgb, vec3(0.3, 0.6, 0.1))); }
  // softens steps along an edge, for pictures with one sample a dot
  vec3 smoothed(vec2 p) {
    vec2 one = 1.0 / size;
    vec4 mid = tame(p), nw = tame(p - one), ne = tame(p + one * vec2(1.0, -1.0)), sw = tame(p + one * vec2(-1.0, 1.0)), se = tame(p + one);
    float m = lit(mid), a = lit(nw), b = lit(ne), c = lit(sw), d = lit(se), low = min(m, min(min(a, b), min(c, d))), high = max(m, max(max(a, b), max(c, d)));
    if (high - low < max(0.03, high * 0.1)) return mid.rgb / mid.w;
    vec2 way = vec2(c + d - a - b, a + c - b - d);
    way = clamp(way / (min(abs(way.x), abs(way.y)) + max((a + b + c + d) * 0.03, 0.008)), -6.0, 6.0) * one;
    vec4 near_ = tame(p - way / 6.0) + tame(p + way / 6.0), wide = near_ * 0.5 + (tame(p - way * 0.5) + tame(p + way * 0.5)) * 0.5;
    float all = lit(wide * 0.5);
    vec4 best = all < low || all > high ? near_ : wide;
    return best.rgb / best.w;
  }
  // smooth reading of a small picture
  vec3 smoothly(sampler2D map, float scale) {
    vec2 full = size / scale, p = at * full - 0.5, f = fract(p), i = floor(p) + 0.5;
    vec2 w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0;
    vec2 w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3, a = w0 + w1, b = w2 + w3;
    vec2 s = (i - 1.0 + w1 / a) / full, t = (i + 1.0 + w3 / b) / full;
    return (texture(map, s).rgb * a.x + texture(map, vec2(t.x, s.y)).rgb * b.x) * a.y
      + (texture(map, vec2(s.x, t.y)).rgb * a.x + texture(map, t).rgb * b.x) * b.y;
  }
  // our board while our page loads, a spot of light lies on our chip and ends before our screens, our row of lamps lights a strip of its own, legs are gold, and all else is as dark as our page
  vec3 night(vec3 c, float d) {
    vec3 p = place(at, d);
    vec2 side = abs(p.xz), row = vec2(max(side.x - 4.1, 0.0), p.z - 6.0);
    float most = max(side.x, side.y), bare = p.y < 0.02 || most > 3.46 || min(side.x, side.y) > 2.56 ? 1.0 : 0.0; // our chip itself is lit
    float spot = max(pow(1.0 - smoothstep(0.28, 1.0, length((p.xz - vec2(1.2, 1.5)) / vec2(8.2, 10.5))), 1.2), mix(0.6, 1.0, power) * exp(-dot(row, row) * 1.6));
    if (bare < 0.5 && most > 2.52) c = vec3(1.0, 0.68, 0.22) * (0.35 + dot(c, vec3(0.3, 0.6, 0.1)) * 0.9);
    return mix(c, mix(PAGE, max(c, PAGE), spot), bare);
  }
  void main() {
    vec2 own = min(at * part.xy, part.zw);
    float d = texture(depth, own).r * 2.0 - 1.0;
    float z = 2.0 * near * far / (far + near - d * (far - near));
    float blur = clamp(abs(z - focus) / z * open - 0.12, 0.0, 1.0) * 4.0;
    vec3 c = edges > 0.5 && blur < 1.0 ? smoothed(own) : texture(sharp, own).rgb;
    if (blur > 0.0) {
      vec3 a = blur < 1.0 ? c : blur < 2.0 ? smoothly(l0, 2.0) : blur < 3.0 ? smoothly(l1, 4.0) : smoothly(l2, 8.0);
      vec3 b = blur < 1.0 ? smoothly(l0, 2.0) : blur < 2.0 ? smoothly(l1, 4.0) : blur < 3.0 ? smoothly(l2, 8.0) : smoothly(l3, 16.0);
      c = mix(a, b, blur >= 4.0 ? 1.0 : fract(blur));
    }
    c = shown(c + texture(glow, at).rgb * shine, at - 0.5);
    if (d > 0.99999) c = mix(PAGE, mix(min(c, PAGE), c, smoothstep(0.6, 1.0, spread)), smoothstep(0.0, 1.0, spread)); // what lies beside our board changes as a whole, without a grain and without a glow of parts which are dark
    else if (front < 90.0) { // each dot has a moment of its own
      vec2 when = due(place(at, d));
      float past = front - when.x - chance(uvec3(gl_FragCoord.xy / cell, 7)).x * when.y, cover = smoothstep(-0.1, 0.5, past);
      vec3 warm = vec3(1.0, 0.72, 0.32) * exp(-max(past, 0.0)) * (0.1 + 0.6 * dot(c, vec3(0.3, 0.6, 0.1))) * smoothstep(${WAY[1].toFixed(1)}, ${(WAY[1] - 4).toFixed(1)}, front);
      c = mix(night(c, d), c + warm, cover);
    }
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    ink = vec4(c + (grain - 0.5) / 255.0, 1.0);
  }`;
// grains in the air, each one comes from our die's side, lifts on its way and turns from gold to what our board shows where it lies down
const FLY = `uniform sampler2D soft; uniform mat4 see; uniform float across, step_;
  flat out vec4 light; flat out float deep;
  ${SPREAD}${SHOWN}
  void main() {
    uvec2 mine = uvec2(gl_VertexID % int(across), gl_VertexID / int(across));
    vec3 any = chance(uvec3(mine, 7)), more = chance(uvec3(mine, 91));
    vec2 mid = (vec2(mine) + any.xy) * step_ / size;
    float d = texture(depth, min(mid * part.xy, part.zw)).r * 2.0 - 1.0;
    vec3 home = place(mid, d);
    vec2 when = due(home);
    float early = more.x < 0.04 ? min(when.x * 0.4, 3.0) : 0.0; // a few run ahead
    float fall = 1.0 + (front - when.x - any.z * when.y + early) / FLIGHT, left = pow(1.0 - clamp(fall, 0.0, 1.0), 2.0), swirl = left * 0.2;
    vec3 p = home;
    p.xz = mat2(cos(swirl), sin(swirl), -sin(swirl), cos(swirl)) * (p.xz - p.xz / (length(p.xz) + 0.3) * (0.8 + 3.0 * more.y) * left);
    p.y += (0.25 + 1.6 * more.z * more.z) * sin((1.0 - left) * 3.1416);
    vec4 at = see * vec4(p, 1.0), from = see * vec4(home, 1.0);
    vec3 own = shown(texture(soft, mid * part.xy).rgb, mid - 0.5);
    light = vec4(mix(vec3(1.0, 0.74, 0.36) * (0.4 + 0.8 * any.z), own, smoothstep(0.55, 1.0, fall)), smoothstep(0.0, 0.25, fall));
    deep = at.z / at.w * 0.5 + 0.5;
    gl_Position = d < 0.99999 && fall > 0.0 && fall < 1.05 && more.y < 0.6 ? at : vec4(2.0, 2.0, 2.0, 1.0);
    gl_PointSize = max(1.0, step_ * mix(0.4, 1.1, any.x) * from.w / at.w);
  }`;
const FLYING = `precision highp float; flat in vec4 light; flat in float deep; out vec4 ink;
  uniform sampler2D depth; uniform vec2 size; uniform vec4 part;
  void main() {
    float cover = light.a * (1.0 - smoothstep(0.3, 0.5, length(gl_PointCoord - 0.5)));
    if (cover < 0.02 || texture(depth, min(gl_FragCoord.xy / size * part.xy, part.zw)).r < deep - 2e-4) discard;
    ink = vec4(light.rgb * cover, cover);
  }`;

const values = (all) => Object.fromEntries(Object.entries(all).map(([k, value]) => [k, { value }]));
const pass = (fragmentShader, uniforms, more) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: VERTEX, fragmentShader, uniforms, depthTest: false, depthWrite: false, ...more });

export class Lens {
  constructor(renderer) {
    this.renderer = renderer;
    this.part = new THREE.Vector4();
    this.half = pass(HALF, values({ from: null, texel: new THREE.Vector2(), part: WHOLE }));
    this.glow = pass(GLOW, values({ from: null, wide: null, texel: new THREE.Vector2(), keep: 0.9 }));
    const both = values({ noise: hills(), depth: null, back: new THREE.Matrix4(), eye: new THREE.Vector3(), front: 0, cell: 3, size: new THREE.Vector2(), part: this.part });
    this.final = pass(FINAL, { ...both, ...values({ sharp: null, glow: null, l0: null, l1: null, l2: null, l3: null, near: 0.1, far: 100, focus: 10, open: 1, shine: 0.5, edges: 0, power: 1, spread: 1 }) });
    this.fly = pass(FLYING, { ...both, ...values({ soft: null, see: new THREE.Matrix4(), across: 1, step_: 1 }) }, { vertexShader: FLY, transparent: true, premultipliedAlpha: true });
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
    this.sheet = new THREE.Mesh(shape, this.half);
    this.grains = new THREE.Points(new THREE.BufferGeometry(), this.fly);
    this.sheet.frustumCulled = this.grains.frustumCulled = false;
    this.eye = new THREE.Camera();
    this.renew();
  }

  // pictures our light goes through, first ones and new ones once a phone took our graphics memory
  renew() {
    const make = (n) => Array.from({ length: n }, () => new THREE.WebGLRenderTarget(1, 1, { ...LIGHT, depthBuffer: false }));
    const main = this.main = new THREE.WebGLRenderTarget(1, 1, { ...LIGHT, depthTexture: new THREE.DepthTexture(1, 1) }), [down, up] = [this.down, this.up] = [make(LEVELS), make(LEVELS - 1)];
    const maps = { sharp: main.texture, depth: main.depthTexture, glow: up[0].texture, l0: down[0].texture, l1: down[1].texture, l2: down[2].texture, l3: down[3].texture };
    for (const [name, map] of Object.entries(maps)) this.final.uniforms[name].value = map;
    this.fly.uniforms.soft.value = maps.l0;
  }

  // samples for each dot, and without these our last pass smooths edges
  resize(w, h, part = 1, samples = 4) {
    if (samples !== this.main.samples) {
      this.main.samples = samples;
      this.main.dispose();
    }
    const { edges, size, cell } = this.final.uniforms;
    edges.value = samples ? 0 : 1;
    this.main.setSize(w, h);
    this.down.forEach((t, i) => t.setSize(Math.max(1, w >> (i + 1)), Math.max(1, h >> (i + 1))));
    this.up.forEach((t, i) => t.setSize(Math.max(1, w >> (i + 1)), Math.max(1, h >> (i + 1))));
    size.value.set(w, h);
    const dots = this.renderer.getPixelRatio(), { across, step_ } = this.fly.uniforms;
    cell.value = Math.max(1, Math.round(dots * 1.2));
    step_.value = dots * GRAIN;
    across.value = Math.ceil(w / step_.value);
    this.grains.geometry.setDrawRange(0, across.value * Math.ceil(h / step_.value));
    this.use(part);
  }

  // a slow computer draws our scene in one corner of its picture, so nothing has to be made anew
  use(part) {
    const { width: w, height: h, viewport } = this.main, [x, y] = [w, h].map((n) => Math.round(n * part));
    viewport.set(0, 0, x, y);
    this.part.set(x / w, y / h, (x - 0.5) / w, (y - 0.5) / h);
  }

  // makes our four shaders side by side
  ready() {
    const { renderer, sheet, grains, eye, half, glow, final, up: [soft] } = this;
    const all = [[half, soft], [glow, soft], [final, null]].map(([material, target]) => {
      sheet.material = material;
      renderer.setRenderTarget(target);
      return renderer.compileAsync(sheet, eye);
    });
    renderer.setRenderTarget(null);
    return Promise.all([...all, renderer.compileAsync(grains, eye)]);
  }

  pass(material, target) {
    this.sheet.material = material;
    this.renderer.setRenderTarget(target);
    this.renderer.render(this.sheet, this.eye);
  }

  // spread tells how far light has come from our die, from 0 to 1, where all of our board is lit, and power how much light is on before
  render(scene, camera, { focus, open, shine, spread = 1, power = 1 }) {
    const { renderer, down, up, half, glow, final, fly } = this;
    renderer.setRenderTarget(this.main);
    renderer.render(scene, camera);
    let from = this.main;
    for (const to of down) {
      half.uniforms.from.value = from.texture;
      half.uniforms.texel.value.set(1 / from.width, 1 / from.height);
      half.uniforms.part.value = from === this.main ? this.part : WHOLE;
      this.pass(half, to);
      from = to;
    }
    for (let i = up.length - 1; i >= 0; i--) {
      const wide = i === up.length - 1 ? down[LEVELS - 1] : up[i + 1];
      glow.uniforms.from.value = down[i].texture;
      glow.uniforms.wide.value = wide.texture;
      glow.uniforms.texel.value.set(1 / wide.width, 1 / wide.height);
      this.pass(glow, up[i]);
    }
    const set = { near: camera.near, far: camera.far, focus, open, shine, power, spread, front: spread < 1 ? mix(...WAY, 1 - (1 - spread ** 1.3) ** 1.8) : 100 };
    for (const [k, v] of Object.entries(set)) final.uniforms[k].value = v;
    final.uniforms.back.value.multiplyMatrices(camera.matrixWorld, camera.projectionMatrixInverse);
    final.uniforms.eye.value.copy(camera.position);
    this.pass(final, null);
    if (spread <= 0 || spread >= 1) return;
    fly.uniforms.see.value.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    renderer.autoClear = false;
    renderer.render(this.grains, this.eye);
    renderer.autoClear = true;
  }
}
