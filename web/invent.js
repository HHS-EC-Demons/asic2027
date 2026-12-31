// view three, a visitor makes up a protocol and two of our chips speak it on shared wires, or our chip learns this from two strangers
import { change, CHECKS, CODES, EXAMPLE, RATES, read } from "./choices.js";
import { time, Waves } from "./draw.js";
import { cancel, post } from "./job.js";
import * as loading from "./loading.js";
import { showLine } from "./programs.js";
import { steer } from "./steer.js";
import { Levels } from "./trace.js";

const $ = (id) => document.getElementById(`talk-${id}`);
const make = (tag, props = {}, ...kids) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids);
  return el;
};
const MS = 60000;
const ROW = 74, BOXES = 34, ROOM = 52; // heights of one wire, of all parts of a message, and of numbers above and times below
const A = 8, B = 16; // which wires each chip drives comes behind their levels

const form = $("form"), field = form.elements;
let waves = null;
let talk = null; // what this run showed so far
let seat = null; // message in view, or null for a whole run
let playing = null;

// ---- what both chips drive over time ----
class Wires extends Waves {
  drawRun() {
    const { ctx, color, trace } = this;
    talk.turns.forEach((turn, i) => {
      const [a, b] = span(turn).map((clock) => Math.min(this.w, Math.max(this.gutter - 5, this.x(clock))));
      if (b <= a) return;
      ctx.fillStyle = color.band;
      ctx.fillRect(a, 0, b - a, this.bottom);
      const names = turn.frames.filter(({ at, long }, k) => {
        const text = `${talk.listens ? "stranger" : "chip"} ${"AB"[k]}`, x = Math.max(this.gutter, this.x(at) + 1);
        if (this.long(text) > Math.min(this.w, this.x(at + long)) - x) return false;
        ctx.fillStyle = k ? color.silk : color.accent;
        ctx.fillText(text, x, 13);
        return true;
      });
      if (names.length || this.long(i + 1) > b - a - 14) return;
      ctx.fillStyle = color.dim;
      ctx.fillText(i + 1, a + 7, 13);
    });
    for (const row of this.rows) if (!row.tall) for (const [ink, from, to] of this.inks(trace.wires[A + row.wire], trace.wires[B + row.wire])) this.wave(row, trace.wires[row.wire], ink, from, to);
    for (const turn of talk.turns) turn.frames.forEach((frame, i) => this.boxes(frame, i ? color.silk : color.accent));
    for (const { at, wire, clocks } of talk.noise) this.cross(this.x(at + clocks / 2), this.rows[wire].y + this.rows[wire].h / 2, true);
    this.dim();
  }

  // parts of a message below its bits, and quieter ones for what only our chips need
  boxes({ at, long, parts }, ink) {
    const { ctx, color } = this, { y, h } = this.rows.at(-1);
    if (this.x(at + long) < this.gutter || this.x(at) > this.w) return;
    for (const { name, value, from, to } of parts) {
      const a = Math.max(this.gutter - 5, this.x(at + from) + 1), b = Math.min(this.w, this.x(at + to) - 1);
      if (b - a < 1) continue;
      const plain = name !== "lead" && name !== "check"; // names our compiler keeps for itself
      ctx.fillStyle = plain ? ink : color.lane;
      ctx.fillRect(a, y + 2, b - a, h - 6);
      ctx.fillStyle = plain ? color["on-accent"] : ink;
      const text = [`${name} ${value ?? ""}`.trim(), `${value ?? ""}`].find((t) => t && this.long(t) < b - a - 8);
      if (text) ctx.fillText(text, (a + b - this.long(text)) / 2, y + h / 2);
    }
  }
}

// from a bit before a message until its answer has ended, or until chip A gave up
function span({ end, state, frames }) {
  const [ask] = frames, last = frames.at(-1), room = Math.max(3 * ask.bit, 0.03 * (last.at + last.long - ask.at));
  return [ask.at - room, talk.sheet.answers && frames.length < 2 && state === 2 ? end : last.at + last.long + room];
}

