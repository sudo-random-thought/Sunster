"""DataUpdateCoordinator and state parser for Sunster WiFi."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import timedelta
import logging
import re
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    SunsterApiError,
    SunsterAuthError,
    SunsterBusyError,
    SunsterCloudClient,
    SunsterCommandFailedError,
)
from .const import (
    BUTTON_TO_MODE,
    COMMAND_BUSY_DELAYS,
    COMMAND_FAILED_DELAY,
    COMMAND_MIN_GAP,
    COMMAND_REFRESH_DELAY,
    CONFIRMED_HOLD_SECONDS,
    DEFAULT_FUEL_MAX_RATE,
    DEFAULT_FUEL_MIN_RATE,
    DEFAULT_FUEL_PLUS_RATE,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_SHIFT_MAX,
    DEFAULT_SHIFT_MIN,
    DOMAIN,
    ON_STATES,
    PRODUCT_TYPE_WATER,
    RUN_MODE_LEVEL,
    RUN_MODE_TEMPERATURE,
    TEMP_MODES,
    WATER_MODEL_PREFIXES,
)
from .fuel import FuelEstimator

_LOGGER = logging.getLogger(__name__)

_FLOAT_RE = re.compile(r"-?\d+(?:\.\d+)?")


def parse_float(value: Any) -> float | None:
    """Defensively extract a float from numeric values or unit-suffixed strings."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text in {"--", "null", "None", "N/A", "nan"}:
        return None
    match = _FLOAT_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def parse_int(value: Any) -> int | None:
    """Defensively extract an integer from numeric or string values."""
    num = parse_float(value)
    return int(round(num)) if num is not None else None


def is_water_heater(product_type: Any, *models: Any) -> bool:
    """Return True for liquid (coolant) heaters such as the LQ-4G."""
    kind = str(product_type or "").strip().upper()
    if kind == PRODUCT_TYPE_WATER:
        return True
    if kind in ("AH", "AC"):
        return False
    return any(
        str(model or "").strip().upper().startswith(WATER_MODEL_PREFIXES)
        for model in models
    )


@dataclass
class SunsterDeviceState:
    """Normalized state snapshot of a Sunster WiFi heater."""

    device_id: str
    device_name: str
    online: bool
    is_on: bool
    on_off_raw: int
    run_mode: int | None
    target_temp: float | None
    ambient_temp: float | None
    case_temp: float | None
    run_gear: int | None
    temp_unit: int  # 0 = Celsius, 1 = Fahrenheit
    auto_start_stop: bool
    voltage: float | None
    altitude: float | None
    altitude_unit: str
    rssi: int | None
    run_status: str | None
    fault_code: int
    fault_message: str | None
    co_ppm: float | None
    update_time: str | None
    product_model: str | None
    product_model_sn: str | None
    firmware_version: str | None
    buttons: list[str] = field(default_factory=list)
    supported_modes: list[int] = field(default_factory=list)
    shift_min: int = DEFAULT_SHIFT_MIN
    shift_max: int = DEFAULT_SHIFT_MAX
    properties: dict[str, Any] = field(default_factory=dict)
    fuel_rate: float = 0.0
    fuel_total: float = 0.0
    is_water: bool = False
    coolant_temp: float | None = None
    heating_duration: int | None = None
    signal_raw: int | None = None


