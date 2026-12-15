"""Conversion of raw sensor readings into model inputs."""

import numpy as np

from . import config


def light_to_irradiance(light_mv,
                        gain=config.LIGHT_SENSOR_GAIN_W_M2_PER_MV,
                        offset=config.LIGHT_SENSOR_OFFSET_W_M2):
    """TEMT6000 output [mV] -> plane-of-array irradiance [W/m2]."""
    if not np.isfinite(light_mv):
        raise ValueError("Invalid light sensor reading")
    return max(0.0, gain * light_mv + offset)


def irradiance_to_light(irradiance,
                        gain=config.LIGHT_SENSOR_GAIN_W_M2_PER_MV,
                        offset=config.LIGHT_SENSOR_OFFSET_W_M2):
    """Inverse of light_to_irradiance (used by the test-data generator)."""
    return max(0.0, (irradiance - offset) / gain)


def back_to_cell_temperature(t_back, irradiance,
                             delta_t=config.BACK_TO_CELL_DELTA_T_C):
    """DS18B20 back-of-module temperature -> cell temperature (Sandia)."""
    if not np.isfinite(t_back):
        raise ValueError("Invalid temperature reading")
    return t_back + delta_t * irradiance / 1000.0


def cell_to_back_temperature(t_cell, irradiance,
                             delta_t=config.BACK_TO_CELL_DELTA_T_C):
    """Inverse of back_to_cell_temperature (used by the test-data generator)."""
    return t_cell - delta_t * irradiance / 1000.0
