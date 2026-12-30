// opens on our chip, touches every kind of part in there and on our board with a mouse, fingers and keys, then goes down into our layout and up again
import { INSIDE, KINDS, NAMED, THINGS } from "../things.js";
import { end, fault, home, launch, measure, open, shoot, start } from "./site.mjs";

const quiet = /GPU stall|GL Driver Message|KHR_parallel/;

// runs in our page once nothing moves any more, tells what is chosen and how all words lie
const look = async () => {
  const { bench } = document.getElementById("scene"), { canvas: { clientWidth: w, clientHeight: h }, camera } = bench;
  while (bench.next) await new Promise((go) => setTimeout(go, 50));
  const { one, title, words, set, things, main, angle, zoom, turn, wide, over, lid } = bench;
  const spot = (x, y, z) => { const p = bench.seat.clone().set(x, y, z).project(camera); return [(p.x + 1) / 2 * w, (1 - p.y) / 2 * h]; };
  // a box around what floats, as it turns
  const rim = [];
  if (one?.pieces.length) for (const a of [-1, 1]) for (const b of [-1, 1]) for (const c of [-1, 1]) {
    const [, , bw, bd, high] = one.box, [s, k] = [Math.sin(angle), Math.cos(angle)], [x, z] = [a * bw / 2, b * bd / 2];
    rim.push(spot(one.seat.x + (x * k + z * s) * one.grow, one.seat.y + c * high / 2 * one.grow, one.seat.z + (z * k - x * s) * one.grow));
  }
  const around = (rim, [x, y]) => rim.some(([ax, ay], i) => rim.some(([bx, by], j) => j > i && rim.some(([cx, cy], l) => {
    const side = (px, py, qx, qy) => (qx - px) * (y - py) - (qy - py) * (x - px), all = [side(ax, ay, bx, by), side(bx, by, cx, cy), side(cx, cy, ax, ay)];
    return l > j && (all.every((v) => v > 0) || all.every((v) => v < 0));
  }))), inside = (dot) => around(rim, dot);
  const read = (one ? words[set] : title).filter((word) => word.text.trim()).map((word) => {
    const { count, array } = word.shape.attributes.position, all = Array.from({ length: count }, (_, i) => array.slice(i * 3, i * 3 + 3)), dots = all.map((p) => spot(...p));
    const [x, y] = [0, 1].map((k) => [Math.min, Math.max].map((most) => most(...dots.map((dot) => dot[k]))));
    const mix = (f, g) => [0, 1, 2].map((k) => (all[0][k] * (1 - f) + all.at(-2)[k] * f) * (1 - g) + (all[1][k] * (1 - f) + all.at(-1)[k] * f) * g), hidden = new Set();
    for (const f of [0.08, 0.3, 0.5, 0.7, 0.92]) for (const g of [0.35, 0.65]) {
      const at = spot(...mix(f, g)), got = bench.hit({ clientX: at[0], clientY: at[1], pointerType: "mouse" })?.thing;
      if (inside(at)) hidden.add(one.kind);
      if (got && got !== one && (got === main || got.pieces.length)) hidden.add(got.kind);
    }
    return { text: word.text, shown: word.mesh.visible, x, y, off: all.some(([px, , pz]) => Math.abs(px) > 16 || Math.abs(pz) > 10), hidden: [...hidden] };
  });
  // each name in our open chip, where it lies, what a mouse finds on it and a finger close to it, and whether a memory which came up hides it
  const { tags, rises, tall } = bench, up = rises.filter((soft) => soft.at > 0.5).map(({ mesh }) => {
    const { min, max } = (mesh.geometry.boundingBox ?? (mesh.geometry.computeBoundingBox(), mesh.geometry.boundingBox));
    return [min, max].flatMap(({ x }) => [min, max].flatMap(({ y }) => [min, max].map(({ z }) => { const p = min.clone().set(x, y, z).applyMatrix4(mesh.matrixWorld); return spot(p.x, p.y, p.z); })));
  });
  const names = one !== main ? [] : tags.how.keys.map(({ kind, a, b, w: long, d }) => {
    const at = (p, q, more = 0) => { const [u, v] = [a + p * long / 2, b + q * d / 2], [x, y] = tall ? spot(-v, 0.37, u) : spot(u, 0.37, v); return [x + p * more, y]; };
    const found = (dot, pointerType) => bench.hit({ clientX: dot[0], clientY: dot[1], pointerType })?.inner?.kind, dots = [[0, 0], [-0.9, 0], [0.9, 0], [0, -0.7], [0, 0.7]].map((dot) => at(...dot));
    const rims = [[-1, -1], [1, -1], [-1, 1], [1, 1]].map((dot) => at(...dot)), [x, y] = [0, 1].map((k) => [Math.min, Math.max].map((most) => most(...rims.map((dot) => dot[k]))));
    return { kind, up: tags.up, x, y, middle: dots[0], high: at(0, 1)[1] - at(0, -1)[1], found: [...dots.map((dot) => found(dot, "mouse")), ...[-1, 1].map((p) => found(at(p, 0, 3), "touch"))], room: [-22, 22].every((more) => found([dots[0][0], dots[0][1] + more], "touch")), hidden: up.some((all) => dots.some((dot) => around(all, dot))) };
  });
  const spots = Object.fromEntries(things.filter((thing) => thing.box).map((thing) => [thing.kind, spot(thing.box[0], thing.box[4], thing.box[1])]));
  return { at: document.body.dataset.at, said: document.getElementById("said").textContent, kind: one?.kind, read, names, spots, angle, zoom, turn, to: wide.to, over: over?.kind, lid, middle: main && spot(0, 0.65, 0), error: bench.renderer.getContext().getError() };
};
const says = ([name, text], kind) => `${name}${kind === "helper" ? " 1" : ""}. ${text}.`;

