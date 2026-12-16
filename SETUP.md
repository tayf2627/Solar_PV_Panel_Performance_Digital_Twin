# Setup guide: running the project from A to Z on a new machine

This guide takes a fresh Windows PC to a working digital twin: the dashboard
first with recorded test data (no hardware needed), then the real ESP32.
Linux/macOS commands are given where they differ.

---

## A. Install the tools

| Tool | Why | Get it |
|---|---|---|
| **Git** | download the repo | https://git-scm.com/download/win |
| **Python 3.11 or 3.12** | twin engine | https://www.python.org/downloads/ (tick *Add python.exe to PATH*) |
| **Docker Desktop** | MQTT broker, database, Grafana | https://www.docker.com/products/docker-desktop/ |
| **Arduino IDE 2** | ESP32 firmware (only for the hardware part) | https://www.arduino.cc/en/software |

Docker needs about **5 GB** of free disk space, the ESP32 board package
about **2 GB**. After installing Docker Desktop, start it once and wait until
it says *Engine running*.

Check in PowerShell:

```powershell
git --version
python --version
docker --version
```

## B. Download the project

```powershell
cd $HOME\Documents
git clone https://github.com/tayf2627/Solar_PV_Panel_Performance_Digital_Twin.git
cd Solar_PV_Panel_Performance_Digital_Twin
```

If the work is still on the `feat/csv-mqtt-layer` branch (the PR is not
merged yet), switch to it:

```powershell
git checkout feat/csv-mqtt-layer
```

## C. Python environment

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

(Linux/macOS: `source .venv/bin/activate`.)
Every new terminal needs `.venv\Scripts\activate` again: you should see
`(.venv)` at the start of the prompt.

If PowerShell refuses to run the activate script:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Check that everything works:

```powershell
python -m pytest -q
```

All tests must pass.

## D. Offline check (no Docker, no hardware)

```powershell
python -m solar_pv_digital_twin.main --csv data/shading_day.csv
```

This prints the daily report (energy, PR, faults) and saves the plots
(measured vs expected power, I-V curve, deviation) in `output/shading_day/`.
Other test days: `normal_day.csv`, `soiling_day.csv`, `mixed_day.csv`.

## E. Start the stack (MQTT + InfluxDB + Grafana)

1. Create the settings file:

   ```powershell
   copy .env.example .env
   ```

   Open `.env` and set your own passwords. Change the ports only if they are
   already in use on this PC (see *Troubleshooting*).

2. Start the containers:

   ```powershell
   docker compose up -d
   docker compose ps
   ```

   All four (`pv-mosquitto`, `pv-influxdb`, `pv-telegraf`, `pv-grafana`)
   must be *running*. The first start downloads the images (a few minutes).

| Service | Address | Login |
|---|---|---|
| Grafana | http://localhost:3000 (or `GRAFANA_PORT`) | view without login; `GRAFANA_USER` / `GRAFANA_PASSWORD` to edit |
| InfluxDB | http://localhost:8086 | `INFLUX_USER` / `INFLUX_PASSWORD` |
| MQTT broker | localhost:1883 (or `MQTT_PORT`) | anonymous |

## F. Run the twin with test data

You need **two terminals**, both in the project folder with the venv active.

**Terminal 1: twin engine** (leave it running)

```powershell
python -m solar_pv_digital_twin.mqtt_twin
```

Wait until it prints `subscribing`.

**Terminal 2: replay a recorded day**

```powershell
python -m solar_pv_digital_twin.mqtt_publisher --csv data/shading_day.csv --today --speed 300
```

`--today` moves the data to today's date, `--speed 300` plays 5 minutes of
data per second (one day in about 3 minutes).

Open Grafana → **Dashboards → PV Digital Twin → Solar PV Digital Twin**.
You should see the measured vs expected power, the deviation, and the
shading fault around midday.

If you changed `MQTT_PORT` in `.env`, add `--port <MQTT_PORT>` to both
commands (or set it once per terminal: `$env:PV_MQTT_PORT = "1884"`).

