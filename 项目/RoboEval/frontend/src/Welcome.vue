<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
const hero = ref<HTMLElement>(),
  image = ref<HTMLImageElement>(),
  dot = ref<HTMLElement>(),
  wave = ref<SVGPathElement>();
let frame = 0;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
function draw(t = 0) {
  cancelAnimationFrame(frame);
  if (!hero.value || !image.value || !dot.value) return;
  const c = hero.value.getBoundingClientRect(),
    i = image.value.getBoundingClientRect(),
    d = dot.value.getBoundingClientRect();
  const x = d.right - c.left + 4,
    y = d.bottom - c.top - d.height * 0.21;
  const a = i.left - c.left + i.width * 0.452,
    b = i.top - c.top + i.height * 0.388;
  wave.value?.setAttribute(
    "d",
    "M" +
      Array.from({ length: 121 }, (_, k) => {
        const u = k / 120;
        return [
          x + (a - x) * u,
          y +
            (b - y) * u +
            Math.sin(Math.PI * u) ** 2 *
              10 *
              Math.sin(u * Math.PI * 5 - t * 0.0014),
        ];
      }).join(" L"),
  );
  if (!reduced.matches) frame = requestAnimationFrame(draw);
}
const observer = new ResizeObserver(() => draw());
onMounted(() => {
  observer.observe(hero.value!);
  reduced.addEventListener("change", redraw);
});
function redraw() {
  draw();
}
onUnmounted(() => {
  observer.disconnect();
  cancelAnimationFrame(frame);
  reduced.removeEventListener("change", redraw);
});
</script>
<template>
  <main ref="hero" class="hero">
    <img
      ref="image"
      src="/flight.png"
      alt="振翅蜻蜓研究手稿"
      @load="draw()"
    /><svg class="wave"><path ref="wave" /></svg>
    <div>
      <small>ROBOTICS　 /　 RESEARCH PLATFORM</small>
      <h1>RoboEval<span ref="dot">.</span></h1>
      <h2>具身智能训练与评测平台</h2>
      <p>蜻蜓系列　 /　 DRAGONFLY　—　04</p>
      <RouterLink class="primary" to="/projects">进入工作空间　　 ↗</RouterLink>
    </div>
    <small class="plate">FIG. 04　 /　 ODONATA　　振翅研究</small>
  </main>
</template>
