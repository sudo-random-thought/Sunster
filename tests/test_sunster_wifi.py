"""Standalone mocked unit tests for custom_components.sunster_wifi."""
from __future__ import annotations

import asyncio
import hashlib
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from typing import Any

COMPONENT_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "sunster_wifi"


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant and aiohttp stubs if running outside HA's Python venv."""
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        aio = types.ModuleType("aiohttp")
        aio.ClientSession = object
        aio.ClientTimeout = lambda **kw: kw
        aio.ClientError = type("ClientError", (Exception,), {})
        aio.ContentTypeError = type("ContentTypeError", (Exception,), {})
        sys.modules["aiohttp"] = aio

    try:
        import homeassistant  # noqa: F401
        return
    except ImportError:
        pass

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

    # config_entries
    ce = types.ModuleType("homeassistant.config_entries")
    ce.ConfigEntry = type("ConfigEntry", (), {"__class_getitem__": classmethod(lambda cls, x: cls)})
    ce.ConfigFlow = type("ConfigFlow", (), {"__init_subclass__": classmethod(lambda cls, **kw: None)})
    ce.ConfigFlowResult = dict
    ce.OptionsFlow = type("OptionsFlow", (), {})
    sys.modules["homeassistant.config_entries"] = ce

    # const
    const = types.ModuleType("homeassistant.const")
    const.Platform = types.SimpleNamespace(
        CLIMATE="climate",
        SWITCH="switch",
        NUMBER="number",
        SELECT="select",
        SENSOR="sensor",
        BINARY_SENSOR="binary_sensor",
        BUTTON="button",
    )
    const.ATTR_TEMPERATURE = "temperature"
    const.EntityCategory = types.SimpleNamespace(DIAGNOSTIC="diagnostic", CONFIG="config")
    const.SIGNAL_STRENGTH_DECIBELS_MILLIWATT = "dBm"
    const.UnitOfElectricPotential = types.SimpleNamespace(VOLT="V")
    const.UnitOfLength = types.SimpleNamespace(FEET="ft", METERS="m")
    const.UnitOfTemperature = types.SimpleNamespace(CELSIUS="°C", FAHRENHEIT="°F")
    const.UnitOfVolume = types.SimpleNamespace(LITERS="L")
    const.UnitOfVolumeFlowRate = types.SimpleNamespace(LITERS_PER_HOUR="L/h")
    sys.modules["homeassistant.const"] = const

    # core / exceptions
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = object
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    exc = types.ModuleType("homeassistant.exceptions")
    exc.ConfigEntryAuthFailed = type("ConfigEntryAuthFailed", (Exception,), {})
    exc.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
    sys.modules["homeassistant.exceptions"] = exc

    # helpers
    helpers = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers

    aiohttp_client = types.ModuleType("homeassistant.helpers.aiohttp_client")
    aiohttp_client.async_get_clientsession = lambda hass: None
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_client

    dev_reg = types.ModuleType("homeassistant.helpers.device_registry")
    dev_reg.DeviceInfo = dict
    sys.modules["homeassistant.helpers.device_registry"] = dev_reg

    ep = types.ModuleType("homeassistant.helpers.entity_platform")
    ep.AddEntitiesCallback = object
    sys.modules["homeassistant.helpers.entity_platform"] = ep

    uc = types.ModuleType("homeassistant.helpers.update_coordinator")

    class _DataUpdateCoordinator:
        def __class_getitem__(cls, item):
            return cls

        def __init__(self, hass, logger, *, name, update_interval, config_entry=None):
            self.hass = hass
            self.data = None

        def async_set_updated_data(self, data):
            self.data = data

        def async_update_listeners(self):
            pass

        async def async_request_refresh(self):
            pass

    class _CoordinatorEntity:
        def __class_getitem__(cls, item):
            return cls

        def __init__(self, coordinator):
            self.coordinator = coordinator

        @property
        def available(self):
            return True

    uc.DataUpdateCoordinator = _DataUpdateCoordinator
    uc.CoordinatorEntity = _CoordinatorEntity
    uc.UpdateFailed = type("UpdateFailed", (Exception,), {})
    sys.modules["homeassistant.helpers.update_coordinator"] = uc

    # components
    comps = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = comps

    climate = types.ModuleType("homeassistant.components.climate")
    climate.ClimateEntity = type("ClimateEntity", (), {})
    climate.ClimateEntityFeature = types.SimpleNamespace(
        TARGET_TEMPERATURE=1, FAN_MODE=8, PRESET_MODE=16, TURN_OFF=128, TURN_ON=256
    )
    climate.HVACAction = types.SimpleNamespace(OFF="off", HEATING="heating", FAN="fan")
    climate.HVACMode = types.SimpleNamespace(OFF="off", HEAT="heat", FAN_ONLY="fan_only")
    sys.modules["homeassistant.components.climate"] = climate


