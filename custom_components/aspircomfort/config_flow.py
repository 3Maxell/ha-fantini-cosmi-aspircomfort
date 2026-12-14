"""Config and options flow for the AspirComfort integration."""

from __future__ import annotations

import os
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_SCAN_INTERVAL,
    CONF_SLAVE,
    CONF_STOPBITS,
    DEFAULT_BAUDRATE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DEFAULT_STOPBITS,
    DOMAIN,
    PRESETS,
    REG_T_RETURN,
)
from .modbus import ModbusError

BY_ID = "/dev/serial/by-id"
PARITY_OPTIONS = {"even": "E", "none": "N", "odd": "O"}


def _list_ports() -> list[str]:
    """Serial ports, stable /dev/serial/by-id names first."""
    ports: list[str] = []
    if os.path.isdir(BY_ID):
        ports.extend(sorted(os.path.join(BY_ID, name) for name in os.listdir(BY_ID)))
    try:
        from serial.tools import list_ports  # pylint: disable=import-outside-toplevel

        ports.extend(sorted(p.device for p in list_ports.comports() if p.device not in ports))
    except ImportError:
        pass
    return ports


async def _validate(hass: HomeAssistant, data: dict[str, Any]) -> None:
    """Open the port and read one register."""
    from . import build_client  # pylint: disable=import-outside-toplevel

    client = build_client(data)
    await client.async_open()
    try:
        await client.read_holding_registers(REG_T_RETURN, 1)
    finally:
        await client.async_close()


class AspirComfortConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a unit on a serial port."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_SLAVE] = int(user_input[CONF_SLAVE])
            user_input[CONF_BAUDRATE] = int(user_input[CONF_BAUDRATE])
            user_input[CONF_STOPBITS] = int(user_input[CONF_STOPBITS])
            user_input[CONF_PARITY] = PARITY_OPTIONS[user_input[CONF_PARITY]]
            await self.async_set_unique_id(f"{user_input[CONF_PORT]}_{user_input[CONF_SLAVE]}")
            self._abort_if_unique_id_configured()
            try:
                await _validate(self.hass, user_input)
            except ModbusError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="AspirComfort", data=user_input)

        ports = await self.hass.async_add_executor_job(_list_ports)
        schema = vol.Schema(
            {
                vol.Required(CONF_PORT): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=ports, custom_value=True)
                ),
                vol.Required(CONF_SLAVE, default=DEFAULT_SLAVE): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=247, mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_BAUDRATE, default=str(DEFAULT_BAUDRATE)): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=["9600", "19200", "38400"])
                ),
                vol.Required(CONF_PARITY, default="even"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=list(PARITY_OPTIONS), translation_key="parity")
                ),
                vol.Required(CONF_STOPBITS, default=str(DEFAULT_STOPBITS)): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=["1", "2"])
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AspirComfortOptionsFlow:
        return AspirComfortOptionsFlow()


class AspirComfortOptionsFlow(OptionsFlowWithReload):
    """Polling interval and speed presets."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={k: int(v) for k, v in user_input.items()})

        options = self.config_entry.options
        percent = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=10, max=100, step=1, unit_of_measurement="%", mode=selector.NumberSelectorMode.BOX
            )
        )
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_SCAN_INTERVAL, default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=5, max=300, step=1, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                )
            )
        }
        for name, (supply, extract) in PRESETS.items():
            fields[vol.Required(f"{name}_supply", default=options.get(f"{name}_supply", supply))] = percent
            fields[vol.Required(f"{name}_extract", default=options.get(f"{name}_extract", extract))] = percent
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
