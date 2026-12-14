"""Ventilation fan entity: on/off and speed presets."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PRESETS, REG_EXTRACT_SETPOINT, REG_POWER, REG_SUPPLY_SETPOINT
from .coordinator import AspirComfortConfigEntry, AspirComfortCoordinator
from .entity import AspirComfortEntity

PARALLEL_UPDATES = 1


def presets_from_options(options: dict[str, Any]) -> dict[str, tuple[int, int]]:
    return {
        name: (
            int(options.get(f"{name}_supply", supply)),
            int(options.get(f"{name}_extract", extract)),
        )
        for name, (supply, extract) in PRESETS.items()
    }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AspirComfortConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([VentilationFan(entry.runtime_data, presets_from_options(dict(entry.options)))])


class VentilationFan(AspirComfortEntity, FanEntity):
    """The unit as a fan: on/off plus low/medium/high presets."""

    _attr_name = None  # the device itself
    _attr_supported_features = (
        FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF | FanEntityFeature.PRESET_MODE
    )
    _registers = (REG_POWER, REG_SUPPLY_SETPOINT, REG_EXTRACT_SETPOINT)

    def __init__(
        self, coordinator: AspirComfortCoordinator, presets: dict[str, tuple[int, int]]
    ) -> None:
        super().__init__(coordinator, "ventilation")
        self._presets = presets
        self._attr_preset_modes = list(presets)

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.is_on

    @property
    def preset_mode(self) -> str | None:
        supply = self.coordinator.value(REG_SUPPLY_SETPOINT, 0.01)
        extract = self.coordinator.value(REG_EXTRACT_SETPOINT, 0.01)
        if supply is None or extract is None:
            return None
        for name, (p_supply, p_extract) in self._presets.items():
            if abs(supply - p_supply) < 1 and abs(extract - p_extract) < 1:
                return name
        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        supply, extract = self._presets[preset_mode]
        await self.coordinator.async_set_speeds(supply, extract)

    async def async_turn_on(
        self, percentage: int | None = None, preset_mode: str | None = None, **kwargs: Any
    ) -> None:
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
            return
        if not self.coordinator.raw(REG_SUPPLY_SETPOINT) and not self.coordinator.raw(
            REG_EXTRACT_SETPOINT
        ):
            # Turned off with speeds at zero: start at medium.
            await self.async_set_preset_mode("medium")
            return
        await self.coordinator.async_set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        # Speeds are kept, so turning on again resumes the same speed.
        await self.coordinator.async_set_power(False)
