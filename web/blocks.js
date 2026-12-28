// solid blocks of light, they stand in our chip among real wires
import * as THREE from "three";

export class Blocks {
  constructor(group, most) {
    const shape = this.shape = new THREE.InstancedBufferGeometry().copy(new THREE.BoxGeometry(1, 1, 1).toNonIndexed());
    this.spots = new THREE.InstancedBufferAttribute(new Float32Array(most * 4), 4);
    this.lit = new THREE.InstancedBufferAttribute(new Float32Array(most), 1);
    shape.setAttribute("spot", this.spots);
    shape.setAttribute("lit", this.lit);
    shape.instanceCount = 0;
    this.grow = { value: 0 };
    this.mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
      uniforms: { grow: this.grow },
      vertexShader: `attribute vec4 spot; attribute float lit; uniform float grow; varying vec3 vInk;
        void main() {
          float face = normal.y < -0.5 ? 1.0 : normal.z > 0.5 ? 0.4 : 0.16; // its front, its top and its sides
          vInk = mix(vec3(0.07, 0.05, 0.022), vec3(4.4, 2.3, 0.55), lit) * face;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(spot.xyz + position * spot.w * grow, 1.0);
        }`,
      fragmentShader: "varying vec3 vInk; void main() { gl_FragColor = vec4(vInk, 1.0); }",
    }));
    this.mesh.frustumCulled = this.mesh.visible = false;
    this.mesh.renderOrder = -4;
    group.add(this.mesh);
  }

  // each block with its middle, its size and its light from 0 to 1
  write(blocks) {
    blocks.forEach(({ x, y, z, size, lit }, i) => {
      this.spots.setXYZW(i, x, y, z, size);
      this.lit.setX(i, lit);
    });
    this.shape.instanceCount = blocks.length;
    this.spots.needsUpdate = this.lit.needsUpdate = true;
  }

  show(grow) {
    this.grow.value = grow;
    this.mesh.visible = grow > 0.01;
  }
}
