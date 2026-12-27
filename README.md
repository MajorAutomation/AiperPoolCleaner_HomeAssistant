# Aiper Pool Cleaner (Local) for Home Assistant

A local, no-cloud Home Assistant integration for Aiper robotic pool cleaners (tested on the Surfer S2). It talks directly to the device over its service port on the local network — no BLE, no app, and no dependency on Aiper's cloud service.

![Aiper Pool Cleaner device card in Home Assistant](images/device-card.jpg)

## Features

- **Sensors:** battery %, charging state, status (standby/cleaning), uptime, current/last cleaning session, and the current cleaning schedule
- **Switch:** start/stop cleaning
- **Editable cleaning schedule:** start/end time pickers and a toggle per day of the week
- **Service:** `aiper_local.set_schedule` for scripting/automation-driven schedule changes

All entities are grouped under a single device on the Integrations page.

## Installation

### Home Assistant Marketplace (formerly HACS)

As of Home Assistant 2026.11, HACS is built in as the **Marketplace**.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MajorAutomation&repository=AiperPoolCleaner_HomeAssistant&category=integration)

Or manually:

1. Settings → Marketplace (on older versions: HACS) → ⋮ → Custom repositories
2. Add this repository URL, category "Integration"
3. Install "Aiper Pool Cleaner (Local)", then restart Home Assistant

### Manual

1. Copy `custom_components/aiper_local` into your Home Assistant `config/custom_components/` directory
2. Restart Home Assistant

## Setup

[![Open your Home Assistant instance and start setting up this integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=aiper_local)

Or manually: Settings → Devices & Services → Add Integration → "Aiper Pool Cleaner (Local)" → enter the device's IP address on your local network.

> **Before setup:** give the Aiper a **DHCP reservation** on your router (bind its IP to its MAC address) so it always gets the same local IP. This integration connects by IP address — if your router reassigns it a different one later, Home Assistant will lose contact with the device until the config entry is updated with the new address.

## Notes

- This integration communicates with the device over its service port (TCP 22222) on your local network. Your Aiper must be on the same network as Home Assistant.
- Reading the device's schedule, battery, and status back requires appending a small integer channel id to each command — this is handled internally by the integration.
- A Home Assistant **restart** (not just a config-entry Reload) is required after updating this integration, since changes to its Python files aren't reliably picked up by a Reload alone.

## Disclaimer

This is an unofficial, independently developed integration, reverse-engineered from the device's own local network traffic. It is not affiliated with or endorsed by Aiper. Use at your own risk.

## License

GPL-3.0 — see [LICENSE](LICENSE).
