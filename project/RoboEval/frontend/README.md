# RoboEval 前端 · V1 第一阶段

使用 Node.js LTS 26.15.1、pnpm 11.25.0。Windows 新开 PowerShell 或重启 VS Code，在本目录执行以下命令。首次安装后只需最后一行。

```powershell
pnpm.cmd install --frozen-lockfile
pnpm.cmd dev
```

浏览器打开终端输出的本地地址。通过欢迎页进入工作空间，打开工作台，选择任务，模拟训练，刷新后查看事件并停止。资源页为预设信息。Three.js 使用简化几何，不能替代 ManiSkill 实验。原型见 [Dragonfly](../../design/dragonfly/index.html)。

## 模式

默认 demo 使用会话存储，单个浏览器标签页内恢复最近的运行。模拟进度按墙钟计算，30 秒完成，离开页面不会启动任何真实训练。mock 使用内存，适合测试。live 通过 Vite 代理访问 127.0.0.1:5000，需要后端提供有效会话、实验和已批准版本。生产部署须自行配置同源 /api 反向代理。尚未完成真实服务联调。

```powershell
$env:VITE_SOURCE='live'
pnpm.cmd dev
```

恢复默认请清除当前终端 VITE_SOURCE 或使用新终端。Live 请求失败时显示错误，不返回模拟结果。当前实现提交、查询、事件和停止，待补项目列表、资源发现、审核、历史和评测。

## 验证与维护

- pnpm.cmd contract 从 ../../design/openapi.json 生成 src/api/generated.ts。不要手改生成文件。
- pnpm.cmd lint、pnpm.cmd test、pnpm.cmd build 依次执行静态检查、Vitest、严格类型检查与生产构建。
- pnpm.cmd e2e 使用已安装的 Edge 和临时 5187 端口运行 Demo 冒烟测试。
- 依赖构建脚本只允许 esbuild 与 @parcel/watcher。不要提交 node_modules、dist 和测试输出。

