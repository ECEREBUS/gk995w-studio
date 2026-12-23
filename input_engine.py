# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Windows low-level keyboard hook & SendInput engine for GK-995W Studio.

Provides:
- Key remapping (Base Layer + Fn / Custom Layer in hold or toggle mode)
- Macro recording and playback (single-shot, repeat while held, toggle loop)
- Game Mode (blocks Win keys, Alt+Tab, Alt+Esc)
- Instant Pause / Reset safety controls
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time
from typing import Any, Callable


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
LLKHF_EXTENDED = 0x01
LLKHF_ALTDOWN = 0x20
EXTRA_INFO_TAG = 0x474B3939  # "GK99" tag to avoid re-hooking synthetic events

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_ubyte * 28)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [
    ctypes.c_int,
    HOOKPROC,
    wintypes.HINSTANCE,
    wintypes.DWORD,
]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [
    wintypes.HHOOK,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
]
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


# Virtual-Key map
KEY_NAME_TO_VK: dict[str, int] = {
    "Esc": 0x1B,
    "Tab": 0x09,
    "CapsLock": 0x14,
    "Space": 0x20,
    "Enter": 0x0D,
    "Backspace": 0x08,
    "Insert": 0x2D,
    "Delete": 0x2E,
    "Home": 0x24,
    "End": 0x23,
    "PageUp": 0x21,
    "PageDown": 0x22,
    "Up": 0x26,
    "Down": 0x28,
    "Left": 0x25,
    "Right": 0x27,
    "LShift": 0xA0,
    "RShift": 0xA1,
    "LCtrl": 0xA2,
    "RCtrl": 0xA3,
    "LAlt": 0xA4,
    "RAlt": 0xA5,
    "LWin": 0x5B,
    "RWin": 0x5C,
    "PrintScreen": 0x2C,
    "ScrollLock": 0x91,
    "Pause": 0x13,
    "VolumeMute": 0xAD,
    "VolumeDown": 0xAE,
    "VolumeUp": 0xAF,
    "MediaNext": 0xB0,
    "MediaPrev": 0xB1,
    "MediaStop": 0xB2,
    "MediaPlayPause": 0xB3,
}

for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    KEY_NAME_TO_VK[_c] = ord(_c)
for _d in "0123456789":
    KEY_NAME_TO_VK[_d] = ord(_d)
for _i in range(1, 13):
    KEY_NAME_TO_VK[f"F{_i}"] = 0x6F + _i

KEY_NAME_TO_VK.update(
    {
        ";": 0xBA,
        "=": 0xBB,
        ",": 0xBC,
        "-": 0xBD,
        ".": 0xBE,
        "/": 0xBF,
        "`": 0xC0,
        "[": 0xDB,
        "\\": 0xDC,
        "]": 0xDD,
        "'": 0xDE,
    }
)

VK_TO_KEY_NAME: dict[int, str] = {v: k for k, v in KEY_NAME_TO_VK.items()}
ALL_KEY_NAMES: list[str] = list(KEY_NAME_TO_VK.keys())
MEDIA_KEY_NAMES: list[str] = [
    "VolumeMute",
    "VolumeDown",
    "VolumeUp",
    "MediaPlayPause",
    "MediaNext",
    "MediaPrev",
    "MediaStop",
]

EXTENDED_VKS: set[int] = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
    0x2D, 0x2E, 0x5B, 0x5C, 0xA3, 0xA5,
    0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3,
}

MODIFIER_ALIASES: dict[str, int] = {
    "ctrl": 0xA2,
    "lctrl": 0xA2,
    "rctrl": 0xA3,
    "shift": 0xA0,
    "lshift": 0xA0,
    "rshift": 0xA1,
    "alt": 0xA4,
    "lalt": 0xA4,
    "ralt": 0xA5,
    "win": 0x5B,
    "lwin": 0x5B,
    "rwin": 0x5C,
}


def parse_combo(combo_str: str) -> tuple[set[int], int | None]:
    """Parse 'Ctrl+Shift+C' into (modifier_vks, main_vk)."""
    parts = [p.strip() for p in combo_str.split("+") if p.strip()]
    if not parts:
        return set(), None
    mods: set[int] = set()
    main_vk: int | None = None
    for idx, part in enumerate(parts):
        low = part.lower()
        if idx < len(parts) - 1 and low in MODIFIER_ALIASES:
            mods.add(MODIFIER_ALIASES[low])
        else:
            # Case-insensitive lookup in KEY_NAME_TO_VK
            vk = KEY_NAME_TO_VK.get(part)
            if vk is None:
                for k, v in KEY_NAME_TO_VK.items():
                    if k.lower() == low:
                        vk = v
                        break
            main_vk = vk
    return mods, main_vk


def send_vk_event(vk: int, is_up: bool = False) -> None:
    """Send a synthetic key event tagged with EXTRA_INFO_TAG."""
    flags = KEYEVENTF_KEYUP if is_up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(
                wVk=vk,
                wScan=0,
                dwFlags=flags,
                time=0,
                dwExtraInfo=EXTRA_INFO_TAG,
            )
        ),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_vk_tap(vk: int) -> None:
    send_vk_event(vk, is_up=False)
    send_vk_event(vk, is_up=True)


