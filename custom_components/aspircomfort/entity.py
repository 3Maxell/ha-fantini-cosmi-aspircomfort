"""Base entity for the AspirComfort integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import AspirComfortCoordinator


class AspirComfortEntity(CoordinatorEntity[AspirComfortCoordinator]):
    """An entity of the ventilation unit."""

    _attr_has_entity_name = True
    # Registers this entity needs; it is unavailable while any is missing.
    _registers: tuple[int, ...] = ()

    def __init__(self, coordinator: AspirComfortCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        base = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{base}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, base)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=MODEL,
        )

    @property
    def available(self) -> bool:
        return super().available and all(
            self.coordinator.raw(address) is not None for address in self._registers
        )
