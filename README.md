# PicoEnviro+ – Indoor Environment Monitor

Indoor environment monitor built on a **Raspberry Pi Pico 2 W** and the **Pimoroni Pico Enviro+ Pack**, written in MicroPython.

It measures temperature, humidity, air pressure, gas resistance, light and sound level, shows the values on the pack's LCD and reports them to Home Assistant via MQTT (auto-discovery). A small web dashboard is still available as an option.

*AI-assisted hobby project.*

## Contents

- [Features](#features)
- [Hardware](#hardware)
- [Installation](#installation)
- [Controls](#controls)
- [Calibration](#calibration)
- [Home Assistant (MQTT)](#home-assistant-mqtt)
- [Crash protection and watchdog](#crash-protection-and-watchdog)
- [Files](#files)
- [Related project](#related-project)
- [License](#license)

## Features

- Four LCD pages: Main, Min / Max, Wi-Fi, System
- Screensaver after 2 minutes of inactivity: two cartoon eyes (white ovals, moving pupils) with an outline in the air quality colour; the eyelids show the mood (open, sceptical, angry, sleepy during warm-up), with randomised blinking and the occasional wink; brightness follows the ambient light. The eyes react to sound relative to the room's noise floor: they listen (wide open) to speech or TV, are startled by a clap or a slammed door, and get annoyed by long continuous noise. From 23:00 to 06:00 (local time) they fall asleep (lids nearly closed, gentle breathing, a rising "z Z Z") at a fixed low brightness; a loud bang makes one eye open briefly. Optional eyebrows and mouth (`EYES_FACE`) follow the same moods: a smile with dimples when the air is good, a wavy mouth when startled or annoyed, a tiny "hmm" movement while listening; in the evening the eyes occasionally yawn (from 21:30) or blow a subtle pulsing kiss with small hearts (18:00–23:00, good air, quiet). A wolf whistle (a pure tone with a rising/falling pitch, detected on the Pico itself) turns the pupils into pulsing hearts with a kissing mouth and floating hearts for a few seconds; steady beeps (microwave, smoke alarm) are ignored. The white of the eyes follows the sun: bright white during the day, a dimmed warm white from shortly before sunset (at the latest 20:00), the lowest still visible level from 22:00, back to warm white at 06:00 and to bright white around sunrise. Sunrise and sunset are calculated locally from `LATITUDE`/`LONGITUDE`; no internet or Home Assistant needed. A sensor reading blocks the Pico for about 205 ms (gas heater plus oversampling), which used to freeze the pupils every 3 s. In eyes mode the reading is now timed to a blink, while both lids are closed (up to `SENSOR_BLINK_EARLY_MS` early, or a blink is triggered when it is due; after `SENSOR_BLINK_WAIT_MS` it reads anyway), so the pause just looks like a slightly longer blink
- RGB LED shows the air quality (green / yellow / red) at very low brightness on the data pages; off during warm-up and in the screensaver
- Wi-Fi switches off at night (00:00–06:00 local time, NTP time with CET/CEST) to match the router's Wi-Fi schedule
- Home Assistant integration via MQTT discovery: the station registers itself as a device with all sensors, sends its state every 60 s and reports "offline" (last will) when it goes away, e.g. during the night-time Wi-Fi break
- Optional web dashboard with live values and 3-hour history charts, JSON endpoints `/data` and `/history` (`WEB_ENABLED`, off by default to save RAM)
- Pressure converted to sea level using the configured altitude
- Relative air quality (IAQ) from gas resistance, with the baseline stored in flash and a 20-minute warm-up after boot
- Humidity corrected to the calibrated temperature (Magnus formula)
- Sound level from the on-board microphone
- Hourly log file `log.csv` on the Pico (one line per hour: climate averages, noise floor, detected sounds and whistles, free RAM, sensor read time, loop timing without the sensor read, share of readings taken behind closed lids, MQTT messages sent / errors; column list in `hourlog.py`), rotated to `log.csv.old` at 24 kB
- Wi-Fi with automatic reconnect and interface reset after repeated failures
- System page with memory diagnostics, including the largest free heap block to spot fragmentation
- Crash protection: an unhandled error is written to `crash.txt` (with time, free RAM and traceback) and the Pico restarts
- Optional hardware watchdog

**Note on IAQ:** The air quality value is a *relative* score based on the range of gas resistance the sensor has seen recently. It is not Bosch's BSEC IAQ index and does not measure specific gases or CO₂.

## Hardware

| Part | Details |
|---|---|
| Raspberry Pi Pico 2 W | RP2350 with Wi-Fi (the project ran on a Pico W / RP2040 until December 2026; memory is tight there) |
| Pimoroni Pico Enviro+ Pack | LCD, BME688, LTR-559 light sensor, MEMS microphone, RGB LED, four buttons – [product page](https://shop.pimoroni.com/products/pico-enviro-pack?variant=40045073662035) |

The Pico plugs directly into the Enviro+ Pack, no wiring needed. Pin assignments confirmed via REPL:

| Function | Pin |
|---|---|
| I²C (BME688 at `0x77`, LTR-559) | SDA GP4, SCL GP5 |
| RGB LED | R GP6, G GP7, B GP10 |
| Microphone | ADC0 (GP26) |
| Buttons A / B / X / Y | GP12 / GP13 / GP14 / GP15 |

Note: The blue LED channel sits on GP10, not GP8 as a text extract of the schematic suggested.

All pin assignments live in [`src/config.py`](src/config.py).

## Installation

1. Flash [Pimoroni MicroPython](https://github.com/pimoroni/pimoroni-pico) for the Pico 2 W (`pico2_w-…uf2`, tested with v1.29.0-2; v1.29.0-1 does not work on the Pico 2 W). It provides `picographics`, `pimoroni`, `pimoroni_i2c`, `breakout_bme68x` and `breakout_ltr559`; these libraries are not part of this repository.
2. Copy everything from the [`src`](src) folder to the root of the Pico (e.g. with Thonny), including the folder `lib`.
3. On the Pico, rename `secrets_example.py` to `secrets.py` and enter your Wi-Fi and MQTT credentials:

   ```python
   WIFI_SSID = "YourNetwork"
   WIFI_PASSWORD = "YourPassword"
   WIFI_HOSTNAME = "PicoEnviro"
   WIFI_COUNTRY = "DE"   # your country code

   MQTT_USER = "YourMqttUser"         # Home Assistant user for the Mosquitto broker
   MQTT_PASSWORD = "YourMqttPassword"
   ```

   **Never upload your real `secrets.py` to GitHub.**
4. In `config.py`, set `MQTT_HOST` to the IP address of your Home Assistant / Mosquitto broker (see [Home Assistant (MQTT)](#home-assistant-mqtt)).
5. Restart the Pico by unplugging it. Wi-Fi starts automatically, the IP address appears on the Wi-Fi page and the device shows up in Home Assistant.

> **Note:** After a soft reboot (Ctrl+D in Thonny) the Wi-Fi chip sometimes does not start (`Failed to start CYW43`, connect error `EPERM`). `wifi.py` detects this and triggers a hardware reset (`machine.reset()`), at most `WIFI_HARD_RESETS_MAX` times in a row (counter in `wifi_reset.cnt`, cleared after the next successful connection). For manual restarts prefer unplugging the USB cable or `machine.reset()` in the REPL.

Wi-Fi starts at boot (`WIFI_AUTOSTART = True` in `config.py`) and switches off between `WIFI_OFF_FROM` and `WIFI_OFF_UNTIL`. The time comes via NTP (`NTP_HOSTS`, default `pool.ntp.org`) as soon as Wi-Fi is connected. Without a valid time the schedule does nothing and Wi-Fi stays on. The Wi-Fi page shows the schedule status.

## Controls

| Button | Action |
|---|---|
| A | single click: switch between data pages and eyes · double click: rotate display 90° (saved across reboots) |
| B | Wi-Fi (and MQTT / web server) on/off, then shows the Wi-Fi page; overrides the night schedule until the next switching time |
| X | next page (from the eyes: back to the data pages) |
| Y | previous page (from the eyes: back to the data pages) |

## Calibration

The offsets in `config.py` apply to one specific setup and measuring interval. Recalibrate them for your own build and location.

| Setting | Current value | Meaning |
|---|---|---|
| `TEMP_OFFSET` | 5.4 | subtracted from the raw value (self-heating, mainly from the Pico with Wi-Fi) |
| `HUMIDITY_TRIM` | 0.0 | percentage points added after the Magnus correction |
| `PRESSURE_OFFSET_HPA` | -1.0 | hPa, compared against a DWD reference station |
| `ALTITUDE` | 8 | metres above sea level, for the sea-level pressure conversion |

Findings from comparison measurements:

- With the backlight on for longer than about 20 minutes, the station reads too high. The eyes screensaver keeps the backlight on at low brightness, so recalibrate `TEMP_OFFSET` after a few days in this mode.
- Wi-Fi is off at night; the radio chip produces less heat then, so night readings may be slightly low.
- The sensor runs on a 3-second interval; recalibrate the temperature offset at the final location.
- After moving the station, delete `iaq_baseline.txt` on the Pico (with the program stopped) so the air quality baseline starts learning again.

## Home Assistant (MQTT)

The station uses [MQTT discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery): no YAML in Home Assistant is needed. Requirements: the Mosquitto broker add-on and the MQTT integration in Home Assistant, and a Home Assistant user for the Pico (`MQTT_USER` / `MQTT_PASSWORD` in `secrets.py`). `umqtt.simple` (from [micropython-lib](https://github.com/micropython/micropython-lib), MIT licence) is included in `src/lib`, because the Pimoroni firmware for the Pico 2 W does not contain it.

| Setting | Default | Meaning |
|---|---|---|
| `MQTT_ENABLED` | `True` | MQTT on/off (off: `mqtt.py` is not loaded) |
| `MQTT_HOST` / `MQTT_PORT` | `192.168.178.25` / `1883` | broker address (use the IP, not `homeassistant.local`) |
| `MQTT_NODE_ID` | `pico_enviro` | client ID, topic base and unique IDs; must be unique per device |
| `MQTT_PUBLISH_MS` | 60 000 | state interval |
| `MQTT_TIMEOUT_S` | 2 | socket timeout, so a dead broker never freezes the eyes for long |
| `MQTT_RETRY_MS` / `MQTT_RETRY_MAX_MS` | 15 000 / 300 000 | reconnect back-off, doubling up to the maximum |

Sensors: temperature, humidity, pressure, gas resistance, relative air quality (% and label), illuminance, dew point, vapour pressure deficit; as diagnostics: Wi-Fi signal, uptime, self-test, free memory, largest memory block, Pico temperature. State topic `pico/<node_id>/state`, availability `pico/<node_id>/status`.

During the night-time Wi-Fi break the entities are "unavailable"; Home Assistant does not accept back-dated MQTT values, so the gap stays.

The web dashboard (`WEB_ENABLED = True`) can run alongside MQTT, but on the Pico W this leaves only ~1 kB as the largest free heap block, which led to an out-of-memory crash after two weeks. Keep it off unless you need it (or use a Pico 2 W).

## Crash protection and watchdog

An unhandled error in the main loop is appended to `crash.txt` on the Pico (time, free RAM, full traceback), then the Pico restarts after `CRASH_RESET_DELAY_MS`. This only happens after the program has run for `CRASH_MIN_RUN_S`; an error right at start-up (e.g. sensor missing) stops in the REPL instead of causing a reboot loop. Stopping the program in Thonny does not trigger it. `crash.txt` starts over above `CRASH_FILE_MAX_BYTES`. Download it with Thonny if the station ever restarted unexpectedly.

The watchdog additionally reboots the Pico if the main loop hangs without an error. It is disabled by default (`WDT_TIMEOUT_MS = 0`).

**Keep it disabled while developing with Thonny.** Once started, the watchdog cannot be switched off; stopping the program in Thonny stops feeding it, the Pico resets and Thonny loses the connection. Enable it (e.g. `8000`, maximum 8388 ms on the RP2040, longer on the RP2350) only when the device runs on its own.

## Files

| File | Purpose |
|---|---|
| [`main.py`](src/main.py) | Initialisation, button handling, main loop |
| [`config.py`](src/config.py) | Central settings: pins, intervals, calibration, IAQ, Wi-Fi, MQTT, crash protection, watchdog |
| [`sensors.py`](src/sensors.py) | Reads BME688, LTR-559 and microphone, applies calibration |
| [`iaq.py`](src/iaq.py) | Relative air quality from gas resistance (shared with the BME690 project) |
| [`mqtt.py`](src/mqtt.py) | Home Assistant via MQTT discovery (`umqtt.simple`), non-blocking reconnect with back-off |
| [`history.py`](src/history.py) | 3-hour history for the web charts (only with `WEB_ENABLED`) |
| [`system.py`](src/system.py) | Pico diagnostics: memory, flash, reset cause |
| [`display.py`](src/display.py) | LCD pages, eyes mode and LED control |
| [`eyes.py`](src/eyes.py) | Animated eyes screensaver |
| [`face.py`](src/face.py) | Eyebrows, mouth, yawn and kiss animations (optional, loaded only if enough heap is free) |
| [`ears.py`](src/ears.py) | Sound reaction: noise floor, listen / startle / annoyed / whistle / night wake-up |
| [`tone.py`](src/tone.py) | Pure-tone detection for the whistle (zero crossings + autocorrelation, `@micropython.viper`) |
| [`sun.py`](src/sun.py) | Sunrise/sunset calculation and the time-of-day tint of the eye white |
| [`hourlog.py`](src/hourlog.py) | Hourly CSV log in flash with size-based rotation |
| [`web.py`](src/web.py) | Web server, endpoints `/`, `/data` and `/history` (only with `WEB_ENABLED`) |
| [`index.html`](src/index.html) | Dashboard page; streamed from flash in small chunks to save RAM (only with `WEB_ENABLED`) |
| [`wifi.py`](src/wifi.py) | Wi-Fi state machine with reconnect |
| [`wifi_schedule.py`](src/wifi_schedule.py) | Night-time Wi-Fi schedule with NTP and CET/CEST (shared with the BME690 project) |
| [`secrets_example.py`](src/secrets_example.py) | Template for your Wi-Fi and MQTT credentials |

The station creates `iaq_baseline.txt`, `rotation.txt`, `log.csv`, `log.csv.old`, `crash.txt` and `wifi_reset.cnt` on the Pico by itself; they are not part of this repository.

## Related project

[BME690_Project](https://github.com/tomlahr/BME690_Project) – indoor climate station with a BME690 sensor on a Pico 2 W, sharing the same IAQ module.

## License

[MIT](LICENSE)
