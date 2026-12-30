// races one device of each kind in our lab page, runs every program and saves pictures
import { csv, recorded, sr, uart, vcd } from "./files.mjs";
import { end, fault, home, launch, loads, measure, open, shoot, start } from "./site.mjs";

const lab = `${home}lab.html`;
const browser = await launch();

const DEVICES = [
  ["uart", { wire: "2", baud: "115200" }, "Our chip found UART on wire 2, 115200 baud, normal levels"],
  ["i2c", { scl: "3", sda: "1" }, "Our chip found I2C, clock on wire 3, data on wire 1"],
  ["spi", { cs: "1", sck: "3", mosi: "0", miso: "2", mode: "0" }, "Our chip found SPI, select on wire 1, clock on wire 3, data on wire 0, read as clock rises"],
  ["usb", { dm: "3", dp: "2" }, "Our chip found USB, D\u2212 on wire 3, D+ on wire 2"],
  ["ps2", { "ps2-clk": "2", "ps2-dat": "0" }, "Our chip found PS/2, clock on wire 2, data on wire 0"],
  ["can", { rx: "1", rate: "500000" }, "Our chip found CAN on wire 1, 500 kbit/s"],
  ["ethernet", { rd: "3" }, "Our chip found Ethernet on wire 3"],
  ["jtag", { tck: "2", tms: "0", tdi: "3", tdo: "1" }, "Our chip found JTAG, clock on wire 2, mode on wire 0, answers on wire 1"],
  ["swd", { "swd-clk": "1", "swd-dio": "3" }, "Our chip found SWD, clock on wire 1, data on wire 3"],
  // recordings of real devices, each with what our page says about it
  ["mouse", { dm: "3", dp: "2" }, "Our chip found USB, D\u2212 on wire 3, D+ on wire 2", "This mouse moved 16 steps left and 4 steps down."],
  ["controller", { scl: "3", sda: "1" }, "Our chip found I2C, clock on wire 3, data on wire 1", "Somebody holds button C of this game controller."],
  ["monitor", { scl: "0", sda: "2" }, "Our chip found I2C, clock on wire 0, data on wire 2", "This is a Samsung SyncMaster monitor from 2006."],
  ["clock", { scl: "2", sda: "0" }, "Our chip found I2C, clock on wire 2, data on wire 0", "This clock says 14:05:53 on September 7, 2020, at 25 degrees Celsius."],
  ["display", { cs: "3", sck: "2", mosi: "1", miso: "0" }, "Our chip found SPI, select on wire 3, clock on wire 2, data on wire 1, read as clock rises", "This display shows 10 23 14."],
  ["radio", { cs: "0", sck: "1", mosi: "2", miso: "3" }, "Our chip found SPI, select on wire 0, clock on wire 1, data on wire 3, read as clock rises", 'This radio received "message #0".'],
  ["bluetooth", { wire: "3" }, "Our chip found UART on wire 3, 115200 baud, normal levels", 'This Bluetooth module sends "helloworld".'],
  ["canboard", { rx: "0" }, "Our chip found CAN on wire 0, 125 kbit/s", "This board sent 2 messages."],
  ["debugger", { "swd-clk": "0", "swd-dio": "2" }, "Our chip found SWD, clock on wire 0, data on wire 2", "This debugger found an ARM Cortex-M0 chip."],
];

