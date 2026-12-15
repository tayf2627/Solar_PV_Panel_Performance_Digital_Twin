"""Measurement sources. Each source yields contract.Measurement objects."""

import time
from typing import Iterator

import pandas as pd

from .contract import Measurement


def read_csv(path) -> Iterator[Measurement]:
    """Yield measurements from a CSV file that follows the data contract.

    Invalid rows are skipped with a warning instead of stopping the run.
    """
    df = pd.read_csv(path)
    for line, row in enumerate(df.to_dict("records"), start=2):
        try:
            yield Measurement.from_dict(row)
        except (ValueError, TypeError) as exc:
            print(f"[csv] skipping line {line}: {exc}")


def replay(measurements, speed=0.0, interval_s=None) -> Iterator[Measurement]:
    """Pace an iterable of measurements in (accelerated) real time.

    speed      : 60 means one minute of data per second, 0 means no delay.
    interval_s : fixed delay between messages (overrides speed).
    """
    previous = None
    for m in measurements:
        if interval_s is not None:
            if previous is not None:
                time.sleep(interval_s)
        elif speed > 0 and previous is not None:
            gap = (m.ts - previous.ts).total_seconds() / speed
            if gap > 0:
                time.sleep(gap)
        previous = m
        yield m
