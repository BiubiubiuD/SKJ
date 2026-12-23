"""Match only a known advertised device name or service."""
import re

from .const import SERVICE_UUID

ADDRESS_PATTERN = re.compile(r"^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")


def compatible(name: str, service_uuids: list[str]) -> bool:
    return name.strip().casefold() == "vcx-knob" or SERVICE_UUID in {
        value.lower() for value in service_uuids
    }


def valid_address(address: str) -> bool:
    return bool(ADDRESS_PATTERN.fullmatch(address.upper()))
