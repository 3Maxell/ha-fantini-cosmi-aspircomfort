"""Constants and register map for the Fantini Cosmi AspirComfort integration.

The register map was reverse engineered on an AspirComfort PRO 550dH (AP20062)
by listening to the original master (Setecna UGW8 gateway) and by tests on
the unit. See docs/registers.md for the evidence behind each register.
"""

from __future__ import annotations

DOMAIN = "aspircomfort"
MANUFACTURER = "Fantini Cosmi"
MODEL = "AspirComfort"

CONF_SLAVE = "slave"
CONF_BAUDRATE = "baudrate"
CONF_PARITY = "parity"
CONF_STOPBITS = "stopbits"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SLAVE = 1
DEFAULT_BAUDRATE = 9600
DEFAULT_PARITY = "E"
DEFAULT_STOPBITS = 1
DEFAULT_SCAN_INTERVAL = 15

# Fan speed presets (supply %, extract %). Options can change them.
PRESETS: dict[str, tuple[int, int]] = {
    "low": (33, 45),
    "medium": (48, 75),
    "high": (100, 100),
}

# ---- Registers (holding registers, decimal addresses) -------------------

REG_T_RETURN = 499  # 0x01F3 return air (room), int16 x0.1 °C
REG_T_OUTDOOR = 500  # 0x01F4 outdoor air, int16 x0.1 °C
REG_T_WATER = 501  # 0x01F5 water coil, int16 x0.1 °C
REG_T_EXHAUST = 502  # 0x01F6 exhaust air, int16 x0.1 °C

REG_SUPPLY_ACTUAL = 639  # 0x027F supply fan running speed, x0.01 %
REG_EXTRACT_ACTUAL = 640  # 0x0280 extract fan running speed, x0.01 %

REG_ALARMS_1 = 768  # 0x0300 bit n = AL(n+1)
REG_ALARMS_2 = 769  # 0x0301 bit n = AL(n+17)
REG_ALARMS_3 = 770  # 0x0302 bit n = AL(n+33)
ALARM_REGISTERS = (REG_ALARMS_1, REG_ALARMS_2, REG_ALARMS_3)

REG_POWER = 1105  # 0x0451 1 = on, 0 = off

REG_SUMMER_SETPOINT = 1587  # 0x0633 STC, int16 x0.1 °C
REG_WINTER_SETPOINT = 1588  # 0x0634 STH, int16 x0.1 °C
REG_SETPOINT_MAX = 1593  # 0x0639
REG_SETPOINT_MIN = 1594  # 0x063A

REG_SUPPLY_SETPOINT = 1644  # 0x066C, x0.01 %
REG_EXTRACT_SETPOINT = 1854  # 0x073E, x0.01 %

REG_MODE = 1809  # 0x0711 6 = ventilation, 5 = ventilation + dehumidification
REG_INTEGRATION = 1810  # 0x0712 8 = normal, 7 = hydronic integration

MODE_VENTILATION = 6
MODE_DEHUMIDIFICATION = 5
INTEGRATION_OFF = 8
INTEGRATION_ON = 7

# Speed setpoints come in (min, max) pairs and the unit refuses, with Modbus
# exception 4, a write that would leave min > max (found on 15/12/2026 by
# writing each register alone). The original master writes max first, then
# min: fine going up, but going down every max is refused and only a second
# pass gets it in. Writing min first going down, max first going up, one pass
# is enough. The first register of each pair is the one read back.
SUPPLY_SPEED_PAIRS: tuple[tuple[int, int], ...] = ((1644, 1645), (1852, 1646), (1853, 1647))
EXTRACT_SPEED_PAIRS: tuple[tuple[int, int], ...] = ((1854, 1855),)
MODBUS_SLAVE_DEVICE_FAILURE = 4

# Blocks read at every poll: (first register, count).
READ_BLOCKS: tuple[tuple[int, int], ...] = (
    (REG_T_RETURN, 4),
    (REG_SUPPLY_ACTUAL, 2),
    (REG_ALARMS_1, 3),
    (REG_POWER, 1),
    (REG_SUMMER_SETPOINT, 8),
    (REG_SUPPLY_SETPOINT, 1),
    (REG_MODE, 2),
    (REG_EXTRACT_SETPOINT, 1),
)

# Alarm codes from the unit manual. Bits that are set but not listed here are
# reported as "ALxx".
ALARM_NAMES: dict[int, str] = {
    1: "High humidity warning",
    2: "High humidity",
    3: "High water temperature (summer)",
    4: "Low water temperature (winter)",
    12: "Compressor high pressure",
    16: "Antifreeze",
    18: "Generic alarm",
    19: "Generic warning",
    22: "Dirty filters",
    25: "I/O configuration",
    26: "Clock (RTC)",
    28: "Return air probe",
    29: "Outdoor air probe",
    30: "Water probe",
    31: "Exhaust air probe",
    34: "Humidity probe",
    36: "Remote potentiometer",
}
