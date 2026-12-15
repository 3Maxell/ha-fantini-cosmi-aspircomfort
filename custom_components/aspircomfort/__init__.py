"""Fantini Cosmi AspirComfort ventilation units over Modbus RTU."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.const import CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_SLAVE,
    CONF_STOPBITS,
    DEFAULT_BAUDRATE,
    DEFAULT_PARITY,
    DEFAULT_SLAVE,
    DEFAULT_STOPBITS,
    DOMAIN,
)
from .coordinator import AspirComfortConfigEntry, AspirComfortCoordinator
from .modbus import ModbusError, ModbusRtuClient, SerialTransport

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.FAN,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_CONFIG_ENTRY = "config_entry_id"
ATTR_ADDRESS = "address"
ATTR_COUNT = "count"
ATTR_VALUE = "value"
ATTR_SUPPLY = "supply"
ATTR_EXTRACT = "extract"

READ_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY): cv.string,
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(0, 0xFFFF)),
        vol.Optional(ATTR_COUNT, default=1): vol.All(vol.Coerce(int), vol.Range(1, 125)),
    }
)
WRITE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY): cv.string,
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(0, 0xFFFF)),
        vol.Required(ATTR_VALUE): vol.All(vol.Coerce(int), vol.Range(-0x8000, 0xFFFF)),
    }
)

SPEEDS_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional(ATTR_CONFIG_ENTRY): cv.string,
            vol.Optional(ATTR_SUPPLY): vol.All(vol.Coerce(float), vol.Range(0, 100)),
            vol.Optional(ATTR_EXTRACT): vol.All(vol.Coerce(float), vol.Range(0, 100)),
        }
    ),
    cv.has_at_least_one_key(ATTR_SUPPLY, ATTR_EXTRACT),
)


def build_client(data: dict) -> ModbusRtuClient:
    transport = SerialTransport(
        data[CONF_PORT],
        baudrate=data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE),
        parity=data.get(CONF_PARITY, DEFAULT_PARITY),
        stopbits=data.get(CONF_STOPBITS, DEFAULT_STOPBITS),
    )
    return ModbusRtuClient(transport, data.get(CONF_SLAVE, DEFAULT_SLAVE))


def _coordinator_for(hass: HomeAssistant, call: ServiceCall) -> AspirComfortCoordinator:
    entries = [
        entry
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if ATTR_CONFIG_ENTRY not in call.data or entry.entry_id == call.data[ATTR_CONFIG_ENTRY]
    ]
    if len(entries) != 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_found"
        )
    return entries[0].runtime_data


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services: fan speeds and raw registers."""

    async def read_registers(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator_for(hass, call)
        address = call.data[ATTR_ADDRESS]
        try:
            values = await coordinator.client.read_holding_registers(
                address, call.data[ATTR_COUNT]
            )
        except ModbusError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="read_failed",
                translation_placeholders={"address": str(address), "error": str(err)},
            ) from err
        return {
            "registers": [
                {"address": address + i, "hex": f"0x{address + i:04X}", "value": value}
                for i, value in enumerate(values)
            ]
        }

    async def write_register(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call)
        await coordinator.async_write_register(call.data[ATTR_ADDRESS], call.data[ATTR_VALUE])

    async def set_speeds(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call)
        await coordinator.async_set_speeds(call.data.get(ATTR_SUPPLY), call.data.get(ATTR_EXTRACT))

    hass.services.async_register(
        DOMAIN, "read_registers", read_registers, READ_SCHEMA, SupportsResponse.ONLY
    )
    hass.services.async_register(DOMAIN, "write_register", write_register, WRITE_SCHEMA)
    hass.services.async_register(DOMAIN, "set_speeds", set_speeds, SPEEDS_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AspirComfortConfigEntry) -> bool:
    client = build_client(dict(entry.data))
    try:
        await client.async_open()
    except ModbusError as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = AspirComfortCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.async_close()
        raise
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AspirComfortConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_close()
    return unloaded
