"""Binary sensor platform for Sunster WiFi diesel heaters."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Set up Sunster WiFi binary sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            SunsterOnlineBinarySensor(coordinator, entry),
            SunsterFaultBinarySensor(coordinator, entry),
        ]
    )


class SunsterOnlineBinarySensor(
    CoordinatorEntity[SunsterWifiCoordinator], BinarySensorEntity
):
    """Cloud connectivity status for the heater."""

    _attr_has_entity_name = True
    _attr_name = "Online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_online"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return state.online if state else None


class SunsterFaultBinarySensor(
    CoordinatorEntity[SunsterWifiCoordinator], BinarySensorEntity
):
    """Fault indicator when faultCode.fco != 0."""

    _attr_has_entity_name = True
    _attr_name = "Fault"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_fault"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return bool(state.fault_code != 0) if state else None
