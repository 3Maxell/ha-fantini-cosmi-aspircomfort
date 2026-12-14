"""Binary sensors of the AspirComfort unit."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ALARM_REGISTERS,
    REG_ALARMS_1,
    REG_EXTRACT_ACTUAL,
    REG_EXTRACT_SETPOINT,
    REG_POWER,
    REG_SUPPLY_ACTUAL,
)
from .coordinator import AspirComfortConfigEntry, AspirComfortCoordinator
from .entity import AspirComfortEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AspirComfortConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AlarmBinarySensor(coordinator),
            WaterRequestBinarySensor(coordinator),
            ExtractPausedBinarySensor(coordinator),
        ]
    )


class AlarmBinarySensor(AspirComfortEntity, BinarySensorEntity):
    """On when any alarm bit is set, except AL04.

    AL04 (low water temperature) is part of normal winter operation: the unit
    raises it every 80-100 minutes to ask for hot water. It has its own sensor.
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _registers = ALARM_REGISTERS

    def __init__(self, coordinator: AspirComfortCoordinator) -> None:
        super().__init__(coordinator, "alarm")

    @property
    def is_on(self) -> bool | None:
        alarms = self.coordinator.active_alarms
        return None if alarms is None else any(number != 4 for number in alarms)


class WaterRequestBinarySensor(AspirComfortEntity, BinarySensorEntity):
    """AL04: water in the coil below about 28 °C.

    In winter the unit raises this bit, opens its water valve and drops the bit
    when the coil is warm again, so it doubles as "the unit wants hot water".
    """

    _registers = (REG_ALARMS_1,)

    def __init__(self, coordinator: AspirComfortCoordinator) -> None:
        super().__init__(coordinator, "water_request")

    @property
    def is_on(self) -> bool | None:
        word = self.coordinator.raw(REG_ALARMS_1)
        return None if word is None else bool(word & 0x0008)


class ExtractPausedBinarySensor(AspirComfortEntity, BinarySensorEntity):
    """Extract fan stopped by the unit although it should run.

    The tested unit stops the extract fan by itself for about 32 minutes every
    8 h 34 min (internal cycle, not commanded over Modbus).
    """

    _registers = (REG_POWER, REG_SUPPLY_ACTUAL, REG_EXTRACT_ACTUAL, REG_EXTRACT_SETPOINT)

    def __init__(self, coordinator: AspirComfortCoordinator) -> None:
        super().__init__(coordinator, "extract_paused")

    @property
    def is_on(self) -> bool | None:
        c = self.coordinator
        return (
            c.raw(REG_POWER) == 1
            and (c.raw(REG_EXTRACT_SETPOINT) or 0) > 0
            and (c.raw(REG_SUPPLY_ACTUAL) or 0) > 0
            and c.raw(REG_EXTRACT_ACTUAL) == 0
        )
