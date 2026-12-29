// our loading screen shows all of our lamps, and our board where our 3D has it, so nothing jumps once a page is here
import { dusk, end, fault, home, launch, open } from "./site.mjs";

// how far our loading screen is from our first 3D picture, once in place and once each a few dots aside, as mean steps of 255,
// both pictures get small first, since our 3D has as many dots as a window and our loading screen has its own
async function apart({ seen, moves, small }) {
  const { stage, bench } = document.getElementById("scene"), room = stage ?? bench, { canvas } = room, [w, h] = [innerWidth, innerHeight].map((n) => Math.round(n / small));
  Object.assign(room, { pose: null, part: 1 });
  room.look(0);
  room.act(0);
  room.draw();
  const dots = (picture) => {
    const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    [pen.canvas.width, pen.canvas.height] = [w, h];
    pen.imageSmoothingQuality = "high";
    pen.drawImage(picture, 0, 0, w, h);
    return pen.getImageData(0, 0, w, h).data;
  };
  const ours = dots(canvas), other = new Image();
  other.src = `data:image/png;base64,${seen}`;
  await other.decode();
  const theirs = dots(other), top = Math.round(h / 8), edge = 4; // our header is only on one of both
  return moves.map(([mx, my]) => {
    let sum = 0, n = 0;
    for (let y = top; y < h - edge; y++) for (let x = edge; x < w - edge; x++) for (let k = 0; k < 3; k++, n++) sum += Math.abs(ours[(y * w + x) * 4 + k] - theirs[((y + my) * w + x + mx) * 4 + k]);
    return sum / n;
  });
}

// lamps our camera does not see
function lost() {
  const { stage, bench } = document.getElementById("scene"), { camera, lamps: { glass: { instanceMatrix: { array } } } } = stage ?? bench;
  return Array.from({ length: array.length / 16 }, (_, i) => camera.position.clone().fromArray(array, i * 16 + 12).project(camera)).filter(({ x, y }) => Math.max(Math.abs(x), Math.abs(y)) > 0.95).length;
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([["", 1000, 900], ["", 390, 844], ["chip/", 1280, 800], ["chip/", 700, 900], ["chip/", 360, 800]].map(async ([path, width, height]) => {
  const name = `${path || "front"} at ${width}x${height}`, page = await open(browser, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel/ });
  await page.goto(home + path);
  await page.waitForFunction(() => { const { stage, bench } = document.getElementById("scene"); return (stage ?? bench)?.shut === false; }, null, { timeout: 240000 }).catch(() => fault(`no 3D view on ${name}`));
  await page.evaluate(() => {
    document.body.classList.remove("live"); // our finished 3D picture is not behind it
    document.documentElement.classList.add("loading");
    document.getElementById("load").classList.add("full");
  });
  await page.waitForTimeout(300);
  const seen = (await page.screenshot({ timeout: 60000 })).toString("base64");
  await page.evaluate(dusk);
  const [here, ...aside] = await page.evaluate(apart, { seen, small: 3, moves: [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]] }), least = Math.min(...aside);
  console.log(`${name} is ${here.toFixed(2)} steps from our first 3D picture, and ${least.toFixed(2)} three dots aside`);
  if (here > 4 || here >= least) fault(`${name} jumps once our 3D is here`);
  const hidden = await page.evaluate(lost);
  if (hidden) fault(`${hidden} lamps of our loading bar are outside of ${name}`);
}));
await browser.close();
end("our loading screen and our first 3D picture match");
