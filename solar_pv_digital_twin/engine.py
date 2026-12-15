"""Twin engine: turns one raw measurement into model output + status.

The engine does not know where measurements come from (CSV replay,
MQTT from the ESP32, ...). Every data source feeds ``TwinEngine.process``.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from . import config, sensors
from .contract import Measurement
from .fault_detection import FAULT, FaultDetector
from .performance import calculate_pr
from .pv_model import power_at_voltage, solve_mpp


@dataclass
class DailyAccumulator:
    day: date
    energy_measured_wh: float = 0.0
    energy_expected_wh: float = 0.0
    irradiation_wh_m2: float = 0.0
    samples: int = 0
    fault_samples: int = 0
    last_ts: Optional[datetime] = None
    _last: Optional[tuple] = field(default=None, repr=False)

    def add(self, ts, p_meas, p_exp, g, is_fault):
        hours = ts.hour + ts.minute / 60 + ts.second / 3600
        self.last_ts = ts
        if self._last is not None:
            h0, p0, e0, g0 = self._last
            dt = hours - h0
            if dt > 0:
                self.energy_measured_wh += (p0 + p_meas) / 2 * dt
                self.energy_expected_wh += (e0 + p_exp) / 2 * dt
                self.irradiation_wh_m2 += (g0 + g) / 2 * dt
        self._last = (hours, p_meas, p_exp, g)
        self.samples += 1
        self.fault_samples += int(is_fault)

    def summary(self, rated_power_w):
        irradiation_kwh = self.irradiation_wh_m2 / 1000
        pr = exp_pr = None
        if irradiation_kwh > 0:
            pr = calculate_pr(self.energy_measured_wh / 1000, rated_power_w, irradiation_kwh)
            exp_pr = calculate_pr(self.energy_expected_wh / 1000, rated_power_w, irradiation_kwh)
        return {
            "date": self.day.isoformat(),
            "ts": None if self.last_ts is None else self.last_ts.isoformat(),
            "ts_unix_ms": None if self.last_ts is None else unix_ms(self.last_ts),
            "energy_measured_wh": round(self.energy_measured_wh, 3),
            "energy_expected_wh": round(self.energy_expected_wh, 3),
            "irradiation_kwh_m2": round(irradiation_kwh, 4),
            "performance_ratio_pct": None if pr is None else round(pr, 2),
            "expected_pr_pct": None if exp_pr is None else round(exp_pr, 2),
            "energy_loss_vs_mpp_pct": (
                round((1 - self.energy_measured_wh / self.energy_expected_wh) * 100, 2)
                if self.energy_expected_wh > 0 else None
            ),
            "samples": self.samples,
            "fault_samples": self.fault_samples,
        }


class TwinEngine:

    def __init__(self, model_params=None, rated_power_w=None, detector=None):
        self.model_params = model_params or config.MODEL_PARAMS
        self.rated_power_w = rated_power_w or config.PANEL_RATED_POWER_W
        self.detector = detector or FaultDetector()
        self._day: Optional[DailyAccumulator] = None
        self.completed_days = []

    def process(self, m: Measurement) -> dict:
        """Run the twin for one measurement and return the result record.

        If the measurement starts a new day, the previous day's summary is
        stored in ``completed_days`` and returned under ``"day_closed"``.
        """
        g = m.g if m.g is not None else sensors.light_to_irradiance(m.light_mv)
        t_cell = sensors.back_to_cell_temperature(m.t_back, g)

        mpp = solve_mpp(g, t_cell, self.model_params)
        p_expected_op = power_at_voltage(m.v, g, t_cell, self.model_params)
        p_meas = m.power

        day_closed = None
        if self._day is None or self._day.day != m.ts.date():
            if self._day is not None:
                day_closed = self._day.summary(self.rated_power_w)
                self.completed_days.append(day_closed)
            self._day = DailyAccumulator(day=m.ts.date())
            self.detector.reset()

        state = self.detector.update(p_expected_op, p_meas, g)

        self._day.add(m.ts, p_meas, mpp["p_mp"], g, state["status"] == FAULT)

        result = {
            "ts": m.ts.isoformat(),
            "ts_unix_ms": unix_ms(m.ts),
            "v": round(m.v, 3),
            "i": round(m.i, 4),
            "p_measured_w": round(p_meas, 3),
            "irradiance_w_m2": round(g, 1),
            "t_back_c": round(m.t_back, 2),
            "t_cell_c": round(t_cell, 2),
            "p_expected_w": round(p_expected_op, 3),
            "p_mpp_w": round(mpp["p_mp"], 3),
            "v_mp": round(mpp["v_mp"], 3),
            "i_mp": round(mpp["i_mp"], 4),
            "deviation_pct": _round(state["deviation"]),
            "deviation_avg_pct": _round(state["deviation_avg"]),
            "status": state["status"],
            "fault_type": state["fault_type"],
            "status_changed": state["status_changed"],
        }
        if day_closed is not None:
            result["day_closed"] = day_closed
        return result

    def daily_summary(self):
        """Summary of the day currently being accumulated."""
        return None if self._day is None else self._day.summary(self.rated_power_w)


def unix_ms(ts: datetime) -> int:
    """Epoch milliseconds. Naive timestamps are taken as this machine's local time."""
    return int(ts.timestamp() * 1000)


def _round(value, digits=2):
    return None if value is None else round(value, digits)
