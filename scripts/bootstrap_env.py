#!/usr/bin/env python3
"""兼容旧入口：环境自检统一委托给 `platformctl doctor`。

推荐入口（无需系统 Python）：
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/platform.ps1 doctor --json

本脚本保留旧路径 `scripts/bootstrap_env.py`，仅转发参数，不修改环境。
退出码：0 所选项目就绪；1 有缺失；2 配置/命令错误。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from platformctl.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["doctor", *sys.argv[1:]]))
