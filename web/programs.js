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

// ---- a pick of a visitor ----
const texts = new Map(); // sources by name
function text(name) {
  if (!texts.has(name)) {
    const file = fetch(`programs/${name}.s`).then((answer) => (answer.ok ? answer.text() : Promise.reject(new Error("no such file"))));
    texts.set(name, file);
    file.catch(() => texts.delete(name));
  }
  return texts.get(name);
}

const option = (value, textContent = value) => make("option", { value, textContent });

async function open() {
  waves ??= new Talk($("pins"), [], { idle: "Waves show here once both programs run" });
  const [rules, table, list] = await Promise.all([import("./duo.js"), import("./pairs.js"), fetch("programs/list.json").then((answer) => answer.json())]);
  const names = list.map((name) => name.replace(/\.s$/, "")), devices = Object.entries(GUESTS).map(([value, name]) => option(`+${value}`, name));
  steer(waves, { moved: move });
  for (const { group, name } of table.PAIRS) {
    if (group) field.pair.append(make("optgroup", { label: group }));
    field.pair.lastChild.append(option(name));
  }
  sides[0].program.append(...names.map((name) => option(name)));
  sides[1].program.append(devices.shift(), make("optgroup", { label: "Simulated devices" }, ...devices), make("optgroup", { label: "Our programs" }, ...names.map((name) => option(name))));
  [duo, pairs] = [rules, table.PAIRS];
}

export async function openPrograms(link) {
  try {
    await (ready ??= open());
  } catch {
    ready = null; // a next visit tries again
    return fail("Our programs did not load", "Check your connection, then reload this page.");
  }
  const wanted = pairs.find(({ name }) => name === link?.get("pair"));
  if (wanted ? wanted === pair : talk) return sync();
  await pick(wanted ?? pairs.find(({ name }) => name === FIRST) ?? pairs[0]);
}

// all fields say what our table says of a talk
async function pick(wanted) {
  const { a, b, wires, say, quick = [], ms } = wanted, files = await got([a, b]);
  if (!files) return;
  pair = wanted;
  sides.forEach((side, i) => {
    side.program.value = [a, b][i];
    side.input.value = say[i];
    fill(side, duo.quicker(files[i], quick[i] ?? {}));
  });
  field.wires.value = wires;
  asIs = typed();
  sync(ms);
  start();
}

// sources of some programs, or nothing if a visitor picked something else meanwhile
async function got(names) {
  const my = ++turn;
  try {
    const files = await Promise.all(names.map(text));
    return my === turn && files;
  } catch {
    if (my === turn) fail("Our programs did not load", "Check your connection, then try again.");
  }
}

function fill(side, source) {
  Object.assign(side.source, { value: source, scrollTop: 0 });
  side.holds = side.program.value; // whose text a visitor sees and may have changed
}

// a talk or a time of our table which no option holds gets one of its own
function sync(ms = field.span.selectedOptions[0]?.dataset.own === undefined ? field.span.value : 1) {
  for (const [select, value, name] of [[field.pair, pair?.name ?? "", "Your own"], [field.span, String(ms), `${ms} ms`]]) {
    select.querySelector("[data-own]")?.remove();
    if (![...select.options].some((o) => o.value === value)) {
      const own = option(value, name);
      own.dataset.own = "";
      select.prepend(own);
    }
    select.value = value;
  }
  for (const el of [sides[1].source, sides[1].input.parentElement, field.wires.parentElement]) el.hidden = !!alone();
  history.replaceState(null, "", `#${new URLSearchParams({ view: "programs", ...(pair && { pair: pair.name }) })}`);
}

// another program takes a place, and if our table knows a talk with this program, all other fields follow
// a program of chip A brings its partner, while one of chip B never changes chip A
async function swap(i) {
  const [a, b] = sides.map(({ program }) => program.value), known = pairs.find((p) => p.a === a && p.b === b) ?? pairs.find((p) => !i && p.a === a);
  if (known) return pick(known);
  const other = pairs.find((p) => p.b === a && (!i || p.a === b)); // here this program is at home on chip B, or chip A
  if (other) return pick(other).then(() => show(1 - i));
  if (field.wires.value === pair?.wires) field.wires.value = ""; // pins of one name join
  pair = null;
  if (i) sides[1].input.value = "";
  else sides[1].program.value = DEVICE[a] ?? "+none";
  const words = WORDS[`${a} ${sides[1].program.value}`];
  if (!i || words) sides[0].input.value = words ?? "";
  sync();
  const late = sides.filter(({ program, holds }) => program.value !== holds && program.value[0] !== "+"), files = await got(late.map(({ program }) => program.value));
  if (!files) return;
  late.forEach((side, k) => fill(side, files[k]));
  start();
}

