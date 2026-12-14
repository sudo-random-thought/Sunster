"""Constants for the Sunster WiFi integration."""
from __future__ import annotations

DOMAIN = "sunster_wifi"

API_BASE_URL = "https://www.booyoodapp.com/api"
APP_NAME = "Sunster"
APP_VERSION = "2.2.000"
APP_PLATFORM = "Android"
INTERFACE_VERSION = "4"

DEFAULT_HEADERS: dict[str, str] = {
    "Accept-AppName": APP_NAME,
    "Accept-AppVersion": APP_VERSION,
    "Accept-Platform": APP_PLATFORM,
    "Interface-Version": INTERFACE_VERSION,
    "Accept-Language": "en",
}

CONF_ACCOUNT = "account"
CONF_PASSWORD = "password"
CONF_DEVICE_ID = "device_id"
CONF_DEVICE_NAME = "device_name"
CONF_PRODUCT_MODEL = "product_model"
CONF_DEVICE_SN = "device_sn"
CONF_PRODUCT_TYPE = "product_type"

# productType of liquid (coolant) parking heaters such as the LQ-4G.
PRODUCT_TYPE_WATER = "WH"
# Controller / model names of liquid heaters (air heaters are "YAH-...").
WATER_MODEL_PREFIXES = ("YWH", "LQ", "SUNSTER LQ")

CONF_POLL_INTERVAL = "poll_interval"
CONF_FUEL_MIN_RATE = "fuel_min_rate"
CONF_FUEL_MAX_RATE = "fuel_max_rate"
CONF_FUEL_PLUS_RATE = "fuel_plus_rate"

DEFAULT_POLL_INTERVAL = 30
MIN_POLL_INTERVAL = 15
MAX_POLL_INTERVAL = 300

# Default fuel consumption estimates (L/h) for 8 kW TB10 heaters.
DEFAULT_FUEL_MIN_RATE = 0.16
DEFAULT_FUEL_MAX_RATE = 0.48
DEFAULT_FUEL_PLUS_RATE = 0.50

# Power states reported in devicesProps.onOff (2, 5, 6, 7, 8 are ON-side states).
ON_STATES = frozenset({2, 5, 6, 7, 8})

# Operating modes (devicesProps.runM).
RUN_MODE_LEVEL = 1
RUN_MODE_TEMPERATURE = 2
RUN_MODE_VENTILATION = 3
RUN_MODE_MAX_HEAT = 4
RUN_MODE_SINGLE = 5
RUN_MODE_CONSTANT_TEMP = 6

BUTTON_TO_MODE: dict[str, int] = {
    "gMode": RUN_MODE_LEVEL,
    "tMode": RUN_MODE_TEMPERATURE,
    "aMode": RUN_MODE_VENTILATION,
    "stMode": RUN_MODE_MAX_HEAT,
    "dMode": RUN_MODE_SINGLE,
    "hMode": RUN_MODE_CONSTANT_TEMP,
}

MODE_TO_LABEL: dict[int, str] = {
    RUN_MODE_LEVEL: "Level",
    RUN_MODE_TEMPERATURE: "Temperature",
    RUN_MODE_VENTILATION: "Ventilation",
    RUN_MODE_MAX_HEAT: "Max Heat",
    RUN_MODE_SINGLE: "Single",
    RUN_MODE_CONSTANT_TEMP: "Constant Temp",
}

LABEL_TO_MODE: dict[str, int] = {label: mode for mode, label in MODE_TO_LABEL.items()}

HEATING_MODES = frozenset(
    {
        RUN_MODE_LEVEL,
        RUN_MODE_TEMPERATURE,
        RUN_MODE_MAX_HEAT,
        RUN_MODE_SINGLE,
        RUN_MODE_CONSTANT_TEMP,
    }
)

TEMP_MODES = frozenset({RUN_MODE_TEMPERATURE, RUN_MODE_CONSTANT_TEMP})
LEVEL_MODES = frozenset({RUN_MODE_LEVEL, RUN_MODE_VENTILATION})

TEMP_MIN_C = 8
TEMP_MAX_C = 36
TEMP_MIN_F = 46
TEMP_MAX_F = 97

DEFAULT_SHIFT_MIN = 1
DEFAULT_SHIFT_MAX = 10

COMMAND_REFRESH_DELAY = 1.5
# The cloud refuses commands sent too close together ("Too many requests. Retry in 2s.").
COMMAND_MIN_GAP = 2.5
# Waits between retries after "Device busy" or "Too many requests".
COMMAND_BUSY_DELAYS = (2.5, 3, 4, 5)
# Wait before the single retry after "Operation failed" (level / temperature only).
COMMAND_FAILED_DELAY = 2
# How long a confirmed value wins over an older value still in the cloud's copy.
CONFIRMED_HOLD_SECONDS = 15
API_TIMEOUT_SECONDS = 25
