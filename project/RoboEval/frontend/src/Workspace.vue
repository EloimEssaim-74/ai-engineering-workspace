<script setup lang="ts">
import SceneView from "./SceneView.vue";
import { useLab } from "./store";
const lab = useLab();
</script>
<template>
  <main class="page">
    <small>01　/　WORKSPACE</small>
    <h2>工作空间</h2>
    <div class="archive">
      <div>
        <small>PROJECT　/　01</small>
        <h1>XLeRobot</h1>
        <h3>桌面操作实验</h3>
        <p>ManiSkill　 /　 PPO　 /　 {{ lab.spec.task }}</p>
        <RouterLink class="primary" to="/projects/desktop/workbench"
          >进入工作台　　 ↗</RouterLink
        >
      </div>
      <SceneView :task="lab.spec.task" />
    </div>
    <h3>最近运行</h3>
    <RouterLink v-if="lab.run" to="/projects/desktop/workbench"
      >{{ lab.run.id }}　 ·　 {{ lab.run.status }} →</RouterLink
    >
    <p v-else>{{ lab.error || "暂无运行记录" }}</p>
  </main>
</template>
