# CTRL-03 · 工程区并行重构 · 2027-01-01
相对 01_Engineering，Projects/docs → Archive/Plans，f03_archive → Archive/Retired，f04_on_hold → Archive/Paused，Projects/infra 与 Projects/scripts → Platform 下同名目录。迁移时核对 54 份文件哈希，随后更新索引、环境脚本与说明。原 Projects/README.md 留存 Archive/Plans/Projects-2026.md。旧资料仅供追溯。
不移动五仓、Labs 虚拟环境、ScholarLens、复现目录或回退源。总控 Git 仅管理 engine 内工具与文档，工程区外层变动在本地，未推送。工作区从 tasks.yaml 和 relay SQLite 只读派生，不能替代 Git 及领取协议。
工程根 ./parallel.ps1 check、engine 下 ./manage.ps1 validate 通过。python -B -m unittest test_parallel test_relay -v 6/6，覆盖配置冲突和交接。未启动 GUI 或业务服务。
Platform/scripts/bootstrap_env.py 自检 12/19，四个 Labs 虚拟环境可用，已暂停 t02 不计。当前进程找不到 go、cmake、make、g++，Docker 守护进程未连接，learning、pfda 内核未检出。无新个人掌握或业务性能证据。