for (const [size, width, height] of [["wide", 1440, 900], ["phone", 390, 844]]) {
  const page = await open(browser, width, height, size === "wide" ? {} : { reducedMotion: "reduce" });
  await start(page, `lab at ${size}`, lab, "core.wasm");
  const done = () => page.waitForFunction(() => /\d (byte|number)s? read/.test(document.querySelector("#count").textContent), null, { timeout: 90000 });
  await done(); // a first race starts by itself
  await shoot(page, `first-${size}`);
  for (const [kind, wires, want, says = ""] of DEVICES) {
    await page.selectOption("[name=kind]", kind);
    for (const [name, value] of Object.entries(wires)) await page.selectOption(`[name=${name}]`, value);
    await page.click("#run");
    await done().catch(() => fault(`${kind} at ${size} gave no bytes`));
    const verdict = await page.textContent("#verdict"), count = await page.textContent("#count");
    if (verdict !== want) fault(`${kind} verdict ${verdict}`);
    if (!/, (each )?as sent\./.test(count) || /\.[A-Z]/.test(count) || !count.startsWith(says)) fault(`${kind} bytes ${count}`);
    console.log(`${size} ${kind}, ${verdict}. ${count}`);
    await measure(page, `${kind} ${size}`);
    await shoot(page, `${kind}-${size}`);
  }
  // a line of our list leads back to where one guess was left
  const last = await page.textContent("#time");
  await page.click("#why summary");
  await page.click("#log .won");
  await page.waitForFunction((last) => document.querySelector("#time").textContent !== last, last, { timeout: 3000 }).catch(() => fault(`won line led nowhere at ${size}`));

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

  // two of our chips talk, and a visitor picks a talk, changes a program, makes a mistake and stops a run
  await page.click("[data-view=programs]");
  const talked = async (name, want, pair = name) => {
    await page.waitForFunction((pair) => new URLSearchParams(location.hash.slice(1)).get("pair") === pair && document.querySelector("#go").textContent === "Run", pair, { timeout: 90000 })
      .catch(() => fault(`${name} never ended at ${size}`));
    const said = await page.evaluate(() => ["note", "more", "heard"].map((id) => document.getElementById(id).innerText.trim()).join(" | "));
    if (!want.test(said)) fault(`${name} at ${size} said ${said}`);
  };
  await talked("I2C memory", /each word arrived.*Chip A heard 0 0 0 0 1 0 0 0 "hi"\s+Chip B stored "hi"$/);
  await measure(page, `programs ${size}`);
  await shoot(page, `programs-${size}`);
  for (const [name, heard] of [["UART", /Chip B heard "hello"$/], ["CAN bus", /arrived/], ["USB keyboard", /arrived/], ["JTAG chain", /arrived/],
    ["Eight protocols at once", /arrived.*Chip A i2c_regs stored 30 12\s.*Chip B uart_rx heard "hello chip B"\s/s], ["DSI lamp", /arrived/]]) {
    await page.selectOption("[name=pair]", name);
    await talked(name, heard);
  }
  if (await page.inputValue("[name=b-program]") !== "dsi_gear") fault(`DSI lamp left ${await page.inputValue("[name=b-program]")} on chip B`);
  await page.selectOption("[name=a-program]", "uart_tx"); // a program of chip A brings its partner
  await talked("uart_tx", /Chip B heard "hello"$/, "UART");
  await page.fill("[name=a-input]", '"our own words"');
  await page.click("#go");
  await talked("other words", /^Both programs ran .* Chip A has \d words left, so pick more time\. \| Chip B heard "our o[wn ]*"$/, "UART");
  await page.selectOption("[name=span]", "5");
  await page.fill("[name=wires]", ""); // pins of one name join, and uo0 goes to ui0
  await page.click("#go"); // stops a run which this new time began
  await page.click("#go");
  await talked("no wires", /^Both programs ran \| 10 and 10 instructions ran for 5 ms\. \| Chip B heard "our own words"$/, "UART");
  await page.click("[data-chip=b]");
  const source = await page.inputValue("[name=b-source]");
  await page.fill("[name=b-source]", source.replace("push 1, io", "pusch 1, io"));
  await page.click("#go");
  await talked("a mistake", /^Fix line 12 of chip B, then press Run \| uart_rx\.s line 12, unknown instruction pusch\. \| $/, "UART");
  await page.fill("[name=wires]", "tx uo0 ui9");
  await page.fill("[name=b-source]", source);
  await page.click("#go");
  await talked("a wrong pin", /^Change Wires, then press Run \| Wires cannot take ui9\./, "UART");
  await page.selectOption("[name=pair]", "I2C memory");
  await talked("I2C memory", /each word arrived/);
  await page.selectOption("[name=b-program]", "+memory"); // a simulated device in place of chip B
  await talked("a device", /^Your program ran .* Our chip heard 0 0 0 0 0 0 0 0 0xAD 0x5A$/s, null);
  await page.selectOption("[name=span]", "20");
  await page.click("#go");
  await talked("a stopped run", /^This run stopped \| Press Run to start again\. \| $/, null);
  await page.close();
}

