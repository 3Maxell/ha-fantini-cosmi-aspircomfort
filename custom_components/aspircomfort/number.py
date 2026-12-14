"""Number entities: fan speed setpoints and temperature setpoints."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    REG_EXTRACT_SETPOINT,
    REG_SETPOINT_MAX,
    REG_SETPOINT_MIN,
    REG_SUMMER_SETPOINT,
    REG_SUPPLY_SETPOINT,
    REG_WINTER_SETPOINT,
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
            SpeedNumber(coordinator, "supply_speed_setpoint", REG_SUPPLY_SETPOINT),
            SpeedNumber(coordinator, "extract_speed_setpoint", REG_EXTRACT_SETPOINT),
            TemperatureSetpoint(coordinator, "winter_setpoint", REG_WINTER_SETPOINT),
            TemperatureSetpoint(coordinator, "summer_setpoint", REG_SUMMER_SETPOINT),
        ]
    )


class SpeedNumber(AspirComfortEntity, NumberEntity):
    """Supply or extract fan speed setpoint, in %."""

    _attr_native_min_value = 10
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: AspirComfortCoordinator, key: str, address: int) -> None:
        super().__init__(coordinator, key)
        self._address = address
        self._registers = (address,)

    @property
    def native_value(self) -> float | None:
        return self.coordinator.value(self._address, 0.01)

    async def async_set_native_value(self, value: float) -> None:
        if self._address == REG_SUPPLY_SETPOINT:
            await self.coordinator.async_set_speeds(value, None)
        else:
            await self.coordinator.async_set_speeds(None, value)


class TemperatureSetpoint(AspirComfortEntity, NumberEntity):
    """Summer (STC) or winter (STH) room temperature setpoint."""

    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AspirComfortCoordinator, key: str, address: int) -> None:
        super().__init__(coordinator, key)
        self._address = address
        self._registers = (address,)

    @property
    def native_min_value(self) -> float:
        return self.coordinator.value(REG_SETPOINT_MIN, 0.1, True) or 15.0

    @property
    def native_max_value(self) -> float:
        return self.coordinator.value(REG_SETPOINT_MAX, 0.1, True) or 30.0

    @property
    def native_value(self) -> float | None:
        return self.coordinator.value(self._address, 0.1, True)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_register(self._address, int(round(value * 10)))
