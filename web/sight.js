// what our camera sees, so nothing else has to be drawn
import * as THREE from "three";

const side = new THREE.Plane(), back = new THREE.Matrix4();

// six sides of a camera's view, a little wider than its picture, since a line is wider than its middle
export function sight({ projectionMatrix, matrixWorldInverse }) {
  return new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().makeScale(0.99, 0.99, 1).multiply(projectionMatrix).multiply(matrixWorldInverse));
}

// what is in view of a flat layer on one object, between two heights, boxes on it count in steps of x and y
export class Layer {
  // for each side of our view how fast it nears along x and y, then how far its nearest and its farthest height are inside
  list = new Float64Array(24);

  aim(view, object, low, high, x = 1, y = 1) {
    back.copy(object.matrixWorld).invert();
    for (const [i, plane] of view.planes.entries()) {
      const { normal, constant } = side.copy(plane).applyMatrix4(back), [a, b] = [low, high].map((v) => constant + normal.z * v);
      this.list.set([normal.x * x, normal.y * y, Math.max(a, b), Math.min(a, b)], i * 4);
    }
    return this;
  }

  // -1 for a box out of view, else a bit for each side of our view that cuts it, so 0 is wholly in view, and only these sides matter to what is inside
  box(x0, y0, x1, y1, sides = 63) {
    const { list } = this;
    let cut = 0;
    for (let i = 0, bit = 1; bit <= sides; i += 4, bit <<= 1) {
      if (!(sides & bit)) continue;
      const a = list[i], b = list[i + 1];
      if (a * (a > 0 ? x1 : x0) + b * (b > 0 ? y1 : y0) + list[i + 2] < 0) return -1;
      if (a * (a > 0 ? x0 : x1) + b * (b > 0 ? y0 : y1) + list[i + 3] < 0) cut |= bit;
    }
    return cut;
  }
}

// balls of one object which are at least partly in view
export function sees(view, object) {
  back.copy(object.matrixWorld).invert();
  const sides = view.planes.map((plane) => plane.clone().applyMatrix4(back));
  return ({ center, radius }) => sides.every((plane) => plane.distanceToPoint(center) >= -radius);
}
