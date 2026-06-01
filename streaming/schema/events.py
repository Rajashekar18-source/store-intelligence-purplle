from __future__ import annotations
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class EventType(str, Enum):
    PERSON_DETECTED  = "person_detected"
    ZONE_ENTERED     = "zone_entered"
    ZONE_EXITED      = "zone_exited"
    DWELL_ALERT      = "dwell_alert"
    CROWD_ALERT      = "crowd_alert"


class Severity(str, Enum):
    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"


class BBox(BaseModel):
    x: int; y: int; w: int; h: int


class StoreEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: EventType
    camera_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    track_id: Optional[int] = None
    bbox: Optional[BBox] = None
    confidence: Optional[float] = None
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None
    dwell_seconds: Optional[float] = None
    crowd_count: Optional[int] = None
    severity: Optional[Severity] = None
    alert_message: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def is_alert(self):
        return self.event_type in {EventType.DWELL_ALERT, EventType.CROWD_ALERT}


def make_detection_event(camera_id, track_id, bbox, confidence, zone_id=None, zone_name=None):
    x1,y1,x2,y2 = bbox
    return StoreEvent(
        event_type=EventType.PERSON_DETECTED,
        camera_id=camera_id, track_id=track_id,
        bbox=BBox(x=x1,y=y1,w=x2-x1,h=y2-y1),
        confidence=confidence, zone_id=zone_id, zone_name=zone_name,
    )


def make_dwell_alert(camera_id, track_id, zone_id, zone_name, dwell_seconds, threshold):
    return StoreEvent(
        event_type=EventType.DWELL_ALERT,
        camera_id=camera_id, track_id=track_id,
        zone_id=zone_id, zone_name=zone_name,
        dwell_seconds=dwell_seconds, severity=Severity.MEDIUM,
        alert_message=f"Track {track_id} in {zone_name} for {dwell_seconds:.0f}s (limit: {threshold:.0f}s)",
    )


def make_crowd_alert(camera_id, zone_id, zone_name, crowd_count, max_capacity):
    sev = Severity.CRITICAL if crowd_count > max_capacity * 1.5 else Severity.HIGH
    return StoreEvent(
        event_type=EventType.CROWD_ALERT,
        camera_id=camera_id, zone_id=zone_id, zone_name=zone_name,
        crowd_count=crowd_count, severity=sev,
        alert_message=f"Zone '{zone_name}' has {crowd_count} people (capacity: {max_capacity})",
    )