def parse_device_payload(
    device_id: str,
    fallback_name: str,
    payload: dict[str, Any],
    fuel: FuelEstimator | None = None,
) -> SunsterDeviceState:
    """Convert raw GET /devices/{id} or POST /devices/iot/refresh/{id} JSON into SunsterDeviceState."""
    base_info = payload.get("devicesBaseInfo")
    if not isinstance(base_info, dict):
        base_info = {}

    props = payload.get("devicesProps")
    if not isinstance(props, dict):
        props = {}

    raw_props_list = payload.get("properties")
    prop_map: dict[str, Any] = {}
    if isinstance(raw_props_list, list):
        for item in raw_props_list:
            if isinstance(item, dict) and item.get("key"):
                prop_map[str(item["key"])] = item.get("value")

    raw_buttons = payload.get("buttons")
    buttons = (
        [str(b) for b in raw_buttons if isinstance(b, str)]
        if isinstance(raw_buttons, list)
        else []
    )
    supported_modes = [
        BUTTON_TO_MODE[b] for b in buttons if b in BUTTON_TO_MODE
    ]

    button_configs = payload.get("buttonConfigs")
    shift_min = DEFAULT_SHIFT_MIN
    shift_max = DEFAULT_SHIFT_MAX
    if isinstance(button_configs, dict) and isinstance(button_configs.get("setG"), dict):
        cfg_min = parse_int(button_configs["setG"].get("min"))
        cfg_max = parse_int(button_configs["setG"].get("max"))
        if cfg_min is not None and cfg_min >= 1:
            shift_min = cfg_min
        if cfg_max is not None and cfg_max >= shift_min:
            shift_max = cfg_max

    status_str = str(base_info.get("status") or "").strip().lower()
    online = status_str == "online"

    on_off_raw = parse_int(props.get("onOff"))
    if on_off_raw is None:
        on_off_raw = 0
    is_on = on_off_raw in ON_STATES

    run_mode = parse_int(props.get("runM"))
    target_temp = parse_float(props.get("runT"))
    ambient_temp = parse_float(props.get("roT"))
    run_gear = parse_int(props.get("runG"))
    temp_unit = 1 if str(props.get("tunit") or "0").strip() == "1" else 0
    auto_start_stop = str(props.get("auto") or "0").strip() == "1"
    signal_raw = parse_int(props.get("rsi"))
    rssi = signal_raw
    # The cloud reports the RSSI magnitude ("59" = -59 dBm).
    if rssi is not None and rssi > 0:
        rssi = -rssi

    case_temp = parse_float(prop_map.get("ShT"))
    voltage = parse_float(prop_map.get("vcc", prop_map.get("Vol")))
    # CO ppm (heater CO sensor / paired CO remote): "CO": "0.0PPM" (fallback devicesProps.co).
    co_ppm = parse_float(prop_map["CO"]) if "CO" in prop_map else parse_float(props.get("co"))
    altitude = parse_float(prop_map.get("Alt"))
    alt_str = str(prop_map.get("Alt") or "").lower()
    alu_raw = str(props.get("alu") or "").strip().lower()
    if "ft" in alt_str or alu_raw in {"1", "ft"}:
        altitude_unit = "ft"
    else:
        altitude_unit = "m"

    raw_run_status = prop_map.get("runStatus", prop_map.get("OnOff"))
    run_status = (
        str(raw_run_status).strip()
        if raw_run_status is not None and str(raw_run_status).strip() not in {"", "--"}
        else None
    )

    fault_info = payload.get("faultCode")
    fault_code = 0
    fault_message = None
    if isinstance(fault_info, dict):
        fmsg = fault_info.get("fmsg")
        if fmsg:
            fault_message = str(fmsg).replace("\uff0c", ", ").strip()
        parsed_fco = parse_int(fault_info.get("fco"))
        if parsed_fco is not None:
            fault_code = parsed_fco

    is_water = is_water_heater(
        base_info.get("productType") or payload.get("productType"),
        base_info.get("productModel"),
        base_info.get("productName"),
    )
    coolant_temp = None
    if is_water:
        # Liquid heaters report the coolant temperature in roT. In standby they
        # report 0 V and no live readings, so neither value is real then.
        coolant_temp, ambient_temp = ambient_temp, None
        if voltage == 0:
            voltage = None
            coolant_temp = None

    fuel_rate = 0.0
    fuel_total = 0.0
    if fuel is not None:
        fuel_rate = fuel.update(
            online=online,
            is_on=is_on,
            run_mode=run_mode,
            run_gear=run_gear,
            shift_min=shift_min,
            shift_max=shift_max,
        )
        fuel_total = fuel.total_liters

    device_name = str(base_info.get("deviceName") or fallback_name or f"Sunster {device_id}")

    return SunsterDeviceState(
        device_id=str(base_info.get("deviceId") or device_id),
        device_name=device_name,
        online=online,
        is_on=is_on,
        on_off_raw=on_off_raw,
        run_mode=run_mode,
        target_temp=target_temp,
        ambient_temp=ambient_temp,
        case_temp=case_temp,
        run_gear=run_gear,
        temp_unit=temp_unit,
        auto_start_stop=auto_start_stop,
        voltage=voltage,
        altitude=altitude,
        altitude_unit=altitude_unit,
        rssi=rssi,
        run_status=run_status,
        fault_code=fault_code,
        fault_message=fault_message,
        co_ppm=co_ppm,
        update_time=props.get("updateTime"),
        product_model=base_info.get("productModel") or base_info.get("productName"),
        product_model_sn=base_info.get("productModelSn"),
        firmware_version=base_info.get("firmwareVersion") or base_info.get("deviceVersion"),
        buttons=buttons,
        supported_modes=supported_modes,
        shift_min=shift_min,
        shift_max=shift_max,
        properties=prop_map,
        fuel_rate=fuel_rate,
        fuel_total=fuel_total,
        is_water=is_water,
        coolant_temp=coolant_temp,
        heating_duration=parse_int(props.get("srt")) if is_water else None,
        signal_raw=signal_raw,
    )


