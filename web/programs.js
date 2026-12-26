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
  "i2c_ctrl.s": ["memory", "0x1A0 0x10 0xDE 0xAD 0x25A 0x1A0 0x11 0x1A1 0x400 0xE00"],
  "i2c_regs.s": ["controller", ""],
  "identify.s": ["controller", ""],
  "spi_ctrl.s": ["flash", "0x9F 0 0 0x100"],
  "spi_regs.s": ["host", ""],
  "trace.s": ["uart", ""],
  "uart_guess.s": ["uart", ""],
  "uart_late.s": ["uart", ""],
  "uart_rx.s": ["uart", ""],
  "uart_tx.s": ["none", '"hello"'],
};

const field = $("editor").elements;
const some = (first, n, label) => Array.from({ length: n }, (_, i) => ({ wire: first + i, label: `${label}${i}` }));
let waves = null;
let prog = null;

export async function openPrograms() {
  if (waves) return;
  waves = new Waves($("pins"), [...some(BIT.uio, 8, "uio"), { gap: true }, ...some(BIT.uo, 6, "uo")],
    { idle: "Waves show here after a run" });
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
    if (!(v < 65536)) throw new AsmError(`Queue 0 cannot take ${part}. Write numbers such as 0x41, or text in quotes.`);
    return v;
  });
}

// puts a cursor on a line of source
function showLine(no) {
  const at = field.source.value.split("\n").slice(0, no - 1).join("\n").length + (no > 1 ? 1 : 0);
  const end = field.source.value.indexOf("\n", at);
  field.source.focus();
  field.source.setSelectionRange(at, end < 0 ? field.source.value.length : end);
  field.source.scrollTop = Math.max(0, (no - 8) * 18);
}

function run() {
  const name = field.program.value, source = field.source.value;
  let list;
  try {
    list = words(field.words.value);
    prog = assemble(source, name);
  } catch (e) {
    say(e.line ? `${e.message}. Fix line ${e.line}, then run again.` : e.message, true);
    if (e.line) showLine(e.line);
    return;
  }
  const trace = new Trace();
  waves.clear();
  say(`Running ${prog.code.length} instructions.`);
  const clocks = Number(field.span.value) * MS;
  post({ source, name, kind: field.guest.value, words: list, clocks }, (m) => {
    if (m.error) say(m.error, true);
    if (m.trace) trace.add(m.trace);
    if (m.result) finish(trace, m.result);
  });
}
