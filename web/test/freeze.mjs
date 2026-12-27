// repeats lab steps until chromium gives no answer, then tells what each process does
import { execSync } from "node:child_process";
import { home, launch, open } from "./site.mjs";

const [name, full, ...flags] = process.argv.slice(2);
const sleep = (ms) => new Promise((go) => setTimeout(go, ms));
const within = (promise, ms) => Promise.race([promise.then(() => "ok", (e) => e.message.split("\n")[0]), sleep(ms).then(() => "stuck")]);
const end = Date.now() + 100000;
let shots = 0, stuck = 0;

async function look(cdp, page) {
  const paused = new Promise((go) => cdp.once("Debugger.paused", go));
  cdp.send("Debugger.pause").catch(() => {});
  const at = await Promise.race([paused, sleep(8000)]);
  if (!at) console.log("  no script stopped, so this page is stuck outside of our code");
  else {
    for (const f of at.callFrames.slice(0, 6)) console.log(`  in ${f.functionName || "?"} ${f.url.split("/").pop()}:${f.location.lineNumber + 1}`);
    const said = await Promise.race([sleep(4000), cdp.send("Debugger.evaluateOnCallFrame", { callFrameId: at.callFrames[0].callFrameId,
      expression: "JSON.stringify(Object.fromEntries(Object.entries(this ?? {}).filter(([k, v]) => typeof v !== 'object' && typeof v !== 'function')))" }).catch((e) => e.message)]);
    console.log("  ", JSON.stringify(said?.result?.value ?? said));
  }
  console.log(execSync("ps -eo pid,ppid,pcpu,etimes,stat,wchan:24,args --sort=-pcpu | cut -c1-230 | head -12").toString());
}

while (Date.now() < end) {
  const browser = await launch(...flags);
  const page = await open(browser, 1440, 900);
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Debugger.enable");
  const done = () => page.waitForFunction(() => document.querySelector("#count").textContent.includes("bytes read"), null, { timeout: 30000 });
  const step = async (what, go, ms = 12000) => {
    const said = await within(go(), ms);
    if (said === "ok") return true;
    stuck++;
    console.log(`${name}, picture ${shots}, ${what} ${said}`);
    await look(cdp, page);
    return false;
  };
  const shoot = (what) => (shots++, full === "none" ? Promise.resolve(true) : step(`picture ${what}`, () => page.screenshot({ fullPage: full === "full", timeout: 60000 })));
  const run = async (kind) => await step(`choice ${kind}`, () => page.selectOption("[name=kind]", kind, { timeout: 60000 }))
    && await step(`run ${kind}`, () => page.click("#run", { timeout: 60000 })) && await step(`race ${kind}`, done, 32000) && await shoot(kind);
  let good = await step("first visit", () => page.goto(`${home}lab.html`)) && await step("first race", done, 32000) && await shoot("first");
  for (const kind of ["uart", "i2c", "spi", "uart", "i2c", "spi"]) good &&= await run(kind);
  if (good) {
    await page.focus("#waves");
    for (const key of ["PageUp", "PageUp"]) good &&= await step(key, () => page.keyboard.press(key));
    good &&= await shoot("round");
  }
  await within(browser.close(), 5000);
}
console.log(`${name} took ${shots} pictures and stopped ${stuck} times`);
process.exit(0);
