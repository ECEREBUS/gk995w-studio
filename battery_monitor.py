# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Strictly read-only battery status & percentage discovery for GK-995W Studio.

- Bluetooth mode: Queries Windows PnP DEVPKEY_Bluetooth_Battery
  ({104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2) via PowerShell without a console window.
- Wired USB-C / 2.4GHz Dongle mode: Does NOT send any unverified HID probes;
  returns honest status ("CHARGING" / "N/A (2.4G)") with Fn battery LED hint.
"""

from __future__ import annotations

from dataclasses import dataclass
import subprocess
import sys


CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
BT_BATTERY_KEY = "{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2"


@dataclass(frozen=True)
class BatteryStatus:
    percent: int | None
    label: str
    hint: str
    state: str  # "charging" | "normal" | "low" | "critical" | "unavailable"


def read_bluetooth_battery() -> int | None:
    """Read native Windows Bluetooth battery percentage (0-100) if available."""
    ps_script = (
        "$devs = Get-PnpDevice -ErrorAction SilentlyContinue | "
        "Where-Object { $_.FriendlyName -match 'GK-995|GK995|Xtrike' }; "
        "$ordered = $devs | Sort-Object { $_.Status -ne 'OK' }; "
        "foreach ($d in $ordered) { "
        f"$p = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName '{BT_BATTERY_KEY}' -ErrorAction SilentlyContinue; "
        "if ($p -and $null -ne $p.Data) { Write-Output $p.Data; break } "
        "}"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=CREATE_NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        if not out:
            return None
        val = int(out.splitlines()[0].strip())
        if 0 <= val <= 100:
            return val
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def get_battery_status(conn_mode: str) -> BatteryStatus:
    """Return read-only BatteryStatus for the given connection mode."""
    if conn_mode == "wired":
        return BatteryStatus(
            percent=None,
            label="CHARGING",
            hint="USB-C power • Fn LEDs",
            state="charging",
        )
    if conn_mode == "dongle_os":
        return BatteryStatus(
            percent=None,
            label="N/A (2.4G)",
            hint="Use Fn battery check LEDs",
            state="unavailable",
        )

    pct = read_bluetooth_battery()
    if pct is not None:
        if pct < 15:
            state = "critical"
        elif pct < 30:
            state = "low"
        else:
            state = "normal"
        return BatteryStatus(
            percent=pct,
            label=f"{pct}%",
            hint="Windows Bluetooth Battery",
            state=state,
        )

    return BatteryStatus(
        percent=None,
        label="BT (N/A)",
        hint="Use Fn battery check LEDs",
        state="unavailable",
    )
