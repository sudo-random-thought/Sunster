# Sunster WiFi for Home Assistant

Control **Sunster WiFi** diesel heaters (such as the **Sunster TB10 / TB10Pro WiFi** using the **S-A2409PRO** / **XMZ-TB10** controller) directly from Home Assistant **over WiFi via the Booyood / Sunster Cloud API**—no Bluetooth adapter or ESP32 BLE proxy required.

> **Disclaimer:** This is an unofficial community integration using the manufacturer's cloud REST API (`https://www.booyoodapp.com/api`). It is not affiliated with or endorsed by Sunster or Booyood. Never rely solely on cloud-based automations for combustion heater safety.

---

## Supported Hardware & App

- **App / Cloud:** **Sunster** mobile app (`com.booyood.www.sunsterApp` / `https://www.booyoodapp.com/api`).
- **Prerequisite:** Your heater must already be paired to WiFi (or 4G) and visible in your **Sunster** app account.
- **Multiple Heaters:** Add the integration once per heater; each device gets its own independent entities, polling interval, and fuel calibration.

> **Note:** Models marked **Untested** below share the Sunster app's air-heater (`AH`) cloud API and capability-driven `buttons` / `buttonConfigs` protocol, but have not yet been validated against live hardware. Please open an issue or PR with confirmation if you test one!

