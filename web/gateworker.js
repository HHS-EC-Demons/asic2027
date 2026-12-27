// runs every gate of our layout away from page drawing, on pins our source model saw
import { bits, handed } from "./bits.js";
import { gates } from "./gates.js";
import { owners } from "./owner.js";
import { tile } from "./tile.js";
import { unpack } from "./unpack.js";

const PART = 40; // milliseconds between two looks for a newer run
let current = 0;
let fresh = null; // our chip before its first clock
let kept = null; // and with a program but before its start, same for every sender
let marks = []; // states from which each word of a winner can be seen again
let log = null; // clock and levels in turn, for every change on a pin
let done = false;
let start; // gets files from our page
let core, layout, second; // a chip of its own for close looks

const ready = new Promise((go) => (start = go)).then(async (files) => {
  if (!files.length) throw new Error("Chip layout did not load. Reload this page.");
  core = files[1];
  layout = await unpack(files[0]);
  const chip = await gates(layout, core);
  postMessage({ die: { ...layout, own: owners(layout), beats: chip.beats } });
  return chip;
});
ready.catch((e) => postMessage({ error: e.message }));
const pause = (ms = 0) => new Promise((go) => setTimeout(go, ms));

let last = Promise.resolve(); // close looks share one chip, so each starts after one before
onmessage = async ({ data }) => {
  if (data.files) return start(data.files);
  if (!await ready.then(() => true, () => false)) return; // our page knows about this already
  if (data.frames) film(data);
  else if (data.reach) near(data);
  else last = last.then(() => look(data));
};

function near({ id, middle, reach }) {
  const made = tile(layout, middle, reach);
  postMessage({ id, tile: made }, made.halls.flatMap(({ box, what }) => [box.buffer, what.buffer]));
}

// one letter bit by bit, words of a winner are numbered from 0
async function look({ id, letter, word, ...how }) {
  const chip = await (second ??= ready.then(() => gates(layout, core)));
  chip.play(log);
  while (current === id && !marks[word - 1] && !done) await pause(60);
  if (current !== id || !marks[word - 1]) return;
  const stop = {};
  const rest = async () => {
    await pause();
    if (current !== id) throw stop;
  };
  const got = await bits(chip, layout, { mark: marks[word - 1], word, ...how }, rest).catch((e) => { if (e !== stop) throw e; });
  if (got) postMessage({ id, letter, bits: got });
}

// pins holds clock and levels in turn, frames one clock for each picture
async function film({ id, pins, loaded, began, frames }) {
  current = id;
  marks = [];
  log = pins;
  done = false;
  const chip = await ready, { about, moved, wrote } = chip;
  chip.play(pins);
  chip.load(kept?.loaded === loaded ? kept.state : fresh ??= chip.save());
  for (const to of [loaded, began]) {
    while (chip.time[0] < to) {
      chip.run(Math.min(to, chip.time[0] + 4000));
      await pause();
      if (current !== id) return;
    }
    if (to === loaded) kept = { loaded, state: chip.save() };
  }
  postMessage({ id, stored: chip.words.map((w) => w.slice()) });

  let from = 0; // first picture not sent yet
  let nets = [], ends = [], writes = [], rows = [];
  const send = () => {
    const out = { id, from, nets: Uint16Array.from(nets), ends: Uint32Array.from(ends), writes: Uint32Array.from(writes), rows: Int16Array.from(rows) };
    postMessage(out, [out.nets.buffer, out.ends.buffer, out.writes.buffer, out.rows.buffer]);
    from += ends.length;
    nets = [];
    ends = [];
    writes = [];
    rows = [];
  };
  let since = performance.now(), n = 0;
  const before = chip.save();
  for (let f = 0; f < frames.length; f++) {
    while (chip.time[0] < frames[f]) {
      about[1] = 0;
      before.set(chip.now);
      chip.run(Math.min(frames[f], chip.time[0] + 1000));
      for (let i = 0; i < about[1]; i += 2) writes.push(f, wrote[i], wrote[i + 1]);
      const more = handed(layout, chip);
      if (more) {
        const mark = { n, state: before.slice() };
        for (let i = 0; i < more; i++) marks[n++] = mark;
      }
      if (performance.now() - since < PART) continue;
      await pause();
      if (current !== id) return;
      if (ends.length) send();
      since = performance.now();
    }
    for (let i = 0; i < about[0]; i++) nets.push(moved[i] & 0xffff);
    ends.push(nets.length);
    for (let m = 0; m < chip.words.length; m++) rows.push(about[2 + m] | 0);
  }
  send();
  done = true;
}
