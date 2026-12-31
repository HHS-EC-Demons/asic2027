// asks our learner in workers of three browsers, a new worker for each recording, and each has to write what python wrote
//   python3 web/test/learn.py pupil paper < numbers > said.txt && node web/test/learnweb.mjs said.txt
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { gzipSync } from "node:zlib";
import { build } from "esbuild";
import * as browsers from "playwright";

const WORKER = `import { learn, Unknown } from "./web/learn/learn.js";
onmessage = ({ data }) => {
  const start = performance.now();
  let said;
  try {
    said = learn(data);
  } catch (e) {
    said = e instanceof Unknown ? "# " + e.message : "! " + e.stack;
  }
  postMessage({ said, seconds: (performance.now() - start) / 1000 });
};`;

async function bundle(contents, external = []) {
  const { outputFiles: [{ text }] } = await build({
    stdin: { contents, resolveDir: process.cwd() }, bundle: true, write: false, format: "esm", target: "es2022", minify: true, external, logLevel: "warning",
  });
  return text;
}

// runs in a page, each engine has logarithms of its own
async function ask(recordings) {
  const out = [];
  for (const lines of recordings) {
    const worker = new Worker("worker.js", { type: "module" });
    out.push(await new Promise((done) => {
      worker.onmessage = ({ data }) => done(data);
      worker.onerror = (e) => done({ said: `! ${e.message}`, seconds: 0 });
      worker.postMessage(lines);
    }));
    worker.terminate();
  }
  return { out, logs: Array.from({ length: 4096 }, (_, i) => Math.log2(i + 1)) };
}

const all = 'export * from "./web/learn/learn.js"; export * from "./web/learn/exam.js";';
for (const [what, external] of [["learner with our compiler", []], ["learner alone", ["../describe/*"]]]) {
  const text = await bundle(all, external);
  console.log(`${what} has ${text.length} bytes, ${gzipSync(text).length} once zipped`);
}

const some = readFileSync(process.argv[2], "utf8").trim().split("\n").map((line) => JSON.parse(line)), files = { "/": "<!doctype html>", "/worker.js": await bundle(WORKER) };
const server = createServer(({ url }, res) => res.writeHead(url in files ? 200 : 404, { "content-type": url === "/" ? "text/html" : "text/javascript" }).end(files[url]));
await new Promise((done) => server.listen(0, done));
let bad = 0;
for (const name of ["chromium", "firefox", "webkit"]) {
  const browser = await browsers[name].launch(), page = await browser.newPage();
  await page.goto(`http://localhost:${server.address().port}/`);
  const { out, logs } = await page.evaluate(ask, some.map((r) => r.lines)), seconds = out.map((r) => r.seconds).sort((a, b) => a - b);
  some.forEach(({ name: which, said }, i) => {
    if (said !== out[i].said && ++bad < 4) console.log(`${which} differs in ${name}\n${said}\n--\n${out[i].said}`);
  });
  const [middle, most] = [seconds[seconds.length >> 1], seconds.at(-1)].map((s) => s.toFixed(2));
  const other = logs.map((x, i) => (x === Math.log2(i + 1) ? 0 : i + 1)).filter(Boolean);
  console.log(`${name} ${browser.version()} learns ${some.length} recordings, ${middle} s in the middle and ${most} s at most, other logarithms than node for ${other.join(" ") || "none"}`);
  await browser.close();
}
process.exit(bad ? 1 : 0);
