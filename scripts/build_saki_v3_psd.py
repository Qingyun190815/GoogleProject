"""Rebuild the reference-guided V3 layered PSD without replacing V1/V2.

Run: python scripts/build_saki_v3_psd.py
Optional fast QA: --scale 1 --output output/qa/saki_v3_native.psd
The PSD is rigging artwork, not a compiled Cubism runtime model.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from psd_writer import PSDGroup, PSDLayer, composite_nodes_rgba, save_psd
from part_separator_v3 import separate_v3_body_parts
from face_feature_renderer_v3 import render_v3_facial_layers
from build_saki_v2_psd import verify_psd_strict


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "assets/reference/saki_v3_generated.png"
DEFAULT_OUTPUT = ROOT / "output/Saki_Miyanaga_Reference4View_V3_Live2D.psd"


def prepare_source(source: Path) -> np.ndarray:
    im = Image.open(source).convert("RGBA")
    arr = np.array(im)
    labels, _ = ndimage.label(arr[..., 3] > 128)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    main = labels == sizes.argmax()
    yy, xx = np.nonzero(main)
    if not len(xx):
        raise ValueError("Source does not contain a visible character")
    # Disconnected near-transparent generation residue is outside the silhouette.
    near_character = ndimage.distance_transform_edt(~main) <= 2.0
    arr[~near_character] = 0
    arr[..., 3][arr[..., 3] >= 250] = 255
    im = Image.fromarray(arr)
    factor = 1300.0 / (int(yy.max()) - int(yy.min()) + 1)
    resized = im.resize((round(im.width * factor), round(im.height * factor)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (768, 1376))
    # This is an explicit landmark for the saved V3 generation, not a generic
    # person detector. A different source needs its own layout/masks.
    canvas.alpha_composite(resized, (round(384 - 542 * factor), round(50 - int(yy.min()) * factor)))
    canvas.save(ROOT / "assets/reference/saki_v3_base.png")
    return np.array(canvas)


def font(size):
    for name in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def on_background(rgba, color):
    result = Image.new("RGBA", (rgba.shape[1], rgba.shape[0]), color)
    result.alpha_composite(Image.fromarray(rgba))
    return result.convert("RGB")


def make_tree(body, face, scale, parts_dir):
    all_parts = {**body, **face}
    manifest = {}
    parts_dir.mkdir(parents=True, exist_ok=True)

    def layer(key, visible=True):
        arr = all_parts[key]
        yy, xx = np.nonzero(arr[..., 3] > 0)
        if not len(xx):
            raise ValueError(f"Empty art layer: {key}")
        x0, y0 = max(0, int(xx.min()) - 2), max(0, int(yy.min()) - 2)
        x1, y1 = min(768, int(xx.max()) + 3), min(1376, int(yy.max()) + 3)
        cropped = Image.fromarray(arr[y0:y1, x0:x1])
        cropped = cropped.resize((cropped.width * scale, cropped.height * scale), Image.Resampling.LANCZOS)
        cropped.save(parts_dir / f"{key}.png")
        manifest[key] = {"file": f"{parts_dir.name}/{key}.png", "offset": [x0 * scale, y0 * scale], "size": list(cropped.size), "visible": visible}
        return PSDLayer(key, key, np.array(cropped), visible=visible, offset_x=x0 * scale, offset_y=y0 * scale)

    def group(name, keys, visible=True):
        return PSDGroup(name, name, [layer(k) for k in keys if k in all_parts], visible=visible)

    tree = [group("Hair_Back_Group", ["Hair_Back"])]
    for side in ("R", "L"):
        tree.append(group(f"Leg_{side}_Group", [f"Thigh_Bare_{side}", f"Sock_{side}", f"Shoe_{side}"]))
    tree.append(group("Skirt_Group", ["Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center"]))
    for side in ("R", "L"):
        tree.append(group(f"Arm_{side}_Group", [f"Arm_Upper_{side}", f"Arm_Lower_{side}", f"Hand_{side}"]))
    tree += [
        group("Blouse_Group", ["Sleeve_Short_R", "Sleeve_Short_L", "Sailor_Blouse_Torso"]),
        group("Neck_Group", ["Neck_Skin"]),
        group("Collar_Scarf_Group", ["Sailor_Collar", "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot"]),
        group("Face_Group", ["Ear_R", "Ear_L", "Face_Base", "Face_Blush_Normal", "Nose_Point"]),
    ]
    mouth_open = group("Mouth_Open_Alternative", ["Mouth_Cavity", "Mouth_Tongue", "Mouth_Teeth"], visible=False)
    mouth_normal = group("Mouth_Normal", ["Mouth_Closed"])
    tree += [mouth_open, mouth_normal]
    eye_normal, eye_closed = [], []
    for side in ("R", "L"):
        keys = [f"Eye_{side}_{suffix}" for suffix in ("Sclera", "Sclera_Shadow", "Iris_Base", "Iris_Shadow", "Pupil", "Highlight_Sub", "Highlight_Main", "Eyelash_Lower", "Eyelash_Upper")]
        normal = group(f"Eye_{side}_Group", keys)
        closed = group(f"Eye_{side}_Closed_Alternative", [f"Eye_{side}_Closed"], visible=False)
        eye_normal.append(normal)
        eye_closed.append(closed)
        tree += [normal, closed]
    shy_face = group("Expr_Shy_Face", ["Shy_Blush"], visible=False)
    tree += [shy_face, group("Hair_Side_Group", ["Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Tuft_R"]), group("Hair_Front_Group", ["Hair_Front_R", "Hair_Front_L", "Hair_Front_Center"])]
    brows_normal = group("Brows_Normal", ["Brow_R", "Brow_L"])
    shy_top = group("Expr_Shy_Top", ["Shy_Brows", "Shy_Mouth"], visible=False)
    tree += [brows_normal, shy_top]
    used = set(manifest)
    missing = set(all_parts) - used
    if missing:
        tree.append(group("Additional_Alternatives", sorted(missing), visible=False))

    def mark_visibility(nodes, parent=True):
        for node in nodes:
            active = parent and node.visible
            if isinstance(node, PSDGroup):
                mark_visibility(node.children, active)
            else:
                manifest[node.ascii_id]["visible"] = active
    mark_visibility(tree)
    return tree, manifest, {"shy_on": [shy_face, shy_top], "shy_off": [brows_normal, mouth_normal], "eye_normal": eye_normal, "eye_closed": eye_closed, "mouth_normal": mouth_normal, "mouth_open": mouth_open}


def parts_sheet(parts, path):
    keys = list(parts)
    cols, cw, ch = 8, 220, 245
    rows = (len(keys) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + 32, rows * ch + 96), (232, 235, 241))
    d = ImageDraw.Draw(sheet)
    d.text((20, 20), f"SAKI V3 / {len(keys)} SEPARATE ART PARTS / REFERENCE-GUIDED", font=font(23), fill=(38, 46, 66))
    for i, key in enumerate(keys):
        x0, y0 = 16 + (i % cols) * cw, 70 + (i // cols) * ch
        d.rounded_rectangle((x0, y0, x0 + cw - 10, y0 + ch - 12), 10, fill=(63, 69, 85))
        im = Image.fromarray(parts[key])
        bbox = im.getbbox()
        if bbox:
            im = im.crop(bbox)
            im.thumbnail((cw - 30, ch - 55), Image.Resampling.LANCZOS)
            sheet.paste(im, (x0 + (cw - 10 - im.width) // 2, y0 + 8 + (ch - 55 - im.height) // 2), im)
        d.text((x0 + 8, y0 + ch - 37), key, font=font(13), fill=(240, 244, 252))
    sheet.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--scale", type=int, choices=(1, 2, 4), default=4)
    args = parser.parse_args()
    t0 = time.monotonic()
    out = args.output.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    previews = ROOT / "output/previews"
    previews.mkdir(parents=True, exist_ok=True)
    print("Preparing saved generated artwork and V3-specific landmarks...", flush=True)
    base = prepare_source(args.source)
    body = separate_v3_body_parts(base)
    face = render_v3_facial_layers(base)
    parts_dir = out.parent / ("Saki_Miyanaga_V3_Parts" if args.scale == 4 else f"Saki_Miyanaga_V3_Parts_{args.scale}x")
    tree, manifest, toggles = make_tree(body, face, args.scale, parts_dir)
    width, height = 768 * args.scale, 1376 * args.scale
    print(f"Writing {len(manifest)} art layers at {width} x {height}...", flush=True)
    stats = save_psd(str(out), width, height, tree, dpi=300)
    stats.update(verify_psd_strict(str(out)))
    stats["source"] = str(args.source.resolve())
    stats["status"] = "Layered artwork; Cubism rigging and runtime export still required"
    print(json.dumps(stats, ensure_ascii=False), flush=True)
    with out.with_suffix(".parts.json").open("w", encoding="utf-8") as f:
        json.dump({"canvas": [width, height], "scale": args.scale, "coordinate_space": "top-left pixel offsets", "parts": manifest, "clipping": {f"Eye_{s}_Sclera": [f"Eye_{s}_{k}" for k in ("Iris_Base", "Pupil", "Highlight_Main")] for s in ("L", "R")}, "validation": stats}, f, indent=2, ensure_ascii=False)

    normal = composite_nodes_rgba(width, height, tree)
    Image.fromarray(normal).save(out.with_suffix(".png"))
    preview_size = (1152, 2064) if args.scale > 1 else (768, 1376)
    Image.fromarray(normal).resize(preview_size, Image.Resampling.LANCZOS).save(previews / "v3_preview_normal_fullbody.png")
    on_background(normal, (34, 39, 54, 255)).resize(preview_size, Image.Resampling.LANCZOS).save(previews / "v3_preview_dark_background.png")
    on_background(normal, (252, 251, 249, 255)).crop((228 * args.scale, 44 * args.scale, 507 * args.scale, 442 * args.scale)).resize((837, 1194), Image.Resampling.LANCZOS).save(previews / "v3_preview_face_detail.png")
    for node in toggles["shy_on"]:
        node.visible = True
    for node in toggles["shy_off"]:
        node.visible = False
    shy = composite_nodes_rgba(width, height, tree)
    comparison = Image.new("RGB", (1200, 1000), (235, 237, 243))
    cd = ImageDraw.Draw(comparison)
    cd.text((25, 20), "NORMAL", font=font(25), fill=(48, 55, 73))
    cd.text((625, 20), "SHY / EXPRESSION ALTERNATIVE", font=font(25), fill=(120, 65, 81))
    for index, state in enumerate((normal, shy)):
        crop = on_background(state, (252, 250, 249, 255)).crop((226 * args.scale, 42 * args.scale, 510 * args.scale, 488 * args.scale))
        crop.thumbnail((580, 920), Image.Resampling.LANCZOS)
        comparison.paste(crop, (index * 600 + (600 - crop.width) // 2, 65))
    comparison.save(previews / "v3_preview_shy_comparison.png")
    parts_sheet({**body, **face}, previews / "v3_preview_exploded_parts_sheet.png")
    stats["elapsed_seconds"] = round(time.monotonic() - t0, 2)
    out.with_suffix(".validation.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Complete: {out} ({stats['elapsed_seconds']} s)", flush=True)


if __name__ == "__main__":
    main()
