"""Finding a face in a photo and turning it into a number list that can be compared.

The real engine is OpenCV's YuNet (finds the face and five landmarks) and SFace (a 128-number face
signature); both are small, free and Apache-licensed (download them with
`python -m app.scripts.get_face_models`). Photos are analysed in memory and never stored by this
module. `FakeFaceEngine` accepts everything: for local development and tests only.
"""

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True)
class FaceInfo:
    score: float  # how sure the detector is that this is a face (0 to 1)
    width_share: float  # the face's width as a share of the photo's width
    yaw: float  # 0 = looking at the camera; about +-0.3 and beyond = head turned
    sharpness: float  # higher is sharper (variance of the Laplacian over the face)
    embedding: tuple[float, ...]  # 128 numbers; compare with `similarity`


class FaceEngine(Protocol):
    available: bool

    def analyze(self, data: bytes, hint: str | None = None) -> list[FaceInfo]:
        """Every face found. `hint` ("straight", "left", "right") is only for the fake engine."""
        ...


def similarity(a: tuple[float, ...] | list[float], b: tuple[float, ...] | list[float]) -> float:
    """Cosine similarity: 1 is the same face, around 0 is two different people."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


class OpenCvFaceEngine:
    MODELS = ("face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx")

    def __init__(self, models_dir: str) -> None:
        self.dir = Path(models_dir)
        self.available = all((self.dir / m).is_file() for m in self.MODELS)
        self._lock = threading.Lock()  # OpenCV's model objects are not safe to share across threads
        self._detector = self._recognizer = None

    def _load(self):  # type: ignore[no-untyped-def]
        if self._detector is None:
            import cv2

            self._detector = cv2.FaceDetectorYN.create(
                str(self.dir / self.MODELS[0]), "", (320, 320), 0.8, 0.3, 50
            )
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.dir / self.MODELS[1]), "")

    def analyze(self, data: bytes, hint: str | None = None) -> list[FaceInfo]:
        import cv2
        import numpy as np

        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return []
        h, w = image.shape[:2]
        if max(h, w) > 1280:  # the detector is quick enough at this size
            k = 1280 / max(h, w)
            image = cv2.resize(image, (int(w * k), int(h * k)))
            h, w = image.shape[:2]
        with self._lock:
            self._load()
            assert self._detector is not None and self._recognizer is not None
            self._detector.setInputSize((w, h))
            _, found = self._detector.detect(image)
            faces: list[FaceInfo] = []
            for f in [] if found is None else found:
                x, y, fw, fh = (int(max(0, v)) for v in f[:4])
                landmarks = f[4:14].reshape(5, 2)  # right eye, left eye, nose, mouth corners
                eye_mid_x = (landmarks[0][0] + landmarks[1][0]) / 2
                eye_gap = abs(landmarks[1][0] - landmarks[0][0]) or 1.0
                crop = cv2.cvtColor(image[y : y + fh, x : x + fw], cv2.COLOR_BGR2GRAY)
                sharp = float(cv2.Laplacian(crop, cv2.CV_64F).var()) if crop.size else 0.0
                signature = self._recognizer.feature(self._recognizer.alignCrop(image, f))
                faces.append(
                    FaceInfo(
                        score=float(f[14]), width_share=fw / w,
                        yaw=float((landmarks[2][0] - eye_mid_x) / eye_gap), sharpness=sharp,
                        embedding=tuple(float(v) for v in signature.flatten()),
                    )
                )  # fmt: skip
        return faces


class FakeFaceEngine:
    """Development and tests: every photo has one good face, the same person every time, turned
    as the step asks. Never accepted outside dev (see the settings check)."""

    available = True
    _YAW = {"straight": 0.0, "left": 0.5, "right": -0.5}
    _SAME = tuple(1.0 if i == 0 else 0.0 for i in range(128))

    def analyze(self, data: bytes, hint: str | None = None) -> list[FaceInfo]:
        return [FaceInfo(0.99, 0.5, self._YAW.get(hint or "straight", 0.0), 500.0, self._SAME)]


class NoFaceEngine:
    """Face checks switched off: every request waits for an admin."""

    available = False

    def analyze(self, data: bytes, hint: str | None = None) -> list[FaceInfo]:
        return []


_engine: FaceEngine | None = None


def get_face_engine() -> FaceEngine:
    global _engine
    if _engine is None:
        s = get_settings()
        if s.face_backend == "fake":
            _engine = FakeFaceEngine()
        elif s.face_backend == "off":
            _engine = NoFaceEngine()
        else:
            _engine = OpenCvFaceEngine(s.face_models_dir)
    return _engine


def set_face_engine(engine: FaceEngine | None) -> None:
    """For tests: swap the engine (None goes back to the configured one)."""
    global _engine
    _engine = engine
