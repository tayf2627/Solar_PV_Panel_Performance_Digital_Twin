# Solar PV Panel Performance Digital Twin

Digital twin of a small PV panel: it predicts the expected power from irradiance
and temperature with the single-diode model (pvlib, De Soto parameters), compares
it with the measured power, raises an alarm when the deviation exceeds 15 %
(soiling / shading) and logs the daily energy yield and performance ratio.

Until the hardware is ready, measurements come from CSV files that use **exactly
the same format the ESP32 will publish over MQTT**. Switching to the real panel
only means replacing the CSV replay script with the ESP32 firmware.


> New machine? Follow [SETUP.md](SETUP.md) for a step-by-step install, from the tools to the ESP32.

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
   Telegraf → InfluxDB → Grafana dashboard
```

## Project layout

| File | Purpose |
|---|---|
| `solar_pv_digital_twin/config.py` | Panel parameters, sensor calibration, fault settings, MQTT topics |
| `solar_pv_digital_twin/fit_panel.py` | Fits the single-diode parameters from the panel label |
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
| `firmware/` | ESP32 node firmware (Arduino / PlatformIO), wiring and calibration: see [firmware/README.md](firmware/README.md) |
| `tests/` | Unit and scenario tests |
| `docker-compose.yml` | Mosquitto, Telegraf, InfluxDB, Grafana |
| `telegraf/telegraf.conf` | MQTT → InfluxDB mapping |
| `grafana/` | Provisioned data source, dashboard (+ generator script) and logo (`grafana/img/tayf_logo.png`) |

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

## 2. Live run with the Grafana dashboard

![Grafana dashboard](docs/dashboard.jpg)

The stack (Docker Desktop required) runs Mosquitto, Telegraf, InfluxDB and
Grafana; the twin engine runs on the host:

```
CSV replay / ESP32 ─► Mosquitto ─► mqtt_twin.py ─► Mosquitto ─► Telegraf ─► InfluxDB ─► Grafana
```

**1. Start the stack**

```bash
copy .env.example .env      # optional: change passwords / ports (Linux/macOS: cp)
docker compose up -d
```

| Service | URL | Login |
|---|---|---|
| Grafana | http://localhost:3000 | anonymous view, admin / admin to edit |
| InfluxDB | http://localhost:8086 | admin / pvtwin-admin |
| MQTT broker | localhost:1883 | anonymous |

If a port is already used on your machine (for example a Mosquitto service
already installed on 1883), change `MQTT_PORT` / `GRAFANA_PORT` in `.env`, and
point the Python scripts at the new broker port with `--port` or the
`PV_MQTT_PORT` environment variable.

**2. Terminal 1 – twin engine**

```bash
python -m solar_pv_digital_twin.mqtt_twin
```

**3. Terminal 2 – replay a test day** (wait until the twin prints
`subscribing`; `--today` moves the recorded day to today so it shows in the
dashboard's *Today* view, `--speed 300` = 5 minutes of data per second)

```bash
python -m solar_pv_digital_twin.mqtt_publisher --csv data/shading_day.csv --today --speed 300
```

Open Grafana → *PV Digital Twin* → *Solar PV Digital Twin*.

### MQTT topics

| Topic | Published by | Content |
|---|---|---|
| `pv/<id>/telemetry` | ESP32 / CSV replay | raw measurement (data contract below) |
| `pv/<id>/twin` | twin engine | model output, deviation, status, fault type, every sample |
| `pv/<id>/alarm` | twin engine | status changes only (retained) |
| `pv/<id>/daily` | twin engine | running daily energy / irradiation / PR (retained) |
| `pv/<id>/daily/closed` | twin engine | final summary of the previous day (retained) |

### Dashboard panels

* Live tiles: status, fault type, measured / expected power, deviation, irradiance
* Measured vs expected power (model at measured V and at MPP)
* Today's energy and performance-ratio gauge
* Deviation vs the 15 % alarm threshold, alarm event table, status timeline
* Irradiance and panel temperature (back + estimated cell)
* Daily energy yield and PR for the last 7 days

The dashboard is provisioned from `grafana/dashboards/pv_twin.json`, generated
by `python grafana/build_dashboard.py`. Edit the script (not the JSON) and
re-run it; Grafana reloads the file automatically.

## Data contract

Each CSV row / MQTT message:

| Field | Unit | Sensor |
|---|---|---|
| `ts` | ISO-8601 | ESP32 clock (NTP) |
| `v` | V | voltage divider → ADC |
| `i` | A | current sensor |
| `light_mv` | mV | TEMT6000 (or send `g` in W/m² instead) |
| `t_back` | °C | DS18B20 on the back of the panel |

## Panel model (MTM 20 W)

Label values at STC: Pmax 20 W, Vmp 18.00 V, Imp 1.11 A, Voc 21.96 V,
Isc 1.16 A, 36 cells. The De Soto parameters in `config.py` are fitted with

```bash
python -m solar_pv_digital_twin.fit_panel
```

`pvlib.ivtools.sdm.fit_desoto` does not converge for this label (its fill
factor, 0.78, needs a non-physical diode factor), so the script fixes the
ideality factor (n = 1.0) and shunt resistance (600 Ω) and solves the rest.
The model reproduces Isc, Voc and Pmax exactly and Vmp / Imp within 3 %
(inside the ±3 % label tolerance). Temperature coefficients are not on the
label: α_sc = +0.05 %/°C is assumed, which gives Voc −0.37 %/°C and
Pmax −0.43 %/°C (typical crystalline silicon).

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

* Calibrate `LIGHT_SENSOR_GAIN_W_M2_PER_MV` against the panel short-circuit current.
* MOSFET electronic load and I-V sweep on the ESP32.
