// films our front page picture by picture, so a slow computer makes a smooth film too
// film.mjs part <n> <of> <file.mp4> makes one part, film.mjs look <folder> <second> ... draws single pictures
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { once } from "node:events";
import { join } from "node:path";
import { end, fault, home, launch, open } from "../web/test/site.mjs";

const [W, H] = [1920, 1080], RATE = 60, DIGIT = "7", FINE = Number(process.env.FINE ?? 1.5); // dots drawn for each one of our film, along each side

// our page's own clock stands still from here on, and each call of window.film goes on by one picture
function direct({ rate, fine }) {
  const { stage } = document.getElementById("scene"), dt = 1 / rate, { stops } = stage, [SEE, TRUE, END] = [6, 7, 8].map((i) => stops[i]);
  const draw = stage.draw.bind(stage), ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * v * (v * (v * 6 - 15) + 10); };
  cancelAnimationFrame(stage.next);
  stage.next = -1; // nothing wakes our page
  stage.most = fine; // a computer without a graphics card would draw fewer
  stage.still = { sharp: 1, samples: 4 };
  Object.assign(stage, { calm: false, weak: false, shut: false, spread: 0, t: 0, scroll: 0, waits: true, film: false, moving: stage.still, pose: null });
  stage.close.calm = false;
  stage.budget.next = () => 1; // all dots in each picture
  stage.fit(stage.still);
  stage.look(0);
  stage.act(9); // lid and words are where they belong before any light spreads
  const SEND = 4.3, GO = 1.9; // seconds until Send goes down, and our camera takes to a next board
  let s = 0, over = null; // where our film is, and when our answer has been read
  const step = () => {
    if (s < SEND && s + dt >= SEND) {
      stage.press("Send");
      stage.play(stage.drawing);
      stage.scroll = SEE; // our camera stays with our answer after that
    }
    if (over === null && s > SEND + 1 && !stage.film) over = s;
    if (over !== null) {
      const at = s - over;
      stage.scroll = at < 8 ? SEE + (TRUE - SEE) * ease(at / GO) : TRUE + (END - TRUE) * ease((at - 8) / GO);
    }
    if (stage.spread < 2) stage.spread += dt;
    else stage.pass(dt);
    stage.flow = 1;
    stage.idle = 0;
    stage.step(dt);
    s += dt;
  };
  // on to picture n, which alone gets drawn
  let n = -1;
  window.film = (to) => {
    stage.draw = () => {};
    while (n < to - 1) { step(); n++; }
    stage.draw = draw;
    step();
    n++;
    return { picture: stage.canvas.toDataURL("image/png").split(",")[1], over };
  };
  const { done } = stage.story;
  return SEND + (done + 2.4 - 1.2) + 8 + GO + 3.4; // seconds our film takes
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const page = await open(browser, W, H, { quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
await page.goto(`${home}?device=uart`);
const live = () => document.getElementById("scene").stage?.shut === false;
await page.waitForFunction(live, null, { timeout: 240000 }).catch(() => fault("no 3D view"));
await page.locator("#pad").focus();
await page.keyboard.press(DIGIT);
await page.locator("#pad").blur(); // so a hand draws this number in our film
const ready = () => { const { story, reel, drawing } = document.getElementById("scene").stage; return story?.drawing.n === drawing.n && reel?.n > (story.whole - story.first) * 60; };
await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault("our chip gave no answer"));
const long = await page.evaluate(direct, { rate: RATE, fine: FINE }), all = Math.round(long * RATE);
console.log(`${long.toFixed(2)} seconds, ${all} pictures`);

const [way, ...rest] = process.argv.slice(2);
if (way === "look") {
  const [folder, ...at] = rest;
  mkdirSync(folder, { recursive: true });
  for (const s of at.length ? at.map(Number) : Array.from({ length: Math.ceil(long) }, (_, i) => i)) {
    const { picture } = await page.evaluate((n) => window.film(n), Math.round(s * RATE));
    writeFileSync(join(folder, `${s.toFixed(2).padStart(5, "0")}.png`), Buffer.from(picture, "base64"));
  }
} else {
  const [part, parts, file] = [Number(rest[0]), Number(rest[1]), rest[2]], from = Math.floor(all * part / parts), to = Math.floor(all * (part + 1) / parts);
  const made = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "png", "-framerate", RATE, "-i", "-", "-c:v", "libx264", "-crf", "8", "-preset", "fast",
    "-pix_fmt", "yuv420p", "-vf", `scale=${W}:${H}:flags=lanczos:out_color_matrix=bt709:out_range=tv`, "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", file].map(String), { stdio: ["pipe", "inherit", "inherit"] });
  const start = Date.now();
  for (let n = from; n < to; n++) {
    const { picture } = await page.evaluate((n) => window.film(n), n);
    if (!made.stdin.write(Buffer.from(picture, "base64"))) await once(made.stdin, "drain");
    if ((n - from) % 30 === 29) console.log(`picture ${n + 1 - from} of ${to - from}, ${((Date.now() - start) / 1000 / (n + 1 - from)).toFixed(2)} s each`);
  }
  made.stdin.end();
  const [bad] = await once(made, "close");
  if (bad) fault(`ffmpeg ended with ${bad}`);
}
await browser.close();
end("filmed");
