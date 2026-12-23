# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""Generate custom dark/ROG-red app_icon.ico for GK-995W Studio."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def make_icon(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    radius = max(3, size // 8)

    # Deep carbon black squircle with ROG Crimson Red border
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(20, 20, 24, 255),
        outline=(255, 26, 45, 255),
        width=max(2, size // 26),
    )

    inner_pad = pad + max(3, size // 32)
    draw.rounded_rectangle(
        [inner_pad, inner_pad, size - inner_pad, size - inner_pad],
        radius=max(2, radius - 4),
        fill=(10, 10, 10, 255),
        outline=(255, 77, 94, 190),
        width=max(1, size // 48),
    )

    # 3x2 geometric keycap grid in ROG Red, Glow Red & Crisp Silver
    cols, rows = 3, 2
    grid_margin_x = int(size * 0.22)
    grid_margin_y = int(size * 0.30)
    gap = max(2, size // 24)
    cell_w = (size - 2 * grid_margin_x - (cols - 1) * gap) // cols
    cell_h = (size - 2 * grid_margin_y - (rows - 1) * gap) // rows

    colors = [
        (255, 26, 45, 255),    # ROG Crimson
        (255, 77, 94, 255),    # Glow Red
        (229, 231, 235, 245),  # Crisp Silver
        (229, 231, 235, 245),  # Crisp Silver
        (255, 26, 45, 255),    # ROG Crimson
        (255, 77, 94, 255),    # Glow Red
    ]

    idx = 0
    for r in range(rows):
        for c in range(cols):
            x0 = grid_margin_x + c * (cell_w + gap)
            y0 = grid_margin_y + r * (cell_h + gap)
            x1 = x0 + cell_w
            y1 = y0 + cell_h
            draw.rounded_rectangle(
                [x0, y0, x1, y1],
                radius=max(2, cell_h // 5),
                fill=(20, 20, 24, 255),
                outline=colors[idx],
                width=max(1, size // 42),
            )
            bar_pad_x = max(2, cell_w // 5)
            bar_pad_y = max(2, cell_h // 3)
            draw.rounded_rectangle(
                [x0 + bar_pad_x, y0 + bar_pad_y, x1 - bar_pad_x, y1 - bar_pad_y],
                radius=max(1, cell_h // 10),
                fill=colors[idx],
            )
            idx += 1

    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "app_icon.ico"

    base = make_icon(256)
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(out_path, format="ICO", sizes=sizes)
    print(f"Generated {out_path}")


if __name__ == "__main__":
    main()
