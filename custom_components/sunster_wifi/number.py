"""Number platform for Sunster WiFi diesel heaters."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SunsterWifiConfigEntry, build_device_info
from .const import DEFAULT_SHIFT_MAX, DEFAULT_SHIFT_MIN
from .coordinator import SunsterWifiCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunsterWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunster WiFi number entities."""
    coordinator = entry.runtime_data
    if coordinator.is_water:
        return  # liquid heaters: only status and start/stop are known so far
    async_add_entities([SunsterHeatLevelNumber(coordinator, entry)])


class SunsterHeatLevelNumber(CoordinatorEntity[SunsterWifiCoordinator], NumberEntity):
    """Heat level / fan speed slider (1..10)."""

    _attr_has_entity_name = True
    _attr_name = "Heat Level"
    _attr_icon = "mdi:fire"
    _attr_native_step = 1.0
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_heat_level"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data and self.coordinator.data.online)

    @property
    def native_min_value(self) -> float:
        state = self.coordinator.data
        return float(state.shift_min if state else DEFAULT_SHIFT_MIN)

    @property
    def native_max_value(self) -> float:
        state = self.coordinator.data
        return float(state.shift_max if state else DEFAULT_SHIFT_MAX)

    @property
    def native_value(self) -> float | None:
        state = self.coordinator.data
        if not state or state.run_gear is None:
            return None
        return float(max(state.shift_min, min(state.shift_max, state.run_gear)))

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_level(int(round(value)))
