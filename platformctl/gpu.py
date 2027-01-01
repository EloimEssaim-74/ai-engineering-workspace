import subprocess
import uuid
from datetime import timedelta

from .errors import PlatformError
from .state import to_iso, utcnow

QUERY_COMMAND = [
    "nvidia-smi",
    "--query-gpu=index,name,memory.total,memory.used,utilization.gpu",
    "--format=csv,noheader,nounits",
]


def parse_gpu_csv(text):
    gpus = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 5:
            raise PlatformError(f"无法解析 nvidia-smi 输出：{line}")
        try:
            gpus.append(
                {
                    "index": int(parts[0]),
                    "name": parts[1],
                    "memory_total_mib": int(float(parts[2])),
                    "memory_used_mib": int(float(parts[3])),
                    "utilization_gpu": int(float(parts[4])),
                }
            )
        except ValueError as exc:
            raise PlatformError(f"无法解析 nvidia-smi 输出：{line}") from exc
    if not gpus:
        raise PlatformError("nvidia-smi 未返回 GPU 信息")
    return gpus


def query_gpus():
    try:
        result = subprocess.run(
            QUERY_COMMAND,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except FileNotFoundError as exc:
        raise PlatformError("未找到 nvidia-smi，无法查询 GPU 实际占用") from exc
    except subprocess.TimeoutExpired as exc:
        raise PlatformError("nvidia-smi 查询超时") from exc
    if result.returncode != 0:
        raise PlatformError(
            "nvidia-smi 查询失败："
            + ((result.stderr or result.stdout or "").strip()[:300] or f"exit {result.returncode}")
        )
    return parse_gpu_csv(result.stdout)


def acquire_gpu(
    store,
    project,
    task,
    purpose,
    owner,
    memory_mb,
    gpu_index=0,
    exclusive=True,
    ttl_seconds=14400,
    query_fn=query_gpus,
    now=None,
):
    """实查 GPU 空闲显存；独占租约不与任何租约共存，共享租约受可用显存预算约束。"""
    for name, value in (("project", project), ("task", task), ("owner", owner)):
        if not value or not str(value).strip():
            raise PlatformError(f"{name} 不能为空")
    if int(memory_mb) <= 0:
        raise PlatformError("memory_mb 必须为正整数（MiB）")
    if int(ttl_seconds) <= 0:
        raise PlatformError("ttl 必须为正整数秒")
    gpu_index = int(gpu_index)
    gpus = query_fn()
    gpu = next((item for item in gpus if int(item["index"]) == gpu_index), None)
    if gpu is None:
        raise PlatformError(f"GPU {gpu_index} 不存在；当前 GPU：{[g['index'] for g in gpus]}")
    free_mib = int(gpu["memory_total_mib"]) - int(gpu["memory_used_mib"])
    if free_mib < int(memory_mb):
        raise PlatformError(
            f"GPU {gpu_index} 空闲显存不足：申请 {memory_mb} MiB，实查可用 {free_mib} MiB "
            f"(total={gpu['memory_total_mib']}, used={gpu['memory_used_mib']})"
        )
    now = now or utcnow()
    expires_at = to_iso(now + timedelta(seconds=int(ttl_seconds)))
    policy = "exclusive" if exclusive else "shared"
    with store.transaction():
        active = [
            item
            for item in store.list_leases(kind="gpu", active_only=True, now=now)
            if item["resource"] == str(gpu_index)
        ]
        for item in active:
            other_policy = item.get("metadata", {}).get("policy", "exclusive")
            if exclusive or other_policy == "exclusive":
                raise PlatformError(
                    f"GPU {gpu_index} 已被租约 {item['id']} 占用"
                    f"（owner={item['owner']}, project={item['project']}, policy={other_policy}）"
                )
        reserved = sum(int(item.get("amount", 0)) for item in active)
        if reserved + int(memory_mb) > free_mib:
            raise PlatformError(
                f"GPU {gpu_index} 共享显存预算不足：已租用 {reserved} MiB，"
                f"本次申请 {memory_mb} MiB，实查可用 {free_mib} MiB"
            )
        record = {
            "id": f"gpu-{uuid.uuid4().hex[:10]}",
            "kind": "gpu",
            "project": project,
            "task": task,
            "purpose": purpose or task,
            "resource": str(gpu_index),
            "amount": int(memory_mb),
            "owner": owner,
            "created_at": to_iso(now),
            "expires_at": expires_at,
            "status": "active",
            "metadata": {
                "policy": policy,
                "gpu_name": gpu["name"],
                "memory_total_mib": int(gpu["memory_total_mib"]),
                "memory_free_mib_at_acquire": free_mib,
                "utilization_gpu_at_acquire": int(gpu["utilization_gpu"]),
            },
        }
        lease = store.insert_lease(record)
    return lease


def gpu_status(store, query_fn=query_gpus):
    gpus = query_fn()
    leases = store.list_leases(kind="gpu", active_only=True)
    return {"gpus": gpus, "leases": leases}
