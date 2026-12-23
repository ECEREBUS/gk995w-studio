# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Software-driven Reactive RGB Engine:
- Audio / Music Sync (pycaw)
- Screen / Ambient Sync (ImageGrab)
- CPU Temperature / Load Sync (WMI / psutil)

Uses ONLY the verified Interface 2 Static RGB packet (0x06) via GK995WClient.
"""

from __future__ import annotations

import threading
from typing import Callable

from PIL import ImageGrab

from extras_engine import read_cpu_temp_or_load
from hid_client import GK995WClient


def temp_to_rgb(temp_c: float) -> tuple[int, int, int]:
    """Map CPU temp (°C) smoothly from Green (<=45) -> Amber (65) -> ROG Red (>=80)."""
    t = max(45.0, min(80.0, float(temp_c)))
    if t <= 65.0:
        f = (t - 45.0) / 20.0
        r = int(16 + (245 - 16) * f)
        g = int(185 + (158 - 185) * f)
        b = int(129 + (11 - 129) * f)
    else:
        f = (t - 65.0) / 15.0
        r = int(245 + (255 - 245) * f)
        g = int(158 + (26 - 158) * f)
        b = int(11 + (45 - 11) * f)
    return r, g, b


class ReactiveEngine:
    """Runs throttled Audio, Ambient, or CPU Temp Sync on a daemon thread."""

    def __init__(self, client: GK995WClient) -> None:
        self.client = client
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self.mode: str = "off"  # "off" | "audio" | "ambient" | "cpu"
        self.audio_style: str = "Brightness Pulse"
        self.audio_sensitivity: float = 1.6
        self.base_rgb: tuple[int, int, int] = (255, 26, 45)

        self.ambient_smoothing: float = 0.45
        self.ambient_interval_ms: int = 180

        self.on_sample: Callable[[int, int, int, float], None] | None = None
        self.on_cpu_reading: Callable[[str], None] | None = None
        self.on_error: Callable[[str], None] | None = None

    def start(self, mode: str) -> None:
        self.stop()
        if mode == "off":
            return
        self.mode = mode
        self._stop_event.clear()
        if mode == "audio":
            target = self._audio_loop
        elif mode == "ambient":
            target = self._ambient_loop
        else:
            target = self._cpu_loop
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.mode = "off"
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _audio_loop(self) -> None:
        import comtypes
        from ctypes import POINTER, cast
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

        comtypes.CoInitialize()
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(
                IAudioMeterInformation._iid_, comtypes.CLSCTX_ALL, None
            )
            meter = cast(interface, POINTER(IAudioMeterInformation))
        except Exception as exc:
            if self.on_error:
                self.on_error(f"Audio Sync unavailable: {exc}")
            comtypes.CoUninitialize()
            return

        ema = 0.0
        last_sent: tuple[int, int, int, int] | None = None
        try:
            while not self._stop_event.is_set():
                try:
                    peak = float(meter.GetPeakValue())
                except Exception:
                    peak = 0.0

                ema = 0.65 * ema + 0.35 * peak
                level = max(0.0, min(1.0, ema * self.audio_sensitivity))

                if self.audio_style == "Sky-Purple Wave":
                    r = int(56 + (168 - 56) * level)
                    g = int(189 + (85 - 189) * level)
                    b = int(248 + (247 - 248) * level)
                    bright = int(25 + 230 * level)
                else:
                    r, g, b = self.base_rgb
                    bright = int(20 + 235 * level)

                if self.on_sample:
                    self.on_sample(r, g, b, level)

                cur = (r, g, b, bright)
                if last_sent is None or any(
                    abs(a - c) >= 4 for a, c in zip(cur, last_sent)
                ):
                    self.client.apply_lighting(
                        0x06, r, g, b, bright, 1, False, fast=True
                    )
                    last_sent = cur

                self._stop_event.wait(0.10)
        finally:
            comtypes.CoUninitialize()

    def _ambient_loop(self) -> None:
        sr, sg, sb = 255.0, 26.0, 45.0
        last_sent: tuple[int, int, int] | None = None

        while not self._stop_event.is_set():
            try:
                img = ImageGrab.grab().resize((32, 18))
                pixels = list(img.getdata())
                n = len(pixels) or 1
                ar = sum(p[0] for p in pixels) / n
                ag = sum(p[1] for p in pixels) / n
                ab = sum(p[2] for p in pixels) / n

                avg = (ar + ag + ab) / 3.0
                ar = max(0.0, min(255.0, avg + (ar - avg) * 1.35))
                ag = max(0.0, min(255.0, avg + (ag - avg) * 1.35))
                ab = max(0.0, min(255.0, avg + (ab - avg) * 1.35))

                alpha = max(0.1, min(1.0, 1.0 - self.ambient_smoothing))
                sr = sr + alpha * (ar - sr)
                sg = sg + alpha * (ag - sg)
                sb = sb + alpha * (ab - sb)

                r, g, b = int(sr), int(sg), int(sb)
                if self.on_sample:
                    self.on_sample(r, g, b, 1.0)

                if last_sent is None or (
                    abs(r - last_sent[0])
                    + abs(g - last_sent[1])
                    + abs(b - last_sent[2])
                    >= 8
                ):
                    self.client.apply_lighting(
                        0x06, r, g, b, 255, 1, False, fast=True
                    )
                    last_sent = (r, g, b)
            except Exception as exc:
                if self.on_error:
                    self.on_error(f"Ambient Sync error: {exc}")
                break

            interval_s = max(0.12, min(0.5, self.ambient_interval_ms / 1000.0))
            self._stop_event.wait(interval_s)

    def _cpu_loop(self) -> None:
        last_sent: tuple[int, int, int] | None = None
        while not self._stop_event.is_set():
            temp_c, label = read_cpu_temp_or_load()
            r, g, b = temp_to_rgb(temp_c)
            if self.on_cpu_reading:
                self.on_cpu_reading(label)
            if self.on_sample:
                self.on_sample(r, g, b, 1.0)

            if last_sent is None or (
                abs(r - last_sent[0])
                + abs(g - last_sent[1])
                + abs(b - last_sent[2])
                >= 6
            ):
                self.client.apply_lighting(
                    0x06, r, g, b, 255, 1, False, fast=True
                )
                last_sent = (r, g, b)

            self._stop_event.wait(0.75)
