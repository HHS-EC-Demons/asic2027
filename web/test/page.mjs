// sends messages through our front page, with 3D and without
import { end, fault, home, launch, loads, measure, open, shoot } from "./site.mjs";

const read = (page) => page.waitForFunction(() => !["busy", undefined].includes(document.body.dataset.state), null, { timeout: 120000 });

async function send(page, name, text) {
  await page.fill("#message", text);
  await page.click("#send button");
  await read(page).catch(() => fault(`${name} gave no answer`));
  const answer = await page.textContent("#answer");
  if (await page.evaluate(() => document.body.dataset.right) !== "true") fault(`${name} said ${answer}`);
  console.log(`${name}, ${answer}`);
}

// gates of our layout must hold what a visitor sent, bit by bit
async function gates(page, name) {
  const near = () => {
    const { reel } = document.getElementById("scene").stage;
    return Boolean(reel.tile && reel.close[0]);
  };
  await page.waitForFunction(near, null, { timeout: 120000 }).catch(() => fault(`${name} has no close look`));
  const [want, got] = await page.evaluate(() => {
    const { reel, story } = document.getElementById("scene").stage;
    return [story.bytes[0], reel.close[0]?.reduce((v, { bit, value }) => v | value << bit, 0)];
  });
  if (got !== want) fault(`${name} gates hold ${got}, not ${want}`);
  console.log(`${name}, eight flip-flops hold ${got}`);
}

const drawn = () => {
  const { stage } = document.getElementById("scene");
  return stage.seen === scrollY && !stage.dirty;
};

// a software GPU is slow, so pictures come from still frames
const three = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([["wide", 1280, 760, "uart"], ["phone", 390, 844, "spi"]].map(async ([size, width, height, kind]) => {
  const page = await open(three, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel_shader_compile/ });
  const before = loads.bytes;
  await page.goto(`${home}?device=${kind}`);
  await page.waitForFunction(() => document.getElementById("scene").stage?.story, null, { timeout: 180000 })
    .catch(() => fault(`${size} has no 3D view`));
  if (size === "wide") console.log(`first visit loads at most ${loads.bytes - before} bytes`);
  await read(page);
  await measure(page, `front ${size}`);
  await send(page, `${size} ${kind}`, "meet me at noon");
  await gates(page, `${size} ${kind}`);
  const stops = await page.evaluate(() => document.getElementById("scene").stage.stops);
  for (const [i, y] of stops.entries()) {
    await page.evaluate((top) => scrollTo(0, top), y);
    await page.waitForFunction(drawn, null, { timeout: 120000 }).catch(() => fault(`${size} never drew scene ${i}`));
    await shoot(page, `front-${size}-${i}`, false);
  }
  await page.close();
}));
await three.close();

// a browser without 3D still sends and reads messages
const plain = await launch("--disable-gpu", "--disable-3d-apis");
const page = await open(plain, 390, 844, { quiet: /WebGL|3D view is off/ });
for (const kind of ["uart", "i2c", "spi"]) {
  await page.goto(`${home}?device=${kind}`);
  await page.waitForSelector("body.flat", { timeout: 60000 }).catch(() => fault("page without 3D has no plain look"));
  await read(page);
  for (const text of ["hello world", "ok", "12 guesses listen at once, 1 wins"]) await send(page, `plain ${kind}`, text.slice(0, 32));
}
await measure(page, "plain front");
await shoot(page, "front-plain");
await page.fill("#message", "   ");
await page.click("#send button");
const hint = await page.$eval("#message", (el) => el.validationMessage);
if (!hint.startsWith("Type a few plain letters")) fault(`empty message said ${hint}`);
await plain.close();
end("front page works");
