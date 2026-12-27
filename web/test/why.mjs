// finds why our page looks other in Safari, tries single changes and takes a screen picture of each
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, readFileSync, existsSync } from "node:fs";

const [kind = "iphone", home = "https://asic2027.netlify.app/"] = process.argv.slice(2), phone = kind === "iphone", PORT = phone ? 4723 : 4724;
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
const until = async (what, f, seconds = 120) => {
  for (let i = 0; i < seconds; i++) { if (await run(f).catch(() => null)) return say(what); await wait(1000); }
  say("FAIL", what, "not within", seconds, "s");
};
const state = () => run(() => {
  const s = document.getElementById("scene").stage, gl = s.renderer.getContext(), dot = new Uint8Array(4), dots = [];
  s.lens.render(s.scene, s.camera, { focus: s.far, open: s.pose.blur, shine: 0.55 });
  for (const [x, y] of [[0.5, 0.5], [0.3, 0.5], [0.7, 0.4], [0.5, 0.2]]) { gl.readPixels(Math.round(gl.drawingBufferWidth * x), Math.round(gl.drawingBufferHeight * y), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot); dots.push([...dot]); }
  const url = s.canvas.toDataURL("image/jpeg", 0.5), box = s.canvas.getBoundingClientRect();
  return { lost: gl.isContextLost(), error: gl.getError(), dots, url: url.length, box: [box.x, box.y, box.width, box.height], seen: getComputedStyle(s.canvas).visibility, buffer: [gl.drawingBufferWidth, gl.drawingBufferHeight], size: [s.canvas.width, s.canvas.height], attributes: gl.getContextAttributes(), log: window.log.slice(-25) };
});
try {
  await call("POST", `${base}/timeouts`, { script: 60000 });
  if (!phone) await call("POST", `${base}/window/rect`, { x: 0, y: 25, width: 1000, height: 640 }).catch(() => {});
  await call("POST", `${base}/url`, { url: home + "?device=uart" });
  for (let i = 0; i < 80; i++) if (await run((h) => location.href.startsWith(h) && document.readyState !== "loading", home).catch(() => false)) break; else await wait(100);
  await run(() => {
    window.log = [];
    const note = (e) => window.log.push(`${Math.round(performance.now())} ${e.type} ${e.target?.id || e.target?.tagName || ""} ${e.message ?? e.reason?.message ?? e.statusMessage ?? ""}`);
    for (const name of ["error", "unhandledrejection", "focusin", "focusout", "pointerdown", "pointerup", "pointercancel", "touchstart", "touchmove", "touchend", "mousedown", "click", "submit", "wheel", "scroll", "selectstart", "contextmenu", "resize"]) addEventListener(name, note, { capture: true, passive: true });
    for (const name of ["webglcontextlost", "webglcontextrestored", "webglcontextcreationerror"]) document.getElementById("scene").addEventListener(name, note);
    for (const k of ["error", "warn", "log"]) { const old = console[k]; console[k] = (...a) => { window.log.push(k + " " + a.join(" ").slice(0, 500)); old.apply(console, a); }; }
  });
  say("page has begun", await run(() => ({ calm: matchMedia("(prefers-reduced-motion: reduce)").matches, size: [innerWidth, innerHeight, devicePixelRatio] })));
  await until("3D is on", () => document.body.classList.contains("live") || document.body.classList.contains("flat"));
  await until("our chip has answered", () => Boolean(document.getElementById("scene").stage?.story));
  await wait(2500);
  say("state", await state());
  screen("now");
  if (!phone) {
    // can Safari show any WebGL here at all, and our canvas after one plain clear
    await run(() => {
      for (const [i, name] of ["webgl2", "2d"].entries()) {
        const c = Object.assign(document.createElement("canvas"), { width: 200, height: 120, id: "test" + i });
        c.style.cssText = `position:fixed;z-index:9;left:${20 + i * 220}px;top:60px`;
        document.body.append(c);
        const g = c.getContext(name);
        if (i) { g.fillStyle = "blue"; g.fillRect(0, 0, 200, 120); } else { g.clearColor(1, 0, 0, 1); g.clear(g.COLOR_BUFFER_BIT); }
      }
      const s = document.getElementById("scene").stage, gl = s.renderer.getContext();
      window.frameWas = s.frame;
      s.frame = () => {}; // our loop rests from its next frame on
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clearColor(1, 0, 1, 1);
      gl.clear(gl.COLOR_BUFFER_BIT);
    });
    await wait(1500);
    screen("control");
    await run(() => { const s = document.getElementById("scene").stage; s.canvas.style.display = "none"; void s.canvas.offsetHeight; s.canvas.style.display = ""; });
    await wait(1500);
    screen("again");
    for (const [name, sharp, samples] of [["small", 0.5, 4], ["plain", 0.5, 0]]) {
      say(name, await run((sharp, samples) => {
        const s = document.getElementById("scene").stage;
        s.sharp = sharp;
        s.lens.main.samples = samples;
        s.resize();
        s.lens.render(s.scene, s.camera, { focus: s.far, open: s.pose.blur, shine: 0.55 });
        return [s.canvas.width, s.canvas.height, s.renderer.getContext().getError(), s.renderer.getContext().isContextLost()];
      }, sharp, samples));
      await wait(1500);
      screen(name);
    }
    say("state", await state());
  } else {
    const change = async (name, f) => { say(name, await later(f)); await wait(2500); screen(name); };
    await change("noshadow", async () => { const s = document.getElementById("scene").stage; s.scene.traverse((o) => o.isDirectionalLight && (o.castShadow = false)); return "ok"; });
    await change("basic", async () => {
      const s = document.getElementById("scene").stage, r = s.renderer;
      s.scene.traverse((o) => { if (o.isDirectionalLight) { o.castShadow = true; o.shadow.map?.dispose(); o.shadow.map = null; } for (const m of [o.material ?? []].flat()) m.needsUpdate = true; });
      r.shadowMap.type = 0;
      r.shadowMap.needsUpdate = true;
      return "ok";
    });
    await change("short", async () => {
      const THREE = await import(new URL("three/three.module.js", location.href).href);
      const s = document.getElementById("scene").stage, r = s.renderer;
      s.scene.traverse((o) => {
        if (o.isDirectionalLight) {
          o.shadow.map?.dispose();
          const { x, y } = o.shadow.mapSize, map = o.shadow.map = new THREE.WebGLRenderTarget(x, y);
          Object.assign(map.depthTexture = new THREE.DepthTexture(x, y, THREE.UnsignedShortType), { name: "sun", format: THREE.DepthFormat, compareFunction: THREE.LessEqualCompare, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter });
        }
        for (const m of [o.material ?? []].flat()) m.needsUpdate = true;
      });
      r.shadowMap.type = THREE.PCFShadowMap;
      r.shadowMap.needsUpdate = true;
      return "ok";
    });
    await change("first", async () => {
      const s = document.getElementById("scene").stage, r = s.renderer;
      s.scene.traverse((o) => { if (o.isDirectionalLight) { o.shadow.map?.dispose(); o.shadow.map = null; } });
      r.shadowMap.needsUpdate = true;
      return "ok";
    });
    say("state", await state());
    // press Send as a finger does, with words picked and without
    await run(() => {
      const s = document.getElementById("scene").stage;
      window.at = (x, y, z) => { const v = s.camera.position.clone().set(x, y, z).applyMatrix4(s.sender.screen.top.matrixWorld).project(s.camera); return [Math.round((v.x + 1) / 2 * innerWidth), Math.round((1 - v.y) / 2 * s.canvas.clientHeight)]; };
    });
    const tap = async (what, ...a) => {
      const [x, y] = await run((...a) => window.at(...a), ...a);
      await run(() => (window.log = []));
      await call("POST", `${base}/actions`, { actions: [{ type: "pointer", id: "one", parameters: { pointerType: "touch" }, actions: [{ type: "pointerMove", duration: 0, x, y }, { type: "pointerDown", button: 0 }, { type: "pause", duration: 60 }, { type: "pointerUp", button: 0 }] }] });
      await wait(900);
      say("tap", what, [x, y], await run((x, y) => { const f = document.getElementById("message"), s = document.getElementById("scene").stage; return { under: document.elementFromPoint(x, y)?.tagName, on: document.activeElement === f, picked: [f.selectionStart, f.selectionEnd], film: s.film, t: s.t, view: [innerHeight, visualViewport.height, visualViewport.offsetTop, visualViewport.scale, scrollY], log: window.log }; }, x, y));
    };
    await tap("gold key first", 1.4, 0.14, 1.5);
    await wait(12000);
    await tap("our 3D screen", 1.2, 0.1, -0.85);
    screen("focus");
    await wait(3000);
    await tap("gold key while typing", 1.4, 0.14, 1.5);
    await wait(1000);
    screen("film");
    await wait(11000);
    await run(() => document.getElementById("message").blur());
    await wait(1000);
    await tap("gold key after a blur", 1.4, 0.14, 1.5);
    await wait(1000);
    screen("film2");
  }
} catch (e) { say("FAIL", e.message); }
say("log", await run(() => window.log).catch((e) => e.message));
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
