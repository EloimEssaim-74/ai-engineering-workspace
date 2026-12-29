import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  testMatch: "**/*.pw.ts",
  use: {
    channel: "msedge",
    baseURL: "http://127.0.0.1:5187",
    launchOptions: {
      args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
    },
  },
  webServer: {
    command: "node node_modules/vite/bin/vite.js --port 5187 --strictPort",
    url: "http://127.0.0.1:5187",
    env: { VITE_SOURCE: "demo" },
  },
});
