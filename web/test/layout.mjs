// looks at our layout with a mouse, fingers and keys, from a whole chip down to single cells, opened from a page without a graphics card
import { end, fault, home, launch, measure, open, shoot } from "./site.mjs";

const NONE = 0xffff, calm = { reducedMotion: "reduce", card: false, quiet: /GPU stall|GL Driver Message|KHR_parallel|3D board is off/ };
const close = (a, b, far) => Math.abs(a - b) <= far;

// runs in our page, tells where our camera stands once nothing moves any more
const look = async () => {
  const canvas = document.getElementById("map"), { view, silicon } = canvas;
  let last = 0;
  const count = silicon.touch.bind(silicon), pictures = () => { last = performance.now(); };
  silicon.touch = (...all) => { pictures(); count(...all); };
  pictures();
  while (performance.now() - last < 400) await new Promise((go) => setTimeout(go, 50));
  delete silicon.touch;
  const { x, y, high, turn, top } = view, { gl, lit, near_: boxes } = silicon;
  return { x, y, high, turn, top, boxes, net: lit.find((one) => one.on)?.net ?? 0xffff, error: gl.getError() };
};
// a place of our chip in dots of our window, and one of our window on our chip
const cast = ([x, y, z]) => { const { view } = document.getElementById("map"), [px, py] = view.cast(x, y, z); return [px + view.w / 2, view.h / 2 - py]; };
const under = ([px, py]) => { const { view } = document.getElementById("map"); return view.ground(px - view.w / 2, view.h / 2 - py); };
const light = () => {
  const { silicon, keep } = document.getElementById("map"), { gl } = silicon, [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
  keep();
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
  return dots.reduce((sum, v) => sum + v, 0) / dots.length;
};
// longest wire of one floor near a place, our mouse goes to its middle
const wire = ([x, y, reach, floor]) => {
  const { data: { wire: { n, ends, about } } } = document.getElementById("map").hand;
  let most = 0, best = null;
  for (let i = 0; i < n * 4; i += 4) {
    const [a, b, c, d] = [ends[i] * 0.12, ends[i + 1] * 0.105, ends[i + 2] * 0.12, ends[i + 3] * 0.105], mid = [(a + c) / 2, (b + d) / 2], long = Math.abs(a - c) + Math.abs(b - d);
    if (about[i + 1] !== floor || long <= most || Math.hypot(mid[0] - x, mid[1] - y) > reach) continue;
    most = long;
    best = { at: [...mid, floor + 0.33], net: about[i] };
  }
  return best;
};

async function visit(browser, name, width, height, phone) {
  const page = await open(browser, width, height, { ...calm, ...phone && { hasTouch: true, isMobile: true, deviceScaleFactor: 2 } });
  await page.goto(`${home}chip/`);
  await page.waitForSelector("html:not(.loading) .flat #dive", { timeout: 60000 });
  await measure(page, name);
  await shoot(page, `layout-${name}-flat`);
  await page.click("#dive");
  await page.waitForSelector("[data-at=map]", { state: "attached", timeout: 180000 }).catch(() => fault(`${name} has no 3D`));
  const first = await page.evaluate(look), check = (good, text) => good || fault(`${name} ${text}`);
  check(close(first.high, first.top, 1), `starts ${first.high} um high, not ${first.top}`);
  check(first.net !== NONE, "shows no first net");
  await shoot(page, `layout-${name}-home`, false);

  if (phone) {
    // two fingers go apart, so our chip comes twice as close
    const hand = await page.context().newCDPSession(page), [mx, my] = [width / 2, height / 2];
    const fingers = (type, far, lower = 0) => hand.send("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [-far, far].map((x, id) => ({ x: mx + x, y: my + lower, id })) });
    await fingers("touchStart", 50);
    for (const far of [60, 80, 100]) await fingers("touchMove", far);
    await fingers("touchEnd");
    const near = await page.evaluate(look);
    check(close(near.high, first.high / 2, first.high * 0.03), `is ${near.high.toFixed(0)} um high after two fingers, not ${(first.high / 2).toFixed(0)}`);
    // one finger pulls our chip along
    const spot = await page.evaluate(under, [mx, my]);
    await hand.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: mx, y: my }] });
    for (const far of [20, 50, 90]) await hand.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: mx + far, y: my + far / 2 }] });
    await hand.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await page.evaluate(look);
    const now = await page.evaluate(under, [mx + 90, my + 45]);
    check(Math.hypot(now[0] - spot[0], now[1] - spot[1]) < near.high * 0.01, `slips ${Math.hypot(now[0] - spot[0], now[1] - spot[1]).toFixed(1)} um under a finger`);
    // a tap lights one net
    const one = await page.evaluate(wire, [near.x, near.y, near.high / 4, 4]), at = await page.evaluate(cast, one.at);
    await page.touchscreen.tap(...at);
    check((await page.evaluate(look)).net !== NONE, "lights nothing under a tap");
  } else {
    // whatever lies under a mouse stays there while a wheel zooms
    const mouse = [width * 0.6, height * 0.45], spot = await page.evaluate(under, mouse);
    await page.mouse.move(...mouse);
    for (const by of [-500, -700, -300]) await page.mouse.wheel(0, by);
    const near = await page.evaluate(look), now = await page.evaluate(under, mouse);
    check(near.high < first.high / 15, `is still ${near.high.toFixed(0)} um high after a wheel`);
    check(Math.hypot(now[0] - spot[0], now[1] - spot[1]) < near.high * 0.01, `slips ${Math.hypot(now[0] - spot[0], now[1] - spot[1]).toFixed(1)} um under a wheel`);
    check(near.boxes > 5000, `draws only ${near.boxes} boxes`);
    // each floor gives way to a next one, and a mouse finds wires of whatever floor is on top
    for (const [high, floor] of [[120, 4], [50, 3], [32, 2]]) {
      await page.evaluate((high) => { const { view, wake } = document.getElementById("map"); view.zoom(view.high / high); wake(); }, high);
      const at = await page.evaluate(look), one = await page.evaluate(wire, [at.x, at.y, high / 3, floor]), over = await page.evaluate(cast, one.at);
      await page.mouse.move(...over);
      const { net, error } = await page.evaluate(look);
      check(net === one.net, `lights net ${net} at ${high} um, not ${one.net}`);
      check(!error, `has a graphics error ${error} at ${high} um`);
      await shoot(page, `layout-${name}-${high}`, false);
    }
    // keys move, turn and go home again
    const from = await page.evaluate(look);
    await page.keyboard.press("ArrowRight");
    const right = await page.evaluate(look);
    check(right.x > from.x, "stays where it is after an arrow key");
    await page.keyboard.press("Shift+ArrowLeft");
    check((await page.evaluate(look)).turn !== right.turn, "does not turn with keys");
    await page.keyboard.press("Home");
    check(close((await page.evaluate(look)).high, first.top, 1), "does not go home");
    await page.click("#zoom button");
    check(close((await page.evaluate(look)).high, first.top / 3, 1), "does not zoom by its button");
  }
  check((await page.evaluate(look)).error === 0, "has a graphics error");

  // a phone may take our graphics memory while a page rests
  await page.keyboard.press("Home");
  await page.evaluate(look);
  const before = await page.evaluate(light);
  await page.evaluate(async () => {
    const { silicon } = document.getElementById("map"), memory = silicon.gl.getExtension("WEBGL_lose_context");
    memory.loseContext();
    await new Promise((go) => setTimeout(go, 300));
    memory.restoreContext();
    while (document.getElementById("map").silicon === silicon || !document.getElementById("map").silicon) await new Promise((go) => setTimeout(go, 50));
  });
  await page.evaluate(look);
  const after = await page.evaluate(light);
  check(close(before, after, 1), `came back with light ${after.toFixed(1)}, not ${before.toFixed(1)}`);
  await page.keyboard.press("Escape");
  await page.waitForSelector("[data-at=board]", { state: "attached", timeout: 60000 }).catch(() => fault(`${name} does not go back to our page`));
  console.log(`${name}, ${first.top.toFixed(0)} um high at home`);
  await page.close();
}

const three = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([visit(three, "wide", 1280, 760), visit(three, "phone", 390, 844, true)]);
await three.close();

// a browser without 3D says so over our still
const plain = await launch("--disable-gpu", "--disable-3d-apis"), page = await open(plain, 390, 844, { quiet: /WebGL|3D board is off/ });
await page.goto(`${home}chip/`);
await page.waitForFunction(() => document.getElementById("said").textContent.startsWith("This browser has no 3D") && document.querySelectorAll("#parts b").length > 20, null, { timeout: 30000 }).catch(() => fault("page without 3D says nothing"));
if (await page.isVisible("#dive")) fault("page without 3D has a way into our chip");
await measure(page, "plain layout");
await shoot(page, "layout-plain", false);
await plain.close();
end("layout page works");