// ---- a visitor's own file, chosen or dropped ----
{
  const record = async (name, order) => recorded(await (await fetch(`${home}recordings/${name}.json`)).json(), order);
  const FILES = [
    ["clock.sr", sr(await record("clock", ["scl", "sda"]), ["SCL", "SDA"], 12e6), "Our chip found I2C, clock on wire 0, data on wire 1", "58 bytes read. Your file calls wire 0 SCL and wire 1 SDA."],
    ["display.vcd", vcd(await record("display", ["cs", "sck", "mosi"]), ["CS", "CLK", "DIN"]), "Our chip found SPI, select on wire 0, clock on wire 1, data on wire 2, read as clock rises", "14 bytes read. Your file calls wire 0 CS, wire 1 CLK and wire 2 DIN."],
    ["a long name of a recording from our weather station, December 2026.csv", csv(uart(1200, "Temperature 21.5 C, humidity 43 %, wind 3 m/s, rain 0 mm\r\n"), ["Channel 0"]),
      "Our chip found UART on wire 0, 1200 baud, normal levels", "bytes read. Your file is slow, so we played it 8 times faster."],
  ];
  for (const [size, width, height] of [["wide", 1440, 900], ["phone", 390, 844]]) {
    const page = await open(browser, width, height), said = (id) => page.textContent(id);
    await start(page, `lab for files at ${size}`, lab, "core.wasm");
    const done = (what) => page.waitForFunction(() => document.querySelector("#run").textContent === "Run" && /\d (byte|number)s? read|did not open/.test(document.querySelector("#race").innerText), null, { timeout: 120000 })
      .catch(() => fault(`${what} at ${size} never ended`));
    await done("a first device");
    for (const [name, data, want, says] of FILES) {
      const buffer = Buffer.from(data);
      if (name.endsWith(".sr")) await page.setInputFiles("#file", { name, mimeType: "application/zip", buffer });
      else {
        const held = await page.evaluateHandle(([name, text]) => {
          const held = new DataTransfer();
          held.items.add(new File([text], name));
          return held;
        }, [name, buffer.toString()]);
        await page.dispatchEvent("#verdict", "dragover", { dataTransfer: held });
        if (!await page.$("form.over")) fault("our page does not show that it takes a file");
        await page.dispatchEvent("#verdict", "drop", { dataTransfer: held });
      }
      await page.waitForFunction((name) => document.querySelector("[name=kind]").selectedOptions[0].textContent === name, name, { timeout: 10000 }).catch(() => fault(`${name} did not open`));
      await done(name);
      const verdict = await said("#verdict"), count = await said("#count");
      if (verdict !== want || !count.includes(says)) fault(`${name} at ${size} gave ${verdict}. ${count}`);
      console.log(`${size} ${name}, ${verdict}. ${count}`);
      await measure(page, `${name} ${size}`);
      await shoot(page, `own-${name.split(".").at(-1)}-${size}`);
    }
    // a wrong file says why, and an older one stays
    await page.setInputFiles("#file", { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("Dear judge,\nhello\n") });
    await done("a wrong file");
    if (await said("#verdict") !== "This file did not open" || !(await said("#count")).startsWith("Our page reads .sr, .vcd and .csv files.")) fault(`a wrong file said ${await said("#verdict")}, ${await said("#count")}`);
    await shoot(page, `own-wrong-${size}`);
    await page.selectOption("[data-channel='0']", "");
    await page.selectOption("[data-channel='2']", "0");
    await page.click("#run");
    await done("another wire");
    if (await said("#verdict") !== FILES[2][2].replace("wire 0", "wire 2")) fault(`another wire gave ${await said("#verdict")}`);
    await page.close();
  }
}

// a link opens its own device
const page = await open(browser, 1440, 900);
await page.goto(`${lab}#kind=i2c&scl=2&sda=3&khz=100&message=0x48 0x69`);
await page.waitForFunction(() => /\d (byte|number)s? read/.test(document.querySelector("#count").textContent), null, { timeout: 90000 })
  .catch(() => fault("link gave no bytes"));
