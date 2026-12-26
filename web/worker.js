// keeps a chip away from page drawing, one job at a time and a new job ends an old one
import create from "./core.js";
import { identify, play } from "./run.js";

const ready = create().catch(() => {
  throw new Error("Chip file did not load. Check your connection, then reload this page.");
});
ready.catch(() => {}); // told again on each run
let current = 0;

onmessage = async ({ data }) => {
  const { id, choice, bytes, source } = data;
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
    tell({ result: choice ? await identify(core, source, choice, bytes, tell, pause) : await play(core, data, tell, pause) });
  } catch (e) {
    if (current === id) tell({ error: e.message, line: e.line });
  }
};
