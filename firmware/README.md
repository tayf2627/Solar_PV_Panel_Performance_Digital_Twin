# ESP32 PV node firmware

Reads the panel voltage, current, light level and back-of-module temperature,
averages them, and publishes them over Wi-Fi/MQTT in the data contract used by
the Python twin engine. It replaces `mqtt_publisher.py` (the CSV replay):
nothing else in the pipeline changes.

## Hardware

| Part | Notes |
|---|---|
| ESP32 DevKit (38 pin, CP2102) | board `esp32dev` |
| MTM 20 W panel | Voc 21.96 V, Isc 1.16 A |
| Voltage module 0–25 V (30k / 7.5k) | followed by an extra 21k / 10k divider |
| ACS712-20A | powered from **5 V**, output through a 10k / 10k divider |
| TEMT6000 | powered from **3.3 V** (at 5 V its output can exceed the ADC limit) |
| DS18B20 waterproof | on the back of the panel, 4.7 kΩ pull-up to 3.3 V |

### Wiring

| Signal | ESP32 pin | Path |
|---|---|---|
| Panel voltage | GPIO 35 | panel + → voltage module VCC; module S → 21 kΩ → **GPIO 35** → 10 kΩ → GND |
| Panel current | GPIO 32 | ACS712 OUT → 10 kΩ → **GPIO 32** → 10 kΩ → GND |
| Light | GPIO 34 | TEMT6000 SIG |
| Temperature | GPIO 4 | DS18B20 DATA, 4.7 kΩ to 3.3 V |
| Re-zero button | GPIO 0 | the board's BOOT button |

All analog inputs are on ADC1 (GPIO 32–39), because ADC2 stops working when
Wi-Fi is on. All grounds (panel −, sensors, ESP32) must be common.

### Divider check

The 21k + 10k divider is connected in parallel with the module's 7.5 kΩ
resistor, so the module no longer divides by 5:

```
7.5k || 31k = 6.04k   module ratio   = 6.04 / 36.04 = 0.1676
                      external ratio = 10 / 31      = 0.3226
total = 0.05406   ->  VOLTAGE_FACTOR = 18.50   (not 5 x 3.1 = 15.5)
Voc 21.96 V       ->  1.19 V at GPIO 35  (safe, ADC limit ~3.1 V)
```

ACS712: zero current = 2.5 V → 1.25 V after the divider; 100 mV/A → 50 mV/A.
At Isc (1.16 A) the pin sees about 1.31 V.

### Load

The panel needs a load, otherwise the current is zero, the measured power
is zero and the twin cannot judge the panel (open circuit). Until the MOSFET electronic load is built, a power resistor close
to the MPP works: about **16–18 Ω, 25 W or more** (Vmp / Imp = 18 / 1.11 ≈ 16 Ω),
mounted on a heat sink.

## Setup

1. Copy `esp32_pv_node/secrets.example.h` to `esp32_pv_node/secrets.h` and set
   the Wi-Fi name/password and `MQTT_HOST` = the IPv4 address of the PC that
   runs `docker compose` (`ipconfig`). `MQTT_PORT` must match `MQTT_PORT` in
   the repo's `.env` (default 1883).
2. Allow the broker port through Windows Firewall on that PC (inbound TCP),
   otherwise the ESP32 cannot reach Docker's Mosquitto.
3. Build and flash, either way:
   * **Arduino IDE**: open `esp32_pv_node/esp32_pv_node.ino`, board
     *ESP32 Dev Module*, install the libraries *OneWire*, *DallasTemperature*
     and *PubSubClient* (Nick O'Leary), then Upload.
   * **PlatformIO**: `cd firmware`, `pio run -t upload`, `pio device monitor`.
4. On the PC start the stack and the twin as described in the main README
   (`docker compose up -d`, `python -m solar_pv_digital_twin.mqtt_twin`).

## Serial Monitor

At 115200 baud the node prints the `SOLAR PV READINGS` block every 2 s,
the same layout as the hardware test sketch. It shows instantaneous values:
raw ADC, ADC voltage, panel voltage, current, power, temperature, Wi-Fi and
MQTT state. It also prints one `[data]` line per published 30 s average.
Set `READINGS_PRINT_MS` to `0` in `config.h` to turn the block off.

## Calibration

1. **Current zero** (first boot does it automatically). Disconnect the panel
   or cover it completely, press **EN/RESET**, then press **BOOT** within 3 s
   (holding BOOT *during* reset enters flash mode), or send `calibrate_zero`. The value is stored in flash, so a
   later reboot in daylight does not overwrite it with a wrong zero.
2. **Voltage**: measure the panel voltage with a multimeter and compare it
   with the serial log; set `VOLTAGE_GAIN_CORR = multimeter / reported` in
   `config.h`.
3. **Current**: same with a multimeter in series:
   `CURRENT_GAIN_CORR = multimeter / reported`.
4. **Light → irradiance** (`LIGHT_SENSOR_GAIN_W_M2_PER_MV` in the Python
   `config.py`): in clear sun, briefly short the panel through the ACS712
   (safe for this 1.16 A panel), note the current `Isc` and `light_mv`.
   Then `G = 1000 × Isc / 1.16` W/m², and `gain = G / light_mv`. Put a
   diffuser (white paper / PTFE tape) on the TEMT6000 first; the status
   message reports `light_saturated` if it clips.

## MQTT

| Topic | Direction | Content |
|---|---|---|
| `pv/panel1/telemetry` | ESP32 → | `{"ts","v","i","light_mv","t_back"}` every 30 s (averaged) |
| `pv/panel1/status` | ESP32 → (retained) | online/offline (last will), IP, RSSI, uptime, current zero, warnings |
| `pv/panel1/cmd` | → ESP32 | `calibrate_zero`, `interval=<5..3600 s>`, `reboot` |

Example (from the PC, with the Docker broker):

```powershell
docker exec pv-mosquitto mosquitto_pub -t pv/panel1/cmd -m "interval=10"
docker exec pv-mosquitto mosquitto_sub -t pv/panel1/status -C 1 -v
```

Measurements are skipped (with a log line) while the time is not synced over
NTP, the current zero is missing, or the temperature sensor has no valid
reading. Warnings in the status message: `overvoltage`, `adc_saturated`,
`light_saturated`, `overtemperature`, `temp_sensor_error`,
`current_not_calibrated`, `time_not_synced`.

## Accuracy notes

* ACS712-20A has about 0.1 A of noise for a 1.1 A panel. The firmware averages
  32 reads × 5 samples/s × 30 s, which brings the noise down to a few mA,
  but an INA219 would still be more accurate at low irradiance.
* The ESP32 ADC is non-linear; `analogReadMilliVolts()` applies the factory
  calibration, and the gain corrections above remove the remaining error.
