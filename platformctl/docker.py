import os
import secrets
import subprocess
import uuid
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from .errors import PlatformError
from .leases import acquire_ports, check_port_free
from .paths import PLATFORM_ROOT, state_dir as default_state_dir
from .state import to_iso, utcnow

COMPOSE_FILE = PLATFORM_ROOT / "infra" / "parallel.compose.yml"
SERVICE_PORT_KEYS = ["postgres", "redis", "qdrant_http", "qdrant_grpc"]
SERVICES = ["postgres", "redis", "qdrant"]


def _tail(text, limit=500):
    text = (text or "").strip()
    return text[-limit:]


def write_env_file(path, env):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Generated local task stack environment; do not commit."]
    for key in env:
        value = str(env[key])
        if "\n" in value or "\r" in value:
            raise PlatformError(f"环境变量 {key} 不能包含换行")
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def read_env_file(path):
    result = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key] = value
    return result


def compose_base_args(compose_project, env_file, compose_file=COMPOSE_FILE):
    return [
        "docker",
        "compose",
        "-f",
        str(compose_file),
        "-p",
        compose_project,
        "--env-file",
        str(env_file),
    ]


def check_docker(runner=subprocess.run):
    try:
        result = runner(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except FileNotFoundError as exc:
        raise PlatformError("未找到 docker CLI") from exc
    except subprocess.TimeoutExpired as exc:
        raise PlatformError("Docker daemon 检查超时") from exc
    except OSError as exc:
        raise PlatformError(f"Docker daemon 不可用：{exc}") from exc
    if result.returncode != 0:
        raise PlatformError(
            "Docker daemon 不可用，请先启动 Docker；未申请端口或创建栈。"
            f"详情：{_tail(result.stderr or result.stdout, 300) or f'exit {result.returncode}'}"
        )
    return True


def _release_quietly(store, lease_id):
    try:
        store.release(lease_id)
    except PlatformError:
        pass


def _cleanup_stack(store, base_args, env, port_ids, env_file, runner):
    try:
        runner(
            base_args + ["down", "-v", "--remove-orphans"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=env,
        )
    except Exception:
        pass
    for port_id in port_ids:
        _release_quietly(store, port_id)
    try:
        Path(env_file).unlink(missing_ok=True)
        Path(env_file).parent.rmdir()
    except OSError:
        pass


def stack_up(
    store,
    resources_cfg,
    project,
    task,
    run_id,
    owner,
    purpose="",
    ttl_seconds=14400,
    state_dir=None,
    runner=subprocess.run,
    checker=check_port_free,
    now=None,
):
    for name, value in (
        ("project", project),
        ("task", task),
        ("run_id", run_id),
        ("owner", owner),
    ):
        if not value or not str(value).strip():
            raise PlatformError(f"{name} 不能为空")
    if int(ttl_seconds) <= 0:
        raise PlatformError("ttl 必须为正整数秒")
    check_docker(runner)
    lease_id = f"stack-{uuid.uuid4().hex[:10]}"
    compose_project = f"plat-{lease_id}"
    ports = acquire_ports(
        store,
        resources_cfg["port_pool"],
        project=project,
        task=task,
        purpose=f"{lease_id}:stack",
        owner=owner,
        ttl_seconds=ttl_seconds,
        count=4,
        checker=checker,
        now=now,
    )
    port_ids = [item["id"] for item in ports]
    port_map = {
        key: int(lease["resource"]) for key, lease in zip(SERVICE_PORT_KEYS, ports)
    }
    now = now or utcnow()
    expires_at = to_iso(now + timedelta(seconds=int(ttl_seconds)))
    cache_prefix = f"{project}:{task}:{run_id}:"
    password = secrets.token_urlsafe(24)
    compose_env = {
        "COMPOSE_PROJECT_NAME": compose_project,
        "POSTGRES_USER": "app",
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": "app",
        "POSTGRES_PORT": str(port_map["postgres"]),
        "REDIS_PORT": str(port_map["redis"]),
        "QDRANT_HTTP_PORT": str(port_map["qdrant_http"]),
        "QDRANT_GRPC_PORT": str(port_map["qdrant_grpc"]),
        "PLATFORM_PROJECT": project,
        "PLATFORM_TASK": task,
        "PLATFORM_RUN_ID": run_id,
        "PLATFORM_STACK_LEASE": lease_id,
        "CACHE_PREFIX": cache_prefix,
    }
    base_dir = Path(state_dir) if state_dir else default_state_dir()
    env_file = base_dir / "stacks" / lease_id / "compose.env"
    try:
        write_env_file(env_file, compose_env)
        base_args = compose_base_args(compose_project, env_file)
    except Exception as exc:
        for port_id in port_ids:
            _release_quietly(store, port_id)
        try:
            env_file.unlink(missing_ok=True)
            env_file.parent.rmdir()
        except OSError:
            pass
        raise PlatformError(f"写入栈环境文件失败，已清理本次端口租约：{exc}") from exc
    process_env = os.environ.copy()
    process_env.update(compose_env)
    try:
        result = runner(
            base_args + ["up", "-d", "--wait"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
            env=process_env,
        )
    except Exception as exc:
        _cleanup_stack(store, base_args, process_env, port_ids, env_file, runner)
        raise PlatformError(f"Docker Compose 启动异常，已清理本次端口租约：{exc}") from exc
    if result.returncode != 0:
        detail = _tail(result.stderr or result.stdout or f"exit {result.returncode}")
        _cleanup_stack(store, base_args, process_env, port_ids, env_file, runner)
        raise PlatformError(
            f"Docker Compose 启动失败，已清理本次端口租约：{detail or 'exit ' + str(result.returncode)}"
        )
    metadata = {
        "compose_project": compose_project,
        "compose_file": str(COMPOSE_FILE),
        "env_file": str(env_file),
        "ports": port_map,
        "port_lease_ids": port_ids,
        "services": SERVICES,
        "cache_prefix": cache_prefix,
        "postgres_user": "app",
        "postgres_db": "app",
    }
    record = {
        "id": lease_id,
        "kind": "stack",
        "project": project,
        "task": task,
        "purpose": purpose or f"Docker/数据库隔离栈:{run_id}",
        "resource": lease_id,
        "amount": 0,
        "owner": owner,
        "created_at": to_iso(now),
        "expires_at": expires_at,
        "status": "active",
        "metadata": metadata,
    }
    try:
        lease = store.insert_lease(record)
    except Exception:
        _cleanup_stack(store, base_args, process_env, port_ids, env_file, runner)
        raise
    return lease


def stack_connections(lease):
    metadata = lease.get("metadata", {})
    env_file = Path(metadata.get("env_file", ""))
    if not metadata.get("env_file") or not env_file.is_file():
        raise PlatformError(f"栈 {lease['id']} 的环境文件缺失：{env_file}")
    env = read_env_file(env_file)
    ports = metadata.get("ports", {})
    password = env["POSTGRES_PASSWORD"]
    user = metadata.get("postgres_user", "app")
    db = metadata.get("postgres_db", "app")
    return {
        "database_url": f"postgresql://{quote(user)}:{quote(password, safe='')}@127.0.0.1:{ports['postgres']}/{quote(db)}",
        "redis_url": f"redis://127.0.0.1:{ports['redis']}/0",
        "qdrant_url": f"http://127.0.0.1:{ports['qdrant_http']}",
        "qdrant_grpc": f"127.0.0.1:{ports['qdrant_grpc']}",
        "cache_prefix": metadata.get("cache_prefix", ""),
    }


def stack_down(store, lease_id, owner=None, runner=subprocess.run):
    lease = store.get(lease_id)
    if lease is None:
        raise PlatformError(f"租约不存在：{lease_id}")
    if lease["kind"] != "stack":
        raise PlatformError(f"租约 {lease_id} 不是 Docker 栈（kind={lease['kind']}）")
    if lease["status"] != "active":
        raise PlatformError(f"栈租约已释放：{lease_id}")
    if owner is not None and lease["owner"] != owner:
        raise PlatformError(f"栈租约 {lease_id} 属于 {lease['owner']}，不能由 {owner} 停止")
    metadata = lease["metadata"]
    env_file = Path(metadata.get("env_file", ""))
    if not metadata.get("env_file") or not env_file.is_file():
        raise PlatformError(f"栈 {lease_id} 的环境文件缺失，无法安全停止：{env_file}")
    compose_env = read_env_file(env_file)
    process_env = os.environ.copy()
    process_env.update(compose_env)
    base_args = compose_base_args(metadata["compose_project"], env_file, metadata.get("compose_file", COMPOSE_FILE))
    try:
        result = runner(
            base_args + ["down", "-v", "--remove-orphans"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=process_env,
        )
    except Exception as exc:
        raise PlatformError(f"Docker Compose 停止异常，栈租约保留以便重试：{exc}") from exc
    if result.returncode != 0:
        detail = _tail(result.stderr or result.stdout or f"exit {result.returncode}")
        raise PlatformError(f"Docker Compose 停止失败，栈租约保留以便重试：{detail}")
    released = store.release(lease_id, owner=owner)
    released_ports = []
    for port_id in metadata.get("port_lease_ids", []):
        try:
            store.release(port_id)
            released_ports.append(port_id)
        except PlatformError:
            pass
    try:
        env_file.unlink(missing_ok=True)
        env_file.parent.rmdir()
    except OSError:
        pass
    return {"lease": released, "released_ports": released_ports}


def stack_list(store, active_only=True):
    return store.list_leases(kind="stack", active_only=active_only)
