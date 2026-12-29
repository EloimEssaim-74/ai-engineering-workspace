"""Pin, unpack and verify the ManiSkill XLeRobot asset in a local cache."""
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[4]
CACHE = ROOT / "assets"
MODEL = CACHE / "data/robots/xlerobot"
ARCHIVE = CACHE / "xlerobot-0.2.1.zip"
URL = "https://github.com/Vector-Wangel/ManiSkill-XLeRobot/archive/refs/tags/v0.2.1.zip"
DIGEST = "80c0e2f7fdfc305de41f71dd48558fcba533948f2eda4a9cac97a15cc10fd579"


def prepare_assets(download=False):
    CACHE.mkdir(exist_ok=True)
    if download and not ARCHIVE.exists():
        with urlopen(URL, timeout=120) as response:
            payload = response.read()
        if hashlib.sha256(payload).hexdigest() != DIGEST:
            raise ValueError("unexpected archive digest")
        with ARCHIVE.open("xb") as f:
            f.write(payload)
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("archive digest mismatch")
    hashes = {}
    with ZipFile(ARCHIVE) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            name = entry.filename.split("/", 1)[1]
            dest = (MODEL / name).resolve()
            if not dest.is_relative_to(MODEL.resolve()):
                raise ValueError(name)
            data = archive.read(entry)
            if not dest.exists() and download:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    f.write(data)
            if dest.read_bytes() != data:
                raise ValueError(f"changed asset: {name}")
            hashes[name] = hashlib.sha256(data).hexdigest()
    root = ET.parse(MODEL / "xlerobot.urdf").getroot()
    for mesh in root.findall(".//mesh"):
        path = (MODEL / mesh.get("filename")).resolve()
        if path.relative_to(MODEL.resolve()).as_posix() not in hashes:
            raise ValueError(path)
    os.environ["MS_ASSET_DIR"] = str(CACHE)
    return dict(url=URL, sha256=DIGEST, files=hashes, links=len(root.findall("link")),
                joints=[dict(j.attrib, parent=j.find("parent").get("link"),
                             child=j.find("child").get("link")) for j in root.findall("joint")])


if __name__ == "__main__":
    print(json.dumps(prepare_assets(True), indent=2))
