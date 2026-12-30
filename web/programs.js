// view two, any program in an editor, with waves, queues and threads after a run
import { AsmError, assemble } from "./asm.js";
import { time, Waves } from "./draw.js";
import { post } from "./job.js";
import { GUESTS } from "./run.js";
import { steer } from "./steer.js";
import { BIT, Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
const hex = (v) => v.toString(16).toUpperCase().padStart(4, "0");
const MS = 60000;

// what each program needs to have something to do
const NEEDS = {
  "encoder.s": ["none", "5 0xFFFD"],
  "i2c_ctrl.s": ["memory", "0x1A0 0x10 0xDE 0xAD 0x25A 0x1A0 0x11 0x1A1 0x400 0xE00"],
  "i2c_regs.s": ["controller", ""],
  "identify.s": ["controller", ""],
  "number.s": ["controller", ""],
  "spi_ctrl.s": ["flash", "0x9F 0 0 0x100"],
  "spi_dc.s": ["none", "0x2A 0x102 0x381"],
  "spi_regs.s": ["host", ""],
  "trace.s": ["uart", ""],
  "uart_guess.s": ["uart", ""],
  "uart_late.s": ["uart", ""],
  "uart_rx.s": ["uart", ""],
  "uart_soon.s": ["uart", ""],
  "uart_tx.s": ["none", '"hello"'],
};

const field = $("editor").elements;
const some = (first, n, label) => Array.from({ length: n }, (_, i) => ({ wire: first + i, label: `${label}${i}` }));
let waves = null;
let prog = null;

export async function openPrograms() {
  if (waves) return;
  waves = new Waves($("pins"), [...some(BIT.uio, 8, "uio"), { gap: true }, ...some(BIT.uo, 6, "uo")],
    { idle: "Press Run" });
  steer(waves, { moved: move });
  field.guest.append(...Object.entries(GUESTS).map(([value, text]) => Object.assign(make("option", text), { value })));
  try {
    const names = await (await fetch("programs/list.json")).json();
    field.program.append(...names.map((n) => make("option", n)));
    field.program.value = names.includes("uart_tx.s") ? "uart_tx.s" : names[0];
    await load();
  } catch {
    say("Programs did not load. Check your connection, then reload this page.", true);
  }
}

async function load() {
  const name = field.program.value;
  field.source.value = await (await fetch(`programs/${name}`)).text();
  field.source.scrollTop = 0;
  [field.guest.value, field.words.value] = NEEDS[name] ?? ["none", ""];
}

function say(text, bad = false) {
  $("note").textContent = text;
  $("note").classList.toggle("bad", bad);
}

// numbers and quoted text
function words(text) {
  return (text.match(/"[^"]*"|\S+/g) ?? []).flatMap((part) => {
    if (/^".*"$/.test(part)) return [...new TextEncoder().encode(part.slice(1, -1))];
    const v = /^(0x[\da-f]+|\d+)$/i.test(part) ? Number(part) : NaN;
    if (!(v < 65536)) throw new AsmError(`Input cannot take ${part}. Write numbers such as 0x41, or text in quotes.`);
    return v;
  });
}

// puts a cursor on a line of a text
export function showLine(area, no) {
  const at = area.value.split("\n").slice(0, no - 1).join("\n").length + (no > 1 ? 1 : 0);
  const end = area.value.indexOf("\n", at);
  area.focus();
  area.setSelectionRange(at, end < 0 ? area.value.length : end);
  area.scrollTop = Math.max(0, (no - 8) * 18);
}

function run() {
  const name = field.program.value, source = field.source.value;
  let list;
  try {
    list = words(field.words.value);
    prog = assemble(source, name);
  } catch (e) {
    say(e.line ? `${e.message}. Fix line ${e.line}, then run again.` : e.message, true);
    if (e.line) showLine(field.source, e.line);
    return;
  }
  const trace = new Trace();
  waves.clear();
  const clocks = Number(field.span.value) * MS;
  post({ source, name, kind: field.guest.value, words: list, clocks }, (m) => {
    if (m.error) say(m.error, true);
    if (m.trace) trace.add(m.trace);
    if (m.result) finish(trace, m.result);
  });
  say(`Running ${prog.code.length} instructions.`);
}

function finish(trace, r) {
  waves.trace = trace;
  waves.zero = r.from;
  waves.show(r.from, trace.clock);
  move(trace.clock);
  const alive = r.threads.filter((t) => t.alive).length;
  say(`${prog.code.length} instructions ran for ${time(trace.clock - r.from, 1)}, and ${alive} thread${alive === 1 ? " is" : "s are"} alive.`);
  table($("queues"), ["queue", "words"], r.queues.map((q, i) => [i, q.map(hex).join(" ") || "empty"]));
  table($("threads"), ["slot", "state", "line", "source", "x", "y", "z", "p", "q", "late", "private page"],
    r.threads.flatMap((t, slot) => {
      if (!t.alive) return [];
      const [no, text] = prog.lines[t.pc] ?? ["", ""];
      const page = t.page.slice(0, t.page.findLastIndex(Boolean) + 1);
      return [[slot, t.alone ? "alone" : "racing", no, text.split("#")[0].trim(), ...[t.x, t.y, t.z, t.p, t.q].map(hex),
        t.late ? "yes" : "no", page.map(hex).join(" ") || "zeros"]];
    }));
}

function table(el, head, rows) {
  const line = (cells, tag) => {
    const tr = document.createElement("tr");
    tr.append(...cells.map((c) => make(tag, c)));
    return tr;
  };
  el.replaceChildren(line(head, "th"), ...(rows.length ? rows : [["none"]]).map((r) => line(r, "td")));
}

function move(clock) {
  waves.move(clock);
  $("when").textContent = time(clock - waves.zero);
  $("where").value = (clock - waves.zero) / (waves.trace.clock - waves.zero) * $("where").max;
}

$("editor").addEventListener("submit", (e) => {
  e.preventDefault();
  run();
});
field.program.addEventListener("change", load);
$("where").oninput = () => {
  if (waves.trace) move(Math.round(waves.zero + $("where").value / $("where").max * (waves.trace.clock - waves.zero)));
};
for (const b of document.querySelectorAll("[data-zoom]")) b.onclick = () => {
  if (waves.trace) waves.zoom(Number(b.dataset.zoom));
};
