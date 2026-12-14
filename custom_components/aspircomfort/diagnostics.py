"""Diagnostics: the raw registers, useful to extend the register map."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import AspirComfortConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AspirComfortConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "config": {k: v for k, v in entry.data.items() if k != "port"},
        "options": dict(entry.options),
        "bus_stats": dict(coordinator.client.stats),
        "registers": {
            f"{address} (0x{address:04X})": value
            for address, value in sorted((coordinator.data or {}).items())
        },
    }
