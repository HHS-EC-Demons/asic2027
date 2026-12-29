// draws our page twice at many places, once with only what our camera sees and once with everything, and both pictures have to match dot by dot
import { end, fault, home, launch, open } from "./site.mjs";

const PLACES = [0, 0.4, 1, 1.5, 2, 2.6, 3, 3.3, 3.7, 4, 4.5, 5, 5.5, 6, 6.5, 7]; // stops of our page and between these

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

// paint leaves our die once our page is loaded, covers more and more of our first picture, and what stays is our own one, but a slow computer like this one gets no paint, so here we ask for it
async function wash(shares) {
  const { stage } = document.getElementById("scene"), { renderer, canvas: { width, height } } = stage, gl = renderer.getContext();
  Object.assign(stage, { scroll: 0, pose: null });
  for (const act of ["pass", "look", "act"]) stage[act](0.1);
  const picture = (wet) => {
    stage.lens.render(stage.scene, stage.camera, { focus: stage.far, open: stage.pose.blur, shine: 0.55, wet });
    const dots = new Uint8Array(width * height * 4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, dots);
    return dots;
  };
  const plain = picture(1), first = picture(0), covered = shares.map((wet) => {
    const dots = picture(wet);
    let n = 0;
    for (let i = 0; i < dots.length; i += 4) n += Math.abs(dots[i] - first[i]) + Math.abs(dots[i + 1] - first[i + 1]) + Math.abs(dots[i + 2] - first[i + 2]) > 40;
    return n / (width * height);
  });
  return { covered, same: picture(1).every((v, i) => v === plain[i]) };
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([[960, 600], [390, 844]].map(async ([width, height]) => {
  const page = await open(browser, width, height, { quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ }), name = `${width} by ${height}`;
  await page.goto(home);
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
  const { covered, same } = await page.evaluate(wash, [0.01, 0.06, 0.12, 0.2, 0.4, 1]);
  console.log(`${name}, paint covers ${covered.map((v) => (v * 100).toFixed(1)).join(", ")} percent`);
  if (covered[0] > 0.01 || covered[1] < 0.005 || [2, 3, 4].some((i) => covered[i] < covered[i - 1] * 1.1) || covered[4] < covered[5] * 0.8 || !same) fault(`${name} has no wash from our die to our whole board`);
}));
await browser.close();
end("nothing out of view is drawn, and no picture misses anything");
