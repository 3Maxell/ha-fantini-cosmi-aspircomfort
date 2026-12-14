"""Small, defensive Modbus RTU master for the AspirComfort ventilation unit.

The unit sometimes answers late (more than 120 ms, now and then after the
master has already given up and sent the next request). A late answer taken
for the reply to the *next* request silently corrupts data, so this client:

* empties the receive buffer before every request,
* checks slave id, function code, byte count, CRC and, for writes, the echo,
* after a timeout or a bad frame waits for the line to go quiet and empties
  the buffer again before sending anything else,
* keeps a minimum gap between two requests,
* serialises every request with a lock (one request on the wire at a time).

This module does not import Home Assistant: it is unit-tested on its own.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import struct
import time
from typing import Any, Protocol

_LOGGER = logging.getLogger(__name__)

FC_READ_HOLDING = 0x03
FC_WRITE_MULTIPLE = 0x10


class ModbusError(Exception):
    """Base class for communication errors."""


class ModbusTimeout(ModbusError):
    """The unit did not answer in time."""


class ModbusFrameError(ModbusError):
    """The answer was not a valid reply to the request."""


class ModbusExceptionResponse(ModbusError):
    """The unit answered with a Modbus exception (e.g. illegal address)."""

    def __init__(self, function: int, code: int) -> None:
        super().__init__(f"Modbus exception {code} for function {function}")
        self.function = function
        self.code = code


def crc16(data: bytes) -> bytes:
    """Return the Modbus RTU CRC of data, little endian."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


class Transport(Protocol):
    """Byte stream used by the client (a serial port in practice)."""

    def open(self) -> None: ...

    def close(self) -> None: ...

    def write(self, data: bytes) -> None: ...

    def read(self, size: int, timeout: float) -> bytes:
        """Return up to size bytes, waiting at most timeout seconds."""

    def discard_input(self) -> None: ...


