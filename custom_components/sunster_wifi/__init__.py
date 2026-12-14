"""The Sunster WiFi integration."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo

from .api import SunsterCloudClient
from .const import (
    CONF_ACCOUNT,
    CONF_DEVICE_ID,
    CONF_DEVICE_NAME,
    CONF_DEVICE_SN,
    CONF_FUEL_MAX_RATE,
    CONF_FUEL_MIN_RATE,
    CONF_FUEL_PLUS_RATE,
    CONF_PASSWORD,
    CONF_POLL_INTERVAL,
    CONF_PRODUCT_MODEL,
    CONF_PRODUCT_TYPE,
    DEFAULT_FUEL_MAX_RATE,
    DEFAULT_FUEL_MIN_RATE,
    DEFAULT_FUEL_PLUS_RATE,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
)
from .coordinator import SunsterWifiCoordinator, is_water_heater

PLATFORMS: list[Platform] = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
]

SunsterWifiConfigEntry = ConfigEntry[SunsterWifiCoordinator]


def build_device_info(coordinator: SunsterWifiCoordinator, entry: ConfigEntry) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for a Sunster WiFi heater."""
    state = coordinator.data
    model = (
        (state.product_model if state and state.product_model else None)
        or entry.data.get(CONF_PRODUCT_MODEL)
        or "TB10 WiFi"
    )
    name = (
        (state.device_name if state and state.device_name else None)
        or entry.data.get(CONF_DEVICE_NAME)
        or entry.title
    )
    info = DeviceInfo(
        identifiers={(DOMAIN, coordinator.device_id)},
        name=name,
        manufacturer="Sunster / Booyood",
        model=model,
    )
    if state and state.firmware_version:
        info["sw_version"] = str(state.firmware_version)
    if entry.data.get(CONF_DEVICE_SN):
        info["serial_number"] = str(entry.data[CONF_DEVICE_SN])
    return info


async def async_setup_entry(hass: HomeAssistant, entry: SunsterWifiConfigEntry) -> bool:
    """Set up Sunster WiFi from a config entry."""
    session = async_get_clientsession(hass)
    client = SunsterCloudClient(
        session,
        account=entry.data[CONF_ACCOUNT],
        password=entry.data[CONF_PASSWORD],
    )

    opts = entry.options
    coordinator = SunsterWifiCoordinator(
        hass,
        client,
        entry,
        device_id=str(entry.data[CONF_DEVICE_ID]),
        device_name=str(entry.data.get(CONF_DEVICE_NAME) or entry.title),
        poll_interval=int(opts.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
        fuel_min_rate=float(opts.get(CONF_FUEL_MIN_RATE, DEFAULT_FUEL_MIN_RATE)),
        fuel_max_rate=float(opts.get(CONF_FUEL_MAX_RATE, DEFAULT_FUEL_MAX_RATE)),
        fuel_plus_rate=float(opts.get(CONF_FUEL_PLUS_RATE, DEFAULT_FUEL_PLUS_RATE)),
        water_hint=is_water_heater(
            entry.data.get(CONF_PRODUCT_TYPE), entry.data.get(CONF_PRODUCT_MODEL)
        ),
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SunsterWifiConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant, entry: SunsterWifiConfigEntry
) -> None:
    """Reload entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)
