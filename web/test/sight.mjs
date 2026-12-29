// draws our page twice at many places, once with only what our camera sees and once with everything, and both pictures have to match dot by dot,
// and looks at how light spreads over our board once a page is loaded
import { end, fault, home, launch, open, start } from "./site.mjs";

const PLACES = [0, 0.4, 1, 1.5, 2, 2.6, 3, 3.3, 3.7, 4, 4.5, 5, 5.5, 6, 6.3, 6.6, 7, 7.5, 8]; // stops of our page and between these

async function compare(places) {
  const { stage } = document.getElementById("scene"), { renderer, scene, canvas: { width, height } } = stage, { shadowMap } = renderer, gl = renderer.getContext();
  cancelAnimationFrame(stage.next);
  stage.next = 1; // our page draws nothing by itself from here on
  const cut = scene.onBeforeRender, draw = renderer.render.bind(renderer), out = [];
  let calls, triangles, everywhere; // a view whose sides leave nothing out
  scene.traverse((o) => o.shadow && (everywhere ??= o.shadow.getFrustum().clone()));
  for (const plane of everywhere.planes) plane.setComponents(0, 0, 0, 0);
  renderer.render = (what, camera) => {
    draw(what, camera);
    if (what === scene) ({ calls, triangles } = renderer.info.render);
  };
  const picture = (shadows) => {
    shadowMap.needsUpdate = shadows;
    stage.draw();
    const dots = new Uint8Array(width * height * 4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    return { dots, calls, triangles };
  };
  for (const place of places) {
    const i = Math.floor(place), { stops, reel, die } = stage, [from, to] = [stops[i], stops[Math.min(i + 1, stops.length - 1)]];
    Object.assign(stage, { scroll: from + (to - from) * (place - i), pose: null });
    for (let k = 0; k < 20; k++) { // two seconds of our page
      stage.idle = 0;
      for (const act of ["pass", "look", "act"]) stage[act](0.1);
      await new Promise((go) => setTimeout(go, reel ? 20 : 0)); // while gates of our chip work beside it
    }
    const seen = picture(true), always = [], on = [];
    scene.traverseVisible((o) => {
      if (!o.isMesh) return;
      if (o.frustumCulled) on.push(o);
      else always.push(o.material.type);
    });
    scene.onBeforeRender = () => stage.lists.forEach((list) => list.see(everywhere, false));
    const off = [];
    scene.traverse((o) => o.frustumCulled && off.push(o));
    for (const o of off) o.frustumCulled = false;
    const all = picture(true), { list: { array }, mesh: { geometry } } = die.trails, full = geometry.instanceCount === array.length; // then some light in view found no room
    scene.onBeforeRender = cut;
    for (const o of off) o.frustumCulled = true;
    let most = 0;
    for (let k = 0; k < all.dots.length; k++) most = Math.max(most, Math.abs(all.dots[k] - seen.dots[k]));
    out.push({ place, always, most, full, light: seen.dots.some((v) => v > 128), some: [seen.calls, seen.triangles], every: [all.calls, all.triangles] });
  }
  return out;
}

// light spreads from our die over our whole board, and until then each dot shows what our dark or our finished board has there, or lies between both,
// only grains and their light may lie over it, and these are gold, a slow computer like this one gets none of this, so here we ask for it
async function spread(shares) {
  const { stage } = document.getElementById("scene"), { renderer, canvas: { width, height } } = stage, gl = renderer.getContext(), GOLD = [1, 0.74, 0.36], NEAR = 2; // steps of 255
  Object.assign(stage, { scroll: 0, pose: null });
  for (const act of ["pass", "look", "act"]) stage[act](0.1);
  const picture = (spread) => {
    stage.lens.render(stage.scene, stage.camera, { focus: stage.far, open: stage.pose.blur, shine: 0.55, spread });
    const dots = new Uint8Array(width * height * 4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    return dots;
  };
  const done = picture(1), dark = picture(0), found = shares.map((share) => {
    const dots = picture(share), all = { share, lit: 0, gold: 0, odd: 0 };
    for (let i = 0; i < dots.length; i += 4) {
      const here = [0, 1, 2].map((k) => [dots[i + k], Math.min(dark[i + k], done[i + k]) - NEAR, Math.max(dark[i + k], done[i + k]) + NEAR]), [[red, least, most]] = here;
      if (here.every(([v, , top], k) => v <= top && Math.abs(v - done[i + k]) < Math.abs(v - dark[i + k]) + 1)) all.lit += here.some(([, low, top]) => top - low > 40);
      if (here.every(([v, low, top]) => v >= low && v <= top)) continue;
      all.gold++;
      const full = red > 252 ? 306 : red; // our brightest grains have more red than a screen shows
      all.odd += here.some(([v, low, top], k) => v < low || v > Math.max(top + GOLD[k] * (full - least), GOLD[k] * full + NEAR) || red > most && v < Math.min(GOLD[k] * red, low + GOLD[k] * (red - most)) - NEAR);
    }
    return all;
  });
  let differ = 0;
  for (let i = 0; i < dark.length; i += 4) differ += [0, 1, 2].some((k) => Math.abs(dark[i + k] - done[i + k]) > 40 - 2 * NEAR);
  return { found, differ, same: picture(1).every((v, i) => v === done[i]) };
}

// notes what comes when, so our light has to come after all of our files, after a last grain of our loading board lies and after our page is open
function note() {
  const seen = window.seen = {}, now = (what) => (seen[what] ??= performance.now()), Old = Worker;
  window.Worker = class extends Old {
    constructor(...how) {
      super(...how);
      this.addEventListener("message", ({ data }) => data === "rest" && now("rest"));
    }
  };
  new MutationObserver(() => {
    const { stage } = document.getElementById("scene") ?? {};
    if (document.getElementById("load")?.ariaValueNow === "100") now("full");
    if (seen.full && !document.documentElement.classList.contains("loading")) now("open");
    if (!stage || seen.ready) return;
    now("ready");
    seen.calm = stage.calm;
    Object.assign(stage, { calm: false, spread: 0 });
    const { lens } = stage, { render } = lens;
    lens.render = function (scene, camera, how) {
      if (how.spread > 0 && how.spread < 1) now("light");
      return render.call(this, scene, camera, how);
    };
  }).observe(document, { subtree: true, attributeFilter: ["class", "aria-valuenow"] });
}

// and when a last file was here, from then on our page is as calm as before
function told() {
  const { stage } = document.getElementById("scene"), { rest, full, open, light, calm } = window.seen, files = performance.getEntriesByType("resource").filter((file) => file.startTime < light);
  Object.assign(stage, { calm, spread: 2 });
  return [["files", Math.max(...files.map((file) => file.responseEnd))], ["100 percent", full], ["rest", rest], ["open", open], ["light", light]];
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([[960, 600], [390, 844]].map(async ([width, height]) => {
  const page = await open(browser, width, height, { quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ }), name = `${width} by ${height}`;
  await page.addInitScript(note);
  await start(page, name, home, "die.bin");
  await page.waitForFunction(() => window.seen.light, null, { timeout: 60000 }).catch(() => fault(`${name} gets no light from our die`));
  const times = await page.evaluate(told);
  console.log(`${name}, ${times.map(([what, ms]) => `${what} at ${Math.round(ms)}`).join(", ")} ms`);
  if (!times.every(([, ms], i) => ms >= (times[i - 1]?.[1] ?? 0))) fault(`${name} has light before all files are here and all grains lie`);
  await page.waitForFunction(() => document.getElementById("scene").stage?.full && document.body.dataset.state === "read", null, { timeout: 240000 }).catch(() => fault(`${name} has no 3D view`));
  let sum = [0, 0];
  for (const { place, always, most, full, light, some, every } of await page.evaluate(compare, PLACES)) {
    console.log(`${name}, place ${place}, ${some[0]} of ${every[0]} draw calls and ${some[1]} of ${every[1]} triangles, dots at most ${most} of 255 apart${full ? ", more light than a list holds" : ""}`);
    if (always.length) fault(`${name} draws ${always} at ${place} without a look at our camera`);
    if (most > 2 && !full) fault(`${name} looks different at ${place} with all shapes drawn`);
    if (!light) fault(`${name} is dark at ${place}`);
    sum = sum.map((n, i) => n + [some, every][i][1]);
  }
  console.log(`${name} draws ${(sum[0] / sum[1] * 100).toFixed(1)} percent of all triangles`);
  const { found, differ, same } = await page.evaluate(spread, [0.03, 0.15, 0.3, 0.45, 0.6, 0.8, 0.95]), lit = found.map((one) => one.lit / differ);
  console.log(`${name}, ${found.map(({ share, gold, odd }, i) => `at ${share} ${(lit[i] * 100).toFixed(1)} percent lit, ${gold} dots with gold over them and ${odd} of another colour`).join(", ")}`);
  if (lit[0] > 0.02 || lit.some((v, i) => i && v < Math.min(lit[i - 1] * 1.02, 0.99)) || lit.at(-1) < 0.97 || !same) fault(`${name} has no light spreading from our die over our whole board`);
  if (found.some(({ odd }) => odd)) fault(`${name} shows colours our board does not have there`);
}));
await browser.close();
end("nothing out of view is drawn, no picture misses anything, and light comes last and only in gold");
