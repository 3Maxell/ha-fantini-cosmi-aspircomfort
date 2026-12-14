"""Fixtures: a simulated AspirComfort unit."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from custom_components.aspircomfort.modbus import ModbusExceptionResponse

# Snapshot of a real unit (values as read on the bus), see docs/registers.md.
REAL_REGISTERS = {
    499: 224, 500: 103, 501: 301, 502: 174,
    639: 4800, 640: 7500,
    768: 0x0008, 769: 0x0060, 770: 0,
    1105: 1,
    1587: 240, 1588: 210, 1589: 10, 1590: 0xFFF6, 1591: 20, 1592: 0xFFEC, 1593: 260, 1594: 190,
    1644: 4800, 1645: 4800, 1646: 4800, 1647: 4800,
    1809: 6, 1810: 8,
    1852: 4800, 1853: 4800, 1854: 7500, 1855: 7500,
}


class FakeUnit:
    """Stands in for ModbusRtuClient."""

    def __init__(self) -> None:
        self.registers = dict(REAL_REGISTERS)
        self.writes: list[tuple[int, int]] = []
        self.stats = {"requests": 0}
        self.fail = False

    async def async_open(self) -> None: ...

    async def async_close(self) -> None: ...

    async def read_holding_registers(self, address: int, count: int = 1) -> list[int]:
        from custom_components.aspircomfort.modbus import ModbusTimeout

        if self.fail:
            raise ModbusTimeout("simulated")
        out = []
        for a in range(address, address + count):
            if a not in self.registers:
                raise ModbusExceptionResponse(3, 2)
            out.append(self.registers[a])
        return out

    async def write_register(self, address: int, value: int) -> None:
        self.writes.append((address, value))
        self.registers[address] = value & 0xFFFF
        # The unit follows the setpoints.
        if address == 1644:
            self.registers[639] = value
        if address == 1854:
            self.registers[640] = value


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def unit():
    fake = FakeUnit()
    with patch("custom_components.aspircomfort.build_client", return_value=fake):
        yield fake
