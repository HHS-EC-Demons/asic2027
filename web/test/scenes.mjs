// draws pictures for our about page from our own 3D scenes, without words and each seen from a place of its own
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { SITE, end, fault, home, launch, open } from "./site.mjs";

// what our camera looks at, how far away, turned and raised, how open its lens is, if our lid is off and which part of our story runs
const RICE = { to: [0.75, 0.2, 3.1], eye: [20, -15, 48], fov: 30, blur: 0.5, lid: 1, moment: "guess", rice: true };
const PICTURES = {
  "about.jpg": { ...RICE, to: [1.5, 0.2, 3], eye: [21, -15, 48], w: 1200, h: 630 }, // for shared links
  "about-rice.webp": RICE,
  "about-wires.webp": { to: [-6.3, 0.3, 0.5], eye: [14.5, -27, 37], fov: 30, blur: 1, lid: 0, moment: "end" },
  "about-guesses.webp": { to: [0, 0.42, 0.02], eye: [4.1, -24, 36], fov: 32, blur: 0.7, lid: 1, moment: "guess" },
  "about-board.webp": { to: [-1.4, 0, 0.7], eye: [27, -18, 38], fov: 38, blur: 0.8, lid: 0, moment: "end" },
};

function draw({ type, w = 1440, h = 960, to, eye: [far, turn, up], fov, blur, lid, moment, rice }) {
  const { stage } = document.getElementById("scene"), { renderer, lens, camera, scene, words, signs, story: { end, rounds } } = stage, { from: start, full, to: over } = rounds.at(-1);
  const [a, b] = [turn, up].map((v) => v * Math.PI / 180), flat = Math.cos(b) * far;
  const from = [to[0] + Math.sin(a) * flat, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * flat];
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  lens.resize(w, h);
  camera.aspect = w / h;
  words.act = () => { for (const { mesh, shade } of words.all.flat()) mesh.visible = shade.visible = false; };
  Object.assign(stage, { scroll: 0, pose: null, part: 1, goal: () => ({ to, from, fov, blur, lid }), t: moment === "end" ? end - 0.4 : full + (over - start) * 0.03 }); // twelve full signs, none has dropped out yet
  stage.look(0);
  stage.act(0);
  const grain = rice && lay();
  if (grain) signs.open.value = 0;
  renderer.shadowMap.needsUpdate = true;
  lens.render(scene, camera, { focus: far, open: blur, shine: 0.55 });
  if (grain) scene.remove(grain);
  const small = Object.assign(document.createElement("canvas"), { width: 800, height: 800 * h / w | 0 }), c = small.getContext("2d");
  c.imageSmoothingQuality = "high";
  c.drawImage(stage.canvas, 0, 0, small.width, small.height);
  return [stage.canvas, small].map((view) => view.toDataURL(type, 0.76).split(",")[1]);

  // a grain of rice at true scale, 6 mm long beside our die of 1.724 mm, which is 3.4 units wide here
  function lay() {
    let like;
    scene.traverse((o) => { if (o.isMesh && !o.isInstancedMesh && o.geometry.type === "BufferGeometry" && o.material.isMeshStandardMaterial) like ??= o; });
    const { geometry: { constructor: Shape, attributes: { position: { constructor: List } } }, material: { constructor: Material }, constructor: Mesh } = like;
    const [long, wide, high] = [3, 0.88, 0.74].map((mm) => mm * 3.4 / 1.724), N = 64, M = 40, at = [], index = [];
    for (let i = 0; i <= N; i++) {
      const u = i / N * Math.PI, thick = Math.sin(u) ** 0.92;
      for (let j = 0; j <= M; j++) {
        const v = j / M * Math.PI * 2, r = thick * (1 + 0.022 * Math.cos(v * 6)), n = i * (M + 1) + j; // with shallow furrows
        at.push(-Math.cos(u) * long, Math.sin(v) * r * high, (Math.cos(v) * r + 0.12 * Math.cos(u) ** 2) * wide);
        if (i < N && j < M) index.push(n, n + M + 1, n + 1, n + 1, n + M + 1, n + M + 2);
      }
    }
    const shape = new Shape();
    shape.setAttribute("position", new List(new Float32Array(at), 3));
    shape.setIndex(index);
    shape.computeVertexNormals();
    const mesh = new Mesh(shape, new Material({ color: "#fff8ea", roughness: 0.36, emissive: "#5a5140", emissiveIntensity: 0.5 }));
    mesh.position.set(1.5, high * 0.97, 6.85);
    mesh.rotation.y = 0.1;
    mesh.castShadow = mesh.receiveShadow = true;
    scene.add(mesh);
    return mesh;
  }
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const page = await open(browser, 1280, 800, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
await page.goto(`${home}?device=uart`);
const ready = () => { const { stage } = document.getElementById("scene"); return stage?.shut === false && Boolean(stage.story); };
await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault("no 3D view"));
for (const [name, how] of Object.entries(PICTURES)) {
  const webp = name.endsWith("webp"), files = (await page.evaluate(draw, { type: webp ? "image/webp" : "image/jpeg", ...how })).map((text) => Buffer.from(text, "base64"));
  writeFileSync(join(SITE, name), files[0]);
  if (webp) writeFileSync(join(SITE, name.replace(".", "-800.")), files[1]);
  console.log(`${name} has ${files[0].length} bytes, 800 dots wide ${files[1].length}`);
}
await browser.close();
end("pictures are drawn");
