// our board stands in depth while a page loads, our night picture lies on a net which knows how high each place is, so a camera can move around it,
// our chip and our lamps have light from our start, and grains of gold lie down on what is here by now, from our chip outwards, and light it
import { RAD, clamp, ease, lens, mix } from "./shots.js";

const HIGH = 2; // units, height of a white dot in our picture's lowest strip, test/still.mjs draws it
const NET = 6; // dots of our picture from one knot of our net to its next one
const STEPS = 32; // moments of our way we keep, so a grain falls for its own time, however long a file takes
const FALL = 0.8; // seconds of a longest fall
const RATE = 1.5; // our whole way takes no less than 1 / RATE seconds
const LAND = 0.22; // but once all is here, whatever still hangs in our air lies after so many
const LAST = 1.3; // and as many would go by without this hurry
const LEAVE = 0.66; // seconds until our last grain is gone, once a page without 3D is open
const FLY = 0.24; // each one flies for such a part of this
const WIDE = { reach: 9, sway: 0.17, near: 0.07, many: 150000 }, TALL = { reach: 8, sway: 0.11, near: 0, many: 90000 }; // how far our light gets, how far our camera turns, in radians, and comes nearer, and how many grains there are
const TILT = 0.045;
const DEEP = 0.045; // depth of our solid word, as a part of its height
const PAGE = [0.0157, 0.0706, 0.0431]; // how dark our page is

// place is where a spot of our picture lies in our world, and own is light of our chip and our lamps, which runs out softly around both, base.css has about these shapes,
// due is how far our way has to come until a place gets lit, from our chip outwards, and each lamp lights what lies around it, since counts seconds from then on,
// shown puts both layers of our picture together, one without any lamp on and one with what light changes
const WORLD = `#version 300 es
  precision highp float;
  uniform sampler2D sheet; uniform vec4 box, size; uniform vec3 eye, now, page; uniform mat3 first, turned;
  uniform float reached[${STEPS + 1}], time, here, shine, lit, way, reach;
  vec3 place(vec2 spot) {
    float high = textureLod(sheet, vec2(spot.x / 3.0, (6.0 + spot.y) / 7.0), 0.0).r;
    vec3 ray = first * vec3((box.xy + spot * box.zw) * vec2(1.0, -1.0) * size.x, 1.0);
    return eye + ray * (high * high * ${HIGH.toFixed(1)} - eye.y) / ray.y;
  }
  vec4 seen(vec3 p) {
    vec3 d = (p - now) * turned;
    return vec4(d.xy * size.zw, (d.z * 84.0 - 640.0) / 76.0, d.z);
  }
  float row(vec3 p) { return length(vec2(max(abs(p.x) - 4.1, 0.0), p.z - 6.0)); }
  float own(vec3 p) { return 1.0 - smoothstep(3.9, 5.7, length(p.xz)) * smoothstep(0.1, 1.1, row(p)); }
  float lamps(vec3 p) { return smoothstep(-0.28, 0.28, lit - p.x * way); }
  float due(vec3 p) {
    float a = atan(p.z, p.x), away = max(length(p.xz) - 3.7, 0.0);
    float when = 0.86 * pow(min(away / reach, 1.0), 0.7) + min(away * 0.4, 1.0) * (0.06 * sin(a * 3.0 + 1.0) + 0.04 * sin(a * 5.0 + 2.3) + 0.03 * sin(a * 11.0 + away));
    return min(when, (p.x * way + 4.34) / 9.6 - 0.04 + row(p) * 0.16);
  }
  float since(float when) {
    float k = clamp(when, 0.0, 0.999) * ${STEPS}.0;
    return time - mix(reached[int(k)], reached[int(k) + 1], fract(k));
  }
  vec3 shown(vec2 spot, float on) {
    vec4 lamp = texture(sheet, vec2(spot.x, (spot.y + 1.0) * 3.0 / 7.0)) * on;
    return texture(sheet, vec2(spot.x, spot.y * 3.0 / 7.0)).rgb * (1.0 - lamp.a) + lamp.rgb;
  }`;
