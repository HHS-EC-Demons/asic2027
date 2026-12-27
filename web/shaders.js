// how light falls on each part of our layout, in GLSL for silicon.js
import { ROW, SITE } from "./unpack.js";

export const THICK = 70; // our die from its top to a gold plate below
export const LETTER = { sheets: 12, pad: 0.2, base: 0.35 }; // solid letters are stacked sheets, sizes are parts of an em

const HEAD = `#version 300 es
  precision highp float; precision highp int; precision highp sampler2D; precision highp usampler2D;
  uniform mat4 lens; uniform vec3 eye, lamp, window; uniform vec2 size, dots; uniform float fine;
  // dots of one micrometre at some place
  float scale(vec3 at) { return fine / distance(eye, at); }`;
// values stay equal on one side of a box anyway, and `flat` ones make a Mac rewrite each list of corners
const CORNER = `layout(location = 0) in uvec4 corner; // place on one side of a box, and which side, a top or two that face our camera
  vec3 place(vec2 mid, out vec3 way) {
    vec2 at = vec2(corner.xy), to = step(mid, eye.xy);
    uint side = corner.z;
    way = side == 0u ? vec3(0.0, 0.0, 1.0) : side == 1u ? vec3(to.x * 2.0 - 1.0, 0.0, 0.0) : vec3(0.0, to.y * 2.0 - 1.0, 0.0);
    return side == 0u ? vec3(at, 1.0) : side == 1u ? vec3(to.x, at.x, at.y) : vec3(at.x, to.y, at.y);
  }`;
const LIGHT = `
  // lamps around our table, a rough skin spreads each lamp
  vec3 sky(vec3 r, float rough) {
    vec3 c = mix(vec3(0.03, 0.04, 0.035), vec3(0.17, 0.18, 0.15), r.z * 0.5 + 0.5);
    c += vec3(1.9, 1.5, 0.95) * smoothstep(0.90 - rough * 0.45, 1.0, dot(r, lamp)) * (1.0 - rough * 0.6);
    return c + vec3(0.55, 0.75, 0.75) * smoothstep(0.92 - rough * 0.4, 1.0, dot(r, window)) * (1.0 - rough * 0.6);
  }
  vec3 metal(vec3 tint, vec3 n, vec3 v, float rough) {
    float rim = 1.0 - max(dot(n, v), 0.0);
    return mix(tint, vec3(1.0), rim * rim * rim * rim * rim * 0.6) * sky(reflect(-v, n), rough);
  }
  // thin glass over a chip splits light into colours
  vec3 hue(vec2 um, vec3 v) {
    vec2 at = um / size;
    return 0.62 + 0.46 * sin(at.x * 5.0 + at.y * 3.0 - dot(v.xy, vec2(1.7, 1.1)) + vec3(0.0, 1.4, 2.6));
  }
  // from light to what a screen shows, bright parts keep their colour
  vec3 film(vec3 c) {
    c = c * (c * 2.6 + 0.05) / (c * (c * 2.4 + 1.0) + 0.16);
    return sqrt(clamp(c, 0.0, 1.0));
  }
  // where a box has worn edges and a round back, as long as a screen can show these
  vec3 worn(vec3 size_, vec3 at, vec3 side, float most) {
    float px = length(fwidth(at)), thin = min(size_.x, size_.y), rim = min(most, thin * 0.25);
    vec3 bend = (1.0 - smoothstep(vec3(0.0), vec3(rim), size_ * 0.5 - abs(at))) * sign(at) * 0.9 * clamp(rim / px - 0.6, 0.0, 1.0);
    return normalize(side + bend * (1.0 - abs(side)));
  }`;
const PLAIN = LIGHT.slice(0, LIGHT.indexOf("  // where a box has worn edges")); // for corners
// a far box takes light at its corners, a near one at each dot
const FAR = `in vec3 vInk; out vec4 ink; void main() { ink = vec4(vInk, 1.0); }`;

// all wires, stripes or vias of one floor as boxes
const METAL = `const vec3 TINT[4] = vec3[4](vec3(0.92, 0.50, 0.20), vec3(0.36, 0.24, 0.62), vec3(0.09, 0.46, 0.50), vec3(1.0, 0.66, 0.27));
  uniform int floor_; uniform float hole;
  vec3 wire(vec3 um, vec3 n, float top) {
    vec3 v = normalize(eye - um), tint = hole > 0.5 ? vec3(0.62, 0.42, 0.2) : TINT[floor_];
    if (floor_ == 1 || floor_ == 2) tint *= hue(um.xy, v) * 1.35;
    return film(metal(tint, n, v, 0.32) * mix(0.35, 1.0, clamp(um.z / 4.0 + 0.2, 0.0, 1.0)) * mix(0.75, 1.0, top) * 1.25);
  }`;