def _load_package() -> Any:
    """Load sunster_wifi submodules directly for testing."""
    _install_ha_stubs()
    pkg_name = "sunster_wifi_pkg"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(COMPONENT_DIR)]
    sys.modules[pkg_name] = pkg

    for sub in ("const", "api", "fuel", "coordinator"):
        spec = importlib.util.spec_from_file_location(
            f"{pkg_name}.{sub}", COMPONENT_DIR / f"{sub}.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg_name}.{sub}"] = mod
        setattr(pkg, sub, mod)
        spec.loader.exec_module(mod)

    # Also load climate.py using a minimal __init__ stub
    pkg.SunsterWifiConfigEntry = object
    pkg.build_device_info = lambda coord, entry: {"identifiers": {("sunster_wifi", coord.device_id)}}

    spec = importlib.util.spec_from_file_location(
        f"{pkg_name}.climate", COMPONENT_DIR / "climate.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"{pkg_name}.climate"] = mod
    pkg.climate = mod
    spec.loader.exec_module(mod)
    return pkg


class _FakeResponse:
    def __init__(self, status: int, payload: dict[str, Any]):
        self.status = status
        self._payload = payload

    async def json(self, content_type=None):
        return self._payload

    async def text(self):
        return str(self._payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, responder):
        self._responder = responder
        self.calls: list[dict[str, Any]] = []

    def request(self, method, url, *, params=None, json=None, headers=None, timeout=None):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": params,
                "json": json,
                "headers": headers,
            }
        )
        status, payload = self._responder(method, url, params, json, headers)
        return _FakeResponse(status, payload)


