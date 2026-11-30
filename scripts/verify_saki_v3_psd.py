"""Independently inspect a Saki V3 PSD with psd-tools (no builder imports).

Usage: python scripts/verify_saki_v3_psd.py output/model.psd
The default force-composite checks cover native-coordinate head/chest ROIs and
scale with the PSD canvas. Reports never overwrite the builder's validation.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from scipy import ndimage


EXPECTED_HIDDEN = (
    "Mouth_Open_Alternative", "Eye_R_Closed_Alternative",
    "Eye_L_Closed_Alternative", "Expr_Shy_Face", "Expr_Shy_Top",
)
EXPECTED_VISIBLE = ("Mouth_Normal", "Eye_R_Group", "Eye_L_Group", "Brows_Normal")
NATIVE_ROIS = {
    "head": (215, 40, 550, 300),
    "chest": (265, 285, 500, 640),
}


def effectively_visible(layer) -> bool:
    current = layer
    while current is not None:
        if not getattr(current, "visible", True):
            return False
        current = getattr(current, "parent", None)
    return True


def component_check(layer, scale: float, alpha_threshold: int) -> dict:
    """Find small disconnected opaque islands far from substantial components.

    Areas and distances are also reported in native pixels, so the same rules
    apply to native QA files and their final 4x exports. Separate substantial
    motifs, such as the two cheeks, can both anchor nearby small details.
    """
    im = layer.topil()
    result = {"name": layer.name, "bbox": list(layer.bbox)}
    if im is None or "A" not in im.getbands():
        return {**result, "error": "missing_rgba_layer_data", "suspect_islands": []}
    alpha = np.asarray(im.getchannel("A"))
    mask = alpha >= alpha_threshold
    labels, count = ndimage.label(mask, structure=np.ones((3, 3)))
    if count == 0:
        return {**result, "components": 0, "suspect_islands": [], "empty": True}
    areas = np.bincount(labels.ravel())
    areas[0] = 0
    main_id = int(areas.argmax())
    main_area = int(areas[main_id])
    anchor_min_area = min(main_area, max(12.0 * scale * scale, main_area * 0.02))
    anchor_ids = np.flatnonzero(areas >= anchor_min_area).tolist()
    if main_id not in anchor_ids:
        anchor_ids.append(main_id)
    anchors = np.isin(labels, anchor_ids)
    distance = ndimage.distance_transform_edt(~anchors)
    regions = ndimage.find_objects(labels)
    main_region = regions[main_id - 1]
    main_diag = float(np.hypot(
        main_region[0].stop - main_region[0].start,
        main_region[1].stop - main_region[1].start,
    ))
    far_threshold = max(10.0 * scale, main_diag * 0.10)
    small_threshold = max(36.0 * scale * scale, main_area * 0.003)
    suspects = []
    for index, region in enumerate(regions, 1):
        if region is None or index in anchor_ids or areas[index] > small_threshold:
            continue
        selected = labels[region] == index
        gap = float(distance[region][selected].min())
        if gap <= far_threshold:
            continue
        y, x = region
        suspects.append({
            "area_px": int(areas[index]),
            "native_area_px": round(float(areas[index] / (scale * scale)), 3),
            "distance_px": round(gap, 3),
            "native_distance_px": round(gap / scale, 3),
            "bbox": [x.start + layer.left, y.start + layer.top,
                     x.stop + layer.left, y.stop + layer.top],
        })
    return {
        **result, "components": int(count), "opaque_pixels": int(mask.sum()),
        "largest_component_pixels": main_area,
        "suspect_islands": suspects,
    }


def composite_difference(cached: Image.Image, recomposed: Image.Image) -> dict:
    cached_a = np.asarray(cached.convert("RGBA"), dtype=np.float32)
    actual_a = np.asarray(recomposed.convert("RGBA"), dtype=np.float32)
    alpha_error = np.abs(cached_a[:, :, 3] - actual_a[:, :, 3])
    metrics = {}
    for label, background in (("white", 255.0), ("dark", 24.0)):
        def flatten(rgba):
            alpha = rgba[:, :, 3:4] / 255.0
            return rgba[:, :, :3] * alpha + background * (1.0 - alpha)
        error = np.abs(flatten(cached_a) - flatten(actual_a))
        metrics[label] = {
            "rgb_mean_abs": round(float(error.mean()), 6),
            "rgb_max_abs": round(float(error.max()), 6),
            "pixels_error_over_3": round(float((error.max(axis=2) > 3).mean()), 8),
            "pixels_error_over_8": round(float((error.max(axis=2) > 8).mean()), 8),
        }
    metrics["alpha_mean_abs"] = round(float(alpha_error.mean()), 6)
    metrics["alpha_max_abs"] = round(float(alpha_error.max()), 6)
    metrics["passed"] = bool(
        metrics["alpha_mean_abs"] <= 0.5
        and all(metrics[k]["rgb_mean_abs"] <= 1.0
                and metrics[k]["pixels_error_over_8"] <= 0.005
                for k in ("white", "dark"))
    )
    return metrics


def verify(path: Path, alpha_threshold: int = 32) -> dict:
    started = time.monotonic()
    psd = PSDImage.open(path)
    scale = psd.width / 768.0
    all_nodes = list(psd.descendants())
    groups = [layer for layer in all_nodes if layer.is_group()]
    leaves = [layer for layer in all_nodes if not layer.is_group()]
    by_name = {layer.name: layer for layer in all_nodes}
    errors = []
    if len(by_name) != len(all_nodes):
        errors.append("duplicate_layer_names")
    if abs(psd.height / 1376.0 - scale) > 1e-6:
        errors.append("unexpected_canvas_aspect_ratio")
    flags = {}
    for desired, names in ((False, EXPECTED_HIDDEN), (True, EXPECTED_VISIBLE)):
        for name in names:
            layer = by_name.get(name)
            actual = None if layer is None else effectively_visible(layer)
            flags[name] = {"expected_visible": desired, "actual_visible": actual}
            if layer is None or not layer.is_group() or actual != desired:
                errors.append(f"incorrect_default_state:{name}")
            if layer is not None and not any(not x.is_group() for x in layer.descendants()):
                errors.append(f"empty_alternative_group:{name}")
    cached = psd.topil()
    if cached is None or cached.mode != "RGBA":
        errors.append("cached_composite_is_not_rgba")
    alpha_extrema = None
    if cached is not None and "A" in cached.getbands():
        alpha_extrema = list(cached.getchannel("A").getextrema())
        if alpha_extrema != [0, 255]:
            errors.append("cached_composite_missing_expected_transparency")
    roi_results = {}
    if cached is not None:
        for name, native_box in NATIVE_ROIS.items():
            viewport = tuple(int(round(v * scale)) for v in native_box)
            roi_started = time.monotonic()
            forced = psd.composite(viewport=viewport, force=True)
            metrics = composite_difference(cached.crop(viewport), forced)
            roi_results[name] = {
                "viewport": list(viewport),
                "seconds": round(time.monotonic() - roi_started, 3), **metrics,
            }
            if not metrics["passed"]:
                errors.append(f"cached_force_composite_mismatch:{name}")
    component_results = [
        component_check(layer, scale, alpha_threshold)
        for layer in leaves if effectively_visible(layer)
    ]
    suspects = [item["name"] for item in component_results if item["suspect_islands"]]
    return {
        "source": str(path), "validator": "independent psd-tools",
        "canvas": list(psd.size), "scale": scale,
        "groups": len(groups), "art_layers": len(leaves),
        "effectively_visible_layers": len(component_results),
        "cached_mode": None if cached is None else cached.mode,
        "cached_alpha_extrema": alpha_extrema,
        "default_states": flags, "forced_roi_comparison": roi_results,
        "alpha_island_scan": {
            "alpha_threshold": alpha_threshold,
            "suspect_layer_names": suspects, "layers": component_results,
            "note": "Small distant islands are review warnings, not proof of defects.",
        },
        "errors": errors, "passed": not errors,
        "seconds": round(time.monotonic() - started, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("psd", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--alpha-threshold", type=int, default=32)
    args = parser.parse_args()
    path = args.psd.resolve()
    report_path = args.report or path.with_suffix(".independent-validation.json")
    report = verify(path, args.alpha_threshold)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "passed", "canvas", "groups", "art_layers", "cached_mode", "errors", "seconds"
    )}, ensure_ascii=True))
    print(f"Suspect islands: {report['alpha_island_scan']['suspect_layer_names']}")
    print(f"Report: {report_path}")
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
