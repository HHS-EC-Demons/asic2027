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

export const SHADERS = { wire: wires(true), farWire: wires(false) };
