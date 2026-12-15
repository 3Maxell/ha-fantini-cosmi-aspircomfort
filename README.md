# Fantini Cosmi AspirComfort for Home Assistant

*[Leggi in italiano](README.it.md)*

Local control of **Fantini Cosmi AspirComfort** heat recovery ventilation
units (VMC) from Home Assistant, over **Modbus RTU (RS485)**. No cloud, no
gateway: a USB–RS485 adapter on the unit's Modbus terminals is enough.

Tested on an **AspirComfort PRO 550dH (AP20062)**, also sold by Proterimex as
**Aria Fresh S**. On that installation it replaced the **Setecna** UGW8
gateway as the Modbus master. Other AspirComfort models with the same
electronics will probably work: please report your results.

> **Unofficial project.** Not affiliated with, endorsed or supported by
> Fantini Cosmi, Proterimex or Setecna. The register map was reverse
> engineered (see [docs/registers.md](docs/registers.md)). Use at your own risk.
>
> **Fantini Cosmi**: if you would like to help (an official register map
> would make this integration safer for everyone), please open an issue.

## Features

| Entity | What it does |
|---|---|
| Fan | On/off, presets *low / medium / high* (speeds configurable) |
| Supply speed, Extract speed | Set each fan separately (10–100 %) |
| Temperatures | Return air, outdoor air, exhaust air, water coil |
| Running speeds | Actual speed of supply and extract fans |
| Hydronic integration | Holds the water valve open and recirculates room air over the coil |
| Dehumidification | Disabled by default; see the warning below |
| Winter / summer setpoint | STH / STC room setpoints |
| Alarm, Active alarms | Alarm bits decoded as AL codes |
| Water request (AL04) | The unit wants hot water in the coil |
| Extract fan paused | The unit stopped the extract fan by itself (periodic internal cycle) |

`aspircomfort.set_speeds` sets supply and extract (in %) in one command, for
automations that pick their own speeds instead of the presets.

Actions for exploring the unit: `aspircomfort.read_registers` (returns the
values) and `aspircomfort.write_register`. *Download diagnostics* on the device
page dumps every register the integration reads.

## Hardware

* Any USB–RS485 adapter (tested with a CH340-based one).
* Connect A/B to the unit's Modbus terminals; 9600 baud, **8E1** on the tested
  unit (the manual says 8N1: the setup form lets you choose).
* **Home Assistant must be the only master on the bus.** Disconnect any other
  controller (Setecna gateway, wall panel with Modbus master role…): two
  masters on one RS485 line corrupt each other's traffic.

## Installation

### HACS (custom repository)

1. HACS → ⋮ → *Custom repositories* → add this repository's URL, type *Integration*.
2. Install **Fantini Cosmi AspirComfort** and restart Home Assistant.
3. *Settings → Devices & services → Add integration → Fantini Cosmi AspirComfort*.

### Manual

Copy `custom_components/aspircomfort` into your `config/custom_components`
folder and restart Home Assistant.

## Configuration

Choose the serial port (prefer the `/dev/serial/by-id/...` name), slave
address (default 1), baud rate, parity and stop bits. In *Configure* you can
change the polling interval (default 15 s) and the speeds of the three presets.

If you used the `modbus:` YAML integration on the same port, remove it first:
only one program can use the port.

## How it talks to the unit

The unit sometimes answers late. A late answer mistaken for the reply to the
next request silently corrupts values, so the integration has its own small
Modbus client: it empties the buffer before each request, checks address,
function, length and CRC, waits for the line to go quiet after any error,
retries. Speeds go to all 8 setpoint registers (function 16, as the original
master does), but in the order the unit accepts: they are (min, max) pairs and
the unit refuses a write that would leave min above max.

## Known limits

* Humidity, compressor and valve state, filter hours: registers not found yet.
* Dehumidification in winter with warm water in the coil tripped the
  compressor on high pressure (AL12) during tests.
* Alarm names come from the manual; AL23 is not documented.

## Contributing

Register findings, tests on other models and translations are welcome.
Please attach the diagnostics download and say which model you have.

## License

MIT
