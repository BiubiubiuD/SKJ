"""Read-only SKJ notification parsing; no write or command encoding."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias

Value: TypeAlias = bool | str
LEVELS = {0: "off", 1: "low", 2: "medium", 3: "high"}


def parse_notification(data: bytes) -> dict[str, Value | None]:
    """Parse complete aligned frames and reject invalid or unsupported fields.

    Do not accept truncated frames, arbitrary padding, or infer unavailable
    capabilities. Unknown level codes invalidate only that setting.
    """
    if not data or len(data) % 8:
        return {}
    result: dict[str, Value | None] = {}
    for i in range(0, len(data), 8):
        frame = data[i : i + 8]
        if frame[:3] != b"\xaa\x08\x88" or sum(frame[:7]) & 0xff != frame[7]:
            continue
        kind, first, second = frame[3:6]
        if kind == 1:
            result["occupied"] = bool(first & 2)
            result["night_light"] = bool(second & 4)
        elif kind == 2:
            result["water_level"] = LEVELS.get((first >> 5) & 7)
            result["seat_level"] = LEVELS.get((second >> 5) & 7)
            result["air_level"] = LEVELS.get((first >> 2) & 7)
    return result


@dataclass
class Status:
    """Keep freshness per entity; invalidate a previous value on unknown code."""

    fields: dict[str, tuple[Value, float]] = field(default_factory=dict)

    def accept(self, data: bytes, now: float) -> bool:
        updates = parse_notification(data)
        for name, value in updates.items():
            if value is None:
                self.fields.pop(name, None)
            else:
                self.fields[name] = (value, now)
        return bool(updates)

    def get(self, name: str, now: float, maximum_age: float) -> Value | None:
        item = self.fields.get(name)
        if item is None or not 0 <= now - item[1] < maximum_age:
            return None
        return item[0]

    def clear(self) -> None:
        self.fields.clear()