const wires = (near) => ({
  vertex: `${HEAD} ${CORNER} ${near ? "" : PLAIN + METAL}
    layout(location = 1) in vec4 ends;
    uniform vec2 unit, deep, rise; uniform float wide, there; ${near ? "uniform float hole; out vec3 vUm, vPlace, vSide, vSize;" : "out vec3 vInk;"}
    void main() {
      vec4 b = (hole > 0.5 ? ends.xyxy : ends) * unit.xyxy;
      vec2 low = min(b.xy, b.zw), high = max(b.xy, b.zw), mid = (low + high) * 0.5;
      if (max(scale(vec3(low, deep.x)), scale(vec3(high, deep.x))) <= rise.x) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
      vec3 way, part = place(mid, way);
      // both ends rise alone, so a wire cut into pieces has no steps
      float up = smoothstep(rise.x, rise.y, scale(vec3(mix(low, high, part.xy), deep.x))), half_ = wide * min(1.0, up * 2.0) * there;
      vec3 um = vec3(mix(low - half_, high + half_, part.xy), deep.x * up + deep.y * up * part.z);
      um.z += eye.z * 0.25 * (1.0 - there) * (1.0 - there); // a floor on its way out comes towards us
      ${near ? "vSide = way; vSize = vec3(high - low + half_ * 2.0, deep.y); vPlace = (part - 0.5) * vSize; vUm = um;" : "vInk = wire(um, way, way.z);"}
      gl_Position = lens * vec4(um, 1.0);
    }`,
  fragment: near ? `${HEAD} ${LIGHT} ${METAL} in vec3 vUm, vPlace, vSide, vSize; out vec4 ink;
    void main() { ink = vec4(wire(vUm, worn(vSize, vPlace, vSide, 0.05), vSide.z), 1.0); }` : `${HEAD} ${FAR}`,
});

// all shapes of cells of one kind
const SKINS = `const vec3 SKIN[6] = vec3[6](vec3(0.02, 0.17, 0.10), vec3(0.26, 0.15, 0.46), vec3(0.62, 0.42, 0.20), vec3(0.92, 0.50, 0.20), vec3(0.95, 0.45, 0.10), vec3(0.95, 0.45, 0.10));
  vec3 skin(vec3 um, vec3 n, int sort, float top) {
    vec3 v = normalize(eye - um), tint = SKIN[sort];
    vec3 c = sort == 2 || sort == 3 ? metal(tint, n, v, 0.3) : tint * (0.2 + 0.8 * max(dot(n, lamp), 0.0)) + sky(reflect(-v, n), 0.6) * 0.04;
    return film(c * mix(0.4, 1.0, clamp(um.z / 1.4 + 0.15, 0.0, 1.0)) * mix(0.75, 1.0, top) * 1.25);
  }`;
const cells = (near) => ({
  vertex: `${HEAD} ${CORNER} ${near ? "" : PLAIN + SKINS}
    layout(location = 1) in uvec4 cell;
    uniform usampler2D shapes; uniform int first; uniform float wide; uniform vec2 deep[6], rise;
    ${near ? "out vec3 vUm, vPlace, vSide, vSize; out float vSort;" : "out vec3 vInk;"}
    void main() {
      vec2 home = vec2(cell.xy) * vec2(${SITE}, ${ROW});
      float up = smoothstep(rise.x, rise.y, scale(vec3(home + vec2(wide, ${ROW}) * 0.5, 0.0)));
      if (up <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
      int i = first + gl_VertexID / 12;
      uvec2 raw = texelFetch(shapes, ivec2(i & 255, i >> 8), 0).rg;
      vec4 b = (vec4(raw.r & 4095u, raw.r >> 12 & 1023u, raw.g & 4095u, raw.g >> 12 & 1023u) - 100.0) / 200.0;
      if ((cell.w & 1u) == 1u) b.xz = wide - b.zx;
      if (cell.w > 1u) b.yw = ${ROW} - b.wy;
      int sort = int(raw.r >> 22 & 15u);
      if (sort > 3) b += vec4(-0.006, 0.0, 0.006, 0.0);
      vec3 way, part = place(home + (b.xy + b.zw) * 0.5, way);
      vec2 d = deep[sort];
      vec3 um = vec3(home + mix(b.xy, b.zw, part.xy), max(0.0, d.x * up) + d.y * up * part.z + 0.004);
      ${near ? "vSort = float(sort); vSide = way; vSize = vec3(b.zw - b.xy, d.y); vPlace = (part - 0.5) * vSize; vUm = um;" : "vInk = skin(um, way, sort, way.z);"}
      gl_Position = lens * vec4(um, 1.0);
    }`,
  fragment: near ? `${HEAD} ${LIGHT} ${SKINS} in vec3 vUm, vPlace, vSide, vSize; in float vSort; out vec4 ink;
    void main() { ink = vec4(skin(vUm, worn(vSize, vPlace, vSide, 0.045), int(vSort + 0.5), vSide.z), 1.0); }` : `${HEAD} ${FAR}`,
});

