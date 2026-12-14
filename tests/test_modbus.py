"""Tests for the Modbus RTU client (no Home Assistant needed)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import struct

import pytest

_PATH = Path(__file__).parents[1] / "custom_components" / "aspircomfort" / "modbus.py"
_spec = importlib.util.spec_from_file_location("aspircomfort_modbus", _PATH)
modbus = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modbus)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeTransport:
    """Scripted line: each request gets a list of (delay, bytes) answers."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.sent: list[bytes] = []
        self.script: list[list[tuple[float, bytes]]] = []
        self.pending: list[tuple[float, bytes]] = []  # (arrival time, bytes)
        self.buffer = b""

    def open(self) -> None: ...

    def close(self) -> None: ...

    def _arrive(self) -> None:
        keep = []
        for when, data in self.pending:
            if when <= self.clock.now:
                self.buffer += data
            else:
                keep.append((when, data))
        self.pending = keep

    def write(self, data: bytes) -> None:
        self.sent.append(data)
        answers = self.script.pop(0) if self.script else []
        for delay, payload in answers:
            self.pending.append((self.clock.now + delay, payload))

    def read(self, size: int, timeout: float) -> bytes:
        self._arrive()
        if not self.buffer and self.pending:
            first = min(when for when, _ in self.pending)
            if first - self.clock.now <= timeout:
                self.clock.now = first
                self._arrive()
            else:
                self.clock.now += timeout
                return b""
        elif not self.buffer:
            self.clock.now += timeout
            return b""
        out, self.buffer = self.buffer[:size], self.buffer[size:]
        return out

    def discard_input(self) -> None:
        self._arrive()
        self.buffer = b""


def frame(*parts: bytes) -> bytes:
    data = b"".join(parts)
    return data + modbus.crc16(data)


def fc03_reply(values: list[int], slave: int = 1) -> bytes:
    return frame(bytes([slave, 3, 2 * len(values)]), struct.pack(f">{len(values)}H", *values))


@pytest.fixture
def line():
    clock = FakeClock()
    transport = FakeTransport(clock)
    client = modbus.ModbusRtuClient(
        transport, 1, response_timeout=1.0, retries=2, sleep=clock.sleep, clock=clock
    )
    client.open()
    return client, transport, clock


def test_crc_matches_frames_captured_on_a_real_unit():
    # Request of the original master (Setecna UGW8) and a real answer.
    assert modbus.crc16(bytes.fromhex("010301F30004")) == bytes.fromhex("B5C6")
    assert modbus.crc16(bytes.fromhex("010306080800600000")) == bytes.fromhex("C1E2")


def test_parse_real_answer(line):
    client, transport, _ = line
    transport.script = [[(0.03, bytes.fromhex("010306080800600000C1E2"))]]
    assert client.read_holding_registers_sync(0x0300, 3) == [0x0808, 0x0060, 0]
    assert transport.sent[0] == bytes.fromhex("010303000003058F")


def test_read_registers(line):
    client, transport, _ = line
    transport.script = [[(0.05, fc03_reply([224, 103, 301, 174]))]]
    assert client.read_holding_registers_sync(499, 4) == [224, 103, 301, 174]
    assert transport.sent[0][:6] == bytes.fromhex("010301F30004")


def test_late_reply_is_not_taken_for_the_next_one(line):
    client, transport, _ = line
    # First request: answer arrives after the timeout (1.3 s); retry answered fine.
    transport.script = [
        [(1.3, fc03_reply([111]))],
        [(0.05, fc03_reply([222]))],
    ]
    assert client.read_holding_registers_sync(1105, 1) == [222]
    # Next request must get its own answer, not the late 111.
    transport.script = [[(0.05, fc03_reply([333]))]]
    assert client.read_holding_registers_sync(1644, 1) == [333]


def test_wrong_byte_count_is_rejected_and_retried(line):
    client, transport, _ = line
    transport.script = [
        [(0.05, fc03_reply([1, 2]))],  # stale answer to a 2-register read
        [(0.05, fc03_reply([7]))],
    ]
    assert client.read_holding_registers_sync(1810, 1) == [7]
    assert client.stats["bad_frames"] == 1


def test_bad_crc_is_rejected(line):
    client, transport, _ = line
    bad = bytearray(fc03_reply([5]))
    bad[-1] ^= 0xFF
    transport.script = [[(0.05, bytes(bad))]] * 3
    with pytest.raises(modbus.ModbusFrameError):
        client.read_holding_registers_sync(1810, 1)


def test_timeout_after_retries(line):
    client, transport, _ = line
    transport.script = [[], [], []]
    with pytest.raises(modbus.ModbusTimeout):
        client.read_holding_registers_sync(499, 1)
    assert client.stats["timeouts"] == 3


def test_exception_response_is_not_retried(line):
    client, transport, _ = line
    transport.script = [[(0.05, frame(bytes([1, 0x83, 2])))]]
    with pytest.raises(modbus.ModbusExceptionResponse) as err:
        client.read_holding_registers_sync(0x0FFF, 1)
    assert err.value.code == 2
    assert len(transport.sent) == 1


def test_write_register_uses_fc16_and_checks_echo(line):
    client, transport, _ = line
    transport.script = [[(0.05, frame(bytes([1, 0x10]), struct.pack(">HH", 1105, 1)))]]
    client.write_register_sync(1105, 1)
    assert transport.sent[0][:9] == frame(bytes([1, 0x10]), struct.pack(">HHBH", 1105, 1, 2, 1))[:9]


def test_write_echo_mismatch(line):
    client, transport, _ = line
    transport.script = [[(0.05, frame(bytes([1, 0x10]), struct.pack(">HH", 1106, 1)))]]
    with pytest.raises(modbus.ModbusFrameError):
        client.write_register_sync(1105, 1)


def test_answer_from_other_slave_is_rejected(line):
    client, transport, _ = line
    transport.script = [
        [(0.05, fc03_reply([9], slave=2))],
        [(0.05, fc03_reply([4]))],
    ]
    assert client.read_holding_registers_sync(499, 1) == [4]
