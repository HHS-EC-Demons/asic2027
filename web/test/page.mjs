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

mkdirSync(join(SHOTS, "small"), { recursive: true });
const shoot = async (page, name) => {
  await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true });
  await page.screenshot({ path: join(SHOTS, "small", `${name}.jpg`), type: "jpeg", quality: 45, fullPage: true });
};

const DEVICES = [
  ["uart", { wire: "2", baud: "115200" }, "UART on wire 2, 115200 baud, normal levels"],
  ["i2c", { scl: "3", sda: "1" }, "I2C, scl on wire 3, sda on wire 1"],
  ["spi", { cs: "1", sck: "3", mosi: "0", miso: "2", mode: "0" }, "SPI, select on wire 1, clock on wire 3, data on wire 0, read as clock rises"],
];

for (const [size, width, height] of [["wide", 1440, 900], ["phone", 390, 844]]) {
  const looks = size === "wide" ? { colorScheme: "light" } : { colorScheme: "dark", reducedMotion: "reduce" };
  const page = await open(width, height, looks);
  await page.goto(home);
  const done = () => page.waitForFunction(() => document.querySelector("#count").textContent.includes("bytes read"), null, { timeout: 90000 });
  await done(); // a first race starts by itself
  await shoot(page, `first-${size}`);
  if (size === "wide") console.log(`first visit loads ${sent} bytes`);
  for (const [kind, wires, want] of DEVICES) {
    await page.selectOption("[name=kind]", kind);
    for (const [name, value] of Object.entries(wires)) await page.selectOption(`[name=${name}]`, value);
    await page.click("#run");
    await done().catch(() => fault(`${kind} at ${size} gave no bytes`));
    const verdict = await page.textContent("#verdict"), count = await page.textContent("#count");
    if (verdict !== `Chip says ${want}`) fault(`${kind} verdict ${verdict}`);
    if (!count.includes("each as sent")) fault(`${kind} bytes ${count}`);
    console.log(`${size} ${kind}, ${verdict}. ${count}`);
    await measure(page, `${kind} ${size}`);
    await shoot(page, `${kind}-${size}`);
  }
  // a dull message races to a faster rate, and page tells why chip kept a slower one
  await page.selectOption("[name=kind]", "uart");
  await page.fill("[name=message]", "hihihihihihihi");
  await page.click("#run");
  await done().catch(() => fault(`dull text at ${size} gave no bytes`));
  const dull = await page.textContent("#verdict"), why = await page.textContent("#count");
  if (dull !== `Chip says ${DEVICES[0][2]}`) fault(`dull verdict ${dull}`);
  if (!/baud won its race, but 115200 is slowest/.test(why)) fault(`dull text said ${why}`);
  console.log(`${size} dull, ${dull}. ${why}`);
  await shoot(page, `dull-${size}`);
  await page.click("#log .won"); // back to where its race ended, before a rate was chosen
  await page.waitForFunction(() => document.querySelector("#verdict").textContent.startsWith("One guess left"), null, { timeout: 3000 })
    .catch(async () => fault(`won line led to ${await page.textContent("#verdict")}`));

  // walk rounds and removals, then play
  await page.click("#roundLast");
  await page.click("#roundLast");
  await page.click("#last");
  console.log(await page.textContent("#detail"));
  await shoot(page, `round-${size}`);
  await page.focus("#waves");
  for (const key of ["ArrowLeft", "PageDown", "+", "-", "Home"]) await page.keyboard.press(key);
  await page.click("#play");
  await page.waitForTimeout(1200);
  await page.click("#play");
  if (await page.textContent("#time") === "0.000 ms") fault(`play stood still at ${size}`);

  // a line of a list works from a keyboard, and a run stops when told
  await page.focus("#log button");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#log [aria-current]", { timeout: 3000 }).catch(() => fault(`no guess picked at ${size}`));
  await page.click("#run");
  await page.click("#run");
  if (await page.textContent("#verdict") !== "This run stopped.") fault(`run went on at ${size}`);

  await page.click("[data-view=programs]");
  await page.waitForFunction(() => document.querySelector("[name=source]").value.length > 0);
  for (const name of await page.$$eval("[name=program] option", (all) => all.map((o) => o.value))) {
    await page.selectOption("[name=program]", name);
    await page.waitForResponse(/programs/).catch(() => {});
    await page.click("#editor .main");
    await page.waitForFunction(() => /threads? (is|are) alive/.test(document.querySelector("#note").textContent), null, { timeout: 60000 })
      .catch(async () => fault(`${name} said ${await page.textContent("#note")}`));
  }
  await page.selectOption("[name=program]", "i2c_ctrl.s");
  await page.waitForTimeout(500);
  await page.click("#editor .main");
  await page.waitForTimeout(1500);
  console.log(await page.textContent("#note"), await page.textContent("#queues"));
  await measure(page, `programs ${size}`);
  await shoot(page, `programs-${size}`);
  await page.fill("[name=source]", "mov x, 1\nmov t, 2\n");
  await page.click("#editor .main");
  console.log(await page.textContent("#note"));
  await page.close();
}

// a link opens its own device
const page = await open(1440, 900);
await page.goto(`${home}#kind=i2c&scl=2&sda=3&khz=100&message=48 69&form=hex`);
await page.waitForFunction(() => document.querySelector("#count").textContent.includes("bytes read"), null, { timeout: 90000 })
  .catch(() => fault("link gave no bytes"));
const linked = await page.textContent("#verdict");
if (linked !== "Chip says I2C, scl on wire 2, sda on wire 3") fault(`link led to ${linked}`);
await page.fill("[name=message]", "zz");
await page.click("#run");
const hint = await page.$eval("[name=message]", (el) => el.validationMessage);
if (!hint.startsWith("Hex bytes look like")) fault(`bad hex said ${hint}`);

await browser.close();
server.close();
console.log(faults.length ? `${faults.length} faults` : "page works at both sizes");
process.exit(faults.length ? 1 : 0);
