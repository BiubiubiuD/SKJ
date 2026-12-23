"""Typed SKJ command allowlist from the verified Android APP.

No raw command input, unknown opcodes, or inferred capabilities.
"""
from dataclasses import dataclass

from .protocol import Value


class CommandRejected(ValueError):
    """A command that is not known or is unsafe in current state."""


@dataclass(frozen=True)
class Command:
    opcode: int
    parameter: int
    required_seated: bool | None = None
    requires_commissioning: bool = False


# The original app has no parameters for these requests.
ACTIONS = {
    "small_flush": Command(0x17, 0, False, True),
    "large_flush": Command(0x07, 0, False, True),
    "rear_wash": Command(0x02, 0, True, True),
    "front_wash": Command(0x01, 0, True, True),
    "dry": Command(0x04, 0, True, True),
    "lid_toggle": Command(0x05, 0, False, True),
    "bubble": Command(0x12, 0, False, True),
    "bowl_prewet": Command(0xe3, 0, False, True),
    "nozzle_self_clean": Command(0x11, 0, False, True),
    "stop": Command(0x09, 0),
    "status_query": Command(0xff, 0),
}

HEAT_OPCODES = {"water_level": 0x10, "seat_level": 0x30, "air_level": 0x20}
HEAT_VALUES = {"off": 0, "low": 1, "medium": 2, "high": 3}


def resolve(name: str, value: Value | None = None) -> Command:
    """Map a typed request to the exact original APP's known values."""
    if name in ACTIONS and value is None:
        return ACTIONS[name]
    if name == "night_light" and type(value) is bool:
        return Command(0x1a, int(value))
    if name in HEAT_OPCODES and isinstance(value, str) and value in HEAT_VALUES:
        level = HEAT_VALUES[value]
        return Command(HEAT_OPCODES[name], level, True if level else None, bool(level))
    raise CommandRejected("Unknown action or invalid parameter")


def encode(name: str, value: Value | None = None) -> bytes:
    """SKJ frame format from the original APP; never accepts raw opcode."""
    cmd = resolve(name, value)
    payload = bytes([0xaa, 8, 2, cmd.opcode, cmd.parameter, 0, 0])
    return payload + bytes([sum(payload) & 0xff])


def authorize(
    name: str,
    value: Value | None,
    *,
    enabled: bool,
    connected: bool,
    commissioned: bool,
    seated: Value | None,
) -> bytes:
    """Fail closed when disabled, disconnected, expired or seat state unknown."""
    cmd = resolve(name, value)
    if not enabled or not connected:
        raise CommandRejected("Controls disabled or BLE disconnected")
    if cmd.requires_commissioning and not commissioned:
        raise CommandRejected("现场调试窗口已关闭")
    if cmd.required_seated is not None and seated is not cmd.required_seated:
        raise CommandRejected("需要新鲜且符合条件的入座状态")
    return encode(name, value)
