"""One trusted, fixed XLeRobot workload per process. stdout is protocol only."""
import json
import os
from pathlib import Path
import sys
import ctypes
import msvcrt
from ctypes import wintypes
import time
import traceback

from .xl_record import Video

WIRE = os.fdopen(os.dup(1), "w", encoding="utf8", newline="\n")
os.dup2(2, 1)


def read_commands():
    peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                     ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    available = wintypes.DWORD()
    handle = msvcrt.get_osfhandle(0)
    pending = b""
    while True:
        if not peek(handle, None, 0, None, ctypes.byref(available), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if available.value:
            data = os.read(0, min(available.value, 4096))
            pending += data
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                if len(line) >= 65536:
                    raise ValueError("oversize command")
                yield json.loads(line)
            if len(pending) >= 65536:
                raise ValueError("oversize command")
        else:
            yield None


def run(attempt, out):
    seq, step = 0, 0
    paused = False
    replies = {}

    def emit(kind, **payload):
        nonlocal seq
        seq += 1
        event = dict(v=1, run_id=attempt, attempt_id=attempt, worker_seq=seq,
                     kind=kind, payload=payload)
        print(json.dumps(event, allow_nan=False), file=WIRE, flush=True)

    def check(cmd):
        if not cmd or (cmd.get("v"), cmd.get("run_id"), cmd.get("attempt_id")) != (1, attempt, attempt):
            raise ValueError("disconnected or invalid protocol identity")
        return cmd["kind"], cmd["command_id"]

    commands = read_commands()
    try:
        deadline = time.monotonic()+30
        launch = next(commands)
        while launch is None:
            if time.monotonic() > deadline:
                raise TimeoutError("launch timeout")
            time.sleep(.01)
            launch = next(commands)
        kind, cid = check(launch)
        if kind != "launch" or launch["payload"] != {"task": "xl-push-v1", "seed": 42}:
            raise ValueError("unexpected launch")
        from .xl_scene import create, HOME
        env = create()
        video = None
        try:
            env.reset(seed=42)
            replies[cid] = ("launch", dict(command_id=cid, state="running", step=0))
            emit("ready", **replies[cid][1])
            heartbeat = time.monotonic()
            stopped = False
            while step < 61 and not stopped:
                start = time.monotonic()
                if start - heartbeat >= 1:
                    emit("heartbeat", step=step, paused=paused)
                    heartbeat = start
                cmd = next(commands)
                if cmd is None:
                    if paused:
                        time.sleep(.05)
                        continue
                else:
                    kind, cid = check(cmd)
                    if cid in replies:
                        if kind != replies[cid][0]:
                            raise ValueError("command id reused")
                        emit("ack", **replies[cid][1])
                        continue
                    if kind not in ("pause", "resume", "stop", "inspect"):
                        raise ValueError("unknown command")
                    if kind in ("pause", "resume"):
                        paused = kind == "pause"
                    stopped = kind == "stop"
                    state = "stopping" if stopped else ("paused" if paused else "running")
                    reply = dict(command_id=cid, state=state, step=step)
                    replies[cid] = kind, reply
                    emit("ack", **reply)
                    continue
                target = HOME[:6].copy()
                target[0] = -.005*step
                s = env.single_arm_step(target)
                if video is None:
                    video = Video(out/"push.mp4", env.control_freq)
                video.append(env.frame("detail"))
                step += 1
                if step == 1 or step % 5 == 0 or step == 61:
                    emit("metric", step=step, block_y_m=float(s["block"][1]),
                         contact_N=env.contact())
                time.sleep(max(0, .05-(time.monotonic()-start)))
        finally:
            try:
                meta = video.close() if video else None
            finally:
                env.close()
        result = dict(status="stopped" if stopped else "completed", steps=step,
                      attempt_id=attempt, video=meta)
        (out/"manifest.json").write_text(json.dumps(result), encoding="utf8")
        emit("finished", **result)
    except Exception as exc:
        traceback.print_exc()
        emit("error", reason=str(exc)[:512])
        raise SystemExit(1)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
