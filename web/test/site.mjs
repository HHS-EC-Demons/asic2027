// serves a built site to chromium and collects what goes wrong
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join } from "node:path";
import { gzipSync } from "node:zlib";
import { chromium } from "playwright";

export const SITE = join(import.meta.dirname, "../../site");
const SOURCE = join(import.meta.dirname, ".."), SHOTS = join(import.meta.dirname, "../../shots");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".json": "application/json", ".woff2": "font/woff2", ".webp": "image/webp", ".jpg": "image/jpeg" };
mkdirSync(SHOTS, { recursive: true });

export const loads = { bytes: 0, files: 0 }; // what visits download
const server = createServer((req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/\/$/, "/index.html"), own = path.startsWith("/source/"); // a test may load one of our own files alone
  try {
    const plain = readFileSync(own ? join(SOURCE, path.slice(8)) : join(SITE, path)), zip = /html|js|css|wasm|json|\.s$/.test(extname(path));
    const body = zip ? gzipSync(plain) : plain; // like our host
    loads.bytes += body.length;
    loads.files++;
    res.writeHead(200, { "content-type": TYPES[extname(path)] ?? "text/plain", "cache-control": "max-age=600", ...zip && { "content-encoding": "gzip" } }).end(body);
  } catch {
    res.writeHead(404).end();
  }
}).listen(0);
await new Promise((done) => server.once("listening", done));
export const home = `http://localhost:${server.address().port}/`;

const faults = [];
export const fault = (text) => {
  faults.push(text);
  console.log(`FAIL ${text}`);
};

export const launch = (...args) => chromium.launch({ args });

// no test computer has a graphics card, so our page gets told there is one, unless `card` is false
export async function open(browser, width, height, { quiet = /^$/, card = true, ...options } = {}) {
  const page = await browser.newPage({ viewport: { width, height }, ...options });
  if (card) await page.addInitScript(() => {
    const get = HTMLCanvasElement.prototype.getContext, { getExtension } = WebGL2RenderingContext.prototype;
    HTMLCanvasElement.prototype.getContext = function (kind, how) { return get.call(this, kind, how && { ...how, failIfMajorPerformanceCaveat: false }); };
    WebGL2RenderingContext.prototype.getExtension = function (name) { return name === "WEBGL_debug_renderer_info" ? null : getExtension.call(this, name); };
  });
  // without a GPU a first picture may take longer than our page gives it, and so may our grains, loading.js has all of these numbers
  await page.addInitScript(() => {
    const wait = window.setTimeout;
    window.setTimeout = (go, ms, ...more) => wait(go, { 600: 60000, 1100: 110000, 1500: 150000, 15000: 150000 }[ms] ?? ms, ...more);
  });
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && !quiet.test(m.text()) && fault(`console ${m.text()}`));
  page.on("pageerror", (e) => fault(`page ${e.message}`));
  // a page which opens early ends its thread of grains, and so this thread may drop its picture halfway
  page.on("requestfailed", (r) => (r.failure().errorText === "net::ERR_ABORTED" && r.resourceType() === "fetch" && /\/night-/.test(r.url())) || fault(`request ${r.url()} ${r.failure().errorText}`));
  return page;
}

// opens a page with one file held back, until that file comes our loading board says so, it moves and gets grains, but only for visitors who want motion,
// and no wheel, click or key may change anything
export async function start(page, name, url, file) {
  const shut = () => page.evaluate(() => document.documentElement.classList.contains("loading"));
  const state = () => page.evaluate(() => [scrollY, document.activeElement.tagName, location.href, ...Array.from(document.querySelectorAll("input"), (el) => el.value)].join());
  let go;
  const held = new Promise((done) => (go = done));
  await page.route((at) => at.pathname.endsWith(file), (route) => held.then(() => route.continue()));
  // our thread tells when its grains are on our page, so one which gets no picture shows none
  await page.addInitScript(() => {
    const Old = Worker;
    window.Worker = class extends Old {
      constructor(...how) {
        super(...how);
        this.addEventListener("message", ({ data }) => (window.seen ||= data === "seen"));
      }
    };
  });
  await page.goto(url, { waitUntil: "domcontentloaded" });
  const first = await state();
  await page.mouse.move(200, 300);
  await page.mouse.wheel(0, 900);
  await page.mouse.click(200, 300);
  for (const key of ["PageDown", "x", "Tab", "Enter"]) await page.keyboard.press(key);
  const then = await state();
  if (!(await shut())) fault(`${name} opened without ${file}`);
  if (!(await page.evaluate(() => document.querySelector("#load b").offsetWidth && document.getAnimations().some((a) => a.playState === "running")))) fault(`${name} shows no light while loading`);
  const word = await page.innerText("#load");
  if (word !== "Loading") fault(`${name} says "${word}" while loading`);
  const calm = await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), grains = await page.waitForFunction((calm) => document.querySelector("#load canvas") && (calm || window.seen), calm, { timeout: calm ? 500 : 60000 }).catch(() => null);
  if (calm === Boolean(grains)) fault(`${name} ${calm ? "moves grains for a calm visitor" : "has no grains"} while loading`);
  if (then !== first) fault(`${name} went from ${first} to ${then} while loading`);
  go();
  await page.waitForFunction(() => !document.documentElement.classList.contains("loading"), null, { timeout: 180000 }).catch(() => fault(`${name} never opened`));
  const full = await page.getAttribute("#load", "aria-valuenow");
  if (full !== "100") fault(`${name} opened at ${full} percent`);
  if (await page.evaluate(() => performance.getEntriesByType("resource").some((r) => /\/(chip-)?(wide|tall)\.webp/.test(r.name)))) fault(`${name} loaded a still`);
}

// puts our 3D to its first moment, all lamps are on and no light spreads yet
export function dusk() {
  const { stage, bench } = document.getElementById("scene");
  if (stage) {
    Object.assign(stage, { waits: false, scroll: 0, story: null, reel: null, heard: false, t: 0 });
    stage.sender.show({ strokes: [], n: 0 });
  }
  Object.assign(stage ?? bench, { shut: true, spread: 0 });
}

// nothing may stick out sideways and no text may be smaller than 12 px
export async function measure(page, name) {
  const found = await page.evaluate(() => {
    const wide = document.documentElement.scrollWidth - innerWidth;
    const small = [...document.querySelectorAll("body *")].filter((el) => el.checkVisibility() && el.textContent.trim() &&
      parseFloat(getComputedStyle(el).fontSize) < 12).map((el) => el.tagName);
    return { wide, small };
  });
  if (found.wide > 0) fault(`${name} is ${found.wide} px too wide`);
  if (found.small.length) fault(`${name} has small text in ${found.small}`);
}

export const shoot = (page, name, fullPage = true) => page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage, timeout: 60000 })
  .catch(() => fault(`${name} gave no picture`));

export function end(good) {
  server.close();
  console.log(faults.length ? `${faults.length} faults` : good);
  process.exit(faults.length ? 1 : 0);
}
