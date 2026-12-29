// opens our live pages in Safari and tells when each opens, what goes wrong and what gets drawn
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, readFileSync, existsSync } from "node:fs";
import { createServer } from "node:http";

const [kind = "livemac", home = "http://127.0.0.1:8128/"] = process.argv.slice(2), phone = kind.endsWith("phone"), PORT = phone ? 4723 : 4724;
const LIVE = process.env.LIVE ?? "https://hhs-ec-demons.github.io/asic2027"; // or a built page which is not live yet
// writes down each step of a start and each fault
const HOOK = `<script>{
  const was = [], say = (...a) => was.push(Math.round(performance.now()) + " " + a.join(" "));
  globalThis.trace = was;
  addEventListener("error", (e) => say("FAIL error", e.message, e.target?.src ?? e.filename, e.lineno), true);
  addEventListener("unhandledrejection", (e) => say("FAIL rejection", e.reason?.message ?? e.reason));
  for (const k of ["error", "warn"]) { const old = console[k]; console[k] = (...a) => { say("FAIL console", k, ...a); old(...a); }; }
  let last = "";
  new MutationObserver(() => {
    const bar = document.getElementById("load"), now = [document.documentElement.className, document.body?.className, bar?.getAttribute("aria-valuenow"), bar?.style.transform ? "laid" : ""].join(" ");
    if (now !== last) say(last = now);
  }).observe(document, { subtree: true, attributes: true, childList: true });
  // each step until our thread has all it needs
  for (const [what, name] of [[globalThis, "createImageBitmap"], [HTMLCanvasElement.prototype, "transferControlToOffscreen"], [HTMLImageElement.prototype, "decode"], [Worker.prototype, "postMessage"], [Worker.prototype, "terminate"]]) {
    const old = what[name];
    what[name] = function (...a) {
      try {
        const got = old.apply(this, a);
        if (got?.then) got.then(() => say("did", name), (e) => say("FAIL", name, e.name, e.message));
        else if (name !== "postMessage" || a[1]) say("did", name);
        return got;
      } catch (e) { say("FAIL", name, e.name, e.message); throw e; }
    };
  }
  addEventListener("DOMContentLoaded", () => say("night", getComputedStyle(document.getElementById("load"), "::before").backgroundImage.slice(-90)));
  // what a thread of its own says, and what it draws while our page loads, read back from its canvas
  const Old = Worker;
  globalThis.Worker = class extends Old {
    constructor(url, how) {
      super(url, how);
      if (!String(url).includes("grain")) return;
      say("grains start");
      this.addEventListener("message", ({ data }) => say("grains", data));
      this.addEventListener("error", (e) => say("FAIL grains", e.message));
    }
  };
  const all = globalThis.loads = [];
  new BroadcastChannel("steps").onmessage = ({ data }) => {
    if (!data.dots) return say("thread", data);
    const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    [pen.canvas.width, pen.canvas.height] = [data.dots.width, data.dots.height];
    pen.putImageData(data.dots, 0, 0);
    all.push([Math.round(performance.now()), pen.canvas.toDataURL("image/jpeg", 0.7)]);
  };
  // a virtual Mac shows no canvas at all, so our thread may stop there at its first one, and with "free" in our address our thread draws into a canvas of its own
  if (location.search.includes("free")) HTMLCanvasElement.prototype.transferControlToOffscreen = function () { return new OffscreenCanvas(this.width, this.height); };
}</script>`;
// tells our page what our thread does until its first picture, when each of its first pictures gets drawn, and now and then what lies in one, read back by our thread
const STEPS = `{ const line = new BroadcastChannel("steps"), t0 = performance.now(), say = (...a) => line.postMessage([Math.round(performance.now() - t0), ...a].join(" "));
  const lit = ({ data }) => { let n = 0; for (let i = 0; i < data.length; i += 4) n += data[i] + data[i + 1] + data[i + 2] > 0; return n; };
  let gl = null, n = 0;
  for (const [what, name] of [[self, "fetch"], [self, "createImageBitmap"], [OffscreenCanvas.prototype, "getContext"], [self.OffscreenCanvasRenderingContext2D?.prototype, "getImageData"], [self.WebGL2RenderingContext?.prototype, "texImage2D"]]) {
    const old = what?.[name];
    if (!old) { say("has no", name); continue; }
    what[name] = function (...a) {
      const told = (got) => say(name, name === "fetch" ? got.status + " " + got.type : name === "getContext" ? a[0] + " " + Boolean(got) : got?.data ? got.width + " by " + got.height + " with " + lit(got) + " lit dots" : got?.width ?? "", name === "texImage2D" ? "fault " + this.getError() : "");
      try {
        const got = old.apply(this, a);
        if (got?.then) got.then(told, (e) => say("FAIL", name, e.name, e.message));
        else told(got);
        if (name === "getContext" && a[0] === "webgl2") gl = got;
        return got;
      } catch (e) { say("FAIL", name, e.name, e.message); throw e; }
    };
  }
  const next = self.requestAnimationFrame;
  if (!next) say("has no clock");
  else self.requestAnimationFrame = (go) => next((now) => {
    const t = performance.now();
    try { go(now); } finally {
      if (gl && n++ < 5) say("picture", n, "drawn in", Math.round(performance.now() - t), "ms, fault", gl.getError());
      if (gl && n % 5 === 1 && n < 200) {
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, all = new Uint8Array(w * h * 4), step = Math.max(1, Math.ceil(w / 480)), [a, b] = [Math.floor(w / step), Math.floor(h / step)], dots = new Uint8ClampedArray(a * b * 4);
        gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, all);
        for (let y = 0; y < b; y++) for (let x = 0; x < a; x++) for (let c = 0; c < 4; c++) dots[(y * a + x) * 4 + c] = c < 3 ? all[((h - 1 - y * step) * w + x * step) * 4 + c] : 255;
        line.postMessage({ dots: new ImageData(dots, a, b) });
      }
    }
  });
}
`;
const nights = {}; // how often our page and our thread load our night pictures and our thread's script
createServer(async (q, r) => {
  const at = new URL(q.url, "http://x");
  const got = await fetch(LIVE + at.pathname + at.search).catch(() => null);
  if (!got) return r.writeHead(502).end();
  let body = Buffer.from(await got.arrayBuffer());
  const type = got.headers.get("content-type") ?? "text/plain";
  if (type.startsWith("text/html")) body = Buffer.from(String(body).replace("<head>", () => "<head>" + HOOK));
  if (at.pathname === "/grainworker.js") body = Buffer.concat([Buffer.from(STEPS), body]);
  if (/night|grainworker/.test(at.pathname)) (nights[at.pathname] ??= []).push(q.headers["sec-fetch-dest"] ?? q.headers.accept);
  r.writeHead(got.status, { "content-type": type, "content-length": body.length, "cache-control": "max-age=600" }).end(body);
}).listen(8128, "127.0.0.1");
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
let driver = null; // a rented Mac sometimes starts none, so we try again
const call = async (method, path, body) => {
  const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method, body: body && JSON.stringify(body), headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(300000) });
  const { value } = await r.json();
  if (value?.error) throw new Error(`${path} ${value.error} ${value.message}`);
  return value;
};
let up = null;
for (let i = 0; i < 5 && !up; i++) {
  driver?.kill("SIGKILL");
  driver = spawn("safaridriver", ["-p", String(PORT)], { stdio: "inherit" });
  driver.on("error", (e) => console.log(kind, "driver", e.message));
  driver.on("exit", (code, signal) => console.log(kind, "driver ended", code, signal));
  for (let k = 0; k < 60 && !up; k++) { await wait(500); up = await call("GET", "/status").catch(() => null); }
  if (!up) console.log(kind, "no driver yet");
}
const want = { browserName: "safari", pageLoadStrategy: "none", ...(phone && { platformName: "iOS", "safari:useSimulator": true, "safari:deviceUDID": process.env.PHONE }) };
const t0 = Date.now(), at = () => ((Date.now() - t0) / 1000).toFixed(1) + " s";
let session;
for (let i = 0; i < 6 && !session; i++) session = await call("POST", "/session", { capabilities: { alwaysMatch: want } }).catch((e) => console.log(kind, at(), "no session yet", e.message.slice(0, 160)));
if (!session) { console.log(kind, "FAIL no session"); driver.kill(); process.exit(1); }
const base = `/session/${session.sessionId}`;
const run = (f, ...args) => call("POST", `${base}/execute/sync`, { script: `return (${f}).apply(null, arguments)`, args });
const later = (f, ...args) => call("POST", `${base}/execute/async`, { script: `const done = arguments[arguments.length - 1]; (${f}).apply(null, arguments).then(done, (e) => done("FAIL " + e.message + " " + e.stack))`, args });
const say = (...a) => console.log(kind, at(), ...a.map((x) => typeof x === "string" ? x : JSON.stringify(x)));
const print = (name, png, wide) => {
  const jpg = `${kind}-${name}.jpg`;
  execFileSync("sips", ["-s", "format", "jpeg", "-s", "formatOptions", "62", "--resampleWidth", String(wide), png, "--out", jpg], { stdio: "ignore" });
  if (!existsSync(jpg)) return say("no picture", name);
  const text = readFileSync(jpg).toString("base64");
  for (let i = 0; i < text.length; i += 4000) console.log(`PICTURE ${kind}-${name} ${text.slice(i, i + 4000)}`);
  say("picture", name);
};
const screen = (name, wide = phone ? 300 : 640) => {
  const png = `${kind}-${name}.png`;
  if (phone) execFileSync("xcrun", ["simctl", "io", process.env.PHONE, "screenshot", png], { stdio: "ignore" });
  else execFileSync("screencapture", ["-x", png], { stdio: "inherit" });
  print(name, png, wide);
};
// what Safari's graphics drew into our canvas, read back dot by dot, since a virtual Mac shows no canvas on its screen
const drawn = async (name, { spread = null, after = null, map = false } = {}) => {
  const { w, h, text } = await run((spread, after, map) => {
    const scene = document.getElementById("scene"), s = map ? null : scene?.stage ?? scene?.bench, gl = s ? s.renderer.getContext() : document.getElementById("map").silicon.gl, [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
    if (s && spread !== null) { // a moment of our dispersion
      Object.assign(s, { spread, pose: null });
      s.look(0);
      for (let k = 0; k < 6; k++) s.act(0.1);
    }
    if (s && after !== null) { // and one of our film, so many seconds after a last number has left our chip
      cancelAnimationFrame(s.next);
      Object.assign(s, { next: 1, spread: 9 }); // no picture by its own clock, and all of our board is lit
      while (s.t < s.story.leave + after) for (const what of ["pass", "look", "act"]) s[what](1 / 60);
    }
    if (s) s.draw();
    else document.getElementById("map").keep();
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    let text = "";
    for (let i = 0; i < dots.length; i += 32768) text += String.fromCharCode(...dots.subarray(i, i + 32768));
    return { w, h, text: btoa(text) };
  }, spread, after, map);
  const dots = Buffer.from(text, "base64"), row = Math.ceil(w * 3 / 4) * 4, bmp = Buffer.alloc(54 + row * h);
  bmp.write("BM", 0);
  for (const [at, v] of [[2, bmp.length], [10, 54], [14, 40], [18, w], [22, h]]) bmp.writeUInt32LE(v, at);
  bmp.writeUInt16LE(1, 26);
  bmp.writeUInt16LE(24, 28);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) bmp[54 + y * row + x * 3 + c] = dots[(y * w + x) * 4 + 2 - c];
  writeFileSync(`${kind}-${name}.bmp`, bmp);
  print(name, `${kind}-${name}.bmp`, 640);
};
// six moments of our loading screen as a thread drew it, first and last ones too
const loads = async (name) => {
  say("loads so far", nights);
  const all = await run(() => globalThis.loads?.splice(0) ?? []), pick = [...new Set([0, 0.2, 0.4, 0.6, 0.8, 1].map((f) => Math.round(f * (all.length - 1))))];
  say("loading screen", name, all.length, "looks", all.length ? [all[0][0], all.at(-1)[0]] : "FAIL none");
  if (all.length) for (const [i, k] of pick.entries()) {
    const text = all[k][1].split(",")[1];
    for (let j = 0; j < text.length; j += 4000) console.log(`PICTURE ${kind}-load-${name}-${i} ${text.slice(j, j + 4000)}`);
  }
};
const until = async (what, f, seconds = 120) => {
  for (let i = 0; i < seconds; i++) { if (await run(f).catch(() => null)) return say(what); await wait(1000); }
  say("FAIL", what, "not within", seconds, "s");
};
const lines = async (what) => { for (const line of await run((what) => globalThis[what]?.splice(0) ?? [], what)) console.log(" ", line); };
const kill = async () => { try { execFileSync("pkill", ["-9", "-f", "com.apple.WebKit.GPU"], { stdio: "inherit" }); } catch (e) { say("nothing to kill", e.message); } };
const go = async (path) => {
  await call("POST", `${base}/url`, { url: home + path });
  for (let i = 0; i < 80; i++) if (await run((h) => location.href === h && document.readyState !== "loading", home + path).catch(() => false)) break; else await wait(100);
};
try {
  await call("POST", `${base}/timeouts`, { script: 60000 });
  if (!phone) await call("POST", `${base}/window/rect`, { x: 0, y: 25, width: 1000, height: 640 }).catch(() => {});
  await go("programs/identify.s"); // our own server is awake
  for (const round of ["first", "again", "free"]) {
    await go(`?device=uart&round=${round}`);
    await wait(round === "first" ? 600 : 0);
    screen(`front-${round}-start`);
    await until(`front page is open, ${round}`, () => Boolean(globalThis.trace?.length) && !document.documentElement.classList.contains("loading"), 90);
    await lines("trace");
    await loads(`front-${round}`);
  }
  say(await run(() => {
    const s = document.getElementById("scene").stage;
    return s ? { cost: s.cost, weak: s.weak, moving: s.moving, still: s.still, dpr: devicePixelRatio, size: [innerWidth, innerHeight], high: document.documentElement.scrollHeight, stops: s.stops.map(Math.round) } : "FAIL no 3D";
  }));
  for (const i of [0, 3, 5, 6, 7]) {
    await run((i) => scrollTo(0, document.getElementById("scene").stage.stops[i]), i);
    await wait(2200);
    say("stop", i, await run(() => [scrollY, document.body.dataset.scene, document.body.className]));
    await drawn(`stop${i}`);
  }
  screen("front-end");
  await run(() => scrollTo(0, 0));
  await wait(1500);
  for (const spread of [0, 0.3, 0.7, 1.2]) await drawn(`spread${spread * 10}`, { spread });
  await lines("trace");
  await go("?device=uart&round=film");
  await until("front page is open for its film", () => document.getElementById("scene")?.stage?.shut === false && document.body.dataset.state === "read", 90);
  await run(() => document.querySelectorAll("#send button")[1].click());
  await until("our film runs", () => { const s = document.getElementById("scene").stage; return Boolean(s.film && s.story); }, 30);
  for (const after of [-0.1, 0.4, 0.8, 1.2, 2.1]) await drawn(`film${Math.round(after * 10)}`, { after });
  await lines("trace");
  await go("chip/?free");
  await wait(500);
  screen("board-start");
  await until("inspect page is open", () => Boolean(globalThis.trace?.length) && !document.documentElement.classList.contains("loading"), 90);
  await loads("board");
  await wait(4000);
  await drawn("board");
  await run(() => [...document.querySelectorAll("#parts button")].find((one) => /our chip/i.test(one.textContent)).click());
  await until("our chip is open", () => document.body.dataset.at === "chip", 20);
  await wait(1500);
  await drawn("board-chip");
  await run(() => document.getElementById("dive").click());
  await until("our map is here", () => document.body.dataset.at === "map" && Boolean(document.getElementById("map").silicon?.lit.length), 90);
  await wait(1500);
  await drawn("map", { map: true });
  for (let i = 0; i < 3; i++) { await run(() => document.querySelector("#zoom button").click()); await wait(700); }
  say(await run(() => { const { view, cost, moving } = document.getElementById("map"); return { high: view.high, cost, moving, said: document.getElementById("said").textContent }; }));
  await drawn("map-near", { map: true });
  screen("map-end");
  await lines("trace");
  for (const round of ["first", "again", "free"]) {
    await go(`lab.html?${round}`);
    await wait(300);
    if (round === "first") screen("lab-start");
    await until(`lab has read all bytes, ${round}`, () => document.querySelector("#count").textContent.includes("bytes read"), 90);
    say(await run(() => [document.querySelector("#verdict").textContent, document.querySelector("#count").textContent]));
    await wait(1000);
    await lines("trace");
    await loads(`lab-${round}`);
  }
  screen("lab-end");
} catch (e) { say("FAIL", e.message); }
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
