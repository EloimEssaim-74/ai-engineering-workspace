import json
import os
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from pathlib import Path

from .docker import read_env_file, stack_connections
from .errors import PlatformError
from .paths import DEFAULT_CONFIG_DIR, ENG_ROOT, state_dir as default_state_dir
from .state import to_iso, utcnow
from .toolchain import load_json, load_projects_config, resolve_interpreter


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _lease_environment(leases, selected_projects):
    env_by_project = {}
    ids_by_project = {}
    kinds = {}
    for lease in leases or []:
        project = lease["project"]
        if project not in selected_projects:
            raise PlatformError(f"租约 {lease['id']} 属于 {project}，不在本次运行的项目中")
        if lease.get("status") != "active" or lease.get("expired"):
            raise PlatformError(f"租约 {lease['id']} 非活动或已过期")
        kind = lease["kind"]
        if kinds.setdefault(project, set()) and kind in kinds[project]:
            raise PlatformError(f"项目 {project} 同时传入多个 {kind} 租约")
        kinds[project].add(kind)
        ids_by_project.setdefault(project, []).append(lease["id"])
        env = {}
        metadata = lease.get("metadata", {})
        if kind == "gpu":
            env["CUDA_VISIBLE_DEVICES"] = str(lease["resource"])
            env["PLATFORM_GPU_LEASE"] = lease["id"]
            env["PLATFORM_GPU_MEMORY_MB"] = str(lease.get("amount", 0))
        elif kind == "stack":
            connections = stack_connections(lease)
            stack_env = read_env_file(metadata["env_file"])
            env.update(
                {
                    "DATABASE_URL": connections["database_url"],
                    "REDIS_URL": connections["redis_url"],
                    "QDRANT_URL": connections["qdrant_url"],
                    "QDRANT_GRPC_ADDRESS": connections["qdrant_grpc"],
                    "POSTGRES_HOST": "127.0.0.1",
                    "POSTGRES_PORT": str(metadata["ports"]["postgres"]),
                    "POSTGRES_USER": metadata.get("postgres_user", "app"),
                    "POSTGRES_DB": metadata.get("postgres_db", "app"),
                    "POSTGRES_PASSWORD": stack_env.get("POSTGRES_PASSWORD", ""),
                    "REDIS_PORT": str(metadata["ports"]["redis"]),
                    "QDRANT_HTTP_PORT": str(metadata["ports"]["qdrant_http"]),
                    "QDRANT_GRPC_PORT": str(metadata["ports"]["qdrant_grpc"]),
                    "CACHE_PREFIX": connections["cache_prefix"],
                    "PLATFORM_STACK_LEASE": lease["id"],
                    "PLATFORM_STACK_RUN_ID": stack_env.get("PLATFORM_RUN_ID", ""),
                }
            )
        elif kind == "port":
            env["PLATFORM_PORT_LEASE_IDS"] = lease["id"]
            env[f"PLATFORM_PORT_{lease['resource']}"] = str(lease["resource"])
        else:
            raise PlatformError(f"不支持的租约类型：{kind}")
        env_by_project.setdefault(project, {}).update(env)
    return env_by_project, ids_by_project


