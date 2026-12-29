"""M02.1–7 regression suite, one CPU environment at a time."""
import platform
import subprocess
import sys
import traceback
from time import perf_counter

import numpy as np
import psutil
from PIL import Image

from .xl_record import Video, encode, run_dir
from .xl_scene import BLOCK, HEIGHT, HOME, MANIFEST, ORDER, create


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def gpu():
    try:
        return subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used",
             "--format=csv,noheader"], timeout=5, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def finite(s):
    require(all(np.isfinite(x).all() for x in s.values()), "non-finite state")


def motion(e, report):
    tests = []
    for i, name in enumerate(ORDER):
        for direction in (-1, 1):
            e.reset(seed=42)
            delta = direction * (.01 if i >= 14 else .025)
            e.command(name, delta, delta=True, diagnostic=True)
            for _ in range(30):
                state = e.tick()
                finite(state)
            q = state["q"]
            error = float(abs(q[i] - e.target[i]))
            other = float(np.max(abs(np.delete(q - HOME, i))))
            tests.append(dict(name=name, delta=delta, actual=q[i]-HOME[i],
                              error=error, other=other))
            require(direction*(q[i]-HOME[i]) > abs(delta)*.5 and
                    error < .05 and other < .01, tests[-1])
    report["directions"] = tests
    e.reset(seed=42)
    for name, value in [("Jaw", -1), ("Rotation", 5), ("Pitch", np.nan),
                        ("Jaw_2", .3), ("root_x_axis_joint", .01)]:
        try:
            e.command(name, value)
        except ValueError:
            continue
        raise AssertionError(name)
    require(np.array_equal(e.target, HOME), "rejected action changed target")
    gaps = []
    for _ in range(10):
        pair = []
        for target in (.7, .1):
            for jaw in ("Jaw", "Jaw_2"):
                e.command(jaw, target, diagnostic=True)
            for _ in range(35):
                state = e.tick()
            pair.append([state["gap1"], state["gap2"]])
        require(np.all(np.subtract(*pair) > .025), pair)
        gaps.append(pair)
    report["gripper_m"] = gaps
    e.reset(seed=42)
    for bad in ([0]*17, [0]*5, [0]*5+[np.nan], [10]*6):
        try:
            e.single_arm_step(bad)
        except ValueError:
            continue
        raise AssertionError("invalid task action accepted")
    for i in range(50):
        state = e.single_arm_step([0, -.004, 0, 0, 0, 0], delta=True)
        force = e.contact(table=True)
        if force > .01:
            report["table_contact"] = dict(step=i+1, force_N=force, tcp=state["tcp1"])
            require(state["tcp1"][2] >= HEIGHT, "TCP below tabletop")
            break
    else:
        raise AssertionError("table contact missing")


def push(e, out, report):
    e.reset(seed=42)
    for _ in range(61):
        idle = e.tick()
    drift = float(np.linalg.norm(idle["block"] - BLOCK))
    require(drift < .001, drift)
    traces = []
    for repeat in range(2):
        e.reset(seed=42)
        trace = []
        if repeat == 0:
            Image.fromarray(e.frame()).save(out/"robot.png")
            video = Video(out/"push.mp4", e.control_freq)
            start = perf_counter()
        try:
            with (out/f"push-{repeat}.jsonl").open("x", encoding="utf8") as log:
                for i in range(61):
                    target = HOME[:6].copy()
                    target[0] = -.005*i
                    s = e.single_arm_step(target)
                    finite(s)
                    force = e.contact()
                    trace.append(np.r_[s["q"], s["block"], s["tcp1"], force])
                    print(encode(dict(step=i, target=e.target, force_N=force, **s)), file=log)
                    if repeat == 0:
                        frame = e.frame("detail")
                        video.append(frame)
                        if i in (0,30,60):
                            Image.fromarray(frame).save(out/f"push-{i}.png")
        finally:
            if repeat == 0:
                report["capture_fps"] = 61/(perf_counter()-start)
                report["video"] = video.close()
        traces.append(np.array(trace))
    t = traces[0]
    report.update(no_push_drift_m=drift, peak_N=t[:,-1].max(),
                  push_dy_m=t[-1,18]-BLOCK[1], base_drift=abs(t[:,14:17]).max(),
                  passive_arm_drift=abs(t[:,6:12]-HOME[6:12]).max(),
                  replay_max_diff=abs(t-traces[1]).max())
    require(report["peak_N"] > .01 and report["push_dy_m"] > .03 and
            abs(t[:,19]-BLOCK[2]).max() < .005, "push/contact")
    require(report["base_drift"] < .001 and report["passive_arm_drift"] < .01, "hold")
    require(report["replay_max_diff"] < .001, "repeatability")
    require(not np.array_equal(np.asarray(Image.open(out/"push-0.png")),
                               np.asarray(Image.open(out/"push-60.png"))), "frozen")


def endurance(e, report):
    start = perf_counter()
    for i in range(100):
        e.command("Rotation", .05)
        e.tick()
        e.reset(seed=42)
        s = e.state()
        require(np.allclose(s["q"], HOME, atol=1e-5) and np.max(abs(s["v"])) < 1e-5
                and np.allclose(s["block"], BLOCK, atol=1e-5)
                and np.array_equal(e.target, HOME), f"reset {i}")
    report["reset_cycle_ms"] = (perf_counter()-start)*10
    process = psutil.Process()
    samples = []
    process.cpu_percent()
    start = perf_counter()
    hold = 0.
    for i in range(11000):
        if i >= 1000:
            e.command("Rotation", .08*np.sin((i-1000)*.02))
        s = e.tick()
        finite(s)
        if i < 1000:
            hold = max(hold, np.max(abs(s["q"]-HOME)))
        if (i+1)%1000 == 0:
            samples.append(dict(step=i+1, rss_mib=process.memory_info().rss/2**20,
                                cpu_percent=process.cpu_percent(), gpu=gpu()))
            print(samples[-1], flush=True)
    report.update(hold_error=hold, samples=samples, sps=11000/(perf_counter()-start))
    require(hold < .01 and max(x["rss_mib"] for x in samples)-samples[0]["rss_mib"] < 100,
            "static drift or RSS growth")


def main():
    out = run_dir("m02")
    report = dict(python=sys.executable, version=platform.python_version(), seed=42,
                  backend="cpu", load_seconds=[], order=ORDER)
    (out/"assets.json").write_text(encode(MANIFEST), encoding="utf8")
    try:
        for i in range(10):
            start = perf_counter()
            e = create()
            try:
                e.reset(seed=42)
                report["load_seconds"].append(perf_counter()-start)
                finite(e.state())
                if i == 9:
                    report.update(indices=e.indices, control_hz=e.control_freq, sim_hz=e.sim_freq,
                                  limits=[[float(x) if np.isfinite(x) else None for x in row]
                                          for row in e.limits])
                    for test in (motion, push, endurance):
                        print(test.__name__, flush=True)
                        if test is push:
                            test(e, out, report)
                        else:
                            test(e, report)
            finally:
                e.close()
    except BaseException:
        report["failure"] = traceback.format_exc()
        (out/"failed.json").write_text(encode(report), encoding="utf8")
        raise
    (out/"passed.json").write_text(encode(report), encoding="utf8")
    print("M02.1-7 automated checks passed")


if __name__ == "__main__":
    main()
