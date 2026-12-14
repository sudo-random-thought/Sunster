"""Climate platform for Sunster WiFi diesel heaters."""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SunsterWifiConfigEntry, build_device_info
from .const import (
    LABEL_TO_MODE,
    MODE_TO_LABEL,
    RUN_MODE_CONSTANT_TEMP,
    RUN_MODE_LEVEL,
    RUN_MODE_MAX_HEAT,
    RUN_MODE_TEMPERATURE,
    RUN_MODE_VENTILATION,
    TEMP_MAX_C,
    TEMP_MAX_F,
    TEMP_MIN_C,
    TEMP_MIN_F,
    TEMP_MODES,
)
from .coordinator import SunsterWifiCoordinator

PRESET_MODES_ORDER = (
    RUN_MODE_TEMPERATURE,
    RUN_MODE_LEVEL,
    RUN_MODE_MAX_HEAT,
    RUN_MODE_CONSTANT_TEMP,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunsterWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Sunster WiFi climate entity."""
    coordinator = entry.runtime_data
    if coordinator.is_water:
        return  # liquid heaters: only status and start/stop are known so far
    async_add_entities([SunsterWifiClimate(coordinator, entry)])


class SunsterWifiClimate(CoordinatorEntity[SunsterWifiCoordinator], ClimateEntity):
    """Thermostat representation of a Sunster WiFi diesel heater."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_target_temperature_step = 1.0
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{coordinator.device_id}_climate"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def available(self) -> bool:
        """Entity is available when coordinator succeeded and device is online in cloud."""
        return super().available and bool(self.coordinator.data and self.coordinator.data.online)

    @property
    def temperature_unit(self) -> str:
        """Return temperature unit reported by the heater."""
        state = self.coordinator.data
        if state and state.temp_unit == 1:
            return UnitOfTemperature.FAHRENHEIT
        return UnitOfTemperature.CELSIUS

    @property
    def min_temp(self) -> float:
        """Minimum target temperature for the current unit."""
        if self.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return float(TEMP_MIN_F)
        return float(TEMP_MIN_C)

    @property
    def max_temp(self) -> float:
        """Maximum target temperature for the current unit."""
        if self.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return float(TEMP_MAX_F)
        return float(TEMP_MAX_C)

    @property
    def current_temperature(self) -> float | None:
        """Ambient temperature reported by the heater."""
        state = self.coordinator.data
        return state.ambient_temp if state else None

    @property
    def target_temperature(self) -> float | None:
        """Target temperature when in a temperature-controlled mode."""
        state = self.coordinator.data
        if not state:
            return None
        return state.target_temp

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Supported HVAC modes based on controller capabilities."""
        modes = [HVACMode.OFF, HVACMode.HEAT]
        state = self.coordinator.data
        if state and (
            RUN_MODE_VENTILATION in state.supported_modes or not state.supported_modes
        ):
            modes.append(HVACMode.FAN_ONLY)
        return modes

    @property
    def hvac_mode(self) -> HVACMode:
        """Current HVAC mode."""
        state = self.coordinator.data
        if not state or not state.is_on:
            return HVACMode.OFF
        if state.run_mode == RUN_MODE_VENTILATION:
            return HVACMode.FAN_ONLY
        return HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        """Current operating action."""
        state = self.coordinator.data
        if not state or not state.is_on:
            return HVACAction.OFF
        if state.run_mode == RUN_MODE_VENTILATION:
            return HVACAction.FAN
        return HVACAction.HEATING

    @property
    def preset_modes(self) -> list[str]:
        """Supported heating presets based on controller buttons."""
        state = self.coordinator.data
        supported = set(state.supported_modes) if state and state.supported_modes else set(PRESET_MODES_ORDER)
        return [
            MODE_TO_LABEL[m]
            for m in PRESET_MODES_ORDER
            if m in supported and m in MODE_TO_LABEL
        ]

    @property
    def preset_mode(self) -> str | None:
        """Current preset mode."""
        state = self.coordinator.data
        if not state or state.run_mode not in PRESET_MODES_ORDER:
            return None
        return MODE_TO_LABEL.get(state.run_mode)

    @property
    def fan_modes(self) -> list[str]:
        """Heat level / ventilation speed steps 1..10."""
        state = self.coordinator.data
        s_min = state.shift_min if state else 1
        s_max = state.shift_max if state else 10
        return [str(level) for level in range(s_min, s_max + 1)]

    @property
    def fan_mode(self) -> str | None:
        """Current heat level / fan speed."""
        state = self.coordinator.data
        if not state or state.run_gear is None:
            return None
        clamped = max(state.shift_min, min(state.shift_max, state.run_gear))
        return str(clamped)

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return supported climate features."""
        features = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.FAN_MODE
            | ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
        )
        if self.preset_modes:
            features |= ClimateEntityFeature.PRESET_MODE
        return features

    async def async_turn_on(self) -> None:
        """Turn the heater on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn the heater off."""
        await self.coordinator.async_turn_off()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set HVAC mode (off, heat, fan_only)."""
        state = self.coordinator.data
        if hvac_mode == HVACMode.OFF:
            await self.coordinator.async_turn_off()
            return

        if hvac_mode == HVACMode.FAN_ONLY:
            if not state or not state.is_on:
                if not await self.coordinator.async_turn_on():
                    return
            await self.coordinator.async_set_mode(RUN_MODE_VENTILATION)
            return

        if hvac_mode == HVACMode.HEAT:
            if not state or not state.is_on:
                if not await self.coordinator.async_turn_on():
                    return
            if state and state.run_mode == RUN_MODE_VENTILATION:
                await self.coordinator.async_set_mode(self.coordinator.last_heating_mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Switch heater preset mode."""
        mode = LABEL_TO_MODE.get(preset_mode)
        if mode is None:
            return
        state = self.coordinator.data
        if not state or not state.is_on:
            if not await self.coordinator.async_turn_on():
                return
        await self.coordinator.async_set_mode(mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set target temperature (switches to Temperature mode if needed)."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        await self.coordinator.async_set_temperature(float(temp))

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set heat level or ventilation fan speed (1..10)."""
        try:
            level = int(fan_mode)
        except ValueError:
            return
        state = self.coordinator.data
        if state and state.run_mode in TEMP_MODES:
            if not await self.coordinator.async_set_mode(RUN_MODE_LEVEL):
                return
        await self.coordinator.async_set_level(level)
