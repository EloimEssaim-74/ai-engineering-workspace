import socket
import uuid
from datetime import timedelta

from .errors import PlatformError
from .state import to_iso, utcnow


def check_port_free(port):
    """实测 127.0.0.1 能否绑定；监听中的端口拒绝分配，不自动抢占。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", int(port)))
        return True, "free"
    except OSError as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        sock.close()


def _validate_common(project, task, owner, ttl_seconds, count=1):
    for name, value in (("project", project), ("task", task), ("owner", owner)):
        if not value or not str(value).strip():
            raise PlatformError(f"{name} 不能为空")
    if int(ttl_seconds) <= 0:
        raise PlatformError("ttl 必须为正整数秒")
    if int(count) <= 0:
        raise PlatformError("count 必须为正整数")


def acquire_ports(
    store,
    port_pool,
    project,
    task,
    purpose,
    owner,
    ttl_seconds=14400,
    count=1,
    preferred=None,
    checker=check_port_free,
    now=None,
):
    """在单个事务内检查账本与真实占用，并原子分配端口。"""
    _validate_common(project, task, owner, ttl_seconds, count)
    start, end = int(port_pool["start"]), int(port_pool["end"])
    if start < 1 or end > 65535 or start > end:
        raise PlatformError(f"端口池配置非法：{start}..{end}")
    if start > end:
        raise PlatformError("端口池为空")
    now = now or utcnow()
    expires_at = to_iso(now + timedelta(seconds=int(ttl_seconds)))
    preferred = [int(p) for p in (preferred or [])]
    for port in preferred:
        if not start <= port <= end:
            raise PlatformError(f"首选端口 {port} 不在端口池 {start}..{end} 内")
    candidates = []
    for port in preferred + list(range(start, end + 1)):
        if port not in candidates:
            candidates.append(port)

    with store.transaction():
        active = store.list_leases(kind="port", active_only=True, now=now)
        leased = {int(item["resource"]) for item in active}
        chosen = []
        skipped = []
        for port in candidates:
            if len(chosen) >= int(count):
                break
            if port in leased:
                skipped.append({"port": port, "reason": "leased"})
                continue
            free, reason = checker(port)
            if not free:
                skipped.append({"port": port, "reason": reason})
                continue
            record = {
                "id": f"port-{uuid.uuid4().hex[:10]}",
                "kind": "port",
                "project": project,
                "task": task,
                "purpose": purpose or task,
                "resource": str(port),
                "amount": 1,
                "owner": owner,
                "created_at": to_iso(now),
                "expires_at": expires_at,
                "status": "active",
                "metadata": {"host": "127.0.0.1"},
            }
            chosen.append(store.insert_lease(record))
        if len(chosen) < int(count):
            raise PlatformError(
                f"无法分配 {count} 个端口（需要 {count}，成功 {len(chosen)}，"
                f"跳过 {len(skipped)} 个候选，范围 {start}..{end}）；未写入任何新租约"
            )
    return chosen
