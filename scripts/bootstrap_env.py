#!/usr/bin/env python3
"""环境自检：确认每种项目类型的隔离与前置工具是否就绪。

用法：
    python3 scripts/bootstrap_env.py           # 人类可读
    python3 scripts/bootstrap_env.py --json    # 机器可读

退出码：0 全部就绪；1 有缺失。
不修改任何东西——只检查并打印修复命令。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "Projects"
HOME = Path.home()
NODE_BIN = HOME / ".nvm" / "versions" / "node" / "v24.16.0" / "bin"

CHECKS: list[dict] = []


def add(name: str, ok: bool, detail: str, fix: str = "", group: str = "") -> None:
    CHECKS.append({"name": name, "ok": ok, "detail": detail, "fix": fix, "group": group})


def version_of(cmd: str | None, *args: str) -> str:
    if not cmd:
        return ""
    try:
        out = subprocess.run(
            [cmd, *args], capture_output=True, text=True, timeout=20
        )
        return (out.stdout or out.stderr).splitlines()[0].strip() if (out.stdout or out.stderr) else ""
    except Exception as exc:  # noqa: BLE001
        return f"<error: {exc}>"


def main() -> int:
    json_mode = "--json" in sys.argv

    # ---- 语言与工具链 ----
    tools = [
        ("python3", ["--version"]),
        ("uv", ["--version"]),
        ("node", ["--version"]),
        ("pnpm", ["--version"]),
        ("go", ["version"]),
        ("cargo", ["--version"]),
        ("cmake", ["--version"]),
        ("make", ["--version"]),
        ("git", ["--version"]),
        ("g++", ["--version"]),
    ]
    for name, args in tools:
        path = shutil.which(name)
        if name == "node" and not path:
            path = str(NODE_BIN / "node") if (NODE_BIN / "node").exists() else None
        if name in {"cargo", "rustc"} and not path:
            cand = HOME / ".cargo" / "bin" / name
            path = str(cand) if cand.exists() else None
        if name == "go" and not path:
            cand = HOME / ".local" / "go" / "bin" / "go"
            path = str(cand) if cand.exists() else None
        if name == "cmake" and not path:
            cand = HOME / ".local" / "bin" / "cmake"
            path = str(cand) if cand.exists() else None
        add(f"tool:{name}", bool(path), version_of(path, *args) if path else "missing",
            f"安装 {name}（无 sudo 时用 uv tool / 官方 tarball 装到 ~/.local）", "tools")

    # ---- Python 项目的隔离 ----
    py_projects = [
        "f01_labs/t01_mlflow_lite",
        "f01_labs/t04_durable_workflow",
        "f01_labs/t05_tps_paired_test",
        "f01_labs/t06_ledger_app/backend",
        # Paused experiments have no active environment requirement.
        "../../03_Learning/c01_learning/b01_python_data_analytics",
    ]
    for rel in py_projects:
        d = (ROOT / rel).resolve()
        venv_py = d / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        has_pyproject = (d / "pyproject.toml").exists()
        has_lock = (d / "uv.lock").exists()
        ok = venv_py.exists()
        detail = "venv" + ("" if ok else " 缺失")
        detail += f", pyproject={'y' if has_pyproject else 'n'}, uv.lock={'y' if has_lock else 'n'}"
        if ok:
            detail += f", {version_of(str(venv_py), '--version')}"
        fix = f"(cd '{d}' && uv venv --python 3.10 && uv pip install -e '.[dev]')"
        add(f"py-venv:{rel}", ok, detail, fix, "python")

    # ---- Node 前端 ----
    fe = ROOT / "f01_labs" / "t06_ledger_app" / "frontend"
    add("node:t06-frontend/node_modules", (fe / "node_modules").exists(),
        f"package.json={'y' if (fe / 'package.json').exists() else 'n'}, "
        f"pnpm-lock={'y' if (fe / 'pnpm-lock.yaml').exists() else 'n'}, "
        f".nvmrc={'.nvmrc' if (fe / '.nvmrc').exists() else 'missing'}",
        f"(cd '{fe}' && pnpm install)", "node")

    # ---- Docker ----
    docker = shutil.which("docker")
    docker_ok = False
    docker_detail = "not found"
    if docker:
        try:
            out = subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"],
                                 capture_output=True, text=True, timeout=15)
            if out.returncode == 0 and out.stdout.strip():
                docker_ok = True
                docker_detail = f"server {out.stdout.strip()}"
            else:
                docker_detail = (out.stderr or out.stdout).strip().splitlines()[0][:120]
        except Exception as exc:  # noqa: BLE001
            docker_detail = f"<error: {exc}>"
    add("docker:daemon", docker_ok, docker_detail,
        "启动 Docker Desktop → Settings → Resources → WSL Integration → 打开 Ubuntu-22.04 → Apply & Restart",
        "docker")

    # ---- 内核 ----
    kernels = HOME / ".local" / "share" / "jupyter" / "kernels"
    for kernel in ("learning", "pfda"):
        ok = (kernels / kernel / "kernel.json").exists()
        add(f"jupyter-kernel:{kernel}", ok, "registered" if ok else "missing",
            f"uv run python -m ipykernel install --user --name {kernel} --display-name '{kernel}'",
            "jupyter")

    # ---- 输出 ----
    failed = [c for c in CHECKS if not c["ok"]]
    if json_mode:
        print(json.dumps({"ok": not failed, "checks": CHECKS}, ensure_ascii=False, indent=2))
        return 0 if not failed else 1

    groups: dict[str, list[dict]] = {}
    for c in CHECKS:
        groups.setdefault(c["group"], []).append(c)

    width = max(len(c["name"]) for c in CHECKS) + 2
    for group, items in groups.items():
        print(f"\n== {group} ==")
        for c in items:
            mark = "PASS" if c["ok"] else "FAIL"
            print(f"[{mark}] {c['name']:<{width}} {c['detail']}")
            if not c["ok"] and c["fix"]:
                print(f"        fix: {c['fix']}")
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} passed")
    if failed:
        print("有缺失项；按上面的 fix 处理后重跑。")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
