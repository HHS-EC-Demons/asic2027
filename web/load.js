// gets files for a worker, which could ask for these only after its own script came, or gives none once one does not load
export function load(worker, ...names) {
  const all = names.map((name) => fetch(new URL(name, import.meta.url), { priority: "low" }).then((got) => (got.ok ? got.arrayBuffer() : Promise.reject())));
  Promise.all(all).catch(() => []).then((files) => worker.postMessage({ files }, files));
}
