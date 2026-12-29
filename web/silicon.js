// draws our real layout with plain WebGL, from one picture of a whole chip down to each shape of a transistor
import { Marks } from "./marks.js";
import { SHADERS, THICK } from "./shaders.js";
import { TILE } from "./tiles.js";
import { FLOORS } from "./touch.js";
import { ROW, SITE, X, Y } from "./unpack.js";

const TOP = 4.4;
const OPEN = [[1e6, 1e7], [24, 34], [12.5, 18], [6.5, 9.5]]; // each floor goes while one micrometre grows from so many dots to so many
const BLOCK = 3.6; // height of a memory, power wires run over it
const SHAPES = [3, 1, 4, 5, 0, 2]; // sorts of shapes in a cell from upper ones to small ones, metal, gates, channels, silicon and contacts

// four sides of a view, then whether a box is at least partly between these, x, y and z go from our camera to its middle, then half of what it measures each way
const sides = ({ right, up, ahead, focal, w, h }) => [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([a, b]) => [0, 1, 2].map((i) => right[i] * focal * a + up[i] * focal * b + ahead[i] * (a ? w / 2 : h / 2)));
const sees = (all, x, y, z, a, b, c) => all.every((n) => n[0] * x + n[1] * y + n[2] * z + Math.abs(n[0]) * a + Math.abs(n[1]) * b + Math.abs(n[2]) * c > 0);

// compiles all shaders side by side, so our page stays free
async function programs(gl, all) {
  const made = Object.entries(all).map(([name, { vertex, fragment }]) => {
    const program = gl.createProgram(), parts = [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]].map(([kind, text]) => {
      const shader = gl.createShader(kind);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      return shader;
    });
    gl.linkProgram(program);
    return { name, program, parts };
  });
  const side = gl.getExtension("KHR_parallel_shader_compile"), start = performance.now();
  while (side && performance.now() - start < 8000 && !gl.isContextLost() && !made.every(({ program }) => gl.getProgramParameter(program, side.COMPLETION_STATUS_KHR))) await new Promise((go) => setTimeout(go, 8));
  return Object.fromEntries(made.map(({ name, program, parts }) => {
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`${name} ${parts.map((s) => gl.getShaderInfoLog(s)).join(" ")} ${gl.getProgramInfoLog(program)}`);
    for (const shader of parts) gl.deleteShader(shader);
    const at = {};
    for (let i = 0; i < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i++) {
      const { name: one } = gl.getActiveUniform(program, i);
      at[one.replace("[0]", "")] = gl.getUniformLocation(program, one);
    }
    return [name, { program, at }];
  }));
}

export class Silicon {
  static async make(gl, data) {
    const made = await programs(gl, SHADERS);
    await new Promise((go) => setTimeout(go)); // a page above draws a picture in between
    return new Silicon(gl, data, made);
  }

