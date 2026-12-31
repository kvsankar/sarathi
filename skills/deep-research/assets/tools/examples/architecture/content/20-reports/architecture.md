---
title: "Architecture: A weather station network"
description: The example architecture that the tests of tools/architecture_map.py draw.
order: 1
updated: 2026-12-06
---

## A stack on the station

| Layer | Parts | Basis |
|---|---|---|
| Applications | alerts, display | the station's own programs |
| Firmware | sampling, radio link | the microcontroller code |
| Sensors | thermometer, rain gauge | the instruments |

### Applications

Alerts and the display.

### Firmware

Sampling and the radio link.

### Sensors

The thermometer and the rain gauge.

## A service off the station

| Block | Parts | Basis |
|---|---|---|
| Ingest | queue, archive | the receiving service |
| Forecast | weather model | the forecast service |

### Ingest

The queue and the archive.

### Forecast

The weather model.

## Concerns across all layers

### Security

Signed firmware and an encrypted radio link.

## Flows

Readings go up; settings and firmware come down.
