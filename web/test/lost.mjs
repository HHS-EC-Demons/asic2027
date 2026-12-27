// takes Safari's graphics process away and looks at what our page draws after that
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, readFileSync, readdirSync, existsSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join } from "node:path";

const [kind = "lost", home = "http://127.0.0.1:8128/"] = process.argv.slice(2), phone = kind === "lostphone", PORT = phone ? 4723 : 4724;
// our page from this checkout, with one file in a chosen version, and what a build makes comes from our live page
const LIVE = "https://hhs-ec-demons.github.io/asic2027", KINDS = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".webp": "image/webp" };
let way = "now";
createServer((q, r) => {
  let p = new URL(q.url, "http://x").pathname;
  if (p === "/") p = "/index.html";
  if (p === "/blank") return r.writeHead(200, { "content-type": "text/html" }).end("<!doctype html><title>blank</title><p>blank");
  const file = p === "/picture.js" ? join("web/try", p) : join(p.startsWith("/programs/") ? "" : "web", p);
  if (p.startsWith("/three/") || !existsSync(file)) return r.writeHead(302, { location: LIVE + p, "access-control-allow-origin": "*" }).end();
  let body = readFileSync(file);
  if (p === "/index.html") body = String(body).replace("<script", `<script>globalThis.TRY = "${way}"</script><script`);
  r.writeHead(200, { "content-type": KINDS[extname(p)] ?? "text/plain", "cache-control": "no-store" }).end(body);
}).listen(8128, "127.0.0.1");
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const driver = spawn("safaridriver", ["-p", String(PORT)], { stdio: "inherit" });
const call = async (method, path, body) => {
  const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method, body: body && JSON.stringify(body), headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(300000) });
  const { value } = await r.json();
  if (value?.error) throw new Error(`${path} ${value.error} ${value.message}`);
  return value;
};
for (let i = 0; i < 60; i++) { await wait(500); if (await call("GET", "/status").catch(() => null)) break; }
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
const drawn = async (name) => {
  const { w, h, text } = await run(() => {
    const s = document.getElementById("scene").stage, gl = s.renderer.getContext(), [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
    s.lens.render(s.scene, s.camera, { focus: s.far, open: s.pose.blur, shine: 0.55 });
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    let text = "";
    for (let i = 0; i < dots.length; i += 32768) text += String.fromCharCode(...dots.subarray(i, i + 32768));
    return { w, h, text: btoa(text) };
  });
  const dots = Buffer.from(text, "base64"), row = Math.ceil(w * 3 / 4) * 4, bmp = Buffer.alloc(54 + row * h);
  bmp.write("BM", 0);
  for (const [at, v] of [[2, bmp.length], [10, 54], [14, 40], [18, w], [22, h]]) bmp.writeUInt32LE(v, at);
  bmp.writeUInt16LE(1, 26);
  bmp.writeUInt16LE(24, 28);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) bmp[54 + y * row + x * 3 + c] = dots[(y * w + x) * 4 + 2 - c];
  writeFileSync(`${kind}-${name}.bmp`, bmp);
  print(name, `${kind}-${name}.bmp`, 640);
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
  // does Safari keep any 2D canvas here at all
  await go("blank");
  const probe = async (when) => {
    await run((when) => {
      const out = (globalThis.trace ??= []), say = (...a) => out.push(`${Math.round(performance.now())} ${when}, ${a.join(" ")}`);
      const gl = (globalThis.deep ??= Object.assign(document.createElement("canvas"), { width: 64, height: 64 })).getContext("webgl2");
      const up = (c) => {
        const map = gl.createTexture(), at = gl.createFramebuffer(), dot = new Uint8Array(4);
        gl.bindTexture(gl.TEXTURE_2D, map);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
        gl.bindFramebuffer(gl.FRAMEBUFFER, at);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, map, 0);
        gl.readPixels(5, 5, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot);
        return `texture ${[...dot]} error ${gl.getError()} lost ${gl.isContextLost()}`;
      };
      const read = (g) => { try { return `canvas ${[...g.getImageData(5, 5, 1, 1).data]}`; } catch (e) { return e.message; } };
      const fill = (c, how) => { const g = c.getContext("2d", how); g.fillStyle = "#0c8"; g.fillRect(0, 0, c.width, c.height); return g; };
      for (const [name, make, how] of [["plain", () => document.createElement("canvas")], ["software", () => document.createElement("canvas"), { willReadFrequently: true }], ["offscreen", () => new OffscreenCanvas(1, 1)]]) {
        for (const [w, h] of [[64, 64], [1024, 1024], [2560, 1600]]) {
          const c = Object.assign(make(), { width: w, height: h });
          const first = up(c), g = fill(c, how);
          say(name, `${w}x${h}`, up(c), read(g), first === up(c) ? "same as empty" : "");
          c.width = c.height = 0;
          Object.assign(c, { width: w, height: h });
          say(name, `${w}x${h} used again`, up((fill(c, how), c)));
        }
      }
    }, when);
    await lines("trace");
  };
  await probe("at start");
  await kill();
  await wait(4000);
  await probe("after a loss");
  for (way of (process.env.WAYS ?? "now,blind,keep,fresh,soft,offscreen").split(",")) {
    await go(`?device=uart&way=${way}`);
    await until(`3D is on, ${way}`, () => document.body.classList.contains("live") || document.body.classList.contains("flat"));
    await until("our chip has answered", () => Boolean(document.getElementById("scene").stage?.story));
    await wait(2500);
    await drawn(`${way}-before`);
    await lines("trace");
    await run(() => { globalThis.back = false; document.getElementById("scene").addEventListener("webglcontextrestored", () => (globalThis.back = true), { once: true }); });
    await kill();
    await until("WebGL is back", () => globalThis.back, 60);
    await wait(3000);
    await drawn(`${way}-after`);
    await lines("trace");
  }
} catch (e) { say("FAIL", e.message); }
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
