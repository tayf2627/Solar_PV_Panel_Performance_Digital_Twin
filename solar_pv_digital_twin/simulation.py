"""Synthetic measurement generator (stand-in for the ESP32 until the
hardware is ready).

It produces raw readings in the same format the ESP32 will send
(see contract.py): the panel is connected to a fixed resistive load,
and soiling / shading are injected by reducing the photocurrent the
panel sees, while the light sensor still sees the full irradiance.

Usage:
    python -m solar_pv_digital_twin.simulation --scenario shading --out data/shading_day.csv
"""

import argparse
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from . import config, sensors
from .contract import CSV_COLUMNS
from .pv_model import operating_point_with_load, solve_mpp

SCENARIOS = ("normal", "soiling", "shading", "mixed")


def default_load_resistance(model_params=config.MODEL_PARAMS):
    """Resistance that puts the panel at its MPP under STC [ohm]."""
    mpp = solve_mpp(1000.0, 25.0, model_params)
    return mpp["v_mp"] / mpp["i_mp"]


def current_scale_for(scenario, hour, soiling_loss=0.20, shading_loss=0.50,
                      shading_window=(12.5, 13.5)):
    """Fraction of the photocurrent that reaches the panel at a given hour."""
    scale = 1.0
    if scenario in ("soiling", "mixed"):
        scale *= 1 - soiling_loss
    if scenario in ("shading", "mixed") and shading_window[0] <= hour < shading_window[1]:
        scale *= 1 - shading_loss
    return scale


def simulate_measurements(
    model_params=config.MODEL_PARAMS,
    scenario="normal",
    start_date="2026-12-15",
    days=1,
    loss_factor=config.DEFAULT_LOSS_FACTOR,
    irradiance_peak=900.0,
    start_hour=6,
    end_hour=18,
    interval_minutes=5,
    ambient_temperature=22.0,
    temperature_rise=25.0,
    load_resistance=None,
    noise=True,
    seed=42,
):
    """Return a DataFrame with the contract columns (ts, v, i, light_mv, t_back)."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}', choose from {SCENARIOS}")
    if not 0 <= loss_factor < 1:
        raise ValueError("Loss factor must be between 0 and 1")
    if irradiance_peak <= 0:
        raise ValueError("Irradiance peak must be positive")
    if interval_minutes <= 0 or end_hour <= start_hour:
        raise ValueError("Invalid simulation time settings")
    if days < 1:
        raise ValueError("Days must be >= 1")

    rng = np.random.default_rng(seed)
    resistance = load_resistance or default_load_resistance(model_params)
    first_day = datetime.fromisoformat(start_date)
    steps = int((end_hour - start_hour) * 60 / interval_minutes)

    rows = []
    for d in range(days):
        day_start = first_day + timedelta(days=d, hours=start_hour)
        for k in range(steps + 1):
            ts = day_start + timedelta(minutes=k * interval_minutes)
            hour = ts.hour + ts.minute / 60
            shape = max(0.0, np.sin(np.pi * (hour - start_hour) / (end_hour - start_hour)))

            g = irradiance_peak * shape ** 1.4
            t_cell = ambient_temperature + temperature_rise * g / 1000

            scale = (1 - loss_factor) * current_scale_for(scenario, hour)
            v, i = operating_point_with_load(resistance, g, t_cell, model_params, scale)

            light_mv = sensors.irradiance_to_light(g)
            t_back = sensors.cell_to_back_temperature(t_cell, g)

            if noise:
                v += rng.normal(0, 0.05)
                i += rng.normal(0, 0.01)
                light_mv *= 1 + rng.normal(0, 0.01)
                t_back += rng.normal(0, 0.1)

            rows.append({
                "ts": ts.isoformat(),
                "v": round(max(0.0, v), 3),
                "i": round(max(0.0, i), 4),
                "light_mv": round(max(0.0, light_mv), 1),
                "t_back": round(t_back, 2),
            })

    return pd.DataFrame(rows, columns=CSV_COLUMNS)


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic PV measurements")
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--start-date", default="2026-12-15")
    parser.add_argument("--days", type=int, default=1)
    parser.add_argument("--interval", type=int, default=5, help="minutes")
    parser.add_argument("--no-noise", action="store_true")
    parser.add_argument("--out", required=True, help="output CSV path")
    args = parser.parse_args()

    df = simulate_measurements(
        scenario=args.scenario,
        start_date=args.start_date,
        days=args.days,
        interval_minutes=args.interval,
        noise=not args.no_noise,
    )
    df.to_csv(args.out, index=False)
    print(f"Wrote {len(df)} rows ({args.scenario}) to {args.out}")


if __name__ == "__main__":
    main()
