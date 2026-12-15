"""Energy yield and performance ratio."""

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
    return float(np.sum((values[:-1] + values[1:]) / 2 * dt) / 1000)


def calculate_energy(time_hours, power_values):
    """Trapezoidal energy [kWh] from power [W] over time [h]."""
    if np.any(np.asarray(power_values) < 0):
        raise ValueError("Power cannot be negative")
    return _integrate_values(time_hours, power_values)


def calculate_irradiation(time_hours, irradiance_values):
    """Daily irradiation [kWh/m2] from irradiance [W/m2] over time [h]."""
    if np.any(np.asarray(irradiance_values) < 0):
        raise ValueError("Irradiance cannot be negative")
    return _integrate_values(time_hours, irradiance_values)


def calculate_pr(energy_kwh, panel_power_w, irradiation_kwh_m2):
    """Performance ratio [%] = final yield / reference yield (IEC 61724)."""
    if energy_kwh < 0:
        raise ValueError("Energy cannot be negative")
    if panel_power_w <= 0:
        raise ValueError("Panel power must be positive")
    if irradiation_kwh_m2 <= 0:
        raise ValueError("Irradiation must be positive")

    array_yield = energy_kwh / (panel_power_w / 1000)   # kWh/kWp
    reference_yield = irradiation_kwh_m2 / 1.0          # h at 1 kW/m2
    return float(array_yield / reference_yield * 100)
