from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional
import numpy as np


@dataclass
class Detection:
    bbox: tuple[int, int, int, int]
    confidence: float
    class_id: int = 0
    class_name: str = "person"
    frame_id: int = 0
    camera_id: str = "cam_00"
    timestamp_ms: float = field(default_factory=lambda: time.time() * 1000)

    @property
    def center(self):
        x1, y1, x2, y2 = self.bbox
        return (x1 + x2) / 2, (y1 + y2) / 2


class PersonDetector:
    def __init__(self, confidence=0.45):
        self.confidence = confidence
        self._frame_count = 0
        self._total_ms = 0.0
        self._mock = True
        print("[Detector] Running in mock mode (no GPU needed)")

    def detect(self, frame, camera_id="cam_00", frame_id=0):
        t0 = time.perf_counter()
        detections = self._mock_detect(frame, camera_id, frame_id)
        self._total_ms += (time.perf_counter() - t0) * 1000
        self._frame_count += 1
        return detections

    def _mock_detect(self, frame, camera_id, frame_id):
        rng = np.random.default_rng(frame_id)
        h, w = frame.shape[:2]
        n = rng.integers(1, 5)
        detections = []
        for _ in range(n):
            x1 = int(rng.uniform(0, w * 0.7))
            y1 = int(rng.uniform(0, h * 0.5))
            bw = int(rng.uniform(40, 100))
            bh = int(rng.uniform(100, 200))
            conf = float(rng.uniform(0.5, 0.99))
            if conf >= self.confidence:
                detections.append(Detection(
                    bbox=(x1, y1, min(x1+bw, w), min(y1+bh, h)),
                    confidence=conf,
                    camera_id=camera_id,
                    frame_id=frame_id,
                ))
        return detections

    @property
    def avg_inference_ms(self):
        return self._total_ms / self._frame_count if self._frame_count else 0.0