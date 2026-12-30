// one or two of our chips, each with any program and a host of its own, on wires between both
import { AsmError, assemble, SLOTS } from "./asm.js";
import { ns, Sim } from "./sim.js";

const PART = 6000; // clocks between two looks of our page
const GLOW = ns(30000); // an infrared receiver holds its output low for this long after a flash
const PINS = { uio: [0, 8], uo: [8, 6], ui: [14, 5] }; // first bit and count, as bits of a chip's levels
export const ALL = 19;
const BY_NAME = [...Array(8).keys()].map((i) => `uio${i} uio${i}`).concat([...Array(5).keys()].flatMap((i) => [`uo${i} ui${i}`, `ui${i} uo${i}`])).join(", ");

function pin(name) {
  const [, kind, n] = /^(uio|uo|ui)(\d)$/.exec(name) ?? [];
  if (!kind || n >= PINS[kind][1]) throw new AsmError(`Wires cannot take ${name}. Write a pin of chip A, then one of chip B, such as uo0 ui0.`);
  return PINS[kind][0] + Number(n);
}
export const named = (bit) => Object.entries(PINS).map(([kind, [first, count]]) => bit >= first && bit < first + count && `${kind}${bit - first}`).find(Boolean);

// wires such as uo0 ui0, uio2 uio2, first a pin of chip A and then one of chip B, and same names if nobody says more
// each rests high and a low level wins, a third word says otherwise
//   low    rests low, and a high level wins
//   not    a ui pin hears its opposite
//   light  an infrared receiver stands before a ui pin and is low while light flickers
//   uo0    rests high only while this pin of either chip is high, as a pull up which a chip turns on
export function nets(text) {
  let all = [];
  for (const part of (text.trim() || BY_NAME).split(",")) {
    const [a, b, how = "", more] = part.trim().split(/\s+/);
    if (!b || more) throw new AsmError(`Wires cannot take ${part.trim() || "an empty place"}. Write a pin of chip A, then one of chip B, such as uo0 ui0.`);
    const pull = ["", "low", "not", "light"].includes(how) ? null : pin(how) - 8;
    if (pull !== null && (pull < 0 || pull > 5)) throw new AsmError(`Wires cannot take ${how}. Only uo0 to uo5 can turn on a pull up.`);
    const ends = [pin(a), ALL + pin(b)], old = all.filter((net) => net.pins.some((p) => ends.includes(p))); // a pin joins all its wires to one
    all = all.filter((net) => !old.includes(net));
    all.push({ pins: [...new Set([...old.flatMap((net) => net.pins), ...ends])], how: how || (old[0]?.how ?? ""), pull: pull ?? old[0]?.pull ?? null, until: 0 });
  }
  return all;
}

// what a host does, numbers and "text" go to queue 0, others name their place first
//   q2 5 6     these words go to queue 2
//   m16 7 8    memory from word 16 on, before a program starts
//   c1 0x8c    a polynomial for slot 1, before a program starts
//   go send    a program starts at this label and not at its first line, and more than one may start
//   wait 50    once all words before are taken, 50 us pass
export function orders(text) {
  const out = { q: [], m: [], c: [], go: [] };
  let kind = "q", n = 0;
  const put = (v) => out[kind].push([kind === "q" ? n : n++, v]);
  const parts = text.match(/"[^"]*"|\S+/g) ?? [];
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i], place = /^([qmc])(\d+)$/.exec(part);
    if (part === "go") out.go.push(parts[++i] ?? "");
    else if (part === "wait" && parts[i + 1] <= 1e5) out.q.push(["wait", Number(parts[++i])]);
    else if (place && place[2] < { q: 8, m: 512, c: 2 }[place[1]]) [kind, n] = [place[1], Number(place[2])];
    else if (/^".*"$/.test(part)) for (const byte of new TextEncoder().encode(part.slice(1, -1))) put(byte);
    else {
      const v = /^(0x[\da-f]+|\d+)$/i.test(part) ? Number(part) : NaN;
      if (!(v < (kind === "c" ? 2 ** 32 : 65536))) throw new AsmError(`Input cannot take ${part}. Write numbers such as 0x41, or text in quotes.`);
      put(v);
    }
  }
  return out;
}

// a source with other constants, so slow wires become quick enough to watch
export function quicker(source, constants) {
  return Object.entries(constants).reduce((text, [name, v]) => text.replace(new RegExp(`^(\\s*\\.equ\\s+${name}\\s+)[^\\s#]+`, "m"), `$1${v}`), source);
}

// queues a program fills and never empties itself, so these are for its host
const SYSTEM = 3, PUSH = 4, PULL = 5;
function told(code) {
  const queues = (what) => code.filter((w) => w >>> 30 === SYSTEM && (w >>> 26 & 15) === what).map((w) => w & 7), emptied = queues(PULL);
  return [...new Set(queues(PUSH))].filter((q) => !emptied.includes(q)).sort();
}