def _run_task(project, entry, run_id, projects_cfg, run_root, lease_env, lease_ids):
    task = entry.get("task", "task")
    timeout = float(entry.get("timeout_seconds", 300))
    project_dir = run_root / project / task
    project_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = project_dir / "stdout.log"
    stderr_path = project_dir / "stderr.log"
    meta_path = project_dir / "meta.json"
    started_monotonic = time.monotonic()
    started_at = to_iso(utcnow())
    meta = {
        "project": project,
        "task": task,
        "run_id": run_id,
        "cwd": None,
        "interpreter": None,
        "argv": entry.get("argv", []),
        "timeout_seconds": timeout,
        "started_at": started_at,
        "ended_at": None,
        "status": "error",
        "returncode": None,
        "duration_seconds": None,
        "stdout_log": str(stdout_path),
        "stderr_log": str(stderr_path),
        "injected_env_keys": sorted(lease_env.get(project, {}).keys()),
        "lease_ids": lease_ids.get(project, []),
    }

    def finish(status, returncode, stdout_text="", stderr_text=""):
        stdout_path.write_text(stdout_text or "", encoding="utf-8")
        stderr_path.write_text(stderr_text or "", encoding="utf-8")
        meta["status"] = status
        meta["returncode"] = returncode
        meta["ended_at"] = to_iso(utcnow())
        meta["duration_seconds"] = round(time.monotonic() - started_monotonic, 3)
        _write_json(meta_path, meta)
        return {
            "project": project,
            "task": task,
            "status": status,
            "returncode": returncode,
            "duration_seconds": meta["duration_seconds"],
            "stdout_log": str(stdout_path),
            "stderr_log": str(stderr_path),
            "meta_path": str(meta_path),
        }

    try:
        cfg = projects_cfg["projects"].get(project)
        if not cfg:
            raise PlatformError(f"projects.json 未登记项目 {project}")
        root = (ENG_ROOT / cfg["root"]).resolve()
        meta["cwd"] = str(root)
        if not root.is_dir():
            raise PlatformError(f"项目根目录不存在：{root}")
        interpreter, version_detail = resolve_interpreter(cfg)
        meta["interpreter"] = str(interpreter)
        meta["interpreter_version"] = version_detail
        argv = entry.get("argv")
        if not isinstance(argv, list) or not argv:
            raise PlatformError("profile argv 必须是非空列表")
        env = os.environ.copy()
        default_cache_prefix = f"{project}:{task}:{run_id}:"
        env.update(
            {
                "PLATFORM_PROJECT": project,
                "PLATFORM_TASK": task,
                "PLATFORM_RUN_ID": run_id,
                "PLATFORM_OUT_DIR": str(project_dir),
                "PLATFORM_CACHE_PREFIX": default_cache_prefix,
                "CACHE_PREFIX": default_cache_prefix,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1",
            }
        )
        env.update(lease_env.get(project, {}))
        if "CACHE_PREFIX" in env:
            env["PLATFORM_CACHE_PREFIX"] = env["CACHE_PREFIX"]
        try:
            result = subprocess.run(
                [str(interpreter)] + [str(part) for part in argv],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            stdout_text = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
            stderr_text = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
            return finish("timeout", None, stdout_text, stderr_text + f"\nTIMEOUT after {timeout}s\n")
        except Exception as exc:
            return finish("error", None, "", f"{type(exc).__name__}: {exc}\n")
        status = "passed" if result.returncode == 0 else "failed"
        return finish(status, result.returncode, result.stdout or "", result.stderr or "")
    except Exception as exc:
        return finish("error", None, "", f"{type(exc).__name__}: {exc}\n")


def run_profile(
    profile_name="smoke",
    projects=None,
    jobs=None,
    out_root=None,
    leases=None,
    config_dir=None,
    now_fn=utcnow,
):
    config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    projects_cfg = load_projects_config(config_dir)
    profiles_cfg = load_json(config_dir / "test-profiles.json")
    profiles = profiles_cfg.get("profiles", {})
    if profile_name not in profiles:
        raise PlatformError(f"未登记测试 profile：{profile_name}；可选：{', '.join(profiles)}")
    profile = profiles[profile_name]
    profile_projects = profile.get("projects", {})
    all_projects = projects_cfg.get("projects", {})
    explicit = projects is not None
    if explicit:
        requested = [part.strip() for part in projects if part.strip()]
        if not requested:
            raise PlatformError("--projects 不能为空")
        unknown = [pid for pid in requested if pid not in all_projects]
        if unknown:
            raise PlatformError(f"未知项目：{', '.join(unknown)}")
    else:
        requested = list(profile_projects)
    if not requested:
        raise PlatformError(f"profile {profile_name} 没有可运行项目")

    now = now_fn()
    run_id = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    started_at = to_iso(now)
    base_out = Path(out_root) if out_root else default_state_dir() / "test-runs"
    run_root = base_out / run_id
    run_root.mkdir(parents=True, exist_ok=True)

    active_entries = []
    pending_results = []
    deferred = []
    for pid in requested:
        entry = profile_projects.get(pid)
        if entry is None:
            if explicit:
                pending_results.append(
                    {"project": pid, "status": "pending", "reason": f"profile {profile_name} 未登记此项目"}
                )
            continue
        if entry.get("status") != "active":
            reason = entry.get("reason", "未接入自动化验证")
            if explicit:
                pending_results.append({"project": pid, "status": "pending", "reason": reason})
            else:
                deferred.append({"project": pid, "reason": reason})
            continue
        active_entries.append((pid, entry))

    lease_env, lease_ids = _lease_environment(leases, {pid for pid, _ in active_entries})
    results = []
    if active_entries:
        max_workers = int(jobs) if jobs else len(active_entries)
        if max_workers <= 0:
            raise PlatformError("--jobs 必须为正整数")
        with ThreadPoolExecutor(max_workers=min(max_workers, len(active_entries))) as pool:
            futures = {
                pid: pool.submit(
                    _run_task,
                    pid,
                    entry,
                    run_id,
                    projects_cfg,
                    run_root,
                    lease_env,
                    lease_ids,
                )
                for pid, entry in active_entries
            }
            for pid, _entry in active_entries:
                results.append(futures[pid].result())
    results.extend(pending_results)
    overall = bool(results) and all(item["status"] == "passed" for item in results)
    summary = {
        "ok": overall,
        "run_id": run_id,
        "profile": profile_name,
        "run_root": str(run_root),
        "started_at": started_at,
        "ended_at": to_iso(utcnow()),
        "jobs": jobs,
        "projects": results,
        "deferred": deferred,
    }
    _write_json(run_root / "result.json", summary)
    return summary
