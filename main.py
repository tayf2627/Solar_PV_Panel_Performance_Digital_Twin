
import matplotlib.pyplot as plt

from .config import (
    MODEL_NAME,
    MODEL_PARAMS,
    PANEL_RATED_POWER_W,
    FAULT_THRESHOLD,
    DEFAULT_LOSS_FACTOR
)

from .simulation import simulate_daily_data

from .performance import (
    calculate_energy,
    calculate_irradiation,
    calculate_pr,
    detect_fault
)


def run_digital_twin():

    print("=" * 50)
    print("SOLAR PV PERFORMANCE DIGITAL TWIN")
    print("=" * 50)

    # 1. Generate daily simulation data
    daily_data = simulate_daily_data(
        model_params=MODEL_PARAMS,
        loss_factor=DEFAULT_LOSS_FACTOR
    )

    # 2. Extract measurements
    time_hours = daily_data["Time_h"]

    expected_power = daily_data["Expected_Power_W"]

    actual_power = daily_data["Actual_Power_W"]

    irradiance = daily_data["Irradiance_W_m2"]

    # 3. Calculate energy
    expected_energy = calculate_energy(
        time_hours,
        expected_power
    )

    actual_energy = calculate_energy(
        time_hours,
        actual_power
    )

    # 4. Calculate daily irradiation
    daily_irradiation = calculate_irradiation(
        time_hours,
        irradiance
    )

    # 5. Calculate Performance Ratio
    expected_pr = calculate_pr(
        expected_energy,
        PANEL_RATED_POWER_W,
        daily_irradiation
    )

    actual_pr = calculate_pr(
        actual_energy,
        PANEL_RATED_POWER_W,
        daily_irradiation
    )

    # 6. Test fault detection at peak irradiance
    peak_index = irradiance.idxmax()

    peak_expected = float(
        expected_power.iloc[peak_index]
    )

    peak_actual = float(
        actual_power.iloc[peak_index]
    )

    monitoring_result = detect_fault(
        expected_power=peak_expected,
        actual_power=peak_actual,
        threshold=FAULT_THRESHOLD
    )

    # 7. Separate injected fault test (20% loss)
    injected_fault_power = peak_expected * 0.80

    fault_test_result = detect_fault(
        expected_power=peak_expected,
        actual_power=injected_fault_power,
        threshold=FAULT_THRESHOLD
    )

    # 8. Print daily report
    print("\nDAILY PERFORMANCE REPORT")
    print("-" * 35)

    print(f"Panel Model: {MODEL_NAME}")

    print(
        f"Expected Energy: {expected_energy:.3f} kWh"
    )

    print(
        f"Actual Energy: {actual_energy:.3f} kWh"
    )

    print(
        f"Daily Irradiation: {daily_irradiation:.3f} kWh/m2"
    )

    print(
        f"Expected PR: {expected_pr:.2f}%"
    )

    print(
        f"Actual PR: {actual_pr:.2f}%"
    )

    print("\nLIVE PERFORMANCE STATUS")
    print("-" * 35)

    print(
        f"Peak Expected Power: {peak_expected:.2f} W"
    )

    print(
        f"Peak Simulated Actual Power: {peak_actual:.2f} W"
    )

    print(
        f"Deviation: {monitoring_result['deviation']:.2f}%"
    )

    print(
        f"Status: {monitoring_result['status']}"
    )

    print("\nINJECTED FAULT TEST")
    print("-" * 35)

    print(
        f"Simulated Fault Deviation: "
        f"{fault_test_result['deviation']:.2f}%"
    )

    print(
        f"Fault Status: {fault_test_result['status']}"
    )

    # 9. Plot daily power
    plt.figure(figsize=(11, 5))

    plt.plot(
        time_hours,
        expected_power,
        label="Expected Power",
        linewidth=2
    )

    plt.plot(
        time_hours,
        actual_power,
        label="Simulated Actual Power",
        linewidth=2
    )

    plt.xlabel("Time (Hours)")
    plt.ylabel("Power (W)")

    plt.title("Solar PV Daily Performance")

    plt.legend()
    plt.grid(True, alpha=0.3)

    plt.tight_layout()

    plt.savefig(
        "solar_pv_digital_twin/daily_performance.png",
        dpi=150
    )

    plt.close()

    # 10. Save daily simulation measurements
    daily_data.to_csv(
        "solar_pv_digital_twin/daily_measurements.csv",
        index=False
    )

    print("\nFiles generated successfully:")
    print("- daily_performance.png")
    print("- daily_measurements.csv")

    return daily_data


if __name__ == "__main__":

    run_digital_twin()