const linked = await page.textContent("#verdict");
if (linked !== "Our chip found I2C, clock on wire 2, data on wire 3") fault(`link led to ${linked}`);
const bytes = await page.textContent("#bytes");
if (!/H48.*i69/.test(bytes)) fault(`hex message showed ${bytes}`);
// so does a link to a recorded one, and a file which comes broken is told and tried again
let tries = 0;
await page.route("**/recordings/*.json*", (route) => (tries++ ? route.continue() : route.fulfill({ body: "" })));
await page.goto(`${home}programs/nine.s`);
await page.goto(`${lab}#kind=clock&scl=1&sda=3`);
await page.waitForFunction(() => document.querySelector("#count").textContent.startsWith("A file did not load"), null, { timeout: 20000 })
  .catch(() => fault("a broken recording was not told"));
await page.click("#run");
await page.waitForFunction(() => /^This clock says/.test(document.querySelector("#count").textContent), null, { timeout: 90000 })
  .catch(() => fault("a broken recording did not come back"));
await page.selectOption("[name=kind]", "i2c");
await page.fill("[name=message]", "");
await page.click("#run");
const hint = await page.$eval("[name=message]", (el) => el.validationMessage);
if (!hint.startsWith("There is nothing to send")) fault(`empty message said ${hint}`);
// and so does a link to a talk of our two chips, while a name nobody knows opens our first one
for (const [name, want] of [["Stepper motor", "Stepper motor"], ["nonsense", "I2C memory"]]) {
  await page.goto(`${home}programs/nine.s`);
  await page.goto(`${lab}#view=programs&pair=${encodeURIComponent(name)}`);
  await page.waitForFunction((want) => document.querySelector("[name=pair]").value === want && /each word arrived/.test(document.querySelector("#more").textContent), want, { timeout: 90000 })
    .catch(() => fault(`a link to ${name} did not play ${want}`));
}
// once our page is open, its thread of grains ends
async function alone(page, what) {
  const grains = () => page.workers().some((thread) => /grain/.test(thread.url()));
  await page.waitForTimeout(500); // a thread only shows here after its script came
  for (let i = 0; i < 100 && grains(); i++) await page.waitForTimeout(100);
  if (grains()) fault(`a thread of grains stays ${what}`);
}

// a keyboard cannot type every letter
await page.goto(`${home}programs/nine.s`);
await page.goto(`${lab}#kind=ps2&message=gr%C3%BC%C3%9Fe`);
await page.waitForFunction(() => document.querySelector("[name=message]").validationMessage.startsWith("Our keyboard has no key"), null, { timeout: 8000 })
  .catch(() => fault("a keyboard typed letters it has no key for"));
await alone(page, "with a wrong letter");
// a link with a message too long opens at once, so a visitor can cut it
await page.goto(`${home}programs/nine.s`);
await page.goto(`${lab}#kind=spi&message=${"a".repeat(400)}`);
await page.waitForFunction(() => !document.documentElement.classList.contains("loading"), null, { timeout: 8000 }).catch(() => fault("a long message locks our lab"));
const cut = await page.$eval("[name=message]", (el) => el.validationMessage);
if (!cut.startsWith("This message holds 400 bytes")) fault(`long message said ${cut}`);
await alone(page, "with a long message");

// whatever a browser lacks for our grains, a still picture stands in while a file is late, and then our lab opens and works
const LACKS = {
  "without a canvas for threads": (page) => page.addInitScript(() => delete HTMLCanvasElement.prototype.transferControlToOffscreen),
  "without 3D in a thread": (page) => page.route("**/grainworker.js*", async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, body: `OffscreenCanvas.prototype.getContext = () => null;${await answer.text()}` });
  }),
  "with a thread which breaks": (page) => page.route("**/grainworker.js*", (route) => route.fulfill({ contentType: "text/javascript", body: "throw new Error()" })),
  "without a loading picture": (page) => page.route("**/night-*", (route) => route.fulfill({ body: "" })),
  "with dots of a canvas hidden": (page) => page.addInitScript(() => (CanvasRenderingContext2D.prototype.getImageData = (x, y, w, h) => new ImageData(new Uint8ClampedArray(w * h * 4).fill(255), w, h))),
  "with an empty picture in a thread": (page) => page.route("**/grainworker.js*", async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, body: `const picture = createImageBitmap; self.createImageBitmap = () => picture(new ImageData(64, 64));${await answer.text()}` });
  }),
};
for (const [what, lack] of Object.entries(LACKS)) {
  const page = await open(browser, 800, 600);
  let go;
  const late = new Promise((done) => (go = done));
  await page.route("**/core.wasm*", (route) => late.then(() => route.continue()));
  await lack(page);
  await page.goto(lab, { waitUntil: "commit" });
  await page.waitForSelector("#load.whole", { timeout: 60000 }).catch(() => fault(`no still picture ${what}`));
  go();
  await page.waitForFunction(() => /\d (byte|number)s? read/.test(document.querySelector("#count").textContent), null, { timeout: 90000 }).catch(() => fault(`lab reads nothing ${what}`));
  if (await page.evaluate(() => document.documentElement.classList.contains("loading") || document.querySelector("#load canvas, [inert]"))) fault(`lab stays shut ${what}`);
  await alone(page, what);
  await page.close();
}

