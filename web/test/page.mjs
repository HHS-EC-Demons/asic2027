// opens a built site in chromium, races one device of each kind and saves pictures
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join } from "node:path";
import { chromium } from "playwright";

const SITE = join(import.meta.dirname, "../../site");
const SHOTS = join(import.meta.dirname, "../../shots");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".json": "application/json" };
mkdirSync(SHOTS, { recursive: true });

let sent = 0; // bytes a first visit downloads
const server = createServer((req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/\/$/, "/index.html");
  try {
    const body = readFileSync(join(SITE, path));
    sent += body.length;
    res.writeHead(200, { "content-type": TYPES[extname(path)] ?? "text/plain" }).end(body);
  } catch {
    res.writeHead(404).end();
  }
}).listen(0);
await new Promise((done) => server.once("listening", done));
const home = `http://localhost:${server.address().port}/`;

const browser = await chromium.launch();
const faults = [];
const fault = (text) => {
  faults.push(text);
  console.log(`FAIL ${text}`);
};

async function open(width, height, options = {}) {
  const page = await browser.newPage({ viewport: { width, height }, ...options });
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && fault(`console ${m.text()}`));
  page.on("pageerror", (e) => fault(`page ${e.message}`));
  page.on("requestfailed", (r) => fault(`request ${r.url()}`));
  return page;
}

// nothing may stick out sideways and no text may be smaller than 12 px
async function measure(page, name) {
  const found = await page.evaluate(() => {
    const wide = document.documentElement.scrollWidth - innerWidth;
    const small = [...document.querySelectorAll("body *")].filter((el) => el.checkVisibility() && el.textContent.trim() &&
      parseFloat(getComputedStyle(el).fontSize) < 12).map((el) => el.tagName);
    return { wide, small };
  });
  if (found.wide > 0) fault(`${name} is ${found.wide} px too wide`);
  if (found.small.length) fault(`${name} has small text in ${found.small}`);
}
