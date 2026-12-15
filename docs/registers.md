# AspirComfort Modbus register map (reverse engineered)

Unit: **Fantini Cosmi AspirComfort PRO 550dH (AP20062)**, heat recovery
ventilation with dehumidification and hydronic integration. The same machine is
sold by Proterimex as **"Aria Fresh S" (electronics K)**.

No official register map was available. Everything below comes from:

1. listening to the original master (a **Setecna UGW8** gateway) on the bus,
2. commanding the unit from the Setecna system and watching what the gateway wrote,
3. a read-only scan of 0x0000–0x0FFF (518 readable registers, the rest answer
   with exception 2 "illegal address"),
4. careful single-register tests with Home Assistant as the only master.

Confidence: ✅ confirmed by a test · 🟡 strong evidence · ❓ hypothesis.
If you can confirm or correct anything, please open an issue.

## Bus

* RS485, Modbus RTU, slave address **1**.
* **9600 baud, 8E1** on the tested unit (the manual CH193VMC says 8N1).
* The original master reads with function 3 and writes **one register at a time
  with function 16**. The integration does the same.
* The unit sometimes answers late (> 120 ms, now and then after the master's
  40 ms timeout). The original gateway then took a late answer for the reply
  to its next request and "corrected" registers that were fine. A master must
  use a long timeout, drop late or orphan answers, and never rewrite a
  register because of a single odd read.

## Temperatures (int16, × 0.1 °C)

| Register | Dec | Meaning | |
|---|---|---|---|
| 0x01F3 | 499 | Return air (room) – probe AIR / trE | ✅ |
| 0x01F4 | 500 | Outdoor air – probe H4 / tOd | ✅ (probe cooled by hand) |
| 0x01F5 | 501 | Water coil – probe H2O / tUA | ✅ (hot water reached the coil) |
| 0x01F6 | 502 | Exhaust air – probe H2 / tEH | 🟡 (by elimination, values fit) |

## Fans (× 0.01 %: 4800 = 48 %)

| Register | Dec | Meaning | |
|---|---|---|---|
| 0x027F | 639 | Supply fan running speed | ✅ |
| 0x0280 | 640 | Extract fan running speed | ✅ |
| 0x066C | 1644 | Supply speed setpoint (read back) | ✅ |
| 0x066D, 0x066E, 0x066F, 0x073C, 0x073D | 1645–1647, 1852, 1853 | Supply setpoint copies, all written by the master | ✅ |
| 0x073E | 1854 | Extract speed setpoint (read back) | ✅ |
| 0x073F | 1855 | Extract setpoint copy | ✅ |

**Speed command**: the original master writes the supply value to 0x066D,
0x066C, 0x066E, 0x073C, 0x066F, 0x073D, then the extract value to 0x073F,
0x073E, one register per request (function 16).

The registers are **(min, max) pairs**, and the unit answers **exception 4**
to a write that would leave min above max (found by writing each register
alone, 15/12/2026):

| min | max |
|---|---|
| 0x066C (1644) | 0x066D (1645) |
| 0x073C (1852) | 0x066E (1646) |
| 0x073D (1853) | 0x066F (1647) |
| 0x073E (1854) | 0x073F (1855) |

The master's order (max first) works going up. Going down every max is
refused, and the new speed applies only after the master repeats the whole
command (it looked like "the unit needs two passes going down"). The
integration writes max first going up and min first going down: one pass,
no refusals. If its last reading was stale and a write is refused anyway, it
writes the other register of the pair first and retries.

Speeds used by the original installation: low 33/45 %, medium 48/75 %,
high = boost 100/100 %. "Boost" is just high speed for N minutes, timed by the
master (the unit has no timer of its own).

Start/stop timing done by the unit: after power on the fans start after
about 47 s (supply) and 52 s (extract). After power off both run at 40 % for
30–35 s, then stop.

## On/off, mode, integration

| Register | Dec | Values | |
|---|---|---|---|
| 0x0451 | 1105 | 1 = on, 0 = off | ✅ |
| 0x0711 | 1809 | 6 = ventilation, 5 = ventilation + dehumidification. **4 stops the fans** (do not use). 7 accepted, no visible effect | ✅ |
| 0x0712 | 1810 | 8 = normal, 7 = **hydronic integration**: water valve held open and room air recirculated over the coil | ✅ |
| 0x0721 | 1825 | 3, constant | ❓ |

Dehumidification in winter, with warm water in the coil (28–33 °C), made the
compressor trip on high pressure (AL12) after a few minutes. Use it with care.

## Alarms (bit fields)

**0x0300 bit n = AL(n+1) · 0x0301 bit n = AL(n+17) · 0x0302 bit n = AL(n+33)** 🟡

* 0x0300 bit 3 = **AL04 low water temperature (winter)** ✅. It follows the coil
  water: set below about 28 °C. In winter the unit raises it every 80–100 min,
  opens its water valve, and clears it when the coil is warm again, so it also
  works as "the unit wants hot water".
* 0x0300 bit 11 = **AL12 compressor high pressure** 🟡 (matched "OEM error 12"
  on the Setecna display; cleared by a restart of the unit).
* 0x0301 = 96 (bits 5 and 6) = **AL22 dirty filters** + AL23 (not in the manual)
  🟡. The gateway reported "OEM 22" while these bits were set. The filter
  counter must be reset on the unit's own panel.

Alarm list from the manual: AL01 high humidity warning, AL02 high humidity,
AL03 high water temperature (summer), AL04 low water temperature (winter),
AL12 compressor high pressure, AL16 antifreeze, AL18 generic alarm,
AL19 generic warning, AL22 dirty filters, AL25 I/O configuration, AL26 clock,
AL28 return probe, AL29 outdoor probe, AL30 water probe, AL31 exhaust probe,
AL34 humidity probe, AL36 remote potentiometer.

## Parameters (0x05D9–0x074F)

| Register | Dec | Value seen | Hypothesis | |
|---|---|---|---|---|
| 0x05D9–0x062D | 1497–1581 | | time bands | ❓ |
| 0x0633 | 1587 | 240 | STC summer setpoint 24.0 °C | 🟡 |
| 0x0634 | 1588 | 210 | STH winter setpoint 21.0 °C (write accepted, read back) | 🟡 |
| 0x0635–0x0638 | 1589–1592 | 10, −10, 20, −20 | differentials ±1.0 / ±2.0 °C | ❓ |
| 0x0639 | 1593 | 260 | setpoint max 26.0 °C | ❓ |
| 0x063A | 1594 | 190 | setpoint min 19.0 °C | ❓ |
| 0x0661–0x0663, 0x068F | | 250, 260, 200, 370 | water thresholds? | ❓ |

Other constants read by the original master (meaning unknown): 0x0630 = 500,
0x0631 = 50, 0x06F2 = 1, 0x06F7 = 50, 0x06F8 = 500, 0x06F9 = 50, 0x06FA = 500.

## Behaviour worth knowing

* **Extract fan pause**: on the tested unit the extract fan stops by itself for
  31–32 minutes every **8 h 34 min**, whatever the temperatures, the setpoints
  or the master do. The supply fan keeps running. The cause is unknown (an
  internal balancing/defrost cycle?). The integration shows it as the
  *Extract fan paused* binary sensor.
* Humidity, compressor state, valve state and fan rpm/power were not found in
  the registers read by the original master. They may be among the 518
  readable registers: the `aspircomfort.read_registers` action and the
  diagnostics download are there to help find them.
