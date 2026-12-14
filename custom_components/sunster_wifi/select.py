"""Select platform for Sunster WiFi operating mode."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SunsterWifiConfigEntry, build_device_info
from .const import LABEL_TO_MODE, MODE_TO_LABEL
from .coordinator import SunsterWifiCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunsterWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunster WiFi select entities."""
    coordinator = entry.runtime_data
    if coordinator.is_water:
        return  # liquid heaters: only status and start/stop are known so far
    async_add_entities([SunsterOperatingModeSelect(coordinator, entry)])


class SunsterOperatingModeSelect(
    CoordinatorEntity[SunsterWifiCoordinator], SelectEntity
):
    """Select entity for the heater's operating mode."""

    _attr_has_entity_name = True
    _attr_name = "Operating Mode"
    _attr_icon = "mdi:tune"

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_operating_mode"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data and self.coordinator.data.online)

    @property
    def options(self) -> list[str]:
        state = self.coordinator.data
        if state and state.supported_modes:
            opts = [
                MODE_TO_LABEL[m] for m in state.supported_modes if m in MODE_TO_LABEL
            ]
            if opts:
                return opts
        return list(MODE_TO_LABEL.values())

    @property
    def current_option(self) -> str | None:
        state = self.coordinator.data
        if not state or state.run_mode is None:
            return None
        return MODE_TO_LABEL.get(state.run_mode)

    async def async_select_option(self, option: str) -> None:
        mode = LABEL_TO_MODE.get(option)
        if mode is not None:
            await self.coordinator.async_set_mode(mode)
