from __future__ import annotations
import time
from dataclasses import dataclass
from typing import Optional
from pipeline.tracking.tracker import Track


@dataclass
class Zone:
    zone_id: str
    name: str
    polygon: list[tuple[int, int]]
    category: str = "general"
    max_capacity: int = 20
    dwell_alert_seconds: float = 300.0

    def contains(self, point):
        px, py = point
        n = len(self.polygon)
        inside = False
        j = n - 1
        for i in range(n):
            xi, yi = self.polygon[i]
            xj, yj = self.polygon[j]
            if (yi > py) != (yj > py) and px < (xj-xi)*(py-yi)/(yj-yi)+xi:
                inside = not inside
            j = i
        return inside


class ZoneClassifier:
    def __init__(self, zones: list[Zone]):
        self.zones = {z.zone_id: z for z in zones}

    def classify(self, track: Track) -> Optional[Zone]:
        x1, y1, x2, y2 = track.bbox
        foot = ((x1+x2)/2, float(y2))
        for zone in self.zones.values():
            if zone.contains(foot):
                return zone
        return None

    def assign_zones(self, tracks):
        results = []
        for track in tracks:
            zone = self.classify(track)
            zone_id = zone.zone_id if zone else None
            if zone_id != track.zone_id:
                track.zone_id = zone_id
                track.zone_entered_at = time.time() if zone else None
            results.append((track, zone))
        return results

    def get_zone_occupancy(self, tracks):
        counts = {zid: 0 for zid in self.zones}
        for track in tracks:
            if track.zone_id and track.zone_id in counts:
                counts[track.zone_id] += 1
        return counts

    def get_zone(self, zone_id):
        return self.zones.get(zone_id)