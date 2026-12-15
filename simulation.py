
import numpy as np
import pandas as pd

from .pv_model import calculate_pv_power


def simulate_daily_data(
    model_params,
    loss_factor=0.08,
    irradiance_peak=900,
    start_hour=6,
    end_hour=18,
    interval_minutes=15,
    base_temperature=25,
    temperature_rise=18
):

    # Validate simulation settings
    if not 0 <= loss_factor < 1:
        raise ValueError("Loss factor must be between 0 and 1")

    if irradiance_peak <= 0:
        raise ValueError("Irradiance peak must be positive")

    if interval_minutes <= 0 or end_hour <= start_hour:
        raise ValueError("Invalid simulation time settings")

    duration_minutes = (end_hour - start_hour) * 60

    if duration_minutes % interval_minutes != 0:
        raise ValueError("Interval must divide the simulation duration")

    number_of_intervals = int(
        duration_minutes / interval_minutes
    )

    # Generate timestamps
    time_hours = np.linspace(
        start_hour,
        end_hour,
        number_of_intervals + 1
    )

    # Generate solar irradiance profile
    sun_shape = np.sin(
        np.pi * (time_hours - start_hour)
        / (end_hour - start_hour)
    )

    sun_shape = np.clip(sun_shape, 0, None)

    irradiance = irradiance_peak * (sun_shape ** 1.4)

    # Generate cell temperature profile
    temperature = (
        base_temperature
        + temperature_rise * sun_shape
    )

    # Calculate expected power
    expected_power = []

    for G, T in zip(irradiance, temperature):

        power = calculate_pv_power(
            irradiance=G,
            temperature=T,
            model_params=model_params
        )

        expected_power.append(power)

    expected_power = np.array(expected_power)

    # Simulate measured power with additional losses
    actual_power = expected_power * (1 - loss_factor)

    # Create daily dataset
    daily_data = pd.DataFrame({

        "Time_h": time_hours,

        "Irradiance_W_m2": irradiance,

        "Temperature_C": temperature,

        "Expected_Power_W": expected_power,

        "Actual_Power_W": actual_power

    })

    return daily_data
