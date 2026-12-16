import json

import pytest

from solar_pv_digital_twin import config
from solar_pv_digital_twin.contract import Measurement
from solar_pv_digital_twin.engine import TwinEngine
from solar_pv_digital_twin.fault_detection import FAULT, NORMAL, FaultDetector, detect_fault
from solar_pv_digital_twin.mqtt_twin import TwinService
from solar_pv_digital_twin.performance import calculate_energy, calculate_pr
from solar_pv_digital_twin.pv_model import (
    calculate_pv_power, operating_point_with_load, power_at_voltage, solve_mpp,
)
from solar_pv_digital_twin.simulation import simulate_measurements

P = config.MODEL_PARAMS


def test_power_at_mpp_voltage_matches_pmp():
    mpp = solve_mpp(800, 40, P)
    assert power_at_voltage(mpp["v_mp"], 800, 40, P) == pytest.approx(mpp["p_mp"], rel=1e-4)


def test_zero_irradiance_gives_zero_power():
    assert calculate_pv_power(0, 25, P) == 0.0


def test_operating_point_lies_on_load_line():
    v, i = operating_point_with_load(10.0, 800, 40, P)
    assert i == pytest.approx(v / 10.0)
    assert v * i <= solve_mpp(800, 40, P)["p_mp"] + 1e-6


def test_detect_fault_threshold():
    assert detect_fault(100, 90)["status"] == NORMAL
    assert detect_fault(100, 80)["status"] == FAULT


def test_detector_needs_persistence():
    det = FaultDetector(window=1, persistence=3)
    states = [det.update(100, 70, 800)["status"] for _ in range(3)]
    assert states == ["WARNING", "WARNING", FAULT]


def test_detector_ignores_low_irradiance():
    det = FaultDetector(window=1, persistence=1)
    assert det.update(5, 0, 50)["status"] == "LOW IRRADIANCE"


def test_energy_and_pr():
    assert calculate_energy([0, 1, 2], [1000, 1000, 1000]) == pytest.approx(2.0)
    assert calculate_pr(1.0, 1000, 1.0) == pytest.approx(100.0)


def test_contract_round_trip():
    m = Measurement.from_json('{"ts":"2026-12-15T12:00:00","v":17.5,"i":1.1,"light_mv":2000,"t_back":40}')
    assert Measurement.from_json(m.to_json()) == m
    with pytest.raises(ValueError):
        Measurement.from_dict({"ts": "2026-12-15T12:00:00", "v": 1, "i": 1, "t_back": 20})


@pytest.mark.parametrize("scenario,expect_fault,fault_type", [
    ("normal", False, None),
    ("soiling", True, "SOILING"),
    ("shading", True, "SHADING"),
])
def test_scenarios(scenario, expect_fault, fault_type):
    engine = TwinEngine()
    df = simulate_measurements(scenario=scenario)
    results = [engine.process(Measurement.from_dict(r)) for r in df.to_dict("records")]
    faults = [r for r in results if r["status"] == FAULT]
    assert bool(faults) == expect_fault
    if fault_type:
        assert faults[0]["fault_type"] == fault_type


def test_multi_day_closes_previous_day():
    engine = TwinEngine()
    df = simulate_measurements(days=2)
    results = [engine.process(Measurement.from_dict(r)) for r in df.to_dict("records")]
    assert sum("day_closed" in r for r in results) == 1
    assert engine.completed_days[0]["performance_ratio_pct"] > 0


def test_service_publishes_twin_and_alarm(tmp_path):
    service = TwinService(log_dir=tmp_path)
    payload = json.dumps({"ts": "2026-12-15T12:00:00", "v": 18.0, "i": 1.0,
                          "light_mv": 2000, "t_back": 40})
    out = dict((t, p) for t, p, _ in service.handle("pv/panel1/telemetry", payload))
    assert "pv/panel1/twin" in out and "pv/panel1/alarm" in out and "pv/panel1/daily" in out
    assert (tmp_path / "panel1_twin_log.csv").exists()
    assert service.handle("pv/panel1/telemetry", b"not json") == []


def test_mtm20_model_matches_label():
    stc = solve_mpp(1000, 25, P)
    label = config.PANEL_LABEL
    assert stc["i_sc"] == pytest.approx(label["i_sc"], rel=0.005)
    assert stc["v_oc"] == pytest.approx(label["v_oc"], rel=0.005)
    assert stc["p_mp"] == pytest.approx(label["p_max"], rel=label["power_tolerance_pct"] / 100)


def test_firmware_payload_matches_contract():
    """The ESP32 telemetry format string must produce a valid contract message."""
    import re
    from pathlib import Path

    ino = Path(__file__).parents[1] / "firmware" / "esp32_pv_node" / "esp32_pv_node.ino"
    source = ino.read_text(encoding="utf-8")
    fmt = re.search(r'"(\{\\"ts\\":.*?)",\s*\n\s*ts,', source).group(1)
    fmt = fmt.encode().decode("unicode_escape")   # \" -> "
    payload = fmt % ("2026-12-16T12:00:00", 17.912, 1.0512, 2410.0, 41.25)

    m = Measurement.from_json(payload)
    assert m.v == pytest.approx(17.912)
    assert m.i == pytest.approx(1.0512)
    assert m.light_mv == pytest.approx(2410.0)
    assert m.t_back == pytest.approx(41.25)

    result = TwinEngine().process(m)
    assert result["status"] in ("NORMAL", "WARNING", "FAULT")

