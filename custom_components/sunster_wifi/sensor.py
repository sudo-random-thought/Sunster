"""Sensor platform for Sunster WiFi diesel heaters."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_PARTS_PER_MILLION,
    EntityCategory,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricPotential,
    UnitOfLength,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SunsterWifiConfigEntry, build_device_info
from .coordinator import SunsterDeviceState, SunsterWifiCoordinator


@dataclass(frozen=True, kw_only=True)
class SunsterSensorDescription(SensorEntityDescription):
    """Describe a Sunster WiFi sensor."""

    value_fn: Callable[[SunsterDeviceState], Any]
    unit_fn: Callable[[SunsterDeviceState], str | None] | None = None
    attrs_fn: Callable[[SunsterDeviceState], dict[str, Any]] | None = None


def _temp_unit(state: SunsterDeviceState) -> str:
    return (
        UnitOfTemperature.FAHRENHEIT
        if state.temp_unit == 1
        else UnitOfTemperature.CELSIUS
    )


def _alt_unit(state: SunsterDeviceState) -> str:
    return UnitOfLength.FEET if state.altitude_unit == "ft" else UnitOfLength.METERS


SENSOR_DESCRIPTIONS: tuple[SunsterSensorDescription, ...] = (
    SunsterSensorDescription(
        key="ambient_temp",
        name="Ambient Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        unit_fn=_temp_unit,
        value_fn=lambda s: s.ambient_temp,
    ),
    SunsterSensorDescription(
        key="case_temp",
        name="Case Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-high",
        unit_fn=_temp_unit,
        value_fn=lambda s: s.case_temp,
    ),
    SunsterSensorDescription(
        key="voltage",
        name="Supply Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=lambda s: s.voltage,
    ),
    SunsterSensorDescription(
        key="altitude",
        name="Altitude",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:image-filter-hdr",
        unit_fn=_alt_unit,
        value_fn=lambda s: s.altitude,
    ),
    SunsterSensorDescription(
        key="rssi",
        name="WiFi Signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        value_fn=lambda s: s.rssi,
    ),
    SunsterSensorDescription(
        key="run_status",
        name="Running Status",
        icon="mdi:information-outline",
        value_fn=lambda s: s.run_status,
        attrs_fn=lambda s: {
            "update_time": s.update_time,
            "on_off_raw": s.on_off_raw,
            "properties": s.properties,
        },
    ),
    SunsterSensorDescription(
        key="fault_code",
        name="Fault Code",
        icon="mdi:alert-circle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.fault_code,
        attrs_fn=lambda s: {"message": s.fault_message},
    ),
    SunsterSensorDescription(
        key="co",
        name="Carbon Monoxide",
        device_class=SensorDeviceClass.CO,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        suggested_display_precision=1,
        value_fn=lambda s: s.co_ppm,
    ),
    SunsterSensorDescription(
        key="fuel_rate",
        name="Fuel Consumption Rate",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fuel",
        native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_HOUR,
        suggested_display_precision=2,
        value_fn=lambda s: s.fuel_rate,
    ),
)


# Air-heater sensors that also apply to liquid heaters.
WATER_SHARED_KEYS = {"voltage", "run_status", "fault_code"}

WATER_SENSOR_DESCRIPTIONS: tuple[SunsterSensorDescription, ...] = (
    SunsterSensorDescription(
        key="coolant_temp",
        name="Coolant Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:coolant-temperature",
        unit_fn=_temp_unit,
        value_fn=lambda s: s.coolant_temp,
    ),
    SunsterSensorDescription(
        key="target_temp",
        name="Target Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit_fn=_temp_unit,
        value_fn=lambda s: s.target_temp,
    ),
    # devicesProps.srt: probably the configured run time; unit not confirmed.
    SunsterSensorDescription(
        key="heating_duration",
        name="Heating Duration",
        icon="mdi:timer-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.heating_duration,
    ),
    # devicesProps.rsi as sent; the scale on LTE controllers is not confirmed.
    SunsterSensorDescription(
        key="cellular_signal",
        name="Cellular Signal",
        icon="mdi:signal",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.signal_raw,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunsterWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunster WiFi sensor entities."""
    coordinator = entry.runtime_data
    if coordinator.is_water:
        async_add_entities(
            SunsterWifiSensor(coordinator, entry, desc)
            for desc in (
                *WATER_SENSOR_DESCRIPTIONS,
                *(d for d in SENSOR_DESCRIPTIONS if d.key in WATER_SHARED_KEYS),
            )
        )
        return
    entities: list[SensorEntity] = [
        SunsterWifiSensor(coordinator, entry, desc) for desc in SENSOR_DESCRIPTIONS
    ]
    entities.append(SunsterFuelUsedSensor(coordinator, entry))
    async_add_entities(entities)


class SunsterWifiSensor(CoordinatorEntity[SunsterWifiCoordinator], SensorEntity):
    """Standard sensor backed by SunsterWifiCoordinator."""

    _attr_has_entity_name = True
    entity_description: SunsterSensorDescription

    def __init__(
        self,
        coordinator: SunsterWifiCoordinator,
        entry: SunsterWifiConfigEntry,
        description: SunsterSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}"
        self._attr_device_info = build_device_info(coordinator, entry)

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.unit_fn and self.coordinator.data:
            return self.entity_description.unit_fn(self.coordinator.data)
        return self.entity_description.native_unit_of_measurement

    @property
    def native_value(self) -> Any:
        state = self.coordinator.data
        if not state:
            return None
        return self.entity_description.value_fn(state)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        state = self.coordinator.data
        if state and self.entity_description.attrs_fn:
            return self.entity_description.attrs_fn(state)
        return None


class SunsterFuelUsedSensor(CoordinatorEntity[SunsterWifiCoordinator], RestoreSensor):
    """Cumulative estimated diesel fuel used (L), persisted across HA restarts."""

    _attr_has_entity_name = True
    _attr_name = "Fuel Used"
    _attr_icon = "mdi:gas-station"
    _attr_device_class = SensorDeviceClass.VOLUME
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_suggested_display_precision = 2

    def __init__(
        self, coordinator: SunsterWifiCoordinator, entry: SunsterWifiConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_fuel_used"
        self._attr_device_info = build_device_info(coordinator, entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_sensor_data = await self.async_get_last_sensor_data()
        if last_sensor_data and last_sensor_data.native_value is not None:
            try:
                self.coordinator.restore_fuel_total(float(last_sensor_data.native_value))
            except (TypeError, ValueError):
                pass

    @property
    def native_value(self) -> float | None:
        state = self.coordinator.data
        return state.fuel_total if state else None
