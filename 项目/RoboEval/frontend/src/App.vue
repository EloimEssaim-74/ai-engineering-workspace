<script setup lang="ts">
import { mode, useLab } from "./store";
const lab = useLab();
void lab.restore();
</script>
<template>
  <header>
    <RouterLink class="brand" to="/"
      ><svg width="51" height="36" viewBox="-55 -30 110 70">
        <path
          fill="currentColor"
          d="M-2 0L-52 -26L-45 -9L-9 4L-42 9L-49 22L-2 8L0 39L2 8L49 22L42 9L9 4L45 -9L52 -26L2 0L0 -16Z"
        /></svg
      >RoboEval</RouterLink
    >
    <small>LAB 01</small>
    <nav v-if="$route.path !== '/'">
      <RouterLink to="/projects">工作空间</RouterLink
      ><RouterLink to="/projects/desktop/workbench">实验</RouterLink
      ><RouterLink to="/resources">资源</RouterLink>
    </nav>
    <small class="source"
      >{{ mode.toUpperCase() }} ·
      {{ mode === "live" ? "服务模式" : "模拟数据" }}</small
    >
    <RouterLink v-if="lab.active" to="/projects/desktop/workbench"
      >● {{ lab.run?.status }}</RouterLink
    >
  </header>
  <RouterView />
</template>
