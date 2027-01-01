"""SAPIEN viewer with Windows terminal control, independent of window focus."""
import argparse
import msvcrt
from time import perf_counter, sleep

from PIL import Image
from .xl_record import Video, encode, run_dir
from .xl_scene import ARM, OTHER, ORDER, create

HELP = """Focus this terminal for controls; orbit in the SAPIEN window.
Space play/pause | Enter one tick | Tab arm | 1..5 joint | G gripper
Up/Down or +/- adjust | [ ] cycle all diagnostic joints | R reset
C overview/detail | P PNG | V video | F scripted push | S state | Esc quit"""


def read_key():
    if not msvcrt.kbhit():
        return ""
    key = msvcrt.getwch()
    if key in ("\x00", "\xe0"):
        return {"H": "+", "P": "-"}.get(msvcrt.getwch(), "")
    return key.lower()


def show(e, joint):
    s = e.state()
    print(f"{joint} target={e.target[ORDER.index(joint)]:.4f} "
          f"actual={s['q'][ORDER.index(joint)]:.4f} TCP1={s['tcp1'].round(4)} "
          f"TCP2={s['tcp2'].round(4)} force={e.contact():.3f} N", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="short scripted viewer check")
    args = parser.parse_args()
    out = run_dir("viewer")
    e = create()
    video = None
    try:
        e.reset(seed=42)
        viewer = e.render_human()
        camera = "bench"

        def position():
            viewer.set_camera_pose(e._human_render_cameras[camera].camera.global_pose[0].sp)

        position()
        if args.smoke:
            # Exercise the same selection callbacks as a viewport click.
            for name in ("Fixed_Jaw", "Fixed_Jaw_2", "base_link"):
                entity = e.links[name]._objs[0].entity
                viewer.select_entity(entity)
                e.render_human()
                if viewer.selected_entity != entity:
                    raise RuntimeError(f"selection failed: {name}")
                print("Selected", name)
            viewer.select_entity(None)
            e.render_human()
        print(HELP)
        arm, joint = ARM, ARM[0]
        playing = False
        push_step = None
        counter = 0
        deadline = perf_counter()
        script = iter(["+", "\r", "\t", "2", "-", "\r", "g", "r", "c", "p", "v",
                       "f"] + [""]*65 + ["v", "s", "\x1b"])
        while not viewer.closed:
            key = next(script) if args.smoke else read_key()
            if key == "\x1b":
                break
            if key == " ":
                playing = not playing
            elif key == "\t":
                arm = OTHER if arm == ARM else ARM
                joint = arm[0]
            elif key in ("1", "2", "3", "4", "5"):
                joint = arm[int(key)-1]
            elif key in ("[", "]"):
                joint = ORDER[(ORDER.index(joint)+(1 if key == "]" else -1)) % len(ORDER)]
            elif key in ("+", "-", "=", "g"):
                try:
                    if key == "g":
                        joint = arm[-1]
                        value = .1 if e.target[ORDER.index(joint)] > .4 else .7
                        e.command(joint, value, diagnostic=True)
                    else:
                        amount = .005 if joint.startswith("root") else .025
                        e.command(joint, -amount if key == "-" else amount,
                                  delta=True, diagnostic=True)
                except ValueError as exc:
                    print(exc)
            elif key in ("r", "f"):
                e.reset(seed=42)
                playing = key == "f"
                push_step = 0 if playing else None
                arm, joint = ARM, ARM[0]
            elif key == "c":
                camera = "detail" if camera == "bench" else "bench"
                position()
            elif key == "p":
                counter += 1
                Image.fromarray(e.frame(camera)).save(out/f"view-{counter}.png")
            elif key == "v":
                if video is None:
                    counter += 1
                    video = Video(out/f"view-{counter}.mp4", e.control_freq)
                    print("Recording starts on next simulation step")
                else:
                    current, video = video, None
                    if current.count:
                        print(current.close())
                    else:
                        current.writer.close()
                        print("No steps recorded")
            if playing or key == "\r":
                if push_step is not None:
                    e.command("Rotation", -.005*push_step)
                    push_step += 1
                    if push_step == 61:
                        playing, push_step = False, None
                e.tick()
                if video:
                    video.append(e.frame(camera))
            if key or (playing and push_step is not None and push_step % 10 == 0):
                show(e, joint)
            e.render_human()
            deadline = max(perf_counter(), deadline + 1/e.control_freq)
            sleep(max(0, deadline-perf_counter()))
        if args.smoke:
            if e.state()["block"][1] < 0 or video is not None:
                raise RuntimeError("viewer script interrupted")
            (out/"smoke.json").write_text(encode(e.state()), encoding="utf8")
    finally:
        try:
            if video:
                if video.count:
                    video.close()
                else:
                    video.writer.close()
        finally:
            e.close()


if __name__ == "__main__":
    main()
