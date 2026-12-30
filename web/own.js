// a recording of a visitor's own, chosen or dropped, whose channels go to our four wires
import { after, busy, Fault, part, pick, read, shortest } from "./capture.js";

const SHORT = 0.02, LONG = 0.06; // seconds of one part, a page may take half a minute for a long one
const TAPE = 600; // changes after which our chip's tape is full, so a fast signal needs no long part
const SLOW = 150e-6; // seconds of a shortest pulse, from here on a signal comes 8 times faster, or our page would take minutes
const LARGEST = 2e8; // bytes of a file
const PLAIN = /^(logic|(channel|chan|ch|dio|din|d|a|data|wire|probe|gpio|input|line|pin)?[ _-]?\d+)$/i; // a channel name which says nothing
const BUS = /(^|[^a-z])(scl|sda|sck|s?clk|clock|data|mosi|miso|copi|cipo|n?cs|n?ss|sd[io]|din|dout|[tr]xd?|d[pm+-]|t(ck|ms|d[io])|sw(dio|clk|d)|can[a-z]?)([^a-z]|$)/i; // one which sounds like a wire of a bus

// up to four channels for our wires, first ones which change, and of more than four those which sound like a bus come first
export function four(capture) {
  const some = busy(capture), bus = (c) => BUS.test(capture.names[c]);
  return (some.length > 4 ? [...some.filter(bus), ...some.filter((c) => !bus(c))] : some).slice(0, 4);
}

export class Own {
  constructor(selects) {
    Object.assign(this, { selects, capture: null, signal: null, from: -Infinity, now: null });
  }

  // reads a file and gives each wire a channel, or tells what is wrong with this file
  async take(file) {
    let capture;
    try {
      if (file.size > LARGEST) throw new Fault("This file holds more than 200 MB. Save a shorter recording, then open this one.");
      capture = await read(await file.arrayBuffer());
    } catch (e) {
      return e instanceof Fault ? e.message : "Our page could not read this file. Save your recording as .csv, then open this one.";
    }
    this.capture = capture;
    const some = four(capture);
    this.selects.forEach((select, i) => {
      select.replaceChildren(new Option("nothing", ""), ...capture.names.flatMap((name, n) => (name === null ? [] : [new Option(name, n)])));
      select.value = some[i] ?? "";
    });
    this.turn();
    return "";
  }

  // another channel on a wire, so our file begins anew
  turn() {
    this.signal = pick(this.capture, this.selects.map((select) => (select.value === "" ? null : Number(select.value))));
    this.from = -Infinity;
  }

  // what our chip hears next, or null if no chosen channel ever changes
  next() {
    const { signal, signal: { at } } = this;
    if (at.length < 2) return null;
    if (at.at(-1) <= this.from) this.from = -Infinity;
    const first = after(signal, this.from), pulse = shortest(signal, first, TAPE);
    const speed = pulse > 8 * SLOW && pulse < Infinity ? 64 : pulse > SLOW && pulse < Infinity ? 8 : 1;
    const full = (at[Math.min(at.length - 1, first + TAPE)] - at[first]) / speed;
    return (this.now = part(signal, first, Math.max(SHORT, Math.min(LONG, full)) * speed, speed));
  }

  // a name with this file's own rate
  real(name) {
    return name.baud ? { ...name, baud: name.baud / this.now.speed } : name;
  }

  // after a run, a next one plays what comes behind this part if our chip found nothing
  over(found) {
    const { more, until, speed } = this.now;
    this.from = !found && more ? until : -Infinity;
    if (found) return speed > 1 ? `Your file is slow, so we played it ${speed} times faster.` : "";
    if (more) return `Your file goes on for ${seconds(this.capture.end - until)}, so press Run to play what comes next.`;
    return "Nothing more comes in your file. Put other channels on our wires, or open another file.";
  }

  // names from a visitor's own file beside what our chip found
  beside(roles) {
    const all = Object.keys(roles).map((wire) => [wire, this.selects[wire].selectedOptions[0]?.textContent ?? ""]);
    if (!all.length || all.some(([, name]) => PLAIN.test(name))) return "";
    const said = all.map(([wire, name]) => `wire ${wire} ${name}`);
    return `Your file calls ${said.length > 1 ? `${said.slice(0, -1).join(", ")} and ${said.at(-1)}` : said[0]}.`;
  }
}

const seconds = (s) => (s >= 1 ? `${s.toFixed(1)} s` : `${Math.max(1, Math.round(s * 1000))} ms`);
