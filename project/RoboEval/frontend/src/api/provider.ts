import type { components } from "./generated";
type Schema = components["schemas"];
export type Run = Schema["Run"];
export type Train = Schema["Train"];
export type Events = Schema["Events"];
export interface Provider {
  submit(spec: Train, key: string): Promise<Run>;
  read(id: string): Promise<Run>;
  stop(id: string): Promise<Run>;
  events(id: string, after: number): Promise<Events>;
}
export function local(mock = false): Provider {
  const records = new Map<string, { run: Run; start: number; steps: number }>();
  function save() {
    if (!mock)
      sessionStorage.setItem("roboeval.demo.v1", JSON.stringify([...records]));
  }
  if (!mock)
    for (const [id, r] of JSON.parse(
      sessionStorage.getItem("roboeval.demo.v1") || "[]",
    ))
      records.set(id, r);
  function get(id: string) {
    const r = records.get(id);
    if (!r) throw Error("找不到此次运行，请返回工作空间");
    if (r.run.status === "RUNNING") {
      r.steps = Math.min(100, Math.floor((Date.now() - r.start) / 300));
      r.run.revision = r.steps;
      if (r.steps >= 100) r.run.status = "SUCCEEDED";
    }
    return r;
  }
  return {
    async submit(spec, key) {
      if (records.has(key)) return { ...get(key).run };
      if ([...records.keys()].some((k) => get(k).run.status === "RUNNING"))
        throw Error("执行槽已占用");
      const run: Run = {
        id: key,
        status: "RUNNING",
        revision: 0,
        phase: spec.task,
      };
      records.set(key, { run, start: Date.now(), steps: 0 });
      save();
      return { ...run };
    },
    async read(id) {
      return { ...get(id).run };
    },
    async stop(id) {
      const r = get(id);
      if (r.run.status === "RUNNING") {
        r.run.status = "STOPPED";
        r.run.revision++;
        save();
      }
      return { ...r.run };
    },
    async events(id, after) {
      const next = get(id).steps;
      return {
        next,
        items: Array.from({ length: Math.max(0, next - after) }, (_, k) => {
          const seq = after + k + 1;
          return {
            seq,
            kind: "metric",
            payload: {
              step: seq * 1000,
              reward: +(
                72 * (1 - Math.exp(-seq / 30)) +
                3 * Math.sin(seq)
              ).toFixed(2),
            },
          };
        }),
      };
    },
  };
}
async function request<T>(path: string, opts?: RequestInit): Promise<T> {
  const response = await fetch("/api/v1/runs" + path, {
    ...opts,
    signal: AbortSignal.timeout(8000),
  });
  if (
    !response.ok ||
    !response.headers.get("content-type")?.includes("application/json")
  )
    throw Error("训练服务不可用 · HTTP " + response.status);
  return response.json();
}
const url = (id: string) => "/" + encodeURIComponent(id);
export const live: Provider = {
  submit: (spec, key) =>
    request("", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": key },
      body: JSON.stringify(spec),
    }),
  read: (id) => request(url(id)),
  stop: (id) => request(url(id) + "/stop", { method: "POST" }),
  events: (id, after) => request(url(id) + "/events?after=" + after),
};
export function provider(mode: string) {
  if (mode === "live") return live;
  if (mode === "demo" || mode === "mock") return local(mode === "mock");
  throw Error("未知数据源");
}
