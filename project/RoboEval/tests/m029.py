"""Local integration checks. Only terminate processes created by this test."""
import json
from pathlib import Path
import subprocess
import threading
import time
import psutil
import imageio_ffmpeg as ffmpeg

ROOT = Path(__file__).resolve().parents[1]


def check(case):
    started = time.monotonic()
    p = subprocess.Popen([ROOT/"target/debug/roboeval-executor.exe"], cwd=ROOT,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    watchdog = threading.Timer(90, p.kill)
    watchdog.start()
    events = []
    children = []
    paused = None
    inspected = False

    def send(cmd):
        print(cmd, file=p.stdin, flush=True)

    try:
        if case == "early":
            send("stop")
        for line in p.stdout:
            event = json.loads(line)
            events.append(event)
            assert event["worker_seq"] == len(events)
            kind, data = event["kind"], event["payload"]
            if kind == "metric" and data["step"] == 5:
                children = psutil.Process(p.pid).children(recursive=True)
                assert children
                if case == "crash":
                    children[0].kill()
                elif case == "parent":
                    p.kill()
                elif case in ("resume", "stop"):
                    send("pause")
            if kind == "ack" and data["state"] == "paused":
                if paused is None:
                    paused = data["step"]
                else:
                    assert data["step"] == paused
                    inspected = True
                    send(case)
            if kind == "heartbeat" and data["paused"] and not inspected:
                assert data["step"] == paused
                if not any(e["kind"] == "heartbeat" and e["payload"]["paused"]
                           for e in events[:-1]):
                    send("inspect")
            if kind == "ack" and data["state"] in ("running", "stopping"):
                paused = None
            if kind == "metric":
                assert paused is None
        rc = p.wait(timeout=8)
        out = ROOT/"artifacts"/events[0]["attempt_id"]
        assert not psutil.wait_procs(children, timeout=5)[1], "orphan process"
        print(case, out.name, rc, len(events), round(time.monotonic()-started, 2), flush=True)
        if case == "parent":
            assert rc and not (out/"result.json").exists()
            return
        result = json.loads((out/"result.json").read_text())
        if case == "crash":
            assert rc and result["status"] == "failed" and "artifact" not in result
            return
        assert rc == 0 and events[-1]["kind"] == "finished"
        assert events == [json.loads(x) for x in (out/"events.jsonl").read_text().splitlines()]
        if case in ("stop", "resume"):
            assert inspected
        if case == "early":
            assert result["status"] == "stopped" and result["artifact"] is None
            return
        artifact = result["artifact"]
        frames = ffmpeg.read_frames(str(out/artifact["path"]))
        assert next(frames)["size"] == (640, 640)
        count = sum(1 for _ in frames)
        assert count == artifact["frames"]
        if case == "stop":
            assert 5 <= count < 61 and result["status"] == "stopped"
        else:
            assert count == 61 and result["status"] == "completed"
            assert [e for e in events if e["kind"] == "metric"][-1]["payload"]["block_y_m"] > 0
    finally:
        watchdog.cancel()
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stdin.close()
        p.stdout.close()


if __name__ == "__main__":
    for name in ("resume", "stop", "crash", "parent", "early"):
        check(name)