// ---- three choices and a text say one thing ----
const group = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, ",");
const NAMES = { crc: "CRC", sum: "Sum", xor: "XOR" };

function fill() {
  const options = (all) => Object.entries(all).map(([value, textContent]) => make("option", { value, textContent }));
  field.code.append(...options(CODES));
  field.rate.append(...RATES.map((rate) => make("option", { value: rate, textContent: group(rate) })));
  field.check.append(...options(CHECKS));
}

// a value of a visitor or of a lottery gets an option of its own
function sync() {
  const now = read(field.sheet.value);
  for (const [key, value] of Object.entries(now)) {
    const select = field[key], text = String(value);
    select.querySelector("[data-own]")?.remove();
    if (![...select.options].some((o) => o.value === text)) {
      const [kind, bits] = text.split(" "), name = key === "rate" ? group(text) : [NAMES[kind] ?? kind, bits].join(" ");
      const own = make("option", { value: text, textContent: name || "None" });
      own.dataset.own = "";
      select.append(own);
    }
    select.value = text;
  }
}

// ---- a link holds a language and its numbers ----
function toLink() {
  history.replaceState(null, "", `#${new URLSearchParams({ view: "invent", ...((talk.listens || talk.learned) && { learn: 1 }), seed: talk.seed, sheet: talk.text })}`);
}

const fresh = () => crypto.getRandomValues(new Uint32Array(1))[0];

export function openInvent(link) {
  if (!waves) {
    waves = new Wires($("lines"), [], { idle: "Bits show here once both programs run" });
    steer(waves, { moved: (clock) => (stopPlay(), move(clock)), page });
    fill();
    field.sheet.value = EXAMPLE;
  }
  const sheet = link?.get("sheet");
  if (sheet) field.sheet.value = sheet;
  sync();
  if (sheet || !talk) (link?.has("learn") ? listen : start)({ seed: Number(link?.get("seed")) || 1 });
}

// ---- one run ----
function begin(more) {
  stopPlay();
  quit();
  waves.clear();
  talk = { text: field.sheet.value, noise: [], trace: new Levels(24), zero: null, turns: [], sheet: null, result: null, ...more };
  seat = null;
  $("turns").replaceChildren();
  $("programs").hidden = true;
  $("learned").hidden = !talk.learned;
  $("head").value = 0;
  $("time").textContent = time(0);
  return talk;
}

function start({ draw, seed = fresh(), noise = [], learned, scale } = {}) {
  const old = talk, mine = begin({ seed, noise, learned, scale });
  if (old || draw) say(draw ? "Making up a language" : learned ? "Our compiler writes a program from learned lines" : "Our compiler writes two programs");
  busy(true);
  post({ talk: draw ? { draw, seed } : { text: mine.text, learned, scale, seed, noise } }, (m) => mine === talk && hear(m));
}

// two strangers speak, and our chip has no idea of this language
let recorder = null; // a program which records four wires
async function listen({ seed = fresh() } = {}) {
  const mine = begin({ seed, listens: true });
  say("Two strangers speak your language, and our chip only listens");
  busy(true);
  recorder ??= fetch("programs/ear.s").then((got) => (got.ok ? got.text() : Promise.reject(new Error(got.status))));
  const source = await recorder.catch(() => (recorder = null));
  if (mine !== talk) return;
  if (!source) return fail({ error: "A part of our page did not load. Check your connection, then press Learn by ear again" });
  post({ heard: { text: mine.text, seed, source } }, (m) => mine === talk && hear(m));
}

function hear(m) {
  if (m.error) return fail(m);
  if (m.text) {
    talk.text = field.sheet.value = m.text;
    sync();
  }
  if (m.sheet) {
    talk.sheet = m.sheet;
    talk.messages = m.messages;
    waves.rows = [...m.sheet.wires.map((label, wire) => ({ label, wire })), { tall: BOXES }];
    $("lines").style.height = `${ROOM + BOXES + ROW * m.sheet.wires.length}px`;
    toLink();
  }
  if (m.programs) showPrograms(talk.programs = m.programs);
  if (m.turn) (talk.listens ? talk.turns.push(m.turn) : add(m.turn));
  if (m.trace) grow(m);
  if (m.result) (talk.listens ? study(m.result) : finish(m.result));
}

