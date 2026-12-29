import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { provider, type Run, type Train, type Events } from "./api/provider";
export const mode = import.meta.env.VITE_SOURCE || "demo";
const api = provider(mode);
const slot = "roboeval." + mode + ".run";
export const useLab = defineStore("lab", () => {
  const spec = ref<Train>({
    experiment: "reach-01",
    release: "v1.0",
    task: "reach",
    algorithm: "ppo",
    device: "cuda:0",
    seed: 3,
    type: "train",
    parameters: { learning_rate: 0.0003 },
  });
  const run = ref<Run>(),
    busy = ref(false),
    error = ref(""),
    events = ref<Events["items"]>([]);
  const active = computed(() =>
    ["PENDING", "RUNNING", "STOPPING"].includes(run.value?.status || ""),
  );
  const latest = computed(() => events.value.at(-1)?.payload);
  let cursor = 0,
    ticket = 0,
    clock: number,
    pending = "";
  function remember(r: Run) {
    run.value = r;
    if (mode !== "mock")
      sessionStorage.setItem(
        slot,
        JSON.stringify({ id: r.id, spec: spec.value }),
      );
  }
  async function poll(id: string) {
    const key = ++ticket;
    clearTimeout(clock);
    try {
      const r = await api.read(id);
      const batch = await api.events(id, cursor);
      if (key !== ticket) return;
      run.value = r;
      events.value.push(...batch.items.filter((e) => e.seq > cursor));
      cursor = batch.next;
      error.value = "";
      if (active.value || batch.items.length === 100)
        clock = window.setTimeout(() => poll(id), mode === "live" ? 2000 : 500);
    } catch (e) {
      if (key === ticket) error.value = String(e);
    }
  }
  async function command() {
    if (busy.value) return;
    busy.value = true;
    error.value = "";
    try {
      if (active.value && run.value) {
        const r = await api.stop(run.value.id);
        remember(r);
        await poll(r.id);
      } else {
        const body = JSON.stringify(spec.value);
        if (!pending.startsWith(body + "|"))
          pending = body + "|" + crypto.randomUUID();
        const r = await api.submit(spec.value, pending.slice(body.length + 1));
        pending = "";
        cursor = 0;
        events.value = [];
        remember(r);
        await poll(r.id);
      }
    } catch (e) {
      error.value = String(e);
    } finally {
      busy.value = false;
    }
  }
  async function restore() {
    const saved = mode !== "mock" && sessionStorage.getItem(slot);
    if (!saved) return;
    const item = JSON.parse(saved);
    spec.value = item.spec;
    busy.value = true;
    try {
      await poll(item.id);
    } finally {
      busy.value = false;
    }
  }
  return { spec, run, active, busy, error, events, latest, command, restore };
});
