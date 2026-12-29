// @vitest-environment jsdom
import { it, expect, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import RewardPlot from "../src/RewardPlot.vue";
import { useLab } from "../src/store";
import { nextTick } from "vue";
const chart = vi.hoisted(() => ({ setOption: vi.fn(), dispose: vi.fn() }));
vi.mock("echarts/core", () => ({ init: () => chart, use: vi.fn() }));
it("曲线接收指标并在离开时释放实例", async () => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  const pinia = createPinia();
  const view = mount(RewardPlot, { global: { plugins: [pinia] } });
  useLab(pinia).events.push({
    seq: 1,
    kind: "metric",
    payload: { step: 1000, reward: 5 },
  });
  await nextTick();
  expect(chart.setOption.mock.lastCall?.[0].series[0].data).toEqual([
    [1000, 5],
  ]);
  view.unmount();
  expect(chart.dispose).toHaveBeenCalledOnce();
  vi.unstubAllGlobals();
});
