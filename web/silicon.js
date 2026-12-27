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
const PHOTO = 4096; // dots across one picture of all wires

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
  static async make(gl, data, small) {
    return new Silicon(gl, data, small, await programs(gl, SHADERS));
  }

  constructor(gl, data, small, made) {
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
    // power stripes of each width, cut into short pieces like all wires, so near ones rise alone
    const cut = [];
    this.stripes = [...new Set(data.stripes.map(([, wide]) => wide))].map((wide) => {
      const from = cut.length / 4;
      for (const [, , x, low, high] of data.stripes.filter(([, one]) => one === wide)) {
        for (let y = low / 1000; y < high / 1000; y += TILE) cut.push(x / 1000, y, x / 1000, Math.min(high / 1000, y + TILE));
      }
      return { wide: wide / 2000, from, n: cut.length / 4 - from };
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
    this.bake(Math.min(small ? PHOTO / 2 : PHOTO, gl.getParameter(gl.MAX_TEXTURE_SIZE)));
  }

  buffer(data, kind = this.gl.ARRAY_BUFFER) {
    const { gl } = this, made = gl.createBuffer();
    gl.bindVertexArray(null);
    gl.bindBuffer(kind, made);
    gl.bufferData(kind, data, gl.STATIC_DRAW);
    return made;
  }

  // drawn part by part, so little memory is needed at once
  bake(across) {
    const { gl, data, made: { bake: { program, at } } } = this, { width, height } = data, high = Math.round(across * height / width), PARTS = 4, wide = across / PARTS;
    this.photo = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.photo);
    gl.texStorage2D(gl.TEXTURE_2D, Math.floor(Math.log2(across)) + 1, gl.RGBA8, across, high);
    // one with four samples a dot, and one that takes a smooth picture from there
    const [soft, plain] = [Math.min(4, gl.getParameter(gl.MAX_SAMPLES)), 0].map((samples) => {
      const frame = gl.createFramebuffer(), dots = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, dots);
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.RGBA8, wide, high);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, dots);
      return { frame, dots };
    });
    const { cells, wires, kinds, nx, ny } = data, all = nx * ny, flat = new Float32Array(cells.of.length * 3);
    for (let i = 0; i < cells.of.length; i++) flat.set([cells.at[i * 4], cells.at[i * 4 + 1], kinds[cells.at[i * 4 + 2]].wide], i * 3);
    const boxes = this.buffer(flat);
    gl.useProgram(program);
    gl.bindVertexArray(this.sheets);
    gl.enableVertexAttribArray(1);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.uniform2f(at.size, width, height);
    gl.viewport(0, 0, wide, high);
    const draw = (from, n, size, kind, step, tone, unit, thick, cell = 0) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, from);
      gl.vertexAttribPointer(1, size, kind, false, step, 0);
      gl.uniform4f(at.tone, ...tone);
      gl.uniform2f(at.unit, ...unit);
      gl.uniform1f(at.wide, thick);
      gl.uniform1f(at.cell, cell);
      gl.drawElementsInstanced(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0, n);
    };
    for (let p = 0; p < PARTS; p++) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, soft.frame);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(at.part, PARTS, p);
      draw(boxes, cells.of.length, 3, gl.FLOAT, 0, [0, 0, 0, 1], [SITE, ROW], 0, 1);
      [[0, 0, 1], [0, 1, 0], [1, 0, 0]].forEach((tone, floor) => {
        const [first, last] = [floor, floor + 1].map((f) => wires.first[f * all]);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.wires);
        gl.vertexAttribPointer(1, 4, gl.UNSIGNED_SHORT, false, 8, first * 8);
        gl.uniform4f(at.tone, ...tone, 0);
        gl.uniform2f(at.unit, X, Y);
        gl.uniform1f(at.wide, 0.13);
        gl.uniform1f(at.cell, 0);
        gl.drawElementsInstanced(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0, last - first);
      });
      gl.bindBuffer(gl.ARRAY_BUFFER, this.cut);
      gl.uniform4f(at.tone, 0, 0, 1, 0);
      gl.uniform2f(at.unit, 1, 1);
      for (const { wide, from, n } of this.stripes) {
        gl.uniform1f(at.wide, wide);
        gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 16, from * 16);
        gl.drawElementsInstanced(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0, n);
      }
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, plain.frame);
      gl.blitFramebuffer(0, 0, wide, high, 0, 0, wide, high, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, plain.frame);
      gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, p * wide, 0, 0, 0, wide, high);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.disable(gl.BLEND);
    for (const { frame, dots } of [soft, plain]) {
      gl.deleteFramebuffer(frame);
      gl.deleteRenderbuffer(dots);
    }
    gl.deleteBuffer(boxes);
    gl.bindTexture(gl.TEXTURE_2D, this.photo);
    gl.generateMipmap(gl.TEXTURE_2D);
    const more = gl.getExtension("EXT_texture_filter_anisotropic");
    if (more) gl.texParameteri(gl.TEXTURE_2D, more.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(more.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, name, value);
  }
}
