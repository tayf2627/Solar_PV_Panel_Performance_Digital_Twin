"""Solar PV Digital Twin configuration."""

import os

# ---------------------------------------------------------------------------
# Panel: MTM 20W (values from the module label, STC: 1000 W/m2, 25 C, AM1.5)
# ---------------------------------------------------------------------------

MODEL_NAME = "MTM 20W"

PANEL_LABEL = {
    "p_max": 20.0,      # W
    "v_mp": 18.00,      # V
    "i_mp": 1.11,       # A
    "v_oc": 21.96,      # V
    "i_sc": 1.16,       # A
    "cells_in_series": 36,
    "power_tolerance_pct": 3.0,
}

# Rated (STC) power of the panel
PANEL_RATED_POWER_W = PANEL_LABEL["p_max"]

# De Soto reference parameters, fitted from the label by
#     python -m solar_pv_digital_twin.fit_panel
# The fit matches Isc, Voc and Pmax exactly; Vmp / Imp are within 3 %
# (inside the label's +/-3 % power tolerance). Temperature coefficients are
# not on the label: alpha_sc = +0.05 %/C (typical c-Si); the fit then gives
# Voc -0.37 %/C and Pmax -0.43 %/C.
MODEL_PARAMS = {
    "alpha_sc": 0.00058,
    "a_ref": 0.92493,
    "I_L_ref": 1.16102,
    "I_o_ref": 5.4928e-11,
    "R_s": 0.52793,
    "R_sh_ref": 600.0,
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
