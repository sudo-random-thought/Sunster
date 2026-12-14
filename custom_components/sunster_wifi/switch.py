"""Switch platform for Sunster WiFi diesel heaters."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
    """Set up Sunster WiFi switch entities."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = [SunsterPowerSwitch(coordinator, entry)]
    if not coordinator.is_water:
        entities.append(SunsterAutoStartStopSwitch(coordinator, entry))
    async_add_entities(entities)


class _SunsterBaseSwitch(CoordinatorEntity[SunsterWifiCoordinator], SwitchEntity):
    """Base switch bound to the Sunster WiFi coordinator."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SunsterWifiCoordinator,
        entry: SunsterWifiConfigEntry,
        key: str,
        name: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def available(self) -> bool:
        """Switch requires an online device."""
        return super().available and bool(self.coordinator.data and self.coordinator.data.online)


class SunsterPowerSwitch(_SunsterBaseSwitch):
    """Main power ON/OFF switch for the heater."""

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "power", "Power", "mdi:power")

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return state.is_on if state else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_turn_off()


class SunsterAutoStartStopSwitch(_SunsterBaseSwitch):
    """Automatic thermostat start/stop toggle."""

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(
            coordinator, entry, "auto_start_stop", "Auto Start/Stop", "mdi:thermostat-auto"
        )

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return state.auto_start_stop if state else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto_start_stop(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto_start_stop(False)