| Model | Controller / Module | Connection | Status |
|---|---|---|---|
| **Sunster TB10WF / TB10Pro WiFi** | S-A2409PRO / A2409PW (`2BAZM-XMZTB10`) | WiFi + BT | **Tested** on live hardware |
| **Sunster SH W8** (8 kW split-type) | A2409PW panel | WiFi + BT | **Untested** |
| **Sunster TP RO 9KW** (all-in-one) | A2409WB panel | WiFi + BT | **Untested** |
| **Sunster TP BW** (8 kW all-in-one) | A2605 panel | WiFi + BT | **Untested** (if paired via Sunster app) |
| **S-A2409PRO Upgrade Switch** | S-A2409PRO LCD switch | WiFi + BT | **Untested** |
| **S-A2446 GSM/LTE Switch** | S-A2446 4G/5G LCD switch | 4G/LTE + BT | **Untested** |
| **Sunster LQ-4G 5 kW** (liquid heater) | YWH-A2301LTEES | 4G/LTE | **Experimental**: status and start/stop, see [Liquid Heaters](#liquid-heaters-experimental) |

### Not Supported

- **Bluetooth-only models** (e.g., TB10 BT, HTB1, TP B3, SH B2, S-DZ06 without WiFi/4G): No cloud link; use a local BLE integration such as [`Spettacolo83/homeassistant-diesel-heater`](https://github.com/Spettacolo83/homeassistant-diesel-heater).
- **RV Parking Air Conditioners** (e.g., S-AC1–S-AC4, DDK-KTD1/2; `productType: AC`).

---

## Installation

### Option 1: HACS (Recommended)

1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/sudo-random-thought/Sunster` with category **Integration**.
3. Search for **Sunster WiFi**, install it, and restart Home Assistant.

### Option 2: Manual Installation

1. Copy `custom_components/sunster_wifi` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & services → Add Integration**.
2. Search for **Sunster WiFi**.
3. Enter your **Sunster app** account (email or phone number) and password.
4. If your account has multiple heaters, select the one you want to add.

### Options (**Configure**)

- **Poll interval (seconds):** `15`–`300` seconds (default `30`).
- **Level 1 fuel rate (L/h):** Estimated burn rate at level 1 (default `0.16` L/h).
- **Level 10 fuel rate (L/h):** Estimated burn rate at level 10 (default `0.48` L/h).
- **Max Heat (Plus) fuel rate (L/h):** Estimated burn rate in Max Heat / Plus mode (default `0.50` L/h).

---

## Entities

All entity IDs below use `<device>` as your heater's entity prefix (for example `sunster_tb10`).

| Platform | Entity | Description |
|---|---|---|
| `climate` | `climate.<device>` | Thermostat (`Off`, `Heat`, `Fan only`), presets (`Temperature`, `Level`, `Max Heat`, `Constant Temp`), °C/°F target temp, fan/heat levels `1`–`10` |
| `switch` | `switch.<device>_power` | Main power ON/OFF |
| `switch` | `switch.<device>_auto_start_stop` | Automatic thermostat start/stop toggle |
| `number` | `number.<device>_heat_level` | Heat level / fan speed slider (`1`–`10`) |
| `select` | `select.<device>_operating_mode` | Operating mode selector (capability-driven from controller) |
| `button` | `button.<device>_refresh_status` | Trigger an immediate active cloud refresh (`POST /devices/iot/refresh/{id}`) |
| `button` | `button.<device>_reset_fuel_used` | Reset the cumulative **Fuel Used** counter to `0` |
| `sensor` | `sensor.<device>_ambient_temperature` | Ambient room temperature (`roT`; uses paired A2422 wireless remote if present) |
| `sensor` | `sensor.<device>_case_temperature` | Heater shell / body temperature (`ShT`) |
| `sensor` | `sensor.<device>_supply_voltage` | Supply voltage (`Vol`, V) |
| `sensor` | `sensor.<device>_altitude` | Altitude (`Alt`, m or ft) |
| `sensor` | `sensor.<device>_wifi_signal` | WiFi signal strength (`rsi`, dBm, diagnostic) |
| `sensor` | `sensor.<device>_running_status` | Current run state text + raw `properties` diagnostic attribute |
| `sensor` | `sensor.<device>_fault_code` | Fault code (`0` = OK, diagnostic) |
| `sensor` | `sensor.<device>_fuel_consumption_rate` | Estimated instantaneous fuel burn rate (`L/h`) |
| `sensor` | `sensor.<device>_fuel_used` | Cumulative estimated fuel used (`L`, `total_increasing`, persisted across restarts) |
| `binary_sensor` | `binary_sensor.<device>_online` | Cloud connectivity status (`online` / `offline`) |
| `binary_sensor` | `binary_sensor.<device>_fault` | Problem indicator (`on` when `faultCode.fco != 0`) |

---

## Liquid Heaters (experimental)

Liquid / coolant heaters (`productType: WH`, such as the **LQ-4G**) use the same cloud status and start/stop calls as the air heaters, so they get a smaller set of entities:

| Entity | Description |
|---|---|
| `switch.<device>_power` | Start / stop the heater |
| `sensor.<device>_coolant_temperature` | Coolant temperature (`roT`); unknown in standby |
| `sensor.<device>_target_temperature` | Target temperature (`runT`), read-only |
| `sensor.<device>_heating_duration` | Configured heating duration (`srt`) as sent by the cloud; unit not confirmed |
| `sensor.<device>_supply_voltage` | Supply voltage; unknown in standby (the heater reports 0 V) |
| `sensor.<device>_cellular_signal` | Signal value (`rsi`) as sent by the cloud; scale not confirmed |
| `sensor.<device>_running_status`, `sensor.<device>_fault_code` | As above |
| `binary_sensor.<device>_online`, `binary_sensor.<device>_fault` | As above |
| `button.<device>_refresh_status` | As above |

Changing the target temperature or duration is not supported yet, because the app's command for it is not known. Fuel use is not estimated.

**Testing:** stay next to the heater the first time you start and stop it from Home Assistant. Then open the device page, choose **⋮ → Download diagnostics** once in standby and once while heating, and attach both files to an [issue](https://github.com/sudo-random-thought/Sunster/issues). Private details are hidden automatically, but look through the file before you post it.

---

## Fuel Estimation & Calibration

Because these heaters do not have a physical fuel level sensor, **Sunster WiFi** estimates fuel burn rate linearly between your configured Level 1 and Level 10 rates (and uses the Max Heat rate in Plus mode, or `0.0 L/h` when off, offline, or in Ventilation mode). **Fuel Used** integrates that rate over time (ignoring poll gaps longer than 5 minutes) and persists across Home Assistant restarts.

To calibrate for your specific heater:
1. Fill the tank completely and press **Reset Fuel Used**.
2. Run the heater normally for a day or more, then refill to the brim and note the actual liters added.
3. Multiply your configured **Level 1**, **Level 10**, and **Max Heat** rates by `actual_liters / sensor_fuel_used` in **Configure**.

---

## Compact Dashboard

A compact, mobile-friendly **Sections** dashboard is included at [`examples/diesel-heater-dashboard.yaml`](examples/diesel-heater-dashboard.yaml):

1. In Home Assistant, go to **Settings → Dashboards → Add Dashboard → New dashboard from scratch** (title: `Diesel Heater`, icon: `mdi:fire`).
2. Open the new dashboard → **⋮ (Edit dashboard) → ⋮ → Raw configuration editor**.
3. Paste the contents of `examples/diesel-heater-dashboard.yaml`.
4. Replace every `sunster_tb10` with your heater's entity prefix (check **Settings → Devices & services → Sunster WiFi → Entities**).
5. Save and close the editor.

---

## Troubleshooting & Notes

- **Heater shows `unavailable`:** When the heater is unplugged or offline in the Sunster app, `binary_sensor.<device>_online` is `off` and control entities become `unavailable` while diagnostic sensors remain readable.
- **A2422 Smart Wireless CO Remote:** When paired with the TB10 switch, the remote's ambient temperature is automatically reported as `ambient_temperature`. Raw cloud `properties` are exposed as an attribute on `sensor.<device>_running_status` for inspecting any additional telemetry keys reported by your hardware revision.
- **Re-authentication:** If your Sunster account password changes or the session expires, Home Assistant will prompt you to re-authenticate without losing entity history.
