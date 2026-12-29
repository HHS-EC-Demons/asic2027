// our board stands in depth while a page loads, our night picture lies on a net which knows how high each place is, so a camera can move around it,
// our chip and our lamps have light from our start, and grains of gold lie down on what is here by now, from our chip outwards, and light it
import { RAD, clamp, ease, lens, mix } from "./shots.js";

const HIGH = 2; // units, height of a white dot in our picture's lowest strip, test/still.mjs draws it
const NET = 6; // dots of our picture from one knot of our net to its next one
const STEPS = 32; // moments of our way we keep, so a grain falls for its own time, however long a file takes
const FALL = 0.8; // seconds of a longest fall
const CRISP = 0.25; // until a round grain fills its place without a gap
const RATE = 1.5; // our whole way takes no less than 1 / RATE seconds
const LAND = 0.22; // but once all is here, whatever still hangs in our air lies after so many
const LAST = 1.3; // and as many would go by without this hurry
const WIDE = { reach: 9, sway: 0.17, near: 0.07 }, TALL = { reach: 8, sway: 0.11, near: 0 }; // how far our picture shows our board, and how far our camera turns, in radians, and comes nearer, a tall window has less room for this
const TILT = 0.045;
const DEEP = 0.045; // depth of our solid word, as a part of its height
const PAGE = [0.0157, 0.0706, 0.0431]; // how dark our page is

