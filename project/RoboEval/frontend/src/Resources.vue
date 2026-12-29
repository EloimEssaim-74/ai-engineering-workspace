<script setup lang="ts">
import { useLab } from "./store";
const lab = useLab();
</script>
<template>
  <main class="page">
    <small>03　/　RESOURCES</small>
    <h2>资源配置</h2>
    <p>工作台预设 · 未检测硬件或验证模型</p>
    <dl>
      <template
        v-for="(value, key) in {
          具身设备: 'XLeRobot',
          仿真: 'ManiSkill',
          训练算法: lab.spec.algorithm,
          目标设备: lab.spec.device,
          版本: lab.spec.release,
        }"
        :key="key"
        ><dt>{{ key }}</dt>
        <dd>{{ value }}</dd></template
      >
    </dl>
  </main>
</template>
