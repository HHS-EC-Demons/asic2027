// one camera lens, light goes through a blur pyramid for soft focus and glow
import * as THREE from "three";
import { paper } from "./paper.js";
import { clamp, mix } from "./shots.js";

const LEVELS = 5;
const START = -0.8; // paint begins below our die, so none of it shows while our page loads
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
const FINAL = `in vec2 at; out vec4 ink;
  const float START = ${START.toFixed(1)};
  uniform sampler2D sharp, depth, glow, l0, l1, l2, l3;
  uniform vec2 size; uniform vec4 part; uniform float near, far, focus, open, shine, edges;
  uniform sampler2D noise; uniform mat4 back; uniform vec3 eye, wash; uniform float power;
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
  vec3 film(vec3 c) {
    c = mat3(0.59719, 0.076, 0.0284, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777) * c;
    c = (c * (c + 0.0245786) - 0.000090537) / (c * (0.983729 * c + 0.432951) + 0.238081);
    c = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602) * c;
    return clamp(c, 0.0, 1.0);
  }
  // which place a dot shows, and beside our board where its ray meets a ground around it
  vec3 place(float d) {
    vec4 p = back * vec4(at * 2.0 - 1.0, d, 1.0);
    vec3 way = p.xyz / p.w - eye;
    return eye + (d < 0.99999 ? way : way * eye.y / max(-way.y, 1e-3));
  }
  // how deep a place lies in a layer of paint whose front has come so far, an edge of water wanders
  float deep(vec2 q, float away, float front, vec2 own) {
    vec4 wide = texture(noise, q * 0.031 + own), mid_ = texture(noise, q * 0.12 + own.yx + wide.xy * 0.1), fine = texture(noise, q * 0.55 - own);
    return front - away - ((wide.r - 0.5) * 7.0 + (mid_.g - 0.5) * 2.4 + (fine.b - 0.5) * 0.5) * min(1.0, away * 0.2 + 0.15);
  }
  // from light to what a screen shows
  vec3 shown(vec3 c) {
    vec2 off = at - 0.5;
    c = film(c * 1.25 * (1.0 - dot(off, off) * 0.55));
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  }
  // drops fall this far ahead of a front, at most one in each square
  float drops(vec2 q, float ahead, float reach) {
    vec2 one = q / 1.5, spot = floor(one);
    vec4 any = texelFetch(noise, ivec2(spot * vec2(37.0, 53.0)) & 127, 0);
    float size_ = 0.03 + 0.22 * any.a * any.a * any.a, away = length(one - spot - 0.3 - any.xy * 0.4) - size_;
    return any.z > 0.45 && ahead > -reach * any.x - 0.2 ? (1.0 - smoothstep(-0.02, 0.02, away)) * (0.55 + 0.6 * smoothstep(-0.09, 0.0, away)) : 0.0;
  }
  void main() {
    vec2 own = min(at * part.xy, part.zw);
    float d = texture(depth, own).r * 2.0 - 1.0;
    float z = 2.0 * near * far / (far + near - d * (far - near));
    float blur = clamp(abs(z - focus) / z * open - 0.12, 0.0, 1.0) * 4.0;
    // our picture comes in three layers of paint, a pale one, one without details and a sharp one
    bool wet = wash.z < 40.0;
    vec2 q; vec3 p_, in_; float away, bare, air, night;
    if (wet) {
      p_ = place(d);
      q = p_.xz + p_.y * vec2(0.35, 0.2); // so paint on a wall is more than stripes
      away = length(max(abs(p_.xz) - vec2(1.73, 0.73), 0.0));
      in_ = vec3(deep(q, away, wash.x, vec2(0.13, 0.57)), deep(q, away, wash.y, vec2(0.71, 0.29)), deep(q, away, wash.z, vec2(0.37, 0.83)));
      vec2 side = abs(p_.xz); // our chip itself is there from our start
      bare = p_.y < 0.02 || max(side.x, side.y) > 3.46 || min(side.x, side.y) > 2.56 ? 1.0 : 0.0;
      air = d < 0.99999 ? 1.0 : 1.0 - smoothstep(0.0, 2.5, length(max(side - vec2(16.0, 10.0), 0.0))); // little paint falls beside our board
      blur = max(blur, bare * smoothstep(0.0, 0.3, in_.x) * (in_.z > 0.0 ? 2.0 - in_.z : 2.0 + clamp(1.0 - in_.y * 0.25, 0.0, 1.0) * 2.0));
      // until paint comes a spot of light lies on our chip, and our row of lamps lights a strip of its own
      vec2 row = vec2(max(side.x - 4.1, 0.0), p_.z - 6.0);
      night = air * max(pow(1.0 - smoothstep(0.1, 1.0, length(p_.xz - vec2(0.0, 1.5)) / 9.5), 1.3), mix(0.6, 1.0, power) * exp(-dot(row, row) * 2.2));
    }
    vec3 c = edges > 0.5 && blur < 1.0 ? smoothed(own) : texture(sharp, own).rgb;
    if (blur > 0.0) {
      vec3 a = blur < 1.0 ? c : blur < 2.0 ? smoothly(l0, 2.0) : blur < 3.0 ? smoothly(l1, 4.0) : smoothly(l2, 8.0);
      vec3 b = blur < 1.0 ? smoothly(l0, 2.0) : blur < 2.0 ? smoothly(l1, 4.0) : blur < 3.0 ? smoothly(l2, 8.0) : smoothly(l3, 16.0);
      c = mix(a, b, blur >= 4.0 ? 1.0 : fract(blur));
    }
    c += texture(glow, at).rgb * shine;
    c = shown(c);
    if (wet) {
      // colours stream out of our die, each on a way of its own, and run into each other
      vec4 pool = texture(noise, q * 0.16 + 0.2), tooth = texture(noise, q * 0.7);
      vec2 stream = q * vec2(1.0, 1.4) + (pool.ga - 0.5) * vec2(3.0, 2.0);
      vec4 flow = texture(noise, stream / (4.0 + length(stream)) * 0.45 + vec2(0.8, 0.35)); // here all three colours meet on our die
      vec3 pigment = mix(vec3(0.50, 0.26, 0.95), vec3(0.06, 0.74, 0.70), smoothstep(0.4, 0.6, flow.g));
      pigment = mix(pigment, vec3(1.0, 0.66, 0.18), smoothstep(0.54, 0.7, flow.r));
      pigment = mix(pigment, vec3(0.10, 0.60, 0.32), 0.85 * smoothstep(4.0, 14.0, away + (pool.b - 0.5) * 7.0));
      vec3 on = smoothstep(vec3(0.0), vec3(0.08), in_), rim = exp(-max(in_, 0.0) * 4.0) * on; // water leaves most colour at its edge
      float tide = exp(-abs(in_.x - 1.4 - pool.r * 2.5) * 9.0) + 0.7 * exp(-abs(in_.x - 4.0 - pool.g * 4.0) * 7.0); // and where it stood before
      float young = 1.0 - smoothstep(4.0, 12.0, wash.x), source = away > 0.0 ? 0.0 : young;
      float dense = 0.2 + 0.44 * pool.b + 0.45 * rim.x + 0.16 * tide + (tooth.a - 0.5) * 0.14;
      // legs of our chip are gold while our page loads
      float light = dot(c, vec3(0.3, 0.6, 0.1));
      if (bare < 0.5 && max(abs(p_.x), abs(p_.z)) > 2.52) c = mix(c, vec3(1.0, 0.68, 0.22) * (0.35 + light * 0.9), young * power);
      // beyond this light all is as dark as our page while it loads, then as air around our board
      vec3 dark = mix(shown(vec3(0.00121, 0.00605, 0.00335)), vec3(0.0157, 0.0706, 0.0431), young), none = mix(c, mix(dark, c, night), bare);
      dark = mix(c, dark, bare);
      float new_ = wash.x - START, over = bare > 0.5 ? 1.0 : 0.4 * smoothstep(0.0, 0.8, new_ * 2.0 - away + (pool.b - 0.5) * 1.5); // paint has to get over our chip first
      vec3 pale = mix(none, dark * (1.0 - dense * 0.5) + pigment * (dense + source * 0.5), air * max(over, source));
      vec3 full = max(mix(vec3(light), c, 1.3), 0.0) * (0.92 + (tooth.a - 0.5) * 0.3) + pigment * (0.05 + 0.10 * pool.b + 0.42 * rim.y) * air * bare;
      none = mix(none, pigment, drops(p_.xz, in_.x, min(4.0, new_ * 2.0)) * bare * air * 0.75);
      c = mix(mix(mix(none, pale, on.x), full, on.y), c + pigment * 0.3 * rim.z * air * bare, on.z);
    }
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    ink = vec4(c + (grain - 0.5) / 255.0, 1.0);
  }`;

