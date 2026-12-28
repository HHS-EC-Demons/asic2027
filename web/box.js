// boxes seen from above, three sides are enough, a top and two that face our camera
import * as THREE from "three";

const SIDES = new THREE.Uint16BufferAttribute([0, 1, 2].flatMap((side) => [0, 1, 2, 0, 2, 3].map((i) => side * 4 + i)), 1);

// n copies of one box, a corner holds its place on a side and a number of this side
export function boxes(n = 0) {
  const shape = new THREE.InstancedBufferGeometry(), at = [];
  for (let side = 0; side < 3; side++) {
    for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 1]]) at.push(u, v, side);
  }
  shape.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  shape.setAttribute("normal", new THREE.Float32BufferAttribute(at.map((_, i) => Number(i % 3 === 2)), 3)); // a real one comes from below
  shape.setIndex(SIDES);
  shape.instanceCount = n;
  return shape;
}

// where a corner is in a box one unit wide, and where its side looks to, mid is a middle of this box and eye our camera
export const CORNER = `vec3 corner(vec2 mid, vec2 eye, out vec3 way) {
    vec2 at = position.xy, side = step(mid, eye);
    way = position.z < 0.5 ? vec3(0.0, 0.0, 1.0) : position.z < 1.5 ? vec3(side.x * 2.0 - 1.0, 0.0, 0.0) : vec3(0.0, side.y * 2.0 - 1.0, 0.0);
    return position.z < 0.5 ? vec3(at, 1.0) : position.z < 1.5 ? vec3(side.x, mix(1.0 - at.x, at.x, side.x), at.y) : vec3(mix(at.x, 1.0 - at.x, side.y), side.y, at.y);
  }`;
