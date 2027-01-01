#!/usr/bin/env python3
"""Platform CLI 的 Python 入口（由 platform.ps1 或 uv Python 启动）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from platformctl.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
