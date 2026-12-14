"""Diagnostics download for Sunster WiFi, safe to attach to a public issue."""
from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

from . import SunsterWifiConfigEntry

REDACTED = "**REDACTED**"

# devicesBaseInfo identifies the owner's device, so only these values are shown.
BASE_INFO_SHOWN = {
    "status",
    "productType",
    "productId",
    "productModel",
    "productName",
    "firmwareVersion",
    "deviceVersion",
    "networkType",
}
STATUS_SECTIONS = ("devicesProps", "properties", "buttons", "buttonConfigs", "faultCode")

_PRIVATE_KEY = re.compile(
    r"lat|lng|lon|addr|loc|gps|city|imei|imsi|iccid|sim|phone|mobile|mail|token|"
    r"mac|user|account|passw|pwd|ssid|ip$|sn$|id$|serial|uuid|owner",
    re.IGNORECASE,
)
_PRIVATE_VALUE = re.compile(
    r"\d{8,}|@|(?:[0-9a-f]{2}:){5}|\d+\.\d+\.\d+\.\d+|-?\d+\.\d{4,}", re.IGNORECASE
)


def redact(value: Any) -> Any:
    """Hide values that could identify the owner, device or place; keep all keys."""
    if isinstance(value, dict):
        # properties: [{"key": "vcc", "value": "13.2V"}, ...]
        private_item = _PRIVATE_KEY.search(str(value.get("key") or ""))
        return {
            k: REDACTED
            if v not in (None, "")
            and (_PRIVATE_KEY.search(str(k)) or (k == "value" and private_item))
            else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    if value is not None and _PRIVATE_VALUE.search(str(value)):
        return REDACTED
    return value


def redact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the status reply with only known-harmless parts readable."""
    result: dict[str, Any] = {}
    for key, value in payload.items():
        if key == "devicesBaseInfo" and isinstance(value, dict):
            result[key] = {
                k: redact(v) if k in BASE_INFO_SHOWN else REDACTED
                for k, v in value.items()
            }
        elif key in STATUS_SECTIONS:
            result[key] = redact(value)
        else:
            result[key] = REDACTED
    return result


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SunsterWifiConfigEntry
) -> dict[str, Any]:
    """Return the last raw cloud status without private details."""
    coordinator = entry.runtime_data
    return {
        "liquid_heater": coordinator.is_water,
        "last_update_success": coordinator.last_update_success,
        "options": dict(entry.options),
        "status": redact_payload(coordinator.last_payload),
    }
