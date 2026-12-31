// makes up languages in our lab page, damages what two chips say in these, and saves pictures
import { end, fault, home, launch, measure, open, shoot, start } from "./site.mjs";

const lab = `${home}lab.html`, browser = await launch();
const WORKS = /^Both chips speak your language, and (one message|both messages|all [3-6] messages) came through$/, LIMIT = /^(Too (fast|slow|long) for our chip|This language is beyond our chip)$/;

for (const [size, width, height] of [["wide", 1440, 900], ["phone", 390, 844]]) {
  const page = await open(browser, width, height, size === "wide" ? {} : { reducedMotion: "reduce" });
  const text = (id) => page.textContent(`#talk-${id}`), rows = () => page.$$eval("#talk-turns button", (all) => all.map((b) => b.getAttribute("aria-label")));
  const done = () => page.waitForFunction(() => document.querySelector("#talk-run").textContent === "Run", null, { timeout: 90000 });
  // a run whose verdict has to be one of those we expect
  async function says(name, want) {
    await done().catch(() => fault(`${name} at ${size} never ended`));
    const got = await text("says");
    if (![want].flat().some((w) => (w.test ? w.test(got) : w === got))) fault(`${name} at ${size} says "${got}", ${await text("more")}`);
    console.log(`${size} ${name}, ${got}. ${await text("more")}`);
    await measure(page, `${name} ${size}`);
  }
  const write = async (lines) => {
    await page.fill("[name=sheet]", lines.join("\n"));
    await page.click(size === "wide" ? "#talk-run" : "#talk-text button");
  };

  await start(page, `invent at ${size}`, `${lab}#view=invent`, "core.wasm");
  await says("our example", WORKS);
  if ((await rows()).length !== 6) fault(`our example has ${(await rows()).length} messages`);
  await shoot(page, `invent-${size}`);
  await page.click("#talk-programs summary");
  if ((await page.$$eval("#talk-programs pre", (all) => all.filter((el) => el.clientHeight > 99 && el.textContent.includes("do ")).length)) !== 2) fault(`no two programs at ${size}`);
  await page.click("#talk-programs summary");

  for (const code of await page.$$eval("[name=code] option", (all) => all.map((o) => o.value))) {
    await page.selectOption("#talk-form [name=code]", code);
    await says(`code ${code}`, WORKS);
  }
  for (let i = 0; i < 3; i++) {
    await page.click("#talk-draw");
    await says(`random ${i + 1}`, [WORKS, LIMIT]);
  }

  // a flipped bit, once in what chip A sends and once in an answer
  await page.goto(`${home}programs/nine.s`);
  await page.goto(`${lab}#view=invent`);
  await says("our example again", WORKS);
  const before = await rows(), box = await page.locator("#talk-lines").boundingBox();
  await page.click("#talk-flip");
  await says("a flipped message", "Chip B noticed your flip and gave no answer");
  await shoot(page, `invent-flip-${size}`);
  if (!(await rows())[0].endsWith("chip B no answer")) fault(`a flipped message reads ${(await rows())[0]}`);
  if ((await rows())[1] !== before[1]) fault("a next message changed with a flip in a first one");
  await page.click("#talk-run");
  await says("a run without a flip", WORKS);
  await page.mouse.click(box.x + box.width * 0.85, box.y + 40);
  await page.click("#talk-flip");
  await says("a flipped answer", "Chip A noticed your flip in this answer");

  // no check, so nobody can notice
  await page.selectOption("#talk-form [name=check]", "none");
  await says("no check", WORKS);
  await page.click("#talk-flip");
  await says("a flip without a check", "A wrong number got through");

  // a typing error, then a language our chip cannot keep up with
  await write(["wires data", "code manchester up", "rate 250000 1%", "rest high", "lead 10101011", "send red:8 green:8", "gap 12", ""]);
  await says("a mistake", "Mend line 2, then press Run");
  if ((await page.$eval("[name=sheet]", (el) => el.value.slice(el.selectionStart, el.selectionEnd))) !== "code manchester up") fault("our page marks another line");
  await write(["wires data clock", "code clock first", "rate 6000000 1%", "rest high", "send red:8 green:8", "gap 12", ""]);
  await says("a limit", "Too fast for our chip");
  await shoot(page, `invent-limit-${size}`);
  await write(["wires data clock", "code clock first", "rate 600000 1%", "rest high", "send red:8 green:8", "gap 12", ""]);
  await says("no answer wanted", WORKS);

  // our chip only listens to two strangers, and a program from learned lines alone takes a place of one of them
  await page.goto(`${home}programs/nine.s`);
  await page.goto(`${lab}#view=invent&learn=1&seed=7`);
  await says("a learned language", "Our chip learned your language by listening");
  const lines = (await page.textContent("#talk-learned pre")).split("\n");
  if (!lines.includes("wires   data") || !lines.some((line) => line.startsWith("check   crc 8 poly 0x2f"))) fault(`our chip learned ${lines.join(", ")}`);
  await shoot(page, `invent-heard-${size}`);
  await page.click("#talk-own");
  await says("a replaced chip", /^Our chip replaced chip A, and all [3-6] messages came through$/);
  if ((await page.textContent("#talk-learned pre")).split("\n").length !== lines.length) fault("learned lines are gone");
  await shoot(page, `invent-learned-${size}`);
  await page.click("#talk-run");
  await says("both chips with true lines", WORKS);
  if (await page.isVisible("#talk-learned")) fault("learned lines stay beside a new run");

  // keys walk through messages, a link brings all back, and a run stops when told
  await page.focus("#talk-lines");
  for (const key of ["PageDown", "PageDown", "PageUp", "+", "-", "ArrowLeft"]) await page.keyboard.press(key);
  if ((await page.$$eval("#talk-turns button", (all) => all.findIndex((b) => b.ariaCurrent === "true"))) !== 1) fault(`page keys led to another message at ${size}`);
  const link = page.url(), told = await rows();
  await page.goto(`${home}programs/nine.s`);
  await page.goto(link);
  await says("a link", WORKS);
  if (String(await rows()) !== String(told)) fault(`a link shows ${await rows()} and not ${told}`);
  await page.click("#talk-run");
  await page.click("#talk-run");
  await says("a stop", "This run stopped");
  await page.close();
}

end("two chips talk in our page");
