"""Deviation-based fault detection (soiling / shading).

deviation [%] = (P_expected - P_measured) / P_expected * 100

To avoid false alarms the detector:
  * skips samples with low irradiance,
  * smooths the deviation with a rolling window,
  * raises FAULT only after N consecutive smoothed samples above the threshold,
  * labels the fault SHADING when it starts with a sudden step,
    otherwise SOILING (gradual / uniform loss).
"""

from collections import deque

import numpy as np

from . import config

NO_BASELINE = "NO BASELINE"
LOW_IRRADIANCE = "LOW IRRADIANCE"
NORMAL = "NORMAL"
WARNING = "WARNING"
FAULT = "FAULT"


def detect_fault(expected_power, actual_power, threshold=config.FAULT_THRESHOLD):
    """Instantaneous check for a single sample (no smoothing)."""
    if not np.isfinite(expected_power) or expected_power < 0:
        raise ValueError("Invalid expected power")
    if not np.isfinite(actual_power) or actual_power < 0:
        raise ValueError("Invalid actual power")

    if expected_power <= 1e-6:
        return {"deviation": None, "status": NO_BASELINE}

    deviation = (expected_power - actual_power) / expected_power * 100
    return {
        "deviation": float(deviation),
        "status": FAULT if deviation > threshold else NORMAL,
    }


class FaultDetector:

    def __init__(self,
                 threshold=config.FAULT_THRESHOLD,
                 min_irradiance=config.MIN_IRRADIANCE_W_M2,
                 window=config.FAULT_WINDOW_SAMPLES,
                 persistence=config.FAULT_PERSISTENCE_SAMPLES,
                 shading_step=config.SHADING_STEP_THRESHOLD):
        if window < 1 or persistence < 1:
            raise ValueError("Window and persistence must be >= 1")
        self.threshold = threshold
        self.min_irradiance = min_irradiance
        self.persistence = persistence
        self.shading_step = shading_step
        self._window = deque(maxlen=window)
        self._recent_raw = deque(maxlen=window + persistence)
        self._above_count = 0
        self.status = None  # first sample always reports a status change
        self.fault_type = None

    def reset(self):
        self.__init__(self.threshold, self.min_irradiance, self._window.maxlen,
                      self.persistence, self.shading_step)

    def update(self, expected_power, measured_power, irradiance):
        """Process one sample. Returns a dict describing the current state."""
        previous_status = self.status

        if irradiance < self.min_irradiance or expected_power <= 1e-6:
            # Not enough light to judge: keep an active fault latched,
            # otherwise report low irradiance.
            if self.status != FAULT:
                self.status = LOW_IRRADIANCE
                self._above_count = 0
            return self._result(None, None, previous_status)

        raw = detect_fault(expected_power, measured_power, self.threshold)["deviation"]
        self._window.append(raw)
        self._recent_raw.append(raw)
        smoothed = float(np.mean(self._window))

        if smoothed > self.threshold:
            self._above_count += 1
            if self._above_count >= self.persistence:
                if self.status != FAULT:
                    self.fault_type = self._classify()
                self.status = FAULT
            else:
                self.status = WARNING
        else:
            self._above_count = 0
            self.status = NORMAL
            self.fault_type = None

        return self._result(raw, smoothed, previous_status)

    def _classify(self):
        steps = np.abs(np.diff(np.asarray(self._recent_raw)))
        if steps.size and steps.max() >= self.shading_step:
            return "SHADING"
        return "SOILING"

    def _result(self, raw, smoothed, previous_status):
        return {
            "deviation": raw,
            "deviation_avg": smoothed,
            "status": self.status,
            "fault_type": self.fault_type,
            "status_changed": self.status != previous_status,
        }
