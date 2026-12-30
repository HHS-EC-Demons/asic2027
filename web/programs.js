// view two, two of our chips speak a protocol with each other, and a visitor may change both programs
import { assemble } from "./asm.js";
import { time, Waves } from "./draw.js";
import { cancel, post } from "./job.js";
import * as loading from "./loading.js";
import { GUESTS } from "./run.js";
import { steer } from "./steer.js";
import { Levels } from "./trace.js";

const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...kids) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids);
  return el;
};
const hex = (v) => v.toString(16).toUpperCase().padStart(4, "0");
const MS = 60000;
const FIRST = "I2C memory"; // what our chips speak first

// what a host says where chip A meets a simulated device and no chip B, and a device for a program no other one of ours speaks with
const WORDS = { "i2c_ctrl +memory": "0x1A0 0x10 0xDE 0xAD 0x25A 0x1A0 0x11 0x1A1 0x400 0xE00", "spi_ctrl +flash": "0x9F 0 0 0x100" };
const DEVICE = { trace: "+uart" };

const form = $("editor"), field = form.elements;
const sides = ["a", "b"].map((k, i) => ({
  name: `Chip ${"AB"[i]}`, key: document.querySelector(`#who [data-chip=${k}]`), box: document.querySelector(`#sides [data-of=${k}]`),
  program: field[`${k}-program`], input: field[`${k}-input`], source: field[`${k}-source`],
}));
const fields = [...sides.flatMap(({ input, source }) => [input, source]), field.wires], typed = () => fields.map((el) => el.value).join("\n");
const alone = () => sides[1].program.value[0] === "+" && sides[1].program.value.slice(1); // a device beside chip A, where no chip B is
const MOST = 32; // wires with levels of their own
let waves = null;
let duo = null, pairs = []; // rules for wires and words, and all talks our two chips know, which only this view loads
let ready = null;
let pair = null, asIs = ""; // what a visitor picked, until another program takes a place, and what our table says there
let talk = null; // what this run showed so far
let turn = 0; // counts picks, so files of an older one change nothing

// ---- each wire over time, in a colour of whichever chip speaks ----
class Talk extends Waves {
  side() {
    return 14 + Math.max(42, ...this.rows.map(({ label, pins }) => Math.max(this.long(label), this.high ? this.long(pins.join("  ")) : 0)));
  }

  drawRun() {
    const { ctx, color } = this;
    for (const row of this.rows) for (const [ink, from, to] of this.inks(row.mine, row.yours)) this.wave(row, row.level, ink, from, to);
    this.dim();
    let x = this.gutter;
    for (const [i, name] of talk.names.entries()) {
      ctx.fillStyle = i ? color.silk : color.accent;
      ctx.fillText(name, x, 13);
      x += this.long(name) + 16;
    }
  }

  axis() {
    if (this.trace) super.axis(); // no time stands here before a run
  }

  label({ y, h, label, pins }) {
    const { ctx, color } = this, middle = y + h / 2 + 0.5, two = this.high && pins.join("");
    ctx.fillStyle = color.silk;
    ctx.fillText(label, 0, two ? middle - 8 : middle);
    if (!two) return;
    ctx.fillStyle = color.accent;
    ctx.fillText(pins[0], 0, middle + 9);
    ctx.fillStyle = color.silk;
    ctx.fillText(pins[1], pins[0] ? this.long(`${pins[0]}  `) : 0, middle + 9);
  }
}

// a row for each wire, then one for each pin outside of these which moved
function setRows() {
  const { nets, trace, one, some } = talk, { named, ALL } = duo, [first, second, level, mine, yours] = trace.wires ?? [], moved = (wire) => wire.n > wire.before(trace.from);
  const of = (net, chip) => net.pins.filter((p) => Math.floor(p / ALL) === chip).map((p) => named(p % ALL)).join(" ");
  let shown = nets.map((net, k) => ({ label: net.name || named(net.pins[0] % ALL), pins: one ? ["", ""] : [of(net, 0), of(net, 1)], level: level?.wires[k], mine: mine?.wires[k], yours: yours?.wires[k] }));
  if (some) shown = shown.filter((row) => row.level && moved(row.level));
  if (trace.wires && !one) [first, second].forEach((pins, chip) => {
    for (let bit = 0; bit < ALL; bit++) {
      const level = pins.wires[bit], drives = bit < 8 ? pins.wires[ALL + bit] : ALWAYS;
      if (!moved(level) || nets.some((net) => net.pins.includes(chip * ALL + bit))) continue;
      shown.push({ label: named(bit), pins: chip ? ["", "chip B"] : ["chip A", ""], level, mine: chip ? NEVER : drives, yours: chip ? drives : NEVER });
    }
  });
  if (shown.length === waves.rows.length && shown.every((row, i) => row.label === waves.rows[i].label && row.level === waves.rows[i].level)) return;
  const n = Math.max(1, shown.length), tall = n > 8 ? 30 : n > 4 ? 46 : n > 2 ? 56 : 74;
  waves.rows = shown;
  waves.high = tall > 40; // room for names of pins too
  $("pins").style.height = `${52 + n * tall}px`;
  waves.resize();
}
const still = (level) => ({ level: () => level, before: () => 0, at: [] });
const ALWAYS = still(1), NEVER = still(0);
