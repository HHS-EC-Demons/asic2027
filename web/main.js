// view one, a visitor hides a device on four wires and chip names it
import { assemble } from "./asm.js";
import { BAUDS } from "./devices.js";
import { time, Waves } from "./draw.js";
import { cancel, post } from "./job.js";
import { code, guess, long, reason, roles, ROUNDS, roundTitle, sameGuess, short } from "./names.js";
import { openPrograms } from "./programs.js";
import { MOST, truth } from "./run.js";
import { steer } from "./steer.js";
import { BIT, spare, Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...kids) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids);
  return el;
};
const MS = 60000;

const form = $("device");
const field = form.elements;
const name = (life) => short(guess(life.round.y, life.copy));
const wires = (first, label) => [0, 1, 2, 3].map((i) => ({ wire: first + i, label: `${label} ${i}` }));
const rows = [...wires(BIT.uio, "wire"), { gap: true }, ...wires(BIT.tape, "tape"), { gap: true },
  ...Array.from({ length: 16 }, (_, slot) => ({ slot }))];
const waves = new Waves($("waves"), rows, { name, title: (round) => roundTitle(round.y) });

let source = null; // text of identify.s
let prog = null;
let race = null; // what this run showed so far
let seat = null; // round in view, or null for a whole run
let playing = null;

// ---- device form ----
function fill() {
  for (const select of form.querySelectorAll("[data-wires]")) {
    select.append(...[0, 1, 2, 3].map((i) => make("option", { textContent: i })));
    select.value = select.dataset.wires;
  }
  field.baud.append(...BAUDS.map((b) => make("option", { textContent: b })));
  field.baud.value = 115200;
}

function showKind() {
  for (const group of form.querySelectorAll(".group")) group.hidden = group.dataset.kind !== field.kind.value;
}

// two signals never share a wire, so a taken wire swaps
function swap(changed) {
  const group = [...changed.closest(".group").querySelectorAll("[data-wires]")];
  const other = group.find((s) => s !== changed && s.value === changed.value);
  if (other) other.value = other.dataset.wires = changed.dataset.wires;
  changed.dataset.wires = changed.value;
}

function choice() {
  const n = (key) => Number(field[key].value);
  const kind = field.kind.value;
  if (kind === "uart") return { kind, wire: n("wire"), baud: n("baud"), inverted: field.inverted.checked };
  if (kind === "i2c") return { kind, scl: n("scl"), sda: n("sda"), khz: n("khz") };
  return { kind, cs: n("cs"), sck: n("sck"), mosi: n("mosi"), miso: n("miso"), mode: n("mode") };
}

// bytes of a message, or null once a visitor has been told what to fix
function message(kind) {
  const text = field.message.value, hex = field.form.value === "hex";
  const parts = text.replace(/0x|,/gi, " ").split(/\s+/).filter(Boolean);
  let fault = "";
  let bytes = [...new TextEncoder().encode(text)];
  if (hex) {
    if (parts.every((p) => /^[\da-f]{1,2}$/i.test(p))) bytes = parts.map((p) => parseInt(p, 16));
    else fault = "Hex bytes look like 9F 00 3C. Fix them, then press Run.";
  }
  if (!fault && !bytes.length) fault = "There is nothing to send. Type at least one byte, then press Run.";
  if (!fault && bytes.length > MOST[kind]) {
    fault = `This message holds ${bytes.length} bytes. Cut it to ${MOST[kind]}, then press Run.`;
  }
  field.message.setCustomValidity(fault);
  if (fault) field.message.reportValidity();
  return fault ? null : bytes;
}