// our die with a picture of all its wires, on a gold plate
const DIE = {
  vertex: `${HEAD} ${CORNER}
    uniform vec4 box; uniform vec2 deep; out vec3 vUm, vSide;
    void main() {
      vec3 part = place((box.xy + box.zw) * 0.5, vSide);
      vUm = vec3(mix(box.xy, box.zw, part.xy), mix(deep.x, deep.y, part.z));
      gl_Position = lens * vec4(vUm, 1.0);
    }`,
  fragment: `${HEAD} ${LIGHT}
    in vec3 vUm, vSide; out vec4 ink; uniform sampler2D photo; uniform vec2 rise; uniform float plate;
    void show(vec3 c, float a) { ink = vec4(film(c * 1.25), a); }
    void main() {
      vec3 v = normalize(eye - vUm);
      if (plate > 0.5) {
        vec2 out_ = max(abs(vUm.xy - size * 0.5) - size * 0.5, 0.0);
        float d = length(out_);
        show(metal(vec3(0.95, 0.56, 0.18), vec3(0.0, 0.0, 1.0), v, 0.7) * 0.42 * smoothstep(-30.0, 170.0, d), exp(-d / 165.0));
        return;
      }
      if (vSide.z < 0.5) { // cut silicon
        float low = clamp(-vUm.z / ${THICK.toFixed(1)}, 0.0, 1.0);
        show(metal(vec3(0.16, 0.19, 0.2), vSide, v, 0.6) + vec3(0.30, 0.17, 0.05) * low * low * 0.5, 1.0);
        return;
      }
      vec4 m = texture(photo, vUm.xy / size);
      vec3 cells = mix(vec3(0.010, 0.040, 0.034), vec3(0.025, 0.13, 0.10), m.a), c = cells;
      c = mix(c, vec3(0.30, 0.16, 0.42), m.r * 0.5);
      c = mix(c, vec3(0.08, 0.42, 0.44), m.g * 0.5);
      c = mix(c, vec3(1.0, 0.66, 0.27), m.b * 0.62);
      // real wires stand where a view is close, so there our picture shows only silicon
      float up = smoothstep(rise.x, rise.y, scale(vUm));
      c = mix(c * hue(vUm.xy, v), cells * 0.35, up);
      vec3 r = reflect(-v, vec3(0.0, 0.0, 1.0));
      show(c * (0.36 + sky(r, 0.7) * 0.8 * (1.0 - up * 0.7)), 1.0);
    }`,
};

