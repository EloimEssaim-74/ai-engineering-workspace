import os
from pathlib import Path

PLATFORM_ROOT = Path(__file__).resolve().parents[1]
ENG_ROOT = PLATFORM_ROOT.parent
WORKSPACE_ROOT = ENG_ROOT.parent
DEFAULT_CONFIG_DIR = PLATFORM_ROOT / "config"
DEFAULT_STATE_DIR = PLATFORM_ROOT / ".runtime"


def state_dir():
    value = os.environ.get("PLATFORM_STATE_DIR")
    return Path(value).expanduser().resolve() if value else DEFAULT_STATE_DIR
