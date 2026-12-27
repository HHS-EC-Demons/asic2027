// one camera lens, light goes through a blur pyramid for soft focus and glow
import * as THREE from "three";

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
const FINAL = `in vec2 at; out vec4 ink;
  uniform sampler2D sharp, depth, glow, l0, l1, l2, l3;
  uniform vec2 size; uniform vec4 part; uniform float near, far, focus, open, shine, edges;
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
    c += texture(glow, at).rgb * shine;
    vec2 off = at - 0.5;
    c = film(c * 1.25 * (1.0 - dot(off, off) * 0.55));
    c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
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

  render(scene, camera, { focus, open, shine }) {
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
    const set = { near: camera.near, far: camera.far, focus, open, shine };
    for (const [k, v] of Object.entries(set)) final.uniforms[k].value = v;
    this.pass(final, null);
  }
}