const pass = (fragmentShader, uniforms) => new THREE.ShaderMaterial({
  glslVersion: THREE.GLSL3, vertexShader: VERTEX, fragmentShader, depthTest: false, depthWrite: false,
  uniforms: Object.fromEntries(Object.entries(uniforms).map(([k, value]) => [k, { value }])),
});

export class Lens {
  constructor(renderer) {
    this.renderer = renderer;
    this.part = new THREE.Vector4();
    this.half = pass(HALF, { from: null, texel: new THREE.Vector2(), part: WHOLE });
    this.glow = pass(GLOW, { from: null, wide: null, texel: new THREE.Vector2(), keep: 0.9 });
    this.final = pass(FINAL, {
      sharp: null, depth: null, glow: null, l0: null, l1: null, l2: null, l3: null,
      size: new THREE.Vector2(), part: this.part, near: 0.1, far: 100, focus: 10, open: 1, shine: 0.5, edges: 0,
      noise: paper(), back: new THREE.Matrix4(), eye: new THREE.Vector3(), wash: new THREE.Vector3(), power: 1,
    });
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
    this.sheet = new THREE.Mesh(shape, this.half);
    this.sheet.frustumCulled = false;
    this.eye = new THREE.Camera();
    this.renew();
  }

  // pictures our light goes through, first ones and new ones once a phone took our graphics memory
  renew() {
    const make = (n) => Array.from({ length: n }, () => new THREE.WebGLRenderTarget(1, 1, { ...LIGHT, depthBuffer: false }));
    const main = this.main = new THREE.WebGLRenderTarget(1, 1, { ...LIGHT, depthTexture: new THREE.DepthTexture(1, 1) }), [down, up] = [this.down, this.up] = [make(LEVELS), make(LEVELS - 1)];
    const maps = { sharp: main.texture, depth: main.depthTexture, glow: up[0].texture, l0: down[0].texture, l1: down[1].texture, l2: down[2].texture, l3: down[3].texture };
    for (const [name, map] of Object.entries(maps)) this.final.uniforms[name].value = map;
  }

