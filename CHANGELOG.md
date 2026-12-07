# Changelog

## v1.0.0

- Initial release of **Sunster WiFi** custom integration for Home Assistant.
- Cloud-polling integration for Sunster WiFi diesel heaters (Booyood / Sunster app REST API at `https://www.booyoodapp.com/api`, no Bluetooth required).
- UI Config Flow, multi-device picker, automatic token refresh on `401`, Re-auth flow, and Options flow.
- Exposes `climate`, `switch` (Power, Auto Start/Stop), `number` (Heat Level 1–10), `select` (Operating Mode), `button` (Refresh Status, Reset Fuel Used), `sensor` (Ambient/Case Temp, Voltage, Altitude, WiFi RSSI, Running Status, Fault Code, Fuel Rate, persistent Fuel Used), and `binary_sensor` (Online, Fault).
- Includes compact Sections dashboard YAML in `examples/diesel-heater-dashboard.yaml`.