// a program on a host reads what our chip heard, which takes from no time to half a minute
let learner = null;
function quit() {
  learner?.terminate();
  learner = null;
}

function study({ lines, of, scale }) {
  talk.scale = scale;
  const words = lines.reduce((n, line) => n + line.split(" ").length, 0);
  say("Now a program works out your language", `All it gets is ${group(words)} words from our chip, for ${group(of)} level changes.`);
  learner = new Worker(new URL("learnworker.js", import.meta.url), { type: "module" });
  const over = (m) => {
    quit();
    taught(m);
  };
  learner.onmessage = ({ data }) => over(data);
  learner.onerror = () => over({ error: "A part of our page did not load. Check your connection, then press Learn by ear again" });
  learner.postMessage({ lines, text: talk.text, scale });
}

// waves come while both chips talk, and our view goes along with each message
function grow({ trace: { wires }, clock, from }) {
  const { trace } = talk;
  for (let i = 0; i < wires.length; i += 2) trace.addLevels(wires[i], wires[i + 1]);
  trace.clock = clock;
  if (from === null) return;
  for (const part of ["program", "chip"]) loading.tell(part);
  waves.trace = trace;
  waves.zero = talk.zero = from;
  waves.head = clock;
  const last = talk.turns.at(-1), [at, end] = last ? span(last) : [from, from];
  const now = talk.listens ? from : clock > end + 6000 ? end : at; // a next message shows once some of it is here, and all our chip heard so far stays in view
  waves.show(now, Math.max(clock, now + 0.4 * MS));
  clockText();
  if (talk.listens) say("Two strangers speak your language, and our chip only listens", `Message ${Math.min(talk.turns.length + 1, talk.messages)} of ${talk.messages}`);
  else if (!talk.result) say(`Message ${Math.min(talk.turns.length + 1, 6)}`);
}

function busy(on) {
  $("run").textContent = on ? "Stop" : "Run";
  for (const el of document.querySelectorAll("#talk-controls :is(button, input), #talk-flip")) el.disabled = on || !talk?.result;
  $("learn").disabled = $("own").disabled = on;
  if (talk?.listens) $("flip").disabled = true; // strangers do not say it again
}

function say(text, more = "") {
  if ($("says").textContent !== text) $("says").textContent = text;
  $("more").textContent = more;
}

const NEXT = { fast: "Take a lower rate", slow: "Take a higher rate", long: "Send fewer words" };

function fail({ error, limit, wrong }) {
  const line = /^line (\d+)/.exec(error), [start = "", kind] = /^too (fast|slow|long), /.exec(error) ?? [];
  const why = error.slice(start.length);
  if (limit) say(kind ? `Too ${kind} for our chip` : "This language is beyond our chip", `${why[0].toUpperCase()}${why.slice(1)}. ${NEXT[kind] ?? "Change your text"}, then press Run.`);
  else if (wrong) say("Our chip learned this language wrongly", "Chip B would not understand it, so press Learn by ear and hear two other strangers.");
  else if (line) say(`Mend line ${line[1]}, then press Run`, `${error.slice(line[0].length + 1).trim()}.`);
  else say("This run stopped", /[.]$/.test(error) ? error : `${error}.`);
  if (line) showLine(field.sheet, Number(line[1]));
  busy(false);
  loading.open();
}

function finish({ unsaid }) {
  talk.result = true;
  talk.unsaid = unsaid;
  const { noise: [flip], turns } = talk;
  const hit = flip ? turns.findIndex((turn) => flip.at >= turn.at && flip.at < turn.end) : 0; // a first message is short enough to see each bit
  verdict(turns[hit]);
  busy(false);
  see(Math.max(0, hit));
}

