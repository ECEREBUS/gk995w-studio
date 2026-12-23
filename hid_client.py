# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Thread-safe hidapi client for Xtrike Me GK-995W supporting:
- Wired USB-C (VID 0x5566, PID 0x000A, Interface 2, Usage Page 0xFF00, 64-byte I/O)
- 2.4GHz Dongle (GK-995W-RF, VID 0xA8A6, PID 0x3353 — OS Mode, read-only detect)
- Bluetooth / OS Mode (graceful fallback when neither wired nor dongle is present)

Strictly keeps ONLY the verified 55 01 -> 55 05 -> 55 06 -> 55 02 protocol on
Wired Interface 2. Never writes or probes any bytes to the 2.4GHz dongle or BT.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Any

import hid

from protocol import (
    BT_NAME_KEYWORDS,
    DONGLE_NAME_KEYWORDS,
    DONGLE_PID,
    DONGLE_VID,
    PID,
    TARGET_INTERFACE,
    TARGET_USAGE_PAGE,
    VID,
    KeyboardState,
    build_end_sequence,
    build_handshake_1,
    build_mode_command,
    build_status_query,
    parse_status_response,
)

BUS_BLUETOOTH = getattr(hid, "HID_API_BUS_BLUETOOTH", 2)


@dataclass(frozen=True)
class ConnectionInfo:
    """Represents the active GK-995W connection mode."""

    mode: str  # "wired" | "dongle_os" | "bluetooth_os"
    rgb_supported: bool
    badge_text: str
    subtitle: str
    target_path: bytes | str | None


class GK995WClient:
    """Thread-safe HID client for detecting mode and controlling Wired RGB."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def detect_connection(
        self, devices: list[dict[str, Any]] | None = None
    ) -> ConnectionInfo:
        """Read-only scan of connected HID devices to determine active mode."""
        entries = hid.enumerate() if devices is None else devices

        # 1. Wired USB-C (0x5566:0x000A, Interface 2, Usage Page 0xFF00)
        for entry in entries:
            if (
                entry.get("vendor_id") == VID
                and entry.get("product_id") == PID
                and entry.get("interface_number") == TARGET_INTERFACE
                and entry.get("usage_page") == TARGET_USAGE_PAGE
            ):
                return ConnectionInfo(
                    mode="wired",
                    rgb_supported=True,
                    badge_text="● Wired USB-C (Full RGB)",
                    subtitle="0x5566:0x000A • IF2 (0xFF00 / 64B)",
                    target_path=entry.get("path"),
                )

        # 2. 2.4GHz Dongle (GK-995W-RF, 0xA8A6:0x3353 — no 0xFF00 interface)
        for entry in entries:
            vid = entry.get("vendor_id")
            pid = entry.get("product_id")
            prod = (entry.get("product_string") or "").lower()
            if (vid == DONGLE_VID and pid == DONGLE_PID) or any(
                kw in prod for kw in DONGLE_NAME_KEYWORDS
            ):
                return ConnectionInfo(
                    mode="dongle_os",
                    rgb_supported=False,
                    badge_text="● 2.4GHz (OS Mode – RGB wired-only)",
                    subtitle="GK-995W-RF (0xA8A6:0x3353) • OS Mode",
                    target_path=None,
                )

        # 3. Bluetooth / OS Mode fallback
        for entry in entries:
            bus = entry.get("bus_type")
            prod = (entry.get("product_string") or "").lower()
            if bus == BUS_BLUETOOTH and any(kw in prod for kw in BT_NAME_KEYWORDS):
                return ConnectionInfo(
                    mode="bluetooth_os",
                    rgb_supported=False,
                    badge_text="● Bluetooth / OS Mode",
                    subtitle="Bluetooth • OS Mode (Windows features active)",
                    target_path=None,
                )

        return ConnectionInfo(
            mode="bluetooth_os",
            rgb_supported=False,
            badge_text="● Bluetooth / OS Mode",
            subtitle="Bluetooth / OS Mode (Windows features active)",
            target_path=None,
        )

    def detect_connection_nonblocking(self) -> ConnectionInfo | None:
        """Non-blocking connection check; returns None if HID I/O is busy."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            return self.detect_connection()
        finally:
            self._lock.release()

    def _exchange(
        self,
        dev: hid.device,
        payload64: list[int],
        delay: float = 0.015,
        timeout_ms: int = 250,
    ) -> tuple[int, list[int]]:
        """Write Report ID 0x00 + 64-byte payload and read 64-byte response."""
        report = [0x00] + payload64
        written = dev.write(report)
        time.sleep(delay)
        resp = dev.read(64, timeout_ms=timeout_ms)
        return written, resp

    def query_status(
        self, blocking: bool = True
    ) -> tuple[bool, KeyboardState | None, str]:
        """Run read-only 55 01 -> 55 05 -> 55 02 sequence on Wired IF2."""
        acquired = self._lock.acquire(blocking=blocking)
        if not acquired:
            return False, None, "HID busy."
        try:
            conn = self.detect_connection()
            if not conn.rgb_supported or not conn.target_path:
                return False, None, f"{conn.badge_text} — hardware RGB requires Wired USB-C."

            dev = hid.device()
            try:
                dev.open_path(conn.target_path)
                self._exchange(dev, build_handshake_1())
                _, resp_info = self._exchange(dev, build_status_query())
                self._exchange(dev, build_end_sequence())
            except OSError as exc:
                return False, None, f"HID error during status query: {exc}"
            finally:
                dev.close()

            state = parse_status_response(resp_info)
            if state is None:
                return (
                    False,
                    None,
                    "Keyboard responded, but AA 05 status payload was missing/invalid.",
                )

            return True, state, "Status synced from keyboard (AA 05)."
        finally:
            self._lock.release()

    def apply_lighting(
        self,
        mode_id: int,
        r: int,
        g: int,
        b: int,
        brightness: int,
        speed: int,
        auto_color: bool,
        fast: bool = False,
    ) -> tuple[bool, str]:
        """Execute verified 4-step sequence: 55 01 -> 55 05 -> 55 06 -> 55 02."""
        delay = 0.006 if fast else 0.015
        timeout_ms = 100 if fast else 250

        with self._lock:
            conn = self.detect_connection()
            if not conn.rgb_supported or not conn.target_path:
                return False, f"{conn.badge_text} — hardware RGB requires Wired USB-C."

            cmd = build_mode_command(
                mode_id=mode_id,
                r=r,
                g=g,
                b=b,
                brightness=brightness,
                speed=speed,
                auto_color=auto_color,
            )

            dev = hid.device()
            try:
                dev.open_path(conn.target_path)
                self._exchange(dev, build_handshake_1(), delay=delay, timeout_ms=timeout_ms)
                self._exchange(dev, build_status_query(), delay=delay, timeout_ms=timeout_ms)
                written, _ = self._exchange(dev, cmd, delay=delay, timeout_ms=timeout_ms)
                self._exchange(dev, build_end_sequence(), delay=delay, timeout_ms=timeout_ms)
            except OSError as exc:
                return False, f"HID error applying lighting: {exc}"
            finally:
                dev.close()

            if written <= 0:
                return False, "HID write for 55 06 command failed (returned <= 0)."

            return (
                True,
                f"Applied mode 0x{mode_id:02X} | RGB({r}, {g}, {b}) | "
                f"Bright {brightness} | Speed {speed}",
            )