class SunsterWifiCoordinator(DataUpdateCoordinator[SunsterDeviceState]):
    """Coordinator polling Booyood cloud state for a single Sunster WiFi heater."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SunsterCloudClient,
        entry: ConfigEntry,
        device_id: str,
        device_name: str,
        poll_interval: int = DEFAULT_POLL_INTERVAL,
        fuel_min_rate: float = DEFAULT_FUEL_MIN_RATE,
        fuel_max_rate: float = DEFAULT_FUEL_MAX_RATE,
        fuel_plus_rate: float = DEFAULT_FUEL_PLUS_RATE,
        water_hint: bool = False,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{device_id}",
            update_interval=timedelta(seconds=poll_interval),
            config_entry=entry,
        )
        self.client = client
        self.device_id = str(device_id)
        self.device_name = device_name
        self._water_hint = water_hint
        # Last raw status reply, for the diagnostics download.
        self.last_payload: dict[str, Any] = {}
        self.fuel = FuelEstimator(
            min_rate=fuel_min_rate,
            max_rate=fuel_max_rate,
            plus_rate=fuel_plus_rate,
        )
        self._last_heating_mode: int = RUN_MODE_TEMPERATURE
        self._command_lock = asyncio.Lock()
        self._command_seq: dict[str, int] = {}
        self._next_command_at = 0.0
        # field name -> (value the heater confirmed, monotonic expiry)
        self._confirmed: dict[str, tuple[Any, float]] = {}

    @property
    def is_water(self) -> bool:
        """True for liquid (coolant) heaters such as the LQ-4G."""
        return self._water_hint or bool(self.data and self.data.is_water)

    @property
    def last_heating_mode(self) -> int:
        """Remember the most recent heating mode for returning from Ventilation."""
        return self._last_heating_mode

    def restore_fuel_total(self, liters: float) -> None:
        """Restore persisted fuel usage and reflect it on current state if present."""
        self.fuel.restore_total(liters)
        if self.data is not None:
            self.data.fuel_total = self.fuel.total_liters

    def reset_fuel_total(self) -> None:
        """Reset accumulated fuel counter and notify listeners."""
        self.fuel.reset()
        if self.data is not None:
            self.data.fuel_total = 0.0
            self.async_set_updated_data(self.data)

    async def _async_update_data(self) -> SunsterDeviceState:
        """Fetch the latest state from Booyood cloud."""
        try:
            payload = await self.client.async_get_device_state(self.device_id)
        except SunsterAuthError as err:
            raise ConfigEntryAuthFailed(f"Sunster authentication failed: {err}") from err
        except SunsterApiError as err:
            raise UpdateFailed(f"Error fetching Sunster device {self.device_id}: {err}") from err
        self.last_payload = payload

        state = parse_device_payload(
            self.device_id, self.device_name, payload, fuel=self.fuel
        )
        if state.run_mode in (RUN_MODE_LEVEL, *TEMP_MODES):
            self._last_heating_mode = state.run_mode
        return self._apply_confirmed(state)

    async def async_refresh_from_device(self) -> SunsterDeviceState:
        """Ask Booyood cloud to actively poll the heater, then update coordinator data."""
        try:
            payload = await self.client.async_refresh_device(self.device_id)
        except SunsterAuthError as err:
            raise ConfigEntryAuthFailed(f"Sunster authentication failed: {err}") from err
        except SunsterApiError as err:
            raise UpdateFailed(f"Error refreshing Sunster device {self.device_id}: {err}") from err

        if not isinstance(payload.get("devicesProps"), dict):
            # The refresh was accepted but carried no status: read it separately.
            await self.async_request_refresh()
            return self.data
        self.last_payload = payload

        state = parse_device_payload(
            self.device_id, self.device_name, payload, fuel=self.fuel
        )
        state = self._apply_confirmed(state)
        self.async_set_updated_data(state)
        return state

    def _apply_confirmed(self, state: SunsterDeviceState) -> SunsterDeviceState:
        """Keep just-confirmed values until the cloud's copy catches up."""
        now = time.monotonic()
        for name, (value, expires) in list(self._confirmed.items()):
            if now >= expires or getattr(state, name) == value:
                del self._confirmed[name]
        if not self._confirmed:
            return state
        return replace(state, **{k: v[0] for k, v in self._confirmed.items()})

    async def _async_command(
        self,
        key: str,
        send: Callable[[], Awaitable[dict[str, Any]]],
        confirmed: dict[str, Any] | None = None,
        *,
        retry_failed: bool = False,
    ) -> bool:
        """Send one command and wait for the heater's confirmation.

        The cloud answers only after the heater does, and refuses other commands
        ("Device busy") meanwhile, so commands are sent one at a time. A newer
        command with the same key replaces one that is waiting. Returns False if
        this command was replaced and never confirmed.
        """
        seq = self._command_seq[key] = self._command_seq.get(key, 0) + 1

        def replaced() -> bool:
            return self._command_seq[key] != seq

        async with self._command_lock:
            busy_delays = iter(COMMAND_BUSY_DELAYS)
            while True:
                if replaced():
                    return False
                wait = self._next_command_at - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                    continue  # a newer command may have come in meanwhile
                try:
                    try:
                        await send()
                    finally:
                        self._next_command_at = time.monotonic() + COMMAND_MIN_GAP
                    break
                except SunsterBusyError as err:
                    delay = next(busy_delays, None)
                    if delay is None:
                        raise HomeAssistantError(f"Heater: {err}") from err
                except SunsterCommandFailedError as err:
                    if replaced():
                        return False
                    if not retry_failed:
                        raise HomeAssistantError(
                            f"Heater did not confirm the command: {err}"
                        ) from err
                    retry_failed = False
                    delay = COMMAND_FAILED_DELAY
                except SunsterApiError as err:
                    raise HomeAssistantError(f"Heater command failed: {err}") from err
                await asyncio.sleep(delay)

            if confirmed:
                expires = time.monotonic() + CONFIRMED_HOLD_SECONDS
                self._confirmed.update({k: (v, expires) for k, v in confirmed.items()})
                if self.data is not None:
                    self.data = replace(self.data, **confirmed)
                    self.async_update_listeners()

        await asyncio.sleep(COMMAND_REFRESH_DELAY)
        await self.async_request_refresh()
        return True

    def _current_gear(self) -> int:
        """Current heat level, or 3 when the heater does not report a valid one."""
        gear = self.data.run_gear if self.data else None
        return gear if gear is not None and 1 <= gear <= 10 else 3

    async def async_turn_on(self) -> bool:
        """Power on the heater."""
        return await self._async_command(
            "power", lambda: self.client.async_turn_on(self.device_id)
        )

    async def async_turn_off(self) -> bool:
        """Power off the heater, dropping any command still waiting."""
        for key in self._command_seq:
            self._command_seq[key] += 1
        return await self._async_command(
            "power", lambda: self.client.async_turn_off(self.device_id)
        )

    async def async_set_mode(self, run_mode: int) -> bool:
        """Switch operating mode using current temp/gear fallbacks."""

        def send() -> Awaitable[dict[str, Any]]:
            state = self.data
            temp_unit = state.temp_unit if state else 0
            target = state.target_temp if state else None
            if target is None:
                target = 75 if temp_unit == 1 else 24
            return self.client.async_set_mode(
                self.device_id,
                run_mode=run_mode,
                target_temp=int(round(target)),
                temp_unit=temp_unit,
                run_gear=self._current_gear(),
            )

        done = await self._async_command("mode", send, {"run_mode": run_mode})
        if done and run_mode in (RUN_MODE_LEVEL, *TEMP_MODES):
            self._last_heating_mode = run_mode
        return done

    async def async_set_temperature(self, target_temp: float) -> bool:
        """Set target temperature (switching into Temperature mode first if needed)."""
        target = int(round(target_temp))
        confirmed: dict[str, Any] = {"target_temp": float(target)}

        def send() -> Awaitable[dict[str, Any]]:
            state = self.data
            temp_unit = state.temp_unit if state else 0
            mode = state.run_mode if state and state.run_mode else RUN_MODE_TEMPERATURE
            if mode not in TEMP_MODES:
                confirmed["run_mode"] = RUN_MODE_TEMPERATURE
                return self.client.async_set_mode(
                    self.device_id,
                    run_mode=RUN_MODE_TEMPERATURE,
                    target_temp=target,
                    temp_unit=temp_unit,
                    run_gear=self._current_gear(),
                )
            confirmed.pop("run_mode", None)
            return self.client.async_set_temperature(
                self.device_id,
                target_temp=target,
                temp_unit=temp_unit,
                run_mode=mode,
            )

        done = await self._async_command("temperature", send, confirmed, retry_failed=True)
        if done and "run_mode" in confirmed:
            self._last_heating_mode = RUN_MODE_TEMPERATURE
        return done

    async def async_set_level(self, level: int) -> bool:
        """Set heater level / fan speed."""

        def send() -> Awaitable[dict[str, Any]]:
            state = self.data
            return self.client.async_set_level(
                self.device_id,
                run_gear=int(level),
                run_mode=state.run_mode if state and state.run_mode else RUN_MODE_LEVEL,
            )

        return await self._async_command(
            "level", send, {"run_gear": int(level)}, retry_failed=True
        )

    async def async_set_auto_start_stop(self, enabled: bool) -> bool:
        """Toggle Auto Start/Stop."""
        return await self._async_command(
            "auto",
            lambda: self.client.async_set_auto_start_stop(self.device_id, enabled),
            {"auto_start_stop": enabled},
        )