// our grains get a clock which only moves when this test says so, and once all files are here, our page hears of its grains when this test calls heard
function clocked() {
  const clock = new BroadcastChannel("clock"), Old = Worker;
  let now = 1000;
  window.tick = () => new Promise((done) => {
    clock.onmessage = done;
    setTimeout(done, 200); // no thread hears this yet
    clock.postMessage(now += 1000 / 30);
  });
  window.Worker = class extends Old {
    constructor(url, how) {
      const own = `const early = [], ready = [], clock = new BroadcastChannel("clock");
        onmessage = (e) => early.push(e);
        self.requestAnimationFrame = (go) => ready.push(go);
        clock.onmessage = ({ data }) => { ready.splice(0).forEach((go) => go(data)); clock.postMessage(0); };
        import("${url}").then(() => early.forEach((e) => onmessage(e)));`;
      super(/grain/.test(url) ? URL.createObjectURL(new Blob([own], { type: "text/javascript" })) : url, how);
    }
    set onmessage(hear) {
      super.onmessage = (e) => {
        if (e.data === "seen") window.seen = performance.now();
        if (/^(seen|rest)$/.test(e.data) && document.getElementById("load").ariaValueNow === "100") window.grainsHeard ??= () => hear(e);
        else hear(e);
      };
    }
    postMessage(what, ...more) {
      super.postMessage(what, ...more);
      if (what.leave) window.grainsLeft = true;
    }
  };
  window.dots = async (one) => {
    const picture = new Image();
    picture.src = `data:image/png;base64,${one}`;
    await picture.decode();
    const pen = new OffscreenCanvas(picture.width, picture.height).getContext("2d", { willReadFrequently: true });
    pen.drawImage(picture, 0, 0);
    return pen.getImageData(0, 0, picture.width, picture.height).data;
  };
}

const look = async (page) => (await page.screenshot({ timeout: 60000 })).toString("base64");

// how many dots below our header show a lamp, our word or our board
async function shown(one) {
  const all = await dots(one), { left, right, top, bottom } = document.querySelector("#load b").getBoundingClientRect(), sum = { lamps: 0, word: 0, board: 0 };
  for (let i = Math.round(innerHeight / 8) * innerWidth * 4; i < all.length; i += 4) {
    const x = i / 4 % innerWidth, y = i / 4 / innerWidth, white = Math.min(all[i], all[i + 1], all[i + 2]) > 120;
    if (white) sum[x > left - 9 && x < right + 9 && y > top - 9 && y < bottom + 9 ? "word" : "lamps"]++;
    else if (all[i + 1] > 40) sum.board++;
  }
  return sum;
}

// which share of all dots changes from each picture to its next one, and from our first to our last
async function changes(pictures) {
  const all = await Promise.all(pictures.map(dots)), share = (a, b) => {
    let n = 0;
    for (let i = 0; i < a.length; i += 4) n += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24;
    return Math.round(n * 400 / a.length);
  };
  return { steps: all.slice(1).map((one, i) => share(one, all[i])), whole: share(all[0], all.at(-1)) };
}

