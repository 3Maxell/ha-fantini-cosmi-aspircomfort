"""Polling and commands for the AspirComfort unit."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ALARM_REGISTERS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EXTRACT_SPEED_PAIRS,
    MODBUS_SLAVE_DEVICE_FAILURE,
    READ_BLOCKS,
    REG_EXTRACT_SETPOINT,
    REG_POWER,
    REG_SUPPLY_SETPOINT,
    SUPPLY_SPEED_PAIRS,
)
from .modbus import ModbusError, ModbusExceptionResponse, ModbusRtuClient

_LOGGER = logging.getLogger(__name__)

# A block that fails this many polls in a row is dropped, so its entities go
# unavailable instead of showing old values forever.
MAX_BLOCK_FAILURES = 3

type AspirComfortConfigEntry = ConfigEntry[AspirComfortCoordinator]


class AspirComfortCoordinator(DataUpdateCoordinator[dict[int, int]]):
    """Reads the unit's registers and sends commands."""

    config_entry: AspirComfortConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AspirComfortConfigEntry, client: ModbusRtuClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self._block_failures: dict[int, int] = {}
        # Blocks the unit refuses as a whole are read one register at a time.
        self._single_reads: set[int] = set()
        self._command_lock = asyncio.Lock()

    # ---- reading ---------------------------------------------------------

    async def _async_update_data(self) -> dict[int, int]:
        data = dict(self.data or {})
        good = 0
        last_err: Exception | None = None
        for start, count in READ_BLOCKS:
            try:
                values = await self._read_block(start, count)
            except ModbusError as err:
                last_err = err
                failures = self._block_failures.get(start, 0) + 1
                self._block_failures[start] = failures
                if failures >= MAX_BLOCK_FAILURES:
                    for address in range(start, start + count):
                        data.pop(address, None)
                continue
            self._block_failures[start] = 0
            good += 1
            for offset, value in enumerate(values):
                address = start + offset
                if value is None:
                    data.pop(address, None)
                else:
                    data[address] = value
        if not good:
            raise UpdateFailed(f"No answer from the unit: {last_err}")
        return data

    async def _read_block(self, start: int, count: int) -> list[int | None]:
        if start not in self._single_reads:
            try:
                return list(await self.client.read_holding_registers(start, count))
            except ModbusExceptionResponse:
                if count == 1:
                    return [None]
                _LOGGER.debug("Block %s+%s refused, reading registers one by one", start, count)
                self._single_reads.add(start)
        values: list[int | None] = []
        for address in range(start, start + count):
            try:
                values.append((await self.client.read_holding_registers(address, 1))[0])
            except ModbusExceptionResponse:
                values.append(None)
        return values

    # ---- values ----------------------------------------------------------

    def raw(self, address: int) -> int | None:
        if self.data is None:
            return None
        return self.data.get(address)

    def value(
        self, address: int, scale: float = 1.0, signed: bool = False
    ) -> float | int | None:
        raw = self.raw(address)
        if raw is None:
            return None
        if signed and raw >= 0x8000:
            raw -= 0x10000
        if scale == 1:
            return raw
        return round(raw * scale, 2)

    @property
    def is_on(self) -> bool | None:
        raw = self.raw(REG_POWER)
        return None if raw is None else raw == 1

    @property
    def active_alarms(self) -> list[int] | None:
        """Alarm numbers (AL01 = 1) whose bit is set."""
        alarms: list[int] = []
        for index, address in enumerate(ALARM_REGISTERS):
            word = self.raw(address)
            if word is None:
                return None
            alarms.extend(16 * index + bit + 1 for bit in range(16) if word & (1 << bit))
        return alarms

    # ---- commands --------------------------------------------------------

    async def _write(self, address: int, value: int) -> None:
        try:
            await self.client.write_register(address, value)
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"address": str(address), "error": str(err)},
            ) from err

    async def _write_speed_pair(self, low: int, high: int, value: int, going_up: bool) -> None:
        """Write a (min, max) setpoint pair in the order the unit accepts.

        Going up the max goes first, going down the min. If the guess was wrong
        (the polled value was stale) the unit refuses the first write with
        exception 4: then write the other one first and try again.
        """
        first, second = (high, low) if going_up else (low, high)
        try:
            await self.client.write_register(first, value)
        except ModbusExceptionResponse as err:
            if err.code != MODBUS_SLAVE_DEVICE_FAILURE:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"address": str(first), "error": str(err)},
                ) from err
            _LOGGER.debug("Register %s refused %s, writing %s first", first, value, second)
            first, second = second, first
            await self._write(first, value)
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"address": str(first), "error": str(err)},
            ) from err
        await self._write(second, value)

    async def async_write_register(self, address: int, value: int) -> None:
        """Write one register and refresh."""
        async with self._command_lock:
            await self._write(address, value)
        await self.async_request_refresh()

    async def async_set_power(self, on: bool) -> None:
        await self.async_write_register(REG_POWER, 1 if on else 0)

    async def async_set_speeds(self, supply: float | None, extract: float | None) -> None:
        """Set supply/extract fan speeds in %. None keeps the current value."""
        if supply is None:
            supply = self.value(REG_SUPPLY_SETPOINT, 0.01)
        if extract is None:
            extract = self.value(REG_EXTRACT_SETPOINT, 0.01)
        if supply is None or extract is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="speeds_unknown"
            )
        supply_raw = int(round(supply * 100))
        extract_raw = int(round(extract * 100))
        async with self._command_lock:
            if (supply_raw or extract_raw) and self.raw(REG_POWER) != 1:
                await self._write(REG_POWER, 1)
            for pairs, value, current in (
                (SUPPLY_SPEED_PAIRS, supply_raw, self.raw(REG_SUPPLY_SETPOINT)),
                (EXTRACT_SPEED_PAIRS, extract_raw, self.raw(REG_EXTRACT_SETPOINT)),
            ):
                going_up = current is None or value >= current
                for low, high in pairs:
                    await self._write_speed_pair(low, high, value, going_up)
        await self.async_request_refresh()
