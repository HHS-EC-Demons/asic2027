// one worker for both views, only answers to its newest job get through
import { load } from "./load.js";

const worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
let id = 0;
let tell = null; // who waits for an answer
let lost = null; // set once our worker did not start

worker.onmessage = ({ data }) => {
  if (data.id !== id) return;
  const fn = tell;
  if (data.result || data.error) tell = null;
  fn?.(data);
};
worker.onerror = () => {
  lost = { error: "Chip could not start. Reload this page, or try a newer browser." };
  tell?.(lost);
};
load(worker, "core.wasm");

export function post(job, fn) {
  const old = tell;
  tell = fn;
  old?.({ error: "Another run took its place. Run it again to see it end." });
  if (lost) fn?.(lost);
  else worker.postMessage({ ...job, id: ++id });
}

export const cancel = () => post({ stop: true }, null);