function randomize() {
  const any = (list) => list[Math.floor(Math.random() * list.length)];
  const mixed = [0, 1, 2, 3].map((v) => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map((p) => p[1]);
  field.kind.value = any(["uart", "i2c", "spi"]);
  field.baud.value = any(BAUDS);
  field.inverted.checked = any([true, false]);
  field.khz.value = any([100, 400]);
  field.mode.value = any([0, 1, 2, 3]);
  field.wire.value = mixed[0];
  [field.cs, field.sck, field.mosi, field.miso].forEach((s, i) => (s.value = s.dataset.wires = mixed[i]));
  [field.scl, field.sda].forEach((s, i) => (s.value = s.dataset.wires = mixed[i]));
  showKind();
}

// ---- a link holds a whole choice ----
function toLink(c) {
  const all = new URLSearchParams({ ...c, message: field.message.value, form: field.form.value });
  history.replaceState(null, "", `#${all}`);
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
  race = null;
  view("race");
}

// ---- one run ----
async function start() {
  const c = choice();
  const bytes = message(c.kind);
  if (!bytes) {
    if (!race) $("verdict").textContent = "Fix your message, then press Run";
    return;
  }
  stopPlay();
  race = { choice: c, typed: bytes.length, trace: new Trace(), words: [], result: null, listed: 0, rounds: 0, rows: [] };
  seat = null;
  for (const id of ["log", "bytes", "count"]) $(id).replaceChildren();
  waves.clear();
  busy(true);
  $("verdict").textContent = "Loading identify.s";
  $("detail").textContent = "Program words go in through SPI host port, as on a real board.";
  try {
    if (!source) {
      const answer = await fetch("programs/identify.s");
      if (!answer.ok) throw new Error();
      source = await answer.text();
      prog = assemble(source, "identify.s");
    }
  } catch {
    fail("Program identify.s did not load. Check your connection, then press Run again.");
    return;
  }
  const mine = race;
  post({ source, choice: c, bytes }, (m) => mine === race && hear(m));
}

function hear(m) {
  const { trace, words } = race;
  if (m.error) return fail(m.error);
  if (m.word !== undefined) words.push(m);
  if (m.trace) {
    trace.add(m.trace);
    if (trace.mark === null) return;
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
  $("run").classList.toggle("main", !on);
  for (const el of $("controls").querySelectorAll("button, input")) el.disabled = on || !race?.trace.mark;
}

function fail(text) {
  $("verdict").textContent = "This run stopped.";
  $("detail").textContent = text;
  busy(false);
}

function finish(result) {
  const { trace } = race;
  race.result = result;
  const total = (trace.clock - waves.zero) / MS;
  const fits = [...$("speed").options].find((o) => Number(o.value) * 12 >= total);
  if (fits) $("speed").value = fits.value;
  busy(false);
  whole();
  move(trace.clock);
  const speed = (result.clocks / result.seconds / 1e6).toFixed(2);
  $("detail").textContent = `Your browser ran ${result.clocks.toLocaleString("en-US")} clocks of chip Verilog in ${result.seconds.toFixed(1)} s, ${speed} million a second. Pick a cross or a line in Removed guesses to see why a guess ended.`;
}

// ---- what a visitor sees at time cursor ----
function refresh() {
  if (refresh.frame) return;
  refresh.frame = requestAnimationFrame(() => {
    refresh.frame = null;
    if (!race) return;
    const { trace } = race;
    waves.roles = roles(said());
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
  const [round, copy] = race.words, { settled } = race.trace;
  return copy && settled !== null && waves.head >= settled ? guess(round.word, copy.word) : null;
}

function showVerdict() {
  const { trace, choice: c, result } = race;
  const mine = said(), first = trace.winner && guess(trace.winner.round.y, trace.winner.copy);
  let text, more;
  if (mine) {
    text = `Chip says ${long(mine)}`;
    more = `Settled ${time(trace.settled - waves.zero)} after recording began.`;
    if (!sameGuess(mine, first)) more += ` ${first.baud} baud won its race, but ${mine.baud} is slowest rate with 8 good bytes.`;
    if (!sameGuess(mine, truth(c))) more += ` Your device was ${long(truth(c))}. A dull message can fit two guesses, so try a more varied one.`;
  } else if (result && !result.verdict) {
    text = "No guess fits";
    more = "Chip tried all 124. Send a longer or more varied message, then press Run again.";
  } else if (won()) {
    text = `One guess left, ${short(first)}`;
    more = first.kind === "uart" ? "Dull bytes can fit a faster rate too, so chip now tries rates from slowest up." : "Its answer is on its way.";
  } else {
    const round = trace.rounds.findLast((r) => r.start <= waves.head);
    const lives = trace.lanes.flat().filter((l) => l.round === round && !spare(l));
    const left = lives.filter((l) => l.end > waves.head).length;
    text = round ? `Round ${(round.y % ROUNDS) + 1}, ${left} of ${lives.length} guesses left` : "Recording four wires";
    more = "Every guess hears one recording from its start.";
  }
  if ($("verdict").textContent !== text) $("verdict").textContent = text;
  race.more = more;
}

function showBytes() {
  const { words, result, choice: { kind } } = race;
  const heard = words.slice(2).filter((w) => w.clock <= waves.head);
  const list = $("bytes");
  if (list.childElementCount !== heard.length || !heard.length) {
    list.replaceChildren(...heard.map(({ word }) => {
      const b = kind === "i2c" ? word >> 1 & 255 : word & 255;
      const char = b > 32 && b < 127 ? String.fromCharCode(b) : b === 32 ? "␣" : "·";
      return make("li", { className: kind === "i2c" && word & 0x200 ? "first" : "" },
        b.toString(16).toUpperCase().padStart(2, "0"), make("span", { textContent: char }));
    }));
  }
  let text = race.more;
  if (said() && result) {
    const same = result.sent.every((w, i) => w === result.got[i]);
    text += ` ${heard.length} of ${result.sent.length} bytes read${same ? ", each as sent" : ", some differ from what was sent"}.`;
    if (kind === "i2c") text += " A bar marks each start.";
    if (result.sent.length > race.typed && kind === "uart") text += " Device repeats a short message, since chip needs 8 good bytes.";
  }
  if ($("count").textContent !== text) $("count").textContent = text;
}

// ---- removed guesses ----
function showLog() {
  const { trace, rows: list } = race;
  for (; race.listed < trace.ends.length; race.listed++) {
    const life = trace.ends[race.listed];
    if (spare(life)) continue;
    if (life.round.n >= race.rounds) {
      race.rounds = life.round.n + 1;
      $("log").append(make("li", { className: "round", textContent: `Round ${life.round.n + 1} ${roundTitle(life.round.y)}` }));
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
  const why = reason(life, prog);
  $("detail").replaceChildren(
    `${name(life)} in slot ${life.slot} ended at ${time(life.end - waves.zero, 4)}, ${time(life.heard, 4)} into its recording. `,
    `${why[0].toUpperCase()}${why.slice(1)}. Claim is on line ${line.no} of identify.s, `, make("code", { textContent: line.text }));
}

function pickNext(by) {
  const list = race.rows.map((r) => r.life).sort((a, b) => a.end - b.end);
  const at = waves.picked?.end === waves.head ? list.indexOf(waves.picked) : list.findLastIndex((l) => l.end <= waves.head) + (by < 0 ? 1 : 0);
  const life = list[Math.min(list.length - 1, Math.max(0, at + by))];
  if (life) pick(life);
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
  const { rounds, clock, settled } = race.trace;
  if (!rounds.length) return;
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
    const clock = waves.head + (t - last) / 1000 * Number($("speed").value) * MS;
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
function view(which) {
  for (const id of ["race", "programs"]) $(id).hidden = id !== which;
  for (const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", b.dataset.view === which);
  if (which === "programs") openPrograms();
  else if (!race) start();
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if ($("run").textContent === "Run") {
    toLink(choice());
    return start();
  }
  cancel();
  fail("You stopped it. Press Run to start again.");
});
form.addEventListener("input", (e) => {
  field.message.setCustomValidity("");
  if (e.target.dataset.wires && e.target !== field.wire) swap(e.target);
  if (e.target === field.kind) showKind();
});
$("random").onclick = () => {
  randomize();
  toLink(choice());
  start();
};
$("play").onclick = play;
$("last").onclick = () => pickNext(-1);
$("next").onclick = () => pickNext(1);
$("roundLast").onclick = () => page(-1);
$("roundNext").onclick = () => page(1);
$("all").onclick = whole;
$("in").onclick = () => waves.zoom(0.5);
$("out").onclick = () => waves.zoom(2);
$("head").oninput = () => {
  stopPlay();
  move(Math.round(waves.zero + $("head").value / $("head").max * (race.trace.clock - waves.zero)));
};
steer(waves, { moved: (clock) => (stopPlay(), move(clock)), picked: pick, page });
for (const b of document.querySelectorAll("[data-view]")) b.onclick = () => {
  if (b.dataset.view === "programs") history.replaceState(null, "", "#view=programs");
  else toLink(choice());
  view(b.dataset.view);
};

fill();
fromLink();
addEventListener("hashchange", fromLink);