// our board leaves our page in grains and never in one cut, and our page can be used from its first grain on
async function leaves(page, name) {
  const pictures = [await look(page)], flies = () => page.evaluate(() => Boolean(document.querySelector("#load canvas")));
  for (let i = 0; i < 300 && !(await page.evaluate(() => window.grainsHeard || window.grainsLeft || document.querySelector("#load.whole"))); i++) await page.evaluate(() => tick());
  pictures.push(await look(page));
  await page.evaluate(() => window.grainsHeard?.());
  await page.waitForFunction(() => window.grainsLeft, null, { timeout: 20000 }).catch(() => fault(`${name} opens without grains`));
  pictures.push(await look(page));
  for (let i = 0; i < 90 && await flies(); i++) {
    await page.evaluate(() => tick());
    pictures.push(await look(page));
    if (i !== 2) continue;
    // our Run key stops a race, or starts a new one where our first is over already
    const click = () => page.click("#run", { timeout: 5000 }).catch(() => 0);
    await page.$eval("#run", (key) => key.addEventListener("click", () => (window.was = key.textContent), { capture: true, once: true }));
    await click();
    if (await page.$eval("#run", (key) => !window.was || window.was === key.textContent)) fault(`${name} hears no click while grains fly`);
    if (await page.textContent("#run") === "Stop") await click();
    await page.mouse.wheel(0, 200);
    await page.waitForFunction(() => scrollY > 0, null, { timeout: 5000 }).catch(() => fault(`${name} stands still while grains fly`));
    if (await page.evaluate(() => document.querySelector("#load canvas")?.getBoundingClientRect().top)) fault(`grains of ${name} scroll with our page`);
    await page.evaluate(() => scrollTo(0, 0));
  }
  const { steps, whole } = await page.evaluate(changes, pictures), most = Math.max(...steps);
  console.log(`${name} has ${steps.length} steps, ${most} percent of all dots change in one of these and ${whole} in all, ${steps}`);
  if (await flies()) fault(`grains stay on ${name}`);
  if (most > 25 || whole < 40) fault(`our board leaves ${name} in a cut`);
}

// a last file which comes long after our first grains lets our way play to its end, and one which comes right after opens our page at once
for (const [size, width, height, wait] of [["wide", 800, 500, 900], ["phone", 390, 844, 900], ["phone", 390, 844, 100]]) {
  const page = await open(browser, width, height), quick = wait < 300, name = `a ${quick ? "quick" : "first"} visit at ${size}`;
  await page.addInitScript(clocked);
  let go;
  const late = new Promise((done) => (go = done)), at = (share) => page.waitForFunction((share) => document.getElementById("load")?.ariaValueNow === share, share, { timeout: 60000 });
  await page.route("**/programs/*", (route) => late.then(() => route.continue()));
  await page.goto(lab, { waitUntil: "commit" });
  await at("50");
  await page.waitForTimeout(500);
  const still = await page.evaluate(shown, await look(page));
  for (let i = 0; i < 300 && !(await page.evaluate(() => window.seen || document.querySelector("#load.whole"))); i++) await page.evaluate(() => tick());
  if (!(await page.evaluate(() => window.seen))) fault(`${name} gets no grains`);
  const moving = await page.evaluate(shown, await look(page));
  for (const [what, n] of Object.entries(still)) {
    console.log(`${what} of ${name} has ${n} dots, and ${moving[what]} as our grains start`);
    if (n < 100 || moving[what] < n * 0.5) fault(`${name} loses its ${what} as our grains start`);
  }
  await page.evaluate((wait) => (performance.now = () => window.seen + wait), wait);
  go();
  await at("100");
  const opens = await page.waitForFunction(() => window.grainsLeft, null, { timeout: quick ? 20000 : 500 }).catch(() => null);
  if (quick !== Boolean(opens)) fault(`${name} ${opens ? "opens before our grains lie" : "stays shut"}`);
  await page.evaluate(() => delete performance.now);
  await leaves(page, name);
  await page.close();
}
for (const [size, width, height] of [["wide", 800, 500], ["phone", 390, 844]]) {
  const page = await open(browser, width, height);
  await page.goto(lab);
  await page.waitForFunction(() => /\d (byte|number)s? read/.test(document.querySelector("#count").textContent), null, { timeout: 90000 });
  const { files } = loads;
  await page.addInitScript(clocked);
  await page.goto(lab, { waitUntil: "commit" });
  await page.waitForFunction(() => document.getElementById("load")?.ariaValueNow === "100", null, { timeout: 60000 });
  if (loads.files > files + 1) fault(`a second visit loads ${loads.files - files} files at ${size}`);
  await leaves(page, `a visit from cache at ${size}`);
  await page.close();
}

await browser.close();
end("lab works at both sizes");
