// our bare chip on a heap of rice, all at true scale, for our about page
// runs inside our page once a stage stands there, and gives back what puts all as before
export function rice(stage) {
  const { scene, die: { group: die, deep, light } } = stage, { fog } = scene, sun = scene.children.find((o) => o.isDirectionalLight), eye = sun.shadow.camera;
  const mm = 3.4 / 1.724; // our die is 1.724 mm long and 3.4 units here
  const hidden = [], heap = [];
  const was = [fog.near, fog.far, light.dim.value, light.rise.value, eye.right, eye.top];
  const set = (near, far, dim, rise, right, top) => {
    Object.assign(fog, { near, far });
    light.dim.value = dim;
    light.rise.value = rise;
    Object.assign(eye, { left: -right, right, top, bottom: -top }).updateProjectionMatrix();
  };
  const hide = (from) => {
    for (const o of from.children) {
      if (o.isLight || o === die || !o.visible) continue;
      if (o.getObjectById(die.id)) hide(o);
      else hidden.push(o);
    }
  };
  hide(scene);
  for (const o of hidden) o.visible = false;

  // our page keeps three.js to itself, so its classes come from a shape in our scene
  let like;
  scene.traverse((o) => { if (o.isMesh && !o.isInstancedMesh && o.geometry.type === "BufferGeometry" && o.material.isMeshStandardMaterial) like ??= o; });
  const { geometry: { constructor: Shape, attributes: { position: { constructor: List } } }, material: { constructor: Material }, constructor: Mesh } = like, all = new die.constructor();
  const shape = (at, index, tint) => {
    const one = new Shape();
    one.setAttribute("position", new List(new Float32Array(at), 3));
    if (tint) one.setAttribute("color", new List(new Float32Array(tint), 3));
    if (index) one.setIndex(index);
    one.computeVertexNormals();
    return one;
  };
  const add = (form, look) => {
    const mesh = new Mesh(form, look);
    mesh.castShadow = mesh.receiveShadow = true;
    all.add(mesh);
    return mesh;
  };

  // a grain, 6.6 mm long, has a round end and one with a notch, shallow furrows and a white middle
  const [long, high, wide] = [3.3, 0.76, 0.92].map((half) => half * mm), N = 72, at = [], tint = [], index = [];
  const thick = (u) => u < 0 ? (1 - (-u) ** 3.4) ** 0.5 : (1 - u ** 2.7) ** 0.56;
  const step = (a, b, x) => { const f = Math.min(1, Math.max(0, (x - a) / (b - a))); return f * f * (3 - 2 * f); };
  for (let i = 0; i <= N; i++) {
    const u = -Math.cos(i / N * Math.PI);
    for (let j = 0; j < N; j++) {
      const v = j / N * Math.PI * 2, side = Math.cos(v), n = i * N + j, m = i * N + (j + 1) % N;
      const furrow = 1 - 0.035 * Math.exp(-((Math.sin(v * 2 + 0.5) / 0.22) ** 2)), notch = 1 - 0.5 * step(-0.72, -0.98, u) * Math.max(0, side);
      const r = thick(u) * furrow * notch, white = 0.58 + 0.2 * step(1, 0.35, Math.abs(u + 0.1)) * (0.75 + 0.25 * Math.sin(v * 3 + u * 2));
      at.push(u * long, Math.sin(v) * r * high, (side * r + 0.13 * u * u) * wide);
      tint.push(white, white * 0.98, white * 0.93);
      if (i < N) index.push(n, n + N, m, m, n + N, m + N);
    }
  }
  const grain = shape(at, index, tint), pearls = ["#ffffff", "#f4f0e6", "#fdf6e6", "#e8e9e4"].map((color) => {
    const pearl = new Material({ color, vertexColors: true, roughness: 0.33 });
    // some light goes through a grain
    pearl.onBeforeCompile = (s) => {
      s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        totalEmissiveRadiance += diffuseColor.rgb * vec3(1.0, 0.9, 0.7) * (0.05 + 0.3 * pow(1.0 - saturate(dot(normal, normalize(vViewPosition))), 2.0));`);
    };
    return pearl;
  });
  add(grain, pearls[0]);
  scene.add(all);
  return () => {
    scene.remove(all);
    set(...was);
    for (const o of hidden) o.visible = true;
  };
}
