"""Fit De Soto single-diode parameters from the panel label.

pvlib.ivtools.sdm.fit_desoto does not converge for the MTM 20W label: its
fill factor (0.78) cannot be reproduced exactly with a physical ideality
factor. This script fixes the diode ideality factor and shunt resistance at
physically typical values and solves IL, I0 and Rs so the model reproduces
Isc, Voc and Pmax exactly.

Usage:
    python -m solar_pv_digital_twin.fit_panel
    python -m solar_pv_digital_twin.fit_panel --n 1.05 --rsh 800
"""

import argparse

import numpy as np
import pvlib
from scipy.optimize import least_squares

from . import config
from .pv_model import solve_mpp

K_B = 1.380649e-23
Q = 1.602176634e-19


def fit_from_label(label, n=1.0, r_sh=600.0, alpha_sc_pct=0.05, temp_ref=25.0):
    """Return a MODEL_PARAMS dict for the given label values."""
    vt = K_B * (temp_ref + 273.15) / Q
    a_ref = n * label["cells_in_series"] * vt
    p_mp = label["v_mp"] * label["i_mp"]

    def residuals(x):
        il, ln_i0, r_s = x
        r = pvlib.pvsystem.singlediode(il, np.exp(ln_i0), r_s, r_sh, a_ref)
        return [(r["i_sc"] - label["i_sc"]) * 10, r["v_oc"] - label["v_oc"], r["p_mp"] - p_mp]

    sol = least_squares(residuals, [label["i_sc"], np.log(1e-10), 0.3],
                        bounds=([0.5 * label["i_sc"], -60, 0], [1.5 * label["i_sc"], -5, 10]),
                        xtol=1e-14, ftol=1e-14, max_nfev=5000)
    il, ln_i0, r_s = sol.x
    return {
        "alpha_sc": alpha_sc_pct / 100 * label["i_sc"],
        "a_ref": a_ref,
        "I_L_ref": il,
        "I_o_ref": float(np.exp(ln_i0)),
        "R_s": r_s,
        "R_sh_ref": r_sh,
        "EgRef": 1.121,
        "dEgdT": -0.0002677,
        "irrad_ref": 1000,
        "temp_ref": temp_ref,
    }


def report(params, label):
    stc = solve_mpp(1000, 25, params)
    hot = solve_mpp(1000, 35, params)
    print("Fitted parameters:")
    for key in ("alpha_sc", "a_ref", "I_L_ref", "I_o_ref", "R_s", "R_sh_ref"):
        print(f"  {key:9s} = {params[key]:.6g}")
    print("\nModel at STC vs label:")
    for key, name in (("p_mp", "p_max"), ("v_mp", "v_mp"), ("i_mp", "i_mp"),
                      ("v_oc", "v_oc"), ("i_sc", "i_sc")):
        err = (stc[key] / label[name] - 1) * 100
        print(f"  {key:5s} model {stc[key]:7.3f}   label {label[name]:7.3f}   ({err:+.2f} %)")
    print(f"\nVoc temp. coefficient : {(hot['v_oc'] / stc['v_oc'] - 1) * 10:+.3f} %/C")
    print(f"Pmax temp. coefficient: {(hot['p_mp'] / stc['p_mp'] - 1) * 10:+.3f} %/C")


def main():
    parser = argparse.ArgumentParser(description="Fit single-diode parameters from the label")
    parser.add_argument("--n", type=float, default=1.0, help="diode ideality factor")
    parser.add_argument("--rsh", type=float, default=600.0, help="shunt resistance [ohm]")
    parser.add_argument("--alpha-sc", type=float, default=0.05, help="Isc temp. coefficient [%%/C]")
    args = parser.parse_args()
    params = fit_from_label(config.PANEL_LABEL, args.n, args.rsh, args.alpha_sc)
    report(params, config.PANEL_LABEL)


if __name__ == "__main__":
    main()
