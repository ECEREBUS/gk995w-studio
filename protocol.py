# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
USB HID packet builders and response parser for the Xtrike Me GK-995W.

Targets VID 0x5566, PID 0x000A, Interface 2 (Usage Page 0xFF00, Report ID 0x00,
64-byte unnumbered I/O).

Strictly RGB lighting control and status query only — contains NO
firmware-flash, bootloader, DFU, ISP, IAP, or feature-report commands.
"""

from __future__ import annotations

from dataclasses import dataclass

VID = 0x5566
PID = 0x000A
TARGET_INTERFACE = 2
TARGET_USAGE_PAGE = 0xFF00

DONGLE_VID = 0xA8A6
DONGLE_PID = 0x3353
DONGLE_NAME_KEYWORDS = ("gk-995w-rf", "gk995w-rf")
BT_NAME_KEYWORDS = ("gk-995", "gk995", "995w", "xtrike")

MODES: list[tuple[int, str]] = [
    (0x00, "Wave Mode 1"),
    (0x01, "Wave Light"),
    (0x02, "Spectrum"),
    (0x03, "Wave Mode 2"),
    (0x04, "Mutant"),
    (0x05, "Breathe"),
    (0x06, "Fixed / Static"),
    (0x07, "Proliferate"),
    (0x08, "One Line Radial"),
    (0x09, "Shinning"),
    (0x0A, "Ring Running"),
    (0x0B, "Runners Lamp"),
]

MODE_NAME_BY_ID: dict[int, str] = dict(MODES)
# Only Fixed / Static (0x06) has no animation speed; all other modes support 1..5
FIXED_SPEED_MODES: set[int] = {0x06}


@dataclass(frozen=True)
class KeyboardState:
    """Parsed hardware lighting state returned by an AA 05 status response."""

    mode_id: int
    brightness: int
    speed: int
    auto_color: bool
    r: int
    g: int
    b: int
    raw_rx: bytes


def _pad64(prefix: list[int]) -> list[int]:
    return (prefix + [0x00] * 64)[:64]


def _clamp(val: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(val)))


def speed_to_hw(ui_speed: int, invert: bool = False) -> int:
    """Convert UI speed (1..5) to hardware speed byte (1..5)."""
    s = _clamp(ui_speed, 1, 5)
    return (6 - s) if invert else s


def speed_from_hw(hw_speed: int, invert: bool = False) -> int:
    """Convert hardware speed byte (1..5) to UI speed (1..5)."""
    s = _clamp(hw_speed, 1, 5)
    return (6 - s) if invert else s


def build_handshake_1() -> list[int]:
    """Build the 64-byte Handshake 1 packet (55 01 ...)."""
    return _pad64([0x55, 0x01])


def build_status_query() -> list[int]:
    """Build the 64-byte Handshake 2 / Status Query packet (55 05 00 20 20 ...)."""
    return _pad64([0x55, 0x05, 0x00, 0x20, 0x20])


def build_end_sequence() -> list[int]:
    """Build the 64-byte End Sequence packet (55 02 ...)."""
    return _pad64([0x55, 0x02])


def build_mode_command(
    mode_id: int,
    r: int,
    g: int,
    b: int,
    brightness: int = 255,
    speed: int = 1,
    auto_color: bool = False,
) -> list[int]:
    """Build the 64-byte lighting command packet (55 06 ...)."""
    mode = _clamp(mode_id, 0x00, 0x0B)
    bright = _clamp(brightness, 0, 255)
    spd = 1 if mode in FIXED_SPEED_MODES else _clamp(speed, 1, 5)

    payload = [0x00] * 64
    payload[0] = 0x55
    payload[1] = 0x06
    payload[2] = 0x00
    payload[4] = 0x20
    payload[10] = mode
    payload[11] = bright
    payload[12] = spd
    payload[13] = 0x00
    payload[14] = 0x01 if auto_color else 0x00
    payload[16] = _clamp(r, 0, 255)
    payload[17] = _clamp(g, 0, 255)
    payload[18] = _clamp(b, 0, 255)
    payload[3] = sum(payload[4:64]) & 0xFF
    return payload


def parse_status_response(resp: bytes | list[int]) -> KeyboardState | None:
    """Parse a 64-byte AA 05 status response into a KeyboardState."""
    if not resp or len(resp) < 19:
        return None
    if resp[0] != 0xAA or resp[1] != 0x05:
        return None

    return KeyboardState(
        mode_id=int(resp[10]),
        brightness=int(resp[11]),
        speed=_clamp(resp[12], 1, 5),
        auto_color=bool(resp[14]),
        r=int(resp[16]),
        g=int(resp[17]),
        b=int(resp[18]),
        raw_rx=bytes(resp),
    )
