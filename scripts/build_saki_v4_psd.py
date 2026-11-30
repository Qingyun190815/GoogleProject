"""V4: rebuild the head from its new original artwork, keeping its native face.

The source head is separated at its original resolution and resized only once
into the final PSD. No V3 procedural face, jaw, or eye renderer is used.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from psd_writer import PSDGroup, PSDLayer, save_psd, composite_nodes_rgba
from part_separator_v3 import separate_v3_body_parts
from head_separator_v4 import separate_head_v4, LANDMARKS, NORMAL_ORDER
from build_saki_v2_psd import verify_psd_strict


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/reference/saki_v4_head_generated.png"
OUTPUT = ROOT / "output/Saki_Miyanaga_Reference4View_V4_Live2D.psd"
W, H = 3072, 5504


def font(size):
    return ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)


def background(arr, color):
    im = Image.new("RGBA", (arr.shape[1], arr.shape[0]), color)
    im.alpha_composite(Image.fromarray(arr))
    return im.convert("RGB")


def head_transform(source):
    er, el, crown = [LANDMARKS[key] for key in ("eye_r", "eye_l", "crown")]
    eye_y = (er[1] + el[1]) / 2
    sx = (422.5 - 345.5) * 4 / (el[0] - er[0])
    sy = (204 - 50) * 4 / (eye_y - crown[1])
    size = (round(source.shape[1] * sx), round(source.shape[0] * sy))
    sx, sy = size[0] / source.shape[1], size[1] / source.shape[0]
    offset = (round(384 * 4 - (er[0] + el[0]) / 2 * sx), round(204 * 4 - eye_y * sy))
    return size, offset, {"scale_x": sx, "scale_y": sy, "offset": list(offset), "source_landmarks": LANDMARKS}


def registered_raster(parts, source, order, size):
    """Resample colour once and categorical ownership separately.

    Resizing every cut-out's alpha independently leaves fractional coverage
    at internal cuts, which can reveal pale underpaint around eyes and joints.
    A shared categorical mask keeps a pixel on exactly one visible part while
    retaining the hidden continuation under parts farther up the layer stack.
    """
    labels = np.full(source.shape[:2], -1, dtype=np.int32)
    ids = {}
    for i, key in enumerate(order):
        if key in parts:
            ids[key] = i
            labels[parts[key][..., 3] > 0] = i
    labels[source[..., 3] == 0] = -1
    target_labels = np.array(Image.fromarray(labels).resize(size, Image.Resampling.NEAREST))
    colour = np.array(Image.fromarray(source).resize(size, Image.Resampling.LANCZOS))
    # Generated interior pixels are often alpha 253/254. Treat these as opaque
    # material so hidden eye whites/clean skin remain underneath movable art;
    # only the actual silhouette feather suppresses the lower backing layers.
    colour[..., 3][colour[..., 3] >= 250] = 255
    return target_labels, colour, ids


def assemble(body, head, source, body_source, parts_dir):
    parts_dir.mkdir(parents=True, exist_ok=True)
    size, offset, transform = head_transform(source)
    manifest, cards = {}, {}
    head_keys = set(head)
    head_labels, head_colour, head_ids = registered_raster(head, source, NORMAL_ORDER, size)
    body_order = []
    for side in ("R", "L"):
        body_order += [f"Thigh_Bare_{side}", f"Sock_{side}", f"Shoe_{side}"]
    body_order += ["Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center"]
    for side in ("R", "L"):
        body_order += [f"Arm_Upper_{side}", f"Arm_Lower_{side}", f"Hand_{side}"]
    body_order += ["Sleeve_Short_R", "Sleeve_Short_L", "Sailor_Blouse_Torso", "Neck_Collarbone_Continuation", "Sailor_Collar", "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot"]
    body_labels, body_colour, body_ids = registered_raster(body, body_source, body_order, (W, H))

    def preserve_registered_colour(im, key, is_head):
        labels, colour, ids = ((head_labels, head_colour, head_ids) if is_head else (body_labels, body_colour, body_ids))
        if key not in ids:
            return im  # Hidden expression alternatives are separately drawn.
        pixels = np.array(im)
        own = labels == ids[key]
        remove = (labels < ids[key]) | ((colour[..., 3] < 255) & ~own)
        pixels[remove, 3] = 0
        pixels[own] = colour[own]
        pixels[pixels[..., 3] == 0, :3] = 0
        return Image.fromarray(pixels)

    def layer(key, visible=True, anchor=False):
        is_head = key in head_keys or anchor
        arr = source if anchor else (head[key] if is_head else body[key])
        im = Image.fromarray(arr)
        if is_head:
            # Shared resize geometry prevents per-part rounding from moving
            # eyelashes or leaving seams between the source-pixel partitions.
            im = im.resize(size, Image.Resampling.LANCZOS)
            ox, oy = offset
            if not anchor:
                im = preserve_registered_colour(im, key, True)
            if key == "Neck_Skin":
                pixels = np.array(im)
                global_y = np.arange(im.height)[:, None] + oy
                fade = np.clip((328 * 4 - global_y) / (7 * 4), 0, 1)
                pixels[..., 3] = np.rint(pixels[..., 3] * fade).astype(np.uint8)
                im = Image.fromarray(pixels)
        else:
            im = im.resize((im.width * 4, im.height * 4), Image.Resampling.LANCZOS)
            im = preserve_registered_colour(im, key, False)
            ox = oy = 0
        bbox = im.getbbox()
        if bbox is None:
            raise ValueError(f"Empty artwork part: {key}")
        cropped = im.crop(bbox)
        ox, oy = ox + bbox[0], oy + bbox[1]
        cropped.save(parts_dir / f"{key}.png")
        manifest[key] = {"file": f"{parts_dir.name}/{key}.png", "offset": [ox, oy], "size": list(cropped.size), "visible": visible, "source": "V4 generated head" if is_head else "V3 body"}
        if not anchor:
            cards[key] = cropped
        return PSDLayer(key, key, np.array(cropped), offset_x=ox, offset_y=oy, visible=visible)

    def group(name, keys, visible=True):
        found = [key for key in keys if key in body or key in head]
        return PSDGroup(name, name, [layer(key) for key in found], visible=visible)

    tree = [group("Head_Hair_Back_Group", ["Hair_Back"])]
    for side in ("R", "L"):
        tree.append(group(f"Leg_{side}_Group", [f"Thigh_Bare_{side}", f"Sock_{side}", f"Shoe_{side}"]))
    tree.append(group("Skirt_Group", ["Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center"]))
    for side in ("R", "L"):
        tree.append(group(f"Arm_{side}_Group", [f"Arm_Upper_{side}", f"Arm_Lower_{side}", f"Hand_{side}"]))
    tree += [
        group("Blouse_Group", ["Sleeve_Short_R", "Sleeve_Short_L", "Sailor_Blouse_Torso"]),
        group("Neck_Continuation_Group", ["Neck_Collarbone_Continuation"]),
        group("Head_Neck_Group", ["Neck_Skin"]),
        group("Collar_Scarf_Group", ["Sailor_Collar", "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot"]),
        group("Head_Face_Group", ["Ear_R", "Ear_L", "Face_Base", "Face_Blush_Normal", "Nose_Point"]),
    ]
    mouth_open = group("Mouth_Open_Alternative", ["Mouth_Cavity", "Mouth_Tongue", "Mouth_Teeth"], False)
    if mouth_open.children:
        tree.append(mouth_open)
    tree.append(group("Mouth_Normal", ["Mouth_Closed"]))
    for side in ("R", "L"):
        tree.append(group(f"Eye_{side}_Group", [f"Eye_{side}_{suffix}" for suffix in ("Sclera", "Iris_Base", "Pupil", "Highlight_Main", "Eyelash_Lower", "Eyelash_Upper")]))
        if f"Eye_{side}_Closed" in head:
            tree.append(group(f"Eye_{side}_Closed_Alternative", [f"Eye_{side}_Closed"], False))
    blush = group("Expr_Shy_Face", ["Shy_Blush"], False)
    if blush.children:
        tree.append(blush)
    tree += [
        group("Head_Hair_Side_Group", ["Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Tuft_R"]),
        group("Head_Hair_Front_Group", ["Hair_Front_R", "Hair_Front_L", "Hair_Front_Center"]),
        group("Brows_Normal", ["Brow_R", "Brow_L"]),
    ]
    unused = (set(body) | set(head)) - set(manifest)
    if unused:
        raise ValueError(f"Unassigned parts, choose their depth explicitly: {sorted(unused)}")
    tree.append(PSDGroup("Head_Anchor_Reference_Group", "Head_Anchor_Reference_Group", [layer("Head_Anchor_Reference", anchor=True)], visible=False))

    def states(nodes, parent=True):
        for node in nodes:
            active = parent and node.visible
            if isinstance(node, PSDGroup):
                states(node.children, active)
            else:
                manifest[node.ascii_id]["visible"] = active
    states(tree)
    return tree, manifest, transform, cards, blush


def contact_sheet(cards, path):
    cols, cw, ch = 7, 230, 245
    sheet = Image.new("RGB", (cols * cw + 32, ((len(cards) + cols - 1) // cols) * ch + 85), (235, 238, 243))
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), f"V4 原画拆层 · {len(cards)} 个部件", font=font(25), fill=(45, 52, 69))
    for i, (name, source) in enumerate(cards.items()):
        x, y = 16 + (i % cols) * cw, 65 + (i // cols) * ch
        d.rounded_rectangle((x, y, x + cw - 12, y + ch - 10), 10, fill=(58, 65, 81))
        im = source.copy()
        im.thumbnail((cw - 30, ch - 53), Image.Resampling.LANCZOS)
        sheet.paste(im, (x + (cw - 12 - im.width) // 2, y + 8 + (ch - 53 - im.height) // 2), im)
        d.text((x + 7, y + ch - 35), name, font=font(13), fill=(246, 248, 252))
    sheet.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    started = time.monotonic()
    out = args.output.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    previews = ROOT / "output/previews"
    previews.mkdir(parents=True, exist_ok=True)
    source = np.array(Image.open(SOURCE).convert("RGBA"))
    base = np.array(Image.open(ROOT / "assets/reference/saki_v3_base.png").convert("RGBA"))
    print("Separating the original-resolution V4 head; retaining its native facial art...", flush=True)
    head = separate_head_v4(source)
    body = {k: v for k, v in separate_v3_body_parts(base).items() if not k.startswith("Hair_")}
    neck = body.pop("Neck_Skin")
    neck[:321] = 0
    body["Neck_Collarbone_Continuation"] = neck
    tree, manifest, transform, cards, blush = assemble(body, head, source, base, out.parent / "Saki_Miyanaga_V4_Parts")
    print(f"Writing V4: {len(manifest)} layers including hidden reference anchor...", flush=True)
    stats = save_psd(str(out), W, H, tree)
    stats.update(verify_psd_strict(str(out)))
    stats["head_source"] = str(SOURCE)
    stats["status"] = "Layered PSD artwork; Cubism rigging/export required"
    normal = composite_nodes_rgba(W, H, tree)
    Image.fromarray(normal).save(out.with_suffix(".png"))
    Image.fromarray(normal).resize((1152, 2064), Image.Resampling.LANCZOS).save(previews / "v4_preview_normal_fullbody.png")
    background(normal, (35, 40, 55, 255)).resize((1152, 2064), Image.Resampling.LANCZOS).save(previews / "v4_preview_dark_background.png")
    light = background(normal, (252, 251, 249, 255))
    light.crop((225 * 4, 35 * 4, 515 * 4, 440 * 4)).resize((870, 1215), Image.Resampling.LANCZOS).save(previews / "v4_preview_face_detail.png")
    contact_sheet(cards, previews / "v4_preview_exploded_parts_sheet.png")

    # Exercise the hidden backings: hiding movable eyes/mouth must reveal clean
    # skin rather than an old eye or smile baked into Face_Base.
    top_groups = {node.name: node for node in tree}
    if "Eye_R_Closed_Alternative" in top_groups:
        box = (280 * 4, 140 * 4, 490 * 4, 312 * 4)
        sheet = Image.new("RGB", (1310, 410), (237, 239, 244))
        d = ImageDraw.Draw(sheet)
        def expression_card(arr, column, label):
            crop = background(arr, (252, 251, 249, 255)).crop(box).resize((420, 344), Image.Resampling.LANCZOS)
            sheet.paste(crop, (10 + column * 435, 55))
            d.text((20 + column * 435, 12), label, font=font(23), fill=(48, 56, 75))
        expression_card(normal, 0, "常态")
        for side in ("R", "L"):
            top_groups[f"Eye_{side}_Group"].visible = False
            top_groups[f"Eye_{side}_Closed_Alternative"].visible = True
        closed = composite_nodes_rgba(W, H, tree)
        expression_card(closed, 1, "闭眼备选")
        del closed
        for side in ("R", "L"):
            top_groups[f"Eye_{side}_Group"].visible = True
            top_groups[f"Eye_{side}_Closed_Alternative"].visible = False
        top_groups["Mouth_Normal"].visible = False
        top_groups["Mouth_Open_Alternative"].visible = True
        blush.visible = True
        opened = composite_nodes_rgba(W, H, tree)
        expression_card(opened, 2, "张嘴 / 脸红备选")
        del opened
        sheet.save(previews / "v4_preview_expressions.png")

    # Compare the rebuilt facial area with the saved newly generated artwork,
    # independently of the original turnaround's illustrative differences.
    size, offset, _ = head_transform(source)
    anchor = Image.fromarray(source).resize(size, Image.Resampling.LANCZOS)
    roi = (300 * 4, 165 * 4, 468 * 4, 294 * 4)
    expected = np.array(anchor.crop(tuple(v - offset[i % 2] for i, v in enumerate(roi))))
    actual = normal[roi[1]:roi[3], roi[0]:roi[2]]
    opaque = expected[..., 3] >= 250
    error = np.abs(expected[..., :3].astype(float) - actual[..., :3].astype(float))
    stats["source_face_fidelity"] = {"roi": list(roi), "mean_rgb_error": round(float(error[opaque].mean()), 5), "pixels_error_over_8": round(float((error.max(axis=2)[opaque] > 8).mean()), 6), "note": "Compared with generated V4 head, not a claim of pixel equality with the original reference"}
    stats["elapsed_seconds"] = round(time.monotonic() - started, 2)
    out.with_suffix(".parts.json").write_text(json.dumps({"canvas": [W, H], "head_transform": transform, "parts": manifest, "clipping": {f"Eye_{s}_Sclera": [f"Eye_{s}_Iris_Base", f"Eye_{s}_Highlight_Main"] for s in ("R", "L")}}, indent=2, ensure_ascii=False), encoding="utf-8")
    out.with_suffix(".validation.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
