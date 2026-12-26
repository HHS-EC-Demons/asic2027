// one worker for both views, only answers to its newest job get through
const worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
let id = 0;
let tell = () => {};

worker.onmessage = ({ data }) => {
  if (data.id === id) tell(data);
};
worker.onerror = () => tell({ error: "Chip could not start. Reload this page, or try a newer browser." });

export function post(job, fn) {
  tell = fn;
  worker.postMessage({ ...job, id: ++id });
}

export const cancel = () => post({ stop: true }, () => {});
