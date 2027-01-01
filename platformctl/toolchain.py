import json
import os
import shutil
import subprocess
from pathlib import Path

from .errors import PlatformError
from .paths import DEFAULT_CONFIG_DIR, ENG_ROOT


def load_json(path):
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PlatformError(f"配置文件不存在：{path}") from exc
    except ValueError as exc:
        raise PlatformError(f"配置文件不是有效 JSON：{path} ({exc})") from exc


def load_projects_config(config_dir=None):
    config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    return load_json(config_dir / "projects.json")


def resolve_command(command):
    """返回可直接交给 subprocess 的参数前缀，不经过 shell。"""
    if os.path.sep in command or (os.path.altsep and os.path.altsep in command):
        candidate = Path(command)
        found = str(candidate) if candidate.exists() else None
    else:
        found = shutil.which(command)
    if not found:
        return None
    if found.lower().endswith(".ps1"):
        return ["pwsh", "-NoProfile", "-File", found]
    return [found]


def probe(command, args, require_stdout=False, timeout=20):
    prefix = resolve_command(command)
    if prefix is None:
        return {"ok": False, "returncode": None, "detail": f"未找到命令：{command}"}
    try:
        result = subprocess.run(
            prefix + list(args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        return {"ok": False, "returncode": None, "detail": f"无法启动 {command}: {exc}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "returncode": None, "detail": f"{command} 超时（{timeout}s）"}
    except OSError as exc:
        return {"ok": False, "returncode": None, "detail": f"无法启动 {command}: {exc}"}
    lines = (result.stdout or result.stderr or "").strip().splitlines()
    detail = lines[0][:300] if lines else "无输出"
    ok = result.returncode == 0 and (not require_stdout or bool((result.stdout or "").strip()))
    return {"ok": ok, "returncode": result.returncode, "detail": detail}


def resolve_interpreter(project_cfg, timeout=30):
    """解析项目 Python 解释器，返回 (Path, 版本描述)；不创建或修改环境。"""
    interp = project_cfg.get("interpreter")
    if not interp:
        raise PlatformError("该项目未配置 Python 解释器")
    if "via" in interp:
        if interp.get("via") != "uv":
            raise PlatformError(f"不支持的解释器来源：{interp.get('via')}")
        prefix = resolve_command("uv")
        if prefix is None:
            raise PlatformError("未找到 uv，无法解析 uv 管理的 Python")
        try:
            found = subprocess.run(
                prefix + ["python", "find", str(interp.get("version", ""))],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PlatformError(f"uv python find 失败：{exc}") from exc
        if found.returncode != 0 or not (found.stdout or "").strip():
            detail = (found.stderr or found.stdout or "").strip()[:300]
            raise PlatformError(
                f"uv 未找到 Python {interp.get('version')}：{detail or '无输出'}"
            )
        path = Path((found.stdout or "").strip().splitlines()[-1].strip())
    else:
        path = Path(interp["path"])
        if not path.is_absolute():
            path = (ENG_ROOT / path).resolve()
    if not path.exists():
        raise PlatformError(f"解释器不存在：{path}")
    try:
        version = subprocess.run(
            [str(path), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PlatformError(f"解释器无法运行：{path} ({exc})") from exc
    if version.returncode != 0:
        raise PlatformError(
            f"解释器检查失败：{path} ({(version.stderr or version.stdout or '').strip()[:200]})"
        )
    text = (version.stdout or version.stderr or "").strip().splitlines()
    detail = text[0] if text else "版本未知"
    return path, f"{detail} @ {path}"


def doctor(projects=None, config_dir=None, probe_fn=probe):
    config = load_projects_config(config_dir)
    all_projects = config.get("projects", {})
    selected = list(projects) if projects else list(all_projects)
    unknown = [pid for pid in selected if pid not in all_projects]
    if unknown:
        raise PlatformError(f"未知项目：{', '.join(unknown)}；可选：{', '.join(all_projects)}")
    checks = []
    for tool in config.get("tools", []):
        scope = [pid for pid in tool.get("projects", []) if pid in selected]
        if not scope:
            continue
        result = probe_fn(
            tool["command"],
            tool.get("args", []),
            require_stdout=tool.get("require_stdout", False),
            timeout=tool.get("timeout_seconds", 20),
        )
        checks.append(
            {
                "group": "tool",
                "id": tool["id"],
                "projects": scope,
                "required": not tool.get("optional", False),
                "ok": bool(result.get("ok")),
                "detail": result.get("detail", ""),
            }
        )
    for pid in selected:
        cfg = all_projects[pid]
        root = (ENG_ROOT / cfg["root"]).resolve()
        checks.append(
            {
                "group": "project",
                "id": f"{pid}:root",
                "projects": [pid],
                "required": True,
                "ok": root.is_dir(),
                "detail": str(root),
            }
        )
        for rel in cfg.get("files", []):
            path = (ENG_ROOT / rel).resolve()
            checks.append(
                {
                    "group": "project",
                    "id": f"{pid}:file:{Path(rel).name}",
                    "projects": [pid],
                    "required": True,
                    "ok": path.is_file(),
                    "detail": str(path),
                }
            )
        if cfg.get("not_ready"):
            checks.append(
                {
                    "group": "project",
                    "id": f"{pid}:milestone",
                    "projects": [pid],
                    "required": True,
                    "ok": False,
                    "detail": cfg["not_ready"],
                }
            )
        if cfg.get("interpreter"):
            try:
                _, detail = resolve_interpreter(cfg)
                ok = True
            except PlatformError as exc:
                ok = False
                detail = str(exc)
            checks.append(
                {
                    "group": "project",
                    "id": f"{pid}:interpreter",
                    "projects": [pid],
                    "required": True,
                    "ok": ok,
                    "detail": detail,
                }
            )
        else:
            checks.append(
                {
                    "group": "project",
                    "id": f"{pid}:interpreter",
                    "projects": [pid],
                    "required": True,
                    "ok": True,
                    "detail": "未配置 Python 解释器（当前里程碑非 Python 入口；以工具链与锁文件为准）",
                }
            )
    overall = all(check["ok"] or not check["required"] for check in checks)
    return {"ok": overall, "projects": selected, "checks": checks}
