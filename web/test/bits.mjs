// tries ways to hand a picture over to a thread in Safari, and tells which ones arrive there and get into WebGL, with SERVE=1 it only shows its page at port 8127
import { spawn } from "node:child_process";
import { createServer } from "node:http";

const PORT = 4725, HOME = "http://127.0.0.1:8127/", LIVE = process.env.LIVE ?? "https://hhs-ec-demons.github.io/asic2027";
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
// how much light our picture's first strip holds, which has no see-through dots
const SUM = `const about = (d) => { let sum = 0, lit = 0; for (let i = 0; i < d.length; i += 4) { const v = d[i] + d[i + 1] + d[i + 2]; sum += v; lit += v > 30; } return lit + " lit dots, sum " + sum; }, part = (h) => Math.floor(h * 3 / 7);`;
const THREAD = `${SUM}
let gl = null;
const count = (w, h, load) => {
  gl ??= new OffscreenCanvas(8, 8).getContext("webgl2");
  if (!gl) return "no webgl2";
  const map = gl.createTexture(), frame = gl.createFramebuffer(), dots = new Uint8Array(w * part(h) * 4);
  gl.bindTexture(gl.TEXTURE_2D, map);
  load();
  gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, map, 0);
  gl.readPixels(0, 0, w, part(h), gl.RGBA, gl.UNSIGNED_BYTE, dots);
  return about(dots) + ", fault " + gl.getError();
};
const put = (from) => gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, from);
const ways = {
  bitmap: ({ from }) => from ? count(from.width, from.height, () => put(from)) : "arrives as " + from,
  data: ({ from }) => from ? count(from.width, from.height, () => put(from)) : "arrives as " + from,
  dots: ({ from, w, h }) => count(w, h, () => gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(from))),
  file: async ({ from }) => { const t = performance.now(), bits = await createImageBitmap(await (await fetch(from)).blob(), { premultiplyAlpha: "premultiply" }), ms = Math.round(performance.now() - t); return count(bits.width, bits.height, () => put(bits)) + ", decoded in " + ms + " ms"; },
  // our file as plain dots, so nothing but an array gets to webgl
  "file as plain dots": async ({ from }) => {
    const t = performance.now(), bits = await createImageBitmap(await (await fetch(from)).blob()), { width: w, height: h } = bits, pen = new OffscreenCanvas(w, h).getContext("2d", { willReadFrequently: true });
    pen.drawImage(bits, 0, 0);
    const { data } = pen.getImageData(0, 0, w, h), ms = Math.round(performance.now() - t);
    return count(w, h, () => gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data)) + ", read in " + ms + " ms";
  },
  // what a smallest copy of our picture shows, green only
  small: async ({ from }) => {
    const bits = from.data ? from : await createImageBitmap(await (await fetch(from)).blob()), map = gl.createTexture(), dot = new Uint8Array(4), t = performance.now();
    gl.bindTexture(gl.TEXTURE_2D, map);
    put(bits);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, map, Math.floor(Math.log2(Math.max(bits.width, bits.height))));
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot);
    return dot.join(" ") + ", fault " + gl.getError() + " after " + Math.round(performance.now() - t) + " ms";
  },
  "file through a canvas": async ({ from }) => { const bits = await createImageBitmap(await (await fetch(from)).blob()), pen = new OffscreenCanvas(bits.width, bits.height).getContext("2d", { willReadFrequently: true }); pen.drawImage(bits, 0, 0); return about(pen.getImageData(0, 0, bits.width, part(bits.height)).data); },
  gl: () => { const all = new OffscreenCanvas(8, 8), one = all.getContext("webgl2", { antialias: false }), info = one?.getExtension("WEBGL_debug_renderer_info"); return one ? "webgl2 with " + one.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : one.RENDERER) : "no webgl2"; },
  clock: () => new Promise((go) => { if (!self.requestAnimationFrame) return go("no requestAnimationFrame"); let n = 0; const next = () => (n++, requestAnimationFrame(next)); requestAnimationFrame(next); setTimeout(() => go(n + " pictures in 600 ms"), 600); }),
  screen: ({ from }) => new Promise((go) => { const one = from.getContext("webgl2", { antialias: false }); if (!one) return go("no webgl2 on our page's canvas"); let n = 0; const next = () => { one.clearColor(1, 0.5, 0, 1); one.clear(one.COLOR_BUFFER_BIT); if (++n < 20) requestAnimationFrame(next); else go("drew " + n); }; next(); }),
};
onmessage = async ({ data: { id, way, ...what } }) => {
  let said;
  try { said = await ways[way](what); } catch (e) { said = "FAIL " + e.name + " " + e.message; }
  postMessage({ id, said });
};`;
const PAGE = `<!doctype html><title>bits</title><p>bits</p><script>
${SUM}
const calm = { willReadFrequently: true }, made = (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h });
const probe = async () => {
  const out = [], thread = new Worker("thread.js"), asked = {}; let id = 0;
  thread.onerror = (e) => out.push("FAIL thread " + e.message);
  thread.onmessage = ({ data }) => asked[data.id](data.said);
  const ask = (way, what = {}, move = []) => Promise.race([new Promise((go) => { asked[++id] = go; thread.postMessage({ id, way, ...what }, move); }), new Promise((go) => setTimeout(go, 15000, "no answer in 15 s"))]);
  const go = async (name, f) => { const t = performance.now(); let said; try { said = await f(); } catch (e) { said = "FAIL " + e.name + " " + e.message; } out.push(name + ", " + said + ", " + Math.round(performance.now() - t) + " ms"); };
  out.push(navigator.userAgent);
  const night = new Image(); night.src = "night.webp"; await night.decode();
  const w = night.naturalWidth, h = night.naturalHeight, seen = (bits) => { const pen = made(w, h).getContext("2d", calm); pen.drawImage(bits, 0, 0); return about(pen.getImageData(0, 0, w, part(h)).data); };
  out.push("our picture has " + w + " by " + h + " dots");
  await go("page, picture into memory", () => seen(night));
  await go("page, picture into memory, 128 rows at a time", () => { const pen = made(w, 128).getContext("2d", calm); let lit = 0, sum = 0; for (let y = 0; y < part(h); y += 128) { pen.clearRect(0, 0, w, 128); pen.drawImage(night, 0, -y); const [a, b] = about(pen.getImageData(0, 0, w, Math.min(128, part(h) - y)).data).match(/\\d+/g).map(Number); lit += a; sum += b; } return lit + " lit dots, sum " + sum; });
  await go("page, bitmap of our picture", async () => seen(await createImageBitmap(night, { premultiplyAlpha: "premultiply" })));
  await go("page, bitmap of its file", async () => seen(await createImageBitmap(await (await fetch("night.webp")).blob())));
  await go("thread, graphics", () => ask("gl"));
  await go("thread, clock", () => ask("clock"));
  await go("thread, bitmap of our picture", async () => { const from = await createImageBitmap(night, { premultiplyAlpha: "premultiply" }); return ask("bitmap", { from }, [from]); });
  await go("thread, bitmap of our picture, copied", async () => { const from = await createImageBitmap(night, { premultiplyAlpha: "premultiply" }); return ask("bitmap", { from }); });
  await go("thread, bitmap of a canvas in memory", async () => { const c = made(w, h); c.getContext("2d", calm).drawImage(night, 0, 0); const from = await createImageBitmap(c); return ask("bitmap", { from }, [from]); });
  await go("thread, image data", () => { const pen = made(w, h).getContext("2d", calm); pen.drawImage(night, 0, 0); const from = pen.getImageData(0, 0, w, h); return ask("data", { from }, [from.data.buffer]); });
  await go("thread, bare dots", () => { const pen = made(w, h).getContext("2d", calm); pen.drawImage(night, 0, 0); const { buffer } = pen.getImageData(0, 0, w, h).data; return ask("dots", { from: buffer, w, h }, [buffer]); });
  await go("thread, reads our file on its own", () => ask("file", { from: new URL("night.webp", location.href).href }));
  await go("thread, reads our file as plain dots", () => ask("file as plain dots", { from: new URL("night.webp", location.href).href }));
  await go("thread, smallest copy of our file", () => ask("small", { from: new URL("night.webp", location.href).href }));
  await go("thread, smallest copy of our word", () => {
    const pen = made(700, 220).getContext("2d", calm);
    Object.assign(pen, { font: "600 120px sans-serif", fillStyle: "#fff" });
    pen.fillText("Loading", 40, 150);
    return ask("small", { from: pen.getImageData(0, 0, 700, 220) });
  });
  await go("thread, reads our file through a canvas", () => ask("file through a canvas", { from: new URL("night.webp", location.href).href }));
  await go("thread, draws on our page", async () => {
    const c = made(64, 64); document.body.append(c);
    const from = c.transferControlToOffscreen(), said = ask("screen", { from }, [from]);
    await said; await new Promise((go) => setTimeout(go, 200));
    const pen = made(64, 64).getContext("2d", calm); pen.drawImage(c, 0, 0);
    return (await said) + ", our page sees " + pen.getImageData(30, 30, 1, 1).data.join(" ");
  });
  return out;
};
</script>`;
const kept = fetch(`${LIVE}/night-wide.webp`).then(async (r) => Buffer.from(await r.arrayBuffer()));
createServer(async (q, r) => {
  const { pathname } = new URL(q.url, HOME);
  const [type, body] = pathname === "/thread.js" ? ["text/javascript", THREAD] : pathname === "/night.webp" ? ["image/webp", await kept] : ["text/html", PAGE];
  r.writeHead(200, { "content-type": type, "cache-control": "max-age=600" }).end(body);
}).listen(8127, "127.0.0.1");
if (process.env.SERVE) await new Promise(() => {});
const call = async (method, path, body) => {
  const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method, body: body && JSON.stringify(body), headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(300000) });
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
await call("POST", `${base}/timeouts`, { script: 200000 });
await call("POST", `${base}/url`, { url: HOME });
const found = await call("POST", `${base}/execute/async`, { script: `const done = arguments[arguments.length - 1]; probe().then(done, (e) => done("FAIL " + e.message))`, args: [] });
console.log([].concat(found).join("\n"));
await call("DELETE", base).catch(() => {});
driver.kill();
process.exit(0);
