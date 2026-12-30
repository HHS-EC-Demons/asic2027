// view one, a visitor hides a device on four wires and chip names it
import { SLOTS, assemble } from "./asm.js";
import { context } from "./context.js";
import { BAUDS } from "./devices.js";
import { time, Waves } from "./draw.js";
import { cancel, post } from "./job.js";
import { openInvent } from "./invent.js";
import * as loading from "./loading.js";
import { code } from "./names.js";
import { meaning } from "./meaning.js";
import { cells, long, Plan, reason, roles, sameGuess, short } from "./nine.js";
import { Own } from "./own.js";
import { openPrograms } from "./programs.js";
import { isTall, shots } from "./shots.js";
import { steer } from "./steer.js";
import { BIT, spare, Trace } from "./trace.js";
import { MOST, paced, truth, typed } from "./unknown.js";

const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...kids) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids);
  return el;
};
const MS = 60000;
const BEAT = 30; // least milliseconds from one picture to a next while our chip runs

const form = $("device");
const field = form.elements;
const name = (life) => life.guess ? short(life === race?.trace.winner && said() || life.guess) : "";
const wires = (first, label) => [0, 1, 2, 3].map((i) => ({ wire: first + i, label: `${label} ${i}` }));
const rows = [...wires(BIT.uio, "wire"), { gap: true }, ...wires(BIT.tape, "tape"), { gap: true },
  ...Array.from({ length: SLOTS }, (_, slot) => ({ slot }))];
const waves = new Waves($("waves"), rows, { name, title: (round) => round.title });

let source = null; // text of nine.s
let prog = null;
let plan = null; // what each copy of nine.s stands for
let turn = 0; // counts runs, so files of a stopped one start nothing
let race = null; // what this run showed so far
let seat = null; // round in view, or null for a whole run
let playing = null;

// ---- device form ----
function fill() {
  for (const select of form.querySelectorAll("[data-wires]")) {
    select.append(...[0, 1, 2, 3].map((i) => make("option", { textContent: i })));
    select.value = select.dataset.wires;
  }
  field.baud.append(...[1000000, ...BAUDS].map((b) => make("option", { textContent: b })));
  field.baud.value = 115200;
}

// a recording says of which kind its device is and which file holds this
const recorded = () => field.kind.selectedOptions[0].dataset;
const kind = () => recorded().of ?? field.kind.value;
const OWN = { kind: "own", 0: 0, 1: 1, 2: 2, 3: 3 }; // each wire of a visitor's file keeps its place

function showKind() {
  const { of } = recorded();
  for (const group of form.querySelectorAll(".group")) {
    group.hidden = group.dataset.kind !== kind();
    // a real device has a speed of its own, so only its wires can change places
    for (const label of group.children) label.hidden = !!of && !label.querySelector("[data-wires]");
  }
  field.message.parentElement.hidden = !!of || !MOST[kind()];
  $("origin").hidden = !of;
  $("yours").hidden = kind() !== "own";
}

// ---- a recording of a visitor's own ----
const own = new Own([...form.querySelectorAll("[data-channel]")]);

async function openFile(file) {
  if (!file) return;
  const my = ++turn;
  cancel();
  blank();
  $("verdict").textContent = "Reading your file";
  await new Promise((go) => requestAnimationFrame(() => setTimeout(go))); // a large file takes a moment, so these words show first
  const fault = await own.take(file);
  if (my !== turn) return;
  if (fault) return fail(fault, "This file did not open");
  field.kind.querySelector("[label='Your file']")?.remove();
  field.kind.prepend(make("optgroup", { label: "Your file" }, make("option", { value: "own", textContent: file.name })));
  field.kind.value = "own";
  showKind();
  start();
}

// two signals never share a wire, so a taken wire swaps
function swap(changed) {
  const group = [...changed.closest(".group").querySelectorAll("[data-wires]")];
  const other = group.find((s) => s !== changed && s.value === changed.value);
  if (other) other.value = other.dataset.wires = changed.dataset.wires;
  changed.dataset.wires = changed.value;
}