// memories, one tile for each stored bit
const MEMORY = {
  vertex: DIE.vertex,
  fragment: `${HEAD} ${LIGHT}
    in vec3 vUm, vSide; out vec4 ink; uniform vec4 box; uniform vec2 grid; uniform float over;
    void show(vec3 c, float a) { ink = vec4(film(c * 1.25), a); }
    vec3 colour(float h) { return clamp(abs(fract(h + vec3(0.0, 0.667, 0.333)) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
    void main() {
      vec3 v = normalize(eye - vUm);
      vec2 at = (vUm.xy - box.xy) / (box.zw - box.xy);
      if (over > 0.5) at.y = 1.0 - at.y;
      vec3 tint = mix(vec3(0.62), colour(0.44 + at.x * 0.26 + at.y * 0.12), 0.7);
      if (vSide.z < 0.5) { show(metal(tint * 0.3, vSide, v, 0.5), 1.0); return; }
      // decoders in its middle, amplifiers where its pins are
      float right = at.x < 0.5 ? 0.0 : 1.0, u = (at.x - right * 0.52) / 0.48, w = (at.y - 0.13) / 0.85;
      bool cell = u > 0.02 && u < 0.98 && w > 0.0 && w < 1.0;
      vec2 spot = vec2((u + right) * grid.x * 0.5, w * grid.y), f = abs(fract(spot) - 0.5);
      vec2 wide = fwidth(spot);
      float soft = clamp(max(wide.x, wide.y) * 1.5 - 0.4, 0.0, 1.0);
      vec2 inner = smoothstep(vec2(0.42) + wide, vec2(0.42) - wide, f);
      float tile = mix(inner.x * inner.y, 0.6, soft);
      vec2 group = spot / 8.0, near = 0.5 - abs(fract(group) - 0.5), one = fwidth(group);
      vec2 gap = 1.0 - smoothstep(vec2(0.035), vec2(0.035) + one * 1.5, near);
      tile *= 1.0 - 0.75 * max(gap.x, gap.y) * clamp(1.6 - max(one.x, one.y) * 4.0, 0.0, 1.0);
      vec3 c = cell ? tint * (0.04 + 0.22 * tile) : tint * (0.05 + 0.05 * mix(step(0.5, fract(at.x * grid.x * 0.5)), 0.5, soft));
      show(c * (0.5 + sky(reflect(-v, vec3(0.0, 0.0, 1.0)), 0.55) * 1.2), 1.0);
    }`,
};

// one net that a visitor touches, each box holds where its wire starts and ends, half its width, both heights and how far it is from its driver
const LIT = {
  vertex: `${HEAD} ${CORNER}
    layout(location = 1) in vec4 ends; layout(location = 2) in vec4 more;
    uniform float glow; out vec2 vFrom, vSize; out float vFar, vHalf, vDot, vLong; out vec3 vTone;
    void main() {
      vec2 low = min(ends.xy, ends.zw), high = max(ends.xy, ends.zw), mid = (low + high) * 0.5;
      float one = 1.0 / scale(vec3(mid, more.y)), half_ = max(more.x, one * 1.1) + one * 0.6, rim = half_ + glow * one * 14.0;
      vec3 way, part = place(mid, way);
      vec2 um = mix(low - rim, high + rim, part.xy);
      vFar = more.w * 0.11 + length(clamp(um, low, high) - ends.xy);
      vFrom = um - mid;
      vSize = (high - low) * 0.5;
      vHalf = half_;
      vDot = one;
      vTone = way.z > 0.5 ? vec3(1.0, 0.80, 0.40) : way.x != 0.0 ? vec3(0.95, 0.56, 0.17) : vec3(0.84, 0.42, 0.09);
      vLong = min(1.0, (high.x - low.x + high.y - low.y) / one / 14.0 + 0.04); // a long wire gives more light than a short one
      gl_Position = lens * vec4(um, mix(more.y, more.z, part.z) + 0.02, 1.0);
    }`,
  fragment: `${HEAD}
    in vec2 vFrom, vSize; in float vFar, vHalf, vDot, vLong; in vec3 vTone; out vec4 ink; uniform float glow, front, level; uniform sampler2D depth;
    void main() {
      vec2 full = vec2(textureSize(depth, 0));
      if (glow < 0.5 && gl_FragCoord.z > texelFetch(depth, ivec2(gl_FragCoord.xy / dots * full), 0).r + fwidth(gl_FragCoord.z) * (0.5 + dots.x / full.x)) discard;
      float on = smoothstep(vFar - 1.0, vFar + 2.0 + vDot * 4.0, front), head = exp(-abs(front - vFar) / (4.0 + vDot * 12.0));
      float away = max(0.0, length(max(abs(vFrom) - vSize, 0.0)) - vHalf * 0.6) / vDot;
      vec3 c = glow > 0.5 ? vec3(1.0, 0.50, 0.10) * (exp(-away * 0.5) * 0.42 + exp(-away * 0.14) * 0.20) * vLong * (1.0 + head * 1.5) : mix(vTone, vec3(1.0, 0.95, 0.80), head);
      ink = vec4(c * on * level, 1.0);
    }`,
};

