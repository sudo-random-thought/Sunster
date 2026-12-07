"""DataUpdateCoordinator and state parser for Sunster WiFi."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SunsterApiError, SunsterAuthError, SunsterCloudClient
from .const import (
    BUTTON_TO_MODE,
    COMMAND_REFRESH_DELAY,
    DEFAULT_FUEL_MAX_RATE,
    DEFAULT_FUEL_MIN_RATE,
    DEFAULT_FUEL_PLUS_RATE,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_SHIFT_MAX,
    DEFAULT_SHIFT_MIN,
    DOMAIN,
    ON_STATES,
    RUN_MODE_LEVEL,
    RUN_MODE_TEMPERATURE,
    TEMP_MODES,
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
    rssi = parse_int(props.get("rsi"))

    case_temp = parse_float(prop_map.get("ShT"))
    voltage = parse_float(prop_map.get("Vol"))
    altitude = parse_float(prop_map.get("Alt"))
    alt_str = str(prop_map.get("Alt") or "").lower()
    alu_raw = str(props.get("alu") or "").strip().lower()
    if "ft" in alt_str or alu_raw in {"1", "ft"}:
        altitude_unit = "ft"
    else:
        altitude_unit = "m"

    raw_run_status = prop_map.get("runStatus")
    run_status = (
        str(raw_run_status).strip()
        if raw_run_status is not None and str(raw_run_status).strip() not in {"", "--"}
        else None
    )

    fault_info = payload.get("faultCode")
    fault_code = 0
    if isinstance(fault_info, dict):
        parsed_fco = parse_int(fault_info.get("fco"))
        if parsed_fco is not None:
            fault_code = parsed_fco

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
        self.fuel = FuelEstimator(
            min_rate=fuel_min_rate,
            max_rate=fuel_max_rate,
            plus_rate=fuel_plus_rate,
        )
        self._last_heating_mode: int = RUN_MODE_TEMPERATURE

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

        state = parse_device_payload(
            self.device_id, self.device_name, payload, fuel=self.fuel
        )
        if state.run_mode in (RUN_MODE_LEVEL, *TEMP_MODES):
            self._last_heating_mode = state.run_mode
        return state

    async def async_refresh_from_device(self) -> SunsterDeviceState:
        """Ask Booyood cloud to actively poll the heater, then update coordinator data."""
        try:
            payload = await self.client.async_refresh_device(self.device_id)
        except SunsterAuthError as err:
            raise ConfigEntryAuthFailed(f"Sunster authentication failed: {err}") from err
        except SunsterApiError as err:
            raise UpdateFailed(f"Error refreshing Sunster device {self.device_id}: {err}") from err

        state = parse_device_payload(
            self.device_id, self.device_name, payload, fuel=self.fuel
        )
        self.async_set_updated_data(state)
        return state

    async def _post_command_refresh(self) -> None:
        """Wait briefly for the cloud device shadow to reflect the command, then refresh."""
        await asyncio.sleep(COMMAND_REFRESH_DELAY)
        await self.async_request_refresh()

    async def async_turn_on(self) -> None:
        """Power on the heater."""
        await self.client.async_turn_on(self.device_id)
        await self._post_command_refresh()

    async def async_turn_off(self) -> None:
        """Power off the heater."""
        await self.client.async_turn_off(self.device_id)
        await self._post_command_refresh()

    async def async_set_mode(self, run_mode: int) -> None:
        """Switch operating mode using current temp/gear fallbacks."""
        state = self.data
        temp_unit = state.temp_unit if state else 0
        default_temp = 75 if temp_unit == 1 else 24
        target_temp = (
            int(round(state.target_temp))
            if state and state.target_temp is not None
            else default_temp
        )
        run_gear = (
            state.run_gear
            if state and state.run_gear is not None and 1 <= state.run_gear <= 10
            else 3
        )
        await self.client.async_set_mode(
            self.device_id,
            run_mode=run_mode,
            target_temp=target_temp,
            temp_unit=temp_unit,
            run_gear=run_gear,
        )
        if run_mode in (RUN_MODE_LEVEL, *TEMP_MODES):
            self._last_heating_mode = run_mode
        await self._post_command_refresh()

    async def async_set_temperature(self, target_temp: float) -> None:
        """Set target temperature (switching into Temperature mode first if needed)."""
        state = self.data
        temp_unit = state.temp_unit if state else 0
        current_mode = state.run_mode if state and state.run_mode else RUN_MODE_TEMPERATURE

        if current_mode not in TEMP_MODES:
            run_gear = (
                state.run_gear
                if state and state.run_gear is not None and 1 <= state.run_gear <= 10
                else 3
            )
            await self.client.async_set_mode(
                self.device_id,
                run_mode=RUN_MODE_TEMPERATURE,
                target_temp=int(round(target_temp)),
                temp_unit=temp_unit,
                run_gear=run_gear,
            )
            self._last_heating_mode = RUN_MODE_TEMPERATURE
        else:
            await self.client.async_set_temperature(
                self.device_id,
                target_temp=int(round(target_temp)),
                temp_unit=temp_unit,
                run_mode=current_mode,
            )
        await self._post_command_refresh()

    async def async_set_level(self, level: int) -> None:
        """Set heater level / fan speed."""
        state = self.data
        current_mode = state.run_mode if state and state.run_mode else RUN_MODE_LEVEL
        await self.client.async_set_level(
            self.device_id,
            run_gear=int(level),
            run_mode=current_mode,
        )
        await self._post_command_refresh()

    async def async_set_auto_start_stop(self, enabled: bool) -> None:
        """Toggle Auto Start/Stop."""
        await self.client.async_set_auto_start_stop(self.device_id, enabled)
        await self._post_command_refresh()
