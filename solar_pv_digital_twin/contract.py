"""Data contract shared by the ESP32 firmware, the CSV files and the twin.

One measurement = one row in the CSV = one MQTT message on
``pv/<panel_id>/telemetry``:

    {
      "ts": "2026-12-15T12:00:00",   # ISO-8601 timestamp (local time)
      "v": 17.92,                    # panel voltage [V]
      "i": 1.05,                     # panel current [A]
      "light_mv": 2410.0,            # TEMT6000 output [mV]
      "t_back": 41.3                 # DS18B20 back-of-module temperature [C]
    }

``"g"`` (irradiance in W/m2) may be sent instead of ``"light_mv"`` if the
irradiance is already converted on the ESP32. If both are present, ``g`` wins.
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

import numpy as np

CSV_COLUMNS = ["ts", "v", "i", "light_mv", "t_back"]


@dataclass
class Measurement:
    ts: datetime
    v: float
    i: float
    t_back: float
    light_mv: Optional[float] = None
    g: Optional[float] = None

    @property
    def power(self) -> float:
        return self.v * self.i

    @classmethod
    def from_dict(cls, data: dict) -> "Measurement":
        missing = [k for k in ("ts", "v", "i", "t_back") if _is_missing(data.get(k))]
        if missing:
            raise ValueError(f"Missing fields: {', '.join(missing)}")

        light_mv = _optional_float(data.get("light_mv"))
        g = _optional_float(data.get("g"))
        if light_mv is None and g is None:
            raise ValueError("Either 'light_mv' or 'g' is required")

        ts = data["ts"]
        if not isinstance(ts, datetime):
            ts = datetime.fromisoformat(str(ts))

        m = cls(
            ts=ts,
            v=float(data["v"]),
            i=float(data["i"]),
            t_back=float(data["t_back"]),
            light_mv=light_mv,
            g=g,
        )
        if not all(np.isfinite([m.v, m.i, m.t_back])):
            raise ValueError("Non-finite measurement")
        if m.v < 0:
            raise ValueError("Voltage cannot be negative")
        # Small negative currents are sensor offset noise (ACS712), clamp them
        m.i = max(0.0, m.i)
        return m

    @classmethod
    def from_json(cls, payload) -> "Measurement":
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode("utf-8")
        return cls.from_dict(json.loads(payload))

    def to_dict(self) -> dict:
        data = asdict(self)
        data["ts"] = self.ts.isoformat()
        return {k: v for k, v in data.items() if v is not None}

    def to_json(self) -> str:
        return json.dumps(self.to_dict())


def _is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and np.isnan(value))


def _optional_float(value):
    return None if _is_missing(value) or value == "" else float(value)
