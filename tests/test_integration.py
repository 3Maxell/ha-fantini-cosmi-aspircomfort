"""Config flow, entities and commands against a simulated unit."""

from __future__ import annotations

import pytest
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.aspircomfort.const import DOMAIN

DATA = {"port": "/dev/ttyUSB0", "slave": 1, "baudrate": 9600, "parity": "E", "stopbits": 1}


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id="/dev/ttyUSB0_1")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, unit) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"port": "/dev/ttyUSB0", "slave": 1, "baudrate": "9600", "parity": "even", "stopbits": "1"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA


async def test_config_flow_no_answer(hass: HomeAssistant, unit) -> None:
    unit.fail = True
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"port": "/dev/ttyUSB0", "slave": 1, "baudrate": "9600", "parity": "even", "stopbits": "1"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_entities(hass: HomeAssistant, unit) -> None:
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.aspircomfort_return_air_temperature").state == "22.4"
    assert hass.states.get("sensor.aspircomfort_outdoor_air_temperature").state == "10.3"
    assert hass.states.get("sensor.aspircomfort_water_coil_temperature").state == "30.1"
    assert hass.states.get("sensor.aspircomfort_supply_fan_running_speed").state == "48.0"
    alarms = hass.states.get("sensor.aspircomfort_active_alarms")
    assert alarms.state == "3"
    assert alarms.attributes["alarms"] == [
        "AL04 Low water temperature (winter)", "AL22 Dirty filters", "AL23"
    ]
    assert hass.states.get("binary_sensor.aspircomfort_water_request_al04").state == "on"
    assert hass.states.get("binary_sensor.aspircomfort_alarm").state == "on"  # AL22
    assert hass.states.get("binary_sensor.aspircomfort_extract_fan_paused").state == "off"
    fan = hass.states.get("fan.aspircomfort")
    assert fan.state == "on"
    assert fan.attributes["preset_mode"] == "medium"
    assert hass.states.get("number.aspircomfort_winter_setpoint").state == "21.0"
    assert hass.states.get("switch.aspircomfort_hydronic_integration").state == "off"


async def test_al04_alone_is_not_an_alarm(hass: HomeAssistant, unit) -> None:
    unit.registers[769] = 0
    await _setup(hass)
    assert hass.states.get("binary_sensor.aspircomfort_alarm").state == "off"


async def test_extract_paused(hass: HomeAssistant, unit) -> None:
    unit.registers[640] = 0
    await _setup(hass)
    assert hass.states.get("binary_sensor.aspircomfort_extract_fan_paused").state == "on"


async def test_preset_down_writes_min_first(hass: HomeAssistant, unit) -> None:
    """Going down (48/75 -> 33/45) each min goes before its max, in one pass."""
    await _setup(hass)
    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.aspircomfort", "preset_mode": "low"}, blocking=True
    )
    assert unit.writes == [
        (1644, 3300), (1645, 3300), (1852, 3300), (1646, 3300), (1853, 3300), (1647, 3300),
        (1854, 4500), (1855, 4500),
    ]
    assert unit.refused == []
    await hass.async_block_till_done()
    assert hass.states.get("fan.aspircomfort").attributes["preset_mode"] == "low"


async def test_preset_up_writes_max_first(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.aspircomfort", "preset_mode": "high"}, blocking=True
    )
    assert unit.writes == [
        (1645, 10000), (1644, 10000), (1646, 10000), (1852, 10000), (1647, 10000), (1853, 10000),
        (1855, 10000), (1854, 10000),
    ]
    assert unit.refused == []


async def test_stale_reading_recovers_from_refusal(hass: HomeAssistant, unit) -> None:
    """The extract pair went up behind our back: the guess is wrong, still one try each."""
    await _setup(hass)
    unit.registers[1854] = unit.registers[1855] = 10000  # coordinator still thinks 75 %
    await hass.services.async_call(
        "aspircomfort", "set_speeds", {"extract": 80}, blocking=True
    )
    assert unit.refused == [(1855, 8000)]
    assert unit.writes[-3:] == [(1855, 8000), (1854, 8000), (1855, 8000)]
    assert unit.registers[1854] == unit.registers[1855] == 8000


async def test_set_speeds_service(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    await hass.services.async_call(
        "aspircomfort", "set_speeds", {"supply": 40, "extract": 60}, blocking=True
    )
    assert all(unit.registers[a] == 4000 for a in (1644, 1645, 1646, 1647, 1852, 1853))
    assert unit.registers[1854] == unit.registers[1855] == 6000
    assert unit.refused == []


async def test_set_speeds_needs_a_speed(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call("aspircomfort", "set_speeds", {}, blocking=True)


async def test_turn_off_and_on(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    await hass.services.async_call("fan", "turn_off", {"entity_id": "fan.aspircomfort"}, blocking=True)
    assert unit.writes == [(1105, 0)]
    await hass.services.async_call("fan", "turn_on", {"entity_id": "fan.aspircomfort"}, blocking=True)
    assert unit.writes == [(1105, 0), (1105, 1)]


async def test_speed_number_keeps_other_fan(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.aspircomfort_supply_speed", "value": 40}, blocking=True,
    )
    assert (1644, 4000) in unit.writes and (1854, 7500) in unit.writes


async def test_integration_switch(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.aspircomfort_hydronic_integration"}, blocking=True
    )
    assert unit.writes == [(1810, 7)]


async def test_switch_refuses_unknown_value(hass: HomeAssistant, unit) -> None:
    import pytest
    from homeassistant.exceptions import HomeAssistantError

    unit.registers[1810] = 3
    await _setup(hass)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.aspircomfort_hydronic_integration"}, blocking=True
        )
    assert unit.writes == []


async def test_read_registers_service(hass: HomeAssistant, unit) -> None:
    await _setup(hass)
    response = await hass.services.async_call(
        DOMAIN, "read_registers", {"address": 499, "count": 2}, blocking=True, return_response=True
    )
    assert response == {
        "registers": [
            {"address": 499, "hex": "0x01F3", "value": 224},
            {"address": 500, "hex": "0x01F4", "value": 103},
        ]
    }


async def test_unload(hass: HomeAssistant, unit) -> None:
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_refused_block_is_read_one_by_one(hass: HomeAssistant, unit) -> None:
    del unit.registers[1590]  # a hole in the setpoint block
    await _setup(hass)
    assert hass.states.get("number.aspircomfort_winter_setpoint").state == "21.0"
    assert hass.states.get("number.aspircomfort_summer_setpoint").state == "24.0"


async def test_unit_stops_answering(hass: HomeAssistant, unit, freezer) -> None:
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    await _setup(hass)
    unit.fail = True
    freezer.tick(timedelta(seconds=20))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.aspircomfort_return_air_temperature").state == "unavailable"
    unit.fail = False
    freezer.tick(timedelta(seconds=20))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.aspircomfort_return_air_temperature").state == "22.4"


async def test_raw_registers_are_integers(hass: HomeAssistant, unit) -> None:
    entry = await _setup(hass)
    assert entry.runtime_data.value(1809) == 6
    assert isinstance(entry.runtime_data.value(1809), int)
