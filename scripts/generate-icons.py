"""Generate DeskWeave's woven logo and desktop icons using only the standard library.

The SVGs and antialiased PNGs share the same ribbon geometry. The Windows icon
contains seven sizes so the taskbar and installer do not upscale a 32px image.
Run with: ``python scripts/generate-icons.py``.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "apps" / "desktop" / "src-tauri" / "icons"
PUBLIC_DIR = ROOT / "apps" / "desktop" / "public"

RGB = tuple[int, int, int]
Rect = tuple[float, float, float, float, float]

TILE: Rect = (2, 2, 60, 60, 14)
TILE_INNER: Rect = (2.5, 2.5, 59, 59, 13.5)
BORDER: RGB = (66, 73, 111)
BACKGROUND: tuple[RGB, RGB] = ((48, 53, 92), (26, 30, 52))
WARP: tuple[RGB, RGB] = ((183, 171, 255), (136, 123, 242))
WEFT: tuple[RGB, RGB] = ((169, 243, 225), (73, 200, 178))

# Each ribbon passes over one crossing and under the next. A 2-unit clearance
# around the upper ribbon keeps the weave visible even in a single color.
# Rectangles are (x, y, width, height, corner radius), on a 64-unit drawing grid.
RIBBONS: tuple[tuple[Rect, ...], ...] = (
    (
        (20, 10, 8, 24, 1.75),
        (20, 46, 8, 8, 1.75),
        (36, 10, 8, 8, 1.75),
        (36, 30, 8, 24, 1.75),
    ),
    (
        (10, 20, 8, 8, 1.75),
        (30, 20, 24, 8, 1.75),
        (10, 36, 24, 8, 1.75),
        (46, 36, 8, 8, 1.75),
    ),
)


def _contains(rect: Rect, x: float, y: float) -> bool:
    left, top, width, height, radius = rect
    if not (left <= x <= left + width and top <= y <= top + height):
        return False
    cx = min(max(x, left + radius), left + width - radius)
    cy = min(max(y, top + radius), top + height - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def _mix(colors: tuple[RGB, RGB], amount: float) -> RGB:
    amount = min(max(amount, 0), 1)
    return tuple(round(a + (b - a) * amount) for a, b in zip(*colors, strict=True))


def _hex(color: RGB) -> str:
    return "#" + "".join(f"{channel:02x}" for channel in color)


def _svg(*, tile: bool = True, monochrome: bool = False) -> str:
    def rect_element(rect: Rect, fill: str) -> str:
        x, y, width, height, radius = rect
        return (
            f'  <rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'rx="{radius:g}" fill="{fill}" />'
        )

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">',
        "  <title>DeskWeave — 经纬</title>",
    ]
    if tile:
        lines.append("  <defs>")
        for name, colors, axis in (
            ("tile", BACKGROUND, 'x2="64" y2="64"'),
            ("warp", WARP, 'x2="0" y2="64"'),
            ("weft", WEFT, 'x2="64" y2="0"'),
        ):
            lines.extend(
                (
                    f'    <linearGradient id="{name}" gradientUnits="userSpaceOnUse" '
                    f'x1="0" y1="0" {axis}>',
                    f'      <stop stop-color="{_hex(colors[0])}" />',
                    f'      <stop offset="1" stop-color="{_hex(colors[1])}" />',
                    "    </linearGradient>",
                )
            )
        lines.append("  </defs>")
        lines.append(rect_element(TILE, _hex(BORDER)))
        lines.append(rect_element(TILE_INNER, "url(#tile)"))

    lines.append('  <g transform="rotate(45 32 32)">')
    for ribbons, color in zip(RIBBONS, ("warp", "weft"), strict=True):
        fill = "currentColor" if monochrome else {"warp": "#4f46e5", "weft": "#0d9488"}[color]
        if tile:
            fill = f"url(#{color})"
        lines.extend(rect_element(rect, fill) for rect in ribbons)
    lines.extend(("  </g>", "</svg>", ""))
    return "\n".join(lines)


def _pixel(x: float, y: float) -> tuple[int, int, int, int]:
    if not _contains(TILE, x, y):
        return (0, 0, 0, 0)
    color = BORDER
    if _contains(TILE_INNER, x, y):
        color = _mix(BACKGROUND, (x + y) / 128)

    # Invert the SVG's 45-degree rotation to sample the same rectangles.
    u = 32 + (x + y - 64) / math.sqrt(2)
    v = 32 + (y - x) / math.sqrt(2)
    for ribbons, colors, amount in zip(RIBBONS, (WARP, WEFT), (v / 64, u / 64), strict=True):
        if any(_contains(rect, u, v) for rect in ribbons):
            color = _mix(colors, amount)
    return (*color, 255)


def _png(size: int) -> bytes:
    # Average premultiplied samples so transparent corners have clean edges.
    samples = 4 if size <= 128 else 2
    step = 64 / size
    offsets = tuple((index + 0.5) / samples for index in range(samples))
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            totals = [0, 0, 0, 0]
            for dy in offsets:
                for dx in offsets:
                    pixel = _pixel((x + dx) * step, (y + dy) * step)
                    for channel in range(3):
                        totals[channel] += pixel[channel] * pixel[3]
                    totals[3] += pixel[3]
            alpha = totals[3]
            raw.extend(round(total / alpha) if alpha else 0 for total in totals[:3])
            raw.append(round(alpha / samples**2))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def _ico(images: dict[int, bytes]) -> bytes:
    directory = bytearray(struct.pack("<HHH", 0, 1, len(images)))
    offset = 6 + 16 * len(images)
    for size, png in images.items():
        directory.extend(
            struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        )
        offset += len(png)
    return bytes(directory) + b"".join(images.values())


def main() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    for name, svg in (
        ("logo.svg", _svg()),
        ("logo-mark.svg", _svg(tile=False)),
        ("logo-mark-mono.svg", _svg(tile=False, monochrome=True)),
    ):
        (PUBLIC_DIR / name).write_text(svg, encoding="utf-8", newline="\n")

    images = {size: _png(size) for size in (16, 24, 32, 48, 64, 128, 256, 512)}
    for size, name in (
        (32, "32x32.png"),
        (128, "128x128.png"),
        (256, "128x128@2x.png"),
        (512, "icon.png"),
    ):
        (ICON_DIR / name).write_bytes(images[size])
    (ICON_DIR / "icon.ico").write_bytes(
        _ico({size: png for size, png in images.items() if size < 512})
    )
    print(f"wrote logo SVGs to {PUBLIC_DIR} and desktop icons to {ICON_DIR}")


if __name__ == "__main__":
    main()