async function visit(browser, name, width, height, phone) {
  const page = await open(browser, width, height, { reducedMotion: "reduce", quiet, ...phone && { hasTouch: true, isMobile: true, deviceScaleFactor: 2 } });
  await start(page, name, `${home}chip/`, "die.bin");
  const check = (good, text) => good || fault(`${name} ${text}`);
  if (!(await page.evaluate(() => document.getElementById("scene").bench))) return fault(`${name} has no 3D`);
  await measure(page, name);
  // all words must be up, inside our window, on our board, and nothing may stand before one
  let [wide, high] = [width, height];
  const words = (now, what) => {
    check(!now.error, `has a graphics error ${now.error} with ${what}`);
    for (const { text, shown, x, y, off, hidden } of now.read) {
      const word = `"${text.replace("\n", " ")}" of ${what}`;
      check(shown, `does not show ${word}`);
      check(x[0] >= 0 && x[1] <= wide && y[0] >= 50 && y[1] <= high - (what === "board" ? 0 : Math.min(72, high * 0.15)), `cuts ${word}, ${[...x, ...y].map(Math.round)}`);
      check(!off, `has ${word} beside our board`);
      check(!hidden.length, `hides ${word} behind ${hidden}`);
    }
  };
  // in our open chip each part has its name up, large enough for a finger and never below another thing
  const tags = (now, what) => {
    check(now.names.length === NAMED.length, `has ${now.names.length} names in our open chip with ${what}`);
    for (const { kind, up, x, y, high: tall, found, room, hidden } of now.names) {
      check(up === 1, `has "${kind}" only ${up} up with ${what}`);
      check(x[0] >= 0 && x[1] <= wide && y[0] >= 40 && y[1] <= high - Math.min(72, high * 0.15), `cuts "${kind}" with ${what}, ${[...x, ...y].map(Math.round)}`);
      check(tall >= 18, `has "${kind}" only ${tall.toFixed(1)} pixels high with ${what}`);
      check(found.every((one) => one === kind), `finds ${found} on "${kind}" with ${what}`);
      check(room, `leaves a finger too little room on "${kind}" with ${what}`);
      check(!hidden, `hides "${kind}" behind a part which came up with ${what}`);
    }
  };
  const press = (at) => (phone ? page.touchscreen.tap(...at) : page.mouse.click(...at)), now = () => page.evaluate(look);
  const first = await now();
  check(first.at === "chip" && first.lid === 1, `starts at ${first.at} with a lid at ${first.lid}`);
  await shoot(page, `inspect-${name}-home`, false);
  words(first, "chip");
  tags(first, "chip");
  // a touch on a name chooses its part, and once more lets go
  for (const { kind, middle } of first.names) {
    await press(middle);
    const at = await now();
    check(at.said === says(INSIDE[kind]), `says "${at.said}" after a touch on "${kind}"`);
    words(at, kind);
    tags(at, kind);
    await press(middle);
    check((await now()).said === says(THINGS.chip), `does not let go of "${kind}"`);
  }
  await page.click("#back");
  const whole = await now();
  check(whole.at === "board" && !whole.lid, `goes to ${whole.at} with a lid at ${whole.lid}, not to our whole board`);
  words(whole, "board");
  await shoot(page, `inspect-${name}-board`, false);
  await page.click("#next");
  check((await now()).kind === "chip", "has no way back to our chip");
  await page.click("#back");

  // our chip opens below a hand, then one button goes through all it holds and through a part of each other kind
  await press(whole.middle);
  for (const [i, kind] of KINDS.entries()) {
    if (i) await page.click("#next");
    const at = await now(), inner = INSIDE[kind];
    check(at.kind === (inner ? "chip" : kind) && at.said === says(inner ?? THINGS[kind], kind), `chose ${at.kind} with "${at.said}", not ${kind}`);
    check(at.at === (i && !inner ? "part" : "chip"), `is at ${at.at} with ${kind}`);
    words(at, kind);
    if (["chip", "tape", "helper", "pad", "memory", "resistor", "inputs"].includes(kind)) await shoot(page, `inspect-${name}-${kind}`, false);
  }
  await page.click("#back");
  check((await now()).at === "board", "does not go back to our board");
  // keys go through our list, a part lights up as keys come to its name
  for (const kind of ["usb", "legs"]) {
    await page.focus(`[data-kind=${kind}]`);
    check((await now()).over === (INSIDE[kind] ? "chip" : kind), "marks nothing for keys");
    await page.keyboard.press("Enter");
    const at = await now();
    check(at.said === says(INSIDE[kind] ?? THINGS[kind], kind), `says "${at.said}" for ${kind}`);
  }
  await page.keyboard.press("Escape");
  const out = await now();
  check(out.at === "chip" && out.said === says(THINGS.chip), `goes from legs to ${out.at} with "${out.said}", not to our open chip`);
  await page.keyboard.press("Escape");
  check((await now()).at === "board", "stays at our chip after Escape");

  if (phone) {
    const hand = await page.context().newCDPSession(page), fingers = (type, all) => hand.send("Input.dispatchTouchEvent", { type, touchPoints: all.map(([x, y], id) => ({ x, y, id })) });
    const [mx, my] = [width / 2, height / 2];
    await fingers("touchStart", [[mx - 50, my], [mx + 50, my]]);
    for (const far of [60, 80, 100]) await fingers("touchMove", [[mx - far, my], [mx + far, my]]);
    await fingers("touchEnd", []);
    check(Math.abs((await now()).zoom - 0.5) < 0.02, "does not come closer with two fingers");
  } else {
    // a part below a mouse comes up, a wheel comes closer to it and a pull turns our board
    await page.mouse.move(...whole.spots.memory);
    const over = await now();
    check(over.over === "memory", `marks ${over.over} below a mouse, not memory`);
    await page.mouse.wheel(0, -500);
    const near = await now();
    check(near.zoom < 0.5 && near.to[0] < -1, `goes to ${near.to.map((v) => v.toFixed(1))} at ${near.zoom.toFixed(2)} with a wheel`);
    await page.mouse.wheel(0, 2000);
    await page.mouse.move(width * 0.5, height * 0.9);
    await page.mouse.down();
    await page.mouse.move(width * 0.7, height * 0.9, { steps: 4 });
    await page.mouse.up();
    const turned = await now();
    check(Math.abs(turned.turn) > 0.3, `turned only ${turned.turn.toFixed(2)}`);
    check(turned.at === "board", "takes a pull for a touch");
    // and a floating part turns below a hand
    await press(turned.spots.memory);
    const up = await now(), [x, y] = [width * 0.5, height * 0.4];
    check(up.kind === "memory", `chose ${up.kind} on a turned board, not memory`);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 120, y, { steps: 4 });
    await page.mouse.up();
    check(Math.abs((await now()).angle - up.angle) > 0.5, "does not turn a part below a hand");
    await page.keyboard.press("Escape");
  }

  // down into our real layout and up again
  await press((await now()).middle);
  await page.click("#dive");
  await page.waitForSelector("[data-at=map]", { state: "attached", timeout: 180000 }).catch(() => fault(`${name} does not go down into our chip`));
  const deep = await page.evaluate(async () => {
    const { view, silicon } = document.getElementById("map");
    while (view.high !== view.aim.high || !silicon.lit.length) await new Promise((go) => setTimeout(go, 50));
    return { high: view.high, net: silicon.lit.some((one) => one.on), error: silicon.gl.getError(), rest: document.getElementById("scene").bench.next };
  });
  check(deep.high < 250 && deep.net && !deep.error, `is ${deep.high.toFixed(0)} um high in our layout with light ${deep.net} and error ${deep.error}`);
  check(!deep.rest, "still draws our board below our layout");
  await shoot(page, `inspect-${name}-map`, false);
  await page.click("#back");
  await page.waitForSelector("[data-at=chip]", { state: "attached", timeout: 60000 }).catch(() => fault(`${name} does not come up from our layout`));
  words(await now(), "chip after our layout");
  await page.keyboard.press("Escape");
  check((await now()).at === "board", "does not go home from our chip");
  // a phone held sideways has room for all words too
  if (phone) {
    [wide, high] = [height, width];
    await page.setViewportSize({ width: wide, height: high });
    await page.waitForFunction(() => !document.getElementById("scene").bench.tall);
    words(await now(), "board");
    for (const kind of KINDS) {
      await page.evaluate((kind) => document.getElementById("scene").bench.pick(kind), kind);
      const at = await now();
      words(at, kind);
      if (at.kind === "chip") tags(at, kind);
      if (kind === "inputs") await shoot(page, "inspect-sideways-inputs", false);
    }
  }
  console.log(`${name} went through ${KINDS.length} kinds of parts`);
  await page.close();
}

