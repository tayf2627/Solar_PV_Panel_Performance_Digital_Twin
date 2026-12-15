"""Offline twin run: process a measurement CSV and produce the report.

Usage:
    python -m solar_pv_digital_twin.main --csv data/shading_day.csv
    python -m solar_pv_digital_twin.main --csv data/normal_day.csv --iv-csv data/iv_sweep.csv

Outputs (in output/<csv name>/):
    twin_results.csv           one row per measurement (model, deviation, status)
    daily_summary.csv          energy yield, irradiation, PR per day
    measured_vs_expected.png   measured vs expected power + fault shading
    deviation.png              deviation vs the alarm threshold
    iv_curve.png               model I-V / P-V curve at peak irradiance
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import config
from .engine import TwinEngine
from .fault_detection import FAULT
from .pv_model import iv_curve
from .sources import read_csv


def run_digital_twin(csv_path, output_dir=None, iv_csv=None):
    csv_path = Path(csv_path)
    output_dir = Path(output_dir or Path("output") / csv_path.stem)
    output_dir.mkdir(parents=True, exist_ok=True)

    engine = TwinEngine()
    results = [engine.process(m) for m in read_csv(csv_path)]
    if not results:
        raise ValueError(f"No valid measurements in {csv_path}")

    df = pd.DataFrame([{k: v for k, v in r.items() if k != "day_closed"} for r in results])
    df["ts"] = pd.to_datetime(df["ts"])
    days = engine.completed_days + [engine.daily_summary()]
    daily = pd.DataFrame(days)

    df.to_csv(output_dir / "twin_results.csv", index=False)
    daily.to_csv(output_dir / "daily_summary.csv", index=False)

    _print_report(df, daily)
    _plot_power(df, output_dir / "measured_vs_expected.png")
    _plot_deviation(df, output_dir / "deviation.png")
    _plot_iv(df, output_dir / "iv_curve.png", iv_csv)

    print(f"\nFiles written to {output_dir}/")
    return df, daily


def _print_report(df, daily):
    print("=" * 55)
    print("SOLAR PV PERFORMANCE DIGITAL TWIN")
    print("=" * 55)
    print(f"Panel model: {config.MODEL_NAME} ({config.PANEL_RATED_POWER_W:.0f} W)")

    for day in daily.to_dict("records"):
        print(f"\nDAILY REPORT {day['date']}")
        print("-" * 35)
        print(f"Measured energy : {day['energy_measured_wh']:.1f} Wh")
        print(f"Expected (MPP)  : {day['energy_expected_wh']:.1f} Wh")
        print(f"Irradiation     : {day['irradiation_kwh_m2']:.3f} kWh/m2")
        print(f"Performance ratio: {day['performance_ratio_pct']} %")
        print(f"Fault samples   : {day['fault_samples']} / {day['samples']}")

    events = df[df["status_changed"]]
    print("\nSTATUS EVENTS")
    print("-" * 35)
    for e in events.itertuples():
        extra = f" ({e.fault_type})" if isinstance(e.fault_type, str) else ""
        dev = "" if pd.isna(e.deviation_avg_pct) else f"  avg deviation {e.deviation_avg_pct:.1f}%"
        print(f"{e.ts:%Y-%m-%d %H:%M}  {e.status}{extra}{dev}")


def _shade_faults(ax, df):
    fault = df["status"] == FAULT
    if not fault.any():
        return
    ax.fill_between(df["ts"], 0, 1, where=fault, transform=ax.get_xaxis_transform(),
                    color="tab:red", alpha=0.12, label="Fault alarm")


def _plot_power(df, path):
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(df["ts"], df["p_expected_w"], label="Expected power (model @ measured V)", lw=2)
    ax.plot(df["ts"], df["p_measured_w"], label="Measured power", lw=2)
    ax.plot(df["ts"], df["p_mpp_w"], label="Expected power at MPP", lw=1, ls="--", color="grey")
    _shade_faults(ax, df)
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (W)")
    ax.set_title("Measured vs expected power")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_deviation(df, path):
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(df["ts"], df["deviation_pct"], label="Deviation", alpha=0.5)
    ax.plot(df["ts"], df["deviation_avg_pct"], label="Smoothed deviation", lw=2)
    ax.axhline(config.FAULT_THRESHOLD, color="tab:red", ls="--",
               label=f"Threshold {config.FAULT_THRESHOLD:.0f}%")
    _shade_faults(ax, df)
    ax.set_xlabel("Time")
    ax.set_ylabel("Deviation (%)")
    ax.set_title("Power deviation (measured vs model)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_iv(df, path, iv_csv=None):
    peak = df.loc[df["irradiance_w_m2"].idxmax()]
    g, t = peak["irradiance_w_m2"], peak["t_cell_c"]
    v, i = iv_curve(g, t, config.MODEL_PARAMS)

    fig, ax_i = plt.subplots(figsize=(8, 5))
    ax_p = ax_i.twinx()
    ax_i.plot(v, i, lw=2, label="Model I-V")
    ax_p.plot(v, v * i, lw=1.5, ls="--", color="tab:orange", label="Model P-V")
    ax_i.plot(peak["v"], peak["i"], "ko", label="Measured operating point")
    ax_i.plot(peak["v_mp"], peak["i_mp"], "r^", label="Model MPP")

    if iv_csv:
        sweep = pd.read_csv(iv_csv)
        ax_i.plot(sweep["v"], sweep["i"], ".", color="tab:green", label="Measured I-V sweep")

    ax_i.set_xlabel("Voltage (V)")
    ax_i.set_ylabel("Current (A)")
    ax_p.set_ylabel("Power (W)")
    ax_i.set_ylim(bottom=0)
    ax_p.set_ylim(bottom=0)
    ax_i.set_title(f"I-V curve at G={g:.0f} W/m2, Tcell={t:.1f} C ({peak['ts']:%H:%M})")
    lines = ax_i.get_legend_handles_labels()
    lines_p = ax_p.get_legend_handles_labels()
    ax_i.legend(lines[0] + lines_p[0], lines[1] + lines_p[1], loc="lower left")
    ax_i.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Run the PV digital twin on a CSV file")
    parser.add_argument("--csv", default="data/normal_day.csv", help="measurement CSV")
    parser.add_argument("--out", default=None, help="output folder")
    parser.add_argument("--iv-csv", default=None, help="optional measured I-V sweep (v,i)")
    args = parser.parse_args()
    run_digital_twin(args.csv, args.out, args.iv_csv)


if __name__ == "__main__":
    main()
