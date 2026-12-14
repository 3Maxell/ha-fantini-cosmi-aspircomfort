"""Switches: hydronic integration and dehumidification."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    DOMAIN,
    INTEGRATION_OFF,
    INTEGRATION_ON,
    MODE_DEHUMIDIFICATION,
    MODE_VENTILATION,
    REG_INTEGRATION,
    REG_MODE,
)
from .coordinator import AspirComfortConfigEntry, AspirComfortCoordinator
from .entity import AspirComfortEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AspirComfortConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            RegisterSwitch(
                coordinator, "hydronic_integration", REG_INTEGRATION, INTEGRATION_ON, INTEGRATION_OFF
            ),
            RegisterSwitch(
                coordinator,
                "dehumidification",
                REG_MODE,
                MODE_DEHUMIDIFICATION,
                MODE_VENTILATION,
                enabled_default=False,
            ),
        ]
    )


class RegisterSwitch(AspirComfortEntity, SwitchEntity):
    """Switch between two known values of a register.

    If the register holds any other value the switch refuses to write, so an
    unknown configuration of the unit is never overwritten.
    """

    def __init__(
        self,
        coordinator: AspirComfortCoordinator,
        key: str,
        address: int,
        on_value: int,
        off_value: int,
        enabled_default: bool = True,
    ) -> None:
        super().__init__(coordinator, key)
        self._address = address
        self._on = on_value
        self._off = off_value
        self._registers = (address,)
        self._attr_entity_registry_enabled_default = enabled_default

    @property
    def is_on(self) -> bool | None:
        raw = self.coordinator.raw(self._address)
        if raw == self._on:
            return True
        if raw == self._off:
            return False
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"register_value": self.coordinator.raw(self._address)}

    async def _set(self, value: int) -> None:
        raw = self.coordinator.raw(self._address)
        if raw not in (self._on, self._off):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="unexpected_value",
                translation_placeholders={"address": str(self._address), "value": str(raw)},
            )
        await self.coordinator.async_write_register(self._address, value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(self._on)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(self._off)
