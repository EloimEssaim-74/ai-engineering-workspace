"""Per-run evidence and streaming RGB recording."""
from datetime import datetime
import json
from pathlib import Path

import imageio_ffmpeg as ffmpeg
import numpy as np


def run_dir(prefix):
    path = Path("artifacts") / (prefix + datetime.now().strftime("-%Y%m%d-%H%M%S-%f"))
    path.mkdir(parents=True)
    print(path.resolve(), flush=True)
    return path


def encode(data):
    return json.dumps(data, default=lambda x: x.tolist(), allow_nan=False)


class Video:
    def __init__(self, path, fps):
        self.path = str(path)
        self.writer = ffmpeg.write_frames(self.path, (640, 640), fps=fps)
        next(self.writer)
        self.count = 0

    def append(self, frame):
        if frame.shape != (640, 640, 3) or frame.dtype != np.uint8 or np.ptp(frame) < 10:
            raise ValueError("invalid RGB frame")
        self.writer.send(frame.tobytes())
        self.count += 1

    def close(self):
        self.writer.close()
        reader = ffmpeg.read_frames(self.path)
        meta = next(reader)
        if not self.count or sum(1 for _ in reader) != self.count or meta["size"] != (640,640):
            raise ValueError("MP4 decode mismatch")
        return dict(frames=self.count, fps=meta["fps"], size=meta["size"])