const settings = () => [...form.querySelectorAll(".group:not([hidden]) label:not([hidden]) [name]")];

// a setting drops what sets its name apart from a like one of another device
function choice() {
  if (kind() === "own") return OWN;
  const all = settings().map((el) => [el.name.split("-").at(-1), el.type === "checkbox" ? el.checked : Number(el.value)]);
  return { kind: kind(), ...Object.fromEntries(all) };
}

// bytes of a message, typed as text or as 0x48 0x69, or null once a visitor has been told what to fix
function message(kind) {
  if (recorded().of || !MOST[kind]) return [];
  const text = field.message.value, parts = text.trim().split(/[\s,]+/);
  const hex = parts.every((p) => /^0x[\da-f]{1,2}$/i.test(p));
  const bytes = hex ? parts.map(Number) : [...new TextEncoder().encode(text)];
  let fault = "";
  if (!bytes.length) fault = "There is nothing to send. Type at least one letter, then press Run.";
  if (bytes.length > MOST[kind]) fault = `This message holds ${bytes.length} bytes. Cut it to ${MOST[kind]}, then press Run.`;
  if (kind === "ps2" && !bytes.every(typed)) fault = "Our keyboard has no key for one of these letters. Use letters, digits and common marks, then press Run.";
  field.message.setCustomValidity(fault);
  if (fault) {
    loading.open(); // nothing runs until a visitor mends this
    field.message.reportValidity();
  }
  return fault ? null : bytes;
}

