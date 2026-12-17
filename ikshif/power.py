"""Power awareness.

A clinic box often shares a solar battery with lights and a vaccine fridge.
When it is running on battery and the charge is low, Ikshif switches to
eco mode: shorter drafts, so the processor spends less time at full load.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

SYSFS_POWER = Path("/sys/class/power_supply")


@dataclass(frozen=True)
class PowerState:
    source: str  # "battery", "mains" or "unknown"
    percent: int | None
    eco: bool

    def public(self) -> dict:
        return asdict(self)


def read_power(threshold: int, force_eco: bool = False, root: Path = SYSFS_POWER) -> PowerState:
    """Read the battery state from Linux sysfs. Machines without a battery report "unknown"."""
    percent: int | None = None
    on_battery = False
    on_mains = False
    try:
        supplies = sorted(root.iterdir()) if root.is_dir() else []
    except OSError:
        supplies = []
    for supply in supplies:
        kind = _read(supply / "type")
        if kind == "Battery":
            cap = _read(supply / "capacity")
            if cap and cap.isdigit():
                percent = int(cap)
            if _read(supply / "status") == "Discharging":
                on_battery = True
        elif kind == "Mains" and _read(supply / "online") == "1":
            on_mains = True

    source = (
        "battery" if on_battery else ("mains" if on_mains or percent is not None else "unknown")
    )
    low = on_battery and percent is not None and percent <= threshold
    return PowerState(source=source, percent=percent, eco=force_eco or low)


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""
