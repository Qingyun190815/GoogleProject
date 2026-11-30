"""Render an eye-aligned original-reference / V3 / V4 face QA comparison.

The reference crop follows x_native=.5*x_reference-254 and
y_native=.5*y_reference-5.5. Character PNGs may be native or 2x/4x exports.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CROP = (1092, 307, 1462, 637)
NATIVE_CROP = (292, 148, 477, 313)
PANEL_SIZE = (555, 495)
BACKGROUND = (250, 250, 248, 255)


def character_crop(path: Path) -> Image.Image:
    with Image.open(path) as source:
        scale = source.width / 768.0
        if abs(source.height / 1376.0 - scale) > 1e-6:
            raise ValueError(f"Expected a 768:1376 character canvas: {path} ({source.size})")
        box = tuple(round(value * scale) for value in NATIVE_CROP)
        return source.convert("RGBA").crop(box)


def render(reference: Path, v3: Path, v4: Path, output: Path, font_path: Path) -> None:
    font = ImageFont.truetype(str(font_path), 28)
    with Image.open(reference) as source:
        if source.width < REFERENCE_CROP[2] or source.height < REFERENCE_CROP[3]:
            raise ValueError(f"Reference is smaller than its fixed face crop: {source.size}")
        reference_face = source.convert("RGBA").crop(REFERENCE_CROP)
    panels = (
        ("原始参考", reference_face),
        ("V3", character_crop(v3)),
        ("V4 重制", character_crop(v4)),
    )
    margin, gap, label_height = 24, 20, 48
    width = margin * 2 + PANEL_SIZE[0] * 3 + gap * 2
    height = margin * 2 + label_height + PANEL_SIZE[1]
    sheet = Image.new("RGBA", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for index, (label, face) in enumerate(panels):
        x = margin + index * (PANEL_SIZE[0] + gap)
        draw.text((x + PANEL_SIZE[0] / 2, margin), label, font=font,
                  fill=(45, 49, 59, 255), anchor="mt")
        panel = Image.new("RGBA", PANEL_SIZE, BACKGROUND)
        panel.alpha_composite(face.resize(PANEL_SIZE, Image.Resampling.LANCZOS))
        sheet.alpha_composite(panel, (x, margin + label_height))
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(output)
    print(f"Saved {output} ({width} x {height})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path,
                        default=ROOT / "assets/reference/saki_v3_4view_reference.png")
    parser.add_argument("--v3", type=Path,
                        default=ROOT / "output/Saki_Miyanaga_Reference4View_V3_Live2D.png")
    parser.add_argument("--v4", type=Path,
                        default=ROOT / "output/Saki_Miyanaga_Reference4View_V4_Live2D.png")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "output/previews/v4_preview_reference_comparison.png")
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/msyh.ttc"))
    args = parser.parse_args()
    render(args.reference, args.v3, args.v4, args.output, args.font)


if __name__ == "__main__":
    main()
