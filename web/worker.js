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
const ready = new Promise((go) => (start = go)).then(([file]) => open(file)).catch(() => {
  throw new Error("Chip file did not load. Check your connection, then reload this page.");
});
ready.catch(() => {}); // told again on each run
let current = 0;

onmessage = async ({ data }) => {
  if (data.files) return start(data.files);
  const { id, choice, bytes, dots, record, source } = data;
  current = id;
  if (data.stop) return;
  const tell = (m) => postMessage({ id, ...m }, m.trace ? [m.trace.wires.buffer, m.trace.events.buffer] : []);
  // lets messages in between two parts of a run
  const pause = () => new Promise((go, stop) => {
    setTimeout(() => (current === id ? go() : stop(new Error("replaced"))));
  });
  try {
    const core = await ready;
    await pause();
    tell({ result: dots ? await number(core, source, choice, dots, tell, pause)
      : choice ? await hide(core, assemble(source, "nine.s"), choice, bytes, tell, pause, record) : await play(core, data, tell, pause) });
  } catch (e) {
    if (current === id) tell({ error: e.message, line: e.line });
  }
};
