"""Independent psd-tools verification of the V4 layered character artwork.

Usage: python scripts/verify_saki_v4_psd.py output/model.psd
Use --scale 1 for a native-size QA export. Optional expressions are permitted;
only the normal head groups and hidden reference anchor are required.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from psd_tools import PSDImage

from verify_saki_v3_psd import (
    component_check, composite_difference, effectively_visible,
)


NORMAL_GROUPS = (
    "Head_Face_Group", "Eye_R_Group", "Eye_L_Group",
    "Head_Hair_Back_Group", "Head_Hair_Side_Group",
    "Head_Hair_Front_Group", "Mouth_Normal",
)
ANCHOR_GROUP = "Head_Anchor_Reference_Group"
NATIVE_ROIS = {
    "head": (215, 40, 555, 310),
    "chest": (265, 300, 500, 640),
}


def verify(path: Path, scale: int = 4, alpha_threshold: int = 32) -> dict:
    started = time.monotonic()
    psd = PSDImage.open(path)
    all_nodes = list(psd.descendants())
    groups = [layer for layer in all_nodes if layer.is_group()]
    leaves = [layer for layer in all_nodes if not layer.is_group()]
    by_name = {layer.name: layer for layer in all_nodes}
    errors = []
    if len(by_name) != len(all_nodes):
        errors.append("duplicate_layer_names")
    if psd.size != (768 * scale, 1376 * scale):
        errors.append("unexpected_canvas_size")

    states = {}
    for name in (*NORMAL_GROUPS, ANCHOR_GROUP):
        expected = name != ANCHOR_GROUP
        layer = by_name.get(name)
        actual = None if layer is None else effectively_visible(layer)
        states[name] = {"expected_visible": expected, "actual_visible": actual}
        if layer is None or not layer.is_group():
            errors.append(f"missing_required_group:{name}")
        elif actual != expected:
            errors.append(f"incorrect_default_state:{name}")
        if layer is not None and not any(not child.is_group() for child in layer.descendants()):
            errors.append(f"empty_required_group:{name}")

    # Check hidden reference/alternative art as well as default visible layers.
    layer_results = []
    for layer in leaves:
        image = layer.topil()
        record = {
            "name": layer.name, "bbox": list(layer.bbox),
            "effectively_visible": effectively_visible(layer),
            "mode": None if image is None else image.mode,
        }
        if image is None or "A" not in image.getbands():
            record["nonempty"] = False
            errors.append(f"missing_rgba_layer_data:{layer.name}")
        else:
            alpha = image.getchannel("A")
            record["alpha_extrema"] = list(alpha.getextrema())
            record["nonempty"] = alpha.getbbox() is not None
            if not record["nonempty"]:
                errors.append(f"empty_art_layer:{layer.name}")
        layer_results.append(record)

    cached = psd.topil()
    alpha_extrema = None
    if cached is None or cached.mode != "RGBA":
        errors.append("cached_composite_is_not_rgba")
    if cached is not None and "A" in cached.getbands():
        alpha_extrema = list(cached.getchannel("A").getextrema())
        if alpha_extrema != [0, 255]:
            errors.append("cached_composite_missing_expected_transparency")

    comparisons = {}
    if cached is not None:
        for name, native_box in NATIVE_ROIS.items():
            viewport = tuple(v * scale for v in native_box)
            roi_started = time.monotonic()
            print(f"Independently compositing {name}: {viewport}", flush=True)
            forced = psd.composite(viewport=viewport, force=True)
            metrics = composite_difference(cached.crop(viewport), forced)
            comparisons[name] = {
                "viewport": list(viewport),
                "seconds": round(time.monotonic() - roi_started, 3), **metrics,
            }
            if not metrics["passed"]:
                errors.append(f"cached_force_composite_mismatch:{name}")

    component_results = [
        component_check(layer, scale, alpha_threshold)
        for layer in leaves if effectively_visible(layer)
    ]
    return {
        "source": str(path), "validator": "independent psd-tools V4",
        "canvas": list(psd.size), "expected_canvas": [768 * scale, 1376 * scale],
        "scale": scale, "groups": len(groups), "art_layers": len(leaves),
        "cached_mode": None if cached is None else cached.mode,
        "cached_alpha_extrema": alpha_extrema,
        "required_default_states": states,
        "art_layer_checks": layer_results,
        "forced_roi_comparison": comparisons,
        "alpha_island_scan": {
            "alpha_threshold": alpha_threshold,
            "suspect_layer_names": [
                item["name"] for item in component_results if item["suspect_islands"]
            ],
            "layers": component_results,
            "note": "Small distant islands are review warnings, not proof of defects.",
        },
        "errors": errors, "passed": not errors,
        "seconds": round(time.monotonic() - started, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("psd", type=Path)
    parser.add_argument("--scale", type=int, choices=(1, 2, 4), default=4)
    parser.add_argument("--alpha-threshold", type=int, default=32)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    path = args.psd.resolve()
    report_path = args.report or path.with_suffix(".independent-validation.json")
    report = verify(path, args.scale, args.alpha_threshold)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "passed", "canvas", "groups", "art_layers", "cached_mode", "errors", "seconds"
    )}, ensure_ascii=True))
    print(f"Suspect islands: {report['alpha_island_scan']['suspect_layer_names']}")
    print(f"Report: {report_path}")
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
