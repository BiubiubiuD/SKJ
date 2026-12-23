"""Offline synthetic tests, no HA installation or BLE hardware required."""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock

# Load pure modules without running HA-only package init.
PACKAGE = "custom_components.skj"
pkg = types.ModuleType(PACKAGE)
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "custom_components/skj")]
sys.modules[PACKAGE] = pkg
protocol = importlib.import_module(PACKAGE + ".protocol")
discovery = importlib.import_module(PACKAGE + ".discovery")
constants = importlib.import_module(PACKAGE + ".const")


def frame(kind, a=0, b=0, c=0):
    values = bytes([0xaa, 8, 0x88, kind, a, b, c])
    return values + bytes([sum(values) & 0xff])


class ProtocolTests(unittest.TestCase):
    def test_valid_and_invalid(self):
        valid = frame(1, 2, 4)
        self.assertEqual(protocol.parse_notification(valid),
                         {"occupied": True, "night_light": True})
        self.assertEqual(protocol.parse_notification(valid[:-1]), {})
        self.assertEqual(protocol.parse_notification(valid[:-1] + b"\x00"), {})
        self.assertEqual(protocol.parse_notification(frame(3, 2, 4)), {})
        self.assertEqual(protocol.parse_notification(valid + frame(1, 0, 0)),
                         {"occupied": False, "night_light": False})

    def test_freshness_and_invalid_fields(self):
        state = protocol.Status()
        state.accept(frame(1, 2, 0), 1)
        state.accept(frame(2, 0x20, 0x60), 5)
        self.assertEqual(state.get("water_level", 10, 10), "low")
        self.assertFalse(state.get("night_light", 10, 10))
        self.assertIsNone(state.get("occupied", 11, 10))
        state.accept(frame(2, 0xe0, 0x60), 11)
        self.assertIsNone(state.get("water_level", 11, 10))
        self.assertEqual(state.get("seat_level", 11, 10), "high")
        state.clear()
        self.assertIsNone(state.get("seat_level", 11, 10))

    def test_discovery(self):
        self.assertTrue(discovery.compatible("VCX-Knob", []))
        self.assertTrue(discovery.compatible("", [constants.SERVICE_UUID.upper()]))
        self.assertFalse(discovery.compatible("Unrelated", []))
        self.assertTrue(discovery.valid_address("02:00:00:00:00:01"))
        self.assertFalse(discovery.valid_address("not-address"))


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_subscribe_disconnect(self):
        # Stub transport modules, never use actual adapter.
        class BleakError(Exception):
            pass
        bleak = types.ModuleType("bleak")
        bleak_exc = types.ModuleType("bleak.exc")
        bleak_exc.BleakError = BleakError
        retry = types.ModuleType("bleak_retry_connector")
        retry.BleakClientWithServiceCache = object
        ha = types.ModuleType("homeassistant")
        components = types.ModuleType("homeassistant.components")
        bt = types.ModuleType("homeassistant.components.bluetooth")
        components.bluetooth = bt
        for module in (bleak, bleak_exc, retry, ha, components, bt):
            sys.modules[module.__name__] = module
        device = object()
        resolved = []
        def lookup(hass, address, *, connectable):
            resolved.append((address, connectable))
            return device
        bt.async_ble_device_from_address = lookup

        class Client:
            is_connected = True
            on_notify = None
            on_disconnected = None
            async def start_notify(self, characteristic, callback):
                self.on_notify = callback
            async def stop_notify(self, characteristic):
                pass
            async def disconnect(self):
                self.is_connected = False

        client = Client()
        characteristic = types.SimpleNamespace(properties=["notify"])
        service = types.SimpleNamespace(get_characteristic=lambda uuid: characteristic)
        client.services = types.SimpleNamespace(get_service=lambda uuid: service)

        async def establish(client_type, selected, name, **kw):
            self.assertIs(selected, device)
            client.on_disconnected = kw["disconnected_callback"]
            return client

        retry.establish_connection = establish
        coordinator_module = importlib.import_module(PACKAGE + ".coordinator")
        hass = types.SimpleNamespace(
            loop=asyncio.get_running_loop(),
            async_create_background_task=lambda coro, name: asyncio.create_task(coro),
        )
        coordinator = coordinator_module.SkjCoordinator(hass, "02:00:00:00:00:01")
        updates = []
        coordinator.add_listener(lambda: updates.append(coordinator.value("occupied")))
        coordinator.start()
        await asyncio.sleep(0.01)
        self.assertEqual(resolved, [("02:00:00:00:00:01", True)])
        self.assertIsNone(coordinator.value("occupied"))
        client.on_notify(characteristic, bytearray(frame(1, 2)))
        await asyncio.sleep(0.01)
        self.assertTrue(coordinator.value("occupied"))
        old_callback = client.on_notify
        await coordinator.stop()
        self.assertFalse(client.is_connected)
        self.assertIsNone(coordinator.value("occupied"))
        old_callback(characteristic, bytearray(frame(1, 2)))
        await asyncio.sleep(0.01)
        self.assertIsNone(coordinator.value("occupied"))
        self.assertIn(True, updates)


if __name__ == "__main__":
    unittest.main()