// with motion our page goes to our open chip, on our whole board a ripple runs through all parts, a part comes up, our lid leaves and all of it lands again
async function move(browser) {
  const page = await open(browser, 640, 400, { quiet }), check = (good, text) => good || fault(`moving page ${text}`);
  await page.goto(`${home}chip/`);
  await page.waitForFunction(() => document.getElementById("scene").bench?.shut === false, null, { timeout: 180000 });
  // a slow computer like one of GitHub gets a calm page, any other one moves by itself
  const [calm, was] = await page.evaluate(() => { const { bench } = document.getElementById("scene"); return [bench.calm, bench.clock]; });
  if (!calm) await page.waitForFunction((was) => document.getElementById("scene").bench.clock > was, was, { timeout: 60000 }).catch(() => fault("moving page stands still"));
  // from here time runs by hand, so all of this moves on a slow computer too
  const got = await page.evaluate(() => {
    const { bench } = document.getElementById("scene"), run = (seconds, see = () => 0) => {
      let most = 0;
      for (let t = 0; t < seconds; t += 1 / 30) {
        bench.spread += 1 / 30;
        bench.look(1 / 30);
        bench.act(1 / 30);
        most = Math.max(most, see());
      }
      return most;
    };
    cancelAnimationFrame(bench.next);
    bench.next = 1;
    bench.spread = 0; // our board is dark, and nobody touches it
    bench.calm = false;
    Object.assign(bench, { pose: null, hasty: false });
    run(1);
    const far = bench.far;
    run(1.6);
    const start = { far, near: bench.far, lid: bench.lid, name: bench.words[bench.set][0].mesh.visible };
    // nobody touches our open chip, so one named part after another lights up, then a chosen memory comes up and goes back down
    const { tags, rises } = bench, seen = new Set(), warm = () => { tags.warm.value.forEach((v, i) => v > 0.8 && seen.add(i)); return tags.up; };
    const stood = run(9, warm), was = seen.size, block = (kind) => rises[bench.blocks.find((one) => one.kind === kind).i];
    bench.pick("program");
    run(1);
    const rise = [block("program").at, block("tape").at];
    bench.pick("tape");
    run(1);
    rise.push(block("program").at, block("tape").at);
    seen.clear();
    run(9, warm);
    const inner = { stood, was, rise, after: seen.size };
    bench.leave();
    const title = run(1, () => Number(bench.title[0].mesh.visible)), wave = run(8, () => Math.max(...bench.things.map((thing) => thing.wave ?? 0)));
    bench.pick("memory");
    const [memory] = [bench.one], up = run(2, () => memory.rise.at), name = bench.words[bench.set][0].mesh.visible, shut = bench.lid;
    const gone = !tags.group.visible;
    bench.pick("chip");
    run(2);
    return { start, inner, gone, title, wave, up, name, shut, lid: bench.lid, left: memory.rise.at };
  });
  check(got.start.far > 25 && got.start.near < 20 && got.start.lid === 1 && got.start.name, `goes from ${got.start.far.toFixed(1)} to ${got.start.near.toFixed(1)} with a lid at ${got.start.lid} and a name ${got.start.name}`);
  check(got.inner.stood === 1 && got.inner.was === NAMED.length, `lights ${got.inner.was} parts of our open chip by itself with names ${got.inner.stood} up`);
  check(String(got.inner.rise.map(Math.round)) === "1,0,0,1", `has its memories at ${got.inner.rise} after two touches`);
  check(got.inner.after === 1, `lights ${got.inner.after} parts by itself after a touch`);
  check(got.gone, "keeps names of our open chip above a closed one");
  check(got.title, "never says what to do");
  check(got.wave > 0.9, `has a ripple only ${got.wave} high`);
  check(got.up > 0.99 && got.name, `lifts a part to ${got.up} with its name ${got.name}`);
  check(!got.shut && got.lid === 1, `has its lid at ${got.shut}, then at ${got.lid} over an open chip`);
  check(!got.left, `leaves a part at ${got.left}`);
  await page.close();
}

// safari looks for "./stage.js" beside a page in a folder, where nothing lies, and all other browsers at its base
if (/import\("\.\//.test(await (await fetch(`${home}chip/`)).text())) fault("inspect page names a script safari does not find");
const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([visit(browser, "wide", 1280, 760), visit(browser, "phone", 390, 844, true), move(browser)]);
await browser.close();
end("inspect page works");
