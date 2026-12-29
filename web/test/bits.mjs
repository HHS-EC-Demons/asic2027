// tries ways to hand a drawn word over to a thread in Safari, and tells which ones give a picture
import { spawn } from "node:child_process";
import { createServer } from "node:http";

const PORT = 4725, HOME = "http://127.0.0.1:8127/";
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
createServer((q, r) => r.writeHead(200, { "content-type": "text/html" }).end("<!doctype html><title>bits</title><p>bits</p>")).listen(8127, "127.0.0.1");
const call = async (method, path, body) => {
  const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method, body: body && JSON.stringify(body), headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(120000) });
  const { value } = await r.json();
  if (value?.error) throw new Error(`${path} ${value.error} ${value.message}`);
  return value;
};
const driver = spawn("safaridriver", ["-p", String(PORT)], { stdio: "inherit" });
for (let i = 0; i < 120; i++) { await wait(500); if (await call("GET", "/status").catch(() => null)) break; }
let session;
for (let i = 0; i < 6 && !session; i++) session = await call("POST", "/session", { capabilities: { alwaysMatch: { browserName: "safari" } } }).catch((e) => console.log("no session yet", e.message.slice(0, 160)));
if (!session) { console.log("FAIL no session"); driver.kill(); process.exit(1); }
const base = `/session/${session.sessionId}`;
const later = (f, ...args) => call("POST", `${base}/execute/async`, { script: `const done = arguments[arguments.length - 1]; (${f}).apply(null, arguments).then(done, (e) => done("FAIL " + e.message))`, args });
await call("POST", `${base}/timeouts`, { script: 60000 });
await call("POST", `${base}/url`, { url: HOME });
const found = await later(async () => {
  const out = [], say = (...a) => out.push(a.join(" "));
  const word = (canvas, how) => {
    const pen = canvas.getContext("2d", how);
    Object.assign(pen, { font: `600 ${canvas.height * 0.7}px sans-serif`, fillStyle: "#fff" });
    pen.fillText("Loading", 4, canvas.height * 0.75);
    return pen;
  };
  const made = (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h });
  // how many dots of a picture hold light
  const lit = (bits) => {
    const pen = made(bits.width, bits.height).getContext("2d", { willReadFrequently: true });
    pen.drawImage(bits, 0, 0);
    const { data } = pen.getImageData(0, 0, bits.width, bits.height);
    let n = 0;
    for (let i = 3; i < data.length; i += 4) n += data[i] > 0;
    return n;
  };
  const frame = () => new Promise((go) => requestAnimationFrame(go));
  const calm = { willReadFrequently: true };
  const ways = {
    canvas: async (w, h) => { const c = made(w, h); word(c); return createImageBitmap(c); },
    "canvas after a picture": async (w, h) => { const c = made(w, h); word(c); await frame(); await frame(); return createImageBitmap(c); },
    "canvas on our page": async (w, h) => { const c = made(w, h); document.body.append(c); word(c); await frame(); return createImageBitmap(c); },
    "canvas in memory": async (w, h) => { const c = made(w, h); word(c, calm); return createImageBitmap(c); },
    "dots of a canvas": async (w, h) => { const c = made(w, h), pen = word(c); return createImageBitmap(pen.getImageData(0, 0, w, h)); },
    "dots of a canvas in memory": async (w, h) => { const c = made(w, h), pen = word(c, calm); return createImageBitmap(pen.getImageData(0, 0, w, h)); },
    offscreen: async (w, h) => { const c = new OffscreenCanvas(w, h); word(c); return c.transferToImageBitmap(); },
    "offscreen in memory": async (w, h) => { const c = new OffscreenCanvas(w, h); word(c, calm); return createImageBitmap(c); },
  };
  say(navigator.userAgent);
  for (const [w, h] of [[60, 20], [260, 90], [900, 300]]) for (const [name, way] of Object.entries(ways)) {
    const t = performance.now();
    try {
      const bits = await way(w, h);
      say(`${w}x${h}`, name, "gives", bits.width, bits.height, "with", lit(bits), "lit dots in", Math.round(performance.now() - t), "ms");
    } catch (e) { say(`${w}x${h}`, name, "FAIL", e.name, e.message); }
  }
  return out;
});
console.log([].concat(found).join("\n"));
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
