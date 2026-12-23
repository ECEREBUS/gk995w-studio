# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Windows foreground-app, idle-time, auto-start registry, and CPU temperature/load
helpers for GK-995W Studio.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import winreg

import psutil


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "GK995WStudio"


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
user32.GetLastInputInfo.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.GetTickCount.restype = wintypes.DWORD


def get_foreground_app() -> tuple[str, str]:
    """Return (exe_basename, window_title) for the active foreground window."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""

    title_buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title_buf, 512)
    title = title_buf.value

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe_name = ""
    if pid.value:
        h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if h_proc:
            try:
                path_buf = ctypes.create_unicode_buffer(512)
                size = wintypes.DWORD(512)
                if kernel32.QueryFullProcessImageNameW(
                    h_proc, 0, path_buf, ctypes.byref(size)
                ):
                    exe_name = os.path.basename(path_buf.value)
            finally:
                kernel32.CloseHandle(h_proc)

    return exe_name, title


def get_idle_seconds() -> float:
    """Return seconds since last keyboard or mouse input on Windows."""
    lii = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO), dwTime=0)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    now_ms = kernel32.GetTickCount()
    elapsed_ms = (now_ms - lii.dwTime) & 0xFFFFFFFF
    return elapsed_ms / 1000.0


def is_autostart_enabled() -> bool:
    """Check if HKCU Run entry for GK995WStudio exists."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return bool(val)
    except OSError:
        return False


def set_autostart(enabled: bool) -> tuple[bool, str]:
    """Add or remove the HKCU Run registry entry for minimized startup."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}" --minimized'
                else:
                    main_py = Path(__file__).resolve().parent / "main.py"
                    cmd = f'"{sys.executable}" "{main_py}" --minimized'
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                return True, "Auto-start enabled (minimized to tray)."
            try:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass
            return True, "Auto-start disabled."
    except OSError as exc:
        return False, f"Failed to update Windows auto-start: {exc}"


def read_cpu_temp_or_load() -> tuple[float, str]:
    """Read CPU temperature (°C) via WMI if available, else fall back to CPU load."""
    ps_cmd = (
        "$t = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
        "-ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty CurrentTemperature; "
        "if ($t) { [math]::Round(($t / 10.0) - 273.15, 1) }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=CREATE_NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        if out:
            temp_c = float(out.splitlines()[0].strip())
            if 10.0 <= temp_c <= 115.0:
                return temp_c, f"{temp_c:.0f}°C"
    except (OSError, ValueError, subprocess.SubprocessError):
        pass

    load = float(psutil.cpu_percent(interval=0.2))
    pseudo_temp = 35.0 + (load * 0.55)
    return pseudo_temp, f"{load:.0f}% CPU"
