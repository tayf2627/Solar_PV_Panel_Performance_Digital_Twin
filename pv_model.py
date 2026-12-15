
import numpy as np
import pvlib


def calculate_pv_power(irradiance, temperature, model_params):

    if not np.isfinite(irradiance) or irradiance < 0:
        raise ValueError("Invalid irradiance")

    if not np.isfinite(temperature):
        raise ValueError("Invalid temperature")

    if irradiance <= 1e-6:
        return 0.0

    # Calculate the five model parameters

    IL, I0, Rs, Rsh, a = pvlib.pvsystem.calcparams_desoto(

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
        temp_ref=model_params["temp_ref"]
    )

    # Solve the Single-Diode Model

    result = pvlib.pvsystem.singlediode(

        photocurrent=IL,
        saturation_current=I0,

        resistance_series=Rs,
        resistance_shunt=Rsh,

        nNsVth=a
    )

    power = float(result["p_mp"])

    if not np.isfinite(power):
        raise ValueError("Invalid PV model output")

    return max(0.0, power)
