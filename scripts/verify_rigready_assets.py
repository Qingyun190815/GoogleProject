"""Independently verify V4 RigReady PSD and previewer texture regressions.

Run ``python scripts/verify_rigready_assets.py`` after rebuilding the assets.
Only the original V4 PSD, current RigReady PSD and current PNG manifest are
required; no old output/QA backup is used. The report defaults to output/qa.

psd-tools removes the cached PSD preview's white matte in ``topil()``. Those
straight RGBA previews are therefore rendered over white exactly once below.
No production builder/upgrade module is imported and no forced full-document
PSD recomposition is needed.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from scipy import ndimage


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CANVAS = (3072, 5504)
EXPECTED_LOGICAL_CANVAS = (1536, 2752)
EXPECTED_PNG_COUNT = 58
SEAM_ROIS = {
    "viewer_left": (1000, 883, 1285, 899),
    "viewer_right": (1820, 883, 2090, 899),
}
FOREHEAD_ROI = (1100, 500, 1980, 920)
# Local eye-material repairs can change source antialias rounding. The rest
# of the original forehead retains the stricter original-artwork check.
EYE_MATERIAL_ROIS = ((1240,680,1480,850), (1580,680,1825,850))
HIDDEN_GROUPS = (
    "Head_Anchor_Reference_Group",
    "Mouth_Open_Alternative",
    "Eye_R_Closed_Alternative",
    "Eye_L_Closed_Alternative",
    "Expr_Shy_Face",
    "Expr_Shy_Top",
)
VISIBLE_GROUPS = (
    "Head_Face_Group", "Head_Hair_Back_Group", "Head_Hair_Side_Group",
    "Head_Hair_Front_Group", "Eye_R_Group", "Eye_L_Group",
    "Mouth_Normal", "Brows_Normal",
)


def effectively_visible(layer) -> bool:
    current = layer
    while current is not None:
        if not getattr(current, "visible", True):
            return False
        current = getattr(current, "parent", None)
    return True


def cached_rgba(psd: PSDImage) -> Image.Image:
    image = psd.topil(apply_icc=False)
    if image is None or "A" not in image.getbands():
        raise ValueError("PSD cached preview is missing its transparency channel")
    return image.convert("RGBA")


def on_white(image: Image.Image) -> np.ndarray:
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32)
    alpha = rgba[..., 3:4] / 255.0
    return rgba[..., :3] * alpha + 255.0 * (1.0 - alpha)


def stripe_check(original_layer, current_layer) -> dict:
    """Protect original interior stripe RGBA without confusing outer fringe.

    Native white material more than five source pixels inside the original
    collar silhouette is a safe stripe core. Compare raw, lossless layer data
    at identical document coordinates rather than resized PNG screenshots.
    """
    original_image = original_layer.topil()
    current_image = current_layer.topil()
    if original_image is None or current_image is None:
        raise ValueError("Sailor_Collar is missing native layer pixels")
    original = np.asarray(original_image.convert("RGBA"))
    current = np.asarray(current_image.convert("RGBA"))
    old_box, new_box = tuple(original_layer.bbox), tuple(current_layer.bbox)
    aligned = np.zeros_like(original)
    left, top = max(old_box[0], new_box[0]), max(old_box[1], new_box[1])
    right, bottom = min(old_box[2], new_box[2]), min(old_box[3], new_box[3])
    if right > left and bottom > top:
        aligned[top-old_box[1]:bottom-old_box[1], left-old_box[0]:right-old_box[0]] = current[
            top-new_box[1]:bottom-new_box[1], left-new_box[0]:right-new_box[0]
        ]
    rgb = original[..., :3].astype(np.int16)
    interior_distance = ndimage.distance_transform_edt(original[..., 3] > 128)
    white = (rgb.min(axis=2) > 190) & ((rgb.max(axis=2)-rgb.min(axis=2)) < 28)
    protected = white & (original[..., 3] > 0) & (interior_distance > 5)
    count = int(protected.sum())
    changed = int(np.any(aligned[protected] != original[protected], axis=1).sum())
    return {
        "protected_source_pixels": count,
        "changed_rgba_pixels": changed,
        "passed": count > 1000 and changed == 0,
    }


def closed_eye_check(rows: list[dict], previewer_root: Path, source_nodes: dict) -> dict:
    """Check formerly exposed eye-outline pixels with the open eye hidden.

    These witnesses are skin above the source eye. Iris/eyelash ink must not
    remain on any stationary material after closure. Compose native PNGs in
    the previewer's painter order, without the movable open-eye textures.
    """
    box = (1220, 660, 1830, 850)
    by_id = {row["id"]: row for row in rows}
    canvas = Image.new("RGBA", (box[2]-box[0], box[3]-box[1]))
    order = ["Hair_Back", "Ear_R", "Ear_L", "Face_Base", "Nose_Point", "Mouth_Closed",
             "Hair_Fringe_Blink_Backfill",
             "Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Tuft_R",
             "Hair_Front_R", "Hair_Front_L", "Hair_Front_Center",
             "Eye_R_Closed", "Eye_L_Closed", "Brow_R", "Brow_L"]
    for name in order:
        row = by_id.get(name)
        if row is None:
            continue
        with Image.open(previewer_root / row["file"]) as image:
            image = image.convert("RGBA")
            # The previewer's closed line is translated down 2 logical pixels.
            dy = 4 if name.endswith("_Closed") else 0
            canvas.alpha_composite(image, (int(row["orig_x"])-box[0], int(row["orig_y"])+dy-box[1]))
    anchor = source_nodes["Head_Anchor_Reference"]
    reference = anchor.topil().convert("RGBA")
    results = []
    for x, y in ((1632,747), (1661,733), (1283,784), (1774,772)):
        witness = reference.getpixel((x-anchor.left, y-10-anchor.top))
        current = canvas.getpixel((x-box[0], y-box[1]))
        difference = max(abs(a-b) for a,b in zip(current[:3],witness[:3]))
        skin = lambda colour: colour[0]>225 and colour[1]>150 and colour[2]>110
        results.append({"native_point":[x,y], "source_skin_above":list(witness),
                        "closed_rgba":list(current), "max_rgb_difference":difference,
                        "passed":skin(witness) and skin(current) and current[3]>=250 and difference<35})
    hair_roots = []
    for x,y in ((1348,704),(1710,702)):
        witness = reference.getpixel((x-anchor.left,y-anchor.top))
        current = canvas.getpixel((x-box[0],y-box[1]))
        difference = max(abs(a-b) for a,b in zip(current[:3],witness[:3]))
        hair_roots.append({"native_point":[x,y], "source_hair":list(witness),
                           "closed_rgba":list(current), "max_rgb_difference":difference,
                           "passed":current[3]>=250 and difference<=32})
    return {"samples":results, "source_skin_witness_offset_y":-10, "hair_root_samples":hair_roots,
            "passed":all(row["passed"] for row in results+hair_roots)}


def verify(source_path: Path, rigready_path: Path, manifest_path: Path) -> dict:
    started = time.monotonic()
    errors: list[str] = []
    report = {
        "validator": "independent RigReady asset regression",
        "source_psd": str(source_path),
        "rigready_psd": str(rigready_path),
        "manifest": str(manifest_path),
        "errors": errors,
    }

    def check(passed: bool, message: str) -> None:
        if not passed:
            errors.append(message)

    for label, path in (("source", source_path), ("rigready", rigready_path), ("manifest", manifest_path)):
        check(path.is_file(), f"missing_input:{label}:{path}")
    if errors:
        report.update(passed=False, seconds=round(time.monotonic()-started, 3))
        return report

    source = PSDImage.open(source_path)
    rigready = PSDImage.open(rigready_path)
    report["psd_canvas"] = {"source": list(source.size), "rigready": list(rigready.size)}
    check(source.size == EXPECTED_CANVAS, "unexpected_source_canvas")
    check(rigready.size == EXPECTED_CANVAS, "unexpected_rigready_canvas")
    source_cached = cached_rgba(source)
    current_cached = cached_rgba(rigready)

    # Test the exact source coordinates of the former y=890 tip weld. Permit
    # one 8-bit alpha level, not a softened gap hidden by a white background.
    seams = {}
    for name, box in SEAM_ROIS.items():
        before = np.asarray(source_cached.crop(box).getchannel("A"), dtype=np.int16)
        after = np.asarray(current_cached.crop(box).getchannel("A"), dtype=np.int16)
        source_opaque = before >= 250
        loss = source_opaque & (after + 1 < before)
        metrics = {
            "viewport": list(box),
            "source_opaque_pixels": int(source_opaque.sum()),
            "lost_opaque_pixels": int(loss.sum()),
            "min_current_alpha_on_source_opaque": int(after[source_opaque].min()) if source_opaque.any() else None,
        }
        seams[name] = metrics
        check(bool(source_opaque.any()), f"seam_roi_has_no_source_material:{name}")
        check(not loss.any(), f"seam_source_alpha_lost:{name}:{int(loss.sum())}")
    report["tip_weld_alpha"] = seams

    difference = np.abs(on_white(source_cached.crop(FOREHEAD_ROI))-on_white(current_cached.crop(FOREHEAD_ROI)))
    pixel_difference = difference.max(axis=2)
    changed = int((pixel_difference > 8.0).sum())
    mean = float(pixel_difference.mean())
    maximum = float(pixel_difference.max())
    py,px = np.mgrid[FOREHEAD_ROI[1]:FOREHEAD_ROI[3],FOREHEAD_ROI[0]:FOREHEAD_ROI[2]]
    eye_material = np.zeros(pixel_difference.shape,dtype=bool)
    for left,top,right,bottom in EYE_MATERIAL_ROIS:
        eye_material |= (px>=left)&(px<right)&(py>=top)&(py<bottom)
    protected_changed = int(((pixel_difference>8.0)&~eye_material).sum())
    report["forehead_visible_artwork"] = {
        "viewport": list(FOREHEAD_ROI),
        "pixels_over_8": changed,
        "mean_max_channel_difference": round(mean, 8),
        "max_channel_difference": round(maximum, 6),
        "eye_material_repair_regions": [list(box) for box in EYE_MATERIAL_ROIS],
        "protected_pixels_over_8": protected_changed,
        "limits": {"pixels_over_8_exclusive": 1024, "protected_pixels_over_8_exclusive":64,
                   "maximum_inclusive":16, "mean_exclusive":0.25},
    }
    check(changed < 1024, f"forehead_original_artwork_changed:{changed}_pixels_over_8")
    check(protected_changed < 64, f"forehead_outside_eye_repairs_changed:{protected_changed}_pixels_over_8")
    check(maximum <= 16, f"forehead_original_artwork_large_channel_difference:{maximum:.6f}")
    check(mean < 0.25, f"forehead_original_artwork_mean_difference:{mean:.6f}")

    nodes = list(rigready.descendants())
    by_name = {node.name: node for node in nodes}
    source_nodes = {node.name: node for node in source.descendants()}
    check(len(by_name) == len(nodes), "duplicate_psd_layer_names")
    default_states = {}
    for name, expected in [(name, False) for name in HIDDEN_GROUPS] + [(name, True) for name in VISIBLE_GROUPS]:
        node = by_name.get(name)
        actual = effectively_visible(node) if node is not None else None
        default_states[name] = {"expected_visible": expected, "actual_visible": actual}
        check(node is not None and node.is_group(), f"missing_required_group:{name}")
        check(actual == expected, f"incorrect_default_visibility:{name}")
    report["default_group_states"] = default_states
    backfill = by_name.get("Hair_Fringe_Blink_Backfill")
    check(backfill is not None and not backfill.is_group(), "missing_blink_fringe_backfill")
    check(backfill is not None and not effectively_visible(backfill), "blink_backfill_visible_in_default_psd")
    painter_order = [node.name for node in nodes if not node.is_group()]
    fringe_index = max(painter_order.index(name) for name in ("Hair_Front_R","Hair_Front_L","Hair_Front_Center"))
    for name in ("Eye_R_Eyelash_Upper","Eye_L_Eyelash_Upper","Eye_R_Closed","Eye_L_Closed"):
        check(name in painter_order and painter_order.index(name)>fringe_index, f"eye_ink_is_below_fringe_in_psd:{name}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    logical = (manifest.get("canvasW"), manifest.get("canvasH"))
    native = (manifest.get("origW"), manifest.get("origH"))
    check(logical == EXPECTED_LOGICAL_CANVAS, "unexpected_manifest_logical_canvas")
    check(native == EXPECTED_CANVAS, "unexpected_manifest_native_canvas")
    check(manifest.get("texturePixelRatio") == 2, "missing_native_texture_pixel_ratio")
    rows = manifest.get("layers", [])
    check(isinstance(rows, list), "manifest_layers_is_not_a_list")
    rows = rows if isinstance(rows, list) else []
    check(len(rows) == EXPECTED_PNG_COUNT, f"unexpected_png_reference_count:{len(rows)}")
    ids = [row.get("id") for row in rows]
    check(len(set(ids)) == len(ids), "duplicate_manifest_layer_ids")
    expected_ids = {node.name for node in nodes if not node.is_group()} - {"Head_Anchor_Reference"}
    check(set(ids) == expected_ids, "manifest_does_not_reference_each_exported_psd_layer_once")

    # Manifest references are relative to the previewer's root, not to assets/.
    previewer_root = manifest_path.parent.parent.resolve()
    asset_results = []
    seen_files = set()
    for row in rows:
        name = str(row.get("id", "<missing>"))
        result = {"id": name}
        required = ("file", "group", "visible", "x", "y", "w", "h", "orig_x", "orig_y", "orig_w", "orig_h")
        missing = [field for field in required if field not in row]
        if missing:
            errors.append(f"manifest_fields_missing:{name}:{','.join(missing)}")
            asset_results.append(result)
            continue
        numeric_fields = ("x", "y", "w", "h", "orig_x", "orig_y", "orig_w", "orig_h")
        numeric = all(isinstance(row[field], (int, float)) and math.isfinite(row[field]) for field in numeric_fields)
        check(numeric, f"manifest_nonfinite_coordinates:{name}")
        if numeric:
            exact_half = all(row[field] == row["orig_"+field]/2 for field in ("x", "y", "w", "h"))
            integer_source = all(float(row[field]).is_integer() for field in ("orig_x", "orig_y", "orig_w", "orig_h"))
            check(exact_half, f"rounded_or_incorrect_logical_geometry:{name}")
            check(integer_source and row["orig_w"] > 0 and row["orig_h"] > 0, f"invalid_source_crop_geometry:{name}")
            result["exact_half_geometry"] = exact_half
        asset = (previewer_root / str(row["file"])).resolve()
        allowed_path = asset.is_relative_to(previewer_root)
        check(allowed_path, f"asset_reference_outside_previewer:{name}")
        check(asset not in seen_files, f"duplicate_png_reference:{name}")
        seen_files.add(asset)
        check(asset.is_file(), f"missing_png:{name}:{asset}")
        if allowed_path and asset.is_file():
            try:
                with Image.open(asset) as image:
                    result["natural_size"] = list(image.size)
                    result["mode"] = image.mode
                    expected_size = (row["orig_w"], row["orig_h"])
                    check(image.size == expected_size, f"png_is_not_original_resolution:{name}")
                    check(image.format == "PNG" and image.mode == "RGBA", f"png_is_not_rgba:{name}")
                    if "A" in image.getbands():
                        check(image.getchannel("A").getbbox() is not None, f"empty_png:{name}")
            except OSError as exc:
                errors.append(f"unreadable_png:{name}:{exc}")
        node = by_name.get(name)
        check(node is not None and not node.is_group(), f"manifest_references_unknown_art_layer:{name}")
        if node is not None:
            check(row["visible"] == effectively_visible(node), f"png_default_visibility_differs_from_psd:{name}")
            check(node.parent is not None and row["group"] == node.parent.name, f"png_group_differs_from_psd:{name}")
            if allowed_path and asset.is_file() and numeric:
                native_layer = node.topil().convert("RGBA")
                x, y = int(row["orig_x"])-node.left, int(row["orig_y"])-node.top
                crop = native_layer.crop((x,y,x+int(row["orig_w"]),y+int(row["orig_h"])))
                with Image.open(asset) as exported:
                    identical = np.array_equal(np.asarray(crop),np.asarray(exported.convert("RGBA")))
                result["rgba_identical_to_psd"] = identical
                check(identical, f"png_rgba_differs_from_psd:{name}")
        if name.startswith("Shy_") or row["group"] in HIDDEN_GROUPS:
            check(row["visible"] is False, f"alternative_png_visible_at_rest:{name}")
        asset_results.append(result)
    report["png_manifest"] = {
        "reference_count": len(rows), "expected_count": EXPECTED_PNG_COUNT,
        "logical_canvas": list(logical), "native_canvas": list(native),
        "texture_pixel_ratio": manifest.get("texturePixelRatio"), "layers": asset_results,
    }
    if not errors or all(error.startswith("forehead_") for error in errors):
        closed = closed_eye_check(rows, previewer_root, source_nodes)
        report["closed_eye_stationary_materials"] = closed
        check(closed["passed"], "closed_eye_contains_static_open_eye_outline")

    if "Sailor_Collar" in source_nodes and "Sailor_Collar" in by_name:
        stripes = stripe_check(source_nodes["Sailor_Collar"], by_name["Sailor_Collar"])
        report["original_collar_stripe_protection"] = stripes
        check(stripes["passed"], "original_collar_stripe_rgba_changed")
    else:
        errors.append("missing_collar_layer_for_stripe_protection_check")
    report.update(passed=not errors, seconds=round(time.monotonic()-started, 3))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "output/Saki_Miyanaga_Reference4View_V4_Live2D.psd")
    parser.add_argument("--rigready", type=Path, default=ROOT / "output/Saki_Miyanaga_V4_RigReady_Live2D.psd")
    parser.add_argument("--manifest", type=Path, default=ROOT / "v4_rig_previewer/assets/manifest.json")
    parser.add_argument("--report", type=Path, default=ROOT / "output/qa/rigready-assets-validation.json")
    args = parser.parse_args()
    report = verify(args.source.resolve(), args.rigready.resolve(), args.manifest.resolve())
    destination = args.report.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: report.get(key) for key in ("passed", "tip_weld_alpha", "forehead_visible_artwork", "original_collar_stripe_protection", "errors", "seconds")}, ensure_ascii=True))
    print(f"Report: {destination}")
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
