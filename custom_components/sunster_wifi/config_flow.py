"""Config flow and options flow for Sunster WiFi."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SunsterApiError, SunsterAuthError, SunsterCloudClient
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
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class SunsterWifiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sunster WiFi."""

    VERSION = 1

    def __init__(self) -> None:
        self._account: str = ""
        self._password: str = ""
        self._devices: list[dict[str, Any]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle account login step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            account = str(user_input[CONF_ACCOUNT]).strip()
            password = str(user_input[CONF_PASSWORD])

            session = async_get_clientsession(self.hass)
            client = SunsterCloudClient(session, account=account, password=password)

            try:
                await client.async_login()
                devices = await client.async_get_devices()
            except SunsterAuthError:
                errors["base"] = "invalid_auth"
            except SunsterApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during Sunster WiFi login")
                errors["base"] = "unknown"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    self._account = account
                    self._password = password
                    self._devices = devices

                    if len(devices) == 1:
                        return await self._create_entry_for_device(devices[0])
                    return await self.async_step_device()

        schema = vol.Schema(
            {
                vol.Required(CONF_ACCOUNT): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select a heater when the Sunster account has multiple devices."""
        if user_input is not None:
            selected_id = str(user_input[CONF_DEVICE_ID])
            for dev in self._devices:
                if str(dev.get("deviceId")) == selected_id:
                    return await self._create_entry_for_device(dev)

        options: dict[str, str] = {}
        for dev in self._devices:
            dev_id = str(dev.get("deviceId") or "")
            if not dev_id:
                continue
            name = dev.get("deviceName") or f"Sunster {dev_id}"
            model = dev.get("productModel") or dev.get("productName") or "Heater"
            net = dev.get("networkType") or "Unknown"
            status = dev.get("status") or "unknown"
            options[dev_id] = f"{name} ({model} · {net} · {status})"

        if not options:
            return self.async_abort(reason="no_devices")

        schema = vol.Schema({vol.Required(CONF_DEVICE_ID): vol.In(options)})
        return self.async_show_form(step_id="device", data_schema=schema)

    async def _create_entry_for_device(
        self, device: dict[str, Any]
    ) -> ConfigFlowResult:
        """Create a config entry for the chosen Sunster device."""
        device_id = str(device.get("deviceId") or "")
        if not device_id:
            return self.async_abort(reason="no_devices")

        await self.async_set_unique_id(device_id)
        self._abort_if_unique_id_configured()

        device_name = str(device.get("deviceName") or f"Sunster {device_id}")
        product_model = str(
            device.get("productModel") or device.get("productName") or "TB10 WiFi"
        )
        device_sn = str(device.get("deviceSn") or "")

        return self.async_create_entry(
            title=device_name,
            data={
                CONF_ACCOUNT: self._account,
                CONF_PASSWORD: self._password,
                CONF_DEVICE_ID: device_id,
                CONF_DEVICE_NAME: device_name,
                CONF_PRODUCT_MODEL: product_model,
                CONF_DEVICE_SN: device_sn,
                CONF_PRODUCT_TYPE: str(device.get("productType") or ""),
            },
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Trigger re-authentication when the Sunster password changes."""
        self._account = str(entry_data.get(CONF_ACCOUNT) or "")
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user for updated Sunster credentials."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            account = str(user_input[CONF_ACCOUNT]).strip()
            password = str(user_input[CONF_PASSWORD])

            session = async_get_clientsession(self.hass)
            client = SunsterCloudClient(session, account=account, password=password)
            try:
                await client.async_login()
            except SunsterAuthError:
                errors["base"] = "invalid_auth"
            except SunsterApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during Sunster WiFi reauth")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_ACCOUNT: account,
                        CONF_PASSWORD: password,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_ACCOUNT, default=self._account): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return SunsterWifiOptionsFlow()


class SunsterWifiOptionsFlow(OptionsFlow):
    """Configure polling interval and fuel rate estimation."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage integration options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self.config_entry.options
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_POLL_INTERVAL,
                default=opts.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
            ): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_POLL_INTERVAL, max=MAX_POLL_INTERVAL),
            ),
        }
        coordinator = getattr(self.config_entry, "runtime_data", None)
        if not (coordinator and coordinator.is_water):
            # Fuel use is only estimated for air heaters.
            fields.update(
                {
                    vol.Required(
                        CONF_FUEL_MIN_RATE,
                        default=opts.get(CONF_FUEL_MIN_RATE, DEFAULT_FUEL_MIN_RATE),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=5.0)),
                    vol.Required(
                        CONF_FUEL_MAX_RATE,
                        default=opts.get(CONF_FUEL_MAX_RATE, DEFAULT_FUEL_MAX_RATE),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=5.0)),
                    vol.Required(
                        CONF_FUEL_PLUS_RATE,
                        default=opts.get(CONF_FUEL_PLUS_RATE, DEFAULT_FUEL_PLUS_RATE),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=5.0)),
                }
            )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
