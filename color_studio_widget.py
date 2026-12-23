# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Color Wheel + Quick Swatches + HSL Gradient Studio widget
for GK-995W Studio (supports Dark & Light themes).
"""

from __future__ import annotations

import colorsys
import math
import tkinter as tk
from typing import Callable

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk


QUICK_DOTS: list[tuple[str, tuple[int, int, int]]] = [
    ("#FF1A2D", (255, 26, 45)),   # ROG Crimson reset
    ("#FF0000", (255, 0, 0)),     # Red
    ("#FFFF00", (255, 255, 0)),   # Yellow
    ("#00FF00", (0, 255, 0)),     # Green
    ("#00FFFF", (0, 255, 255)),   # Cyan
    ("#0000FF", (0, 0, 255)),     # Blue
    ("#FF00FF", (255, 0, 255)),   # Magenta
    ("#FFFFFF", (255, 255, 255)), # White
    ("#808080", (128, 128, 128)), # Gray
    ("#000000", (0, 0, 0)),       # Black
]


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class ColorWheelHSLPanel(ctk.CTkFrame):
    """Compact Color Wheel + Vertical Lightness Bar + Quick Dots + HSL Sliders."""

    def __init__(
        self,
        master,
        on_color_change: Callable[[int, int, int], None],
        on_pick: Callable[[], None] | None = None,
        theme: str = "dark",
    ) -> None:
        super().__init__(master, fg_color=("#FFFFFF", "#161923"), corner_radius=0)
        self.on_color_change = on_color_change
        self.on_pick = on_pick
        self._theme: str = "light" if str(theme).lower() == "light" else "dark"

        # HSL state: H in [0, 360], S in [0, 100], L in [0, 100]
        self._h: float = 355.0
        self._s: float = 100.0
        self._l: float = 55.0

        # ImageTk references (kept alive on self to prevent GC)
        self._wheel_cache: dict[str, ImageTk.PhotoImage] = {}
        self._vbar_img: ImageTk.PhotoImage | None = None
        self._hue_bar_img: ImageTk.PhotoImage | None = None
        self._sat_bar_img: ImageTk.PhotoImage | None = None
        self._lit_bar_img: ImageTk.PhotoImage | None = None

        self._wheel_size = 86
        self._vbar_w = 22
        self._vbar_h = 86

        self.grid_columnconfigure(0, weight=1)
        self._build_ui()
        self.set_theme(self._theme)

    def _card_bg(self) -> str:
        return "#FFFFFF" if self._theme == "light" else "#161923"

    def _text_color(self) -> str:
        return "#111827" if self._theme == "light" else "#F1F5F9"

    def _muted_color(self) -> str:
        return "#4B5563" if self._theme == "light" else "#94A3B8"

    def _rim_color(self) -> str:
        return "#CBD5E1" if self._theme == "light" else "#384058"

    def _build_ui(self) -> None:
        bg = self._card_bg()

        # Row 0: Wheel + Vertical Lightness Bar
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=0, column=0, pady=(2, 4))

        self.wheel_canvas = tk.Canvas(
            top_row,
            width=self._wheel_size,
            height=self._wheel_size,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        self.wheel_canvas.pack(side="left", padx=(0, 14))
        self.wheel_canvas.bind("<ButtonPress-1>", self._on_wheel_drag)
        self.wheel_canvas.bind("<B1-Motion>", self._on_wheel_drag)

        self.vbar_canvas = tk.Canvas(
            top_row,
            width=self._vbar_w,
            height=self._vbar_h,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="sb_v_double_arrow",
        )
        self.vbar_canvas.pack(side="left")
        self.vbar_canvas.bind("<ButtonPress-1>", self._on_vbar_drag)
        self.vbar_canvas.bind("<B1-Motion>", self._on_vbar_drag)

        # Row 1: Quick Color Dots + Picker
        dots_row = ctk.CTkFrame(self, fg_color="transparent")
        dots_row.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        dots_row.grid_columnconfigure(0, weight=1)

        self.dots_canvas = tk.Canvas(
            dots_row,
            height=22,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.dots_canvas.grid(row=0, column=0, sticky="ew")
        self.dots_canvas.bind("<Configure>", lambda _e: self._draw_dots())
        self.dots_canvas.bind("<ButtonPress-1>", self._on_dot_click)

        if self.on_pick is not None:
            self.pick_btn = ctk.CTkButton(
                dots_row,
                text="◎",
                width=24,
                height=20,
                corner_radius=8,
                fg_color=("#F1F5F9", "#10131C"),
                hover_color=("#E2E8F0", "#1D2230"),
                border_color=("#DCE1EB", "#2D3346"),
                border_width=1,
                text_color=("#111827", "#F1F5F9"),
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                command=self.on_pick,
            )
            self.pick_btn.grid(row=0, column=1, padx=(6, 0))

        # Row 2: H, S, L Gradient Sliders
        hsl_box = ctk.CTkFrame(self, fg_color="transparent")
        hsl_box.grid(row=2, column=0, sticky="ew")
        hsl_box.grid_columnconfigure(1, weight=1)

        self._hsl_rows: dict[str, tuple[tk.Canvas, ctk.CTkLabel, ctk.CTkLabel]] = {}
        for idx, (key, title) in enumerate((("h", "H"), ("s", "S"), ("l", "L"))):
            lbl = ctk.CTkLabel(
                hsl_box,
                text=title,
                width=16,
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
                text_color=("#4B5563", "#94A3B8"),
            )
            lbl.grid(row=idx, column=0, padx=(0, 6), pady=1, sticky="w")

            cvs = tk.Canvas(
                hsl_box,
                height=18,
                bg=bg,
                highlightthickness=0,
                bd=0,
                cursor="sb_h_double_arrow",
            )
            cvs.grid(row=idx, column=1, pady=1, sticky="ew")
            cvs.bind("<Configure>", lambda _e, k=key: self._draw_hsl_bar(k))
            cvs.bind("<ButtonPress-1>", lambda e, k=key: self._on_hsl_drag(k, e.x))
            cvs.bind("<B1-Motion>", lambda e, k=key: self._on_hsl_drag(k, e.x))

            val_lbl = ctk.CTkLabel(
                hsl_box,
                text="0",
                width=38,
                anchor="e",
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
                text_color=("#111827", "#F1F5F9"),
            )
            val_lbl.grid(row=idx, column=2, padx=(6, 0), pady=1, sticky="e")
            self._hsl_rows[key] = (cvs, lbl, val_lbl)

    def get_rgb(self) -> tuple[int, int, int]:
        r_f, g_f, b_f = colorsys.hls_to_rgb(
            self._h / 360.0, self._l / 100.0, self._s / 100.0
        )
        return (
            int(round(_clamp(r_f * 255.0, 0, 255))),
            int(round(_clamp(g_f * 255.0, 0, 255))),
            int(round(_clamp(b_f * 255.0, 0, 255))),
        )

    def set_rgb(self, r: int, g: int, b: int) -> None:
        """Update wheel & HSL sliders from RGB without firing on_color_change."""
        h_f, l_f, s_f = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        if s_f > 0.001:
            self._h = (h_f * 360.0) % 360.0
        self._s = _clamp(s_f * 100.0, 0.0, 100.0)
        self._l = _clamp(l_f * 100.0, 0.0, 100.0)
        self._redraw_all()

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if str(theme).lower() == "light" else "dark"
        bg = self._card_bg()
        self.wheel_canvas.configure(bg=bg)
        self.vbar_canvas.configure(bg=bg)
        self.dots_canvas.configure(bg=bg)
        for cvs, _lbl, _val in self._hsl_rows.values():
            cvs.configure(bg=bg)
        self._redraw_all()

    def _emit_color(self) -> None:
        self._redraw_all()
        if self.on_color_change:
            r, g, b = self.get_rgb()
            self.on_color_change(r, g, b)

    def _redraw_all(self) -> None:
        self._draw_wheel()
        self._draw_vbar()
        self._draw_dots()
        for k in ("h", "s", "l"):
            self._draw_hsl_bar(k)

    def _get_wheel_photo(self) -> ImageTk.PhotoImage:
        key = self._theme
        if key in self._wheel_cache:
            return self._wheel_cache[key]

        size = self._wheel_size
        hi = size * 2
        cx = cy = (hi - 1) / 2.0
        radius = (hi - 8) / 2.0
        bg_rgb = (255, 255, 255) if self._theme == "light" else (22, 25, 35)
        ring_rgb = (203, 213, 225) if self._theme == "light" else (56, 64, 88)

        img = Image.new("RGB", (hi, hi), bg_rgb)
        px = img.load()
        for y in range(hi):
            dy = y - cy
            for x in range(hi):
                dx = x - cx
                dist = math.hypot(dx, dy)
                if dist <= radius:
                    ang = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
                    sat = _clamp(dist / radius, 0.0, 1.0)
                    rf, gf, bf = colorsys.hls_to_rgb(ang / 360.0, 0.5, sat)
                    px[x, y] = (int(rf * 255), int(gf * 255), int(bf * 255))
                elif dist <= radius + 2.0:
                    px[x, y] = ring_rgb

        img = img.resize((size, size), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        self._wheel_cache[key] = photo
        return photo

    def _draw_wheel(self) -> None:
        self.wheel_canvas.delete("all")
        photo = self._get_wheel_photo()
        self.wheel_canvas.create_image(0, 0, anchor="nw", image=photo)

        cx = cy = self._wheel_size / 2.0
        radius = (self._wheel_size - 6) / 2.0
        rad = math.radians(self._h)
        r_px = (self._s / 100.0) * radius
        ix = cx + r_px * math.cos(rad)
        iy = cy + r_px * math.sin(rad)
        self.wheel_canvas.create_oval(
            ix - 5, iy - 5, ix + 5, iy + 5, outline="#0F172A", width=2
        )
        self.wheel_canvas.create_oval(
            ix - 4, iy - 4, ix + 4, iy + 4, outline="#FFFFFF", width=1.5
        )

    def _draw_vbar(self) -> None:
        self.vbar_canvas.delete("all")
        w, h = self._vbar_w, self._vbar_h
        bar_w = 12
        bar_h = h - 8
        x0 = (w - bar_w) // 2
        y0 = 4

        grad = Image.new("RGB", (1, bar_h))
        gpx = grad.load()
        for py in range(bar_h):
            lit = 1.0 - (py / max(1, bar_h - 1))
            rf, gf, bf = colorsys.hls_to_rgb(self._h / 360.0, lit, self._s / 100.0)
            gpx[0, py] = (int(rf * 255), int(gf * 255), int(bf * 255))
        grad = grad.resize((bar_w, bar_h), Image.Resampling.BILINEAR)
        self._vbar_img = ImageTk.PhotoImage(grad)

        self.vbar_canvas.create_rectangle(
            x0 - 1, y0 - 1, x0 + bar_w, y0 + bar_h, outline=self._rim_color(), width=1
        )
        self.vbar_canvas.create_image(x0, y0, anchor="nw", image=self._vbar_img)

        iy = y0 + (1.0 - self._l / 100.0) * bar_h
        self.vbar_canvas.create_rectangle(
            x0 - 3, iy - 2.5, x0 + bar_w + 2, iy + 2.5,
            fill="#FFFFFF", outline="#0F172A", width=1.5
        )

    def _draw_dots(self) -> None:
        self.dots_canvas.delete("all")
        w = max(self.dots_canvas.winfo_width(), 180)
        n = len(QUICK_DOTS)
        r = 7
        step = (w - 16) / max(1, n)
        cy = 11
        cur_rgb = self.get_rgb()
        for i, (hex_col, rgb) in enumerate(QUICK_DOTS):
            cx = 8 + step * (i + 0.5)
            is_sel = all(abs(a - b) <= 3 for a, b in zip(cur_rgb, rgb))
            outline = "#E11D48" if is_sel else self._rim_color()
            ow = 2 if is_sel else 1
            self.dots_canvas.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                fill=hex_col, outline=outline, width=ow
            )

    def _draw_hsl_bar(self, key: str) -> None:
        cvs, _lbl, val_lbl = self._hsl_rows[key]
        cvs.delete("all")
        w = max(cvs.winfo_width(), 120)
        pad = 7
        bar_w = max(20, w - 2 * pad)
        bar_h = 8
        y0 = 5

        grad = Image.new("RGB", (bar_w, 1))
        gpx = grad.load()
        for px in range(bar_w):
            t = px / max(1, bar_w - 1)
            if key == "h":
                rf, gf, bf = colorsys.hls_to_rgb(t, 0.5, 1.0)
            elif key == "s":
                rf, gf, bf = colorsys.hls_to_rgb(self._h / 360.0, self._l / 100.0, t)
            else:
                rf, gf, bf = colorsys.hls_to_rgb(self._h / 360.0, t, self._s / 100.0)
            gpx[px, 0] = (int(rf * 255), int(gf * 255), int(bf * 255))

        grad = grad.resize((bar_w, bar_h), Image.Resampling.BILINEAR)
        photo = ImageTk.PhotoImage(grad)
        if key == "h":
            self._hue_bar_img = photo
            frac = self._h / 360.0
            val_lbl.configure(text=f"{int(round(self._h))}°")
        elif key == "s":
            self._sat_bar_img = photo
            frac = self._s / 100.0
            val_lbl.configure(text=f"{int(round(self._s))}%")
        else:
            self._lit_bar_img = photo
            frac = self._l / 100.0
            val_lbl.configure(text=f"{int(round(self._l))}%")

        cvs.create_rectangle(
            pad - 1, y0 - 1, pad + bar_w, y0 + bar_h,
            outline=self._rim_color(), width=1
        )
        cvs.create_image(pad, y0, anchor="nw", image=photo)

        tx = pad + frac * bar_w
        cy = y0 + bar_h / 2.0
        cvs.create_oval(
            tx - 6, cy - 6, tx + 6, cy + 6,
            fill="#FFFFFF", outline="#0F172A", width=1.5
        )

    def _on_wheel_drag(self, event) -> None:
        cx = cy = self._wheel_size / 2.0
        radius = (self._wheel_size - 6) / 2.0
        dx = event.x - cx
        dy = event.y - cy
        self._h = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
        self._s = _clamp((math.hypot(dx, dy) / radius) * 100.0, 0.0, 100.0)
        if self._l <= 2.0 or self._l >= 98.0:
            self._l = 50.0
        self._emit_color()

    def _on_vbar_drag(self, event) -> None:
        bar_h = self._vbar_h - 8
        y = _clamp(event.y - 4, 0, bar_h)
        self._l = (1.0 - y / max(1, bar_h)) * 100.0
        self._emit_color()

    def _on_dot_click(self, event) -> None:
        w = max(self.dots_canvas.winfo_width(), 180)
        n = len(QUICK_DOTS)
        step = (w - 16) / max(1, n)
        idx = int((event.x - 8) / step)
        if 0 <= idx < n:
            _, (r, g, b) = QUICK_DOTS[idx]
            h_f, l_f, s_f = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
            if s_f > 0.001:
                self._h = (h_f * 360.0) % 360.0
            self._s = _clamp(s_f * 100.0, 0.0, 100.0)
            self._l = _clamp(l_f * 100.0, 0.0, 100.0)
            self._emit_color()

    def _on_hsl_drag(self, key: str, x: float) -> None:
        cvs = self._hsl_rows[key][0]
        w = max(cvs.winfo_width(), 120)
        pad = 7
        bar_w = max(20, w - 2 * pad)
        frac = _clamp((x - pad) / bar_w, 0.0, 1.0)
        if key == "h":
            self._h = frac * 360.0
        elif key == "s":
            self._s = frac * 100.0
        else:
            self._l = frac * 100.0
        self._emit_color()
