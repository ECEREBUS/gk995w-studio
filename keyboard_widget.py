# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Interactive 68-key (65% compact) 3D floating visual keyboard widget
for the white Xtrike Me GK-995W.

Features:
- Rounded floating chassis with 3D drop shadow, beveled sidewall, and ambient RGB halo
- Tactile 3D raised keycaps with bottom lip, specular top edge, and hover lift
- Real-time RGB effect preview synced to hardware state or reactive Audio/Ambient/CPU
- Click & drag key selection + corner status dots (Remap, Macro, Layer)
"""

from __future__ import annotations

from dataclasses import dataclass
import colorsys
import math
import time
import tkinter as tk
from typing import Callable
import customtkinter as ctk


@dataclass
class KeySpec:
    name: str
    label: str
    row: int
    x_u: float
    w_u: float
    is_mod: bool = False


@dataclass
class _KeyCanvasItems:
    spec: KeySpec
    x0: float
    y0: float
    x1: float
    y1: float
    glow_id: int
    base_id: int
    cap_id: int
    label_id: int
    sel_id: int
    remap_dot_id: int
    macro_dot_id: int
    layer_dot_id: int
    lifted: bool = False


def _build_gk995w_layout() -> list[KeySpec]:
    """Return the exact 68-key (16U x 5 rows) GK-995W 65% layout."""
    rows_raw: list[list[tuple[str, str, float, bool]]] = [
        # Row 0 (15 keys, 16.0U)
        [
            ("Esc", "ESC", 1.0, True),
            ("1", "1", 1.0, False),
            ("2", "2", 1.0, False),
            ("3", "3", 1.0, False),
            ("4", "4", 1.0, False),
            ("5", "5", 1.0, False),
            ("6", "6", 1.0, False),
            ("7", "7", 1.0, False),
            ("8", "8", 1.0, False),
            ("9", "9", 1.0, False),
            ("0", "0", 1.0, False),
            ("-", "-", 1.0, False),
            ("=", "=", 1.0, False),
            ("Backspace", "BACK", 2.0, True),
            ("`", "~", 1.0, True),
        ],
        # Row 1 (15 keys, 16.0U)
        [
            ("Tab", "TAB", 1.5, True),
            ("Q", "Q", 1.0, False),
            ("W", "W", 1.0, False),
            ("E", "E", 1.0, False),
            ("R", "R", 1.0, False),
            ("T", "T", 1.0, False),
            ("Y", "Y", 1.0, False),
            ("U", "U", 1.0, False),
            ("I", "I", 1.0, False),
            ("O", "O", 1.0, False),
            ("P", "P", 1.0, False),
            ("[", "[", 1.0, False),
            ("]", "]", 1.0, False),
            ("\\", "\\", 1.5, True),
            ("Delete", "DEL", 1.0, True),
        ],
        # Row 2 (14 keys, 16.0U)
        [
            ("CapsLock", "CAPS", 1.75, True),
            ("A", "A", 1.0, False),
            ("S", "S", 1.0, False),
            ("D", "D", 1.0, False),
            ("F", "F", 1.0, False),
            ("G", "G", 1.0, False),
            ("H", "H", 1.0, False),
            ("J", "J", 1.0, False),
            ("K", "K", 1.0, False),
            ("L", "L", 1.0, False),
            (";", ";", 1.0, False),
            ("'", "'", 1.0, False),
            ("Enter", "ENTER", 2.25, True),
            ("PageUp", "PGUP", 1.0, True),
        ],
        # Row 3 (14 keys, 16.0U)
        [
            ("LShift", "SHIFT", 2.25, True),
            ("Z", "Z", 1.0, False),
            ("X", "X", 1.0, False),
            ("C", "C", 1.0, False),
            ("V", "V", 1.0, False),
            ("B", "B", 1.0, False),
            ("N", "N", 1.0, False),
            ("M", "M", 1.0, False),
            (",", ",", 1.0, False),
            (".", ".", 1.0, False),
            ("/", "/", 1.0, False),
            ("RShift", "SHIFT", 1.75, True),
            ("Up", "↑", 1.0, True),
            ("PageDown", "PGDN", 1.0, True),
        ],
        # Row 4 (10 keys, 16.0U)
        [
            ("LCtrl", "CTRL", 1.25, True),
            ("LWin", "WIN", 1.25, True),
            ("LAlt", "ALT", 1.25, True),
            ("Space", "", 6.25, False),
            ("RAlt", "ALT", 1.0, True),
            ("Fn", "FN", 1.0, True),
            ("RCtrl", "CTRL", 1.0, True),
            ("Left", "←", 1.0, True),
            ("Down", "↓", 1.0, True),
            ("Right", "→", 1.0, True),
        ],
    ]

    specs: list[KeySpec] = []
    for r_idx, row in enumerate(rows_raw):
        x_u = 0.0
        for name, label, w_u, is_mod in row:
            specs.append(KeySpec(name, label, r_idx, x_u, w_u, is_mod))
            x_u += w_u
    return specs


def _clamp_byte(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _rgb_hex(r: int, g: int, b: int) -> str:
    return f"#{_clamp_byte(r):02X}{_clamp_byte(g):02X}{_clamp_byte(b):02X}"


def _blend_with_bg(r: int, g: int, b: int, bg: tuple[int, int, int], factor: float) -> str:
    br, bg_c, bb = bg
    return _rgb_hex(
        br + (r - br) * factor,
        bg_c + (g - bg_c) * factor,
        bb + (b - bb) * factor,
    )


class GK995WKeyboardCanvas(ctk.CTkFrame):
    """Interactive 68-key 3D floating visual representation of the white GK-995W."""

    def __init__(
        self,
        master,
        on_key_select: Callable[[str, set[str]], None] | None = None,
        height: int = 248,
        theme: str = "dark",
    ) -> None:
        super().__init__(master, fg_color=("#FFFFFF", "#161923"), corner_radius=16, height=height)
        self.on_key_select = on_key_select
        self._theme: str = "light" if str(theme).lower() == "light" else "dark"
        self._specs = _build_gk995w_layout()
        self._items: dict[str, _KeyCanvasItems] = {}
        self._halo_ids: list[int] = []
        self._selected_keys: set[str] = set()
        self._primary_key: str | None = None
        self._hovered_key: str | None = None
        self._pressed_key: str | None = None
        self._dragging = False
        self._static_drawn_sig: tuple[str, int, int, int, int] | None = None

        # Badge sets
        self._remapped_keys: set[str] = set()
        self._macro_keys: set[str] = set()
        self._layer_trigger_key: str = ""

        # Lighting animation state
        self._mode_id: int = 0x06
        self._r: int = 255
        self._g: int = 26
        self._b: int = 45
        self._brightness: int = 255
        self._speed: int = 1
        self._auto_color: bool = False
        self._reactive_override: tuple[int, int, int, int] | None = None
        self._anim_job: str | None = None
        self._start_ts = time.monotonic()

        self.canvas = tk.Canvas(
            self,
            bg="#FFFFFF" if self._theme == "light" else "#161923",
            highlightthickness=0,
            bd=0,
            height=height,
            cursor="hand2",
        )
        self.canvas.pack(fill="both", expand=True, padx=8, pady=6)
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self._redraw()
        self._anim_job = self.after(40, self._anim_tick)

    @property
    def key_count(self) -> int:
        return len(self._specs)

    def set_theme(self, theme: str) -> None:
        new_theme = "light" if str(theme).lower() == "light" else "dark"
        self._theme = new_theme
        self._static_drawn_sig = None
        self.canvas.configure(bg="#FFFFFF" if new_theme == "light" else "#161923")
        self._redraw()

    def set_lighting_state(
        self,
        mode_id: int,
        r: int,
        g: int,
        b: int,
        brightness: int,
        speed: int,
        auto_color: bool,
    ) -> None:
        self._reactive_override = None
        self._static_drawn_sig = None
        self._mode_id = mode_id
        self._r, self._g, self._b = r, g, b
        self._brightness = brightness
        self._speed = max(1, min(5, speed))
        self._auto_color = auto_color
        self.step_animation()

    def set_reactive_color(self, r: int, g: int, b: int, brightness: int = 255) -> None:
        self._reactive_override = (r, g, b, brightness)
        self._static_drawn_sig = None
        self.step_animation()

    def clear_reactive_color(self) -> None:
        self._reactive_override = None
        self._static_drawn_sig = None
        self.step_animation()

    def select_key(self, key_name: str, multi: bool = False) -> None:
        if key_name not in self._items:
            return
        if not multi:
            self._selected_keys.clear()
        self._selected_keys.add(key_name)
        self._primary_key = key_name
        self._refresh_selection_visuals()
        if self.on_key_select:
            self.on_key_select(key_name, set(self._selected_keys))

    def update_key_badges(
        self,
        remapped_keys: set[str],
        macro_keys: set[str],
        layer_trigger_key: str,
    ) -> None:
        self._remapped_keys = set(remapped_keys)
        self._macro_keys = set(macro_keys)
        self._layer_trigger_key = layer_trigger_key
        for name, item in self._items.items():
            self.canvas.itemconfigure(
                item.remap_dot_id,
                state="normal" if name in self._remapped_keys else "hidden",
            )
            self.canvas.itemconfigure(
                item.macro_dot_id,
                state="normal" if name in self._macro_keys else "hidden",
            )
            self.canvas.itemconfigure(
                item.layer_dot_id,
                state="normal" if name == self._layer_trigger_key else "hidden",
            )

    def _on_resize(self, _event) -> None:
        self._redraw()

    def _redraw(self) -> None:
        w = max(self.canvas.winfo_width(), 800)
        h = max(self.canvas.winfo_height(), 240)
        self.canvas.delete("all")
        self._items.clear()
        self._halo_ids.clear()
        self._hovered_key = None
        self._pressed_key = None
        self._static_drawn_sig = None

        pad_x = 26
        pad_y = 18
        unit = min((w - 2 * pad_x - 28) / 16.0, (h - 2 * pad_y - 28) / 5.0)
        board_w = unit * 16.0 + 28
        board_h = unit * 5.0 + 24
        bx0 = (w - board_w) / 2
        by0 = (h - board_h) / 2 - 2
        bx1 = bx0 + board_w
        by1 = by0 + board_h

        is_light = self._theme == "light"

        # Ambient RGB halo rings behind floating chassis
        for expand in (10, 6, 3):
            hid_ring = self._round_rect(
                bx0 - expand,
                by0 - expand + 2,
                bx1 + expand,
                by1 + expand + 4,
                18 + expand // 2,
                fill="#E2E8F0" if is_light else "#221824",
                outline="",
                width=0,
            )
            self._halo_ids.append(hid_ring)

        # Layered 3D drop shadow + beveled bottom side wall
        self._round_rect(
            bx0 + 2,
            by0 + 8,
            bx1 - 2,
            by1 + 9,
            18,
            fill="#CBD5E1" if is_light else "#07080D",
            outline="",
            width=0,
        )
        self._round_rect(
            bx0,
            by0 + 4,
            bx1,
            by1 + 5,
            18,
            fill="#DDE4EE" if is_light else "#0E111A",
            outline="#B8C4D8" if is_light else "#1F2433",
            width=1,
        )

        # Rounded floating deck + top specular highlight + ROG accent rim
        self._round_rect(
            bx0,
            by0,
            bx1,
            by1,
            18,
            fill="#F8FAFC" if is_light else "#1B1F2C",
            outline="#CBD5E1" if is_light else "#384058",
            width=1.5,
        )
        self._round_rect(
            bx0 + 4,
            by0 + 4,
            bx1 - 4,
            by1 - 4,
            15,
            fill="#F1F5F9" if is_light else "#151824",
            outline="#E11D48" if is_light else "#FF1A2D",
            width=1,
        )
        # Recessed switch plate
        self._round_rect(
            bx0 + 10,
            by0 + 9,
            bx1 - 10,
            by1 - 9,
            12,
            fill="#E2E8F0" if is_light else "#0B0D14",
            outline="#CBD5E1" if is_light else "#202536",
            width=1,
        )

        ox = bx0 + 14
        oy = by0 + 12
        gap = max(2.2, unit * 0.085)

        for spec in self._specs:
            kx0 = ox + spec.x_u * unit + gap / 2
            ky0 = oy + spec.row * unit + gap / 2
            kx1 = ox + (spec.x_u + spec.w_u) * unit - gap / 2
            ky1 = oy + (spec.row + 1) * unit - gap / 2

            # Underglow halo behind keycap
            glow_id = self._round_rect(
                kx0 - 1.5,
                ky0 - 1.5,
                kx1 + 1.5,
                ky1 + 1.5,
                8,
                fill="#E11D48" if is_light else "#FF1A2D",
                outline="",
                width=0,
            )
            # 3D keycap bottom sidewall / shadow lip
            if is_light:
                lip_fill = "#CBD5E1" if spec.is_mod else "#D8E0EC"
                lip_outline = "#94A3B8"
                cap_fill = "#F1F5F9" if spec.is_mod else "#FFFFFF"
                cap_outline = "#E2E8F0"
                legend_fill = "#111827"
                sel_outline = "#E11D48"
                remap_fill = "#E11D48"
                macro_fill = "#6366F1"
                layer_fill = "#D97706"
            else:
                lip_fill = "#94A3B8" if spec.is_mod else "#B4C0D2"
                lip_outline = "#64748B"
                cap_fill = "#E2E8F0" if spec.is_mod else "#F8FAFC"
                cap_outline = "#FFFFFF"
                legend_fill = "#0F172A"
                sel_outline = "#FF1A2D"
                remap_fill = "#FF1A2D"
                macro_fill = "#E5E7EB"
                layer_fill = "#F59E0B"

            base_id = self._round_rect(
                kx0 + 1, ky0 + 2.5, kx1 - 1, ky1 + 1.0, 7, fill=lip_fill, outline=lip_outline, width=0.5
            )
            # Raised rounded white keycap top face
            cap_id = self._round_rect(
                kx0 + 1, ky0 + 0.5, kx1 - 1, ky1 - 2.0, 7, fill=cap_fill, outline=cap_outline, width=1
            )
            # Selection border
            sel_id = self._round_rect(
                kx0, ky0, kx1, ky1 - 1.0, 7, fill="", outline=sel_outline, width=2
            )
            self.canvas.itemconfigure(sel_id, state="hidden")

            font_size = max(7, min(10, int(unit * (0.20 if len(spec.label) > 2 else 0.26))))
            label_id = self.canvas.create_text(
                (kx0 + kx1) / 2,
                (ky0 + ky1 - 1.5) / 2,
                text=spec.label,
                fill=legend_fill,
                font=("Segoe UI", font_size, "bold"),
            )

            # Corner status dots
            dot_r = max(2.2, unit * 0.065)
            remap_dot_id = self.canvas.create_oval(
                kx1 - 4.5 - dot_r * 2,
                ky0 + 3,
                kx1 - 4.5,
                ky0 + 3 + dot_r * 2,
                fill=remap_fill,
                outline="",
                state="hidden",
            )
            macro_dot_id = self.canvas.create_oval(
                kx0 + 4.5,
                ky0 + 3,
                kx0 + 4.5 + dot_r * 2,
                ky0 + 3 + dot_r * 2,
                fill=macro_fill,
                outline="",
                state="hidden",
            )
            layer_dot_id = self.canvas.create_oval(
                kx1 - 4.5 - dot_r * 2,
                ky1 - 5 - dot_r * 2,
                kx1 - 4.5,
                ky1 - 5,
                fill=layer_fill,
                outline="",
                state="hidden",
            )

            self._items[spec.name] = _KeyCanvasItems(
                spec=spec,
                x0=kx0,
                y0=ky0,
                x1=kx1,
                y1=ky1,
                glow_id=glow_id,
                base_id=base_id,
                cap_id=cap_id,
                label_id=label_id,
                sel_id=sel_id,
                remap_dot_id=remap_dot_id,
                macro_dot_id=macro_dot_id,
                layer_dot_id=layer_dot_id,
            )

        self._refresh_selection_visuals()
        self.update_key_badges(
            self._remapped_keys, self._macro_keys, self._layer_trigger_key
        )
        self.step_animation()

    def _round_rect(
        self, x0: float, y0: float, x1: float, y1: float, r: float, **kwargs
    ) -> int:
        r = min(r, abs(x1 - x0) / 2, abs(y1 - y0) / 2)
        pts = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kwargs)

    def _hit_test(self, x: float, y: float) -> str | None:
        for name, item in self._items.items():
            if item.x0 <= x <= item.x1 and item.y0 <= y <= item.y1:
                return name
        return None

    def _set_hovered_key(self, key_name: str | None) -> None:
        if key_name == self._hovered_key:
            return
        is_light = self._theme == "light"
        if self._hovered_key and self._hovered_key in self._items:
            old = self._items[self._hovered_key]
            if old.lifted:
                for cid in (old.cap_id, old.label_id, old.remap_dot_id, old.macro_dot_id, old.layer_dot_id):
                    self.canvas.move(cid, 0, 1.5)
                self.canvas.itemconfigure(
                    old.cap_id, outline="#E2E8F0" if is_light else "#FFFFFF"
                )
                old.lifted = False
        self._hovered_key = key_name
        if key_name and key_name in self._items:
            new = self._items[key_name]
            if not new.lifted:
                for cid in (new.cap_id, new.label_id, new.remap_dot_id, new.macro_dot_id, new.layer_dot_id):
                    self.canvas.move(cid, 0, -1.5)
                self.canvas.itemconfigure(
                    new.cap_id, outline="#E11D48" if is_light else "#FF4D5E"
                )
                new.lifted = True

    def _set_pressed_key(self, key_name: str | None) -> None:
        if key_name == self._pressed_key:
            return
        if self._pressed_key and self._pressed_key in self._items:
            old = self._items[self._pressed_key]
            for cid in (old.cap_id, old.label_id, old.remap_dot_id, old.macro_dot_id, old.layer_dot_id):
                self.canvas.move(cid, 0, -2.0)
        self._pressed_key = key_name
        if key_name and key_name in self._items:
            new = self._items[key_name]
            for cid in (new.cap_id, new.label_id, new.remap_dot_id, new.macro_dot_id, new.layer_dot_id):
                self.canvas.move(cid, 0, 2.0)

    def _on_motion(self, event) -> None:
        self._set_hovered_key(self._hit_test(event.x, event.y))

    def _on_leave(self, _event) -> None:
        self._set_pressed_key(None)
        self._set_hovered_key(None)

    def _on_press(self, event) -> None:
        key = self._hit_test(event.x, event.y)
        if key:
            self._dragging = True
            self._set_pressed_key(key)
            self.select_key(key, multi=False)

    def _on_drag(self, event) -> None:
        if not self._dragging:
            return
        key = self._hit_test(event.x, event.y)
        if key and key not in self._selected_keys:
            self.select_key(key, multi=True)

    def _on_release(self, _event) -> None:
        self._dragging = False
        self._set_pressed_key(None)

    def _refresh_selection_visuals(self) -> None:
        is_light = self._theme == "light"
        primary_col = "#E11D48" if is_light else "#FF1A2D"
        secondary_col = "#FB7185" if is_light else "#FF4D5E"
        for name, item in self._items.items():
            if name in self._selected_keys:
                self.canvas.itemconfigure(
                    item.sel_id,
                    state="normal",
                    outline=primary_col if name == self._primary_key else secondary_col,
                )
            else:
                self.canvas.itemconfigure(item.sel_id, state="hidden")

    def _anim_tick(self) -> None:
        if not self.winfo_exists():
            return
        self.step_animation()
        self._anim_job = self.after(40, self._anim_tick)

    def step_animation(self) -> None:
        """Update per-key LED underglow and chassis ambient halo."""
        if not self._items:
            return

        glow_bg = (226, 232, 240) if self._theme == "light" else (11, 13, 20)

        if self._reactive_override is not None:
            self._static_drawn_sig = None
            rr, rg, rb, rbright = self._reactive_override
            factor = max(0.08, rbright / 255.0)
            col = _blend_with_bg(rr, rg, rb, glow_bg, factor)
            for item in self._items.values():
                self.canvas.itemconfigure(item.glow_id, fill=col)
            self._update_halo(rr, rg, rb, factor)
            return

        is_static = self._mode_id == 0x06 and not self._auto_color
        if is_static:
            sig = (self._theme, self._r, self._g, self._b, self._brightness)
            if sig == self._static_drawn_sig:
                return
        else:
            self._static_drawn_sig = None

        bright_f = max(0.05, self._brightness / 255.0)
        t = (time.monotonic() - self._start_ts) * (0.6 + self._speed * 0.45)

        halo_r, halo_g, halo_b = self._r, self._g, self._b
        if self._auto_color or self._mode_id == 0x02:
            hr, hg, hb = colorsys.hsv_to_rgb((t * 0.12) % 1.0, 0.9, 1.0)
            halo_r, halo_g, halo_b = int(hr * 255), int(hg * 255), int(hb * 255)
        self._update_halo(halo_r, halo_g, halo_b, bright_f)

        for item in self._items.values():
            nx = (item.spec.x_u + item.spec.w_u * 0.5) / 16.0
            ny = item.spec.row / 4.0

            if self._mode_id == 0x06:  # Static
                kr, kg, kb = self._r, self._g, self._b
                kf = bright_f
            elif self._mode_id == 0x05:  # Breathe
                pulse = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(t * 2.2))
                if self._auto_color:
                    hr, hg, hb = colorsys.hsv_to_rgb((t * 0.08) % 1.0, 0.9, 1.0)
                    kr, kg, kb = int(hr * 255), int(hg * 255), int(hb * 255)
                else:
                    kr, kg, kb = self._r, self._g, self._b
                kf = bright_f * pulse
            elif self._mode_id == 0x02:  # Spectrum
                hr, hg, hb = colorsys.hsv_to_rgb((t * 0.15) % 1.0, 0.95, 1.0)
                kr, kg, kb = int(hr * 255), int(hg * 255), int(hb * 255)
                kf = bright_f
            elif self._mode_id in (0x00, 0x01, 0x03):  # Wave modes
                hue = (nx * 0.85 + ny * 0.15 - t * 0.25) % 1.0
                if self._auto_color:
                    hr, hg, hb = colorsys.hsv_to_rgb(hue, 0.95, 1.0)
                    kr, kg, kb = int(hr * 255), int(hg * 255), int(hb * 255)
                    kf = bright_f
                else:
                    wave = 0.25 + 0.75 * (0.5 + 0.5 * math.sin((nx * 6.0 - t * 3.0)))
                    kr, kg, kb = self._r, self._g, self._b
                    kf = bright_f * wave
            else:  # Radial / Proliferate / Ring / Shinning / Runners
                dist = math.hypot(nx - 0.5, ny - 0.5)
                phase = (dist * 1.4 - t * 0.35) % 1.0
                if self._auto_color:
                    hr, hg, hb = colorsys.hsv_to_rgb(phase, 0.95, 1.0)
                    kr, kg, kb = int(hr * 255), int(hg * 255), int(hb * 255)
                    kf = bright_f
                else:
                    pulse = 0.2 + 0.8 * (0.5 + 0.5 * math.sin(phase * math.tau))
                    kr, kg, kb = self._r, self._g, self._b
                    kf = bright_f * pulse

            self.canvas.itemconfigure(
                item.glow_id, fill=_blend_with_bg(kr, kg, kb, glow_bg, kf)
            )
        if is_static:
            self._static_drawn_sig = (self._theme, self._r, self._g, self._b, self._brightness)

    def _update_halo(self, r: int, g: int, b: int, bright_f: float) -> None:
        if len(self._halo_ids) != 3:
            return
        if self._theme == "light":
            card_bg = (255, 255, 255)
            weights = (0.18 * bright_f, 0.30 * bright_f, 0.48 * bright_f)
        else:
            card_bg = (22, 25, 35)
            weights = (0.12 * bright_f, 0.22 * bright_f, 0.36 * bright_f)
        for hid_ring, w in zip(self._halo_ids, weights):
            self.canvas.itemconfigure(hid_ring, fill=_blend_with_bg(r, g, b, card_bg, w))

    def destroy(self) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        super().destroy()
