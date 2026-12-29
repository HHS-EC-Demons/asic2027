// names of our three memories, one sentence before our chip and one over its wires, solid letters that lie there and turn with a visitor
import { pen } from "./pen.js";
import { LETTER, THICK } from "./shaders.js";

const NAMES = { imem: "Program", dmem: "Data", tape: "Tape" };
const SAID = ["This is our whole chip,", "so zoom in and", "touch any wire"];
const TIP = ["Touch any wire", "to see where it goes"];
const AWAY = 46, LARGE = 60, SPACE = 0.27; // from our chip to its sentence, most of its size, and between two words in ems
const EM = 96, SOFT = 5; // dots of one letter's size, and how far an edge is blurred so a sharp one comes back at any size
const HIGH = 1.3; // height of one line in ems
const TALL = 34, LEAST = 15, MOST = 54; // letters keep about one size in a window, between these many micrometres
const DEEP = 4.6; // where these lie, above power wires that run over a memory
const RISE = 0.14, SINK = 0.08; // seconds to come up and to go
const QUARTER = Math.PI / 2;

export class Marks {
  constructor(gl, blocks) {
    const names = blocks.map(({ name, x, y, size: [w, h] }) => ({ text: Object.entries(NAMES).find(([part]) => name.includes(part))[1], x: x / 1000, y: y / 1000, w, h }));
    const [said, tips] = [SAID, TIP].map((all) => all.map((text) => ({ text }))), list = [...names, ...said, ...tips];
    const font = `700 ${EM}px Saira, sans-serif`, canvas = document.createElement("canvas"), c = pen(canvas), row = Math.ceil(EM * HIGH);
    c.font = font;
    for (const one of list) one.long = c.measureText(one.text).width / EM;
    const wide = canvas.width = Math.ceil((Math.max(...list.map((one) => one.long)) + LETTER.pad * 2) * EM), high = canvas.height = row * list.length;
    c.fillRect(0, 0, wide, high);
    c.font = font;
    c.fillStyle = c.shadowColor = "#fff";
    c.shadowBlur = SOFT * 2;
    c.shadowOffsetX = wide * 2;
    list.forEach((one, i) => {
      c.fillText(one.text, LETTER.pad * EM - wide * 2, row * (i + 1) - LETTER.base * EM);
      one.wide = one.long + LETTER.pad * 2;
      one.box = [0, 1 - (i + 1) / list.length, one.wide * EM / wide, 1 - i / list.length];
    });
    this.map = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.map);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.generateMipmap(gl.TEXTURE_2D);
    for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, name, value);
    canvas.width = canvas.height = 0;
    // a tip lies where a visitor came down to our wires, until one of these is touched
    Object.assign(this, { gl, names, said, tips, most: Math.max(...said.map((one) => one.long)), grow: 0, quarter: null, tip: null, last: null, peak: 0 });
  }

  // letters come up out of a memory or sink back, tells whether these still move
  act(dt, view) {
    const quarter = Math.round(view.turn / QUARTER), near = view.unit / view.high, show = near * LEAST < TALL * 1.15;
    this.quarter ??= quarter;
    const { tip, grow, peak } = this, on = show && quarter === this.quarter, over = Boolean(tip) && view.high < tip.high * 2 && view.high > tip.high / 2;
    const next = (old, up) => (view.calm ? Number(up) : Math.min(1, Math.max(0, old + (up ? dt / RISE : -dt / SINK))));
    this.grow = next(grow, on);
    this.peak = next(peak, over);
    this.last = tip ?? this.last;
    if (!this.grow || view.calm) this.quarter = quarter;
    return this.grow !== grow || this.peak !== peak || show && this.grow < 1;
  }

  draw(view, use) {
    const { gl, names, said, tips, most, grow, peak, last, quarter } = this;
    if (!grow && !peak) return;
    const at = use(), near = view.unit / view.high, [s, c] = [Math.sin(quarter * QUARTER), Math.cos(quarter * QUARTER)].map(Math.round);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.map);
    gl.uniform1i(at.photo, 0);
    gl.uniform4f(at.ways, c, -s, s, c);
    let out;
    const rise = (part) => gl.uniform1f(at.out_, out = 1 - (1 - part) ** 3);
    // letters begin a to a visitor's right and b away from that visitor, both from a middle
    const lay = ({ wide, box }, x, y, deep, em, a, b) => {
      gl.uniform4f(at.from, x + c * a + s * b, y - s * a + c * b, wide, HIGH);
      gl.uniform4f(at.box, ...box);
      gl.uniform1f(at.deep, deep);
      gl.uniform1f(at.em, em);
      gl.uniform1f(at.thick, em * 0.13 * out);
      gl.drawElementsInstanced(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0, LETTER.sheets);
    };
    if (peak) {
      const { x, y, high, turn } = last, long = Math.max(...tips.map((one) => one.long)), em = Math.min(high * 0.045, high * view.w / view.unit * 0.72 / long);
      rise(peak);
      tips.forEach((one, i) => lay(one, x - Math.sin(turn) * high * 0.26, y - Math.cos(turn) * high * 0.26, DEEP, em, long * em / -2, -em * i * HIGH));
    }
    if (!grow) return;
    rise(grow);
    // a name stands on that side of a memory which is nearest
    for (const one of names) {
      const { x, y, w, h, long } = one, [side, tall] = c ? [w, h] : [h, w], rim = 12, em = Math.min(MOST, Math.max(LEAST, TALL / near), (side - rim * 2) / long);
      lay(one, x + w / 2, y + h / 2, DEEP, em, rim - side / 2, rim + em * 0.08 - tall / 2);
    }
    // our sentence lies on our plate before that side of our chip which is nearest, in two lines along a long side and in three along a short one,
    // and there all lines begin a little further in, since near ones are larger and so go out to a visitor's left
    const { width, height } = view, [side, tall, from] = c ? [width, height, 0] : [height, width, 1.4], em = Math.min(LARGE, Math.max(LEAST, TALL / near), side / (from + most));
    said.forEach((one, i) => {
      const row = c ? Math.min(i, 1) : i, a = c && i > 1 ? said[1].long + SPACE : from;
      lay(one, width / 2, height / 2, -THICK, em, a * em - side / 2, -tall / 2 - AWAY - em * (0.75 + row * HIGH));
    });
  }
}
