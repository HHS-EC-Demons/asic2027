// takes Safari's graphics process away and looks at what our page draws after that
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, readFileSync, existsSync } from "node:fs";

const [kind = "lost", home = "https://asic2027.netlify.app/"] = process.argv.slice(2), phone = kind === "lostphone", PORT = phone ? 4723 : 4724;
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
try {
  await call("POST", `${base}/timeouts`, { script: 60000 });
  if (!phone) await call("POST", `${base}/window/rect`, { x: 0, y: 25, width: 1000, height: 640 }).catch(() => {});
  await call("POST", `${base}/url`, { url: home + "?device=uart" });
  for (let i = 0; i < 80; i++) if (await run((h) => location.href.startsWith(h) && document.readyState !== "loading", home).catch(() => false)) break; else await wait(100);
  await run(() => {
    window.log = [];
    const note = (e) => window.log.push(`${Math.round(performance.now())} ${e.type} ${e.target?.id || e.target?.tagName || ""} ${e.message ?? e.reason?.message ?? e.statusMessage ?? ""}`);
    for (const name of ["error", "unhandledrejection", "focusin", "focusout", "pointerdown", "pointerup", "pointercancel", "touchstart", "touchmove", "touchend", "mousedown", "click", "submit", "wheel", "scroll", "selectstart", "contextmenu", "resize"]) if (!/pointer|touch|mouse|focus|click|wheel|select/.test(name)) addEventListener(name, note, { capture: true, passive: true });
    for (const name of ["webglcontextlost", "webglcontextrestored", "webglcontextcreationerror"]) document.getElementById("scene").addEventListener(name, note);
    for (const k of ["error", "warn", "log"]) { const old = console[k]; console[k] = (...a) => { window.log.push(k + " " + a.join(" ").slice(0, 500)); old.apply(console, a); }; }
  });
  say("page has begun", await run(() => ({ calm: matchMedia("(prefers-reduced-motion: reduce)").matches, size: [innerWidth, innerHeight, devicePixelRatio] })));
  await until("3D is on", () => document.body.classList.contains("live") || document.body.classList.contains("flat"));
  await until("our chip has answered", () => Boolean(document.getElementById("scene").stage?.story));
  await wait(2500);
  // which 2D canvases still draw while WebGL comes back, and which of these reach a texture
  await later(async () => {
    const { redraw } = await import(new URL("picture.js", location.href).href);
    window.redraw = redraw;
    const s = document.getElementById("scene").stage, seen = new Set(), now = () => Math.round(performance.now());
    s.scene.traverse((o) => { for (const m of [o.material ?? []].flat()) for (const v of [...Object.values(m), ...Object.values(m.uniforms ?? {}).map((u) => u?.value)]) for (const t of [v].flat()) if (t?.isTexture && t.draw) seen.add(t); });
    window.maps = [...seen];
    const full = (dots) => { let n = 0; for (let i = 0; i < dots.length; i += 4) n += dots[i] + dots[i + 1] + dots[i + 2] + dots[i + 3] > 0; return n; };
    const up = (c) => {
      const gl = s.renderer.getContext(), w = Math.min(c.width, 256), h = Math.min(c.height, 256), dots = new Uint8Array(w * h * 4), map = gl.createTexture(), at = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, map);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
      gl.bindFramebuffer(gl.FRAMEBUFFER, at);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, map, 0);
      gl.readPixels((c.width - w) >> 1, (c.height - h) >> 1, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
      const wrong = gl.getError();
      gl.deleteFramebuffer(at);
      gl.deleteTexture(map);
      s.renderer.resetState();
      return `${full(dots)} of ${w * h} dots in a texture${wrong ? ` error ${wrong}` : ""}`;
    };
    const look = (when, what, c) => {
      const g = c.getContext("2d");
      let own = "no dots";
      try { own = `${c.width}x${c.height} ${full(g.getImageData(0, 0, c.width, c.height).data)} dots`; } catch (e) { own = e.message; }
      window.log.push(`${now()} ${when}, ${what} ${own}, ${up(c)}, lost ${g.isContextLost?.()}`);
    };
    const box = (c, w = 64, h = 64) => { Object.assign(c, { width: w, height: h }).getContext("2d").fillRect(0, 0, w, h); return c; };
    const kept = box(document.createElement("canvas")), used = box(document.createElement("canvas"));
    for (const [name, c] of [["kept", kept], ["used", used], ["picture", window.maps[0].image]]) for (const e of ["contextlost", "contextrestored"]) c.addEventListener(e, () => window.log.push(`${now()} ${name} ${e}`));
    window.look = (when) => {
      look(when, "kept", kept);
      look(when, "used again", box(used));
      look(when, "new", box(document.createElement("canvas")));
      look(when, "new and large", box(document.createElement("canvas"), 2048, 1024));
      const t = window.maps[0];
      t.draw();
      look(when, "picture", t.image);
    };
    window.look("at start");
    document.getElementById("scene").addEventListener("webglcontextrestored", () => { window.look("on restore"); for (const ms of [0, 16, 100, 500]) setTimeout(() => window.look(`${ms} ms after`), ms); });
    return window.maps.length;
  }).then((n) => say("pictures", n));
  const kill = async (name) => {
    await run(() => { window.back = false; document.getElementById("scene").addEventListener("webglcontextrestored", () => (window.back = true), { once: true }); });
    try { execFileSync("pkill", ["-9", "-f", "com.apple.WebKit.GPU"], { stdio: "inherit" }); } catch (e) { say("nothing to kill", e.message); }
    await until("WebGL is back", () => window.back, 60);
    await wait(3000);
    await drawn(name);
    for (const line of await run(() => window.log.splice(0))) console.log(" ", line);
  };
  await drawn("before");
  await kill("after");
  await run(() => window.redraw());
  await wait(1500);
  await drawn("again");
  await kill("second");
} catch (e) { say("FAIL", e.message); }
say("log", await run(() => window.log).catch((e) => e.message));
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
