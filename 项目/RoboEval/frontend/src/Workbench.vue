<script setup lang="ts">
import { ref, computed } from "vue";
import { mode, useLab } from "./store";
import SceneView from "./SceneView.vue";
import RewardPlot from "./RewardPlot.vue";
const lab = useLab(),
  tab = ref("奖励曲线"),
  fold = ref(false);
const locked = computed(() => lab.busy || lab.active);
const lr = computed({
  get: () => Number(lab.spec.parameters.learning_rate),
  set: (v) => {
    lab.spec.parameters.learning_rate = v;
  },
});
</script>
<template>
  <main>
    <div class="trail">
      <RouterLink to="/projects">桌面操作实验</RouterLink>　/　{{
        lab.spec.task
      }}　·　工作台<button @click="fold = !fold">
        {{ fold ? "展开" : "收起" }}参数
      </button>
    </div>
    <div class="work" :class="{ fold }">
      <form v-show="!fold" @submit.prevent="lab.command">
        <small>TRAINING　/　PPO</small>
        <h3>训练配置</h3>
        <fieldset :disabled="locked">
          <label
            >任务<select
              v-model="lab.spec.task"
              @change="lab.spec.experiment = lab.spec.task + '-01'"
            >
              <option value="reach">Reach · 目标到达</option>
              <option value="push">Push · 物体推动</option>
            </select></label
          >
          <label
            >学习率<input
              v-model.number="lr"
              type="number"
              required
              min="0.000001"
              max="1"
              step="any"
          /></label>
          <label
            >随机种子<input
              v-model.number="lab.spec.seed"
              type="number"
              required
              min="0"
          /></label>
          <label v-if="mode === 'live'"
            >实验 ID<input v-model="lab.spec.experiment" required
          /></label>
          <label v-if="mode === 'live'"
            >批准版本 ID<input v-model="lab.spec.release" required
          /></label>
        </fieldset>
        <p>ManiSkill　/　CUDA:0</p>
        <button
          class="primary"
          :class="{ danger: lab.active }"
          :disabled="lab.busy || lab.run?.status === 'STOPPING'"
        >
          {{
            lab.active ? "停止运行" : mode === "live" ? "提交训练" : "模拟训练"
          }}
        </button>
      </form>
      <section>
        <div class="metrics" role="status">
          <b>{{ lab.run?.status || "READY" }}</b
          >　 STEP {{ lab.latest?.step ?? "—" }}　 REWARD
          {{ lab.latest?.reward ?? "—" }}
        </div>
        <div v-if="lab.error" role="alert">
          {{ lab.error }} <button @click="lab.restore">重新查询</button>
        </div>
        <SceneView :task="lab.spec.task" />
        <div class="tabs">
          <button
            v-for="name in ['奖励曲线', '事件日志']"
            :key="name"
            :aria-pressed="tab === name"
            @click="tab = name"
          >
            {{ name }}</button
          ><small>{{ lab.run?.id }}</small>
        </div>
        <RewardPlot v-if="tab === '奖励曲线'" />
        <div v-else class="plot">
          <div v-for="event in lab.events" :key="event.seq">
            {{ event.seq }}　{{ event.kind }}　{{ event.payload }}
          </div>
        </div>
      </section>
    </div>
  </main>
</template>