class SerialTransport:
    """pyserial transport. Also accepts pyserial URLs such as socket://host:port."""

    def __init__(
        self,
        port: str,
        baudrate: int = 9600,
        parity: str = "E",
        stopbits: int = 1,
        bytesize: int = 8,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.parity = parity
        self.stopbits = stopbits
        self.bytesize = bytesize
        self._ser: Any = None

    def open(self) -> None:
        import serial  # pylint: disable=import-outside-toplevel

        try:
            ser = serial.serial_for_url(self.port, do_not_open=True)
            ser.baudrate = self.baudrate
            ser.bytesize = self.bytesize
            ser.parity = self.parity
            ser.stopbits = self.stopbits
            ser.timeout = 0.1
            if hasattr(ser, "exclusive"):
                ser.exclusive = True
            ser.open()
        except (serial.SerialException, OSError, ValueError) as err:
            raise ModbusError(f"Cannot open {self.port}: {err}") from err
        self._ser = ser

    def close(self) -> None:
        if self._ser is not None:
            self._ser.close()
            self._ser = None

    def write(self, data: bytes) -> None:
        self._ser.write(data)
        self._ser.flush()

    def read(self, size: int, timeout: float) -> bytes:
        self._ser.timeout = max(timeout, 0.001)
        return self._ser.read(size)

    def discard_input(self) -> None:
        self._ser.reset_input_buffer()


class ModbusRtuClient:
    """Modbus RTU master talking to one slave."""

    def __init__(
        self,
        transport: Transport,
        slave: int = 1,
        *,
        response_timeout: float = 1.0,
        retries: int = 2,
        inter_frame_delay: float = 0.06,
        quiet_time: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._transport = transport
        self.slave = slave
        self._response_timeout = response_timeout
        self._retries = retries
        self._inter_frame_delay = inter_frame_delay
        self._quiet_time = quiet_time
        self._sleep = sleep
        self._clock = clock
        self._lock = asyncio.Lock()
        self._deadline = 0.0
        self._dirty = False
        self._last_io = 0.0
        self._is_open = False
        # Counters, shown in the diagnostics.
        self.stats = {"requests": 0, "timeouts": 0, "bad_frames": 0, "exceptions": 0}

    # ---- async API -------------------------------------------------------

    async def async_open(self) -> None:
        async with self._lock:
            await asyncio.get_running_loop().run_in_executor(None, self.open)

    async def async_close(self) -> None:
        async with self._lock:
            await asyncio.get_running_loop().run_in_executor(None, self.close)

    async def read_holding_registers(self, address: int, count: int = 1) -> list[int]:
        async with self._lock:
            return await asyncio.get_running_loop().run_in_executor(
                None, self.read_holding_registers_sync, address, count
            )

    async def write_register(self, address: int, value: int) -> None:
        async with self._lock:
            await asyncio.get_running_loop().run_in_executor(
                None, self.write_register_sync, address, value
            )

    # ---- blocking API ----------------------------------------------------

    def open(self) -> None:
        self._transport.open()
        self._is_open = True
        self._dirty = True  # start from a quiet, empty line

    def close(self) -> None:
        self._transport.close()
        self._is_open = False

    def read_holding_registers_sync(self, address: int, count: int = 1) -> list[int]:
        if not 1 <= count <= 125:
            raise ValueError("count must be 1-125")
        pdu = struct.pack(">BHH", FC_READ_HOLDING, address, count)
        body = self._request(pdu, lambda: self._read_fc03(count))
        return list(struct.unpack(f">{count}H", body[1:]))

    def write_register_sync(self, address: int, value: int) -> None:
        """Write one register with function 16, as the original master does."""
        value &= 0xFFFF
        pdu = struct.pack(">BHHBH", FC_WRITE_MULTIPLE, address, 1, 2, value)
        echo = self._request(pdu, lambda: self._read_exact(4))
        if echo != struct.pack(">HH", address, 1):
            self.stats["bad_frames"] += 1
            self._dirty = True
            raise ModbusFrameError("write echo does not match the request")

    # ---- internals -------------------------------------------------------

    def _request(self, pdu: bytes, read_body: Callable[[], bytes]) -> bytes:
        if not self._is_open:
            raise ModbusError("port not open")
        last_err: ModbusError | None = None
        for attempt in range(self._retries + 1):
            try:
                return self._once(pdu, read_body)
            except ModbusExceptionResponse:
                self.stats["exceptions"] += 1
                raise
            except ModbusTimeout as err:
                self.stats["timeouts"] += 1
                last_err = err
            except ModbusFrameError as err:
                self.stats["bad_frames"] += 1
                last_err = err
            self._dirty = True
            _LOGGER.debug("Attempt %s failed: %s", attempt + 1, last_err)
        assert last_err is not None
        raise last_err

    def _once(self, pdu: bytes, read_body: Callable[[], bytes]) -> bytes:
        """Send one request and return the raw bytes after the function code."""
        if self._dirty:
            # A late answer may still be on its way: let it arrive, then drop it.
            self._sleep(self._quiet_time)
            self._transport.discard_input()
            self._dirty = False
        gap = self._inter_frame_delay - (self._clock() - self._last_io)
        if gap > 0:
            self._sleep(gap)
        self._transport.discard_input()

        frame = bytes([self.slave]) + pdu
        frame += crc16(frame)
        self.stats["requests"] += 1
        self._transport.write(frame)
        self._deadline = self._clock() + self._response_timeout
        try:
            head = self._read_exact(2)
            if head[0] != self.slave:
                raise ModbusFrameError(f"answer from slave {head[0]}")
            function = head[1]
            if function == pdu[0] | 0x80:
                rest = self._read_exact(3)
                self._check_crc(head + rest)
                raise ModbusExceptionResponse(pdu[0], rest[0])
            if function != pdu[0]:
                raise ModbusFrameError(f"unexpected function {function}")
            body = read_body()
            crc = self._read_exact(2)
            self._check_crc(head + body + crc)
            return body
        finally:
            self._last_io = self._clock()

    def _read_fc03(self, count: int) -> bytes:
        size = self._read_exact(1)
        if size[0] != 2 * count:
            raise ModbusFrameError(f"byte count {size[0]}, expected {2 * count}")
        return size + self._read_exact(size[0])

    def _read_exact(self, size: int) -> bytes:
        buf = b""
        while len(buf) < size:
            remaining = self._deadline - self._clock()
            if remaining <= 0:
                raise ModbusTimeout(f"timeout ({len(buf)}/{size} bytes)")
            chunk = self._transport.read(size - len(buf), remaining)
            if chunk:
                buf += chunk
        return buf

    @staticmethod
    def _check_crc(frame: bytes) -> None:
        if crc16(frame[:-2]) != frame[-2:]:
            raise ModbusFrameError("bad CRC")
