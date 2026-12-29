<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from "vue";
import { init, type ECharts } from "echarts/core";
import * as charts from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useLab } from "./store";
charts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);
const el = ref<HTMLDivElement>(),
  lab = useLab();
let chart: ECharts;
function draw() {
  chart.setOption({
    animation: false,
    grid: { left: 45, right: 38, top: 15, bottom: 30 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value" },
    yAxis: { type: "value" },
    series: [
      {
        type: "line",
        showSymbol: false,
        color: "#006e84",
        data: lab.events
          .filter((e) => e.kind === "metric")
          .map((e) => [e.payload.step, e.payload.reward]),
      },
    ],
  });
}
const observer = new ResizeObserver(() => chart.resize());
onMounted(() => {
  chart = init(el.value!);
  observer.observe(el.value!);
  draw();
});
watch(() => lab.events.length, draw);
onUnmounted(() => {
  observer.disconnect();
  chart.dispose();
});
</script>
<template><div ref="el" class="plot" aria-label="奖励曲线"></div></template>
