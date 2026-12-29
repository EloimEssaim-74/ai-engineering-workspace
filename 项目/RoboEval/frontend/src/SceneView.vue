<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
const props = defineProps<{ task: string }>();
const host = ref<HTMLDivElement>(),
  failed = ref(false);
let reset = () => {},
  dispose = () => {};
onMounted(() => {
  const el = host.value!;
  let renderer: T.WebGLRenderer;
  try {
    renderer = new T.WebGLRenderer({ antialias: true });
  } catch {
    failed.value = true;
    return;
  }
  el.append(renderer.domElement);
  const world = new T.Scene(),
    camera = new T.PerspectiveCamera(33, 1, 0.05, 80);
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  world.background = new T.Color(0xedf4f8);
  world.add(new T.HemisphereLight(0xffffff, 0xa4b7d0, 2));
  const sun = new T.DirectionalLight(0xfffafa, 2.4);
  sun.position.set(3, 7, 4);
  world.add(sun);
  function mesh(
    g: T.BufferGeometry,
    color: number,
    x: number,
    y: number,
    z: number,
  ) {
    const m = new T.Mesh(
      g,
      new T.MeshStandardMaterial({ color, roughness: 0.48, metalness: 0.18 }),
    );
    m.position.set(x, y, z);
    world.add(m);
    return m;
  }
  const dark = 0x26384b,
    white = 0xe0e9f1;
  function box(
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    d: number,
    c: number,
  ) {
    return mesh(new T.BoxGeometry(w, h, d), c, x, y, z);
  }
  box(0, -0.11, 0.45, 5.8, 0.2, 3.6, 0x94aab7);
  const grid = new T.GridHelper(12, 24, 0xaabcca, 0xc7d4df);
  grid.position.y = -0.3;
  world.add(grid);
  for (const sign of [-1, 1]) {
    const points = [
      new T.Vector3(1.6 * sign, 0.2, -0.6),
      new T.Vector3(1.92 * sign, 1.85, -0.4),
      new T.Vector3(0.88 * sign, 1.38, 0.4),
      new T.Vector3(0.65 * sign, 0.87, 0.84),
    ];
    points.forEach((p, j) => {
      mesh(new T.SphereGeometry(0.215, 28, 20), dark, p.x, p.y, p.z);
      const prev = points[j - 1];
      if (!prev) return;
      const arm = mesh(
        new T.CylinderGeometry(0.155, 0.195, p.distanceTo(prev), 28),
        white,
        0,
        0,
        0,
      );
      arm.position.lerpVectors(prev, p, 0.5);
      arm.quaternion.setFromUnitVectors(
        new T.Vector3(0, 1, 0),
        p.clone().sub(prev).normalize(),
      );
    });
    for (const offset of [-0.13, 0.13])
      box(0.65 * sign + offset, 0.59, 0.84, 0.065, 0.37, 0.09, dark);
  }
  box(0, 1, -1, 0.1, 2, 0.1, dark);
  box(0, 2, -1, 0.64, 0.26, 0.2, white);
  for (const x of [-0.17, 0.17]) box(x, 2, -0.89, 0.14, 0.14, 0.04, dark);
  const cube = box(0.48, 0.18, 0.85, 0.35, 0.35, 0.35, 0x1953af);
  const target = mesh(
    new T.TorusGeometry(0.28, 0.023, 12, 60),
    0x008f99,
    -0.53,
    0.05,
    0.9,
  );
  target.rotation.x = Math.PI / 2;
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.minDistance = 4;
  controls.maxDistance = 15;
  controls.maxPolarAngle = Math.PI / 2;
  const draw = () => renderer.render(world, camera);
  controls.addEventListener("change", draw);
  reset = () => {
    camera.position.set(2.4, 4.3, 8);
    controls.target.set(0, 0.78, 0.2);
    controls.update();
    draw();
  };
  const refresh = () => {
    cube.visible = props.task === "push";
    target.position.y = cube.visible ? 0.04 : 0.39;
    draw();
  };
  watch(() => props.task, refresh);
  const observer = new ResizeObserver(() => {
    if (!el.clientHeight) return;
    renderer.setSize(el.clientWidth, el.clientHeight);
    camera.aspect = el.clientWidth / el.clientHeight;
    camera.updateProjectionMatrix();
    draw();
  });
  observer.observe(el);
  reset();
  refresh();
  dispose = () => {
    observer.disconnect();
    controls.dispose();
    world.traverse((m) => {
      if (m instanceof T.Mesh || m instanceof T.GridHelper) {
        m.geometry.dispose();
        m.material.dispose();
      }
    });
    renderer.dispose();
  };
});
onUnmounted(() => dispose());
</script>
<template>
  <div ref="host" class="scene">
    <small>示意模型 · 非实时仿真</small
    ><button v-if="!failed" @click="reset()">重置视角</button>
    <p v-else>WebGL 不可用，仍可操作实验。</p>
  </div>
</template>