function randomize() {
  const any = (list) => list[Math.floor(Math.random() * list.length)];
  const mixed = [0, 1, 2, 3].map((v) => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map((p) => p[1]);
  field.kind.value = any([...field.kind.options].filter((o) => o.value !== "own")).value;
  showKind();
  let wire = 0;
  for (const el of settings()) {
    if (el.type === "checkbox") el.checked = any([true, false]);
    else if (el.dataset.wires) el.value = el.dataset.wires = mixed[wire++];
    else el.value = any(el.options).value;
  }
}

// ---- a link holds a whole choice ----
function toLink() {
  if (kind() === "own") return history.replaceState(null, "", location.pathname); // no link holds a file
  const all = settings().map((el) => [el.name, el.type === "checkbox" ? el.checked : el.value]);
  if (!field.message.parentElement.hidden) all.push(["message", field.message.value]);
  history.replaceState(null, "", `#${new URLSearchParams([["kind", field.kind.value], ...all])}`);
}

function fromLink() {
  const all = new URLSearchParams(location.hash.slice(1));
  for (const [key, value] of all) {
    const el = field[key];
    if (el?.type === "checkbox") el.checked = value === "true";
    else if (el?.matches?.("select")) {
      if ([...el.options].some((o) => o.value === value)) el.value = value;
      if (el.dataset.wires) el.dataset.wires = el.value;
    } else if (key === "message") el.value = value;
  }
  showKind();
  if (all.get("view") === "programs") return view("programs");
  if (all.get("view") === "invent") return view("invent", all);
  race = null;
  view("race");
}

// ---- one run ----
async function get(path) {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error();
  return answer;
}

async function load() {
  source = await (await get("programs/nine.s")).text();
  prog = assemble(source, "nine.s");
  plan = new Plan(prog);
}

// nothing of an older run stays in view
function blank() {
  stopPlay();
  race = seat = null;
  waves.clear();
  for (const id of ["log", "bytes", "count", "detail"]) $(id).replaceChildren();
  $("time").textContent = time(0);
  $("head").value = 0;
}

async function start() {
  const my = ++turn, { file } = recorded(), device = field.kind.value;
  let c = choice(), record = c === OWN ? own.next() : null;
  const bytes = message(c.kind);
  if (!bytes) {
    if (!race) $("verdict").textContent = "Fix your message, then press Run";
    return;
  }
  blank();
  busy(true);
  $("verdict").textContent = "Recording four wires";
  try {
    const [got] = await Promise.all([file && get(file).then((answer) => answer.json()), source ?? load()]);
    record = got ?? record;
  } catch {
    if (my === turn) fail("A file did not load. Check your connection, then press Run again.");
    return;
  }
  if (my !== turn) return;
  loading.tell("program");
  if (file) c = paced(c, record);
  if (c === OWN && !record) return fail("Put other channels on our wires, then press Run.", "These wires never change");
  // told holds how many words were back at which clock
  const mine = race = { choice: c, device, record, trace: new Trace(plan), name: null, told: [], result: null, era: 0, listed: 0, rounds: 0, rows: [] };
  post({ source, choice: c, bytes, record }, (m) => mine === race && hear(m));
}

function hear(m) {
  const { trace } = race;
  loading.tell("chip");
  if (m.error) return fail(m.error);
  if (m.name) race.name = race.choice === OWN ? own.real(m.name) : m.name;
  if (m.name && race.record) race.choice.told = m.wire;
  if (m.words) race.told.push(m);
  if (m.trace) {
    trace.add(m.trace);
    const now = performance.now();
    if (trace.mark === null || !m.result && now - race.drawn < BEAT) return;
    race.drawn = now;
    waves.trace = trace;
    waves.zero = trace.mark;
    waves.head = trace.clock;
    waves.show(waves.zero, Math.max(trace.clock, waves.zero + 2 * MS));
    refresh();
  }
  if (m.result) finish(m.result);
}

function busy(on) {
  $("run").textContent = on ? "Stop" : "Run";
  for (const el of $("controls").querySelectorAll("button, input")) el.disabled = on || !race?.trace.mark;
}

function fail(text, title = "This run stopped.") {
  race = null;
  $("verdict").textContent = title;
  $("count").textContent = text;
  busy(false);
  loading.open();
}

function finish(result) {
  race.result = result;
  if (race.choice === OWN) race.next = own.over(!!result.name);
  busy(false);
  whole();
  move(race.trace.clock);
}

// ---- what a visitor sees at time cursor ----
function refresh() {
  if (refresh.frame) return;
  refresh.frame = requestAnimationFrame(() => {
    refresh.frame = null;
    if (!race) return;
    const { trace } = race;
    waves.roles = roles(said());
    waves.queue(); // a picture before this one may lack these
    showVerdict();
    showBytes();
    showLog();
    $("time").textContent = time(waves.head - waves.zero);
    $("head").value = (waves.head - waves.zero) / (trace.clock - waves.zero) * $("head").max;
  });
}

const won = () => race.trace.winner && waves.head >= race.trace.winner.won;

// what chip reported, once time cursor is past it
function said() {
  const { settled } = race.trace;
  return settled !== null && waves.head >= settled ? race.name : null;
}

function showVerdict() {
  const { trace, choice: c, result, record } = race;
  const mine = said(), typed = !record && MOST[c.kind];
  let text, more = "";
  if (mine) {
    text = `Our chip found ${long(mine)}`;
    if (c !== OWN && !sameGuess(mine, truth(c))) more = `Your device was ${long(truth(c))}${typed ? ", so try a more varied message" : ""}.`;
  } else if (result && !result.name) {
    text = "No guess fits";
    more = race.next ?? (typed ? "Type a longer message, then press Run." : "Press Run to try again.");
  } else if (won()) {
    text = "One guess left";
  } else {
    const round = trace.rounds.findLast((r) => r.start <= waves.head);
    const left = new Set(trace.lanes.flat().filter((l) => l.round === round && !spare(l) && l.end > waves.head).map(name)).size; // copies of one guess count once
    text = round ? `${left} ${left === 1 ? "guess" : "guesses"} left` : "Recording four wires";
  }
  if ($("verdict").textContent !== text) $("verdict").textContent = text;
  race.more = more;
}

function showBytes() {
  const { told, trace, result, choice } = race, kind = choice === OWN ? said()?.kind : choice.kind;
  const { words, letters } = said() && told.findLast((m) => m.clock <= waves.head) || { words: [], letters: [] };
  const heard = cells(kind, words, letters), list = $("bytes");
  if (list.childElementCount !== heard.length || !heard.length) {
    const some = heard.some(([, letter]) => letter); // room for letters only if a device sends any
    list.replaceChildren(...heard.map(([hex, letter]) => make("li", {}, ...(some ? [make("span", { textContent: letter.trim() || "\u00a0" })] : []), hex)));
  }
  let text = race.more;
  const what = kind === "jtag" || kind === "swd" ? "number" : "byte";
  if (said() && result && choice === OWN) {
    text = [heard.length ? `${heard.length} ${what}${heard.length > 1 ? "s" : ""} read.` : "", own.beside(roles(said())), race.next].filter(Boolean).join(" ");
  } else if (said() && result) {
    const all = cells(kind, result.sent).length;
    text = `${heard.length} of ${all} ${what}${all > 1 ? "s" : ""} read${result.whole ? all > 1 ? ", each as sent" : ", as sent" : ""}. ${text}`;
    if (race.record && heard.length === all) text = `${meaning(race.device, words, letters)} ${text}`.trim();
    // told words begin at our newest mark, so if nothing else came back this message left before our chip found this device
    if (result.whole && result.got.length === result.sent.length) {
      const first = result.starts.find((clock) => clock > trace.marked);
      if (first < trace.settled) text = `${text.trim()} Our tape kept a first ${what} for ${time(trace.settled - first, 2)}, until our chip found this device.`;
    }
  }
  if ($("count").textContent !== text) $("count").textContent = text;
}

// ---- removed guesses ----
function showLog() {
  const { trace } = race;
  if (race.era !== trace.era) { // silence so far, so a run begins anew
    Object.assign(race, { era: trace.era, listed: 0, rounds: 0, rows: [] });
    $("log").replaceChildren();
  }
  const { rows: list } = race;
  for (; race.listed < trace.ends.length; race.listed++) {
    const life = trace.ends[race.listed];
    if (spare(life)) continue;
    if (life.round.n >= race.rounds) {
      race.rounds = life.round.n + 1;
      $("log").append(make("li", { className: "round", textContent: `Round ${life.round.n + 1} ${life.round.title}` }));
    }
    const button = make("button", { type: "button", onclick: () => pick(life) },
      make("span", { textContent: time(life.end - waves.zero) }), make("span", { textContent: name(life) }),
      make("small", { textContent: reason(life, prog) }));
    $("log").append(make("li", {}, button));
    list.push({ life, button });
  }
  if (trace.winner && !race.crown) race.crown = crown(trace.winner);
  let row = won() ? race.crown : null; // line that goes with time cursor
  for (const { life, button } of list) {
    const later = life.end > waves.head;
    button.classList.toggle("later", later);
    if (life === waves.picked) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
    if (life === waves.picked || (!later && !won() && !waves.picked)) row = button;
  }
  race.crown?.classList.toggle("later", !won());
  if (row && row !== race.row) reveal(row);
  race.row = row;
}

// scrolls a list, never this page
function reveal(row) {
  const box = $("log").getBoundingClientRect(), at = row.getBoundingClientRect();
  if (at.top < box.top) $("log").scrollTop += at.top - box.top - 40;
  else if (at.bottom > box.bottom) $("log").scrollTop += at.bottom - box.bottom + 8;
}

// last line, which copy won
function crown(life) {
  const rivals = race.trace.lanes.flat().filter((l) => l.round === life.round && l.how === "cut").length;
  const text = rivals ? `won and cut ${rivals} rival${rivals > 1 ? "s" : ""} still guessing` : "won with no rival left";
  const button = make("button", { type: "button", className: "won", onclick: () => (stopPlay(), move(life.won)) },
    make("span", { textContent: time(life.won - waves.zero) }), make("span", { textContent: name(life) }),
    make("small", { textContent: text }));
  $("log").append(make("li", {}, button));
  return button;
}

function pick(life) {
  stopPlay();
  waves.picked = life;
  waves.move(life.end);
  refresh();
  const line = code(prog, life.pc);
  $("detail").replaceChildren(`${name(life)} ended because ${reason(life, prog)}. `, make("code", { textContent: `${line.no} ${line.text}` }));
}

// ---- time ----
function move(clock) {
  waves.picked = null;
  waves.move(clock);
  refresh();
}

function whole() {
  seat = null;
  waves.show(waves.zero, race.trace.clock);
}

function page(by) {
  if (!race?.trace.rounds.length) return;
  const { rounds, clock, settled } = race.trace;
  stopPlay();
  seat = seat === null ? (by > 0 ? 0 : rounds.length - 1) : Math.min(rounds.length - 1, Math.max(0, seat + by));
  const { start: from, end } = rounds[seat];
  const to = Math.min(clock, rounds[seat + 1]?.start ?? settled ?? end);
  const edge = (to - from) * 0.02;
  waves.show(from - edge, to + edge);
  move(to);
}

const calm = matchMedia("(prefers-reduced-motion: reduce)");

function play() {
  if (playing) return stopPlay();
  const { trace } = race;
  if (waves.head >= trace.clock) {
    waves.head = waves.zero;
    if (seat !== null) whole();
  }
  $("play").textContent = "Pause";
  let last = performance.now();
  const step = (t) => {
    playing = requestAnimationFrame(step);
    if (calm.matches && t - last < 500) return; // steps instead of motion
    const clock = waves.head + (t - last) / 3000 * (waves.to - waves.from); // one view takes 3 s
    last = t;
    move(Math.min(trace.clock, clock));
    if (clock >= trace.clock) stopPlay();
  };
  playing = requestAnimationFrame(step);
}

function stopPlay() {
  cancelAnimationFrame(playing);
  playing = null;
  $("play").textContent = "Play";
}

// ---- wiring ----
function view(which, link) {
  for (const id of ["race", "programs", "invent"]) $(id).hidden = id !== which;
  for (const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", b.dataset.view === which);
  if (which === "invent") openInvent(link);
  else if (which === "programs") openPrograms().then(() => ["program", "chip"].forEach((part) => loading.tell(part)));
  else if (!race) start();
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if ($("run").textContent === "Run") {
    toLink();
    return start();
  }
  turn++;
  cancel();
  fail("You stopped it. Press Run to start again.");
});
form.addEventListener("input", (e) => {
  field.message.setCustomValidity("");
  if (e.target.dataset.wires) swap(e.target);
  if (e.target === field.kind) showKind();
  if (e.target.dataset.channel) own.turn();
});
$("open").onclick = () => $("file").click();
$("file").onchange = () => {
  openFile($("file").files[0]);
  $("file").value = ""; // one file may come twice
};
for (const type of ["dragenter", "dragover", "dragleave", "drop"]) addEventListener(type, (e) => {
  if ($("race").hidden || !e.dataTransfer?.types.includes("Files")) return;
  e.preventDefault();
  form.classList.toggle("over", type === "dragover" || type === "dragenter");
  if (type === "drop") openFile(e.dataTransfer.files[0]);
});
$("random").onclick = () => {
  randomize();
  toLink();
  start();
};
$("play").onclick = play;
$("in").onclick = () => waves.zoom(0.5);
$("out").onclick = () => waves.zoom(2);
$("head").oninput = () => {
  stopPlay();
  move(Math.round(waves.zero + $("head").value / $("head").max * (race.trace.clock - waves.zero)));
};
steer(waves, { moved: (clock) => (stopPlay(), move(clock)), picked: pick, page });
for (const b of document.querySelectorAll("[data-view]")) b.onclick = () => {
  if (b.dataset.view === "race") toLink();
  else history.replaceState(null, "", `#view=${b.dataset.view}`);
  view(b.dataset.view);
};

fill();
loading.way({ "core.wasm": 3, program: 1, chip: 2 });
// our loading board stands in 3D, though nothing else here does
const gl = context(document.createElement("canvas"), true), { night, scroll: [first] } = shots(isTall(innerWidth / innerHeight));
gl?.getExtension("WEBGL_lose_context")?.loseContext();
if (gl) loading.build(night ?? first, true);
else loading.flat();
fromLink();
addEventListener("hashchange", fromLink);
