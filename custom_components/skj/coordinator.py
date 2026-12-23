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

from .const import NOTIFY_UUID, RETRY_SECONDS, SERVICE_UUID, STALE_SECONDS
from .protocol import Status, Value

LOGGER = logging.getLogger(__name__)


class SkjCoordinator:
    """Passive notification subscription with bounded reconnects and no writes."""

    def __init__(self, hass, address: str) -> None:
        self.hass = hass
        self.address = address
        self.connected = False
        self._state = Status()
        self._listeners: set[Callable[[], None]] = set()
        self._task: asyncio.Task | None = None
        self._generation = 0

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    def _publish(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    def value(self, name: str) -> Value | None:
        if not self.connected:
            return None
        return self._state.get(name, monotonic(), STALE_SECONDS)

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
            self._state.clear()
            self._publish()
            disconnected = asyncio.Event()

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
                        self.connected = True
                        await client.start_notify(characteristic, on_notify)
                        subscribed = True
                    self._publish()
                    # No GATT writes or queries. Notifications arrive unsolicited.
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
                self._state.clear()
                self._publish()
                if client is not None:
                    if subscribed and client.is_connected:
                        with suppress(BleakError, TimeoutError, OSError):
                            async with asyncio.timeout(3):
                                await client.stop_notify(NOTIFY_UUID)
                    with suppress(BleakError, TimeoutError, OSError):
                        async with asyncio.timeout(3):
                            await client.disconnect()
            await asyncio.sleep(RETRY_SECONDS)
