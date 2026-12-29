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
}</script>`;
createServer(async (q, r) => {
  const at = new URL(q.url, "http://x");
  const got = await fetch(LIVE + at.pathname + at.search).catch(() => null);
  if (!got) return r.writeHead(502).end();
  let body = Buffer.from(await got.arrayBuffer());
  const type = got.headers.get("content-type") ?? "text/plain";
  if (type.startsWith("text/html")) body = Buffer.from(String(body).replace("<head>", () => "<head>" + HOOK));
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
const drawn = async (name, { wet = null, map = false } = {}) => {
  const { w, h, text } = await run((wet, map) => {
    const scene = document.getElementById("scene"), s = map ? null : scene?.stage ?? scene?.bench, gl = s ? s.renderer.getContext() : document.getElementById("map").silicon.gl, [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
    if (s && wet !== null) { // a moment of our wash
      Object.assign(s, { wet, shut: true, pose: null, part: 1, waits: false, story: null, reel: null, heard: false, t: 0 });
      s.look(0);
      s.act(0);
    }
    if (s) s.draw();
    else document.getElementById("map").keep();
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    let text = "";
    for (let i = 0; i < dots.length; i += 32768) text += String.fromCharCode(...dots.subarray(i, i + 32768));
    return { w, h, text: btoa(text) };
  }, wet, map);
  const dots = Buffer.from(text, "base64"), row = Math.ceil(w * 3 / 4) * 4, bmp = Buffer.alloc(54 + row * h);
  bmp.write("BM", 0);
  for (const [at, v] of [[2, bmp.length], [10, 54], [14, 40], [18, w], [22, h]]) bmp.writeUInt32LE(v, at);
  bmp.writeUInt16LE(1, 26);
  bmp.writeUInt16LE(24, 28);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) bmp[54 + y * row + x * 3 + c] = dots[(y * w + x) * 4 + 2 - c];
  writeFileSync(`${kind}-${name}.bmp`, bmp);
  print(name, `${kind}-${name}.bmp`, 640);
};
// our loading screen once more, with some lamps lit and with all, and twice while one blinks
const loader = async (name) => {
  for (const [i, lamps] of [0, 5, 5, 14].entries()) {
    await run((lamps) => {
      const load = document.getElementById("load");
      document.body.classList.remove("live");
      document.documentElement.classList.add("loading");
      load.classList.toggle("full", lamps === 14);
      load.style.setProperty("--lamps", lamps);
    }, lamps);
    await wait(700 + i * 130);
    screen(`loader-${name}-${i}`, phone ? 300 : 1100);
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
  for (const round of ["first", "again"]) {
    await go(`?device=uart&round=${round}`);
    await wait(round === "first" ? 600 : 0);
    screen(`front-${round}-start`);
    await until(`front page is open, ${round}`, () => Boolean(globalThis.trace?.length) && !document.documentElement.classList.contains("loading"), 90);
    await lines("trace");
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
  for (const wet of [0, 0.3, 0.6, 1.2]) await drawn(`wash${wet * 10}`, { wet });
  await loader("front");
  await lines("trace");
  await go("chip/");
  await wait(500);
  screen("board-start");
  await until("inspect page is open", () => Boolean(globalThis.trace?.length) && !document.documentElement.classList.contains("loading"), 90);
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
  await loader("board");
  await lines("trace");
  await go("lab.html");
  await wait(300);
  screen("lab-start");
  await until("lab has read all bytes", () => document.querySelector("#count").textContent.includes("bytes read"), 90);
  say(await run(() => [document.querySelector("#verdict").textContent, document.querySelector("#count").textContent]));
  await lines("trace");
  screen("lab-end");
} catch (e) { say("FAIL", e.message); }
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