// our picture lies flat on each mesh, so at rest it looks as it is
const KNOT = `${WORLD}
  uniform ivec2 knots; uniform float sweep, glide;
  out vec2 at; out vec3 light;
  void main() {
    at = vec2(gl_VertexID >> 1, gl_InstanceID + (gl_VertexID & 1)) / vec2(knots - 1);
    vec3 p = place(at);
    vec4 spot = seen(p);
    vec2 rim = min(at, 1.0 - at) / 0.09;
    float s = dot(p.xz, vec2(0.94, 0.33)) - sweep;
    light = vec3(lamps(p), clamp(min(rim.x, rim.y), 0.0, 1.0) * max(own(p), smoothstep(0.0, 0.14, shine * 1.14 - due(p))) * mix(0.72, 1.0, here), 1.6 * glide * exp(-s * s * 0.8));
    gl_Position = vec4(spot.xyz / spot.w, 1.0);
  }`;
// our picture is packed, so bare dark comes a step too dark out of it, and it is too coarse for more light where it is dark, while a bright place stays as bright
const MESH = `${WORLD}
  in vec2 at; in vec3 light;
  out vec4 ink;
  void main() {
    vec3 c = shown(at, light.x);
    c += clamp(page - c, 0.0, 0.01);
    float most = max(c.r, max(c.g, c.b)), more = light.z * smoothstep(0.08, 0.3, most);
    ink = vec4(mix(page, c * (1.0 + more) / (1.0 + more * most), light.y), 1.0);
  }`;
const CHANCE = `
  vec3 chance(uvec3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v >> 8u) / 16777216.0;
  }`;
// until it falls, a grain drifts around our chip, higher than its place, and few lie where it is dark
const GRAIN = `${WORLD}${CHANCE}
  flat out vec3 tint;
  void main() {
    vec3 any = chance(uvec3(gl_VertexID, 7, 3)), more = chance(uvec3(gl_VertexID, 91, 5));
    vec2 spot = chance(uvec3(gl_VertexID, 29, 11)).xy, rim = min(spot, 1.0 - spot) / 0.09;
    vec3 home = place(spot), c = shown(spot, lamps(home)), apart = abs(c - page);
    float long_ = mix(${(FALL * 0.6).toFixed(2)}, ${FALL.toFixed(2)}, any.y), fall = clamp(since(due(home) + (any.x - 0.5) * 0.16) / long_, 0.0, 1.0), loose = pow(1.0 - fall, 3.0);
    float swirl = loose * (0.1 + 0.22 * any.z + 0.03 * sin(time * 0.6 + any.x * 6.3));
    vec3 p = home;
    p.xz = mat2(cos(swirl), sin(swirl), -sin(swirl), cos(swirl)) * p.xz * (1.0 + loose * 0.14 * more.y);
    p.y += loose * (0.3 + 2.4 * any.y * any.y + 0.16 * sin(time * 0.8 + any.z * 6.3));
    gl_Position = seen(p);
    float dust = step(more.x, mix(0.5, 0.15, smoothstep(3.0, 9.0, length(home.xz)))) * mix(0.5, 1.6, more.z * more.z) * smoothstep(0.0, 0.8, time), large = mix(dust, 1.5, smoothstep(0.0, 0.7, fall));
    float gold = (1.0 - smoothstep(0.5, 1.0, fall)) * (0.3 + 0.7 * more.y);
    tint = (c * (1.0 - gold * 0.8) + vec3(1.0, 0.74, 0.36) * gold * mix(0.6, 0.9, smoothstep(0.0, 0.3, fall))) * (1.0 - smoothstep(0.85, 1.0, fall));
    gl_PointSize = max(size.y * seen(home).w / gl_Position.w * large, 1.0);
    if (fall >= 1.0 || large < 0.02 || own(home) > more.y || max(apart.r, max(apart.g, apart.b)) * min(1.0, min(rim.x, rim.y)) < mix(0.012, 0.15, any.y)) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  }`;
const DOT = `#version 300 es
  precision highp float;
  flat in vec3 tint;
  out vec4 ink;
  void main() { ink = vec4(tint, max(tint.r, tint.b)) * (1.0 - smoothstep(0.35, 0.5, length(gl_PointCoord - 0.5))); }`;
