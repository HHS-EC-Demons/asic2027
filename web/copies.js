// many copies of one shape, our graphics card gets only those our camera sees
import * as THREE from "three";
import { sees } from "./sight.js";

const spot = new THREE.Object3D();

export class Copies extends THREE.InstancedMesh {
  // each place is x, y, z, turn and size
  constructor(shape, material, places) {
    const n = places.length;
    super(shape, material, n);
    shape.computeBoundingSphere();
    Object.assign(this, { all: n, seen: n, castShadow: true, receiveShadow: true });
    this.balls = places.map(([x, y, z, turn = 0, sx = 1, sy = 1, sz = 1], i) => {
      spot.position.set(x, y, z);
      spot.rotation.set(0, turn, 0);
      spot.scale.set(sx, sy, sz);
      spot.updateMatrix();
      this.setMatrixAt(i, spot.matrix);
      return shape.boundingSphere.clone().applyMatrix4(spot.matrix);
    });
    [this.holds, this.where] = [0, 1].map(() => Uint16Array.from(places.keys())); // which copy a place of our list holds, and where each copy is
    this.computeBoundingSphere();
  }

  setColorAt(i, color) {
    super.setColorAt(this.where[i], color);
  }

  // copies in view move to the front of our list and only these are drawn, a shadow needs all
  see(view, all) {
    const { holds, balls } = this, seen = sees(view, this), on = (k) => seen(balls[holds[k]]);
    let a = 0, b = this.all - 1;
    for (;;) {
      while (a <= b && on(a)) a++;
      while (a <= b && !on(b)) b--;
      if (a > b) break;
      this.swap(a++, b--);
    }
    this.count = this.seen = a;
    this.visible = all || a > 0;
  }

  swap(a, b) {
    const { holds, where } = this;
    [holds[a], holds[b]] = [holds[b], holds[a]];
    [where[holds[a]], where[holds[b]]] = [a, b];
    for (const list of [this.instanceMatrix, this.instanceColor]) {
      if (!list) continue;
      const { array, itemSize: n } = list, was = array.slice(a * n, a * n + n);
      array.copyWithin(a * n, b * n, b * n + n);
      array.set(was, b * n);
      list.needsUpdate = true;
    }
  }

  // our lamp sees all of these, so a shadow falls from copies out of view as well
  onBeforeShadow() {
    this.count = this.all;
  }

  onAfterShadow() {
    this.count = this.seen;
  }
}
