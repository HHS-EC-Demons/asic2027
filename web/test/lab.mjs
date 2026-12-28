// races one device of each kind in our lab page, runs every program and saves pictures
import { end, fault, home, launch, measure, open, shoot, start } from "./site.mjs";

const lab = `${home}lab.html`;
const browser = await launch();

const DEVICES = [
  ["uart", { wire: "2", baud: "115200" }, "Our chip found UART on wire 2, 115200 baud, normal levels"],
  ["i2c", { scl: "3", sda: "1" }, "Our chip found I2C, scl on wire 3, sda on wire 1"],
  ["spi", { cs: "1", sck: "3", mosi: "0", miso: "2", mode: "0" }, "Our chip found SPI, select on wire 1, clock on wire 3, data on wire 0, read as clock rises"],
];

for (const [size, width, height] of [["wide", 1440, 900], ["phone", 390, 844]]) {
  const page = await open(browser, width, height, size === "wide" ? {} : { reducedMotion: "reduce" });
  await start(page, `lab at ${size}`, lab, "core.wasm");
  const done = () => page.waitForFunction(() => document.querySelector("#count").textContent.includes("bytes read"), null, { timeout: 90000 });
  await done(); // a first race starts by itself
  await shoot(page, `first-${size}`);
  for (const [kind, wires, want] of DEVICES) {
    await page.selectOption("[name=kind]", kind);
    for (const [name, value] of Object.entries(wires)) await page.selectOption(`[name=${name}]`, value);
    await page.click("#run");
    await done().catch(() => fault(`${kind} at ${size} gave no bytes`));
    const verdict = await page.textContent("#verdict"), count = await page.textContent("#count");
    if (verdict !== want) fault(`${kind} verdict ${verdict}`);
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
  if (dull !== DEVICES[0][2]) fault(`dull verdict ${dull}`);
  if (!/baud fits too, and our chip keeps a slower one/.test(why)) fault(`dull text said ${why}`);
  console.log(`${size} dull, ${dull}. ${why}`);
  await shoot(page, `dull-${size}`);
  await page.click("#why summary");
  await page.click("#log .won"); // back to where its race ended, before a rate was chosen
  await page.waitForFunction(() => document.querySelector("#verdict").textContent.startsWith("One guess left"), null, { timeout: 3000 })
    .catch(async () => fault(`won line led to ${await page.textContent("#verdict")}`));

  // walk rounds and removals, then play
  await page.focus("#waves");
  for (const key of ["PageUp", "PageUp"]) await page.keyboard.press(key);
  await shoot(page, `round-${size}`);
  for (const key of ["ArrowLeft", "PageDown", "+", "-", "Home"]) await page.keyboard.press(key);
  await page.click("#play");
  await page.waitForTimeout(1200);
  await page.click("#play");
  if (await page.textContent("#time") === "0.000 ms") fault(`play stood still at ${size}`);

  // a line of a list works from a keyboard, and a run stops when told
  await page.focus("#log button");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#log [aria-current]", { timeout: 3000 }).catch(() => fault(`no guess picked at ${size}`));
  const detail = await page.textContent("#detail");
  if (!detail.includes(" ended because ")) fault(`picked guess said ${detail}`);
  await page.click("#run");
  await page.click("#run");
  if (await page.textContent("#verdict") !== "This run stopped.") fault(`run went on at ${size}`);

  // a very narrow window has no room for a time axis, and has to answer all the same
  await page.setViewportSize({ width: 200, height });
  await page.waitForFunction(() => document.querySelector("#waves").clientWidth < 170, null, { timeout: 10000 })
    .catch(() => fault(`a narrow window froze our page at ${size}`));
  await page.setViewportSize({ width, height });

  await page.click("[data-view=programs]");
  await page.waitForFunction(() => document.querySelector("[name=source]").value.length > 0);
  for (const name of await page.$$eval("[name=program] option", (all) => all.map((o) => o.value))) {
    await page.selectOption("[name=program]", name);
    await page.waitForResponse(/programs/).catch(() => {});
    await page.click("#go");
    await page.waitForFunction(() => /threads? (is|are) alive/.test(document.querySelector("#note").textContent), null, { timeout: 60000 })
      .catch(async () => fault(`${name} said ${await page.textContent("#note")}`));
  }
  await page.selectOption("[name=program]", "i2c_ctrl.s");
  await page.waitForTimeout(500);
  await page.click("#go");
  await page.waitForTimeout(1500);
  console.log(await page.textContent("#note"), await page.textContent("#queues"));
  await measure(page, `programs ${size}`);
  await shoot(page, `programs-${size}`);
  await page.fill("[name=source]", "mov x, 1\nmov t, 2\n");
  await page.click("#go");
  console.log(await page.textContent("#note"));
  await page.close();
}

// a link opens its own device
const page = await open(browser, 1440, 900);
await page.goto(`${lab}#kind=i2c&scl=2&sda=3&khz=100&message=0x48 0x69`);
await page.waitForFunction(() => document.querySelector("#count").textContent.includes("bytes read"), null, { timeout: 90000 })
  .catch(() => fault("link gave no bytes"));
const linked = await page.textContent("#verdict");
if (linked !== "Our chip found I2C, scl on wire 2, sda on wire 3") fault(`link led to ${linked}`);
const bytes = await page.textContent("#bytes");
if (!/H48.*i69/.test(bytes)) fault(`hex message showed ${bytes}`);
await page.fill("[name=message]", "");
await page.click("#run");
const hint = await page.$eval("[name=message]", (el) => el.validationMessage);
if (!hint.startsWith("There is nothing to send")) fault(`empty message said ${hint}`);
// a link with a message too long opens at once, so a visitor can cut it
await page.goto(`${home}programs/identify.s`);
await page.goto(`${lab}#kind=spi&message=${"a".repeat(400)}`);
await page.waitForFunction(() => !document.documentElement.classList.contains("loading"), null, { timeout: 8000 }).catch(() => fault("a long message locks our lab"));
const cut = await page.$eval("[name=message]", (el) => el.validationMessage);
if (!cut.startsWith("This message holds 400 bytes")) fault(`long message said ${cut}`);

await browser.close();
end("lab works at both sizes");