// a page without 3D shows behind our board at last, light runs from our die to our farthest corner and takes all on its way along, grain by grain,
// due is how much of our time is over when it comes to a dot, it starts fast and slows down
const FRONT = `#version 300 es
  precision highp float;
  uniform vec4 die; uniform vec2 window_; uniform float gone;${CHANCE}
  float due(vec2 p) { return ${(1 - FLY).toFixed(2)} * (1.0 - pow(1.0 - min(length((p - die.xy) * vec2(1.0, 1.5)) / die.z, 1.0), 0.55)); }`;
const ALL = `#version 300 es
  void main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }`;
const HOLE = `${FRONT}
  out vec4 ink;
  void main() {
    uvec2 cell = uvec2(gl_FragCoord.xy / die.w);
    ink = vec4(step(gone, due(vec2(cell) * die.w) + chance(uvec3(cell, 1)).x * 0.08));
  }`;
const SPARK = `${FRONT}
  flat out vec3 tint;
  void main() {
    vec3 any = chance(uvec3(gl_VertexID, 5, 9)), more = chance(uvec3(gl_VertexID, 3, 8));
    vec2 home = any.xy * window_;
    float age = clamp((gone - due(home) - more.x * 0.06) / ${FLY.toFixed(2)} / mix(1.0, 0.4, more.x), 0.0, 1.0), far = age * (2.0 - age) * die.w;
    vec2 p = home + (normalize(home - die.xy) * 36.0 + vec2(0.0, 24.0)) * any.z * far;
    tint = vec3(1.0, 0.74, 0.36) * mix(0.35, 1.0, more.y);
    gl_Position = vec4(p / window_ * 2.0 - 1.0, 0.0, 1.0);
    gl_PointSize = die.w * mix(0.9, 2.4, more.z * more.z) * (1.0 - age * age);
    if (age <= 0.0 || age >= 1.0) gl_Position.x = 9.0;
  }`;
// our word is a stack of sheets, it stays at its place and turns with our board
const STAND = `#version 300 es
  precision highp float;
  uniform vec3 rest, along, front, shape; uniform float up, sheets; uniform mat3 turned; uniform vec4 size;
  out vec2 at; flat out float deep;
  void main() {
    vec2 c = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    deep = float(gl_InstanceID) / (sheets - 1.0);
    at = vec2(c.x, 1.0 - c.y);
    vec3 d = rest + (along * (c.x - 0.5) * shape.x + vec3(0.0, c.y * shape.y * up, 0.0) - front * (1.0 - deep) * shape.z) * turned;
    gl_Position = vec4(d.xy * size.zw, 0.0, d.z);
  }`;
const LETTER = `#version 300 es
  precision highp float;
  uniform sampler2D sheet;
  in vec2 at; flat in float deep;
  out vec4 ink;
  void main() { ink = vec4(deep > 0.99 ? vec3(0.933, 0.957, 0.925) : mix(vec3(0.04, 0.15, 0.09), vec3(0.12, 0.33, 0.21), deep), 1.0) * texture(sheet, at).a; }`;

const unit = (v) => { const l = Math.hypot(...v); return v.map((n) => n / l); };
const cross = ([a, b, c], [d, e, f]) => [b * f - c * e, c * d - a * f, a * e - b * d];
// a camera's own sides, right, up and forward, column after column
function sides(from, to) {
  const way = unit(to.map((v, i) => v - from[i])), side = unit([-way[2], 0, way[0]]);
  return [...side, ...cross(side, way), ...way];
}

export class Grains {
  // view is a page's first camera, with a box where our picture lies and a foot where our word stands, both in parts of a window's height from its middle on
  constructor(canvas, { word, view, tall, leaves }) {
    Object.assign(this, { view, tall, bare: 0, time: 0, clock: 0, share: 0, here: 0, shine: 0, late: 0, over: 0, gone: -Infinity, reached: new Float32Array(STEPS + 1).fill(1e3) });
    this.reached[0] = -9;
    const gl = this.gl = canvas.getContext("webgl2", { antialias: false });
    [this.net, this.cloud, this.stand] = [[KNOT, MESH], [GRAIN, DOT], [STAND, LETTER]].map((texts) => this.program(texts));
    this.word = this.picture(word);
    // our word stands upright and looks at our first camera, there as large as our page writes it
    const { from, to, fov, foot: [x, y], high } = view, first = sides(from, to), k = this.k = 2 * Math.tan(fov * RAD / 2), at = [0, 1, 2].map((i) => first[i] * x * k - first[3 + i] * y * k + first[6 + i]), far = this.far = from[1] / -at[1];
    const flat = Math.hypot(first[6], first[8]), tall_ = high * k * far / (flat - (high - y) * k * first[7]);
    this.rest = [x * k * far, -y * k * far, far];
    this.along = first.slice(0, 3);
    this.front = [-first[6] / flat, 0, -first[8] / flat];
    this.shape = [word.width / word.height * high * k * far, tall_, tall_ * DEEP];
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    if (leaves) this.light();
  }

