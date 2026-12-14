"""Button platform for Sunster WiFi."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SunsterWifiConfigEntry, build_device_info
from .coordinator import SunsterWifiCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunsterWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunster WiFi button entities."""
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = [SunsterRefreshButton(coordinator, entry)]
    if not coordinator.is_water:
        entities.append(SunsterResetFuelButton(coordinator, entry))
    async_add_entities(entities)


class SunsterRefreshButton(CoordinatorEntity[SunsterWifiCoordinator], ButtonEntity):
    """Trigger POST /devices/iot/refresh/{deviceId} to poll live state from the heater."""

    _attr_has_entity_name = True
    _attr_name = "Refresh Status"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_refresh"
        self._attr_device_info = build_device_info(coordinator, entry)

    async def async_press(self) -> None:
        await self.coordinator.async_refresh_from_device()


class SunsterResetFuelButton(CoordinatorEntity[SunsterWifiCoordinator], ButtonEntity):
    """Reset the cumulative estimated fuel used counter to zero."""

    _attr_has_entity_name = True
    _attr_name = "Reset Fuel Used"
    _attr_icon = "mdi:gas-station-off"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_reset_fuel"
        self._attr_device_info = build_device_info(coordinator, entry)

    async def async_press(self) -> None:
        self.coordinator.reset_fuel_total()