// ---- what came out ----
const ORDER = ["wires", "code", "rate", "rest", "order", "lead", "parity", "stuff", "select", "send", "reply", "check", "gap"]; // as people write these lines
const place = (line) => ORDER.indexOf(line.split(" ")[0]);

// our learner wrote a language down, or tells why not
function taught({ learned, wrong, unknown, error }) {
  if (error) return fail({ error });
  talk.result = true;
  if (unknown) say("Our chip could not learn this language", `${unknown[0].toUpperCase()}${unknown.slice(1)}.`);
  else {
    talk.learned = learned.trim().split("\n").sort((a, b) => place(a) - place(b)).join("\n");
    $("learned").querySelector("pre").textContent = talk.learned;
    $("learned").hidden = false;
    if (wrong) say("Our chip misheard your language", "These lines fit what was heard but not what you wrote, so press Learn by ear to hear two other strangers.");
    else say("Our chip learned your language by listening", "Names and some borders differ from yours, since wires carry only bits.");
  }
  busy(false);
  $("own").disabled = wrong === true;
  see(0, true);
}

function verdict(hit) {
  const { text, programs, turns, sheet, noise, learned, unsaid } = talk, good = turns.filter((turn) => turn.right).length, two = sheet.answers;
  if (learned && !noise.length) {
    if (good < turns.length + unsaid) return say(`Our chip got ${good} of ${turns.length + unsaid} messages right`, "Our strangers never used some part of your language, so our chip could not hear about it.");
    return say(`Our chip replaced chip A, and all ${good} messages came through`, `This program has ${programs[0].size} instructions and comes from learned lines alone.`);
  }
  if (!noise.length) {
    const all = good === turns.length;
    if (!all) return say(`Only ${good} of ${turns.length} messages came through`, "Our compiler made a mistake here, so please send us this link.");
    const lines = text.split("\n").filter((line) => line.replace(/#.*/, "").trim()).length;
    return say(`Both chips speak your language, and ${good < 3 ? ["", "one message", "both messages"][good] : `all ${good} messages`} came through`, `Our compiler turned these ${lines} lines into two programs, ${programs.map((p) => p.size).join(" and ")} instructions long.`);
  }
  const rest = turns.filter((turn) => turn !== hit && turn.right).length, others = `All ${rest} other messages came through.`;
  const more = rest === turns.length - 1 ? others : `${rest} of ${turns.length - 1} other messages came through.`;
  if (!hit || hit.right) return say("Your flip changed nothing", `No chip read this wire at that moment. ${more}`);
  if (hit.state === 2 || !two && !hit.heard) return say(two ? "Chip B noticed your flip and gave no answer" : "Chip B noticed your flip and dropped this message", more);
  if (hit.state === 1) return say("Chip A noticed your flip in this answer", more);
  return say("A wrong number got through", sheet.checked ? "Some damage looks right to a check." : "Your language has no check, so nobody could notice.");
}

const told = (names, lists) => names.map((name, i) => `${name} ${lists[i].join(" ")}`).join(", ");

function add(turn) {
  const { sheet, turns } = talk, n = turns.push(turn);
  turn.asks = !turn.said ? "a message chip B dropped" : sheet.send.length ? told(sheet.send, turn.said) : "a signal";
  const heard = turn.heard && String(turn.heard) !== String(turn.said) ? `heard ${told(sheet.send, turn.heard)}` : "";
  const answer = turn.answer ? sheet.reply.length ? told(sheet.reply, turn.answer) : turn.right ? "heard all of this" : "dropped this" : turn.state === 1 ? "a broken answer" : "no answer";
  const button = make("button", { type: "button", ariaLabel: `Message ${n}, chip A sends ${turn.asks}, chip B ${heard || answer}`, onclick: () => (stopPlay(), see(n - 1)) },
    make("span", { textContent: n }), make("span", { className: "a", textContent: turn.asks }),
    make("span", { className: turn.right ? "b" : "b bad", textContent: heard || answer }));
  turn.button = button;
  $("turns").append(make("li", {}, button));
}

function showPrograms(programs) {
  $("programs").hidden = false;
  $("programs").querySelector("div").replaceChildren(...programs.map(({ text, size }, i) => {
    const name = `Chip ${"AB"[i]}, ${size} instructions`;
    return make("section", {}, make("h2", { textContent: name }), make("pre", { tabIndex: 0, ariaLabel: name, textContent: text }));
  }));
}

// ---- time ----
function clockText() {
  $("time").textContent = time(waves.head - waves.zero);
  $("head").value = (waves.head - waves.zero) / (talk.trace.clock - waves.zero) * $("head").max;
}

function move(clock) {
  waves.move(clock);
  clockText();
}

// one message fills our view
function see(i, soft = false) {
  seat = i;
  talk.turns.forEach(({ button }, k) => (k === i ? button?.setAttribute("aria-current", "true") : button?.removeAttribute("aria-current")));
  const [from, to] = span(talk.turns[i]).map(Math.round);
  waves[soft && !calm.matches ? "glide" : "show"](from, to);
  move(to);
}

function page(by) {
  if (!talk?.result) return;
  stopPlay();
  see(Math.min(talk.turns.length - 1, Math.max(0, (seat ?? 0) + by)));
}

function play() {
  if (playing) return stopPlay();
  const { from, to } = waves, end = Math.min(to, talk.trace.clock);
  if (waves.head >= end - 1) waves.head = from;
  $("play").textContent = "Pause";
  let last = performance.now();
  const step = (t) => {
    playing = requestAnimationFrame(step);
    if (calm.matches && t - last < 500) return; // steps instead of motion
    const clock = waves.head + (t - last) / 3000 * (to - from); // one view takes 3 s
    last = t;
    move(Math.min(end, clock));
    if (clock >= end) stopPlay();
  };
  playing = requestAnimationFrame(step);
}

function stopPlay() {
  cancelAnimationFrame(playing);
  playing = null;
  $("play").textContent = "Play";
}

// ---- damage ----
// one bit under our cursor, or one of what chip A sends in this message if nobody talks there
function flip() {
  const { sheet: { wires }, turns, seed, learned, scale } = talk, all = turns.flatMap(({ frames }) => frames.map((frame, i) => ({ ...frame, wire: Math.max(i && wires.indexOf("back"), wires.indexOf("data")) })));
  let clock = waves.head, frame = all.find((f) => clock >= f.at && clock < f.at + f.long);
  if (!frame) {
    const [ask] = turns[seat ?? 0].frames, open = ask.parts.filter((part) => part.name !== "lead" && part.name !== "check"), { from, to } = open.at(-1) ?? ask.parts.at(-1);
    frame = all.find((f) => f.at === ask.at);
    clock = ask.at + (from + to) / 2;
  }
  const { at, bit, wire } = frame;
  start({ seed, learned, scale, noise: [{ at: Math.round(at + Math.floor((clock - at) / bit) * bit), wire, clocks: Math.round(bit) }] });
}

// ---- wiring ----
const calm = matchMedia("(prefers-reduced-motion: reduce)");

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const below = e.submitter !== $("run"); // our second key sits below a text on narrow pages
  if (below) $("out").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
  if (below || $("run").textContent === "Run") return start();
  cancel();
  quit();
  fail({ error: "You stopped it. Press Run to start again" });
});
for (const key of ["code", "rate", "check"]) field[key].onchange = () => {
  field.sheet.value = change(field.sheet.value, key, field[key].value);
  sync();
  start();
};
field.sheet.addEventListener("input", sync);
$("draw").onclick = () => start({ draw: String(fresh()) });
$("play").onclick = play;
$("flip").onclick = flip;
$("learn").onclick = () => listen();
$("own").onclick = () => start({ learned: talk.learned, scale: talk.scale });
$("head").oninput = () => {
  stopPlay();
  move(Math.round(waves.zero + $("head").value / $("head").max * (talk.trace.clock - waves.zero)));
};
for (const b of document.querySelectorAll("#talk-controls [data-by]")) b.onclick = () => waves.zoom(Number(b.dataset.by));
