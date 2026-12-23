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
commands = importlib.import_module(PACKAGE + ".commands")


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


class CommandTests(unittest.TestCase):
    def test_app_allowlist_and_checksum(self):
        expected = {
            "small_flush": 0x17, "large_flush": 7, "rear_wash": 2,
            "front_wash": 1, "dry": 4, "lid_toggle": 5, "bubble": 0x12,
            "bowl_prewet": 0xe3, "nozzle_self_clean": 0x11, "stop": 9, "status_query": 0xff,
        }
        self.assertEqual(set(commands.ACTIONS), set(expected))
        for name, op in expected.items():
            frame_ = commands.encode(name)
            self.assertEqual(frame_[:7], bytes([0xaa, 8, 2, op, 0, 0, 0]))
            self.assertEqual(frame_[7], sum(frame_[:7]) & 255)
        self.assertEqual(commands.encode("night_light", True)[3:5], bytes([0x1a, 1]))
        self.assertEqual(commands.encode("night_light", False)[3:5], bytes([0x1a, 0]))
        for field, code in {"water_level": 0x10, "seat_level": 0x30, "air_level": 0x20}.items():
            for value, n in commands.HEAT_VALUES.items():
                self.assertEqual(commands.encode(field, value)[3:5], bytes([code, n]))

    def test_invalid_parameter_rejected(self):
        for key, value in [
            ("raw", "AA080209000000"), ("stop", 0), ("night_light", 1),
            ("water_level", 3), ("seat_level", "45"), ("dry", True),
            ("pressure", "high"), ("lid_toggle", "on"),
        ]:
            with self.assertRaises(commands.CommandRejected):
                commands.encode(key, value)

    def test_authorization(self):
        def authorize(name, value=None, **kwargs):
            flags = dict(enabled=True, connected=True, commissioned=True, seated=True)
            flags.update(kwargs)
            return commands.authorize(name, value, **flags)
        for name in ("rear_wash", "front_wash", "dry"):
            self.assertTrue(authorize(name))
            for state in (None, False):
                with self.assertRaises(commands.CommandRejected):
                    authorize(name, seated=state)
        for name in ("small_flush", "large_flush", "lid_toggle", "bubble", "bowl_prewet", "nozzle_self_clean"):
            self.assertTrue(authorize(name, seated=False))
            with self.assertRaises(commands.CommandRejected):
                authorize(name, seated=True)
        for name in ("rear_wash", "dry", "lid_toggle", "small_flush"):
            with self.assertRaises(commands.CommandRejected):
                authorize(name, commissioned=False)
        with self.assertRaises(commands.CommandRejected):
            authorize("water_level", "high", seated=None)
        with self.assertRaises(commands.CommandRejected):
            authorize("seat_level", "high", commissioned=False)
        self.assertTrue(authorize("seat_level", "off", commissioned=False, seated=None))
        self.assertTrue(authorize("stop", commissioned=False, seated=None))
        with self.assertRaises(commands.CommandRejected):
            authorize("stop", connected=False)
        with self.assertRaises(commands.CommandRejected):
            authorize("night_light", True, enabled=False)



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

        # Opt-in transport. No physical connection and no replay.
        client.is_connected = True
        output = types.SimpleNamespace(properties=["write-without-response"])
        service.get_characteristic = lambda uuid: output if uuid == constants.WRITE_UUID else characteristic
        writes = []
        async def write(char, payload, *, response):
            self.assertIs(char, output)
            self.assertFalse(response)
            writes.append(payload)
        client.write_gatt_char = write
        coordinator = coordinator_module.SkjCoordinator(hass, "02:00:00:00:00:01", True)
        coordinator.start()
        await asyncio.sleep(0.01)
        self.assertTrue(coordinator.can_control)
        self.assertEqual(writes, [])
        with self.assertRaises(commands.CommandRejected):
            await coordinator.command("rear_wash")
        await coordinator.command("night_light", True)
        self.assertIsNone(coordinator.value("night_light"))  # transport only
        client.on_notify(characteristic, bytearray(frame(1, 2, 0)))
        await asyncio.sleep(0.01)
        self.assertFalse(coordinator.value("night_light"))
        coordinator.commission()
        await coordinator.command("rear_wash")
        self.assertEqual(writes[-1], commands.encode("rear_wash"))
        # Force occupancy beyond its 3-second safety threshold despite 10s sensor freshness.
        coordinator._state.fields["occupied"] = (True, coordinator_module.monotonic() - 4)
        self.assertTrue(coordinator.value("occupied"))
        with self.assertRaises(commands.CommandRejected):
            await coordinator.command("rear_wash")

        # Stop may wait behind one in-flight write; subsequent actions fail,
        # and even an explicit commission request cannot re-arm while queued.
        release = asyncio.Event()
        async def delayed_write(char, payload, *, response):
            await release.wait()
            await write(char, payload, response=response)
        client.write_gatt_char = delayed_write
        in_flight = asyncio.create_task(coordinator.command("night_light", False))
        await asyncio.sleep(0)
        stop = asyncio.create_task(coordinator.command("stop"))
        await asyncio.sleep(0)
        self.assertFalse(coordinator.commissioned)
        with self.assertRaises(commands.CommandRejected):
            await coordinator.command("night_light", True)
        with self.assertRaises(commands.CommandRejected):
            coordinator.commission()
        release.set()
        await asyncio.gather(in_flight, stop)
        self.assertEqual(writes[-2:], [commands.encode("night_light", False), commands.encode("stop")])

        # Timeout invalidates control/state, disarms and rejects replay.
        original = coordinator_module.WRITE_TIMEOUT
        coordinator_module.WRITE_TIMEOUT = .01
        async def hang(*args, **kwargs):
            await asyncio.sleep(1)
        client.write_gatt_char = hang
        coordinator.commission()
        try:
            with self.assertRaises(commands.CommandRejected):
                await coordinator.command("night_light", True)
            self.assertFalse(coordinator.can_control)
            self.assertFalse(coordinator.commissioned)
            self.assertIsNone(coordinator.value("occupied"))
            self.assertEqual(writes[-1], commands.encode("stop"))
            with self.assertRaises(commands.CommandRejected):
                await coordinator.command("night_light", True)
        finally:
            coordinator_module.WRITE_TIMEOUT = original
            await coordinator.stop()



if __name__ == "__main__":
    unittest.main()