  constructor(gl, data, made) {
    Object.assign(this, { gl, data, made, lit: [], frames: {}, dim: 0 });
    const { kinds, box, what } = data;
    // ---- corners of boxes, a cell has many of these ----
    const most = Math.max(...kinds.map((k) => k.last - k.first)), corners = new Uint8Array(most * 48), list = new Uint16Array(most * 18);
    for (let i = 0; i < most * 3; i++) {
      [[0, 0], [1, 0], [1, 1], [0, 1]].forEach(([u, v], c) => corners.set([u, v, i % 3, 0], (i * 4 + c) * 4));
      list.set([0, 1, 2, 0, 2, 3].map((c) => i * 4 + c), i * 6);
    }
    this.corners = this.buffer(corners);
    this.list = this.buffer(list, gl.ELEMENT_ARRAY_BUFFER);
    this.wires = this.buffer(data.wires.ends);
    this.vias = this.buffer(data.vias.at);
    // power stripes of each width, cut into a piece for each tile like all wires, so near ones rise alone
    const cut = [], { nx, ny } = data;
    this.stripes = [...new Set(data.stripes.map(([, wide]) => wide))].map((wide) => {
      const first = new Uint32Array(nx * ny + 1), pieces = [];
      first[0] = cut.length / 4;
      for (const [x, low, high] of data.stripes.filter(([, one]) => one === wide).map(([, , ...ends]) => ends.map((v) => v / 1000))) {
        for (let row = Math.floor(low / TILE); row * TILE < high; row++) {
          const tile = row * nx + Math.min(nx - 1, Math.floor(x / TILE));
          pieces.push([tile, x, Math.max(low, row * TILE), x, Math.min(high, (row + 1) * TILE)]);
          first[tile + 1]++;
        }
      }
      for (const [, ...ends] of pieces.sort((a, b) => a[0] - b[0])) cut.push(...ends);
      for (let tile = 0; tile < nx * ny; tile++) first[tile + 1] += first[tile];
      return { wide: wide / 2000, first };
    });
    this.cut = this.buffer(new Float32Array(cut));
    this.near = gl.createBuffer(); // cells of a close view
    this.sheets = gl.createVertexArray();

    // ---- shapes of each kind of cell, upper ones first and small ones last ----
    const shapes = new Uint32Array(256 * Math.ceil(what.length / 256) * 2);
    this.kinds = kinds.map(({ first, last, wide }) => {
      const order = Array.from({ length: last - first }, (_, i) => first + i).sort((a, b) => SHAPES.indexOf(what[a]) - SHAPES.indexOf(what[b]));
      order.forEach((b, i) => {
        const [x0, y0, x1, y1] = box.subarray(b * 4, b * 4 + 4);
        shapes.set([x0 | y0 << 12 | what[b] << 22, x1 | y1 << 12], (first + i) * 2);
      });
      return { first, wide: wide * SITE, all: last - first, few: order.filter((b) => what[b] !== 2).length };
    });
    this.shapes = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.shapes);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG32UI, 256, shapes.length / 512, 0, gl.RG_INTEGER, gl.UNSIGNED_INT, shapes);
    for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST]]) gl.texParameteri(gl.TEXTURE_2D, name, value);

    gl.bindVertexArray(this.sheets);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.list);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribIPointer(0, 4, gl.UNSIGNED_BYTE, 0, 0);
    gl.vertexAttribDivisor(1, 1);
    this.marks = new Marks(gl, data.blocks);
  }

  buffer(data, kind = this.gl.ARRAY_BUFFER) {
    const { gl } = this, made = gl.createBuffer();
    gl.bindVertexArray(null);
    gl.bindBuffer(kind, made);
    gl.bufferData(kind, data, gl.STATIC_DRAW);
    return made;
  }

  // our picture of all wires goes to our card in slices, so our page stays free
  async take({ across, high, dots }) {
    const { gl } = this, SLICE = 256, photo = gl.createTexture(), more = gl.getExtension("EXT_texture_filter_anisotropic");
    gl.bindTexture(gl.TEXTURE_2D, photo);
    gl.texStorage2D(gl.TEXTURE_2D, Math.floor(Math.log2(across)) + 1, gl.RGBA8, across, high);
    for (let y = 0; y < high; y += SLICE) {
      gl.bindTexture(gl.TEXTURE_2D, photo);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, across, Math.min(SLICE, high - y), gl.RGBA, gl.UNSIGNED_BYTE, dots, y * across * 4);
      await new Promise((go) => setTimeout(go));
    }
    gl.bindTexture(gl.TEXTURE_2D, photo);
    gl.generateMipmap(gl.TEXTURE_2D);
    if (more) gl.texParameteri(gl.TEXTURE_2D, more.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(more.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, name, value);
    this.photo = photo;
  }

  // tiles in sight that are close enough for more detail, row by row as runs of neighbours, what lies in a tile may stick out by a rim and be lifted
  runs(view, least, rim = 0.2, lift = 0) {
    const { data: { nx, ny } } = this, { eye } = view, all = sides(view), out = [];
    const half = TILE / 2 + rim, tall = (TOP + lift) / 2, far = view.fine / least;
    for (let y = 0; y < ny; y++) {
      let from = -1;
      for (let x = 0; x <= nx; x++) {
        const c = [(x + 0.5) * TILE - eye[0], (y + 0.5) * TILE - eye[1], tall - eye[2]];
        const seen = x < nx && Math.hypot(...c.map((v, i) => Math.max(0, Math.abs(v) - (i < 2 ? half : tall)))) < far && sees(all, ...c, half, half, tall);
        if (seen && from < 0) from = x;
        if (!seen && from >= 0) {
          out.push([y * nx + from, y * nx + x]);
          from = -1;
        }
      }
    }
    return out;
  }

  // boxes of these tiles, first tells where each tile begins in a list
  boxes(runs, first, of, [many, kind, bytes], corners = 18) {
    const { gl } = this;
    let all = 0;
    for (const [a, b] of runs) {
      const from = first[of + a], n = first[of + b] - from;
      if (!n) continue;
      gl.vertexAttribPointer(1, many, kind, false, bytes, from * bytes);
      gl.drawElementsInstanced(gl.TRIANGLES, corners, gl.UNSIGNED_SHORT, 0, n);
      all += n;
    }
    return all;
  }

  // values each shader takes
  use(name, view) {
    const { gl, made: { [name]: { program, at } }, data } = this;
    gl.useProgram(program);
    gl.uniformMatrix4fv(at.lens, false, view.matrix);
    gl.uniform3fv(at.eye, view.eye);
    if (at.lamp) gl.uniform3fv(at.lamp, view.lamp);
    if (at.window) gl.uniform3fv(at.window, view.window);
    if (at.size) gl.uniform2f(at.size, data.width, data.height);
    gl.uniform1f(at.fine, view.fine);
    return at;
  }

  // a place to draw, with some samples a dot, or a picture that shaders can read with its depths
  frame(name, w, h, samples) {
    const { gl, frames } = this, old = frames[name];
    if (old?.w === w && old.h === h && old.samples === samples) return old;
    this.free(name);
    const at = gl.createFramebuffer(), parts = [];
    gl.bindFramebuffer(gl.FRAMEBUFFER, at);
    for (const [spot, format] of [[gl.COLOR_ATTACHMENT0, gl.RGBA8], [gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24]]) {
      const part = samples ? gl.createRenderbuffer() : gl.createTexture();
      parts.push(part);
      if (samples) {
        gl.bindRenderbuffer(gl.RENDERBUFFER, part);
        gl.renderbufferStorageMultisample(gl.RENDERBUFFER, Math.min(samples, gl.getParameter(gl.MAX_SAMPLES)), format, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, spot, gl.RENDERBUFFER, part);
      } else {
        gl.bindTexture(gl.TEXTURE_2D, part);
        gl.texStorage2D(gl.TEXTURE_2D, 1, format, w, h);
        for (const side of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, side, format === gl.RGBA8 ? gl.LINEAR : gl.NEAREST);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, spot, gl.TEXTURE_2D, part, 0);
      }
    }
    return frames[name] = { at, parts, w, h, samples };
  }

  free(name) {
    const { gl, frames: { [name]: old } } = this;
    if (!old) return;
    gl.deleteFramebuffer(old.at);
    for (const part of old.parts) old.samples ? gl.deleteRenderbuffer(part) : gl.deleteTexture(part);
    delete this.frames[name];
  }

  copy(from, to, w, h, what) {
    const { gl } = this;
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, from);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, to);
    gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, what, gl.NEAREST);
  }

  // Our scene goes into a picture of its own with as many dots as it may have, and our page always keeps its size,
  // since a new size stops a browser for up to 90 ms. One that stays needs no scene again while light over it changes.
  draw(view, { w, h, samples, stays }) {
    const { gl } = this, name = stays ? "kept" : "quick", to = this.frame(name, w, h, 0), soft = samples ? this.frame("soft", w, h, samples) : to;
    this.scene(view, w, h, soft);
    if (samples) this.copy(soft.at, to.at, w, h, gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (stays) this.free("soft");
    this.shown = to;
    this.touch(view);
  }

  touch(view) {
    const { gl, shown } = this, { width: w, height: h } = gl.canvas;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, w, h);
    this.over(view, w, h, shown);
  }

  scene(view, w, h, frame) {
    const { gl, data } = this, { nx, ny } = data, all = nx * ny;
    view.fine = view.focal * view.best; // dots of one micrometre one micrometre away, in our sharpest picture
    // lamps turn with our camera, so light looks good from anywhere
    const turned = (side, front, high) => {
      const [s, c] = [Math.sin(view.turn), Math.cos(view.turn)], v = [side * c + front * s, front * c - side * s, high], l = Math.hypot(...v);
      return v.map((n) => n / l);
    };
    view.lamp = turned(-0.35, 0.75, 0.75);
    view.window = turned(0.7, 0.3, 0.6);
    const rise = this.rise(view), { near } = rise, shapes = this.gather(view, rise);
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame.at);
    gl.viewport(0, 0, w, h);
    gl.clearColor(4 / 255, 18 / 255, 11 / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.bindVertexArray(this.sheets);
    this.near_ = 0;

    // ---- wires and vias, upper floors first ----
    const tiles = (least, there, rim) => this.runs(view, least, rim, view.eye[2] * 0.25 * (1 - there) ** 2); // a floor on its way out comes towards us
    const ends = [4, gl.UNSIGNED_SHORT, 8], pieces = [4, gl.FLOAT, 16], spots = [2, gl.UNSIGNED_SHORT, 4];
    if (this.runs(view, rise.wires[0]).length) {
      gl.enableVertexAttribArray(1);
      const at = this.use(near > 9 ? "wire" : "farWire", view);
      gl.uniform2f(at.rise, ...rise.wires);
      const corners = rise.now > rise.wires[1] * 1.2 ? 18 : 6;
      for (let floor = 4; floor > 0; floor--) {
        const [low, thick] = FLOORS[floor - 1], there = rise.there[floor - 1];
        if (!there) continue;
        gl.uniform1f(at.there, there);
        gl.uniform1i(at.floor_, floor - 1);
        gl.uniform2f(at.deep, low, thick);
        gl.uniform1f(at.hole, 0);
        if (floor === 4) {
          gl.bindBuffer(gl.ARRAY_BUFFER, this.cut);
          gl.uniform2f(at.unit, 1, 1);
          for (const { wide, first } of this.stripes) {
            gl.uniform1f(at.wide, wide);
            this.boxes(tiles(rise.wires[0], there, wide), first, 0, pieces);
          }
        }
        gl.uniform2f(at.unit, X, Y);
        gl.uniform1f(at.wide, floor === 1 ? 0.08 : 0.1);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.wires);
        this.near_ += this.boxes(tiles(rise.wires[0], there), data.wires.first, (4 - floor) * all, ends, corners);
      }
      if (this.runs(view, rise.vias[0]).length) {
        gl.uniform2f(at.rise, ...rise.vias);
        gl.uniform1f(at.hole, 1);
        gl.uniform1f(at.wide, 0.095);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.vias);
        for (let floor = 3; floor > 0; floor--) {
          const there = rise.there[floor];
          if (!there) continue;
          gl.uniform1f(at.there, there);
          const low = FLOORS[floor - 1][0] + FLOORS[floor - 1][1];
          gl.uniform2f(at.deep, low, FLOORS[floor][0] - low);
          this.near_ += this.boxes(tiles(rise.vias[0], there), data.vias.first, (3 - floor) * all, spots);
        }
      }
    }
    this.cells(view, rise, shapes);

    // ---- memories, then our die and its plate ----
    gl.disableVertexAttribArray(1);
    const at = this.use("memory", view), around = sides(view), [ex, ey, ez] = view.eye;
    gl.uniform2f(at.deep, 0, BLOCK);
    for (const { x, y, size: [wide, high], turn, pins } of data.blocks) {
      if (!sees(around, x / 1000 + wide / 2 - ex, y / 1000 + high / 2 - ey, BLOCK / 2 - ez, wide / 2, high / 2, BLOCK / 2)) continue;
      gl.uniform4f(at.box, x / 1000, y / 1000, x / 1000 + wide, y / 1000 + high);
      gl.uniform2f(at.grid, pins.A_DOUT.length * 4, (1 << pins.A_ADDR.length) / 4);
      gl.uniform1f(at.over, turn.endsWith("S") ? 1 : 0);
      gl.drawElements(gl.TRIANGLES, 18, gl.UNSIGNED_SHORT, 0);
    }
    const die = this.use("die", view);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.photo);
    gl.uniform1i(die.photo, 0);
    gl.uniform2f(die.rise, ...rise.wires);
    gl.uniform1f(die.plate, 0);
    gl.uniform2f(die.deep, -THICK, 0);
    gl.uniform4f(die.box, 0, 0, data.width, data.height);
    gl.drawElements(gl.TRIANGLES, 18, gl.UNSIGNED_SHORT, 0);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.uniform1f(die.plate, 1);
    gl.uniform2f(die.deep, -THICK, -THICK);
    gl.uniform4f(die.box, -1100, -1100, data.width + 1100, data.height + 1100);
    gl.drawElements(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0);
    gl.disable(gl.BLEND);
  }

  // a picture of our scene, darker around a touched net, then light and words over it
  over(view, w, h, { parts }) {
    const { gl, dim, made: { shade: { program, at } } } = this;
    parts.forEach((part, i) => {
      gl.activeTexture(gl.TEXTURE2 + i);
      gl.bindTexture(gl.TEXTURE_2D, part);
    });
    gl.bindVertexArray(this.sheets);
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(program);
    gl.uniform1i(at.photo, 2);
    gl.uniform1f(at.dim, dim);
    gl.uniform1f(at.close, Math.min(1, Math.max(0, Math.log(view.top / view.high) / 1.2)));
    gl.uniform1f(at.head, 56 * h / view.h);
    gl.uniform2f(at.dots, w, h);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.BLEND);
    this.lights(view, w, h);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    this.marks.draw(view, () => this.use("mark", view));
    gl.disable(gl.BLEND);
  }

  // ---- nets that a visitor touches, light comes along from where a net begins ----
  light(boxes, reach) {
    return { buffer: this.buffer(new Float32Array(boxes)), n: boxes.length / 8, reach, front: 0, level: 1 };
  }

  dark(one) {
    this.gl.deleteBuffer(one.buffer);
  }

  lights(view, w, h) {
    const { gl, lit } = this;
    if (!lit.length) return;
    const at = this.use("lit", view);
    gl.blendFuncSeparate(gl.ONE, gl.ONE, gl.ZERO, gl.ONE);
    gl.uniform1i(at.depth, 3);
    gl.uniform2f(at.dots, w, h);
    gl.enableVertexAttribArray(1);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribDivisor(2, 1);
    for (const { buffer, n, front, level } of lit) {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 32, 0);
      gl.vertexAttribPointer(2, 4, gl.FLOAT, false, 32, 16);
      gl.uniform1f(at.front, front);
      gl.uniform1f(at.level, level);
      // a glow goes through whatever lies above, its wire itself does not
      gl.uniform1f(at.glow, 1);
      gl.drawElementsInstanced(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0, n);
      // where its pieces meet a wire is no brighter
      gl.uniform1f(at.glow, 0);
      gl.blendEquation(gl.MAX);
      gl.drawElementsInstanced(gl.TRIANGLES, 18, gl.UNSIGNED_SHORT, 0, n);
      gl.blendEquation(gl.FUNC_ADD);
    }
    gl.disableVertexAttribArray(1);
    gl.disableVertexAttribArray(2);
  }

  // dots of a micrometre from which each sort of shape begins to rise, and where it stands
  rise(view) {
    const { best, unit, high, h } = view, now = best * unit / high, big = Math.max(1, h * best / 1350), near = unit / high;
    // upper floors open one after another as a visitor dives
    const there = OPEN.map(([a, b]) => { const f = Math.min(1, Math.max(0, (b - near) / (b - a))); return f * f * (3 - 2 * f); });
    return { now, near, there, wires: [3.6 * big, 6.5 * big], vias: [13 * big, 20 * big], cells: [15 * big, 26 * big] };
  }

  // cells in sight in order of their kinds, this goes to our graphics card before anything is drawn
  gather(view, rise) {
    const { gl, data: { cells: { at, first }, kinds } } = this, close = this.runs(view, rise.cells[0]), counts = new Uint32Array(kinds.length + 1), seen = [];
    const { eye, right, up, ahead, focal, w, h } = view;
    for (const [a, b] of close) {
      for (let i = first[a] * 4; i < first[b] * 4; i += 4) {
        const wide = kinds[at[i + 2]].wide * SITE, x = at[i] * SITE + wide / 2 - eye[0], y = (at[i + 1] + 0.5) * ROW - eye[1], z = 0.7 - eye[2], big = (wide + ROW) * 0.5;
        const far = ahead[0] * x + ahead[1] * y + ahead[2] * z + big;
        if (Math.abs(right[0] * x + right[1] * y) - big > far * w / 2 / focal || Math.abs(up[0] * x + up[1] * y + up[2] * z) - big > far * h / 2 / focal) continue;
        seen.push(i);
        counts[at[i + 2] + 1]++;
      }
    }
    if (!seen.length) return null;
    for (let k = 0; k < kinds.length; k++) counts[k + 1] += counts[k];
    const next = counts.slice(), out = new Uint16Array(seen.length * 4);
    for (const i of seen) {
      const to = next[at[i + 2]]++ * 4;
      for (let k = 0; k < 4; k++) out[to + k] = at[i + k];
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, this.near);
    gl.bufferData(gl.ARRAY_BUFFER, out, gl.DYNAMIC_DRAW);
    return counts;
  }

  // each shape of these, all cells of one kind at once
  cells(view, rise, counts) {
    if (!counts) return;
    const { gl } = this, at = this.use(rise.near > 16 ? "cell" : "farCell", view), [[m, thick]] = FLOORS;
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.shapes);
    gl.uniform1i(at.shapes, 1);
    gl.uniform2f(at.rise, ...rise.cells);
    gl.uniform2fv(at.deep, [-0.3, 0.32, 0.02, 0.18, 0.02, m - 0.02, m, thick, 0.01, 0.2, 0.01, 0.2]);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.near);
    gl.enableVertexAttribArray(1);
    for (const [k, { first, wide, all, few }] of this.kinds.entries()) {
      const many = counts[k + 1] - counts[k];
      if (!many) continue;
      gl.uniform1i(at.first, first);
      gl.uniform1f(at.wide, wide);
      gl.vertexAttribIPointer(1, 4, gl.UNSIGNED_SHORT, 8, counts[k] * 8);
      const shapes = rise.now > rise.cells[1] ? all : few;
      gl.drawElementsInstanced(gl.TRIANGLES, shapes * 18, gl.UNSIGNED_SHORT, 0, many);
      this.near_ += shapes * many;
    }
  }
}