def send_shortcut(combo_str: str) -> None:
    mods, main_vk = parse_combo(combo_str)
    if main_vk is None:
        return
    ordered_mods = sorted(mods)
    for m in ordered_mods:
        send_vk_event(m, is_up=False)
    send_vk_tap(main_vk)
    for m in reversed(ordered_mods):
        send_vk_event(m, is_up=True)


class InputEngine:
    """Manages Windows-level key remaps, Fn layer, Game Mode, and Macros."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.paused: bool = False
        self.game_mode: bool = False

        self.remaps_base: dict[str, dict[str, str]] = {}
        self.remaps_layer2: dict[str, dict[str, str]] = {}
        self.layer_trigger_key: str = "CapsLock"
        self.layer_trigger_mode: str = "hold"  # "hold" | "toggle"
        self._layer_held: bool = False
        self._layer_toggled: bool = False

        self.macros: list[dict[str, Any]] = []
        self.global_hotkeys: dict[str, tuple[str, Callable[[], None]]] = {}
        self._macro_stop_events: dict[str, threading.Event] = {}
        self._held_macro_triggers: set[str] = set()

        self._recording: bool = False
        self._last_record_ts: float = 0.0
        self._record_cb: Callable[[dict[str, Any]], None] | None = None

        self._hook_thread: threading.Thread | None = None
        self._hook_thread_id: int = 0
        self._hook_handle: wintypes.HHOOK | None = None
        self._hook_proc_ref: HOOKPROC | None = None
        self._started_event = threading.Event()

    def start(self) -> None:
        if self._hook_thread and self._hook_thread.is_alive():
            return
        self._started_event.clear()
        self._hook_thread = threading.Thread(target=self._hook_loop, daemon=True)
        self._hook_thread.start()
        self._started_event.wait(timeout=2.0)

    def stop(self) -> None:
        self.stop_all_macros()
        if self._hook_thread_id:
            user32.PostThreadMessageW(self._hook_thread_id, WM_QUIT, 0, 0)
        if self._hook_thread and self._hook_thread.is_alive():
            self._hook_thread.join(timeout=1.5)
        self._hook_thread_id = 0

    def reset_all_remaps(self) -> None:
        with self._lock:
            self.remaps_base.clear()
            self.remaps_layer2.clear()
            self._layer_held = False
            self._layer_toggled = False
        self.stop_all_macros()

    def stop_all_macros(self) -> None:
        with self._lock:
            for ev in self._macro_stop_events.values():
                ev.set()
            self._macro_stop_events.clear()
            self._held_macro_triggers.clear()

    def update_config(
        self,
        remaps_base: dict[str, dict[str, str]],
        remaps_layer2: dict[str, dict[str, str]],
        layer_trigger_key: str,
        layer_trigger_mode: str,
        macros: list[dict[str, Any]],
        game_mode: bool,
    ) -> None:
        with self._lock:
            self.remaps_base = dict(remaps_base)
            self.remaps_layer2 = dict(remaps_layer2)
            self.layer_trigger_key = layer_trigger_key
            self.layer_trigger_mode = layer_trigger_mode
            self.macros = list(macros)
            self.game_mode = game_mode

    def set_global_hotkeys(
        self, hotkeys: dict[str, tuple[str, Callable[[], None]]]
    ) -> None:
        with self._lock:
            self.global_hotkeys = dict(hotkeys)

    def start_recording(self, on_step: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._recording = True
            self._last_record_ts = time.perf_counter()
            self._record_cb = on_step

    def stop_recording(self) -> None:
        with self._lock:
            self._recording = False
            self._record_cb = None

    def _is_layer_active(self) -> bool:
        return self._layer_held if self.layer_trigger_mode == "hold" else self._layer_toggled

    def _modifiers_match(self, required_mods: set[int]) -> bool:
        ctrl_down = bool(
            (user32.GetAsyncKeyState(0xA2) & 0x8000)
            or (user32.GetAsyncKeyState(0xA3) & 0x8000)
        )
        shift_down = bool(
            (user32.GetAsyncKeyState(0xA0) & 0x8000)
            or (user32.GetAsyncKeyState(0xA1) & 0x8000)
        )
        alt_down = bool(
            (user32.GetAsyncKeyState(0xA4) & 0x8000)
            or (user32.GetAsyncKeyState(0xA5) & 0x8000)
        )
        req_ctrl = any(m in required_mods for m in (0xA2, 0xA3))
        req_shift = any(m in required_mods for m in (0xA0, 0xA1))
        req_alt = any(m in required_mods for m in (0xA4, 0xA5))
        return (
            ctrl_down == req_ctrl
            and shift_down == req_shift
            and alt_down == req_alt
        )

    def _play_macro_async(self, macro: dict[str, Any]) -> None:
        name = str(macro.get("name", "macro"))
        mode = str(macro.get("mode", "single"))
        steps = list(macro.get("steps") or [])
        if not steps:
            return

        with self._lock:
            existing = self._macro_stop_events.get(name)
            if mode == "toggle" and existing and not existing.is_set():
                existing.set()
                return
            if existing:
                existing.set()
            stop_ev = threading.Event()
            self._macro_stop_events[name] = stop_ev

        def _worker() -> None:
            while not stop_ev.is_set():
                for step in steps:
                    if stop_ev.is_set():
                        break
                    delay_ms = max(0, int(step.get("delay_ms", 0)))
                    if delay_ms > 0:
                        if stop_ev.wait(delay_ms / 1000.0):
                            break
                    key_name = str(step.get("key", ""))
                    vk = KEY_NAME_TO_VK.get(key_name)
                    if vk is None:
                        continue
                    action = str(step.get("action", "tap"))
                    if action == "down":
                        send_vk_event(vk, is_up=False)
                    elif action == "up":
                        send_vk_event(vk, is_up=True)
                    else:
                        send_vk_tap(vk)
                if mode == "single":
                    break
                time.sleep(0.02)

        threading.Thread(target=_worker, daemon=True).start()

    def _hook_loop(self) -> None:
        self._hook_thread_id = kernel32.GetCurrentThreadId()
        self._hook_proc_ref = HOOKPROC(self._ll_keyboard_proc)
        self._hook_handle = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, self._hook_proc_ref, None, 0
        )
        self._started_event.set()
        if not self._hook_handle:
            return

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.UnhookWindowsHookEx(self._hook_handle)
        self._hook_handle = None

    def _ll_keyboard_proc(self, nCode: int, wParam: int, lParam: int) -> int:
        if nCode < 0:
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        if kb.dwExtraInfo == EXTRA_INFO_TAG:
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        vk = int(kb.vkCode)
        is_up = wParam in (WM_KEYUP, WM_SYSKEYUP)
        key_name = VK_TO_KEY_NAME.get(vk)

        # Macro recording (non-blocking)
        if self._recording and key_name and self._record_cb:
            now = time.perf_counter()
            delay_ms = int(round((now - self._last_record_ts) * 1000))
            self._last_record_ts = now
            step = {
                "key": key_name,
                "action": "up" if is_up else "down",
                "delay_ms": min(delay_ms, 5000),
            }
            threading.Thread(
                target=self._record_cb, args=(step,), daemon=True
            ).start()
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        if self.paused:
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        # Global Hotkeys (always active unless paused)
        if not is_up and self.global_hotkeys:
            for _hk_id, (combo, cb) in list(self.global_hotkeys.items()):
                if not combo:
                    continue
                mods, main_vk = parse_combo(combo)
                if main_vk == vk and self._modifiers_match(mods):
                    threading.Thread(target=cb, daemon=True).start()
                    return 1

        # Game Mode: block LWin, RWin, Alt+Tab, Alt+Esc
        if self.game_mode:
            if vk in (0x5B, 0x5C):  # LWin, RWin
                return 1
            alt_down = bool(kb.flags & LLKHF_ALTDOWN)
            if alt_down and vk in (0x09, 0x1B):  # Alt+Tab, Alt+Esc
                return 1

        # Fn / Custom Layer trigger handling
        if key_name and key_name == self.layer_trigger_key and self.remaps_layer2:
            if self.layer_trigger_mode == "hold":
                self._layer_held = not is_up
            elif not is_up:
                self._layer_toggled = not self._layer_toggled
            return 1

        # Macro trigger check
        if key_name:
            for macro in self.macros:
                trig = str(macro.get("trigger", "")).strip()
                if not trig:
                    continue
                mods, main_vk = parse_combo(trig)
                if main_vk == vk:
                    m_name = str(macro.get("name", "macro"))
                    m_mode = str(macro.get("mode", "single"))
                    if is_up:
                        if m_mode == "hold" and m_name in self._held_macro_triggers:
                            self._held_macro_triggers.discard(m_name)
                            ev = self._macro_stop_events.get(m_name)
                            if ev:
                                ev.set()
                            return 1
                    elif self._modifiers_match(mods):
                        if m_mode == "hold":
                            if m_name not in self._held_macro_triggers:
                                self._held_macro_triggers.add(m_name)
                                self._play_macro_async(macro)
                        else:
                            self._play_macro_async(macro)
                        return 1

        # Key Remapping lookup
        if key_name:
            active_map = (
                self.remaps_layer2 if self._is_layer_active() else self.remaps_base
            )
            rule = active_map.get(key_name)
            if rule:
                rtype = rule.get("type", "key")
                target = rule.get("target", "")
                if rtype == "disable":
                    return 1
                if rtype in ("key", "media"):
                    t_vk = KEY_NAME_TO_VK.get(target)
                    if t_vk is not None:
                        threading.Thread(
                            target=send_vk_event, args=(t_vk, is_up), daemon=True
                        ).start()
                        return 1
                if rtype == "shortcut":
                    if not is_up:
                        threading.Thread(
                            target=send_shortcut, args=(target,), daemon=True
                        ).start()
                    return 1

        return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)
