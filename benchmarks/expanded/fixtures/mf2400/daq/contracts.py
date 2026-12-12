from dataclasses import dataclass
from typing import Protocol


class DeviceError(Exception):
    """Invalid, unavailable, or uncertain device state."""


class Link(Protocol):
    def write(self, frame: bytes) -> None:
        ...

    def read(self, limit: int, timeout: float) -> bytes:
        ...


@dataclass(frozen=True)
class Reading:
    mode: str
    signal: float
    temperature: float
    tick: int


@dataclass(frozen=True)
class Alarm:
    code: int
    severity: int
    arg: int
