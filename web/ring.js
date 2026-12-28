// a gold line of light on our board, it goes around whatever is chosen there
import * as THREE from "three";
import { clamp } from "./shots.js";

const RISE = 0.1; // seconds to come and to go
const GLOW = 0.7; // how far its light reaches

export class Ring {
  // high is where it lies, and a small size makes its line and its light finer
  constructor(scene, high = 0.01, size = 1) {
    Object.assign(this, { high, size, half: { value: new THREE.Vector2(1, 1) }, power: { value: 0 } });
    const shape = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2), material = new THREE.ShaderMaterial({
      uniforms: { half_: this.half, power: this.power, size: { value: size } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `uniform vec2 half_; uniform float size; varying vec2 at;
        void main() { at = position.xz * (half_ + ${GLOW} * size); gl_Position = projectionMatrix * modelViewMatrix * vec4(at.x, 0.0, at.y, 1.0); }`,
      fragmentShader: `uniform vec2 half_; uniform float power, size; varying vec2 at;
        void main() {
          float r = min(0.14 * size, min(half_.x, half_.y));
          vec2 q = abs(at) - half_ + r;
          float far = abs(length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r) / size, soft = fwidth(far);
          float line = 1.0 - smoothstep(0.022, 0.022 + soft * 1.5, far), light = pow(max(0.0, 1.0 - far / ${GLOW}), 3.0);
          gl_FragColor = vec4(vec3(1.0, 0.56, 0.13) * (line * 2.6 + light * 0.42) * power, 1.0);
        }`,
    });
    this.mesh = new THREE.Mesh(shape, material);
    this.mesh.renderOrder = 1;
    this.mesh.visible = false;
    scene.add(this.mesh);
  }

  // box holds a middle and a size seen from above, none lets our ring go
  act(dt, box, rim) {
    if (box) {
      const [x, z, w, d] = box;
      this.mesh.position.set(x, this.high, z);
      this.half.value.set(w / 2 + rim, d / 2 + rim);
      this.mesh.geometry.boundingSphere ??= new THREE.Sphere();
      this.mesh.geometry.boundingSphere.radius = Math.hypot(w, d) / 2 + GLOW * this.size * 2;
    }
    this.power.value = clamp(this.power.value + (box ? dt : -dt) / RISE);
    this.mesh.visible = this.power.value > 0;
  }
}
