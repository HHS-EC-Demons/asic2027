// how long our page thinks one picture takes on made up graphics cards, with a clock of ours that only moves as we say
import { measure } from "../budget.js";

let now = 0;
Object.defineProperty(globalThis, "performance", { value: { now: () => Math.floor(now) } }); // whole milliseconds, as Safari and Firefox tell
globalThis.setTimeout = (go) => {
  now += 1;
  queueMicrotask(go);
};

// a picture takes this many milliseconds, an answer some more, and our first pictures are slower
function card({ picture, answer, clock, cold = 1 }) {
  let ready = 0, drawn = 0, begun = 0;
  const gl = {
    getExtension: () => (clock ? { TIME_ELAPSED_EXT: 1, GPU_DISJOINT_EXT: 2 } : null),
    createQuery: () => ({}), deleteQuery() {}, deleteSync() {}, flush() {}, fenceSync: () => (ready = Math.max(ready, now) + answer), isContextLost: () => false, getParameter: () => false,
    beginQuery: () => (begun = Math.max(ready, now)), endQuery() {},
    getQueryParameter: (_, what) => (what === gl.QUERY_RESULT ? (ready - answer - begun) * 1e6 : true),
    getSyncParameter: (mark) => (now >= mark ? gl.SIGNALED : 0),
    QUERY_RESULT: 3, QUERY_RESULT_AVAILABLE: 4, SYNC_STATUS: 5, SIGNALED: 6,
  };
  return { gl, draw: () => (ready = Math.max(ready, now) + picture * (drawn++ < 2 ? cold : 1)), drawn: () => drawn };
}

let bad = 0;
for (const [name, how, least, most, pictures] of [
  ["a card with its own clock", { picture: 12, answer: 30, clock: true }, 11.9, 12.1, 3],
  ["Safari on a weak card", { picture: 7, answer: 30, cold: 3 }, 6, 8, 14],
  ["Safari on a strong card", { picture: 1, answer: 16 }, 0.8, 1.6, 13],
  ["a card that answers at once", { picture: 10, answer: 0 }, 9, 11, 13],
  ["a slow card", { picture: 60, answer: 30 }, 55, 65, 8],
  ["no graphics card", { picture: 900, answer: 5 }, 900, 910, 2],
]) {
  const { gl, draw, drawn } = card(how), cost = await measure(gl, draw), good = cost >= least && cost <= most && drawn() <= pictures;
  if (!good) bad++;
  console.log(`${good ? "good" : "FAIL"} ${name} takes ${cost.toFixed(1)} ms in ${drawn()} pictures`);
}
process.exit(bad ? 1 : 0);
