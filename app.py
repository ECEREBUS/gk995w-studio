# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
GK-995W Studio — Matte-dark esports peripheral suite
for the Xtrike Me GK-995W (0x5566:0x000A, Interface 2 / 0xFF00 / 64B).
"""

from __future__ import annotations

import ctypes
import logging
from pathlib import Path
import threading
import time
from tkinter import filedialog
from typing import Any
import webbrowser
import customtkinter as ctk
from PIL import Image, ImageGrab, ImageTk
import pystray

from battery_monitor import BatteryStatus, get_battery_status
from color_studio_widget import ColorWheelHSLPanel
from extras_engine import get_foreground_app, get_idle_seconds, is_autostart_enabled, set_autostart
from hid_client import ConnectionInfo, GK995WClient
from input_engine import ALL_KEY_NAMES, MEDIA_KEY_NAMES, InputEngine, parse_combo
from keyboard_widget import GK995WKeyboardCanvas
from profiles import (
    AppSettings,
    LightingProfile,
    ProfileStore,
    SettingsStore,
    export_backup,
    get_log_path,
    import_backup,
    resource_path,
)
from protocol import (
    FIXED_SPEED_MODES,
    MODE_NAME_BY_ID,
    MODES,
    KeyboardState,
    speed_from_hw,
    speed_to_hw,
)
from reactive_engine import ReactiveEngine


# Dual-Theme Palette: (Light Frosted Porcelain, Dark Frosted Obsidian ROG)
BG_APP = ("#F2F4F8", "#0B0D14")
BG_SURFACE = ("#EAECEF", "#11131B")
BG_CARD = ("#FFFFFF", "#161923")
BG_CARD_HOVER = ("#F8FAFC", "#1B1F2C")
BG_INPUT = ("#F1F5F9", "#10131C")
DIVIDER = ("#DCE1EB", "#222738")
BORDER = ("#DCE1EB", "#2D3346")
BORDER_HOVER = ("#B8C4D8", "#434C68")
HOVER_ROW = ("#E2E8F0", "#1D2230")

CYAN = ("#E11D48", "#FF1A2D")          # Primary ROG Crimson Red
CYAN_HOVER = ("#BE123C", "#FF4D5E")    # Hover / Glow Red
VIOLET = ("#E11D48", "#FF1A2D")        # Unified ROG Crimson accent
VIOLET_HOVER = ("#BE123C", "#FF4D5E")
SKY_BLUE = ("#2563EB", "#E5E7EB")      # Crisp Blue (Light) / Silver (Dark)
BLUE_CHANNEL = ("#2563EB", "#38BDF8")  # Blue slider color
SUCCESS_GREEN = ("#059669", "#10B981")
ERROR_RED = ("#DC2626", "#FF1A2D")
AMBER_WARN = ("#D97706", "#F59E0B")

TEXT_PRIMARY = ("#111827", "#F1F5F9")
TEXT_MUTED = ("#4B5563", "#94A3B8")
TEXT_DIM = ("#6B7280", "#64748B")

SWITCH_KNOB = ("#FFFFFF", "#F1F5F9")
DANGER_BG = ("#FEE2E2", "#2A161D")
DISABLED_BTN_BG = ("#F3E5E8", "#2A1217")
DISABLED_BTN_BORDER = ("#F1B5BF", "#5C1D26")
DISABLED_BTN_TEXT = ("#7F1D1D", "#D1D5DB")
APPLY_SHADOW_BG = ("#9F1239", "#6E0913")
PROFILE_HOVER = ("#E2E8F0", "#232736")

APP_VERSION = "v1.0.0"
GITHUB_RELEASES_URL = "https://github.com/DaniyalTariq/gk995w-studio/releases"

PRESETS: list[tuple[str, str, tuple[int, int, int]]] = [
    ("ROG Crimson", "#FF1A2D", (255, 26, 45)),
    ("Glow Red", "#FF4D5E", (255, 77, 94)),
    ("Cyber Cyan", "#00E5FF", (0, 229, 255)),
    ("Neon Violet", "#A855F7", (168, 85, 247)),
    ("Emerald", "#10B981", (16, 185, 129)),
    ("Amber Gold", "#F59E0B", (245, 158, 11)),
    ("Royal Blue", "#2563EB", (37, 99, 235)),
    ("Pure White", "#FFFFFF", (255, 255, 255)),
]

NAV_ITEMS: list[tuple[str, str, str, str]] = [
    ("rgb", "◈", "Lighting", "LIGHTING"),
    ("remap", "⌘", "Key Remap", "KEY REMAP"),
    ("macro", "⚡", "Macros", "MACROS"),
    ("reactive", "◎", "Reactive Sync", "REACTIVE SYNC"),
    ("extras", "❖", "Game Mode & Profiles", "GAME MODE & PROFILES"),
    ("settings", "⚙", "Settings", "SETTINGS"),
]


def setup_logger() -> logging.Logger:
    logger = logging.getLogger("gk995w_studio")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        handler = logging.FileHandler(get_log_path(), encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        )
        logger.addHandler(handler)
    except OSError:
        pass
    return logger


class GK995WStudioApp(ctk.CTk):
    """Main desktop window for GK-995W Studio."""

    def __init__(
        self,
        auto_refresh: bool = True,
        enable_tray: bool = True,
        enable_hooks: bool = True,
        start_minimized: bool = False,
        profile_store: ProfileStore | None = None,
        settings_store: SettingsStore | None = None,
    ) -> None:
        super().__init__()

        self.logger = setup_logger()
        self.logger.info("Starting GK-995W Studio...")

        self.client = GK995WClient()
        self.profile_store = profile_store or ProfileStore()
        self.settings_store = settings_store or SettingsStore()
        self.profiles: list[LightingProfile] = self.profile_store.load_all()
        self.settings: AppSettings = self.settings_store.load()
        self.active_profile_name: str | None = None

        self.theme_mode: str = self.settings.theme
        self.light_mode_var = ctk.BooleanVar(value=(self.theme_mode == "light"))

        ctk.set_appearance_mode(self.theme_mode)
        self.title("GK-995W Studio")
        self.geometry("1200x800")
        self.minsize(1080, 720)
        self.configure(fg_color=BG_APP)
        self._apply_windows_glass_effect(self.theme_mode)

        self._icon_path: Path = resource_path("assets/app_icon.ico")
        if self._icon_path.exists():
            try:
                self.iconbitmap(str(self._icon_path))
            except Exception as exc:
                self.logger.warning("Could not set window icon: %s", exc)

        self.input_engine = InputEngine()
        self.reactive_engine = ReactiveEngine(self.client)
        self.reactive_engine.on_sample = self._on_reactive_sample_thread
        self.reactive_engine.on_cpu_reading = self._on_cpu_reading_thread
        self.reactive_engine.on_error = self._on_reactive_error_thread

        self._syncing_ui = False
        self._exiting = False
        self._last_ui_write_ts = 0.0
        self._debounce_job: str | None = None
        self._poll_job: str | None = None
        self._extras_job: str | None = None
        self._batt_job: str | None = None
        self._conn_info: ConnectionInfo | None = None
        self._last_matched_app_profile: str | None = None
        self._idle_dimmed: bool = False
        self._pre_idle_brightness: int = 255
        self.tray_icon: pystray.Icon | None = None

        # RGB & Hardware state
        self.r_val = 255
        self.g_val = 26
        self.b_val = 45
        self.mode_id = 0x06
        self.brightness_val = 255
        self.speed_val = 1
        self.auto_color_var = ctk.BooleanVar(value=False)
        self.live_apply_var = ctk.BooleanVar(value=True)
        self.auto_sync_var = ctk.BooleanVar(value=self.settings.auto_sync_hw)
        self.invert_speed_var = ctk.BooleanVar(value=self.settings.invert_speed)

        # Remap, Macro & Extras state
        self.pause_remaps_var = ctk.BooleanVar(value=False)
        self.game_mode_var = ctk.BooleanVar(value=False)
        self.idle_dim_var = ctk.BooleanVar(value=self.settings.idle_dim_enabled)
        self.idle_min_var = ctk.StringVar(value=str(self.settings.idle_minutes))
        self.idle_bright_var = ctk.IntVar(value=self.settings.idle_brightness)
        self.autostart_var = ctk.BooleanVar(value=bool(self.settings.autostart_enabled and is_autostart_enabled()))
        self._toast_win: ctk.CTkToplevel | None = None
        self._toast_job: str | None = None

        self.remaps_base: dict[str, dict[str, str]] = {}
        self.remaps_layer2: dict[str, dict[str, str]] = {}
        self.layer_trigger_key: str = "CapsLock"
        self.layer_trigger_mode: str = "hold"
        self.current_edit_layer = ctk.StringVar(value="Base Layer")

        self.macros: list[dict[str, Any]] = []
        self.editing_macro_steps: list[dict[str, Any]] = []
        self._is_recording = False

        self._mode_labels = [f"0x{mid:02X} — {name}" for mid, name in MODES]
        self._label_to_id = {f"0x{mid:02X} — {name}": mid for mid, name in MODES}
        self._id_to_label = {mid: f"0x{mid:02X} — {name}" for mid, name in MODES}

        self._nav_rows: dict[str, tuple[ctk.CTkFrame, ctk.CTkFrame, ctk.CTkButton]] = {}
        self._page_titles: dict[str, str] = {k: title for k, _, _, title in NAV_ITEMS}
        self._tabs: dict[str, ctk.CTkFrame] = {}
        self._active_tab = "rgb"
        self._tab_anim_job: str | None = None
        self._nav_anim_job: str | None = None
        self._tab_order: list[str] = [k for k, _, _, _ in NAV_ITEMS]

        self._build_shell()
        self._build_rgb_tab()
        self._build_remap_tab()
        self._build_macro_tab()
        self._build_reactive_tab()
        self._build_extras_tab()
        self._build_settings_tab()

        self._sync_theme_backgrounds(self.theme_mode)
        self.select_tab("rgb", animate=False)
        self._update_color_preview()
        self._update_speed_note()
        self._render_remap_list()
        self._render_macro_lists()
        self._render_app_rules()
        self._render_profile_buttons()
        self._refresh_keyboard_badges()

        if enable_hooks:
            self.input_engine.start()
            self._push_input_config()
            self._register_global_hotkeys()

        if enable_tray:
            self._start_tray()
            self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        else:
            self.protocol("WM_DELETE_WINDOW", self.quit_app)

        if start_minimized and enable_tray:
            self.after(50, self.withdraw)

        if auto_refresh:
            self.after(150, self.refresh_status_async)
            self._poll_job = self.after(1500, self._poll_hardware_async)
            self._extras_job = self.after(2000, self._poll_extras)
            self._batt_job = self.after(45000, self._poll_battery_async)

    def _apply_windows_glass_effect(self, mode: str | None = None) -> None:
        """Enable Windows 11 DWM rounded corners & Acrylic/Mica backdrop if supported."""
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            if not hwnd:
                hwnd = self.winfo_id()
            dwmapi = ctypes.windll.dwmapi
            is_dark = (mode or self.theme_mode) != "light"
            # Titlebar theme (DWMWA_USE_IMMERSIVE_DARK_MODE = 20)
            dark = ctypes.c_int(1 if is_dark else 0)
            dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
            # Rounded window corners (DWMWA_WINDOW_CORNER_PREFERENCE = 33 -> 2)
            corner = ctypes.c_int(2)
            dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
            # Acrylic (3) / Mica (2) backdrop (DWMWA_SYSTEMBACKDROP_TYPE = 38)
            for backdrop_val in (3, 2):
                backdrop = ctypes.c_int(backdrop_val)
                res = dwmapi.DwmSetWindowAttribute(
                    hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop)
                )
                if res == 0:
                    break
        except Exception:
            pass

    def _bind_card_hover(self, card: ctk.CTkFrame, base_border: Any = BORDER, tint: bool = True) -> None:
        """Subtly brighten frosted card rim (and optionally tint) on hover."""
        if tint:
            card.bind("<Enter>", lambda _e: card.configure(border_color=BORDER_HOVER, fg_color=BG_CARD_HOVER))
            card.bind("<Leave>", lambda _e: card.configure(border_color=base_border, fg_color=BG_CARD))
        else:
            card.bind("<Enter>", lambda _e: card.configure(border_color=BORDER_HOVER))
            card.bind("<Leave>", lambda _e: card.configure(border_color=base_border))

    # =========================================================================
    # Shell: Floating Frosted Sidebar + Topbar + Hero 3D Stage + Dock
    # =========================================================================
    def _build_shell(self) -> None:
        self.grid_columnconfigure(0, weight=0)  # Floating sidebar 224px
        self.grid_columnconfigure(1, weight=1)  # Main workspace
        self.grid_rowconfigure(0, weight=1)

        # --- Left Floating Frosted Sidebar (224px) ---
        sidebar = ctk.CTkFrame(
            self,
            width=224,
            fg_color=BG_SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=18,
        )
        sidebar.grid(row=0, column=0, padx=(12, 6), pady=12, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(3, weight=1)

        # Logo block
        logo_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        logo_box.grid(row=0, column=0, padx=18, pady=(16, 12), sticky="ew")

        logo_row = ctk.CTkFrame(logo_box, fg_color="transparent")
        logo_row.pack(anchor="w")
        ctk.CTkLabel(
            logo_row,
            text="GK-995W",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")
        ctk.CTkLabel(
            logo_row,
            text=" ●",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=CYAN,
        ).pack(side="left", padx=(4, 0))

        ctk.CTkLabel(
            logo_box,
            text="S T U D I O",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_DIM,
        ).pack(anchor="w", pady=(1, 0))

        ctk.CTkFrame(sidebar, height=1, fg_color=DIVIDER, corner_radius=0).grid(
            row=1, column=0, padx=14, sticky="ew"
        )

        # Navigation items (rounded pill rows)
        nav_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_box.grid(row=2, column=0, padx=10, pady=12, sticky="ew")
        nav_box.grid_columnconfigure(0, weight=1)

        for idx, (key, icon, label, _title) in enumerate(NAV_ITEMS):
            row_frame = ctk.CTkFrame(
                nav_box,
                height=40,
                fg_color=BG_SURFACE,
                border_color=BG_SURFACE,
                border_width=1,
                corner_radius=12,
            )
            row_frame.grid(row=idx, column=0, pady=3, sticky="ew")
            row_frame.grid_propagate(False)
            row_frame.grid_columnconfigure(1, weight=1)

            bar = ctk.CTkFrame(
                row_frame, width=6, height=14, fg_color="transparent", corner_radius=3
            )
            bar.grid(row=0, column=0, padx=(8, 2), pady=13)

            btn = ctk.CTkButton(
                row_frame,
                text=f"{icon}   {label}",
                anchor="w",
                height=36,
                corner_radius=10,
                fg_color="transparent",
                hover_color=HOVER_ROW,
                text_color=TEXT_MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                command=lambda k=key: self.select_tab(k),
            )
            btn.grid(row=0, column=1, padx=(0, 4), sticky="nsew")
            row_frame.bind("<Enter>", lambda _e, k=key: self._on_nav_hover(k, True))
            row_frame.bind("<Leave>", lambda _e, k=key: self._on_nav_hover(k, False))
            btn.bind("<Enter>", lambda _e, k=key: self._on_nav_hover(k, True))
            btn.bind("<Leave>", lambda _e, k=key: self._on_nav_hover(k, False))
            self._nav_rows[key] = (row_frame, bar, btn)

        # Bottom of sidebar: Frosted Connection + Battery Card + Safety Controls
        sb_bottom = ctk.CTkFrame(sidebar, fg_color="transparent")
        sb_bottom.grid(row=4, column=0, padx=12, pady=(4, 14), sticky="ew")
        sb_bottom.grid_columnconfigure(0, weight=1)

        self.conn_card = ctk.CTkFrame(
            sb_bottom,
            fg_color=BG_CARD,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        self.conn_card.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        self.conn_card.grid_columnconfigure(1, weight=1)
        self._bind_card_hover(self.conn_card)

        self.conn_dot = ctk.CTkLabel(
            self.conn_card,
            text="●",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=CYAN,
        )
        self.conn_dot.grid(row=0, column=0, padx=(12, 4), pady=(10, 2), sticky="w")

        self.conn_mode_lbl = ctk.CTkLabel(
            self.conn_card,
            text="CHECKING",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.conn_mode_lbl.grid(row=0, column=1, pady=(10, 2), sticky="w")

        self.refresh_btn = ctk.CTkButton(
            self.conn_card,
            text="↻",
            width=28,
            height=26,
            corner_radius=10,
            fg_color=BG_INPUT,
            hover_color=HOVER_ROW,
            border_color=BORDER,
            border_width=1,
            text_color=CYAN,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.refresh_status_async,
        )
        self.refresh_btn.grid(row=0, column=2, padx=(4, 10), pady=(8, 2), sticky="e")

        self.hw_subtitle_label = ctk.CTkLabel(
            self.conn_card,
            text="Scanning HID...",
            font=ctk.CTkFont(family="Consolas", size=10),
            text_color=TEXT_DIM,
            wraplength=172,
            justify="left",
            anchor="w",
        )
        self.hw_subtitle_label.grid(
            row=1, column=0, columnspan=3, padx=12, pady=(0, 6), sticky="w"
        )

        ctk.CTkFrame(
            self.conn_card, width=172, height=1, fg_color=DIVIDER, corner_radius=0
        ).grid(row=2, column=0, columnspan=3, padx=12, pady=(0, 6), sticky="ew")

        ctk.CTkLabel(
            self.conn_card,
            text="⚡ BATTERY",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_DIM,
        ).grid(row=3, column=0, columnspan=2, padx=(12, 4), pady=(0, 3), sticky="w")

        self.batt_val_label = ctk.CTkLabel(
            self.conn_card,
            text="--",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=CYAN,
        )
        self.batt_val_label.grid(row=3, column=2, padx=(4, 12), pady=(0, 3), sticky="e")

        self.batt_bar = ctk.CTkProgressBar(
            self.conn_card,
            width=172,
            height=5,
            corner_radius=3,
            fg_color=BG_INPUT,
            progress_color=CYAN,
        )
        self.batt_bar.set(0.0)
        self.batt_bar.grid(row=4, column=0, columnspan=3, padx=12, pady=(0, 4), sticky="ew")

        self.batt_hint_label = ctk.CTkLabel(
            self.conn_card,
            text="Checking battery...",
            font=ctk.CTkFont(family="Consolas", size=9),
            text_color=TEXT_DIM,
            wraplength=172,
            justify="left",
            anchor="w",
        )
        self.batt_hint_label.grid(
            row=5, column=0, columnspan=3, padx=12, pady=(0, 10), sticky="w"
        )

        ctk.CTkSwitch(
            sb_bottom,
            text="Pause Remaps",
            variable=self.pause_remaps_var,
            progress_color=AMBER_WARN,
            button_color=SWITCH_KNOB,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._on_pause_remaps_toggle,
        ).grid(row=1, column=0, padx=4, pady=(0, 8), sticky="w")

        ctk.CTkButton(
            sb_bottom,
            text="Reset Remaps",
            height=30,
            corner_radius=12,
            fg_color=BG_CARD,
            hover_color=DANGER_BG,
            border_color=ERROR_RED,
            border_width=1,
            text_color=ERROR_RED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._reset_all_remaps,
        ).grid(row=2, column=0, sticky="ew")

        # --- Right Main Workspace ---
        workspace = ctk.CTkFrame(self, fg_color=BG_APP, corner_radius=0)
        workspace.grid(row=0, column=1, padx=(4, 12), pady=12, sticky="nsew")
        workspace.grid_columnconfigure(0, weight=1)
        workspace.grid_rowconfigure(0, weight=0)  # Floating Topbar
        workspace.grid_rowconfigure(1, weight=0)  # Hero 68-key stage
        workspace.grid_rowconfigure(2, weight=1)  # Bottom inspector dock
        workspace.grid_rowconfigure(3, weight=0)  # Slim status pill

        # Floating Top Header Bar
        topbar = ctk.CTkFrame(
            workspace,
            height=52,
            fg_color=BG_SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        topbar.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        topbar.grid_propagate(False)
        topbar.grid_columnconfigure(0, weight=1)
        topbar.grid_rowconfigure(0, weight=1)

        title_wrap = ctk.CTkFrame(topbar, fg_color="transparent")
        title_wrap.grid(row=0, column=0, padx=(18, 8), sticky="w")

        self.page_title_label = ctk.CTkLabel(
            title_wrap,
            text="LIGHTING",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.page_title_label.pack(side="left")

        self.rgb_mode_banner = ctk.CTkLabel(
            title_wrap,
            text="",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=CYAN,
        )
        self.rgb_mode_banner.pack(side="left", padx=(14, 0))

        top_right = ctk.CTkFrame(topbar, fg_color="transparent")
        top_right.grid(row=0, column=1, padx=(8, 16), sticky="e")

        ctk.CTkLabel(
            top_right,
            text="PROFILE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_DIM,
        ).pack(side="left", padx=(0, 6))

        self.quick_profile_menu = ctk.CTkOptionMenu(
            top_right,
            values=[p.name for p in self.profiles] or ["Cyber Sky"],
            width=150,
            height=28,
            corner_radius=12,
            fg_color=BG_CARD,
            button_color=BORDER,
            button_hover_color=HOVER_ROW,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=HOVER_ROW,
            dropdown_text_color=TEXT_PRIMARY,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_quick_profile_select,
        )
        self.quick_profile_menu.pack(side="left", padx=(0, 14))

        ctk.CTkSwitch(
            top_right,
            text="Live Apply",
            variable=self.live_apply_var,
            progress_color=CYAN,
            button_color=SWITCH_KNOB,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="left", padx=(0, 12))

        self.theme_toggle_btn = ctk.CTkButton(
            top_right,
            text="☀ Light" if self.theme_mode == "light" else "☾ Dark",
            width=76,
            height=28,
            corner_radius=12,
            fg_color=BG_CARD,
            hover_color=HOVER_ROW,
            border_color=BORDER,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.toggle_theme,
        )
        self.theme_toggle_btn.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            top_right,
            text="To Tray",
            width=72,
            height=28,
            corner_radius=12,
            fg_color=BG_CARD,
            hover_color=HOVER_ROW,
            border_color=BORDER,
            border_width=1,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.hide_to_tray,
        ).pack(side="left")

        # Center Hero Stage (68-Key 3D Floating Visual Keyboard)
        hero = ctk.CTkFrame(
            workspace,
            fg_color=BG_CARD,
            border_color=BORDER,
            border_width=1,
            corner_radius=20,
        )
        hero.grid(row=1, column=0, pady=(0, 10), sticky="ew")
        hero.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(hero)

        self.keyboard_canvas = GK995WKeyboardCanvas(
            hero, on_key_select=self._on_canvas_key_select, height=248, theme=self.theme_mode
        )
        self.keyboard_canvas.grid(row=0, column=0, padx=14, pady=(10, 4), sticky="ew")

        hero_bar = ctk.CTkFrame(hero, fg_color="transparent")
        hero_bar.grid(row=1, column=0, padx=18, pady=(0, 10), sticky="ew")
        hero_bar.grid_columnconfigure(1, weight=1)

        self.selected_key_label = ctk.CTkLabel(
            hero_bar,
            text="KEY: NONE SELECTED  •  Click any key to select",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=CYAN,
        )
        self.selected_key_label.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            hero_bar,
            text="● REMAP   ● MACRO   ● LAYER   |   55 06 Global Sync",
            font=ctk.CTkFont(family="Consolas", size=10),
            text_color=TEXT_DIM,
        ).grid(row=0, column=1, sticky="e")

        # Bottom Inspector Dock
        self.content_area = ctk.CTkFrame(workspace, fg_color=BG_APP, corner_radius=0)
        self.content_area.grid(row=2, column=0, pady=(0, 10), sticky="nsew")
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        # Slim Frosted Footer Status Pill
        footer = ctk.CTkFrame(
            workspace,
            height=34,
            fg_color=BG_SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=12,
        )
        footer.grid(row=3, column=0, sticky="ew")
        footer.grid_propagate(False)

        self.status_label = ctk.CTkLabel(
            footer,
            text="Ready.",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=TEXT_MUTED,
        )
        self.status_label.pack(side="left", padx=16, pady=6)

    def _on_nav_hover(self, tab_key: str, entering: bool) -> None:
        if tab_key == self._active_tab or tab_key not in self._nav_rows:
            return
        row_frame, _bar, btn = self._nav_rows[tab_key]
        if entering:
            row_frame.configure(fg_color=BG_CARD_HOVER, border_color=DIVIDER)
            btn.configure(text_color=TEXT_PRIMARY)
        else:
            row_frame.configure(fg_color=BG_SURFACE, border_color=BG_SURFACE)
            btn.configure(text_color=TEXT_MUTED)

    def select_tab(self, tab_key: str, animate: bool = True) -> None:
        prev_key = self._active_tab
        self._active_tab = tab_key
        self.page_title_label.configure(text=self._page_titles.get(tab_key, "STUDIO"))

        if self._tab_anim_job is not None:
            try:
                self.after_cancel(self._tab_anim_job)
            except Exception:
                pass
            self._tab_anim_job = None

        if self._nav_anim_job is not None:
            try:
                self.after_cancel(self._nav_anim_job)
            except Exception:
                pass
            self._nav_anim_job = None

        for k, frame in self._tabs.items():
            if k != tab_key:
                frame.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        active_bar: ctk.CTkFrame | None = None
        for k, (row_frame, bar, btn) in self._nav_rows.items():
            if k == tab_key:
                row_frame.configure(fg_color=HOVER_ROW, border_color=BORDER)
                bar.configure(fg_color=CYAN)
                btn.configure(text_color=TEXT_PRIMARY)
                active_bar = bar
            else:
                row_frame.configure(fg_color=BG_SURFACE, border_color=BG_SURFACE)
                bar.configure(fg_color=BG_SURFACE, height=14)
                btn.configure(text_color=TEXT_MUTED)

        target_frame = self._tabs.get(tab_key)
        if target_frame is None:
            return

        if not animate or prev_key == tab_key or not self.winfo_viewable():
            target_frame.place(x=0, y=0, relwidth=1.0, relheight=1.0)
            target_frame.tkraise()
            if active_bar is not None:
                active_bar.configure(height=18)
            self.update_idletasks()
            return

        old_idx = self._tab_order.index(prev_key) if prev_key in self._tab_order else 0
        new_idx = self._tab_order.index(tab_key) if tab_key in self._tab_order else 0
        start_dx = 14 if new_idx >= old_idx else -14

        target_frame.place(x=start_dx, y=0, relwidth=1.0, relheight=1.0)
        target_frame.tkraise()
        if active_bar is not None:
            active_bar.configure(height=6)
        self.update_idletasks()

        start_ts = time.monotonic()
        duration = 0.14

        def _step() -> None:
            if self._exiting or self._active_tab != tab_key:
                self._tab_anim_job = None
                return
            p = min(1.0, (time.monotonic() - start_ts) / duration)
            eased = 1.0 - (1.0 - p) ** 3
            dx = int(round(start_dx * (1.0 - eased)))
            target_frame.place(x=dx, y=0, relwidth=1.0, relheight=1.0)
            if active_bar is not None:
                active_bar.configure(height=int(round(6 + 12 * eased)))
            if p < 1.0:
                self._tab_anim_job = self.after(16, _step)
            else:
                target_frame.place(x=0, y=0, relwidth=1.0, relheight=1.0)
                if active_bar is not None:
                    active_bar.configure(height=18)
                self._tab_anim_job = None

        self._tab_anim_job = self.after(16, _step)

    def _on_canvas_key_select(self, key_name: str, selected_keys: set[str]) -> None:
        count = len(selected_keys)
        if count > 1:
            self.selected_key_label.configure(
                text=f"SELECTED: {count} KEYS (PRIMARY: {key_name.upper()})"
            )
        else:
            rule = (
                self.remaps_layer2.get(key_name)
                if self.current_edit_layer.get() == "Fn Custom Layer"
                else self.remaps_base.get(key_name)
            )
            binding = (
                f"  ->  {rule['type'].upper()} {rule['target']}" if rule else ""
            )
            self.selected_key_label.configure(
                text=f"KEY: {key_name.upper()}{binding}"
            )

        if key_name in ALL_KEY_NAMES:
            self.remap_from_menu.set(key_name)
        if self._active_tab == "macro":
            self.macro_trig_entry.delete(0, "end")
            self.macro_trig_entry.insert(0, key_name)
        elif self._active_tab == "rgb":
            self.auto_color_var.set(False)
            self._sync_canvas_lighting()
            self._maybe_live_apply()

    def _refresh_keyboard_badges(self) -> None:
        remapped = set(self.remaps_base.keys()) | set(self.remaps_layer2.keys())
        macro_keys: set[str] = set()
        for m in self.macros:
            trig = str(m.get("trigger", "")).strip()
            if not trig:
                continue
            _, vk = parse_combo(trig)
            if trig in ALL_KEY_NAMES:
                macro_keys.add(trig)
            elif vk is not None:
                for k in ALL_KEY_NAMES:
                    if k.lower() == trig.split("+")[-1].strip().lower():
                        macro_keys.add(k)
                        break
        layer_key = self.layer_trigger_key if self.remaps_layer2 else ""
        self.keyboard_canvas.update_key_badges(remapped, macro_keys, layer_key)

    # =========================================================================
    # Page 1: Lighting (3-Column Esports Grid)
    # =========================================================================
    def _build_rgb_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["rgb"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_columnconfigure(2, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # Col 1: COLOR
        col1 = ctk.CTkFrame(
            tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18
        )
        col1.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        col1.grid_columnconfigure(0, weight=1)
        col1.grid_rowconfigure(3, weight=1)
        self._bind_card_hover(col1, tint=False)

        color_hdr = ctk.CTkFrame(col1, fg_color="transparent")
        color_hdr.grid(row=0, column=0, padx=18, pady=(12, 6), sticky="ew")
        color_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            color_hdr, text="COLOR", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=CYAN
        ).grid(row=0, column=0, sticky="w")

        self.color_view_seg = ctk.CTkSegmentedButton(
            color_hdr,
            values=["RGB", "Wheel & HSL"],
            height=24,
            corner_radius=10,
            fg_color=BG_INPUT,
            selected_color=CYAN,
            selected_hover_color=CYAN_HOVER,
            unselected_color=BG_INPUT,
            unselected_hover_color=HOVER_ROW,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._on_color_view_change,
        )
        self.color_view_seg.set("RGB")
        self.color_view_seg.grid(row=0, column=1, sticky="e")

        swatch_row = ctk.CTkFrame(col1, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=12)
        swatch_row.grid(row=1, column=0, padx=18, pady=(0, 8), sticky="ew")
        swatch_row.grid_columnconfigure(1, weight=1)

        self.color_swatch = ctk.CTkFrame(swatch_row, width=40, height=30, corner_radius=8, fg_color="#FF1A2D")
        self.color_swatch.grid(row=0, column=0, padx=10, pady=7)
        self.color_swatch.grid_propagate(False)

        self.color_info_label = ctk.CTkLabel(
            swatch_row, text="#FF1A2D  255,26,45", font=ctk.CTkFont(family="Consolas", size=11, weight="bold"), text_color=TEXT_PRIMARY
        )
        self.color_info_label.grid(row=0, column=1, padx=4, sticky="w")

        hex_row = ctk.CTkFrame(col1, fg_color="transparent")
        hex_row.grid(row=2, column=0, padx=18, pady=(0, 8), sticky="ew")
        hex_row.grid_columnconfigure(0, weight=1)
        self.hex_entry = ctk.CTkEntry(
            hex_row, height=30, corner_radius=12, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.hex_entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.hex_entry.bind("<Return>", lambda _e: self._on_hex_submit())
        ctk.CTkButton(
            hex_row, text="SET HEX", width=68, height=30, corner_radius=12, fg_color=BG_INPUT, hover_color=HOVER_ROW, border_color=CYAN, border_width=1, text_color=CYAN, font=ctk.CTkFont(size=11, weight="bold"), command=self._on_hex_submit
        ).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(
            hex_row, text="◎ PICK", width=66, height=30, corner_radius=12, fg_color=BG_INPUT, hover_color=HOVER_ROW, border_color=BORDER, border_width=1, text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11, weight="bold"), command=self._launch_eyedropper
        ).grid(row=0, column=2)

        self.color_mode_host = ctk.CTkFrame(col1, fg_color=BG_CARD, corner_radius=0)
        self.color_mode_host.grid(row=3, column=0, padx=14, pady=(0, 10), sticky="nsew")

        self.rgb_sliders_frame = ctk.CTkFrame(self.color_mode_host, fg_color=BG_CARD, corner_radius=0)
        self.rgb_sliders_frame.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.rgb_sliders_frame.grid_columnconfigure(1, weight=1)
        self.r_slider, self.r_label = self._make_rgb_row(self.rgb_sliders_frame, 0, "R", ERROR_RED, self.r_val, self._on_rgb_slider)
        self.g_slider, self.g_label = self._make_rgb_row(self.rgb_sliders_frame, 1, "G", SUCCESS_GREEN, self.g_val, self._on_rgb_slider)
        self.b_slider, self.b_label = self._make_rgb_row(self.rgb_sliders_frame, 2, "B", BLUE_CHANNEL, self.b_val, self._on_rgb_slider)

        self.color_studio_panel = ColorWheelHSLPanel(
            self.color_mode_host,
            on_color_change=self._on_studio_color_change,
            on_pick=self._launch_eyedropper,
            theme=self.theme_mode,
        )
        self.color_studio_panel.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.rgb_sliders_frame.tkraise()

        # Col 2: PRESETS & MODE
        col2 = ctk.CTkFrame(
            tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18
        )
        col2.grid(row=0, column=1, padx=7, sticky="nsew")
        col2.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(col2)

        ctk.CTkLabel(
            col2, text="PRESETS & EFFECT", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=VIOLET
        ).grid(row=0, column=0, padx=18, pady=(14, 8), sticky="w")

        presets = ctk.CTkFrame(col2, fg_color="transparent")
        presets.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="ew")
        for col in range(2):
            presets.grid_columnconfigure(col, weight=1)
        for idx, (name, hex_col, rgb) in enumerate(PRESETS):
            r_idx, c_idx = divmod(idx, 2)
            ctk.CTkButton(
                presets,
                text=name,
                height=28,
                corner_radius=12,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                fg_color=BG_INPUT,
                hover_color=HOVER_ROW,
                border_color=("#CBD5E1", "#FFFFFF") if hex_col == "#FFFFFF" else hex_col,
                border_width=1,
                text_color=TEXT_PRIMARY,
                command=lambda c=rgb: self._apply_preset(c),
            ).grid(row=r_idx, column=c_idx, padx=4, pady=3, sticky="ew")

        self.mode_menu = ctk.CTkOptionMenu(
            col2,
            values=self._mode_labels,
            height=32,
            corner_radius=12,
            fg_color=BG_INPUT,
            button_color=VIOLET,
            button_hover_color=VIOLET_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=HOVER_ROW,
            dropdown_text_color=TEXT_PRIMARY,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_mode_change,
        )
        self.mode_menu.set(self._id_to_label[self.mode_id])
        self.mode_menu.grid(row=2, column=0, padx=18, pady=(0, 8), sticky="ew")

        self.auto_color_switch = ctk.CTkSwitch(
            col2,
            text="Rainbow / Auto Color",
            variable=self.auto_color_var,
            progress_color=VIOLET,
            button_color=SWITCH_KNOB,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._maybe_live_apply,
        )
        self.auto_color_switch.grid(row=3, column=0, padx=18, pady=(0, 12), sticky="w")

        # Col 3: INTENSITY & OUTPUT
        col3 = ctk.CTkFrame(
            tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18
        )
        col3.grid(row=0, column=2, padx=(7, 0), sticky="nsew")
        col3.grid_columnconfigure(0, weight=1)
        col3.grid_rowconfigure(5, weight=1)
        self._bind_card_hover(col3)

        ctk.CTkLabel(
            col3, text="INTENSITY & OUTPUT", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=CYAN
        ).grid(row=0, column=0, padx=18, pady=(14, 8), sticky="w")

        bh = ctk.CTkFrame(col3, fg_color="transparent")
        bh.grid(row=1, column=0, padx=18, sticky="ew")
        bh.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(bh, text="BRIGHTNESS", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w")
        self.bright_val_label = ctk.CTkLabel(bh, text="255", text_color=CYAN, font=ctk.CTkFont(family="Consolas", size=12, weight="bold"))
        self.bright_val_label.grid(row=0, column=1, sticky="e")

        self.bright_slider = ctk.CTkSlider(
            col3, from_=0, to=255, number_of_steps=255, height=16, progress_color=CYAN, button_color=TEXT_PRIMARY, command=self._on_bright_slider
        )
        self.bright_slider.set(self.brightness_val)
        self.bright_slider.grid(row=2, column=0, padx=18, pady=(2, 10), sticky="ew")

        sh = ctk.CTkFrame(col3, fg_color="transparent")
        sh.grid(row=3, column=0, padx=18, sticky="ew")
        sh.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(sh, text="SPEED (1–5)", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w")
        self.speed_val_label = ctk.CTkLabel(sh, text="1", text_color=VIOLET, font=ctk.CTkFont(family="Consolas", size=12, weight="bold"))
        self.speed_val_label.grid(row=0, column=1, sticky="e")

        self.speed_slider = ctk.CTkSlider(
            col3, from_=1, to=5, number_of_steps=4, height=16, progress_color=VIOLET, button_color=TEXT_PRIMARY, command=self._on_speed_slider
        )
        self.speed_slider.set(self.speed_val)
        self.speed_slider.grid(row=4, column=0, padx=18, pady=(2, 4), sticky="ew")

        self.speed_note_label = ctk.CTkLabel(col3, text="", font=ctk.CTkFont(family="Consolas", size=10), text_color=TEXT_DIM)
        self.speed_note_label.grid(row=5, column=0, padx=18, pady=(2, 8), sticky="nw")

        self.apply_btn = ctk.CTkButton(
            col3,
            text="APPLY LIGHTING",
            height=40,
            corner_radius=14,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=CYAN,
            hover_color=CYAN_HOVER,
            border_color=APPLY_SHADOW_BG,
            border_width=1,
            text_color="#FFFFFF",
            command=self.apply_lighting_async,
        )
        self.apply_btn.grid(row=6, column=0, padx=18, pady=(0, 14), sticky="ew")

    # =========================================================================
    # Page 2: Key Remap (2-Column Grid)
    # =========================================================================
    def _build_remap_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["remap"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        left.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        left.grid_columnconfigure(1, weight=1)
        self._bind_card_hover(left)

        ctk.CTkLabel(left, text="BINDING EDITOR", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(
            row=0, column=0, columnspan=2, padx=14, pady=(10, 8), sticky="w"
        )

        self.layer_seg = ctk.CTkSegmentedButton(
            left,
            values=["Base Layer", "Fn Custom Layer"],
            variable=self.current_edit_layer,
            corner_radius=6,
            selected_color=VIOLET,
            selected_hover_color=VIOLET_HOVER,
            command=lambda _v: self._render_remap_list(),
        )
        self.layer_seg.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 8), sticky="ew")

        ctk.CTkLabel(left, text="Layer Trigger", text_color=TEXT_MUTED, font=ctk.CTkFont(size=12)).grid(row=2, column=0, padx=(14, 8), pady=4, sticky="w")
        lt_row = ctk.CTkFrame(left, fg_color="transparent")
        lt_row.grid(row=2, column=1, padx=(0, 14), pady=4, sticky="ew")
        self.layer_trig_menu = ctk.CTkOptionMenu(
            lt_row, values=["CapsLock", "RAlt", "RCtrl", "Insert", "ScrollLock", "F12"], width=110, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=BORDER, command=self._on_layer_cfg_change
        )
        self.layer_trig_menu.set(self.layer_trigger_key)
        self.layer_trig_menu.pack(side="left", padx=(0, 6))
        self.layer_mode_menu = ctk.CTkOptionMenu(
            lt_row, values=["hold", "toggle"], width=86, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET, command=self._on_layer_cfg_change
        )
        self.layer_mode_menu.set(self.layer_trigger_mode)
        self.layer_mode_menu.pack(side="left")

        ctk.CTkLabel(left, text="From Key", text_color=TEXT_MUTED, font=ctk.CTkFont(size=12)).grid(row=3, column=0, padx=(14, 8), pady=4, sticky="w")
        self.remap_from_menu = ctk.CTkOptionMenu(
            left, values=ALL_KEY_NAMES, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=BORDER
        )
        self.remap_from_menu.set("CapsLock")
        self.remap_from_menu.grid(row=3, column=1, padx=(0, 14), pady=4, sticky="ew")

        ctk.CTkLabel(left, text="Action", text_color=TEXT_MUTED, font=ctk.CTkFont(size=12)).grid(row=4, column=0, padx=(14, 8), pady=4, sticky="w")
        self.remap_action_menu = ctk.CTkOptionMenu(
            left, values=["key", "media", "shortcut", "disable"], height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET, command=self._on_remap_action_type_change
        )
        self.remap_action_menu.set("key")
        self.remap_action_menu.grid(row=4, column=1, padx=(0, 14), pady=4, sticky="ew")

        ctk.CTkLabel(left, text="Target", text_color=TEXT_MUTED, font=ctk.CTkFont(size=12)).grid(row=5, column=0, padx=(14, 8), pady=4, sticky="w")
        self.remap_target_entry = ctk.CTkComboBox(
            left, values=ALL_KEY_NAMES, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.remap_target_entry.set("Esc")
        self.remap_target_entry.grid(row=5, column=1, padx=(0, 14), pady=4, sticky="ew")

        ctk.CTkButton(
            left, text="ADD REMAP", height=34, corner_radius=12, fg_color=CYAN, hover_color=CYAN_HOVER, text_color="#FFFFFF", font=ctk.CTkFont(size=12, weight="bold"), command=self._add_remap
        ).grid(row=6, column=0, columnspan=2, padx=14, pady=(10, 14), sticky="ew")

        right = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        right.grid(row=0, column=1, padx=(7, 0), sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(right)
        ctk.CTkLabel(right, text="ACTIVE REMAPS", font=ctk.CTkFont(size=11, weight="bold"), text_color=VIOLET).grid(
            row=0, column=0, padx=14, pady=(10, 4), sticky="w"
        )
        self.remap_scroll = ctk.CTkScrollableFrame(right, fg_color=BG_CARD)
        self.remap_scroll.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")

    # =========================================================================
    # Page 3: Macros (2-Column Grid)
    # =========================================================================
    def _build_macro_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["macro"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=2)
        tab.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        left.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(left)
        ctk.CTkLabel(left, text="SAVED MACROS", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(
            row=0, column=0, padx=16, pady=(14, 4), sticky="w"
        )
        self.macro_list_scroll = ctk.CTkScrollableFrame(left, fg_color=BG_CARD)
        self.macro_list_scroll.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

        right = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        right.grid(row=0, column=1, padx=(7, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        self._bind_card_hover(right)

        meta = ctk.CTkFrame(right, fg_color="transparent")
        meta.grid(row=0, column=0, padx=14, pady=(10, 6), sticky="ew")
        self.macro_name_entry = ctk.CTkEntry(meta, placeholder_text="Macro Name", width=150, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY)
        self.macro_name_entry.pack(side="left", padx=(0, 6))
        self.macro_trig_entry = ctk.CTkEntry(meta, placeholder_text="Trigger Key", width=150, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY, font=ctk.CTkFont(family="Consolas", size=12))
        self.macro_trig_entry.pack(side="left", padx=(0, 6))
        self.macro_mode_menu = ctk.CTkOptionMenu(meta, values=["single", "hold", "toggle"], width=86, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET, text_color=TEXT_PRIMARY, dropdown_fg_color=BG_CARD, dropdown_text_color=TEXT_PRIMARY, dropdown_hover_color=HOVER_ROW)
        self.macro_mode_menu.set("single")
        self.macro_mode_menu.pack(side="left", padx=(0, 8))
        self.record_btn = ctk.CTkButton(
            meta, text="● RECORD", width=86, height=28, corner_radius=6, fg_color=DANGER_BG, border_color=ERROR_RED, border_width=1, text_color=ERROR_RED, font=ctk.CTkFont(size=11, weight="bold"), command=self._toggle_macro_record
        )
        self.record_btn.pack(side="left")

        step_bar = ctk.CTkFrame(right, fg_color="transparent")
        step_bar.grid(row=1, column=0, padx=14, pady=(0, 6), sticky="ew")
        self.step_key_menu = ctk.CTkOptionMenu(step_bar, values=ALL_KEY_NAMES, width=100, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=BORDER)
        self.step_key_menu.set("A")
        self.step_key_menu.pack(side="left", padx=(0, 6))
        self.step_action_menu = ctk.CTkOptionMenu(step_bar, values=["tap", "down", "up"], width=76, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET)
        self.step_action_menu.set("tap")
        self.step_action_menu.pack(side="left", padx=(0, 6))
        self.step_delay_entry = ctk.CTkEntry(step_bar, width=60, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER, font=ctk.CTkFont(family="Consolas", size=12))
        self.step_delay_entry.insert(0, "30")
        self.step_delay_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(step_bar, text="+ STEP", width=66, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=CYAN, border_width=1, text_color=CYAN, font=ctk.CTkFont(size=11, weight="bold"), command=self._add_macro_step_manual).pack(side="left", padx=(0, 8))
        ctk.CTkButton(step_bar, text="CLEAR", width=60, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER, border_width=1, font=ctk.CTkFont(size=11), command=self._clear_macro_steps).pack(side="left")
        ctk.CTkButton(step_bar, text="SAVE MACRO", width=104, height=28, corner_radius=4, fg_color=CYAN, hover_color=CYAN_HOVER, text_color="#FFFFFF", font=ctk.CTkFont(size=11, weight="bold"), command=self._save_macro).pack(side="right")

        self.macro_steps_scroll = ctk.CTkScrollableFrame(right, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=6)
        self.macro_steps_scroll.grid(row=2, column=0, padx=14, pady=(0, 10), sticky="nsew")

    # =========================================================================
    # Page 4: Reactive Sync (2-Column Grid)
    # =========================================================================
    def _build_reactive_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["reactive"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        top.grid(row=0, column=0, columnspan=2, pady=(0, 10), sticky="ew")
        self._bind_card_hover(top)
        ctk.CTkLabel(top, text="REACTIVE ENGINE", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).pack(side="left", padx=14, pady=8)
        self.reactive_mode_var = ctk.StringVar(value="Off")
        self.reactive_seg = ctk.CTkSegmentedButton(
            top, values=["Off", "Audio / Music Sync", "Screen / Ambient Sync", "CPU Temp Sync"], variable=self.reactive_mode_var, corner_radius=6, selected_color=VIOLET, selected_hover_color=VIOLET_HOVER, command=self._on_reactive_mode_change
        )
        self.reactive_seg.pack(side="left", padx=10, pady=8)
        self.cpu_readout_label = ctk.CTkLabel(
            top, text="", font=ctk.CTkFont(family="Consolas", size=12, weight="bold"), text_color=CYAN
        )
        self.cpu_readout_label.pack(side="right", padx=14)

        audio_box = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        audio_box.grid(row=1, column=0, padx=(0, 7), sticky="nsew")
        audio_box.grid_columnconfigure(1, weight=1)
        self._bind_card_hover(audio_box)
        ctk.CTkLabel(audio_box, text="AUDIO / MUSIC SYNC", font=ctk.CTkFont(size=11, weight="bold"), text_color=VIOLET).grid(row=0, column=0, columnspan=2, padx=14, pady=(10, 8), sticky="w")
        ctk.CTkLabel(audio_box, text="Style", text_color=TEXT_MUTED).grid(row=1, column=0, padx=14, pady=4, sticky="w")
        self.audio_style_menu = ctk.CTkOptionMenu(
            audio_box, values=["Brightness Pulse", "Sky-Purple Wave"], height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET, command=lambda v: setattr(self.reactive_engine, "audio_style", v)
        )
        self.audio_style_menu.grid(row=1, column=1, padx=14, pady=4, sticky="w")
        ctk.CTkLabel(audio_box, text="Sensitivity", text_color=TEXT_MUTED).grid(row=2, column=0, padx=14, pady=4, sticky="w")
        sens = ctk.CTkSlider(audio_box, from_=0.5, to=3.5, height=14, progress_color=VIOLET, command=lambda v: setattr(self.reactive_engine, "audio_sensitivity", float(v)))
        sens.set(1.6)
        sens.grid(row=2, column=1, padx=14, pady=4, sticky="ew")
        ctk.CTkLabel(audio_box, text="Output Peak", text_color=TEXT_MUTED).grid(row=3, column=0, padx=14, pady=8, sticky="w")
        self.audio_meter = ctk.CTkProgressBar(audio_box, progress_color=CYAN, fg_color=BG_INPUT)
        self.audio_meter.set(0.0)
        self.audio_meter.grid(row=3, column=1, padx=14, pady=8, sticky="ew")

        amb_box = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        amb_box.grid(row=1, column=1, padx=(7, 0), sticky="nsew")
        amb_box.grid_columnconfigure(1, weight=1)
        self._bind_card_hover(amb_box)
        ctk.CTkLabel(amb_box, text="SCREEN / AMBIENT SYNC", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(row=0, column=0, columnspan=2, padx=14, pady=(10, 8), sticky="w")
        ctk.CTkLabel(amb_box, text="Smoothing", text_color=TEXT_MUTED).grid(row=1, column=0, padx=14, pady=4, sticky="w")
        sm = ctk.CTkSlider(amb_box, from_=0.0, to=0.85, height=14, progress_color=CYAN, command=lambda v: setattr(self.reactive_engine, "ambient_smoothing", float(v)))
        sm.set(0.45)
        sm.grid(row=1, column=1, padx=14, pady=4, sticky="ew")
        ctk.CTkLabel(amb_box, text="Throttle (ms)", text_color=TEXT_MUTED).grid(row=2, column=0, padx=14, pady=4, sticky="w")
        th = ctk.CTkSlider(amb_box, from_=120, to=500, height=14, progress_color=CYAN, command=lambda v: setattr(self.reactive_engine, "ambient_interval_ms", int(v)))
        th.set(180)
        th.grid(row=2, column=1, padx=14, pady=4, sticky="ew")
        ctk.CTkLabel(amb_box, text="Sample", text_color=TEXT_MUTED).grid(row=3, column=0, padx=14, pady=8, sticky="w")
        self.ambient_swatch = ctk.CTkFrame(amb_box, width=76, height=22, corner_radius=4, fg_color="#00E5FF")
        self.ambient_swatch.grid(row=3, column=1, padx=14, pady=8, sticky="w")

    # =========================================================================
    # Page 5: Game Mode & Profiles (2-Column Grid)
    # =========================================================================
    def _build_extras_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["extras"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        left.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(3, weight=1)
        self._bind_card_hover(left)

        ctk.CTkLabel(left, text="GAME MODE & PER-APP PROFILES", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(
            row=0, column=0, padx=14, pady=(10, 6), sticky="w"
        )
        ctk.CTkSwitch(
            left, text="Game Mode (Block Win, Alt+Tab, Alt+Esc)", variable=self.game_mode_var, progress_color=VIOLET, button_color=TEXT_PRIMARY, command=self._on_game_mode_toggle
        ).grid(row=1, column=0, padx=14, pady=(0, 6), sticky="w")

        def_row = ctk.CTkFrame(left, fg_color="transparent")
        def_row.grid(row=2, column=0, padx=14, pady=(0, 6), sticky="ew")
        ctk.CTkLabel(def_row, text="Default Desktop Profile:", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 6))
        self.default_prof_menu = ctk.CTkOptionMenu(
            def_row, values=[p.name for p in self.profiles] or ["Cyber Sky"], width=150, height=26, corner_radius=4, fg_color=BG_INPUT, button_color=BORDER, command=self._on_default_profile_change
        )
        if self.settings.default_profile:
            self.default_prof_menu.set(self.settings.default_profile)
        self.default_prof_menu.pack(side="left")

        add_rule = ctk.CTkFrame(left, fg_color="transparent")
        add_rule.grid(row=3, column=0, padx=14, pady=(0, 6), sticky="ew")
        self.app_match_entry = ctk.CTkEntry(add_rule, placeholder_text="App e.g. Code.exe", width=150, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER)
        self.app_match_entry.pack(side="left", padx=(0, 6))
        self.app_prof_menu = ctk.CTkOptionMenu(add_rule, values=[p.name for p in self.profiles] or ["Cyber Sky"], width=130, height=28, corner_radius=6, fg_color=BG_INPUT, button_color=VIOLET)
        self.app_prof_menu.pack(side="left", padx=(0, 6))
        ctk.CTkButton(add_rule, text="ADD RULE", width=80, height=28, corner_radius=4, fg_color=CYAN, hover_color=CYAN_HOVER, text_color="#FFFFFF", font=ctk.CTkFont(size=11, weight="bold"), command=self._add_app_rule).pack(side="left")

        self.app_rules_scroll = ctk.CTkScrollableFrame(left, fg_color=BG_CARD)
        self.app_rules_scroll.grid(row=4, column=0, padx=10, pady=(0, 10), sticky="nsew")

        right = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=6)
        right.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(right, text="SUITE PROFILES", font=ctk.CTkFont(size=11, weight="bold"), text_color=VIOLET).grid(
            row=0, column=0, padx=14, pady=(10, 6), sticky="w"
        )
        pa = ctk.CTkFrame(right, fg_color="transparent")
        pa.grid(row=1, column=0, padx=14, pady=(0, 6), sticky="ew")
        self.profile_name_entry = ctk.CTkEntry(pa, placeholder_text="Profile name...", width=180, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=BORDER)
        self.profile_name_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(pa, text="SAVE", width=82, height=28, corner_radius=6, fg_color=VIOLET, hover_color=VIOLET_HOVER, font=ctk.CTkFont(size=11, weight="bold"), command=self._save_current_profile).pack(side="left", padx=(0, 8))
        ctk.CTkButton(pa, text="DELETE", width=72, height=28, corner_radius=6, fg_color=BG_INPUT, border_color=ERROR_RED, border_width=1, text_color=ERROR_RED, font=ctk.CTkFont(size=11, weight="bold"), command=self._delete_selected_profile).pack(side="left")

        self.profiles_list_frame = ctk.CTkScrollableFrame(right, fg_color=BG_CARD)
        self.profiles_list_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="nsew")

    # =========================================================================
    # Page 6: Settings (2-Column Grid)
    # =========================================================================
    def _build_settings_tab(self) -> None:
        tab = ctk.CTkFrame(self.content_area, fg_color=BG_APP, corner_radius=0)
        tab.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._tabs["settings"] = tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        left.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        left.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(left)

        ctk.CTkLabel(left, text="HARDWARE SYNC & AUTO-START", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(
            row=0, column=0, padx=14, pady=(10, 6), sticky="w"
        )
        ctk.CTkSwitch(
            left, text="Auto-Sync with Keyboard Fn Keys (1.5s)", variable=self.auto_sync_var, progress_color=SUCCESS_GREEN, command=self._save_settings
        ).grid(row=1, column=0, padx=14, pady=3, sticky="w")
        ctk.CTkSwitch(
            left, text="Invert Speed Direction (1 ↔ 5)", variable=self.invert_speed_var, progress_color=VIOLET, command=self._on_invert_speed_toggle
        ).grid(row=2, column=0, padx=14, pady=3, sticky="w")
        ctk.CTkSwitch(
            left, text="Start minimized to System Tray with Windows", variable=self.autostart_var, progress_color=CYAN, command=self._on_autostart_toggle
        ).grid(row=3, column=0, padx=14, pady=3, sticky="w")
        ctk.CTkSwitch(
            left, text="Idle Sleep Dimmer (Wired RGB)", variable=self.idle_dim_var, progress_color=CYAN, button_color=SWITCH_KNOB, command=self._save_settings
        ).grid(row=4, column=0, padx=14, pady=(4, 2), sticky="w")
        ctk.CTkSwitch(
            left, text="Light Mode (Frosted Porcelain Theme)", variable=self.light_mode_var, progress_color=CYAN, button_color=SWITCH_KNOB, command=self._on_theme_switch_toggle
        ).grid(row=5, column=0, padx=14, pady=(2, 2), sticky="w")

        idle_row = ctk.CTkFrame(left, fg_color="transparent")
        idle_row.grid(row=6, column=0, padx=14, pady=(2, 10), sticky="ew")
        ctk.CTkLabel(idle_row, text="Idle Min:", text_color=TEXT_MUTED).pack(side="left", padx=(0, 4))
        idle_min_entry = ctk.CTkEntry(idle_row, textvariable=self.idle_min_var, width=46, height=26, corner_radius=4, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY, font=ctk.CTkFont(family="Consolas", size=11))
        idle_min_entry.pack(side="left", padx=(0, 10))
        idle_min_entry.bind("<FocusOut>", lambda _e: self._save_settings())
        ctk.CTkLabel(idle_row, text="Dim:", text_color=TEXT_MUTED).pack(side="left", padx=(0, 4))
        ctk.CTkSlider(idle_row, from_=0, to=100, variable=self.idle_bright_var, width=100, height=14, progress_color=CYAN, command=lambda _v: self._save_settings()).pack(side="left")

        right = ctk.CTkFrame(tab, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=18)
        right.grid(row=0, column=1, padx=(7, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        self._bind_card_hover(right)

        ctk.CTkLabel(right, text="GLOBAL HOTKEYS, BACKUP & ABOUT", font=ctk.CTkFont(size=11, weight="bold"), text_color=CYAN).grid(
            row=0, column=0, padx=14, pady=(10, 6), sticky="w"
        )

        hk_row = ctk.CTkFrame(right, fg_color="transparent")
        hk_row.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        ctk.CTkLabel(hk_row, text="Cycle Profile:", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 4))
        self.hotkey_cycle_entry = ctk.CTkEntry(hk_row, width=105, height=26, corner_radius=4, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY, font=ctk.CTkFont(family="Consolas", size=11))
        self.hotkey_cycle_entry.insert(0, self.settings.hotkey_cycle_profile)
        self.hotkey_cycle_entry.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(hk_row, text="Game Mode:", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 4))
        self.hotkey_game_entry = ctk.CTkEntry(hk_row, width=105, height=26, corner_radius=4, fg_color=BG_INPUT, border_color=BORDER, text_color=TEXT_PRIMARY, font=ctk.CTkFont(family="Consolas", size=11))
        self.hotkey_game_entry.insert(0, self.settings.hotkey_toggle_gamemode)
        self.hotkey_game_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(hk_row, text="SAVE", width=56, height=26, corner_radius=4, fg_color=CYAN, hover_color=CYAN_HOVER, text_color="#FFFFFF", font=ctk.CTkFont(size=11, weight="bold"), command=self._save_hotkeys).pack(side="left")

        bk_row = ctk.CTkFrame(right, fg_color="transparent")
        bk_row.grid(row=2, column=0, padx=14, pady=(0, 8), sticky="ew")
        ctk.CTkButton(
            bk_row, text="EXPORT JSON", width=116, height=28, corner_radius=4, fg_color=BG_INPUT, hover_color=HOVER_ROW, border_color=CYAN, border_width=1, text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11, weight="bold"), command=self._export_backup_ui
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            bk_row, text="IMPORT JSON", width=116, height=28, corner_radius=4, fg_color=BG_INPUT, hover_color=HOVER_ROW, border_color=BORDER, border_width=1, text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11, weight="bold"), command=self._import_backup_ui
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            bk_row, text="TO TRAY", width=80, height=28, corner_radius=4, fg_color=BG_INPUT, hover_color=HOVER_ROW, border_color=BORDER, border_width=1, text_color=TEXT_MUTED, font=ctk.CTkFont(size=11, weight="bold"), command=self.hide_to_tray
        ).pack(side="left")

        about_row = ctk.CTkFrame(right, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=4)
        about_row.grid(row=3, column=0, padx=14, pady=(2, 10), sticky="ew")
        ctk.CTkLabel(
            about_row,
            text=f"GK-995W Studio {APP_VERSION}  •  Verified IF2 Protocol (55 01/05/06/02)",
            font=ctk.CTkFont(family="Consolas", size=10),
            text_color=TEXT_MUTED,
        ).pack(side="left", padx=10, pady=6)
        ctk.CTkButton(
            about_row, text="GitHub Releases", width=110, height=22, corner_radius=4, fg_color="transparent", hover_color=HOVER_ROW, text_color=CYAN, font=ctk.CTkFont(size=11, weight="bold"), command=lambda: webbrowser.open(GITHUB_RELEASES_URL)
        ).pack(side="right", padx=8, pady=4)

    # =========================================================================
    # Connection State & Hardware Sync
    # =========================================================================
    def apply_connection_state(self, conn: ConnectionInfo) -> None:
        prev_mode = self._conn_info.mode if self._conn_info else None
        self._conn_info = conn
        self.hw_subtitle_label.configure(text=conn.subtitle)

        if conn.mode == "wired":
            self.conn_dot.configure(text_color=SUCCESS_GREEN)
            self.conn_mode_lbl.configure(text="WIRED USB-C", text_color=SUCCESS_GREEN)
            self.rgb_mode_banner.configure(text="FULL HARDWARE RGB", text_color=SUCCESS_GREEN)
            self.apply_btn.configure(
                state="normal",
                text="APPLY LIGHTING",
                fg_color=CYAN,
                text_color="#FFFFFF",
                border_color=APPLY_SHADOW_BG,
                border_width=1,
            )
            self.refresh_btn.configure(state="normal")
            self.reactive_seg.configure(state="normal")
        elif conn.mode == "dongle_os":
            self.conn_dot.configure(text_color=AMBER_WARN)
            self.conn_mode_lbl.configure(text="2.4GHZ DONGLE", text_color=AMBER_WARN)
            self.rgb_mode_banner.configure(text="OS MODE • RGB WIRED-ONLY", text_color=AMBER_WARN)
            self.apply_btn.configure(
                state="disabled",
                text="RGB WIRED-ONLY",
                fg_color=DISABLED_BTN_BG,
                text_color_disabled=DISABLED_BTN_TEXT,
                border_color=DISABLED_BTN_BORDER,
                border_width=1,
            )
            self.refresh_btn.configure(state="disabled")
            self.reactive_mode_var.set("Off")
            self.reactive_engine.stop()
            self.reactive_seg.configure(state="disabled")
            self.audio_meter.set(0.0)
            self.keyboard_canvas.clear_reactive_color()
        else:
            self.conn_dot.configure(text_color=SKY_BLUE)
            self.conn_mode_lbl.configure(text="BLUETOOTH", text_color=SKY_BLUE)
            self.rgb_mode_banner.configure(text="OS MODE • RGB WIRED-ONLY", text_color=SKY_BLUE)
            self.apply_btn.configure(
                state="disabled",
                text="RGB WIRED-ONLY",
                fg_color=DISABLED_BTN_BG,
                text_color_disabled=DISABLED_BTN_TEXT,
                border_color=DISABLED_BTN_BORDER,
                border_width=1,
            )
            self.refresh_btn.configure(state="disabled")
            self.reactive_mode_var.set("Off")
            self.reactive_engine.stop()
            self.reactive_seg.configure(state="disabled")
            self.audio_meter.set(0.0)
            self.keyboard_canvas.clear_reactive_color()

        if prev_mode != conn.mode:
            self.logger.info("Connection mode: %s (%s)", conn.mode, conn.subtitle)
            self._trigger_battery_check(conn.mode)

    def apply_battery_status(self, status: BatteryStatus) -> None:
        """Update the sidebar battery pill & progress bar."""
        self.batt_bar.stop()
        self.batt_val_label.configure(text=status.label)
        self.batt_hint_label.configure(text=status.hint)

        if status.state == "charging":
            self.batt_val_label.configure(text_color=CYAN)
            self.batt_bar.configure(mode="indeterminate", progress_color=CYAN)
            self.batt_bar.start()
        elif status.state == "normal" and status.percent is not None:
            self.batt_val_label.configure(text_color=CYAN)
            self.batt_bar.configure(mode="determinate", progress_color=CYAN)
            self.batt_bar.set(status.percent / 100.0)
        elif status.state == "low" and status.percent is not None:
            self.batt_val_label.configure(text_color=AMBER_WARN)
            self.batt_bar.configure(mode="determinate", progress_color=AMBER_WARN)
            self.batt_bar.set(status.percent / 100.0)
        elif status.state == "critical" and status.percent is not None:
            self.batt_val_label.configure(text_color=CYAN_HOVER)
            self.batt_bar.configure(mode="determinate", progress_color=CYAN_HOVER)
            self.batt_bar.set(status.percent / 100.0)
        else:
            self.batt_val_label.configure(text_color=TEXT_MUTED)
            self.batt_bar.configure(mode="determinate", progress_color=BORDER)
            self.batt_bar.set(0.0)

    def _trigger_battery_check(self, conn_mode: str) -> None:
        if self._exiting:
            return
        threading.Thread(
            target=self._worker_battery, args=(conn_mode,), daemon=True
        ).start()

    def _worker_battery(self, conn_mode: str) -> None:
        status = get_battery_status(conn_mode)
        if not self._exiting:
            try:
                self.after(0, lambda: self.apply_battery_status(status))
            except RuntimeError:
                pass

    def _poll_battery_async(self) -> None:
        if self._exiting:
            return
        mode = self._conn_info.mode if self._conn_info else "bluetooth_os"
        self._trigger_battery_check(mode)
        self._batt_job = self.after(45000, self._poll_battery_async)

    def _make_rgb_row(
        self, parent: ctk.CTkFrame, row: int, label: str, color: str, initial: int, cmd
    ) -> tuple[ctk.CTkSlider, ctk.CTkLabel]:
        ctk.CTkLabel(parent, text=label, width=16, font=ctk.CTkFont(family="Consolas", size=12, weight="bold"), text_color=color).grid(
            row=row, column=0, padx=(0, 8), pady=3
        )
        slider = ctk.CTkSlider(parent, from_=0, to=255, number_of_steps=255, height=14, progress_color=color, button_color=TEXT_PRIMARY, command=cmd)
        slider.set(initial)
        slider.grid(row=row, column=1, pady=3, sticky="ew")
        lbl = ctk.CTkLabel(parent, text=str(initial), width=32, font=ctk.CTkFont(family="Consolas", size=11, weight="bold"), text_color=TEXT_PRIMARY)
        lbl.grid(row=row, column=2, padx=(8, 0), pady=3, sticky="e")
        return slider, lbl

    def _sync_canvas_lighting(self) -> None:
        self.keyboard_canvas.set_lighting_state(
            mode_id=self.mode_id,
            r=self.r_val,
            g=self.g_val,
            b=self.b_val,
            brightness=self.brightness_val,
            speed=self.speed_val,
            auto_color=self.auto_color_var.get(),
        )

    def _on_color_view_change(self, view_name: str) -> None:
        if view_name == "Wheel & HSL":
            self.color_studio_panel.set_rgb(self.r_val, self.g_val, self.b_val)
            self.color_studio_panel.tkraise()
        else:
            self.rgb_sliders_frame.tkraise()
        self.update_idletasks()

    def _on_studio_color_change(self, r: int, g: int, b: int) -> None:
        if self._syncing_ui:
            return
        was = self._syncing_ui
        self._syncing_ui = True
        try:
            self.r_val, self.g_val, self.b_val = r, g, b
            self.r_slider.set(r)
            self.g_slider.set(g)
            self.b_slider.set(b)
            self.auto_color_var.set(False)
            self._update_color_preview(sync_studio=False)
        finally:
            self._syncing_ui = was
        self._maybe_live_apply()

    def _update_color_preview(self, sync_studio: bool = True) -> None:
        hex_str = f"#{self.r_val:02X}{self.g_val:02X}{self.b_val:02X}"
        self.color_swatch.configure(fg_color=hex_str)
        self.color_info_label.configure(text=f"{hex_str}   {self.r_val},{self.g_val},{self.b_val}")
        self.hex_entry.delete(0, "end")
        self.hex_entry.insert(0, hex_str)
        self.r_label.configure(text=str(self.r_val))
        self.g_label.configure(text=str(self.g_val))
        self.b_label.configure(text=str(self.b_val))
        self.reactive_engine.base_rgb = (self.r_val, self.g_val, self.b_val)
        self._sync_canvas_lighting()
        if sync_studio and hasattr(self, "color_studio_panel"):
            self.color_studio_panel.set_rgb(self.r_val, self.g_val, self.b_val)

    def _update_speed_note(self) -> None:
        if self.mode_id in FIXED_SPEED_MODES:
            self.speed_note_label.configure(text="Static mode locks speed to 1")
        else:
            self.speed_note_label.configure(text="Synced 1:1 with keyboard Fn+Speed")

    def _on_rgb_slider(self, _val: float) -> None:
        if self._syncing_ui:
            return
        self.r_val = int(round(self.r_slider.get()))
        self.g_val = int(round(self.g_slider.get()))
        self.b_val = int(round(self.b_slider.get()))
        self.auto_color_var.set(False)
        self._update_color_preview()
        self._maybe_live_apply()

    def _on_hex_submit(self) -> None:
        raw = self.hex_entry.get().strip().lstrip("#")
        if len(raw) != 6:
            self.status_label.configure(text="Invalid hex color (#RRGGBB).", text_color=ERROR_RED)
            return
        try:
            r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
        except ValueError:
            self.status_label.configure(text="Invalid hex characters.", text_color=ERROR_RED)
            return
        self._set_rgb_controls(r, g, b)
        self.auto_color_var.set(False)
        self._sync_canvas_lighting()
        self._maybe_live_apply()

    def _apply_preset(self, rgb: tuple[int, int, int]) -> None:
        self._set_rgb_controls(*rgb)
        self.auto_color_var.set(False)
        self._sync_canvas_lighting()
        self._maybe_live_apply()

    def _set_rgb_controls(self, r: int, g: int, b: int) -> None:
        was = self._syncing_ui
        self._syncing_ui = True
        self.r_val, self.g_val, self.b_val = r, g, b
        self.r_slider.set(r)
        self.g_slider.set(g)
        self.b_slider.set(b)
        self._update_color_preview()
        self._syncing_ui = was

    def _on_mode_change(self, label: str) -> None:
        if self._syncing_ui:
            return
        self.mode_id = self._label_to_id.get(label, 0x06)
        self.auto_color_var.set(False)
        self._update_speed_note()
        self._sync_canvas_lighting()
        self._maybe_live_apply()

    def _on_bright_slider(self, val: float) -> None:
        if self._syncing_ui:
            return
        self.brightness_val = int(round(val))
        self.bright_val_label.configure(text=str(self.brightness_val))
        self._sync_canvas_lighting()
        self._maybe_live_apply()

    def _on_speed_slider(self, val: float) -> None:
        if self._syncing_ui:
            return
        self.speed_val = int(round(val))
        self.speed_val_label.configure(text=str(self.speed_val))
        self._sync_canvas_lighting()
        self._maybe_live_apply()

    def _on_invert_speed_toggle(self) -> None:
        self._save_settings()
        self.refresh_status_async()

    def _maybe_live_apply(self) -> None:
        if self._syncing_ui or not self.live_apply_var.get():
            return
        if self._conn_info is not None and not self._conn_info.rgb_supported:
            return
        self._last_ui_write_ts = time.monotonic()
        if self._debounce_job is not None:
            self.after_cancel(self._debounce_job)
        self._debounce_job = self.after(150, self.apply_lighting_async)

    def refresh_status_async(self) -> None:
        if self._exiting:
            return
        self.refresh_btn.configure(state="disabled")
        threading.Thread(target=self._worker_refresh, daemon=True).start()

    def _worker_refresh(self) -> None:
        conn = self.client.detect_connection()
        if not conn.rgb_supported:
            if not self._exiting:
                self.after(0, lambda: self._on_os_mode_refresh(conn))
            return
        ok, state, msg = self.client.query_status()
        if not self._exiting:
            self.after(0, lambda: self._on_refresh_done(conn, ok, state, msg))

    def _on_os_mode_refresh(self, conn: ConnectionInfo) -> None:
        if self._exiting:
            return
        self.apply_connection_state(conn)
        self.status_label.configure(
            text=f"{conn.badge_text} — Windows remaps, macros & extras active.",
            text_color=AMBER_WARN if conn.mode == "dongle_os" else SKY_BLUE,
        )

    def _on_refresh_done(
        self, conn: ConnectionInfo, ok: bool, state: KeyboardState | None, msg: str
    ) -> None:
        if self._exiting:
            return
        self.apply_connection_state(conn)
        if ok and state is not None:
            self._sync_ui_from_state(state)
            mode_name = MODE_NAME_BY_ID.get(state.mode_id, f"0x{state.mode_id:02X}")
            ui_spd = speed_from_hw(state.speed, self.invert_speed_var.get())
            full_msg = (
                f"{msg}  |  Mode: {mode_name} (0x{state.mode_id:02X})  •  "
                f"Bright: {state.brightness}  •  Speed: {ui_spd}  •  RGB({state.r}, {state.g}, {state.b})"
            )
            self.status_label.configure(text=full_msg, text_color=TEXT_PRIMARY)
            self.logger.info(full_msg)
        else:
            self.status_label.configure(text=msg, text_color=AMBER_WARN)

    def _sync_ui_from_state(self, state: KeyboardState) -> None:
        self._syncing_ui = True
        try:
            self._set_rgb_controls(state.r, state.g, state.b)
            if state.mode_id in self._id_to_label:
                self.mode_id = state.mode_id
                self.mode_menu.set(self._id_to_label[state.mode_id])
            self.brightness_val = state.brightness
            self.bright_slider.set(state.brightness)
            self.bright_val_label.configure(text=str(state.brightness))

            ui_speed = speed_from_hw(state.speed, self.invert_speed_var.get())
            self.speed_val = ui_speed
            self.speed_slider.set(ui_speed)
            self.speed_val_label.configure(text=str(ui_speed))
            self.auto_color_var.set(state.auto_color)
            self._update_speed_note()
            self._sync_canvas_lighting()
        finally:
            self._syncing_ui = False

    def apply_lighting_async(self) -> None:
        if self._exiting:
            return
        if self._conn_info is not None and not self._conn_info.rgb_supported:
            self.status_label.configure(
                text=f"{self._conn_info.badge_text} — RGB requires Wired USB-C.", text_color=AMBER_WARN
            )
            return
        self._debounce_job = None
        self._last_ui_write_ts = time.monotonic()
        hw_speed = speed_to_hw(self.speed_val, self.invert_speed_var.get())
        args = (
            self.mode_id,
            self.r_val,
            self.g_val,
            self.b_val,
            self.brightness_val,
            hw_speed,
            self.auto_color_var.get(),
        )
        threading.Thread(target=self._worker_apply, args=args, daemon=True).start()

    def _worker_apply(
        self, mode_id: int, r: int, g: int, b: int, brightness: int, speed: int, auto_color: bool
    ) -> None:
        ok, msg = self.client.apply_lighting(mode_id, r, g, b, brightness, speed, auto_color)
        if not self._exiting:
            self.after(0, lambda: self._on_apply_done(ok, msg))

    def _on_apply_done(self, ok: bool, msg: str) -> None:
        if self._exiting:
            return
        self.status_label.configure(text=msg, text_color=TEXT_PRIMARY if ok else AMBER_WARN)

    def _poll_hardware_async(self) -> None:
        if self._exiting:
            return
        threading.Thread(target=self._worker_poll_hw, daemon=True).start()

    def _worker_poll_hw(self) -> None:
        if self.reactive_engine.mode != "off" or (time.monotonic() - self._last_ui_write_ts) < 1.2:
            if not self._exiting:
                self.after(0, self._schedule_next_poll)
            return

        conn = self.client.detect_connection_nonblocking()
        if conn is None:
            if not self._exiting:
                self.after(0, self._schedule_next_poll)
            return

        prev_mode = self._conn_info.mode if self._conn_info else None
        if not conn.rgb_supported:
            if not self._exiting:
                self.after(0, lambda: self._handle_os_mode_poll(conn, prev_mode))
            return

        if prev_mode != "wired" or self.auto_sync_var.get():
            ok, state, _ = self.client.query_status(blocking=False)
            if not self._exiting:
                self.after(0, lambda: self._handle_wired_polled(conn, prev_mode, ok, state))
        else:
            if not self._exiting:
                self.after(0, self._schedule_next_poll)

    def _handle_os_mode_poll(self, conn: ConnectionInfo, prev_mode: str | None) -> None:
        if self._exiting:
            return
        if prev_mode != conn.mode:
            self.apply_connection_state(conn)
            self.status_label.configure(
                text=f"{conn.badge_text} — Windows remaps, macros & extras active.",
                text_color=AMBER_WARN if conn.mode == "dongle_os" else SKY_BLUE,
            )
        self._schedule_next_poll()

    def _handle_wired_polled(
        self, conn: ConnectionInfo, prev_mode: str | None, ok: bool, state: KeyboardState | None
    ) -> None:
        if self._exiting:
            return
        if prev_mode != "wired":
            self.apply_connection_state(conn)
        if ok and state is not None:
            ui_speed = speed_from_hw(state.speed, self.invert_speed_var.get())
            changed = (
                prev_mode != "wired"
                or state.mode_id != self.mode_id
                or state.brightness != self.brightness_val
                or ui_speed != self.speed_val
                or (state.r, state.g, state.b) != (self.r_val, self.g_val, self.b_val)
                or state.auto_color != self.auto_color_var.get()
            )
            if changed and (time.monotonic() - self._last_ui_write_ts) >= 1.2:
                self._sync_ui_from_state(state)
                if prev_mode != "wired":
                    self.status_label.configure(
                        text="Wired USB-C connected — synced with keyboard.", text_color=SUCCESS_GREEN
                    )
        self._schedule_next_poll()

    def _schedule_next_poll(self) -> None:
        if not self._exiting:
            self._poll_job = self.after(1500, self._poll_hardware_async)

    # =========================================================================
    # Remap, Macro, Reactive & Extras Logic
    # =========================================================================
    def _push_input_config(self) -> None:
        self.input_engine.update_config(
            remaps_base=self.remaps_base,
            remaps_layer2=self.remaps_layer2,
            layer_trigger_key=self.layer_trigger_key,
            layer_trigger_mode=self.layer_trigger_mode,
            macros=self.macros,
            game_mode=self.game_mode_var.get(),
        )
        self._refresh_keyboard_badges()

    def _on_pause_remaps_toggle(self) -> None:
        self.input_engine.paused = self.pause_remaps_var.get()
        state_txt = "PAUSED" if self.input_engine.paused else "ACTIVE"
        self.status_label.configure(
            text=f"Key remaps & macros {state_txt}.",
            text_color=AMBER_WARN if self.input_engine.paused else TEXT_PRIMARY,
        )
        self.show_toast("KEY REMAPS", f"Remaps & macros {state_txt}", AMBER_WARN if self.input_engine.paused else SUCCESS_GREEN)
        self._refresh_tray_menu()

    def _reset_all_remaps(self) -> None:
        self.remaps_base.clear()
        self.remaps_layer2.clear()
        self.input_engine.reset_all_remaps()
        self._render_remap_list()
        self._refresh_keyboard_badges()
        self.status_label.configure(text="All key remaps cleared.", text_color=TEXT_PRIMARY)
        self.show_toast("KEY REMAPS", "All key remaps reset", CYAN)

    def _on_layer_cfg_change(self, _v: str) -> None:
        self.layer_trigger_key = self.layer_trig_menu.get()
        self.layer_trigger_mode = self.layer_mode_menu.get()
        self._push_input_config()

    def _on_remap_action_type_change(self, action_type: str) -> None:
        if action_type == "media":
            self.remap_target_entry.configure(values=MEDIA_KEY_NAMES)
            self.remap_target_entry.set("VolumeMute")
        elif action_type == "shortcut":
            self.remap_target_entry.configure(values=["Ctrl+C", "Ctrl+V", "Ctrl+Z", "Alt+F4"])
            self.remap_target_entry.set("Ctrl+C")
        elif action_type == "disable":
            self.remap_target_entry.configure(values=[""])
            self.remap_target_entry.set("")
        else:
            self.remap_target_entry.configure(values=ALL_KEY_NAMES)
            self.remap_target_entry.set("Esc")

    def _add_remap(self) -> None:
        src = self.remap_from_menu.get()
        atype = self.remap_action_menu.get()
        target = self.remap_target_entry.get().strip()
        if atype != "disable" and not target:
            return
        target_map = (
            self.remaps_layer2
            if self.current_edit_layer.get() == "Fn Custom Layer"
            else self.remaps_base
        )
        target_map[src] = {"type": atype, "target": target}
        self._push_input_config()
        self._render_remap_list()

    def _remove_remap(self, layer_name: str, src: str) -> None:
        target_map = self.remaps_layer2 if layer_name == "Fn Custom Layer" else self.remaps_base
        target_map.pop(src, None)
        self._push_input_config()
        self._render_remap_list()

    def _render_remap_list(self) -> None:
        for w in self.remap_scroll.winfo_children():
            w.destroy()
        layer_name = self.current_edit_layer.get()
        target_map = self.remaps_layer2 if layer_name == "Fn Custom Layer" else self.remaps_base
        if not target_map:
            ctk.CTkLabel(
                self.remap_scroll, text=f"No remaps in {layer_name}. Click any key above to select.", text_color=TEXT_DIM
            ).pack(anchor="w", padx=8, pady=8)
            return
        for src, rule in target_map.items():
            row = ctk.CTkFrame(self.remap_scroll, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=4)
            row.pack(fill="x", padx=4, pady=3)
            desc = "Disabled" if rule["type"] == "disable" else f"{rule['type'].upper()}: {rule['target']}"
            ctk.CTkLabel(
                row, text=f"{src}  ->  {desc}", font=ctk.CTkFont(family="Consolas", size=12, weight="bold"), text_color=TEXT_PRIMARY
            ).pack(side="left", padx=10, pady=5)
            ctk.CTkButton(
                row,
                text="×",
                width=26,
                height=22,
                fg_color="transparent",
                hover_color=DANGER_BG,
                text_color=ERROR_RED,
                command=lambda k=src, ln=layer_name: self._remove_remap(ln, k),
            ).pack(side="right", padx=6, pady=4)

    def _toggle_macro_record(self) -> None:
        if not self._is_recording:
            self._is_recording = True
            self.editing_macro_steps.clear()
            self._render_macro_steps()
            self.record_btn.configure(text="■ STOP")
            self.input_engine.start_recording(
                lambda step: self.after(0, lambda s=step: self._on_recorded_step(s))
            )
        else:
            self._is_recording = False
            self.input_engine.stop_recording()
            self.record_btn.configure(text="● RECORD")

    def _on_recorded_step(self, step: dict[str, Any]) -> None:
        if len(self.editing_macro_steps) < 120:
            self.editing_macro_steps.append(step)
            self._render_macro_steps()

    def _add_macro_step_manual(self) -> None:
        try:
            delay = max(0, int(self.step_delay_entry.get().strip() or "0"))
        except ValueError:
            delay = 30
        self.editing_macro_steps.append(
            {"key": self.step_key_menu.get(), "action": self.step_action_menu.get(), "delay_ms": delay}
        )
        self._render_macro_steps()

    def _clear_macro_steps(self) -> None:
        self.editing_macro_steps.clear()
        self._render_macro_steps()

    def _save_macro(self) -> None:
        name = self.macro_name_entry.get().strip()
        trig = self.macro_trig_entry.get().strip()
        if not name or not trig:
            self.status_label.configure(text="Enter both macro name and trigger key.", text_color=ERROR_RED)
            return
        new_m = {
            "name": name,
            "trigger": trig,
            "mode": self.macro_mode_menu.get(),
            "steps": list(self.editing_macro_steps),
        }
        self.macros = [m for m in self.macros if m.get("name", "").lower() != name.lower()]
        self.macros.append(new_m)
        self._push_input_config()
        self._render_macro_lists()
        self.status_label.configure(text=f"Saved macro '{name}' ({trig}).", text_color=SUCCESS_GREEN)

    def _load_macro_into_editor(self, macro: dict[str, Any]) -> None:
        self.macro_name_entry.delete(0, "end")
        self.macro_name_entry.insert(0, str(macro.get("name", "")))
        self.macro_trig_entry.delete(0, "end")
        self.macro_trig_entry.insert(0, str(macro.get("trigger", "")))
        self.macro_mode_menu.set(str(macro.get("mode", "single")))
        self.editing_macro_steps = list(macro.get("steps") or [])
        self._render_macro_steps()

    def _delete_macro(self, name: str) -> None:
        self.macros = [m for m in self.macros if m.get("name") != name]
        self._push_input_config()
        self._render_macro_lists()

    def _render_macro_lists(self) -> None:
        for w in self.macro_list_scroll.winfo_children():
            w.destroy()
        if not self.macros:
            ctk.CTkLabel(self.macro_list_scroll, text="No macros saved.", text_color=TEXT_DIM).pack(
                anchor="w", padx=6, pady=6
            )
        for m in self.macros:
            row = ctk.CTkFrame(self.macro_list_scroll, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=4)
            row.pack(fill="x", pady=3)
            ctk.CTkButton(
                row,
                text=f"{m['name']} [{m['trigger']}]",
                anchor="w",
                fg_color="transparent",
                hover_color=HOVER_ROW,
                font=ctk.CTkFont(family="Consolas", size=11),
                command=lambda mac=m: self._load_macro_into_editor(mac),
            ).pack(side="left", fill="x", expand=True, padx=4, pady=2)
            ctk.CTkButton(
                row, text="×", width=26, fg_color="transparent", text_color=ERROR_RED, command=lambda n=m["name"]: self._delete_macro(n)
            ).pack(side="right", padx=4)
        self._render_macro_steps()

    def _render_macro_steps(self) -> None:
        for w in self.macro_steps_scroll.winfo_children():
            w.destroy()
        if not self.editing_macro_steps:
            ctk.CTkLabel(
                self.macro_steps_scroll, text="No steps yet. Record or add steps.", text_color=TEXT_DIM
            ).pack(anchor="w", padx=10, pady=8)
            return
        for idx, s in enumerate(self.editing_macro_steps, start=1):
            ctk.CTkLabel(
                self.macro_steps_scroll,
                text=f"{idx:02d}.  {s['delay_ms']:>4} ms  ->  {s['key']} ({s['action']})",
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color=TEXT_PRIMARY,
            ).pack(anchor="w", padx=10, pady=2)

    def _on_reactive_mode_change(self, label: str) -> None:
        self.cpu_readout_label.configure(text="")
        if label == "Audio / Music Sync":
            self.reactive_engine.start("audio")
            self.status_label.configure(text="Audio / Music Sync active.", text_color=VIOLET)
        elif label == "Screen / Ambient Sync":
            self.reactive_engine.start("ambient")
            self.status_label.configure(text="Screen / Ambient Color Sync active.", text_color=CYAN)
        elif label == "CPU Temp Sync":
            self.reactive_engine.start("cpu")
            self.status_label.configure(text="CPU Temp Sync active (Green -> Amber -> ROG Red).", text_color=SUCCESS_GREEN)
        else:
            self.reactive_engine.stop()
            self.audio_meter.set(0.0)
            self.keyboard_canvas.clear_reactive_color()
            self.status_label.configure(text="Reactive lighting stopped.", text_color=TEXT_MUTED)

    def _on_cpu_reading_thread(self, label: str) -> None:
        if not self._exiting:
            try:
                self.after(0, lambda: self.cpu_readout_label.configure(text=f"CPU: {label}"))
            except RuntimeError:
                pass

    def _on_reactive_sample_thread(self, r: int, g: int, b: int, level: float) -> None:
        if not self._exiting:
            self.after(0, lambda: self._update_reactive_ui(r, g, b, level))

    def _update_reactive_ui(self, r: int, g: int, b: int, level: float) -> None:
        if self._exiting:
            return
        self.audio_meter.set(max(0.0, min(1.0, level)))
        self.ambient_swatch.configure(fg_color=f"#{r:02X}{g:02X}{b:02X}")
        self.keyboard_canvas.set_reactive_color(r, g, b, int(50 + 205 * max(0.0, min(1.0, level))))

    def _on_reactive_error_thread(self, msg: str) -> None:
        if not self._exiting:
            self.after(0, lambda: self.status_label.configure(text=msg, text_color=ERROR_RED))

    def _on_game_mode_toggle(self) -> None:
        self._push_input_config()
        self._refresh_tray_menu()
        state_str = "ON" if self.game_mode_var.get() else "OFF"
        self.status_label.configure(text=f"Game Mode {state_str}.", text_color=VIOLET)
        self.show_toast("GAME MODE", f"Game Mode {state_str}", CYAN if self.game_mode_var.get() else TEXT_MUTED)

    def show_toast(self, title: str, message: str, accent: str = CYAN) -> None:
        """Show a sleek non-blocking corner OSD toast notification."""
        if self._exiting:
            return
        try:
            if self._toast_job is not None:
                self.after_cancel(self._toast_job)
                self._toast_job = None
            if self._toast_win is not None and self._toast_win.winfo_exists():
                self._toast_win.destroy()

            toast = ctk.CTkToplevel(self)
            toast.overrideredirect(True)
            toast.attributes("-topmost", True)
            toast.configure(fg_color=BG_CARD)

            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            tw, th = 290, 58
            toast.geometry(f"{tw}x{th}+{sw - tw - 18}+{sh - th - 58}")

            bar = ctk.CTkFrame(toast, width=4, fg_color=accent, corner_radius=0)
            bar.pack(side="left", fill="y")
            body = ctk.CTkFrame(toast, fg_color=BG_CARD, corner_radius=0)
            body.pack(side="left", fill="both", expand=True, padx=10, pady=6)
            ctk.CTkLabel(body, text=title, font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=accent, anchor="w").pack(fill="x")
            ctk.CTkLabel(body, text=message, font=ctk.CTkFont(family="Consolas", size=11), text_color=TEXT_PRIMARY, anchor="w").pack(fill="x")

            self._toast_win = toast
            self._toast_job = self.after(2200, self._close_toast)
        except Exception:
            pass

    def _close_toast(self) -> None:
        self._toast_job = None
        if self._toast_win is not None:
            try:
                self._toast_win.destroy()
            except Exception:
                pass
            self._toast_win = None

    def _launch_eyedropper(self) -> None:
        """Capture screen and pick any pixel as a solid RGB color."""
        try:
            shot = ImageGrab.grab()
        except Exception as exc:
            self.status_label.configure(text=f"Eyedropper error: {exc}", text_color=ERROR_RED)
            return

        overlay = ctk.CTkToplevel(self)
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        w, h = shot.size
        overlay.geometry(f"{w}x{h}+0+0")
        overlay.configure(cursor="crosshair")

        tk_img = ImageTk.PhotoImage(shot)
        canvas = ctk.CTkCanvas(overlay, width=w, height=h, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_image(0, 0, anchor="nw", image=tk_img)
        canvas._img_ref = tk_img  # keep reference

        def _pick(event) -> None:
            px = max(0, min(w - 1, int(event.x)))
            py = max(0, min(h - 1, int(event.y)))
            rgb = shot.getpixel((px, py))[:3]
            overlay.destroy()
            self._set_rgb_controls(*rgb)
            self.auto_color_var.set(False)
            self._sync_canvas_lighting()
            self.apply_lighting_async()
            self.show_toast("EYEDROPPER", f"Picked RGB{rgb}", f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}")

        canvas.bind("<Button-1>", _pick)
        overlay.bind("<Escape>", lambda _e: overlay.destroy())
        overlay.focus_force()

    def _register_global_hotkeys(self) -> None:
        self.input_engine.set_global_hotkeys(
            {
                "cycle_profile": (
                    self.settings.hotkey_cycle_profile,
                    lambda: self.after(0, self._hotkey_cycle_profile),
                ),
                "toggle_gamemode": (
                    self.settings.hotkey_toggle_gamemode,
                    lambda: self.after(0, self._hotkey_toggle_gamemode),
                ),
            }
        )

    def _hotkey_cycle_profile(self) -> None:
        if not self.profiles:
            return
        names = [p.name for p in self.profiles]
        idx = (names.index(self.active_profile_name) + 1) % len(names) if self.active_profile_name in names else 0
        prof = self.profiles[idx]
        self.load_and_apply_profile(prof)
        self.show_toast("PROFILE SWITCHED", prof.name, CYAN)

    def _hotkey_toggle_gamemode(self) -> None:
        self.game_mode_var.set(not self.game_mode_var.get())
        self._on_game_mode_toggle()

    def _save_hotkeys(self) -> None:
        self.settings.hotkey_cycle_profile = self.hotkey_cycle_entry.get().strip() or "Ctrl+Alt+L"
        self.settings.hotkey_toggle_gamemode = self.hotkey_game_entry.get().strip() or "Ctrl+Alt+G"
        self._save_settings()
        self._register_global_hotkeys()
        self.show_toast("HOTKEYS SAVED", f"{self.settings.hotkey_cycle_profile} | {self.settings.hotkey_toggle_gamemode}", SUCCESS_GREEN)

    def _on_autostart_toggle(self) -> None:
        enabled = self.autostart_var.get()
        ok, msg = set_autostart(enabled)
        if not ok:
            self.autostart_var.set(not enabled)
            self.status_label.configure(text=msg, text_color=ERROR_RED)
            return
        self.settings.autostart_enabled = enabled
        self._save_settings()
        self.status_label.configure(text=msg, text_color=SUCCESS_GREEN if enabled else TEXT_MUTED)

    def _on_default_profile_change(self, name: str) -> None:
        self.settings.default_profile = name
        self._save_settings()

    def _export_backup_ui(self) -> None:
        path_str = filedialog.asksaveasfilename(
            title="Export GK-995W Studio Backup",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            initialfile="gk995w_studio_backup.json",
        )
        if not path_str:
            return
        try:
            export_backup(Path(path_str), self.profile_store, self.settings)
            self.status_label.configure(text=f"Exported backup to {path_str}", text_color=SUCCESS_GREEN)
            self.show_toast("BACKUP EXPORTED", Path(path_str).name, SUCCESS_GREEN)
        except Exception as exc:
            self.status_label.configure(text=f"Export failed: {exc}", text_color=ERROR_RED)

    def _import_backup_ui(self) -> None:
        path_str = filedialog.askopenfilename(
            title="Import GK-995W Studio Backup",
            filetypes=[("JSON files", "*.json")],
        )
        if not path_str:
            return
        try:
            profs, settings = import_backup(Path(path_str), self.profile_store, self.settings_store)
            self.profiles = profs
            self.settings = settings
            self.auto_sync_var.set(settings.auto_sync_hw)
            self.invert_speed_var.set(settings.invert_speed)
            self.idle_dim_var.set(settings.idle_dim_enabled)
            self.idle_min_var.set(str(settings.idle_minutes))
            self.idle_bright_var.set(settings.idle_brightness)
            self.hotkey_cycle_entry.delete(0, "end")
            self.hotkey_cycle_entry.insert(0, settings.hotkey_cycle_profile)
            self.hotkey_game_entry.delete(0, "end")
            self.hotkey_game_entry.insert(0, settings.hotkey_toggle_gamemode)
            self.set_theme(settings.theme, save=False)
            self._register_global_hotkeys()
            self._render_app_rules()
            self._render_profile_buttons()
            self._refresh_tray_menu()
            self.status_label.configure(text=f"Imported backup ({len(profs)} profiles).", text_color=SUCCESS_GREEN)
            self.show_toast("BACKUP IMPORTED", f"Loaded {len(profs)} profiles", SUCCESS_GREEN)
        except Exception as exc:
            self.status_label.configure(text=f"Import failed: {exc}", text_color=ERROR_RED)

    def toggle_theme(self) -> None:
        """Toggle instantly between Dark Mode and Light Mode."""
        self.set_theme("light" if self.theme_mode == "dark" else "dark", save=True)

    def _on_theme_switch_toggle(self) -> None:
        self.set_theme("light" if self.light_mode_var.get() else "dark", save=True)

    def _sync_theme_backgrounds(self, mode: str) -> None:
        """Batch-sync internal Tkinter canvases for zero-flash Light/Dark transitions."""
        idx = 0 if mode == "light" else 1
        app_bg = BG_APP[idx]
        card_bg = BG_CARD[idx]
        input_bg = BG_INPUT[idx]
        try:
            self.configure(fg_color=BG_APP)
        except Exception:
            pass
        for frame in (self.content_area, *self._tabs.values()):
            try:
                frame.configure(fg_color=BG_APP)
                if hasattr(frame, "_canvas"):
                    frame._canvas.configure(bg=app_bg)
            except Exception:
                pass
        for frame_name in ("color_mode_host", "rgb_sliders_frame"):
            fr = getattr(self, frame_name, None)
            if fr is not None:
                try:
                    fr.configure(fg_color=BG_CARD)
                    if hasattr(fr, "_canvas"):
                        fr._canvas.configure(bg=card_bg)
                except Exception:
                    pass
        for scroller_name, bg_hex in (
            ("remap_scroll", card_bg),
            ("macro_list_scroll", card_bg),
            ("app_rules_scroll", card_bg),
            ("profiles_list_frame", card_bg),
            ("macro_steps_scroll", input_bg),
        ):
            scroller = getattr(self, scroller_name, None)
            if scroller is not None and hasattr(scroller, "_parent_canvas"):
                try:
                    scroller._parent_canvas.configure(bg=bg_hex)
                except Exception:
                    pass
        self.update_idletasks()

    def set_theme(self, mode: str, save: bool = True) -> None:
        """Apply Light or Dark theme across all widgets, DWM backdrop, and 68-key canvas."""
        norm = "light" if str(mode).lower() == "light" else "dark"
        self.theme_mode = norm
        self.light_mode_var.set(norm == "light")
        ctk.set_appearance_mode(norm)
        self._apply_windows_glass_effect(norm)
        self._sync_theme_backgrounds(norm)
        if hasattr(self, "theme_toggle_btn"):
            self.theme_toggle_btn.configure(
                text="☀ Light" if norm == "light" else "☾ Dark"
            )
        if hasattr(self, "keyboard_canvas"):
            self.keyboard_canvas.set_theme(norm)
        if hasattr(self, "color_studio_panel"):
            self.color_studio_panel.set_theme(norm)
        self.select_tab(self._active_tab, animate=False)
        if save:
            self.settings.theme = norm
            self.settings_store.save(self.settings)

    def _save_settings(self) -> None:
        try:
            idle_m = max(1, min(120, int(self.idle_min_var.get().strip() or "5")))
        except ValueError:
            idle_m = 5
        self.settings.auto_sync_hw = self.auto_sync_var.get()
        self.settings.invert_speed = self.invert_speed_var.get()
        self.settings.idle_dim_enabled = self.idle_dim_var.get()
        self.settings.idle_minutes = idle_m
        self.settings.idle_brightness = int(self.idle_bright_var.get())
        self.settings.theme = self.theme_mode
        self.settings_store.save(self.settings)

    def _add_app_rule(self) -> None:
        match_str = self.app_match_entry.get().strip()
        prof_name = self.app_prof_menu.get().strip()
        if not match_str or not prof_name:
            return
        self.settings.app_rules = [
            r for r in self.settings.app_rules if r.get("match", "").lower() != match_str.lower()
        ]
        self.settings.app_rules.append({"match": match_str, "profile": prof_name})
        self.app_match_entry.delete(0, "end")
        self._save_settings()
        self._render_app_rules()

    def _remove_app_rule(self, match_str: str) -> None:
        self.settings.app_rules = [r for r in self.settings.app_rules if r.get("match") != match_str]
        self._save_settings()
        self._render_app_rules()

    def _render_app_rules(self) -> None:
        for w in self.app_rules_scroll.winfo_children():
            w.destroy()
        for r in self.settings.app_rules:
            row = ctk.CTkFrame(self.app_rules_scroll, fg_color=BG_INPUT, border_color=BORDER, border_width=1, corner_radius=4)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(
                row, text=f"{r['match']}  ->  {r['profile']}", font=ctk.CTkFont(family="Consolas", size=11), text_color=TEXT_PRIMARY
            ).pack(side="left", padx=10, pady=4)
            ctk.CTkButton(
                row, text="×", width=26, fg_color="transparent", text_color=ERROR_RED, command=lambda m=r["match"]: self._remove_app_rule(m)
            ).pack(side="right", padx=6)

    def _poll_extras(self) -> None:
        if self._exiting:
            return
        if self.settings.app_rules:
            exe, title = get_foreground_app()
            haystack = f"{exe} {title}".lower()
            if "gk-995w studio" not in haystack:
                matched_prof: str | None = None
                for rule in self.settings.app_rules:
                    m = rule.get("match", "").lower()
                    if m and m in haystack:
                        matched_prof = rule.get("profile")
                        break
                if matched_prof and matched_prof != self._last_matched_app_profile:
                    self._last_matched_app_profile = matched_prof
                    for p in self.profiles:
                        if p.name.lower() == matched_prof.lower():
                            self.load_and_apply_profile(p)
                            self.show_toast("AUTO-PROFILE", f"{exe or 'App'} -> {p.name}", CYAN)
                            break
                elif matched_prof is None and self._last_matched_app_profile is not None:
                    self._last_matched_app_profile = None
                    fallback_name = self.settings.default_profile or (self.profiles[0].name if self.profiles else "")
                    for p in self.profiles:
                        if p.name.lower() == fallback_name.lower():
                            self.load_and_apply_profile(p)
                            self.show_toast("DESKTOP RESTORE", f"Restored {p.name}", SUCCESS_GREEN)
                            break

        if (
            self.idle_dim_var.get()
            and self.reactive_engine.mode == "off"
            and self._conn_info is not None
            and self._conn_info.rgb_supported
        ):
            try:
                threshold_s = max(1, int(self.idle_min_var.get().strip() or "5")) * 60.0
            except ValueError:
                threshold_s = 300.0
            idle_s = get_idle_seconds()
            if not self._idle_dimmed and idle_s >= threshold_s:
                self._idle_dimmed = True
                self._pre_idle_brightness = self.brightness_val
                dim_b = int(self.idle_bright_var.get())
                hw_spd = speed_to_hw(self.speed_val, self.invert_speed_var.get())
                threading.Thread(
                    target=self.client.apply_lighting,
                    args=(self.mode_id, self.r_val, self.g_val, self.b_val, dim_b, hw_spd, self.auto_color_var.get()),
                    daemon=True,
                ).start()
            elif self._idle_dimmed and idle_s < 2.0:
                self._idle_dimmed = False
                hw_spd = speed_to_hw(self.speed_val, self.invert_speed_var.get())
                threading.Thread(
                    target=self.client.apply_lighting,
                    args=(self.mode_id, self.r_val, self.g_val, self.b_val, self._pre_idle_brightness, hw_spd, self.auto_color_var.get()),
                    daemon=True,
                ).start()

        self._extras_job = self.after(2000, self._poll_extras)

    def _on_quick_profile_select(self, name: str) -> None:
        for p in self.profiles:
            if p.name == name:
                self.load_and_apply_profile(p)
                break

    def _render_profile_buttons(self) -> None:
        for w in self.profiles_list_frame.winfo_children():
            w.destroy()
        names = [p.name for p in self.profiles] or ["Cyber Sky"]
        self.app_prof_menu.configure(values=names)
        if self.app_prof_menu.get() not in names:
            self.app_prof_menu.set(names[0])
        self.default_prof_menu.configure(values=names)
        if self.settings.default_profile in names:
            self.default_prof_menu.set(self.settings.default_profile)
        elif self.default_prof_menu.get() not in names:
            self.default_prof_menu.set(names[0])
        self.quick_profile_menu.configure(values=names)
        if self.active_profile_name in names:
            self.quick_profile_menu.set(self.active_profile_name)

        for prof in self.profiles:
            hex_col = f"#{prof.r:02X}{prof.g:02X}{prof.b:02X}"
            is_active = (
                self.active_profile_name is not None
                and prof.name.lower() == self.active_profile_name.lower()
            )
            ctk.CTkButton(
                self.profiles_list_frame,
                text=f"● {prof.name}  ({MODE_NAME_BY_ID.get(prof.mode_id, '')})",
                height=30,
                anchor="w",
                corner_radius=4,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                fg_color=HOVER_ROW if is_active else BG_INPUT,
                hover_color=PROFILE_HOVER,
                text_color=TEXT_PRIMARY,
                border_color=CYAN if is_active else (("#CBD5E1", "#FFFFFF") if hex_col == "#FFFFFF" else hex_col),
                border_width=2 if is_active else 1,
                command=lambda p=prof: self.load_and_apply_profile(p),
            ).pack(fill="x", padx=4, pady=3)

    def load_and_apply_profile(self, profile: LightingProfile) -> None:
        self.active_profile_name = profile.name
        self.profile_name_entry.delete(0, "end")
        self.profile_name_entry.insert(0, profile.name)
        self.quick_profile_menu.set(profile.name)

        self._syncing_ui = True
        try:
            self._set_rgb_controls(profile.r, profile.g, profile.b)
            if profile.mode_id in self._id_to_label:
                self.mode_id = profile.mode_id
                self.mode_menu.set(self._id_to_label[profile.mode_id])
            self.brightness_val = profile.brightness
            self.bright_slider.set(profile.brightness)
            self.bright_val_label.configure(text=str(profile.brightness))
            self.speed_val = profile.speed
            self.speed_slider.set(profile.speed)
            self.speed_val_label.configure(text=str(profile.speed))
            self.auto_color_var.set(profile.auto_color)
            self._update_speed_note()
            self._sync_canvas_lighting()

            self.remaps_base = dict(profile.remaps_base)
            self.remaps_layer2 = dict(profile.remaps_layer2)
            self.layer_trigger_key = profile.layer_trigger_key
            self.layer_trigger_mode = profile.layer_trigger_mode
            self.layer_trig_menu.set(self.layer_trigger_key)
            self.layer_mode_menu.set(self.layer_trigger_mode)
            self.macros = list(profile.macros)
            self.game_mode_var.set(profile.game_mode)
        finally:
            self._syncing_ui = False

        self._push_input_config()
        self._render_remap_list()
        self._render_macro_lists()
        self._render_profile_buttons()
        self._refresh_tray_menu()
        if self._conn_info is not None and not self._conn_info.rgb_supported:
            self.status_label.configure(
                text=f"Profile '{profile.name}' loaded (OS Mode — Remaps/Macros/Game Mode active).",
                text_color=AMBER_WARN,
            )
        else:
            self.apply_lighting_async()

    def _save_current_profile(self) -> None:
        name = self.profile_name_entry.get().strip()
        if not name:
            self.status_label.configure(text="Enter a profile name.", text_color=ERROR_RED)
            return
        prof = LightingProfile(
            name=name,
            mode_id=self.mode_id,
            r=self.r_val,
            g=self.g_val,
            b=self.b_val,
            brightness=self.brightness_val,
            speed=self.speed_val,
            auto_color=self.auto_color_var.get(),
            remaps_base=dict(self.remaps_base),
            remaps_layer2=dict(self.remaps_layer2),
            layer_trigger_key=self.layer_trigger_key,
            layer_trigger_mode=self.layer_trigger_mode,
            macros=list(self.macros),
            game_mode=self.game_mode_var.get(),
        )
        self.profiles = self.profile_store.save(prof)
        self.active_profile_name = prof.name
        self._render_profile_buttons()
        self._refresh_tray_menu()
        self.status_label.configure(text=f"Saved profile '{prof.name}'.", text_color=SUCCESS_GREEN)

    def _delete_selected_profile(self) -> None:
        name = self.profile_name_entry.get().strip() or (self.active_profile_name or "")
        if not name:
            return
        self.profiles = self.profile_store.delete(name)
        if self.active_profile_name and self.active_profile_name.lower() == name.lower():
            self.active_profile_name = None
        self.profile_name_entry.delete(0, "end")
        self._render_profile_buttons()
        self._refresh_tray_menu()

    # =========================================================================
    # System Tray
    # =========================================================================
    def _build_tray_menu(self) -> pystray.Menu:
        def profile_items():
            if not self.profiles:
                return [pystray.MenuItem("(No saved profiles)", lambda _i, _j: None, enabled=False)]
            return [
                pystray.MenuItem(
                    p.name,
                    lambda _icon, _item, prof=p: self.after(
                        0, lambda: self.load_and_apply_profile(prof)
                    ),
                )
                for p in self.profiles
            ]

        def toggle_game(_icon, _item) -> None:
            def _do():
                self.game_mode_var.set(not self.game_mode_var.get())
                self._on_game_mode_toggle()
            self.after(0, _do)

        def toggle_pause(_icon, _item) -> None:
            def _do():
                self.pause_remaps_var.set(not self.pause_remaps_var.get())
                self._on_pause_remaps_toggle()
            self.after(0, _do)

        return pystray.Menu(
            pystray.MenuItem("Open GK-995W Studio", lambda _i, _j: self.after(0, self.show_window), default=True),
            pystray.MenuItem("Profiles", pystray.Menu(profile_items)),
            pystray.MenuItem("Game Mode", toggle_game, checked=lambda _i: self.game_mode_var.get()),
            pystray.MenuItem("Pause Remaps", toggle_pause, checked=lambda _i: self.pause_remaps_var.get()),
            pystray.MenuItem("Refresh Status", lambda _i, _j: self.after(0, self.refresh_status_async)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", lambda _i, _j: self.after(0, self.quit_app)),
        )

    def _start_tray(self) -> None:
        try:
            tray_img = (
                Image.open(self._icon_path)
                if self._icon_path.exists()
                else Image.new("RGBA", (64, 64), (0, 229, 255, 255))
            )
            self.tray_icon = pystray.Icon(
                "GK995WStudio", tray_img, "GK-995W Studio", menu=self._build_tray_menu()
            )
            self.tray_icon.run_detached()
        except Exception as exc:
            self.logger.warning("Failed to start system tray: %s", exc)
            self.tray_icon = None

    def _refresh_tray_menu(self) -> None:
        if self.tray_icon is not None:
            try:
                self.tray_icon.update_menu()
            except Exception:
                pass

    def hide_to_tray(self) -> None:
        if self.tray_icon is not None:
            self.withdraw()
        else:
            self.quit_app()

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def quit_app(self) -> None:
        self._exiting = True
        for job in (
            self._debounce_job,
            self._poll_job,
            self._extras_job,
            self._batt_job,
            self._tab_anim_job,
            self._nav_anim_job,
        ):
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        try:
            self.batt_bar.stop()
        except Exception:
            pass
        self._close_toast()
        self.reactive_engine.stop()
        self.input_engine.stop()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None
        self.logger.info("Exiting GK-995W Studio.")
        self.destroy()
