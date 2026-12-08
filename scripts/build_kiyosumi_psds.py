"""Build independent Cubism import PSDs from the four Kiyosumi portraits."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.constants import Compression
from scipy import ndimage

from kiyosumi_body_parts import separate_body_parts
from kiyosumi_head_parts import infer_head_spec, separate_head_parts
from psd_writer import PSDGroup, PSDLayer, save_psd


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "kiyosumi"
CHARACTERS = {
    "Nodoka_Haramura": "nodoka",
    "Yuuki_Kataoka": "yuuki",
    "Hisa_Takei": "hisa",
    "Mako_Someya": "mako",
}
KEYED_EXPRESSION_LAYERS = {"Eye_R_Closed", "Eye_L_Closed", "Mouth_Cavity", "Mouth_Tongue", "Mouth_Teeth"}

# Keep template-recognizable names and painter's order for corresponding layers.
LAYER_GROUPS = (
    ("Head_Hair_Back_Group", ("Hair_Back", "Hair_Pigtail_Back_R", "Hair_Pigtail_Back_L")),
    ("Leg_R_Group", ("Thigh_Bare_R", "Sock_R", "Shoe_R", "Sock_Bow_R")),
    ("Leg_L_Group", ("Thigh_Bare_L", "Sock_L", "Shoe_L", "Sock_Bow_L")),
    ("Skirt_Group", ("Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center", "Waist_Pouch", "Waist_Belt", "Waist_Belt_Cat")),
    ("Arm_R_Group", ("Arm_Upper_R", "Arm_Lower_R", "Hand_R")),
    ("Arm_L_Group", ("Arm_Upper_L", "Arm_Lower_L", "Hand_L")),
    ("Blouse_Group", ("Sleeve_Short_R", "Sleeve_Short_L", "Sailor_Blouse_Torso")),
    ("Neck_Continuation_Group", ("Neck_Collarbone_Continuation",)),
    ("Head_Neck_Group", ("Neck_Skin",)),
    ("Collar_Scarf_Group", ("Sailor_Collar", "Neck_Ribbon", "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot")),
    ("Uniform_Accessories", ("Accessory", "Body_Details")),
    ("Head_Face_Group", ("Ear_R", "Ear_L", "Face_Base", "Nose_Point")),
    ("Mouth_Open_Alternative", ("Mouth_Cavity", "Mouth_Tongue", "Mouth_Teeth")),
    ("Mouth_Normal", ("Mouth_Closed",)),
    ("Eye_R_Group", ("Eye_R_Sclera", "Eye_R_Iris_Base", "Eye_R_Highlight_Main")),
    ("Eye_L_Group", ("Eye_L_Sclera", "Eye_L_Iris_Base", "Eye_L_Highlight_Main")),
    ("Head_Hair_Side_Group", ("Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Tuft_R", "Hair_Pigtail_R", "Hair_Pigtail_L")),
    ("Head_Hair_Front_Group", ("Hair_Fringe_Blink_Backfill", "Hair_Front_R", "Hair_Front_L", "Hair_Front_Center")),
    ("Eye_Ink_Group", ("Eye_R_Eyelash_Upper", "Eye_L_Eyelash_Upper")),
    ("Eye_R_Closed_Alternative", ("Eye_R_Closed",)),
    ("Eye_L_Closed_Alternative", ("Eye_L_Closed",)),
    ("Brows_Normal", ("Brow_R", "Brow_L")),
    ("Head_Accessories", ("Glasses", "Glasses_R", "Glasses_L", "Hair_Clip", "Hair_Ribbon_R", "Hair_Ribbon_L")),
)


def save_native_psd(path: Path, organized: PSDImage, groups: list[PSDGroup]) -> None:
    # Extra PSD folders become Parts when applying a Cubism template. Keep
    # each drawable and let the imported keyforms control expression opacity.
    layers = [
        replace(layer, visible=True) if layer.name in KEYED_EXPRESSION_LAYERS else layer
        for group in groups for layer in group.children
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    save_psd(str(path), *organized.size, layers)

    native = PSDImage.open(path)
    originals = [layer for layer in organized.descendants() if not layer.is_group()]
    if (native.size != organized.size or len(native) != len(originals)
            or native._record.image_data.compression != Compression.RLE):
        raise ValueError(f"Native PSD verification failed for {path}")
    for layer, original in zip(native, originals, strict=True):
        expected_visible = original.is_visible() or original.name in KEYED_EXPRESSION_LAYERS
        if (layer.is_group() or (layer.name, layer.bbox) != (original.name, original.bbox)
                or layer.visible != expected_visible or layer._channels != original._channels
                or any(channel.compression != Compression.RLE for channel in layer._channels)):
            raise ValueError(f"Native PSD layer verification failed for {path}: {original.name}")


def build_character(
    name: str, artwork: Path, destination: Path, annotation: dict, *,
    native_destination: Path | None = None, alpha_floor: int = 4,
    trim_isolated_alpha: bool = False,
) -> dict:
    if native_destination is not None and native_destination.resolve() == destination.resolve():
        raise ValueError("Organized and native PSDs require distinct output directories")
    source_path = artwork / f"{name}.png"
    with Image.open(source_path) as image:
        if "A" not in image.getbands():
            raise ValueError(f"Expected transparent RGBA source: {source_path}")
        rgba = np.array(image.convert("RGBA"))
    height, width = rgba.shape[:2]
    alpha = rgba[:, :, 3]
    if not np.any(alpha < 5) or not np.any(alpha >= 240):
        raise ValueError(f"Missing transparent canvas or solid character in {source_path}")

    # Keep the untouched generator PNG alongside the PSD. The model needs an
    # opaque interior so an overlap placed under a moving cut remains hidden.
    alpha[alpha >= 250] = 255
    alpha[alpha <= alpha_floor] = 0
    if trim_isolated_alpha:
        # Keep antialiasing attached to substantive art and discard detached,
        # faint generator pixels that would enlarge template mesh bounds.
        connected = ndimage.binary_propagation(
            alpha >= 128, structure=np.ones((3, 3), dtype=bool), mask=alpha > 0,
        )
        alpha[~connected] = 0
    rgba[alpha == 0] = 0

    head_spec = annotation.get("head") or infer_head_spec(rgba, CHARACTERS[name])
    head = separate_head_parts(rgba, head_spec)
    body = separate_body_parts(rgba, annotation.get("body"), body_mask=~head.source_mask)

    layers: dict[str, PSDLayer] = {}
    for key, pixels in body.items():
        if np.any(pixels[:, :, 3]):
            layers[key] = PSDLayer(key, key, pixels)
    for key, part in head.parts.items():
        if key in layers:
            raise ValueError(f"Both separators supplied part {key!r} in {name}")
        if np.any(part.image[:, :, 3]):
            layers[key] = PSDLayer(key, key, part.image, part.offset_x, part.offset_y, visible=part.visible)

    if len(layers) > 100:
        raise ValueError(f"Cubism FREE ArtMesh limit exceeded by {name}: {len(layers)}")
    nodes: list[PSDGroup] = []
    remaining = layers.copy()
    for group, keys in LAYER_GROUPS:
        children = [remaining.pop(key) for key in keys if key in remaining]
        if children:
            nodes.append(PSDGroup(group, group, children))
    # Custom original art such as ribbons and glasses still needs to be
    # imported even when there is no matching ArtMesh in the template.
    if remaining:
        nodes.append(PSDGroup("Character_Details", "Character_Details", list(remaining.values())))

    destination.mkdir(parents=True, exist_ok=True)
    model_file = destination / f"{name}.psd"
    save_psd(str(model_file), width, height, nodes)
    psd = PSDImage.open(model_file)
    actual_layers = {layer.name for layer in psd.descendants() if not layer.is_group()}
    if psd.size != (width, height) or actual_layers != layers.keys():
        raise ValueError(f"PSD verification failed for {name}")

    preview = psd.composite(force=True).convert("RGBA")
    rendered = np.asarray(preview).astype(np.int16)
    reference = rgba.astype(np.int16)
    expected_visible = reference[:, :, 3] >= 128
    actual_visible = rendered[:, :, 3] >= 128
    visible_difference = (
        np.max(np.abs(rendered - reference), axis=2) > 8
    ) & (expected_visible | actual_visible)
    silhouette_difference = np.count_nonzero(actual_visible ^ expected_visible)
    visible_pixels = np.count_nonzero(expected_visible)
    if silhouette_difference > max(10, visible_pixels * 0.005):
        raise ValueError(f"Layer composition materially changed the silhouette of {name}")
    preview.save(destination / f"{name}_layered.png")
    result = {
        "character": name,
        "artwork": str(source_path),
        "psd": str(model_file),
        "preview": str(destination / f"{name}_layered.png"),
        "canvas": [width, height],
        "layers": sorted(actual_layers),
        "visible_difference_pixels": int(np.count_nonzero(visible_difference)),
        "silhouette_difference_pixels": int(silhouette_difference),
        "diagnostics": head.diagnostics,
    }
    if native_destination is not None:
        native_path = native_destination / model_file.name
        save_native_psd(native_path, psd, nodes)
        result["native_psd"] = str(native_path)
    (destination / f"{name}.parts.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER", help="one or more character file stems")
    parser.add_argument("--artwork", type=Path, default=OUTPUT / "art")
    parser.add_argument("--destination", type=Path, default=OUTPUT / "psd")
    parser.add_argument("--native-destination", type=Path, help="also write flat Cubism import PSDs")
    parser.add_argument("--annotations", type=Path, default=OUTPUT / "annotations.json")
    args = parser.parse_args()

    unknown = set(args.characters).difference(CHARACTERS)
    if unknown:
        parser.error(f"unknown characters: {', '.join(sorted(unknown))}")

    annotations = json.loads(args.annotations.read_text(encoding="utf-8")) if args.annotations.exists() else {}
    for character in args.characters or CHARACTERS:
        report = build_character(
            character, args.artwork, args.destination, annotations.get(character, {}),
            native_destination=args.native_destination,
        )
        print(f"{character}: {len(report['layers'])} layers, {report['psd']}", flush=True)
        if args.native_destination is not None:
            print(f"  Cubism import PSD: {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