## G. Flash the ESP32

Wiring, the voltage-factor calculation and the calibration steps are in
[firmware/README.md](firmware/README.md). In short:

1. **Board package**: Arduino IDE → *File → Preferences → Additional boards
   manager URLs* → add
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`,
   then *Tools → Board → Boards Manager* → install **esp32** by Espressif.
2. **Libraries** (*Tools → Manage Libraries*): **OneWire**,
   **DallasTemperature**, **PubSubClient** (by Nick O'Leary).
3. **Find the PC's IP address** (the PC that runs Docker):

   ```powershell
   ipconfig
   ```

   Use the *IPv4 Address* of the Wi-Fi adapter, for example `192.168.1.20`.
   The ESP32 and the PC must be on the same Wi-Fi network.
4. **Secrets**: in `firmware/esp32_pv_node/`, copy `secrets.example.h` to
   `secrets.h` and fill in the Wi-Fi name and password, `MQTT_HOST` = the IP
   from step 3 and `MQTT_PORT` = `MQTT_PORT` from `.env`. This file is not
   uploaded to GitHub.
5. **Firewall**: allow the broker port into the PC (PowerShell **as
   Administrator**, change 1883 if you use another port):

   ```powershell
   New-NetFirewallRule -DisplayName "PV Twin MQTT" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow
   ```

6. **Upload**: open `firmware/esp32_pv_node/esp32_pv_node.ino`, choose
   *Tools → Board → ESP32 Dev Module* and the COM port, then **Upload**.
   If the upload waits at `Connecting...`, hold the **BOOT** button until it
   starts.
7. **Serial Monitor** at 115200 baud: you should see Wi-Fi connected, time
   synced, MQTT connected, then one telemetry line every 30 s.

## H. Run with the real panel

1. Connect a load to the panel (power resistor about 16–18 Ω, 25 W or more).
   Without a load the current is zero and the twin cannot judge the panel.
2. Calibrate once (current zero, voltage, current, light): see
   *Calibration* in [firmware/README.md](firmware/README.md).
3. Start the stack (step E) and the twin (step F, terminal 1 only: the
   ESP32 replaces the replay script).
4. Power the ESP32. Readings appear on the dashboard every 30 s.

Check the ESP32 from the PC:

```powershell
docker exec pv-mosquitto mosquitto_sub -t "pv/#" -v
```

## I. Daily use

| Task | Command |
|---|---|
| Start the stack | `docker compose up -d` |
| Stop the stack (data is kept) | `docker compose down` |
| Delete all stored data | `docker compose down -v` |
| Start the twin | `python -m solar_pv_digital_twin.mqtt_twin` |
| Send the ESP32 a command | `docker exec pv-mosquitto mosquitto_pub -t pv/panel1/cmd -m "interval=10"` |
| Get the latest code | `git pull` |

The twin also writes every result to `output/live/` as CSV.

## Troubleshooting

| Problem | Fix |
|---|---|
| `port is already allocated` when starting Docker | Another program uses the port. Set another `GRAFANA_PORT` (e.g. 3001) or `MQTT_PORT` (e.g. 1884) in `.env`, run `docker compose up -d` again, and use `--port` for the Python scripts. |
| Dashboard empty | Is the twin running and did it print `subscribing`? Is the time range set to *Today*? Did you use `--today` for the replay? |
| Python scripts connect but nothing reaches Grafana | A Mosquitto service installed on Windows may own port 1883. Use another `MQTT_PORT` (see above). |
| ESP32 log says `[mqtt] connecting ... failed` | Wrong `MQTT_HOST`/`MQTT_PORT` in `secrets.h`, firewall rule missing, or PC and ESP32 on different networks. |
| ESP32 log says `skipped: time not synced` | The Wi-Fi network has no internet access; NTP needs it. |
| `docker` commands hang | Restart Docker Desktop, and check that the disk has free space. |
| Voltage reads too low or too high | Check `VOLTAGE_FACTOR` (18.5) and trim `VOLTAGE_GAIN_CORR` with a multimeter. |