  // our night picture takes a while to read, so it comes last
  lay(sheet) {
    this.knots = [sheet.width, sheet.height * 3 / 7].map((n) => Math.ceil(n / NET) + 1);
    this.sheet = this.picture(sheet);
  }

  // light which takes our board away at last
  light() {
    [this.hole, this.sparks] = [[ALL, HOLE], [SPARK, DOT]].map((texts) => this.program(texts));
  }

  // our graphics card compiles on its own, so only a first use may have to stop for this
  program(texts) {
    const { gl } = this, program = gl.createProgram();
    for (const [i, text] of texts.entries()) {
      const shader = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    return { program };
  }

  places(one) {
    const { gl } = this, { program } = one, at = one.at = {};
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getAttachedShaders(program).map((s) => gl.getShaderInfoLog(s)).join() + gl.getProgramInfoLog(program));
    for (let i = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS) - 1; i >= 0; i--) {
      const { name } = gl.getActiveUniform(program, i);
      at[name.replace("[0]", "")] = gl.getUniformLocation(program, name);
    }
    return at;
  }

  // from holds bare dots, and if none of these is lit our page keeps its still picture, a quarter of our way down both of ours have some
  picture(from) {
    if (!from.data.subarray(from.data.length >> 4 << 2).some((v, i) => v && i % 4 < 3)) throw new Error("a picture is empty");
    const { gl } = this, map = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, map);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, from);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return map;
  }

  resize(w, h, dots) {
    const { gl } = this, { canvas } = gl;
    canvas.width = Math.round(w * dots);
    canvas.height = Math.round(h * dots);
    gl.viewport(0, 0, canvas.width, canvas.height);
    this.size = [w, h, dots];
  }

  // share is how much of our page is here, and what we show follows it, goes on a little while a file is late, and ends soon once all is here
  step(dt) {
    const { reached, share } = this;
    if (!this.clock) [this.here, this.bare, this.over] = share < 1 ? [share, 0, 0] : [1, 1, LAND]; // as many lamps are lit on our page until now, and with all files here no grain has to fall
    this.clock += dt;
    this.gone += dt / LEAVE;
    this.shine += (this.here - this.shine) * (1 - Math.exp(-3.5 * dt * (this.over ? LAST / LAND : 1))); // light follows as grains lie down
    if (share >= 1) {
      if (!this.over) for (let k = 1; k <= STEPS; k++) reached[k] = Math.min(reached[k], this.time + clamp((k / STEPS - this.here) / Math.max(0.03, 1 - this.here)) * 0.3);
      this.over += dt;
      this.time += dt * LAST / LAND;
      this.here = Math.min(1, this.here + dt / LAND);
      return;
    }
    this.time += dt;
    this.late = this.last === share ? this.late + dt : 0;
    this.last = share;
    const goal = Math.min(0.96, share + 0.05 * (1 - Math.exp(-this.late / 2)));
    this.here = Math.max(this.here, Math.min(goal, this.here + Math.min(RATE, (goal - this.here) * 6 + 0.02) * dt));
    for (let k = 1; k <= STEPS; k++) {
      const left = k / STEPS - this.here;
      if (left > 0) reached[k] = this.time + left * 4;
      else if (reached[k] > this.time) reached[k] = this.time;
    }
  }

  // our page is open and has no 3D of its own, so our board leaves, and gone goes from 0 to 1
  leave() {
    if (!this.hole) this.light();
    this.gone = 0;
  }

  // all lies at its place, and our camera stands where a page's first one does
  get rested() {
    return this.over >= LAND;
  }

  draw() {
    const { gl, view: { from, to, fov, box }, tall, bare, knots, time, clock, here, over, k, shape, size: [w, h, dots] } = this, { reach, sway, near, many } = tall ? TALL : WIDE;
    // our camera sways around our chip, less and less as more is here
    const still = 1 - ease(over / LAND), go = ease(clock / 1.6) * still * mix(1, 0.4, ease(here * 2 - 0.9));
    const [x, y, z] = from.map((v, i) => v - to[i]), flat = Math.hypot(x, z);
    const eye = (go) => {
      const a = Math.atan2(x, z) + go * Math.sin(clock * 1.1) * sway, b = Math.atan2(y, flat) + go * Math.sin(clock * 0.8 + 0.6) * TILT, far = Math.hypot(flat, y) * (1 - go * near);
      return [to[0] + Math.sin(a) * Math.cos(b) * far, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * Math.cos(b) * far];
    };
    const u = Math.min(h, w / (tall ? 0.46 : 1.6)), wide = 1 / Math.tan(lens(fov, w / h) * RAD / 2), now = eye(go), size = [k, box[2] * u * dots / (knots[0] - 1) / 2, wide * h / w, wide];
    const use = (one, all) => {
      const at = one.at ?? this.places(one);
      gl.useProgram(one.program);
      for (const [name, value] of Object.entries(all)) {
        if (typeof value === "number") gl.uniform1f(at[name], value);
        else if (value.length === 9) gl.uniformMatrix3fv(at[name], false, value);
        else if (value === knots) gl.uniform2i(at[name], ...value);
        else gl[`uniform${value.length > 4 ? 1 : value.length}fv`](at[name], value);
      }
    };
    gl.depthMask(true);
    gl.clearColor(...PAGE, 1); // so none of our still picture below shows through
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    gl.bindTexture(gl.TEXTURE_2D, this.sheet);
    // our next lamp blinks, and a light glides over our chip until all is here
    const blink = over ? 0.6 : 0.3 + 0.3 * Math.sin(clock * 8);
    const all = { box, size, eye: from, now, page: PAGE, first: sides(from, to), turned: sides(now, to), reached: this.reached, time, here, shine: bare ? 0 : over < LAND ? this.shine : 1, lit: (here * 14 - 7 + blink) * 0.62, way: tall ? -1 : 1, reach };
    use(this.net, { ...all, knots, sweep: (clock % 2.6) / 2.6 * 22 - 9, glide: still });
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, knots[0] * 2, knots[1] - 1);
    gl.enable(gl.BLEND);
    if (!this.rested) {
      gl.depthMask(false);
      gl.blendEquation(gl.MAX); // a grain only brings light, so none looks like a dark speck
      use(this.cloud, all);
      gl.drawArrays(gl.POINTS, 0, many);
    }
    const up = bare || clamp(1 - over / 0.15);
    gl.blendEquation(gl.FUNC_ADD);
    gl.disable(gl.DEPTH_TEST);
    if (up) {
      gl.bindTexture(gl.TEXTURE_2D, this.word);
      const sheets = 2 + Math.ceil(shape[2] * u * dots / k / this.far); // less than a dot from one to its next one
      use(this.stand, { rest: this.rest, along: this.along, front: this.front, shape, up, sheets, size, turned: sides(eye(go / 3), to) }); // turns less, so it stays easy to read
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, sheets);
    }
    if (this.gone < 0) return;
    // our board gets holes from our die outwards, and gold rides on their edge
    const s = all.turned, [x_, y_, z_] = [0, 3, 6].map((i) => -now[0] * s[i] - now[1] * s[i + 1] - now[2] * s[i + 2]), W = w * dots, H = h * dots, a = (1 + x_ * size[2] / z_) * W / 2, b = (1 + y_ * size[3] / z_) * H / 2;
    const out = { die: [a, b, Math.hypot(Math.max(a, W - a), Math.max(b, H - b) * 1.5), dots], window_: [W, H], gone: this.gone };
    gl.blendFunc(gl.ZERO, gl.SRC_ALPHA);
    use(this.hole, out);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    use(this.sparks, out);
    gl.drawArrays(gl.POINTS, 0, Math.min(w * h * 0.12, 3e5));
  }
}
