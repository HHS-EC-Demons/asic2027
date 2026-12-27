// opens our live page in Safari, on a simulated iPhone or on a Mac, taps like a visitor and prints small pictures into this log
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, readFileSync } from "node:fs";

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
console.log(kind, at(), JSON.stringify(session.capabilities));
const base = `/session/${session.sessionId}`;
const run = (f, ...args) => call("POST", `${base}/execute/sync`, { script: `return (${f}).apply(null, arguments)`, args });
const later = (f, ...args) => call("POST", `${base}/execute/async`, { script: `(${f}).apply(null, arguments)`, args });
// a true picture of this screen, and "canvas" is what our 3D view holds right after it is drawn
const picture = async (name, wide = phone ? 390 : 760, way = "screen") => {
  const png = `${kind}-${name}.png`, jpg = `${kind}-${name}.jpg`;
  if (way === "canvas") {
    const url = await run(() => {
      const s = document.getElementById("scene").stage;
      s.lens.render(s.scene, s.camera, { focus: s.far, open: s.pose.blur, shine: 0.55 });
      return s.canvas.toDataURL("image/png");
    });
    writeFileSync(png, Buffer.from(url.split(",")[1], "base64"));
  } else if (way === "driver") writeFileSync(png, Buffer.from(await call("GET", `${base}/screenshot`), "base64"));
  else if (phone) execFileSync("xcrun", ["simctl", "io", process.env.PHONE, "screenshot", png], { stdio: "ignore" });
  else execFileSync("screencapture", ["-x", png], { stdio: "inherit" });
  execFileSync("sips", ["-s", "format", "jpeg", "-s", "formatOptions", "62", "--resampleWidth", String(wide), png, "--out", jpg], { stdio: "ignore" });
  const text = readFileSync(jpg).toString("base64");
  for (let i = 0; i < text.length; i += 4000) console.log(`PICTURE ${kind}-${name} ${text.slice(i, i + 4000)}`);
  console.log(kind, at(), "picture", name);
};
const until = async (what, f, seconds = 120) => {
  for (let i = 0; i < seconds; i++) { if (await run(f).catch((e) => (console.log(e.message), null))) return console.log(kind, at(), what); await wait(1000); }
  console.log(kind, "FAIL", what, "not within", seconds, "s");
};
try {
  await call("POST", `${base}/timeouts`, { script: 60000 });
  if (!phone) await call("POST", `${base}/window/rect`, { width: 1440, height: 900 }).catch(() => {});
  await call("POST", `${base}/url`, { url: home + "?device=uart" });
  for (let i = 0; i < 60; i++) if (await run((h) => location.href.startsWith(h) && document.readyState !== "loading", home).catch(() => false)) break; else await wait(100);
  await run(() => {
    window.faults = [];
    addEventListener("error", (e) => window.faults.push("error " + e.message));
    addEventListener("unhandledrejection", (e) => window.faults.push("rejection " + (e.reason?.message ?? e.reason)));
    for (const k of ["error", "warn"]) { const old = console[k]; console[k] = (...a) => { window.faults.push(k + " " + a.join(" ").slice(0, 600)); old.apply(console, a); }; }
    return location.href;
  });
  console.log(kind, at(), "page has begun", JSON.stringify(await run(() => ({ calm: matchMedia("(prefers-reduced-motion: reduce)").matches, hidden: document.hidden, href: location.href }))));
  await until("still or 3D seen", () => document.readyState !== "loading" && document.querySelector("#send") !== null);
  await until("3D is on", () => document.body.classList.contains("live") || document.body.classList.contains("flat"));
  await until("our chip has answered", () => Boolean(document.getElementById("scene").stage?.story));
  await wait(2500);
  console.log(kind, JSON.stringify(await run(() => {
    const s = document.getElementById("scene").stage, gl = s.renderer.getContext(), info = gl.getExtension("WEBGL_debug_renderer_info");
    const bad = s.renderer.info.programs.filter((p) => !gl.getProgramParameter(p.program, gl.LINK_STATUS)).map((p) => p.name);
    return { agent: navigator.userAgent, size: [innerWidth, innerHeight, devicePixelRatio], canvas: [s.canvas.width, s.canvas.height], gpu: info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL), programs: s.renderer.info.programs.length, bad, error: gl.getError(), classes: document.body.className };
  })));
  const probe = async (what) => console.log(kind, "probe", what, JSON.stringify(await run(() => {
    const s = document.getElementById("scene").stage, out = { t: s.t, scroll: s.scroll, y: scrollY, dirty: s.dirty, seen: s.seen, film: s.film, story: Boolean(s.story), picture: s.picture, reel: s.reel?.n, lid: s.lid, from: s.pose?.from, faults: window.faults.slice(0, 6) };
    for (const [name, f] of [["look", () => s.look(0.016)], ["act", () => s.act(0.016)], ["draw", () => s.lens.render(s.scene, s.camera, { focus: s.far, open: s.pose.blur, shine: 0.55 })]]) {
      try { f(); } catch (e) { out[name] = `${e.name} ${e.message} ${e.stack}`.slice(0, 700); }
    }
    out.error = s.renderer.getContext().getError();
    return out;
  })));
  const rate = () => later(function (done) { let n = 0; const t = performance.now(), f = () => { n++; performance.now() - t > 3000 ? done(Math.round(n / (performance.now() - t) * 1000)) : requestAnimationFrame(f); }; requestAnimationFrame(f); });
  console.log(kind, at(), "frames a second", await rate());
  await picture("title");
  await picture("driver", undefined, "driver");
  await picture("canvas", undefined, "canvas");
  await probe("title");
  for (const n of [1, 2, 3, 4, 5]) {
    await run((k) => scrollTo(0, k * document.querySelector("section").offsetHeight), n);
    await wait(phone ? 6000 : 5000);
    await picture("stop" + n);
    if (n === 2) await picture("canvas2", undefined, "canvas");
  }
  await run(() => scrollTo(0, 0));
  await wait(5000);
  await run(() => {
    const s = document.getElementById("scene").stage;
    window.at = (x, y, z) => { const v = s.camera.position.clone().set(x, y, z).applyMatrix4(s.sender.screen.top.matrixWorld).project(s.camera); return [Math.round((v.x + 1) / 2 * innerWidth), Math.round((1 - v.y) / 2 * s.canvas.clientHeight)]; };
    window.keyAt = (i, k) => window.at((i + 0.5 - 5) * 0.4, 0.14, 0.02 + (k + 0.5) * 0.37);
  });
  const tap = async (f, ...args) => {
    const [x, y] = await run(new Function("f", "a", "return window[f].apply(null, a)"), f, args);
    await call("POST", `${base}/actions`, { actions: [{ type: "pointer", id: "one", parameters: { pointerType: phone ? "touch" : "mouse" }, actions: [{ type: "pointerMove", duration: 0, x, y }, { type: "pointerDown", button: 0 }, { type: "pause", duration: 60 }, { type: "pointerUp", button: 0 }] }] });
    await wait(700);
    return [x, y, await run(() => { const f = document.getElementById("message"), s = document.getElementById("scene").stage; return { value: f.value, on: document.activeElement === f, text: s.text, film: s.film, scene: document.body.dataset.scene, high: innerHeight }; })];
  };
  console.log(kind, "tap on 3D key q", JSON.stringify(await tap("keyAt", 0, 1)));
  console.log(kind, "tap on 3D delete key", JSON.stringify(await tap("keyAt", 9, 2)));
  console.log(kind, "tap on 3D screen", JSON.stringify(await tap("at", 1.2, 0.1, -0.85)));
  await picture("typing");
  await run(() => document.getElementById("message").blur());
  await wait(1500);
  console.log(kind, "tap on gold key", JSON.stringify(await tap("at", 1.4, 0.14, 1.5)));
  const sent = Date.now();
  for (const n of [1, 2, 3, 4, 5]) { await wait(900); await picture("film" + n, phone ? 260 : 520); console.log(kind, "film time", await run(() => document.getElementById("scene").stage.t.toFixed(2)), "after", ((Date.now() - sent) / 1000).toFixed(1), "s"); }
  await until("film over", () => !document.getElementById("scene").stage.film);
  await wait(1500);
  await picture("end");
  console.log(kind, "answer", await run(() => document.getElementById("answer").textContent));
} catch (e) { console.log(kind, "FAIL", e.message); }
console.log(kind, "faults", JSON.stringify(await run(() => window.faults).catch((e) => e.message)));
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
