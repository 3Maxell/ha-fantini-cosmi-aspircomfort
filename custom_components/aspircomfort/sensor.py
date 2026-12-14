"""Sensors of the AspirComfort unit."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ALARM_NAMES,
    ALARM_REGISTERS,
    REG_ALARMS_1,
    REG_ALARMS_2,
    REG_ALARMS_3,
    REG_EXTRACT_ACTUAL,
    REG_INTEGRATION,
    REG_MODE,
    REG_SUPPLY_ACTUAL,
    REG_T_EXHAUST,
    REG_T_OUTDOOR,
    REG_T_RETURN,
    REG_T_WATER,
)
from .coordinator import AspirComfortConfigEntry, AspirComfortCoordinator
from .entity import AspirComfortEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RegisterSensorDescription(SensorEntityDescription):
    address: int
    scale: float = 1.0
    signed: bool = False


def _temperature(key: str, address: int) -> RegisterSensorDescription:
    return RegisterSensorDescription(
        key=key,
        address=address,
        scale=0.1,
        signed=True,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    )


def _raw(key: str, address: int) -> RegisterSensorDescription:
    return RegisterSensorDescription(
        key=key,
        address=address,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    )


SENSORS: tuple[RegisterSensorDescription, ...] = (
    _temperature("return_air_temperature", REG_T_RETURN),
    _temperature("outdoor_air_temperature", REG_T_OUTDOOR),
    _temperature("water_temperature", REG_T_WATER),
    _temperature("exhaust_air_temperature", REG_T_EXHAUST),
    RegisterSensorDescription(
        key="supply_fan_speed",
        address=REG_SUPPLY_ACTUAL,
        scale=0.01,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    RegisterSensorDescription(
        key="extract_fan_speed",
        address=REG_EXTRACT_ACTUAL,
        scale=0.01,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    _raw("alarm_word_1", REG_ALARMS_1),
    _raw("alarm_word_2", REG_ALARMS_2),
    _raw("alarm_word_3", REG_ALARMS_3),
    _raw("mode_register", REG_MODE),
    _raw("integration_register", REG_INTEGRATION),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AspirComfortConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        RegisterSensor(coordinator, description) for description in SENSORS
    ]
    entities.append(ActiveAlarmsSensor(coordinator))
    async_add_entities(entities)


class RegisterSensor(AspirComfortEntity, SensorEntity):
    """A sensor reading one register."""

    entity_description: RegisterSensorDescription

    def __init__(
        self, coordinator: AspirComfortCoordinator, description: RegisterSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._registers = (description.address,)

    @property
    def native_value(self) -> float | None:
        d = self.entity_description
        return self.coordinator.value(d.address, d.scale, d.signed)


class ActiveAlarmsSensor(AspirComfortEntity, SensorEntity):
    """Number of alarm bits set, with their codes as attributes."""

    _registers = ALARM_REGISTERS

    def __init__(self, coordinator: AspirComfortCoordinator) -> None:
        super().__init__(coordinator, "active_alarms")

    @property
    def native_value(self) -> int | None:
        alarms = self.coordinator.active_alarms
        return None if alarms is None else len(alarms)

    @property
    def extra_state_attributes(self) -> dict[str, list[str]]:
        alarms = self.coordinator.active_alarms or []
        return {
            "alarms": [
                f"AL{number:02d} {ALARM_NAMES.get(number, '')}".strip() for number in alarms
            ]
        }
