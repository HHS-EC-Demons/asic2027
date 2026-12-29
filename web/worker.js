// keeps a chip away from page drawing, one job at a time and a new job ends an old one
import { assemble } from "./asm.js";
import create from "./core.js";
import { hide, number, play } from "./run.js";

// file holds core.wasm
const open = (file) => new Promise((go, stop) => {
  const instantiateWasm = (parts, done) => WebAssembly.instantiate(file, parts).then(({ instance }) => done(instance)).catch(stop);
  create({ instantiateWasm }).then(go, stop);
});
let start; // gets this file from our page
const files = new Promise((go) => (start = go));
const chip = () => files.then(([file]) => open(file)).catch(() => {
  throw new Error("Chip file did not load. Check your connection, then reload this page.");
});
const ready = chip();
ready.catch(() => {}); // told again on each run
let other = null; // a second chip, for those who want two
const lost = () => {
  throw new Error("Our compiler did not load. Check your connection, then press Run again.");
};
let current = 0;

onmessage = async ({ data }) => {
  if (data.files) return start(data.files);
  const { id, choice, bytes, dots, record, source, talk } = data;
  current = id;
  if (data.stop) return;
  const tell = (m) => postMessage({ id, ...m }, m.trace ? [m.trace.wires.buffer, ...(m.trace.events ? [m.trace.events.buffer] : [])] : []);
  // lets messages in between two parts of a run
  const pause = () => new Promise((go, stop) => {
    setTimeout(() => (current === id ? go() : stop(new Error("replaced"))));
  });
  try {
    const core = await ready;
    await pause();
    if (talk) { // only who makes up a protocol needs a compiler and a second chip
      const [{ converse }, second] = await Promise.all([import("./pair.js").catch(lost), other ??= chip()]);
      return tell({ result: await converse([core, second], talk, tell, pause) });
    }
    tell({ result: dots ? await number(core, source, choice, dots, tell, pause)
      : choice ? await hide(core, assemble(source, "nine.s"), choice, bytes, tell, pause, record) : await play(core, data, tell, pause) });
  } catch (e) {
    if (current === id) tell({ error: e.message, line: e.line, limit: e.limit });
  }
};
