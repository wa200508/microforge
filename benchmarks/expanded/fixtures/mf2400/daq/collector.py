"""Acquisition application entry point for a configured link."""
from dataclasses import asdict

from .mf2400 import Driver


def collect(link, count, *, mode="survey", calibration=False, timeout=0.2):
    if type(count) is not int or not 0 <= count <= 128:
        raise ValueError("invalid sample count")
    driver = Driver(link, timeout=timeout)
    driver.connect(mode)
    if calibration:
        driver.calibrate()
    readings = [asdict(driver.sample()) for _ in range(count)]
    return {"readings": readings, "alarms": [asdict(alarm) for alarm in driver.drain_alarms()]}
