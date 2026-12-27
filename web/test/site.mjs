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

export async function open(browser, width, height, { quiet = /^$/, ...options } = {}) {
  const page = await browser.newPage({ viewport: { width, height }, ...options });
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && !quiet.test(m.text()) && fault(`console ${m.text()}`));
  page.on("pageerror", (e) => fault(`page ${e.message}`));
  page.on("requestfailed", (r) => fault(`request ${r.url()}`));
  return page;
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
