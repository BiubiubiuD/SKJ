"""Manage one selected BLE notification session using Home Assistant Bluetooth."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import logging
from time import monotonic
from typing import Callable

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth

from .const import (COMMISSIONING_SECONDS, NOTIFY_UUID, OCCUPANCY_MAX_AGE,
                    RETRY_SECONDS, SERVICE_UUID, STALE_SECONDS, WRITE_TIMEOUT, WRITE_UUID)
from .commands import CommandRejected, authorize
from .protocol import Status, Value

LOGGER = logging.getLogger(__name__)


class SkjCoordinator:
    """Notification subscription and explicitly enabled typed controls."""

    def __init__(self, hass, address: str, controls_enabled: bool = False) -> None:
        self.hass = hass
        self.address = address
        self.connected = False
        self._state = Status()
        self._listeners: set[Callable[[], None]] = set()
        self._task: asyncio.Task | None = None
        self._generation = 0
        self.controls_enabled = controls_enabled
        self._client = None
        self._output = None
        self._response = False
        self._disconnect_request = None
        self._write_lock = asyncio.Lock()
        self._stop_waiting = False
        self._commission_until = 0.0

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    def _publish(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    def value(self, name: str) -> Value | None:
        if not self.connected or (self._disconnect_request is not None and self._disconnect_request.is_set()):
            return None
        return self._state.get(name, monotonic(), STALE_SECONDS)

    @property
    def can_control(self) -> bool:
        return bool(
            self.controls_enabled and self.connected and self._client is not None
            and self._client.is_connected and self._output is not None
            and self._disconnect_request is not None
            and not self._disconnect_request.is_set()
        )

    @property
    def commissioned(self) -> bool:
        return self.can_control and monotonic() < self._commission_until

    def commission(self) -> None:
        if not self.can_control or self._stop_waiting:
            raise CommandRejected("Controls disabled, BLE disconnected, or stop pending")
        self._commission_until = monotonic() + COMMISSIONING_SECONDS
        self._publish()

    def disarm(self) -> None:
        self._commission_until = 0.0
        self._publish()

    def _invalidate_write_session(self) -> None:
        """A failed/timed-out write may have executed; never replay it."""
        self.connected = False
        self._output = None
        self._state.clear()
        self.disarm()
        if self._disconnect_request is not None:
            self._disconnect_request.set()

    async def command(self, name: str, value: Value | None = None) -> None:
        """Send one allowlisted request; stop has priority over new work."""
        # Capture session identity before waiting. Stop may wait for a single
        # in-flight request, other commands never queue.
        client, output, generation = self._client, self._output, self._generation
        if not self.can_control:
            raise CommandRejected("Controls disabled or BLE disconnected")
        stopping = name == "stop"
        if self._stop_waiting or (self._write_lock.locked() and not stopping):
            raise CommandRejected("BLE busy; no command queued")
        if stopping:
            self._stop_waiting = True
            self.disarm()
        try:
            async with asyncio.timeout(WRITE_TIMEOUT + 1 if stopping else 0.5):
                await self._write_lock.acquire()
            try:
                if (client is not self._client or output is not self._output
                    or generation != self._generation or not self.can_control):
                    raise CommandRejected("BLE session changed; request discarded")
                if self._stop_waiting and not stopping:
                    raise CommandRejected("Stop pending; no command queued")
                payload = authorize(
                    name, value, enabled=self.controls_enabled,
                    connected=self.can_control, commissioned=self.commissioned,
                    seated=self._state.get("occupied", monotonic(), OCCUPANCY_MAX_AGE),
                )
                try:
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await client.write_gatt_char(output, payload, response=self._response)
                except (BleakError, OSError, TimeoutError):
                    if generation == self._generation:
                        self._invalidate_write_session()
                    raise CommandRejected("BLE write failed or timed out; physical outcome unknown, use device remote") from None
                except asyncio.CancelledError:
                    if generation == self._generation:
                        self._invalidate_write_session()
                    raise
                if generation != self._generation or not self.can_control:
                    raise CommandRejected("BLE disconnected during write; physical outcome unknown")
                # Completion is transport submission only, never observed state.
            finally:
                self._write_lock.release()
        except TimeoutError:
            raise CommandRejected("Could not submit stop before deadline; use device remote") from None
        finally:
            if stopping:
                self._stop_waiting = False
            self._publish()

    def start(self) -> None:
        if self._task is None:
            self._task = self.hass.async_create_background_task(self._run(), "skj_ble_notifications")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self._generation += 1
        self._client = self._output = None
        self.disarm()
        self.connected = False
        self._state.clear()
        self._publish()

    def _notification(self, generation: int, data: bytes) -> None:
        if self.connected and generation == self._generation:
            if self._state.accept(data, monotonic()):
                self._publish()

    async def _run(self) -> None:
        while True:
            client = None
            subscribed = False
            self._generation += 1
            generation = self._generation
            self.connected = False
            self._client = self._output = None
            self._state.clear()
            self.disarm()
            disconnected = asyncio.Event()
            self._disconnect_request = disconnected

            def on_disconnected(_client, event=disconnected):
                self.hass.loop.call_soon_threadsafe(event.set)

            def on_notify(_characteristic, data, current=generation):
                self.hass.loop.call_soon_threadsafe(self._notification, current, bytes(data))

            try:
                # Resolve every time so HA can choose a nearby local/active proxy.
                device = bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
                if device is not None:
                    async with asyncio.timeout(30):
                        client = await establish_connection(
                            BleakClientWithServiceCache,
                            device,
                            "SKJ",
                            disconnected_callback=on_disconnected,
                            max_attempts=2,
                        )
                        service = client.services.get_service(SERVICE_UUID)
                        characteristic = (
                            service.get_characteristic(NOTIFY_UUID) if service else None
                        )
                        if characteristic is None or "notify" not in characteristic.properties:
                            raise BleakError("Incompatible SKJ notification service")
                        self._client = client
                        output = service.get_characteristic(WRITE_UUID)
                        properties = output.properties if output is not None else []
                        self.connected = True
                        await client.start_notify(characteristic, on_notify)
                        subscribed = True
                        if self.controls_enabled and output is not None and (
                            "write" in properties or "write-without-response" in properties
                        ):
                            self._output = output
                            self._response = "write-without-response" not in properties
                    self._publish()
                    # Notification state arrives unsolicited; no background writes.
                    while client.is_connected and not disconnected.is_set():
                        try:
                            await asyncio.wait_for(disconnected.wait(), timeout=1)
                        except TimeoutError:
                            # Publish on freshness changes even with no packets.
                            self._publish()
            except (BleakError, TimeoutError, OSError):
                LOGGER.debug("SKJ BLE unavailable; will retry")
            finally:
                self.connected = False
                self._generation += 1
                self._client = self._output = None
                self._disconnect_request = None
                self._state.clear()
                self.disarm()
                if client is not None:
                    if subscribed and client.is_connected:
                        with suppress(BleakError, TimeoutError, OSError):
                            async with asyncio.timeout(3):
                                await client.stop_notify(NOTIFY_UUID)
                    with suppress(BleakError, TimeoutError, OSError):
                        async with asyncio.timeout(3):
                            await client.disconnect()
            await asyncio.sleep(RETRY_SECONDS)
