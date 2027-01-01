import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .docker import stack_connections, stack_down, stack_list, stack_up
from .errors import PlatformError
from .gpu import acquire_gpu, gpu_status
from .leases import acquire_ports
from .paths import DEFAULT_CONFIG_DIR
from .runner import run_profile
from .state import LeaseStore
from .toolchain import doctor, load_json, load_projects_config


def _emit_json(data):
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _ttl(args, resources):
    value = getattr(args, "ttl", None)
    if value is None:
        value = resources.get("lease_defaults", {}).get("ttl_seconds", 14400)
    return int(value)


def _store():
    return LeaseStore()


def _add_json(parser):
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="platform.ps1",
        description="Platform 五项目公共基础设施控制平面（工具链、端口/GPU/栈租约、跨项目测试）",
    )
    parser.add_argument("--version", action="version", version=f"platformctl {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="只读检查项目与工具链就绪度")
    p.add_argument("--project", action="append", metavar="P01", help="可重复；缺省检查全部")
    _add_json(p)

    port = sub.add_parser("port", help="端口池租约")
    port_sub = port.add_subparsers(dest="port_command", required=True)
    p = port_sub.add_parser("acquire", help="原子分配端口（账本 + 127.0.0.1 实测占用）")
    for dest in ("project", "task", "owner", "purpose"):
        p.add_argument(f"--{dest}", required=(dest != "purpose"), default="" if dest == "purpose" else None)
    p.add_argument("--ttl", type=int, default=None, help="秒；缺省取 resources.json")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--port", dest="preferred", action="append", type=int, help="首选端口，可重复")
    _add_json(p)
    p = port_sub.add_parser("release", help="释放端口租约")
    p.add_argument("id")
    p.add_argument("--owner", default=None)
    _add_json(p)

    gpu = sub.add_parser("gpu", help="GPU 实查与显存租约")
    gpu_sub = gpu.add_subparsers(dest="gpu_command", required=True)
    p = gpu_sub.add_parser("status", help="实查 nvidia-smi 并列出 GPU 租约")
    _add_json(p)
    p = gpu_sub.add_parser("acquire", help="申请独占或共享显存租约")
    for dest in ("project", "task", "owner", "purpose"):
        p.add_argument(f"--{dest}", required=(dest != "purpose"), default="" if dest == "purpose" else None)
    p.add_argument("--gpu", type=int, default=None, help="GPU 索引，缺省 0")
    p.add_argument("--memory-mb", type=int, default=None, help="显存预算 MiB，缺省 4096")
    p.add_argument("--shared", action="store_true", help="共享显存预算；缺省独占")
    p.add_argument("--ttl", type=int, default=None)
    _add_json(p)

    leases = sub.add_parser("leases", help="查看与释放租约")
    leases_sub = leases.add_subparsers(dest="leases_command", required=True)
    p = leases_sub.add_parser("list", help="列出租约")
    p.add_argument("--kind", choices=["port", "gpu", "stack"], default=None)
    p.add_argument("--all", action="store_true", help="包含已释放记录")
    _add_json(p)
    p = leases_sub.add_parser("release", help="按 id 释放任意租约")
    p.add_argument("id")
    p.add_argument("--owner", default=None)
    _add_json(p)

    stack = sub.add_parser("stack", help="每任务 Docker/数据库隔离栈")
    stack_sub = stack.add_subparsers(dest="stack_command", required=True)
    p = stack_sub.add_parser("up", help="分配端口并启动独立 Compose 栈")
    for dest in ("project", "task", "run-id", "owner", "purpose"):
        p.add_argument(f"--{dest}", required=(dest not in ("purpose",)), default="" if dest == "purpose" else None)
    p.add_argument("--ttl", type=int, default=None)
    _add_json(p)
    p = stack_sub.add_parser("down", help="仅停止并移除指定栈（down -v）")
    p.add_argument("lease_id")
    p.add_argument("--owner", default=None)
    _add_json(p)
    p = stack_sub.add_parser("list", help="列出活动栈租约")
    _add_json(p)

    p = sub.add_parser("test", help="并行运行跨项目测试 profile")
    p.add_argument("--profile", default="smoke")
    p.add_argument("--projects", default=None, help="逗号分隔，如 P01,P05；缺省运行 profile 内 active 项目")
    p.add_argument("--jobs", type=int, default=None)
    p.add_argument("--out-root", default=None)
    p.add_argument("--lease", action="append", default=[], help="注入活动租约 id，可重复")
    _add_json(p)

    # test alias --suite 兼容早期方案表述
    p.add_argument("--suite", dest="profile_alias", default=None, help=argparse.SUPPRESS)
    return parser


def _cmd_doctor(args):
    result = doctor(projects=args.project)
    if args.json:
        _emit_json(result)
    else:
        for check in result["checks"]:
            if check["ok"]:
                marker = "OK"
            elif not check["required"]:
                marker = "WARN"
            else:
                marker = "FAIL"
            print(f"[{marker}] {check['group']}:{check['id']} — {check['detail']}")
        print("总体: " + ("环境就绪" if result["ok"] else "未就绪（见 FAIL 项；WARN 为可选能力）"))
    return 0 if result["ok"] else 1


def _cmd_port(args):
    store = _store()
    try:
        if args.port_command == "acquire":
            resources = load_json(DEFAULT_CONFIG_DIR / "resources.json")
            leases = acquire_ports(
                store,
                resources["port_pool"],
                project=args.project,
                task=args.task,
                purpose=args.purpose or args.task,
                owner=args.owner,
                ttl_seconds=_ttl(args, resources),
                count=args.count,
                preferred=args.preferred,
            )
            payload = {"ok": True, "leases": leases}
            if args.json:
                _emit_json(payload)
            else:
                for lease in leases:
                    print(f"{lease['id']}\t{lease['resource']}\t{lease['project']}/{lease['task']}\texpires {lease['expires_at']}")
            return 0
        lease = store.release(args.id, owner=args.owner)
        payload = {"ok": True, "lease": lease}
        if args.json:
            _emit_json(payload)
        else:
            print(f"已释放 {lease['id']} ({lease['kind']}:{lease['resource']})")
        return 0
    finally:
        store.close()


def _cmd_gpu(args):
    store = _store()
    try:
        if args.gpu_command == "status":
            payload = gpu_status(store)
            if args.json:
                _emit_json(payload)
            else:
                for gpu in payload["gpus"]:
                    free = gpu["memory_total_mib"] - gpu["memory_used_mib"]
                    print(
                        f"GPU {gpu['index']}: {gpu['name']} total={gpu['memory_total_mib']} MiB "
                        f"used={gpu['memory_used_mib']} MiB free={free} MiB util={gpu['utilization_gpu']}%"
                    )
                if payload["leases"]:
                    for lease in payload["leases"]:
                        print(
                            f"  租约 {lease['id']} {lease['project']}/{lease['task']} "
                            f"gpu={lease['resource']} reserved={lease['amount']} MiB "
                            f"policy={lease['metadata'].get('policy')} owner={lease['owner']}"
                        )
                else:
                    print("  GPU 租约：无")
            return 0
        resources = load_json(DEFAULT_CONFIG_DIR / "resources.json")
        gpu_cfg = resources.get("gpu", {})
        gpu_index = args.gpu if args.gpu is not None else int(gpu_cfg.get("default_index", 0))
        memory_mb = args.memory_mb if args.memory_mb is not None else int(gpu_cfg.get("default_memory_mb", 4096))
        lease = acquire_gpu(
            store,
            project=args.project,
            task=args.task,
            purpose=args.purpose or args.task,
            owner=args.owner,
            memory_mb=memory_mb,
            gpu_index=gpu_index,
            exclusive=not args.shared,
            ttl_seconds=_ttl(args, resources),
        )
        env = {
            "CUDA_VISIBLE_DEVICES": lease["resource"],
            "PLATFORM_GPU_LEASE": lease["id"],
            "PLATFORM_GPU_MEMORY_MB": str(lease["amount"]),
        }
        payload = {"ok": True, "lease": lease, "env": env}
        if args.json:
            _emit_json(payload)
        else:
            print(f"{lease['id']}\tGPU {lease['resource']}\t预算 {lease['amount']} MiB\tpolicy={lease['metadata']['policy']}")
            for key, value in env.items():
                print(f"  {key}={value}")
        return 0
    finally:
        store.close()


def _cmd_leases(args):
    store = _store()
    try:
        if args.leases_command == "list":
            items = store.list_leases(kind=args.kind, active_only=not args.all)
            payload = {"leases": items}
            if args.json:
                _emit_json(payload)
            else:
                if not items:
                    print("没有匹配的租约")
                for lease in items:
                    state = lease["status"] + (" (expired)" if lease.get("expired") else "")
                    print(
                        f"{lease['id']}\t{lease['kind']}\t{lease['resource']}\t{lease['project']}/{lease['task']}\t"
                        f"{state}\t{lease['owner']}\t{lease['expires_at']}"
                    )
            return 0
        lease = store.release(args.id, owner=args.owner)
        payload = {"ok": True, "lease": lease}
        if args.json:
            _emit_json(payload)
        else:
            print(f"已释放 {lease['id']} ({lease['kind']}:{lease['resource']})")
        return 0
    finally:
        store.close()


def _cmd_stack(args):
    store = _store()
    try:
        if args.stack_command == "list":
            items = stack_list(store)
            payload = {"leases": items}
            if args.json:
                _emit_json(payload)
            else:
                if not items:
                    print("没有活动 Docker 栈")
                for lease in items:
                    meta = lease["metadata"]
                    print(
                        f"{lease['id']}\t{lease['project']}/{lease['task']}\t"
                        f"project={meta.get('compose_project')}\tports={meta.get('ports')}\t{lease['owner']}"
                    )
            return 0
        if args.stack_command == "down":
            result = stack_down(store, args.lease_id, owner=args.owner)
            payload = {"ok": True, **result}
            if args.json:
                _emit_json(payload)
            else:
                print(f"已停止并移除 {args.lease_id}；释放端口 {len(result['released_ports'])} 个")
            return 0
        resources = load_json(DEFAULT_CONFIG_DIR / "resources.json")
        lease = stack_up(
            store,
            resources,
            project=args.project,
            task=args.task,
            run_id=args.run_id,
            owner=args.owner,
            purpose=args.purpose or f"Docker/数据库隔离栈:{args.run_id}",
            ttl_seconds=_ttl(args, resources),
        )
        connections = stack_connections(lease)
        payload = {"ok": True, "lease": lease, "connections": connections}
        if args.json:
            _emit_json(payload)
        else:
            meta = lease["metadata"]
            print(f"{lease['id']}\t退出时用 platform.ps1 stack down {lease['id']} --owner {lease['owner']}")
            print(f"  compose_project={meta['compose_project']} ports={meta['ports']}")
            print(f"  env_file={meta['env_file']}")
            print(f"  DATABASE_URL={connections['database_url']}")
            print(f"  REDIS_URL={connections['redis_url']}")
            print(f"  QDRANT_URL={connections['qdrant_url']}")
            print(f"  CACHE_PREFIX={connections['cache_prefix']}")
        return 0
    finally:
        store.close()


def _cmd_test(args):
    profile = args.profile_alias or args.profile
    requested = None
    if args.projects is not None:
        requested = [part.strip() for part in args.projects.split(",") if part.strip()]
        if not requested:
            raise PlatformError("--projects 不能为空")
    leases = []
    store = None
    try:
        if args.lease:
            store = _store()
            for lease_id in args.lease:
                lease = store.get(lease_id)
                if lease is None:
                    raise PlatformError(f"租约不存在：{lease_id}")
                leases.append(lease)
        summary = run_profile(
            profile_name=profile,
            projects=requested,
            jobs=args.jobs,
            out_root=args.out_root,
            leases=leases,
        )
    finally:
        if store is not None:
            store.close()
    if args.json:
        _emit_json(summary)
    else:
        print(f"profile={summary['profile']} run_id={summary['run_id']} root={summary['run_root']}")
        for item in summary["projects"]:
            if item["status"] == "pending":
                print(f"[PENDING] {item['project']}: {item.get('reason', '')}")
            else:
                print(
                    f"[{item['status'].upper()}] {item['project']}/{item['task']} rc={item['returncode']} "
                    f"{item['duration_seconds']}s stdout={item['stdout_log']}"
                )
                if item["status"] != "passed":
                    print(f"          stderr={item['stderr_log']}")
        for item in summary.get("deferred", []):
            print(f"[DEFERRED] {item['project']}: {item['reason']}")
        print("总体: " + ("通过" if summary["ok"] else "未通过（失败日志已保留）"))
    return 0 if summary["ok"] else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
            return _cmd_doctor(args)
        if args.command == "port":
            return _cmd_port(args)
        if args.command == "gpu":
            return _cmd_gpu(args)
        if args.command == "leases":
            return _cmd_leases(args)
        if args.command == "stack":
            return _cmd_stack(args)
        if args.command == "test":
            return _cmd_test(args)
        raise PlatformError(f"未知命令：{args.command}")
    except PlatformError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
