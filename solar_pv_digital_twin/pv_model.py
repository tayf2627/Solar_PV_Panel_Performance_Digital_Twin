"""Single-diode PV model (De Soto parameters, solved with pvlib)."""

import numpy as np
import pvlib
from scipy.optimize import brentq


def _validate(irradiance, temperature):
    if not np.isfinite(irradiance) or irradiance < 0:
        raise ValueError("Invalid irradiance")
    if not np.isfinite(temperature):
        raise ValueError("Invalid temperature")


def sdm_params(irradiance, temperature, model_params):
    """Return the five single-diode parameters (IL, I0, Rs, Rsh, nNsVth)."""
    _validate(irradiance, temperature)

    return pvlib.pvsystem.calcparams_desoto(
        effective_irradiance=irradiance,
        temp_cell=temperature,
        alpha_sc=model_params["alpha_sc"],
        a_ref=model_params["a_ref"],
        I_L_ref=model_params["I_L_ref"],
        I_o_ref=model_params["I_o_ref"],
        R_sh_ref=model_params["R_sh_ref"],
        R_s=model_params["R_s"],
        EgRef=model_params["EgRef"],
        dEgdT=model_params["dEgdT"],
        irrad_ref=model_params["irrad_ref"],
        temp_ref=model_params["temp_ref"],
    )


def solve_mpp(irradiance, temperature, model_params):
    """Maximum power point: dict with p_mp, v_mp, i_mp, v_oc, i_sc."""
    _validate(irradiance, temperature)

    if irradiance <= 1e-6:
        return {"p_mp": 0.0, "v_mp": 0.0, "i_mp": 0.0, "v_oc": 0.0, "i_sc": 0.0}

    IL, I0, Rs, Rsh, nNsVth = sdm_params(irradiance, temperature, model_params)
    result = pvlib.pvsystem.singlediode(IL, I0, Rs, Rsh, nNsVth)

    out = {key: float(result[key]) for key in ("p_mp", "v_mp", "i_mp", "v_oc", "i_sc")}
    if not all(np.isfinite(v) for v in out.values()):
        raise ValueError("Invalid PV model output")
    out["p_mp"] = max(0.0, out["p_mp"])
    return out


def calculate_pv_power(irradiance, temperature, model_params):
    """Expected power at the maximum power point [W]."""
    return solve_mpp(irradiance, temperature, model_params)["p_mp"]


def current_at_voltage(voltage, irradiance, temperature, model_params):
    """Model current [A] at the measured operating voltage."""
    _validate(irradiance, temperature)

    if irradiance <= 1e-6:
        return 0.0

    IL, I0, Rs, Rsh, nNsVth = sdm_params(irradiance, temperature, model_params)
    current = float(pvlib.pvsystem.i_from_v(voltage, IL, I0, Rs, Rsh, nNsVth))
    return max(0.0, current) if np.isfinite(current) else 0.0


def power_at_voltage(voltage, irradiance, temperature, model_params):
    """Model power [W] at the measured operating voltage.

    The panel is not always at its MPP (fixed load, sweep, ...), so the
    measured power must be compared with the model at the same voltage.
    """
    return max(0.0, voltage) * current_at_voltage(
        voltage, irradiance, temperature, model_params
    )


def iv_curve(irradiance, temperature, model_params, points=100):
    """Model I-V curve: returns (voltage, current) numpy arrays."""
    mpp = solve_mpp(irradiance, temperature, model_params)
    if mpp["v_oc"] <= 0:
        return np.zeros(points), np.zeros(points)

    IL, I0, Rs, Rsh, nNsVth = sdm_params(irradiance, temperature, model_params)
    voltage = np.linspace(0.0, mpp["v_oc"], points)
    current = pvlib.pvsystem.i_from_v(voltage, IL, I0, Rs, Rsh, nNsVth)
    return voltage, np.clip(np.asarray(current, dtype=float), 0.0, None)


def operating_point_with_load(resistance_ohm, irradiance, temperature,
                              model_params, current_scale=1.0):
    """Operating point (V, I) of the panel connected to a resistive load.

    current_scale < 1 reduces the photocurrent (used to simulate soiling or
    shading in the test-data generator).
    """
    if resistance_ohm <= 0:
        raise ValueError("Load resistance must be positive")
    _validate(irradiance, temperature)

    if irradiance <= 1e-6 or current_scale <= 0:
        return 0.0, 0.0

    IL, I0, Rs, Rsh, nNsVth = sdm_params(irradiance, temperature, model_params)
    IL = IL * current_scale

    v_oc = float(pvlib.pvsystem.v_from_i(0.0, IL, I0, Rs, Rsh, nNsVth))
    if not np.isfinite(v_oc) or v_oc <= 0:
        return 0.0, 0.0

    def mismatch(v):
        return float(pvlib.pvsystem.i_from_v(v, IL, I0, Rs, Rsh, nNsVth)) - v / resistance_ohm

    voltage = brentq(mismatch, 0.0, v_oc)
    return float(voltage), float(voltage / resistance_ohm)