// one picture of all wires and cells from above, a channel for each metal and one for cells
const BAKE = {
  vertex: `#version 300 es
    precision highp float; layout(location = 0) in uvec4 corner; layout(location = 1) in vec4 ends;
    uniform vec2 unit, size, part; uniform float wide, cell; out float vTone;
    void main() {
      vec4 b = ends * unit.xyxy;
      if (cell > 0.5) b = vec4(ends.xy * unit + vec2(0.1, 0.3), (ends.xy + vec2(ends.z, 1.0)) * unit - vec2(0.1, 0.3));
      vTone = 0.45 + 0.5 * fract((b.z - b.x) * 21.3);
      vec2 at = mix(min(b.xy, b.zw) - wide, max(b.xy, b.zw) + wide, vec2(corner.xy)) / size;
      gl_Position = vec4((at.x * part.x - part.y) * 2.0 - 1.0, at.y * 2.0 - 1.0, 0.0, 1.0);
    }`,
  fragment: "#version 300 es\nprecision highp float; in float vTone; out vec4 ink; uniform vec4 tone; void main() { ink = tone * (tone.a > 0.0 ? vTone : 1.0); }",
};

// darkens all that lies around a touched net, and rims of a close view so words of our page stay easy to read
const SHADE = {
  vertex: "#version 300 es\nvoid main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }",
  fragment: `#version 300 es
    precision highp float; uniform highp sampler2D photo; uniform vec2 dots; uniform float dim, close, head; out vec4 ink;
    void main() {
      vec2 at = gl_FragCoord.xy / dots, out_ = at * 2.0 - 1.0;
      float rim = 1.0 - close * (0.5 * smoothstep(0.75, 1.9, dot(out_, out_)) + 0.62 * smoothstep(head * 1.5, head * 0.5, (1.0 - at.y) * dots.y));
      ink = vec4(texture(photo, at).rgb * rim * (1.0 - dim * 0.38), 1.0);
    }`,
};

// solid letters on our memories, sheet by sheet from a shade below up to a bright face
const MARK = {
  vertex: `${HEAD} layout(location = 0) in uvec4 corner; uniform vec4 from, ways; uniform vec4 box; uniform float em, thick, deep; out vec2 vAt; out float vSheet;
    void main() {
      vec2 at = vec2(corner.xy);
      vAt = vec2(mix(box.x, box.z, at.x), mix(box.y, box.w, at.y));
      vSheet = float(gl_InstanceID) / ${LETTER.sheets - 1}.0;
      vec2 um = from.xy + ways.xy * (at.x * from.z - ${LETTER.pad}) * em + ways.zw * (at.y * from.w - ${LETTER.base}) * em;
      gl_Position = lens * vec4(um, deep + thick * vSheet, 1.0);
    }`,
  fragment: `${HEAD} in vec2 vAt; in float vSheet; out vec4 ink; uniform sampler2D photo; uniform vec4 ways; uniform float out_;
    void main() {
      float a = texture(photo, vAt).r, edge = 0.95 - 0.45 * out_;
      if (vSheet < 0.01) { ink = vec4(0.0, 0.03, 0.015, 0.75 * out_ * smoothstep(0.0, 0.5, textureLod(photo, vAt, 2.5).r)); return; }
      vec2 rise = vec2(dFdx(a), dFdy(a)), to = vec2(textureLodOffset(photo, vAt, 1.0, ivec2(1, 0)).r - textureLodOffset(photo, vAt, 1.0, ivec2(-1, 0)).r, textureLodOffset(photo, vAt, 1.0, ivec2(0, 1)).r - textureLodOffset(photo, vAt, 1.0, ivec2(0, -1)).r);
      vec3 n = normalize(vec3(-(ways.xy * to.x + ways.zw * to.y) * (vSheet > 0.99 ? 1.2 : 9.0), vSheet > 0.99 ? 1.0 : 0.25));
      float light = max(dot(n, lamp), 0.0);
      vec3 c = vec3(0.933, 0.957, 0.925) * (vSheet > 0.99 ? 0.5 + 0.62 * light : 0.12 + 0.42 * light);
      ink = vec4(min(c, vec3(0.96, 0.98, 0.95)), clamp((a - edge) / max(length(rise), 0.004) + 0.5, 0.0, 1.0));
    }`,
};

export const SHADERS = { wire: wires(true), farWire: wires(false), cell: cells(true), farCell: cells(false), die: DIE, memory: MEMORY, shade: SHADE, lit: LIT, mark: MARK, bake: BAKE };
