
import numpy as np


def _integrate_values(time_hours, values):

    time_hours = np.asarray(time_hours, dtype=float)
    values = np.asarray(values, dtype=float)

    if len(time_hours) != len(values):
        raise ValueError("Time and values lengths must match")

    if len(time_hours) < 2:
        raise ValueError("At least two measurements are required")

    if not np.all(np.isfinite(time_hours)):
        raise ValueError("Time contains invalid values")

    if not np.all(np.isfinite(values)):
        raise ValueError("Values contain invalid measurements")

    if not np.all(np.diff(time_hours) > 0):
        raise ValueError("Time must be strictly increasing")

    dt = np.diff(time_hours)

    result = np.sum(
        (values[:-1] + values[1:]) / 2 * dt
    ) / 1000

    return float(result)


def calculate_energy(time_hours, power_values):

    if np.any(np.asarray(power_values) < 0):
        raise ValueError("Power cannot be negative")

    # Output: kWh
    return _integrate_values(time_hours, power_values)


def calculate_irradiation(time_hours, irradiance_values):

    if np.any(np.asarray(irradiance_values) < 0):
        raise ValueError("Irradiance cannot be negative")

    # Output: kWh/m2
    return _integrate_values(time_hours, irradiance_values)


def calculate_pr(
    energy_kwh,
    panel_power_w,
    irradiation_kwh_m2
):

    if energy_kwh < 0:
        raise ValueError("Energy cannot be negative")

    if panel_power_w <= 0:
        raise ValueError("Panel power must be positive")

    if irradiation_kwh_m2 <= 0:
        raise ValueError("Irradiation must be positive")

    panel_power_kw = panel_power_w / 1000

    reference_yield = irradiation_kwh_m2 / 1.0

    array_yield = energy_kwh / panel_power_kw

    pr = (array_yield / reference_yield) * 100

    return float(pr)


def detect_fault(
    expected_power,
    actual_power,
    threshold=15
):

    if not np.isfinite(expected_power) or expected_power < 0:
        raise ValueError("Invalid expected power")

    if not np.isfinite(actual_power) or actual_power < 0:
        raise ValueError("Invalid actual power")

    if expected_power <= 1e-6:

        return {
            "deviation": None,
            "status": "NO BASELINE"
        }

    deviation = (
        (expected_power - actual_power)
        / expected_power
    ) * 100

    status = (
        "FAULT"
        if deviation > threshold
        else "NORMAL"
    )

    return {
        "deviation": float(deviation),
        "status": status
    }
