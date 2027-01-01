"""Windows single-environment adapter. Import after asset preparation."""
from .xl_assets import CACHE, prepare_assets

MANIFEST = prepare_assets()

import numpy as np
import torch
import sapien
from mani_skill import ASSET_DIR
from mani_skill.agents.controllers import PDJointPosControllerConfig
from mani_skill.agents.registration import register_agent
from mani_skill.agents.robots.xlerobot import Xlerobot
from mani_skill.envs.tasks.empty_env import EmptyEnv
from mani_skill.sensors.camera import CameraConfig
from mani_skill.utils import sapien_utils
from mani_skill.utils.building.actors import build_box, build_cube

if ASSET_DIR != CACHE / "data":
    raise RuntimeError("Launch the XLeRobot module in a fresh interpreter")

ARM = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw")
OTHER = tuple(name + "_2" for name in ARM)
HEAD = ("head_pan_joint", "head_tilt_joint")
BASE = ("root_x_axis_joint", "root_y_axis_joint", "root_z_rotation_joint")
ORDER = ARM + OTHER + HEAD + BASE
HOME = np.array([0, 1, 1, 1, 1.57, .2] * 2 + [0] * 5, dtype=np.float32)
HEIGHT = .79
BLOCK = [.241, -.055, HEIGHT + .025]


@register_agent()
class BenchRobot(Xlerobot):
    uid = "roboeval_xl"

    @property
    def _controller_configs(self):
        # All targets use SI units, independent of the URDF joint traversal.
        return {"bench": PDJointPosControllerConfig(
            list(ORDER), None, None, [2000]*5+[50]+[2000]*5+[50, 200, 200]+[1e5]*3,
            [60]*5+[5]+[60]*5+[5, 10, 10]+[3000]*3,
            [100]*5+[3]+[100]*5+[3, 10, 10]+[1e5]*3, normalize_action=False)}


class Bench(EmptyEnv):
    def _setup_viewer(self):
        from sapien.wrapper.pinocchio_model import PinocchioModel
        from sapien.utils.viewer.path_window import PathWindow
        from sapien.utils.viewer.transform_window import TransformWindow

        if PinocchioModel is None:
            # TransformWindow creates IK even when its IK checkbox is off.
            # PathWindow requires TransformWindow. Leave shared defaults intact.
            self._viewer.plugins = [
                p for p in self._viewer.plugins
                if not isinstance(p, (TransformWindow, PathWindow))
            ]
            print("Pinocchio unavailable: Transform and Path panels disabled.")
        super()._setup_viewer()

    @property
    def _default_human_render_camera_configs(self):
        pose = sapien_utils.look_at([1.55, -1.3, 1.45], [0, 0, .68])
        close = sapien_utils.look_at([.76, -.54, 1.18], [.21, 0, .86])
        return [CameraConfig("bench", pose, 640, 640, .85, .01, 10),
                CameraConfig("detail", close, 640, 640, .85, .01, 10)]

    def _load_scene(self, options):
        super()._load_scene(options)
        self.table = build_box(self.scene, [.22, .45, .025], [.5,.36,.2,1],
                               "table", body_type="static",
                               initial_pose=sapien.Pose([.397, 0, HEIGHT-.025]))
        for i, x in enumerate((.202, .592)):
            for j, y in enumerate((-.415, .415)):
                h = (HEIGHT-.05)/2
                build_box(self.scene, [.018,.018,h], [.22,.24,.26,1],
                          f"leg_{i}_{j}", body_type="static",
                          initial_pose=sapien.Pose([x,y,h]))
        self.block = build_cube(self.scene, .025, [.9,.08,.02,1], "block",
                                initial_pose=sapien.Pose(BLOCK))

    def _initialize_episode(self, env_idx, options):
        robot = self.agent.robot
        names = [j.name for j in robot.get_active_joints()]
        if sorted(names) != sorted(ORDER):
            raise ValueError(names)
        self.indices = [names.index(n) for n in ORDER]
        self.limits = robot.get_qlimits()[0, self.indices].numpy().copy()
        self.target = HOME.copy()
        self.agent.reset(HOME[np.argsort(self.indices)])
        self.block.set_pose(sapien.Pose(BLOCK))
        self.links = {link.name: link for link in robot.get_links()}

    def state(self):
        robot = self.agent.robot
        result = {"q": robot.get_qpos()[0, self.indices].numpy().copy(),
                  "v": robot.get_qvel()[0, self.indices].numpy().copy(),
                  "block": self.block.pose.p[0].numpy().copy()}
        for i, suffix in enumerate(("", "_2"), 1):
            fixed = self.links["Fixed_Jaw_tip"+suffix].pose
            moving = self.links["Moving_Jaw_tip"+suffix].pose
            result[f"tcp{i}"] = ((fixed.p + moving.p) / 2)[0].numpy()
            result[f"quat{i}"] = fixed.q[0].numpy().copy()
            result[f"gap{i}"] = torch.linalg.norm(fixed.p - moving.p).item()
        return result

    def command(self, name, value, *, delta=False, diagnostic=False):
        if name not in (ORDER if diagnostic else ARM):
            raise ValueError(f"joint unavailable: {name}")
        i = ORDER.index(name)
        value = float(value) + (self.target[i] if delta else 0)
        if not np.isfinite(value) or not self.limits[i,0] <= value <= self.limits[i,1]:
            raise ValueError(f"{name} out of range: {value}")
        if name in BASE and abs(value) > .1:
            raise ValueError("base diagnostic range exceeded")
        self.target[i] = value

    def tick(self):
        self.step(self.target.copy())
        return self.state()

    def frame(self, camera="bench"):
        return self.render_rgb_array(camera)[0].cpu().numpy().copy()

    def contact(self, *, table=False):
        actor = self.table if table else self.block
        return max(self.scene.get_pairwise_contact_forces(
            actor, self.links[name]).norm().item()
            for name in ("Fixed_Jaw", "Moving_Jaw"))

    def single_arm_step(self, action, *, delta=False):
        """Task-facing six-axis target; hold all other joints at HOME."""
        target = np.asarray(action, dtype=np.float32)
        if target.shape != (len(ARM),):
            raise ValueError("expected 5 arm targets plus jaw")
        if delta:
            target = target + self.target[:6]
        lo, hi = self.limits[:6].T
        if not np.isfinite(target).all() or (target < lo).any() or (target > hi).any():
            raise ValueError("invalid arm target")
        self.target[:] = HOME
        self.target[:6] = target
        return self.tick()


def create():
    return Bench(robot_uids=BenchRobot.uid, sim_backend="cpu", render_backend="cpu",
                 obs_mode="state", control_mode="bench", render_mode="rgb_array",
                 reward_mode="none")