  // samples for each dot, and without these our last pass smooths edges
  resize(w, h, part = 1, samples = 4) {
    if (samples !== this.main.samples) {
      this.main.samples = samples;
      this.main.dispose();
    }
    this.final.uniforms.edges.value = samples ? 0 : 1;
    this.main.setSize(w, h);
    this.down.forEach((t, i) => t.setSize(Math.max(1, w >> (i + 1)), Math.max(1, h >> (i + 1))));
    this.up.forEach((t, i) => t.setSize(Math.max(1, w >> (i + 1)), Math.max(1, h >> (i + 1))));
    this.final.uniforms.size.value.set(w, h);
    this.use(part);
  }

  // a slow computer draws our scene in one corner of its picture, so nothing has to be made anew
  use(part) {
    const { width: w, height: h, viewport } = this.main, [x, y] = [w, h].map((n) => Math.round(n * part));
    viewport.set(0, 0, x, y);
    this.part.set(x / w, y / h, (x - 0.5) / w, (y - 0.5) / h);
  }

  // makes our three shaders side by side
  ready() {
    const { renderer, sheet, eye, half, glow, final, up: [soft] } = this;
    const all = [[half, soft], [glow, soft], [final, null]].map(([material, target]) => {
      sheet.material = material;
      renderer.setRenderTarget(target);
      return renderer.compileAsync(sheet, eye);
    });
    renderer.setRenderTarget(null);
    return Promise.all(all);
  }

  pass(material, target) {
    this.sheet.material = material;
    this.renderer.setRenderTarget(target);
    this.renderer.render(this.sheet, this.eye);
  }

  // wet tells how far paint has run over our picture, from 0 to 1, where all of it is there, and power how much light is on before
  render(scene, camera, { focus, open, shine, wet = 1, power = 1 }) {
    const { renderer, down, up, half, glow, final } = this;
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
    const set = { near: camera.near, far: camera.far, focus, open, shine, power };
    for (const [k, v] of Object.entries(set)) final.uniforms[k].value = v;
    const { back, eye, wash } = final.uniforms, run = (from, late, pace, by = 1.5) => mix(from, 24, 1 - (1 - clamp((wet - late) * pace)) ** by);
    back.value.multiplyMatrices(camera.matrixWorld, camera.projectionMatrixInverse);
    eye.value.copy(camera.position);
    if (wet < 1) wash.value.set(run(START, 0, 1.25, 1.8), run(START, 0.05, 1.14), run(-3, 0.12, 1.136));
    else wash.value.setScalar(100);
    this.pass(final, null);
  }
}
