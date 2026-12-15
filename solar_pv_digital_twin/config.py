"""Solar PV Digital Twin configuration.

TODO (after the dashboard is done): replace the panel section with the
MTM 20W label values (Pmax, Vmp, Imp, Voc, Isc, number of cells) and fit
the De Soto parameters with pvlib.ivtools.sdm.fit_desoto.
"""

import os

# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

MODEL_NAME = "Canadian Solar CS5P-220M"

# Rated (STC) power of the panel
PANEL_RATED_POWER_W = 220.0

# De Soto reference parameters
MODEL_PARAMS = {
    "alpha_sc": 0.004539,
    "a_ref": 2.6373,
    "I_L_ref": 5.114,
    "I_o_ref": 8.196e-10,
    "R_s": 1.065,
    "R_sh_ref": 381.68,
    "EgRef": 1.121,
    "dEgdT": -0.0002677,
    "irrad_ref": 1000,
    "temp_ref": 25,
}

# ---------------------------------------------------------------------------
# Sensor conversion
# ---------------------------------------------------------------------------

# Light sensor (TEMT6000) -> plane-of-array irradiance.
# G [W/m2] = gain * light_mv + offset
# Placeholder until the sensor is calibrated against the panel Isc.
LIGHT_SENSOR_GAIN_W_M2_PER_MV = 0.4
LIGHT_SENSOR_OFFSET_W_M2 = 0.0

# Back-of-module temperature (DS18B20) -> cell temperature (Sandia model):
# T_cell = T_back + DELTA_T * G / 1000
BACK_TO_CELL_DELTA_T_C = 3.0

# ---------------------------------------------------------------------------
# Fault detection
# ---------------------------------------------------------------------------

# Alarm when the smoothed deviation exceeds this value [%]
FAULT_THRESHOLD = 15.0

# Ignore samples below this irradiance (relative error is too large)
MIN_IRRADIANCE_W_M2 = 200.0

# Rolling window length (number of samples) used to smooth the deviation
FAULT_WINDOW_SAMPLES = 5

# Consecutive smoothed samples above the threshold before raising an alarm
FAULT_PERSISTENCE_SAMPLES = 3

# A jump in raw deviation larger than this between two samples
# is treated as a sudden event (shading) rather than gradual soiling [%]
SHADING_STEP_THRESHOLD = 10.0

# ---------------------------------------------------------------------------
# MQTT
# ---------------------------------------------------------------------------

# Override with the PV_MQTT_HOST / PV_MQTT_PORT environment variables
MQTT_HOST = os.getenv("PV_MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("PV_MQTT_PORT", "1883"))
PANEL_ID = "panel1"

# ESP32 (or the CSV replay) publishes raw measurements here
TOPIC_TELEMETRY = "pv/{panel_id}/telemetry"
# The twin engine publishes model output and status here
TOPIC_TWIN = "pv/{panel_id}/twin"
# The twin engine publishes daily energy / PR here
TOPIC_DAILY = "pv/{panel_id}/daily"
# Alarm events (published only when the status changes)
TOPIC_ALARM = "pv/{panel_id}/alarm"

# ---------------------------------------------------------------------------
# Simulation (used to generate test CSV data before the hardware is ready)
# ---------------------------------------------------------------------------

DEFAULT_LOSS_FACTOR = 0.03
