from __future__ import annotations
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import numpy as np
from pipeline.detection.detector import Detection


class TrackState(Enum):
    TENTATIVE = "tentative"
    CONFIRMED = "confirmed"
    LOST = "lost"
    REMOVED = "removed"


@dataclass
class Track:
    track_id: int
    bbox: tuple[int, int, int, int]
    state: TrackState = TrackState.TENTATIVE
    hits: int = 1
    misses: int = 0
    camera_id: str = "cam_00"
    zone_id: Optional[str] = None
    zone_entered_at: Optional[float] = None
    first_seen_at: float = field(default_factory=time.time)
    last_seen_at: float = field(default_factory=time.time)
    confidence: float = 1.0
    _velocity: tuple = field(default=(0.0, 0.0), repr=False)

    def update(self, det: Detection):
        prev = self.center
        self.bbox = det.bbox
        self.confidence = det.confidence
        self.hits += 1
        self.misses = 0
        self.last_seen_at = time.time()
        cur = self.center
        self._velocity = (cur[0] - prev[0], cur[1] - prev[1])
        if self.hits >= 3:
            self.state = TrackState.CONFIRMED

    def predict(self):
        x1, y1, x2, y2 = self.bbox
        dx, dy = self._velocity
        return int(x1+dx), int(y1+dy), int(x2+dx), int(y2+dy)

    def mark_missed(self, max_age):
        self.misses += 1
        if self.misses > max_age:
            self.state = TrackState.REMOVED
        elif self.state == TrackState.CONFIRMED:
            self.state = TrackState.LOST

    @property
    def center(self):
        x1, y1, x2, y2 = self.bbox
        return (x1+x2)/2, (y1+y2)/2

    @property
    def dwell_seconds(self):
        return time.time() - self.first_seen_at

    @property
    def is_active(self):
        return self.state in (TrackState.TENTATIVE, TrackState.CONFIRMED)


def _iou(a, b):
    ax1,ay1,ax2,ay2 = a
    bx1,by1,bx2,by2 = b
    ix1,iy1 = max(ax1,bx1), max(ay1,by1)
    ix2,iy2 = min(ax2,bx2), min(ay2,by2)
    if ix2<=ix1 or iy2<=iy1:
        return 0.0
    inter = (ix2-ix1)*(iy2-iy1)
    union = (ax2-ax1)*(ay2-ay1)+(bx2-bx1)*(by2-by1)-inter
    return inter/union if union else 0.0


class ByteTracker:
    def __init__(self, iou_threshold=0.3, max_age=30):
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self._tracks: list[Track] = []
        self._next_id = 1

    def update(self, detections: list[Detection]) -> list[Track]:
        active = [t for t in self._tracks if t.is_active]
        matched_t, matched_d = set(), set()

        for ti, track in enumerate(active):
            pred = track.predict()
            best_iou, best_di = 0, -1
            for di, det in enumerate(detections):
                if di in matched_d:
                    continue
                iou = _iou(pred, det.bbox)
                if iou > best_iou:
                    best_iou, best_di = iou, di
            if best_iou >= self.iou_threshold:
                track.update(detections[best_di])
                matched_t.add(ti)
                matched_d.add(best_di)

        for ti, track in enumerate(active):
            if ti not in matched_t:
                track.mark_missed(self.max_age)

        for di, det in enumerate(detections):
            if di not in matched_d:
                self._tracks.append(Track(
                    track_id=self._next_id,
                    bbox=det.bbox,
                    camera_id=det.camera_id,
                    confidence=det.confidence,
                ))
                self._next_id += 1

        self._tracks = [t for t in self._tracks if t.state != TrackState.REMOVED]
        return [t for t in self._tracks if t.is_active]

    @property
    def active_count(self):
        return sum(1 for t in self._tracks if t.state == TrackState.CONFIRMED)