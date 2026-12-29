import { expect, it, vi, afterEach } from "vitest";
import { provider, type Train } from "../src/api/provider";
const spec: Train = {
  experiment: "e",
  type: "train",
  task: "reach",
  algorithm: "ppo",
  device: "cpu",
  release: "v",
  seed: 3,
  parameters: {},
};
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
it("重复提交、单槽和停止", async () => {
  vi.useFakeTimers();
  const p = provider("mock");
  await p.submit(spec, "1");
  await p.submit(spec, "1");
  await expect(p.submit(spec, "2")).rejects.toThrow();
  vi.advanceTimersByTime(950);
  expect((await p.events("1", 1)).items.map((e) => e.seq)).toEqual([2, 3]);
  expect((await p.stop("1")).status).toBe("STOPPED");
  await p.submit(spec, "2");
  vi.advanceTimersByTime(30100);
  expect((await p.read("2")).status).toBe("SUCCEEDED");
});
it("live 失败不退回演示", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("", { status: 503 })),
  );
  await expect(provider("live").read("1")).rejects.toThrow("503");
});
