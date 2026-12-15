# Solar PV Panel Performance Digital Twin

Digital twin of a small PV panel: it predicts the expected power from irradiance
and temperature with the single-diode model (pvlib, De Soto parameters), compares
it with the measured power, raises an alarm when the deviation exceeds 15 %
(soiling / shading) and logs the daily energy yield and performance ratio.

Until the hardware is ready, measurements come from CSV files that use **exactly
the same format the ESP32 will publish over MQTT**. Switching to the real panel
only means replacing the CSV replay script with the ESP32 firmware.

## Architecture

```
 ESP32 node  ──or──  CSV replay (mqtt_publisher.py)
        │  pv/<id>/telemetry   {"ts","v","i","light_mv","t_back"}
        ▼
   MQTT broker (Mosquitto)
        │
        ▼
 Twin engine (mqtt_twin.py → engine.py)
   sensors.py        light [mV] → G [W/m²],  T_back → T_cell
   pv_model.py       single-diode model: P at measured V, MPP, I-V curve
   fault_detection   rolling deviation, persistence, SOILING / SHADING
   performance.py    energy yield, irradiation, performance ratio
        │
        ├─ pv/<id>/twin          model output + status (every sample)
        ├─ pv/<id>/alarm         status changes (retained)
        ├─ pv/<id>/daily         running daily energy / PR (retained)
        └─ pv/<id>/daily/closed  previous day's final summary (retained)
        ▼
   Dashboard (Grafana / ThingsBoard)  — next step
```

## Project layout

| File | Purpose |
|---|---|
| `solar_pv_digital_twin/config.py` | Panel parameters, sensor calibration, fault settings, MQTT topics |
| `solar_pv_digital_twin/contract.py` | Measurement data contract (CSV row = MQTT JSON payload) |
| `solar_pv_digital_twin/sensors.py` | Raw sensor → model input conversions |
| `solar_pv_digital_twin/pv_model.py` | Single-diode model (MPP, power at measured voltage, I-V curve) |
| `solar_pv_digital_twin/fault_detection.py` | Smoothed, persistent deviation alarm + soiling/shading label |
| `solar_pv_digital_twin/performance.py` | Energy, irradiation, performance ratio |
| `solar_pv_digital_twin/engine.py` | Twin engine (one measurement in → one result out, daily totals) |
| `solar_pv_digital_twin/sources.py` | CSV reader and real-time replay |
| `solar_pv_digital_twin/simulation.py` | Synthetic data generator (normal / soiling / shading / mixed) |
| `solar_pv_digital_twin/main.py` | Offline run on a CSV: report + plots |
| `solar_pv_digital_twin/mqtt_publisher.py` | Replays a CSV to MQTT (ESP32 stand-in) |
| `solar_pv_digital_twin/mqtt_twin.py` | Twin engine as an MQTT service |
| `data/*.csv` | Sample measurement days |
| `tests/` | Unit and scenario tests |

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

Run everything from the repository root.

## 1. Offline run (no broker needed)

```bash
python -m solar_pv_digital_twin.main --csv data/shading_day.csv
```

Writes `output/shading_day/`: `twin_results.csv`, `daily_summary.csv`,
`measured_vs_expected.png`, `deviation.png`, `iv_curve.png`.
Add `--iv-csv sweep.csv` (columns `v,i`) to overlay a measured I-V sweep.

Generate new test data:

```bash
python -m solar_pv_digital_twin.simulation --scenario soiling --days 3 --out data/soiling_3days.csv
```

## 2. Live run over MQTT

Start a broker (Docker):

```bash
docker compose up -d
```

(or install Mosquitto and run `mosquitto -c mosquitto/mosquitto.conf`).

Terminal 1 – twin engine:

```bash
python -m solar_pv_digital_twin.mqtt_twin
```

Terminal 2 – replay a CSV (`--speed 300` = 5 minutes of data per second):

```bash
python -m solar_pv_digital_twin.mqtt_publisher --csv data/shading_day.csv --speed 300
```

Results are published on `pv/panel1/twin|alarm|daily` and logged to
`output/live/panel1_twin_log.csv`.

## Data contract

Each CSV row / MQTT message:

| Field | Unit | Sensor |
|---|---|---|
| `ts` | ISO-8601 | ESP32 clock (NTP) |
| `v` | V | voltage divider → ADC |
| `i` | A | current sensor |
| `light_mv` | mV | TEMT6000 (or send `g` in W/m² instead) |
| `t_back` | °C | DS18B20 on the back of the panel |

## How the twin decides

* **Expected power** is the model power **at the measured voltage**
  (`i_from_v`), because a panel on a fixed load is not at its MPP.
  The MPP power is also reported and used for the expected daily energy.
* **Cell temperature** = `T_back + 3 °C · G / 1000` (Sandia).
* **Alarm**: deviation smoothed over 5 samples, ignored below 200 W/m²,
  `FAULT` after 3 consecutive samples above 15 %. A sudden step
  (≥ 10 points) at the start is labelled `SHADING`, otherwise `SOILING`.

## Tests

```bash
python -m pytest -q
```

## TODO

* Replace the panel parameters in `config.py` with the MTM 20 W label values
  (fit with `pvlib.ivtools.sdm.fit_desoto`).
* Calibrate `LIGHT_SENSOR_GAIN_W_M2_PER_MV` against the panel short-circuit current.
* Dashboard (Grafana / ThingsBoard) on the MQTT topics above.
* ESP32 firmware publishing the data contract.