class TestSunsterWifi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pkg = _load_package()

    def test_login_and_401_reauth_retry(self) -> None:
        state = {"login_count": 0, "device_calls": 0}

        def responder(method, url, params, body, headers):
            if url.endswith("/user/login"):
                state["login_count"] += 1
                expected_md5 = hashlib.md5(b"secret123").hexdigest()
                assert body["account"] == "user@example.com"
                assert body["password"] == expected_md5
                assert headers["Accept-AppName"] == "Sunster"
                assert headers["Interface-Version"] == "4"
                return 200, {"code": 0, "message": "Success", "data": {"token": f"tok_{state['login_count']}"}}
            if url.endswith("/devices/list"):
                state["device_calls"] += 1
                if state["device_calls"] == 1:
                    return 401, {"code": 401, "message": "Token expired"}
                assert headers["Authorization"] == "Bearer tok_2"
                assert headers["token"] == "tok_2"
                return 200, {
                    "code": 0,
                    "data": {
                        "records": [
                            {
                                "deviceId": "12345",
                                "deviceName": "Shop TB10",
                                "productModel": "YAH-A2409PW",
                                "networkType": "WiFi",
                                "status": "online",
                            }
                        ]
                    },
                }
            raise AssertionError(f"Unexpected URL {url}")

        async def run():
            session = _FakeSession(responder)
            client = self.pkg.api.SunsterCloudClient(session, "user@example.com", "secret123")
            tok = await client.async_login()
            self.assertEqual(tok, "tok_1")
            devices = await client.async_get_devices()
            self.assertEqual(len(devices), 1)
            self.assertEqual(devices[0]["deviceId"], "12345")
            self.assertEqual(state["login_count"], 2)
            self.assertEqual(state["device_calls"], 2)

        asyncio.run(run())

    def test_command_payloads(self) -> None:
        session_calls: list[dict[str, Any]] = []

        def responder(method, url, params, body, headers):
            session_calls.append({"method": method, "url": url, "body": body})
            return 200, {"code": 0, "message": "Success", "data": {}}

        async def run():
            session = _FakeSession(responder)
            client = self.pkg.api.SunsterCloudClient(session, "u", "p", token="tok")
            await client.async_turn_on("99")
            await client.async_turn_off("99")
            await client.async_set_mode("99", run_mode=2, target_temp=72, temp_unit=1, run_gear=4)
            await client.async_set_temperature("99", target_temp=70, temp_unit=1, run_mode=2)
            await client.async_set_level("99", run_gear=6, run_mode=1)
            await client.async_set_auto_start_stop("99", True)

        asyncio.run(run())
        urls = [c["url"] for c in session_calls]
        self.assertTrue(urls[0].endswith("/devices/iot/open/99"))
        self.assertTrue(urls[1].endswith("/devices/iot/close/99"))
        self.assertEqual(session_calls[2]["body"]["runM"], 2)
        self.assertEqual(session_calls[2]["body"]["RunT"], 72)
        self.assertEqual(session_calls[2]["body"]["TUnit"], 1)
        self.assertEqual(session_calls[2]["body"]["RunG"], 4)
        self.assertEqual(session_calls[3]["body"]["RunT"], 70)
        self.assertEqual(session_calls[4]["body"]["RunG"], 6)
        self.assertEqual(session_calls[5]["body"]["Auto"], "1")

    def test_parse_device_payload_and_defensive_floats(self) -> None:
        payload = {
            "devicesBaseInfo": {
                "deviceId": "42",
                "deviceName": "Garage TB10",
                "status": "online",
                "productModel": "YAH-A2409PW",
                "productModelSn": "11240905",
            },
            "devicesProps": {
                "onOff": 2,
                "runM": 2,
                "runT": "72.0",
                "roT": "64.5",
                "runG": 5,
                "tunit": "1",
                "auto": "1",
                "rsi": "-58",
                "alu": "0",
                "updateTime": "2026-12-07 09:40:00",
            },
            "properties": [
                {"key": "runStatus", "value": "Heating"},
                {"key": "Vol", "value": "12.8V"},
                {"key": "ShT", "value": "142.3°F"},
                {"key": "Alt", "value": "280m"},
                {"key": "BadVal", "value": "--"},
            ],
            "buttons": ["gMode", "tMode", "aMode", "stMode"],
            "buttonConfigs": {"setG": {"min": 1, "max": 10}},
            "faultCode": {"fco": 0},
        }
        fuel = self.pkg.fuel.FuelEstimator()
        parsed = self.pkg.coordinator.parse_device_payload("42", "Fallback", payload, fuel=fuel)
        self.assertTrue(parsed.online)
        self.assertTrue(parsed.is_on)
        self.assertEqual(parsed.run_mode, 2)
        self.assertEqual(parsed.target_temp, 72.0)
        self.assertEqual(parsed.ambient_temp, 64.5)
        self.assertEqual(parsed.case_temp, 142.3)
        self.assertEqual(parsed.voltage, 12.8)
        self.assertEqual(parsed.altitude, 280.0)
        self.assertEqual(parsed.altitude_unit, "m")
        self.assertEqual(parsed.rssi, -58)
        self.assertTrue(parsed.auto_start_stop)
        self.assertEqual(parsed.fault_code, 0)
        self.assertEqual(parsed.supported_modes, [1, 2, 3, 4])
        self.assertIsNone(self.pkg.coordinator.parse_float("--"))
        self.assertIsNone(self.pkg.coordinator.parse_float(None))

    def test_fuel_estimator(self) -> None:
        fuel = self.pkg.fuel.FuelEstimator(min_rate=0.16, max_rate=0.48, plus_rate=0.50)
        # Level 1 -> 0.16
        r1 = fuel.update(online=True, is_on=True, run_mode=1, run_gear=1, now=1000.0)
        self.assertAlmostEqual(r1, 0.16, places=3)
        # 180s later at level 10 (0.48) -> avg 0.32 L/h * (180/3600) h = 0.016 L
        r2 = fuel.update(online=True, is_on=True, run_mode=1, run_gear=10, now=1180.0)
        self.assertAlmostEqual(r2, 0.48, places=3)
        self.assertAlmostEqual(fuel.total_liters, 0.016, places=4)
        # Ventilation mode -> 0.0 L/h (avg 0.24 L/h * 30/3600 = 0.002 L)
        r3 = fuel.update(online=True, is_on=True, run_mode=3, run_gear=10, now=1210.0)
        self.assertEqual(r3, 0.0)
        self.assertAlmostEqual(fuel.total_liters, 0.018, places=4)
        # Gap > 300s is ignored
        prev_total = fuel.total_liters
        r4 = fuel.update(online=True, is_on=True, run_mode=4, run_gear=11, now=2000.0)
        self.assertEqual(r4, 0.5)
        self.assertAlmostEqual(fuel.total_liters, prev_total, places=4)
        fuel.reset()
        self.assertEqual(fuel.total_liters, 0.0)

    def test_climate_entity_mapping(self) -> None:
        payload = {
            "devicesBaseInfo": {"deviceId": "42", "deviceName": "TB10", "status": "online"},
            "devicesProps": {"onOff": 2, "runM": 2, "runT": 72, "roT": 65, "runG": 4, "tunit": "1"},
            "buttons": ["gMode", "tMode", "aMode", "stMode"],
        }
        state = self.pkg.coordinator.parse_device_payload("42", "TB10", payload)

        class _DummyCoord:
            device_id = "42"
            data = state

        entry = types.SimpleNamespace(data={"device_name": "TB10"}, title="TB10")
        clim = self.pkg.climate.SunsterWifiClimate(_DummyCoord(), entry)
        self.assertEqual(clim.temperature_unit, "°F")
        self.assertEqual(clim.min_temp, 46.0)
        self.assertEqual(clim.max_temp, 97.0)
        self.assertEqual(clim.hvac_mode, "heat")
        self.assertEqual(clim.hvac_action, "heating")
        self.assertEqual(clim.preset_mode, "Temperature")
        self.assertEqual(clim.fan_mode, "4")
        self.assertIn("fan_only", clim.hvac_modes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