function show(i) {
  sides.forEach(({ key, box }, k) => {
    key.setAttribute("aria-pressed", k === i);
    box.hidden = k !== i;
  });
}

// ---- one run ----
function start() {
  if (!duo) return;
  turn++;
  const guest = alone(), both = sides.slice(0, guest ? 1 : 2), wires = field.wires.value;
  const mine = talk = { one: !!guest, some: !!guest || !wires.trim(), pair: typed() === asIs ? pair : null, names: !guest ? ["chip A", "chip B"] : guest === "none" ? ["our chip"] : ["our chip", "device"],
    nets: [], progs: [], asked: [], words: both.map(() => []), trace: { clock: 0, from: null, wires: null, all: Array.from({ length: duo.CHANGE - 1 }, () => new Levels(MOST)) } };
  waves.clear();
  $("where").value = 0;
  $("when").textContent = time(0);
  $("heard").replaceChildren();
  $("inside").hidden = true;
  for (const [i, { source, input, program }] of both.entries()) {
    try {
      mine.progs.push(assemble(source.value, `${program.value}.s`));
      mine.asked.push(duo.orders(input.value).q.filter(([q]) => q === 0).length);
    } catch (e) {
      const whose = guest ? "" : ` of ${mine.names[i]}`;
      show(i);
      if (e.line) showLine(source, e.line);
      else input.focus();
      return fail(e.line ? `Fix line ${e.line}${whose}, then press Run` : `Change Input${whose}, then press Run`, e.message);
    }
  }
  try {
    mine.nets = guest ? Array.from({ length: duo.ALL }, (_, pin) => ({ name: "", pins: [pin] })) : duo.nets(wires);
  } catch (e) {
    field.wires.focus();
    return fail("Change Wires, then press Run", e.message);
  }
  setRows();
  busy(true);
  say(mine.pair?.tells ?? (guest ? "Your program runs" : "Both programs run"), `${sizes()} run for ${span()}.`);
  hears();
  post({ sides: both.map(({ program, source, input }) => ({ name: `${program.value}.s`, source: source.value, input: input.value })), wires, kind: guest || "none", clocks: Number(field.span.value) * MS },
    (m) => mine === talk && hear(m));
}

function hear(m) {
  if (m.error) return fail("This run stopped", m.error);
  if (m.trace) grow(m);
  if (m.result) finish(m.result);
}

const sizes = () => `${talk.progs.map((prog) => prog.code.length).join(" and ")} instructions`, span = () => `${Number(field.span.value)} ms`;

// waves and words come while both chips talk
function grow({ trace: { wires, clock }, from, words }) {
  const { trace } = talk;
  words.forEach((some, i) => talk.words[i].push(...some));
  if (words.some((some) => some.length)) hears();
  for (let i = 0; i < wires.length; i += duo.CHANGE) trace.all.forEach((levels, k) => levels.addLevels(wires[i], wires[i + 1 + k]));
  trace.clock = clock;
  if (from === null) return;
  for (const part of ["program", "chip"]) loading.tell(part);
  if (trace.from === null) {
    Object.assign(trace, { from, wires: trace.all });
    Object.assign(waves, { trace, zero: from });
    waves.show(from, from + Number(field.span.value) * MS);
  }
  setRows();
  waves.head = clock;
  waves.queue();
  $("when").textContent = time(clock - from);
}

function busy(on) {
  $("go").textContent = on ? "Stop" : "Run";
  for (const el of document.querySelectorAll("#moves :is(button, input)")) el.disabled = on || !talk?.trace.wires;
}

function say(text, more) {
  if ($("note").textContent !== text) $("note").textContent = text;
  $("more").textContent = more;
}

function fail(text, more) {
  say(text, /[.]$/.test(more) ? more : `${more}.`);
  busy(false);
  loading.open();
}

function finish(result) {
  const { pair, trace, one } = talk, heard = hears(result.sides), ran = `${sizes()} ran for ${span()}`;
  const late = pair ? -1 : result.sides.findIndex(({ left }, i) => left && left < talk.asked[i]), { left } = result.sides[late] ?? {};
  const more = left ? `${ran}. ${one ? "Our chip" : sides[late].name} has ${left} word${left > 1 ? "s" : ""} left, so pick more time`
    : !heard.length ? `${ran}, and no word came out` : pair && heard.every(({ right }) => right) ? `${ran}, and each word arrived` : ran;
  say(pair?.tells ?? (one ? "Your program ran" : "Both programs ran"), `${more}.`);
  $("inside").hidden = false;
  $("inside").querySelector("div").replaceChildren(...result.sides.map((side, i) => inside(side, talk.progs[i], one ? "Our chip" : `${sides[i].name}, ${sides[i].program.value}`)));
  setRows();
  busy(false);
  move(trace.clock);
}