const WORLD = `#version 300 es
  precision highp float;
  uniform sampler2D sheet; uniform vec4 box, size; uniform vec3 eye, now, page; uniform mat3 first, turned;
  uniform float reached[${STEPS + 1}], time, here, shine, lit, way, reach;
  // where a spot of our picture lies in our world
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
  // our chip and our lamps have light of their own, which runs out softly around both, base.css has about these shapes
  float own(vec3 p) { return 1.0 - smoothstep(3.9, 5.7, length(p.xz)) * smoothstep(0.1, 1.1, row(p)); }
  float lamps(vec3 p) { return smoothstep(-0.28, 0.28, lit - p.x * way); }
  // how far our way has to come until a place gets lit, from our chip outwards, and each lamp lights what lies around it
  float due(vec3 p) {
    float a = atan(p.z, p.x), away = max(length(p.xz) - 3.7, 0.0);
    float when = 0.86 * pow(min(away / reach, 1.0), 0.7) + min(away * 0.4, 1.0) * (0.06 * sin(a * 3.0 + 1.0) + 0.04 * sin(a * 5.0 + 2.3) + 0.03 * sin(a * 11.0 + away));
    return min(when, (p.x * way + 4.34) / 9.6 - 0.04 + row(p) * 0.16);
  }
  // seconds since our way came so far
  float since(float when) {
    float k = clamp(when, 0.0, 0.999) * ${STEPS}.0;
    return time - mix(reached[int(k)], reached[int(k) + 1], fract(k));
  }
  // both layers of our picture, one without any lamp on and one with what light changes
  vec3 shown(vec2 spot, float on) {
    vec4 lamp = texture(sheet, vec2(spot.x, (spot.y + 1.0) * 3.0 / 7.0)) * on;
    return texture(sheet, vec2(spot.x, spot.y * 3.0 / 7.0)).rgb * (1.0 - lamp.a) + lamp.rgb;
  }`;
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
    gl_Position = vec4(spot.xyz / spot.w, 1.0); // our picture lies flat on each mesh, so at rest it looks as it is
  }`;
const MESH = `${WORLD}
  in vec2 at; in vec3 light;
  out vec4 ink;
  void main() {
    vec3 c = shown(at, light.x);
    c += clamp(page - c, 0.0, 0.01); // our picture is packed, so bare dark comes a step too dark out of it
    float most = max(c.r, max(c.g, c.b)), more = light.z * smoothstep(0.08, 0.3, most); // and it is too coarse for more light where it is dark
    ink = vec4(mix(page, c * (1.0 + more) / (1.0 + more * most), light.y), 1.0); // a bright place stays as bright
  }`;
const LENS = `uniform vec3 now; uniform mat3 turned; uniform vec4 size;
  vec4 seen(vec3 p) {
    vec3 d = (p - now) * turned;
    return vec4(d.xy * size.zw, (d.z * 84.0 - 640.0) / 76.0, d.z);
  }`;
const VERTEX = `#version 300 es
  precision highp float;
  uniform sampler2D sheet; uniform ivec2 grid; uniform vec4 box; uniform vec3 eye, page; uniform mat3 first; ${LENS}
  uniform float reached[${STEPS + 1}], time, here, lit, sweep, way, reach, off_, part; // off_ is how far our camera is from its rest, from 0 to 1, and part tells which grains get drawn
  flat out vec2 middle, span; flat out vec4 light; flat out vec3 kind;
  vec3 chance(uvec3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v >> 8u) / 16777216.0;
  }
  // when our way got this far
  float moment(float when) {
    float k = min(when, 0.999) * ${STEPS}.0;
    return mix(reached[int(k)], reached[int(k) + 1], fract(k));
  }
  void main() {
    ivec2 cell = ivec2(gl_VertexID % grid.x, gl_VertexID / grid.x);
    vec2 spot = (vec2(cell) + 0.5) / vec2(grid);
    float high = texelFetch(sheet, ivec2(0, 6 * grid.y) + cell, 0).r;
    high *= high * ${HIGH.toFixed(1)};
    vec3 off = textureLod(sheet, vec2(spot.x, spot.y * 3.0 / 7.0), 0.0).rgb;
    vec4 lamp = textureLod(sheet, vec2(spot.x, (spot.y + 1.0) * 3.0 / 7.0), 0.0);
    vec3 any = chance(uvec3(cell, 7)), more = chance(uvec3(cell, 91));
    vec3 ray = first * vec3((box.xy + spot * box.zw) * vec2(1.0, -1.0) * size.x, 1.0);
    float far = (eye.y - high) / -ray.y;
    vec3 home = eye + ray * far;

    // when it lies down, from our chip outwards, and each lamp unveils what lies around it, our chip and our lamps are here from our start
    vec2 side = abs(home.xz);
    float a = atan(home.z, home.x), row = length(vec2(max(side.x - 4.1, 0.0), home.z - 6.0)), on = smoothstep(-0.28, 0.28, lit - home.x * way);
    bool chip = high > 0.02 && max(side.x, side.y) < 3.5 && min(side.x, side.y) < 2.6;
    float away = max(length(home.xz) - 3.7, 0.0);
    float when = 0.86 * pow(min(away / reach, 1.0), 0.7) + any.x * 0.16 - 0.1 + min(away * 0.4, 1.0) * (0.06 * sin(a * 3.0 + 1.0) + 0.04 * sin(a * 5.0 + 2.3) + 0.03 * sin(a * 11.0 + away));
    when = max(0.0, min(when, (home.x * way + 4.34) / 9.6 - 0.04 + row * 0.16 + (any.x - 0.5) * 0.1));
    float long_ = mix(${(FALL * 0.6).toFixed(2)}, ${FALL.toFixed(2)}, any.y), since = time - moment(when), round_ = chip ? 0.0 : 1.0 - smoothstep(0.0, ${CRISP.toFixed(2)}, since - long_);
    float fall = chip || row < 0.3 + 0.5 * any.x * any.x ? 1.0 : clamp(since / long_, 0.0, 1.0), loose = pow(1.0 - fall, 3.0);

    // until then it drifts around our chip, higher than its place
    float swirl = loose * (0.1 + 0.22 * any.z + 0.03 * sin(time * 0.6 + any.x * 6.3));
    vec3 p = home;
    p.xz = mat2(cos(swirl), sin(swirl), -sin(swirl), cos(swirl)) * p.xz * (1.0 + loose * 0.14 * more.y);
    p.y += loose * (0.3 + 2.4 * any.y * any.y + 0.16 * sin(time * 0.8 + any.z * 6.3));

    vec3 apart = abs(off - page);
    vec2 rim = min(spot, 1.0 - spot) / 0.09;
    float shows = smoothstep(0.012 * off_, 0.004 + 0.046 * off_, max(max(apart.r, apart.g), max(apart.b, lamp.a * on * 0.3))) * clamp(min(rim.x, rim.y), 0.0, 1.0);
    shows *= mix(1.0, smoothstep(-7.2, -6.6, home.x), off_); // our screen would show a gap behind it
    float dust = step(more.x, mix(0.22, 0.05, smoothstep(0.0, 5.0, away))) * mix(0.5, 1.6, more.z * more.z) * smoothstep(0.0, 0.8, time), full = mix(1.35, 1.7, round_);
    float large = mix(dust, full, smoothstep(0.0, 0.7, fall)), s = dot(home.xz, vec2(0.94, 0.33)) - sweep, warm = (1.0 - smoothstep(0.5, 1.0, fall)) * (0.3 + 0.7 * more.y);
    light = vec4(vec3(1.0, 0.74, 0.36) * warm * mix(0.6, 0.9, smoothstep(0.0, 0.3, fall)), (mix(0.72, 1.0, here) + 1.6 * exp(-s * s * 0.8)) * (1.0 - warm * 0.8));
    kind = vec3(round_, on, shows);
    middle = spot;
    span = vec2(large) / vec2(grid);
    gl_Position = seen(p);
    if ((fall < 1.0) != (part > 1.5)) shows = 0.0;
    if (part == 1.0) {
      // what lies behind an edge shows once our camera moves, so there a wider piece lies below
      large = 1.0 + 4.0 * off_;
      span = vec2(1.0) / vec2(grid);
      gl_Position.z += 0.35 * 84.0 / 76.0;
    }
    gl_PointSize = max(size.y * far / gl_Position.w * large, 1.0);
    if (shows < 0.01 || large < 0.02) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  }`;
const FRAGMENT = `#version 300 es
  precision highp float;
  uniform sampler2D sheet; uniform vec3 page; uniform float part;
  flat in vec2 middle, span; flat in vec4 light; flat in vec3 kind;
  out vec4 ink;
  void main() {
    vec2 c = gl_PointCoord - 0.5;
    float cover = mix(1.0, 1.0 - smoothstep(0.4, 0.5, length(c)), kind.x);
    if (cover < 0.02) discard;
    vec2 at = clamp(middle + c * span, 0.001, 0.999);
    vec4 lamp = texture(sheet, vec2(at.x, (at.y + 1.0) * 3.0 / 7.0)) * kind.y;
    vec3 own = texture(sheet, vec2(at.x, at.y * 3.0 / 7.0)).rgb * (1.0 - lamp.a) + lamp.rgb;
    float most = max(own.r, max(own.g, own.b)), gain = light.a > 1.0 ? mix(1.0, light.a, smoothstep(0.08, 0.3, most)) : light.a; // our picture is too coarse for more light where it is dark
    own = own * gain / (1.0 + (gain - 1.0) * most) + light.rgb; // and a bright one stays as bright
    ink = vec4(part > 1.5 ? own * kind.z : mix(page, own, kind.z), 1.0) * cover; // neighbours overlap, so a faint one is dark and never clear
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
  constructor(canvas, { sheet, word, view, tall }) {
    Object.assign(this, { view, tall, time: 0, clock: 0, share: 0, here: 0, shine: 0, late: 0, over: 0, reached: new Float32Array(STEPS + 1).fill(1e3) });
    this.reached[0] = -9;
    this.knots = [sheet.width, sheet.height * 3 / 7].map((n) => Math.ceil(n / NET) + 1);
    const gl = this.gl = canvas.getContext("webgl2", { antialias: false });
    this.net = this.program(KNOT, MESH);
    this.cloud = this.program(VERTEX, FRAGMENT);
    this.stand = this.program(STAND, LETTER);
    this.sheet = this.picture(sheet);
    this.word = this.picture(word);
    // our word stands upright and looks at our first camera, there as large as our page writes it
    const { from, to, fov, foot: [x, y], high } = view, first = sides(from, to), k = this.k = 2 * Math.tan(fov * RAD / 2), at = [0, 1, 2].map((i) => first[i] * x * k - first[3 + i] * y * k + first[6 + i]), far = this.far = from[1] / -at[1];
    const flat = Math.hypot(first[6], first[8]), tall_ = high * k * far / (flat - (high - y) * k * first[7]);
    this.rest = [x * k * far, -y * k * far, far];
    this.along = first.slice(0, 3);
    this.front = [-first[6] / flat, 0, -first[8] / flat];
    this.shape = [word.width / word.height * high * k * far, tall_, tall_ * DEEP];
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    this.sort(sheet);
  }

  // most of our picture is bare dark, so only grains with something on them get drawn, and first come those at an edge
  sort(sheet) {
    const { gl } = this, { width, height } = sheet, [cols, rows] = this.grid = [Math.floor(width / 3), height / 7], pen = new OffscreenCanvas(width, height).getContext("2d");
    pen.drawImage(sheet, 0, 0);
    const { data } = pen.getImageData(0, 0, width, height), at = (x, y, part = 0) => data[(y * width + x) * 4 + part], edge = [], some = [];
    const high = (i, j) => (at(clamp(i, 0, cols - 1), clamp(j, 0, rows - 1) + 6 * rows) / 255) ** 2 * HIGH;
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const x = 3 * i + 1, y = 3 * j + 1;
      if (at(x, y + 3 * rows, 3) < 4 && PAGE.every((v, part) => Math.abs(at(x, y, part) - v * 255) < 3)) continue;
      const here = high(i, j), step = Math.max(Math.abs(high(i - 2, j) - here), Math.abs(high(i + 2, j) - here), Math.abs(high(i, j - 2) - here), Math.abs(high(i, j + 2) - here));
      some.push(j * cols + i);
      if (step > 0.05 && step < 1) edge.push(j * cols + i);
    }
    this.count = [some.length, edge.length];
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array([...some, ...edge]), gl.STATIC_DRAW);
  }

  program(...texts) {
    const { gl } = this, program = gl.createProgram(), at = {};
    for (const [i, text] of texts.entries()) {
      const shader = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getAttachedShaders(program).map((s) => gl.getShaderInfoLog(s)).join() + gl.getProgramInfoLog(program));
    for (let i = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS) - 1; i >= 0; i--) {
      const { name } = gl.getActiveUniform(program, i);
      at[name.replace("[0]", "")] = gl.getUniformLocation(program, name);
    }
    return { program, at };
  }

  picture(from) {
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
    this.clock += dt;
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

  // all lies at its place, and our camera stands where a page's first one does
  get rested() {
    return this.over >= LAND;
  }

  draw() {
    const { gl, view: { from, to, fov, box }, tall, grid, count, knots, time, clock, here, over, size: [w, h, dots] } = this;
    // our camera sways around our chip, less and less as more is here
    const still = 1 - ease(over / LAND), go = ease(clock / 1.6) * still * mix(1, 0.4, ease(here * 2 - 0.9));
    const { reach, sway, near } = tall ? TALL : WIDE, [x, y, z] = from.map((v, i) => v - to[i]), flat = Math.hypot(x, z);
    const eye = (go) => {
      const a = Math.atan2(x, z) + go * Math.sin(clock * 1.1) * sway, b = Math.atan2(y, flat) + go * Math.sin(clock * 0.8 + 0.6) * TILT, far = Math.hypot(flat, y) * (1 - go * near);
      return [to[0] + Math.sin(a) * Math.cos(b) * far, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * Math.cos(b) * far];
    };
    const u = Math.min(h, w / (tall ? 0.46 : 1.6)), wide = 1 / Math.tan(lens(fov, w / h) * RAD / 2), now = eye(go), turned = sides(now, to);
    const size = [2 * Math.tan(fov * RAD / 2), box[2] / grid[0] * u * dots, wide * h / w, wide];
    const use = ({ program, at }, all) => {
      gl.useProgram(program);
      for (const [name, value] of Object.entries({ now, turned, size, ...all })) {
        if (typeof value === "number") gl.uniform1f(at[name], value);
        else if (value.length === 9) gl.uniformMatrix3fv(at[name], false, value);
        else if (value === grid || value === knots) gl.uniform2i(at[name], ...value);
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
    const all = { grid, box, eye: from, page: PAGE, first: sides(from, to), reached: this.reached, time, here, shine: over < LAND ? this.shine : 1, lit: (here * 14 - 7 + blink) * 0.62, way: tall ? -1 : 1, reach, sweep: (clock % 2.6) / 2.6 * 22 - 9 };
    use(this.net, { ...all, knots, glide: still });
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, knots[0] * 2, knots[1] - 1);
    gl.enable(gl.BLEND);
    if (!this.rested) {
      gl.depthMask(false);
      gl.blendEquation(gl.MAX); // a grain only brings light, so none looks like a dark speck
      use(this.cloud, { ...all, off_: go, part: 2 });
      gl.drawElements(gl.POINTS, count[0], gl.UNSIGNED_INT, 0);
    }
    const up = clamp(1 - over / 0.15);
    if (!up) return;
    gl.blendEquation(gl.FUNC_ADD);
    gl.disable(gl.DEPTH_TEST);
    gl.bindTexture(gl.TEXTURE_2D, this.word);
    const sheets = 2 + Math.ceil(this.shape[2] * u * dots / this.k / this.far); // less than a dot from one to its next one
    use(this.stand, { rest: this.rest, along: this.along, front: this.front, shape: this.shape, up, sheets, turned: sides(eye(go / 3), to) }); // turns less, so it stays easy to read
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, sheets);
  }
}
