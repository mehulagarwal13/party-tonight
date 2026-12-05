"""Download the two small face models (free, Apache-2.0, from the OpenCV model zoo).

    python -m app.scripts.get_face_models

They go to api/models/face (or FACE_MODELS_DIR). Run it once per server, and check the sizes and
checksums it prints. Without them face checks cannot run, and every request waits for an admin.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

from app.core.config import get_settings

BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
FILES = {
    "face_detection_yunet_2023mar.onnx": (
        f"{BASE}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{BASE}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def main() -> int:
    target = Path(get_settings().face_models_dir)
    target.mkdir(parents=True, exist_ok=True)
    for name, (url, sha) in FILES.items():
        path = target / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            print(f"ok       {name} (already here)")
            continue
        print(f"fetching {name} ...")
        data = urllib.request.urlopen(url, timeout=120).read()  # noqa: S310 - a fixed https URL
        if hashlib.sha256(data).hexdigest() != sha:
            print(f"FAILED   {name}: the file does not match the expected checksum")
            return 1
        path.write_bytes(data)
        print(f"ok       {name} ({len(data) / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
