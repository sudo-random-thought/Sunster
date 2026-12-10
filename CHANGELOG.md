# Changelog

## v1.1.0

- Parse the real cloud payload: Running Status from `OnOff`, supply voltage from `vcc`, Wi-Fi RSSI as negative dBm, fault message attribute.
- New Carbon Monoxide sensor (ppm, needs the heater's CO remote paired).
- Commands are sent one at a time; the latest value per control wins while one is in flight.
- "Device busy" and "Too many requests" replies are retried (up to 4 times, 2–5 s apart) with a 2.5 s minimum gap between commands; a failed level/temperature command is retried once; Off drops waiting commands.
- A confirmed value is shown at once and held for 15 s against an older cloud copy; cloud errors are shown as readable messages.

## v1.0.0

- Initial release of **Sunster WiFi** custom integration for Home Assistant.
- Cloud-polling integration for Sunster WiFi diesel heaters (Booyood / Sunster app REST API at `https://www.booyoodapp.com/api`, no Bluetooth required).
- UI Config Flow, multi-device picker, automatic token refresh on `401`, Re-auth flow, and Options flow.
- Exposes `climate`, `switch` (Power, Auto Start/Stop), `number` (Heat Level 1–10), `select` (Operating Mode), `button` (Refresh Status, Reset Fuel Used), `sensor` (Ambient/Case Temp, Voltage, Altitude, WiFi RSSI, Running Status, Fault Code, Fuel Rate, persistent Fuel Used), and `binary_sensor` (Online, Fault).
- Includes compact Sections dashboard YAML in `examples/diesel-heater-dashboard.yaml`.
