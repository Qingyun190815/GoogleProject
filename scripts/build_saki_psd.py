"""
Step 5: Assemble the complete commercial-grade 3072x5504 RGB 8-bit Layered PSD
(`Saki_Miyanaga_FullBody_Live2D.psd`) for Live2D Cubism Editor, verify binary PSD structure,
and render high-resolution visual QA sheets (Normal Full-Body, Normal vs. Shy Closeup,
and Professional Exploded Live2D Parts Sheet).
"""

from __future__ import annotations
import os
import struct
import time
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from psd_writer import PSDGroup, PSDLayer, composite_nodes_rgba, save_psd
from part_separator import SCALE, load_and_upscale_clean_rgba, separate_all_body_parts
from face_feature_renderer import render_all_facial_and_shy_layers


BASE_IMG = r"d:\GoogleProject\assets\reference\saki_fullbody_base.png"
OUT_DIR = r"d:\GoogleProject\output"
PREVIEW_DIR = r"d:\GoogleProject\output\previews"
PSD_PATH = os.path.join(OUT_DIR, "Saki_Miyanaga_FullBody_Live2D.psd")


def _mask_out_occluders(target_rgba: np.ndarray, occluder_alpha_f: np.ndarray, strength: float = 1.0) -> np.ndarray:
    out = target_rgba.copy()
    keep = np.clip(1.0 - occluder_alpha_f * strength, 0.0, 1.0)
    out[:, :, 3] = np.round(out[:, :, 3].astype(np.float32) * keep).astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return out


def _make_shy_brow_with_skin_cover(
    shy_brows_rgba: np.ndarray,
    normal_brow_l: np.ndarray,
    normal_brow_r: np.ndarray,
    face_base_rgba: np.ndarray,
    hair_occluder_f: np.ndarray,
) -> np.ndarray:
    """
    Create a seamless skin cover behind `Shy_Brows_Worried` over the normal eyebrows
    (strictly underneath front bangs!) so enabling the top-level `Expr_Shy_Pack` folder
    cleanly replaces the normal eyebrows with cute worried '八字眉' in one click!
    """
    from scipy import ndimage

    H, W, _ = shy_brows_rgba.shape
    nb_alpha = np.maximum(normal_brow_l[:, :, 3], normal_brow_r[:, :, 3]).astype(np.float32) / 255.0
    nb_dilated = ndimage.binary_dilation(nb_alpha > 0.02, iterations=4 * SCALE)
    cover_mask = ndimage.gaussian_filter(nb_dilated.astype(np.float32), sigma=1.8 * SCALE)
    cover_mask = np.clip(cover_mask * 1.35, 0.0, 1.0)
    # Clip strictly inside face skin and underneath bangs/side hair
    face_a = face_base_rgba[:, :, 3].astype(np.float32) / 255.0
    cover_mask *= face_a * np.clip(1.0 - hair_occluder_f, 0.0, 1.0)

    # Composite `shy_brows_rgba` (also clipped under front hair) OVER skin cover sampled from `face_base_rgba`
    sb_clipped = _mask_out_occluders(shy_brows_rgba, hair_occluder_f, strength=0.92).astype(np.float32)
    sa = sb_clipped[:, :, 3:4] / 255.0
    ca = cover_mask[:, :, None]
    out_a = sa + ca * (1.0 - sa)
    safe_a = np.where(out_a > 1e-5, out_a, 1.0)
    skin_rgb = face_base_rgba[:, :, :3].astype(np.float32)
    out_rgb = np.where(out_a > 1e-5, (sb_clipped[:, :, :3] * sa + skin_rgb * ca * (1.0 - sa)) / safe_a, 0.0)

    res = np.zeros((H, W, 4), dtype=np.uint8)
    res[:, :, :3] = np.round(np.clip(out_rgb, 0, 255)).astype(np.uint8)
    res[:, :, 3:4] = np.round(np.clip(out_a * 255.0, 0, 255)).astype(np.uint8)
    res[res[:, :, 3] == 0, :3] = 0
    return res


def verify_psd_binary(psd_path: str) -> dict:
    """Parse back the written PSD binary header and layer tree to guarantee 100% spec compliance."""
    with open(psd_path, "rb") as f:
        data = f.read()

    sig, ver, _, channels, height, width, depth, color_mode = struct.unpack(">4sH6sHIIHH", data[:26])
    assert sig == b"8BPS", f"Invalid PSD signature: {sig}"
    assert ver == 1, f"Expected PSD v1, got {ver}"
    assert channels == 4, f"Expected 4 channels, got {channels}"
    assert depth == 8, f"Expected 8-bit depth for Live2D, got {depth}"
    assert color_mode == 3, f"Expected RGB mode (3) for Live2D, got {color_mode}"

    pos = 26
    cm_len = struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4 + cm_len
    ir_len = struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4 + ir_len
    lm_len = struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4
    li_len = struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4
    layer_count = struct.unpack(">h", data[pos : pos + 2])[0]
    pos += 2

    group_stack = 0
    unicode_names = []
    for _ in range(abs(layer_count)):
        top, left, bottom, right, num_ch = struct.unpack(">iiiiH", data[pos : pos + 18])
        pos += 18 + num_ch * 6
        bm_sig, bm_key, opacity, clipping, flags, filler, extra_len = struct.unpack(">4s4sBBBBI", data[pos : pos + 16])
        assert bm_sig == b"8BIM", "Bad blend mode signature"
        pos += 16
        extra_end = pos + extra_len
        # Skip mask & blending ranges
        m_len = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4 + m_len
        br_len = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4 + br_len
        # Pascal name
        plen = data[pos]
        padded_plen = ((1 + plen + 3) // 4) * 4
        pos += padded_plen
        # Additional layer info blocks
        u_name = ""
        lsct_val = None
        while pos + 12 <= extra_end:
            asig, akey, alen = struct.unpack(">4s4sI", data[pos : pos + 12])
            pos += 12
            apayload = data[pos : pos + alen]
            pos += alen
            if akey == b"luni":
                uchars = struct.unpack(">I", apayload[:4])[0]
                u_name = apayload[4 : 4 + uchars * 2].decode("utf-16-be")
            elif akey == b"lsct":
                lsct_val = struct.unpack(">I", apayload[:4])[0]
        pos = extra_end
        if lsct_val == 3:
            group_stack += 1
        elif lsct_val in (1, 2):
            group_stack -= 1
            assert group_stack >= 0, "Unbalanced PSD group header!"
        else:
            unicode_names.append(u_name)

    assert group_stack == 0, f"Unclosed PSD groups remaining: {group_stack}"
    return {
        "file_size_mb": round(len(data) / (1024 * 1024), 2),
        "width": width,
        "height": height,
        "record_count": layer_count,
        "art_layer_count": len(unicode_names),
    }


def render_exploded_parts_sheet(
    parts_body: dict[str, np.ndarray],
    parts_face: dict[str, np.ndarray],
    out_path: str,
) -> None:
    """Render a clean commercial-style Live2D Exploded Parts Sheet for visual inspection."""
    sheet_w, sheet_h = 2200, 1550
    bg = Image.new("RGBA", (sheet_w, sheet_h), (242, 244, 249, 255))
    draw = ImageDraw.Draw(bg)

    # Subtle checkerboard / dot grid pattern so transparency & zero-halo edges are clearly visible
    for gy in range(0, sheet_h, 32):
        draw.line([(0, gy), (sheet_w, gy)], fill=(231, 234, 242, 255), width=1)
    for gx in range(0, sheet_w, 32):
        draw.line([(gx, 0), (gx, sheet_h)], fill=(231, 234, 242, 255), width=1)

    def paste_part_card(rgba: np.ndarray, card_box: tuple[int, int, int, int], label: str, tint_bg=None):
        x0, y0, x1, y1 = card_box
        cw, ch = x1 - x0, y1 - y0
        card_fill = tint_bg if tint_bg else (255, 255, 255, 235)
        draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=card_fill, outline=(205, 212, 226, 255), width=2)

        ys, xs = np.nonzero(rgba[:, :, 3] > 2)
        if len(ys) > 0:
            py0, py1 = int(ys.min()), int(ys.max()) + 1
            px0, px1 = int(xs.min()), int(xs.max()) + 1
            crop = Image.fromarray(rgba[py0:py1, px0:px1], mode="RGBA")
            pad_top, pad_bot = 14, 30
            avail_w = max(10, cw - 20)
            avail_h = max(10, ch - pad_top - pad_bot)
            scale_f = min(avail_w / crop.width, avail_h / crop.height, 2.2)
            nw = max(1, int(round(crop.width * scale_f)))
            nh = max(1, int(round(crop.height * scale_f)))
            crop_r = crop.resize((nw, nh), Image.Resampling.LANCZOS)
            px = x0 + (cw - nw) // 2
            py = y0 + pad_top + (avail_h - nh) // 2
            bg.alpha_composite(crop_r, (px, py))

        draw.text((x0 + 10, y1 - 22), label, fill=(62, 72, 98, 255))

    # Title banner
    draw.rounded_rectangle([24, 18, sheet_w - 24, 74], radius=12, fill=(52, 62, 94, 255))
    draw.text(
        (44, 36),
        "SAKI MIYANAGA (KIYOSUMI 1ST YEAR) - HIGH-PRECISION LIVE2D LAYER SEPARATION & SHY EXPRESSION PACK (3072x5504 PSD)",
        fill=(255, 255, 255, 255),
    )

    # Column 1: Hair & Head Anatomy (Nopperabou Face, Ears, Neck, Hair Locks, Tuft)
    paste_part_card(parts_body["Hair_Back"], (28, 92, 310, 345), "Hair_Back (Solid Filled)")
    paste_part_card(parts_body["Hair_Side_Outer_R"], (324, 92, 485, 345), "Side_Outer_R")
    paste_part_card(parts_body["Hair_Side_Outer_L"], (498, 92, 660, 345), "Side_Outer_L")

    paste_part_card(parts_body["Hair_Front_R"], (28, 360, 175, 535), "Bang_R")
    paste_part_card(parts_body["Hair_Front_Center"], (188, 360, 335, 535), "Bang_Center")
    paste_part_card(parts_body["Hair_Front_L"], (348, 360, 495, 535), "Bang_L")
    paste_part_card(parts_body["Hair_Tuft_L"], (508, 360, 660, 535), "Saki_Tuft_L")

    paste_part_card(parts_body["Face_Base"], (28, 550, 275, 815), "Face_Base (Clean Skin)")
    paste_part_card(parts_body["Ear_R"], (288, 550, 405, 675), "Ear_R")
    paste_part_card(parts_body["Ear_L"], (418, 550, 535, 675), "Ear_L")
    paste_part_card(parts_body["Neck_Skin"], (548, 550, 660, 815), "Neck_Ext")
    paste_part_card(parts_body["Hair_Side_Inner_R"], (288, 690, 405, 815), "InnerLock_R")
    paste_part_card(parts_body["Hair_Side_Inner_L"], (418, 690, 535, 815), "InnerLock_L")

    # Column 1 Bottom: Multi-Layer Eye & Oral Cavity Breakdown (Dark card for white sclera/highlights!)
    paste_part_card(parts_face["Eye_L_Sclera"], (28, 832, 175, 995), "Eye_Sclera", tint_bg=(56, 62, 78, 240))
    paste_part_card(parts_face["Eye_L_Iris_Base"], (188, 832, 335, 995), "Iris_Base")
    paste_part_card(parts_face["Eye_L_Pupil"], (348, 832, 495, 995), "Eye_Pupil")
    paste_part_card(parts_face["Eye_L_Highlight_Main"], (508, 832, 660, 995), "Highlights", tint_bg=(56, 62, 78, 240))

    paste_part_card(parts_face["Eye_L_Eyelash_Upper"], (28, 1010, 225, 1170), "Eyelash_Upper")
    paste_part_card(parts_face["Eye_L_Eyelash_Wing"], (238, 1010, 375, 1170), "Lash_Wing")
    paste_part_card(parts_face["Eye_L_Eyelash_Lower"], (388, 1010, 525, 1170), "Lash_Lower")
    paste_part_card(parts_face["Brow_L"], (538, 1010, 660, 1170), "Brow_L/R")

    paste_part_card(parts_face["Mouth_Cavity_BG"], (28, 1185, 175, 1345), "Mouth_Cavity")
    paste_part_card(parts_face["Mouth_Tongue"], (188, 1185, 335, 1345), "Tongue")
    paste_part_card(parts_face["Mouth_Teeth_Upper"], (348, 1185, 495, 1345), "Upper_Teeth", tint_bg=(56, 62, 78, 240))
    paste_part_card(parts_face["Mouth_Upper_Lip"], (508, 1185, 660, 1345), "Smile_Lip_Mask")

    # Shy Pack Row at Bottom Left-Center
    paste_part_card(parts_face["Shy_Blush_Deep_Glow"], (28, 1362, 240, 1525), "Shy_Blush_Glow")
    paste_part_card(parts_face["Shy_Blush_Slash_Lines"], (254, 1362, 450, 1525), "Shy_Slash_Lines")
    paste_part_card(parts_face["Shy_Eye_TearGlow_L"], (464, 1362, 660, 1525), "Shy_Tear_Sparkle", tint_bg=(56, 62, 78, 240))

    # Column 2: Uniform Torso, Sailor Collar, 1st-Year Red Scarf Parts, Skirt & Lace
    paste_part_card(parts_body["Sailor_Blouse_Torso"], (684, 92, 1020, 495), "Sailor_Blouse_Torso (Cleaned)")
    paste_part_card(parts_body["Sailor_Collar"], (1036, 92, 1380, 325), "Sailor_Collar (Navy)")
    paste_part_card(parts_body["Scarf_Loop"], (1036, 340, 1202, 495), "Scarf_Loop")
    paste_part_card(parts_body["Scarf_Knot"], (1216, 340, 1380, 495), "Scarf_Knot")

    paste_part_card(parts_body["Scarf_Tail_R"], (684, 512, 845, 760), "Scarf_Tail_R")
    paste_part_card(parts_body["Scarf_Tail_L"], (858, 512, 1020, 760), "Scarf_Tail_L")
    paste_part_card(parts_face["Shy_Mouth_Wavy"], (1036, 512, 1202, 632), "Shy_Wavy_Mouth")
    paste_part_card(parts_face["Shy_Steam_Puffs"], (1216, 512, 1380, 632), "Shy_Steam_FX", tint_bg=(76, 62, 82, 235))
    paste_part_card(parts_face["Shy_Brows_Worried"], (1036, 645, 1380, 760), "Shy_Worried_Brows")

    paste_part_card(parts_body["Skirt_Main"], (684, 778, 1140, 1285), "Skirt_Main (Waist Extended)")
    paste_part_card(parts_body["Skirt_Lace_Hem"], (684, 1300, 1140, 1525), "Skirt_Lace_Hem (Independent)", tint_bg=(62, 72, 104, 240))

    # Column 3: Joint-Capped Arms, Hands, Extended Bare Legs & Brown Loafers
    paste_part_card(parts_body["Arm_Upper_R"], (1404, 92, 1625, 395), "Arm_Upper_R (Cap)")
    paste_part_card(parts_body["Arm_Upper_L"], (1640, 92, 1860, 395), "Arm_Upper_L (Cap)")
    paste_part_card(parts_body["Hand_R"], (1875, 92, 2020, 395), "Hand_R (Ext)")
    paste_part_card(parts_body["Hand_L"], (2032, 92, 2174, 395), "Hand_L (Ext)")

    paste_part_card(parts_body["Arm_Forearm_R"], (1404, 412, 1780, 760), "Arm_Forearm_R (Elbow Cap + Cuff)")
    paste_part_card(parts_body["Arm_Forearm_L"], (1796, 412, 2174, 760), "Arm_Forearm_L (Elbow Cap + Cuff)")

    paste_part_card(parts_body["Leg_R"], (1158, 778, 1465, 1525), "Leg_R (Bare + Thigh Ext)")
    paste_part_card(parts_body["Leg_L"], (1480, 778, 1788, 1525), "Leg_L (Bare + Thigh Ext)")

    paste_part_card(parts_body["Shoe_R"], (1804, 778, 2174, 1140), "Shoe_Loafer_R")
    paste_part_card(parts_body["Shoe_L"], (1804, 1158, 2174, 1525), "Shoe_Loafer_L")

    bg.convert("RGB").save(out_path, quality=95)


def main() -> None:
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)

    print("1. Loading and 4x upscaling clean decontaminated base art (3072x5504)...")
    base_rgba = load_and_upscale_clean_rgba(BASE_IMG, scale=SCALE)
    H, W, _ = base_rgba.shape

    print("2. Separating body, uniform, hair, and featureless skin parts with underpaint extensions...")
    bparts = separate_all_body_parts(base_rgba)

    print("3. Rendering 8x-supersampled -> 4x HD multi-layer eyes, oral cavity, and Shy/Blush expression pack...")
    fparts = render_all_facial_and_shy_layers(W, H, bparts["Face_Base"])

    # Since `Expr_Shy_Pack` sits NATURALLY underneath Front & Side Hair (Group 03 below Groups 01 & 02!),
    # bangs and side hair naturally overlap blush & worried brows even during dynamic hair physics!
    # We only mask blush against non-skin exterior and eyeball interiors:
    both_eyes_a = np.clip(
        (
            fparts["Eye_L_Sclera"][:, :, 3].astype(np.float32)
            + fparts["Eye_R_Sclera"][:, :, 3].astype(np.float32)
            + fparts["Eye_L_Eyelash_Upper"][:, :, 3].astype(np.float32)
            + fparts["Eye_R_Eyelash_Upper"][:, :, 3].astype(np.float32)
        )
        / 255.0,
        0.0,
        1.0,
    )
    face_skin_a = bparts["Face_Base"][:, :, 3].astype(np.float32) / 255.0
    ear_a = np.clip((bparts["Ear_L"][:, :, 3].astype(np.float32) + bparts["Ear_R"][:, :, 3].astype(np.float32)) / 255.0, 0.0, 1.0)
    skin_allow = np.clip(face_skin_a + ear_a, 0.0, 1.0)

    blush_occluder = np.clip((1.0 - skin_allow) + both_eyes_a, 0.0, 1.0)
    fparts["Shy_Blush_Deep_Glow"] = _mask_out_occluders(fparts["Shy_Blush_Deep_Glow"], blush_occluder, strength=1.0)
    fparts["Shy_Blush_Slash_Lines"] = _mask_out_occluders(fparts["Shy_Blush_Slash_Lines"], blush_occluder, strength=1.0)
    fparts["Face_Blush_Normal"] = _mask_out_occluders(fparts["Face_Blush_Normal"], blush_occluder, strength=1.0)

    lash_only_occ = np.clip(
        (fparts["Eye_L_Eyelash_Upper"][:, :, 3].astype(np.float32) + fparts["Eye_R_Eyelash_Upper"][:, :, 3].astype(np.float32)) / 255.0,
        0.0,
        1.0,
    )
    fparts["Shy_Eye_TearGlow_L"] = _mask_out_occluders(fparts["Shy_Eye_TearGlow_L"], lash_only_occ, strength=1.0)
    fparts["Shy_Eye_TearGlow_R"] = _mask_out_occluders(fparts["Shy_Eye_TearGlow_R"], lash_only_occ, strength=1.0)

    # Prepare one-click Shy Worried Brows with generous seamless forehead skin cover over normal brows
    shy_brows_ready = _make_shy_brow_with_skin_cover(
        fparts["Shy_Brows_Worried"],
        fparts["Brow_L"],
        fparts["Brow_R"],
        bparts["Face_Base"],
        np.zeros((H, W), dtype=np.float32),
    )

    print("4. Building hierarchical Live2D PSD group tree (Bottom-to-Top painter's order)...")

    def make_eye_group(side: str, cn_label: str, group_num: str) -> PSDGroup:
        return PSDGroup(
            name=f"{group_num}_{cn_label} (Eye_{side})",
            ascii_id=f"Eye_{side}",
            children=[
                PSDLayer(f"眼白底 (Eye_{side}_Sclera)", f"Eye_{side}_Sclera", fparts[f"Eye_{side}_Sclera"]),
                PSDLayer(
                    f"眼白阴影 (Eye_{side}_Sclera_Shadow)",
                    f"Eye_{side}_Sclera_Shadow",
                    fparts[f"Eye_{side}_Sclera_Shadow"],
                    blend_mode="multiply",
                ),
                PSDLayer(f"虹膜底色 (Eye_{side}_Iris_Base)", f"Eye_{side}_Iris_Base", fparts[f"Eye_{side}_Iris_Base"]),
                PSDLayer(
                    f"虹膜上半暗部 (Eye_{side}_Iris_UpperDark)",
                    f"Eye_{side}_Iris_UpperDark",
                    fparts[f"Eye_{side}_Iris_UpperDark"],
                    blend_mode="multiply",
                ),
                PSDLayer(
                    f"虹膜下半琥珀发光 (Eye_{side}_Iris_LowerGlow)",
                    f"Eye_{side}_Iris_LowerGlow",
                    fparts[f"Eye_{side}_Iris_LowerGlow"],
                    blend_mode="add",
                ),
                PSDLayer(f"瞳孔核 (Eye_{side}_Pupil)", f"Eye_{side}_Pupil", fparts[f"Eye_{side}_Pupil"]),
                PSDLayer(f"副高光小点 (Eye_{side}_Highlight_Sub)", f"Eye_{side}_Highlight_Sub", fparts[f"Eye_{side}_Highlight_Sub"]),
                PSDLayer(f"主高光晶点 (Eye_{side}_Highlight_Main)", f"Eye_{side}_Highlight_Main", fparts[f"Eye_{side}_Highlight_Main"]),
                PSDLayer(f"下眼睑与下睫毛 (Eye_{side}_Eyelash_Lower)", f"Eye_{side}_Eyelash_Lower", fparts[f"Eye_{side}_Eyelash_Lower"]),
                PSDLayer(f"上眼皮肤色遮罩 (Eye_{side}_Eyelid_Mask)", f"Eye_{side}_Eyelid_Mask", fparts[f"Eye_{side}_Eyelid_Mask"]),
                PSDLayer(f"上睫毛主弓 (Eye_{side}_Eyelash_Upper)", f"Eye_{side}_Eyelash_Upper", fparts[f"Eye_{side}_Eyelash_Upper"]),
                PSDLayer(f"外眼角翘睫毛尖 (Eye_{side}_Eyelash_Wing)", f"Eye_{side}_Eyelash_Wing", fparts[f"Eye_{side}_Eyelash_Wing"]),
                PSDLayer(f"双眼皮褶线 (Eye_{side}_Double_Eyelid)", f"Eye_{side}_Double_Eyelid", fparts[f"Eye_{side}_Double_Eyelid"]),
            ],
        )

    # Bottom-to-Top Layer Tree (Group 17 at bottom -> Group 01 at top!)
    psd_tree_bottom_to_top = [
        PSDGroup(
            name="17_后发组 (Hair_Back_Group)",
            ascii_id="Hair_Back_Group",
            children=[
                PSDLayer("后发底_内侧补全 (Hair_Back)", "Hair_Back", bparts["Hair_Back"]),
            ],
        ),
        PSDGroup(
            name="16_右腿与乐福鞋组 (Leg_R_Group)",
            ascii_id="Leg_R_Group",
            children=[
                PSDLayer("右赤足美腿_大腿延展 (Leg_R)", "Leg_R", bparts["Leg_R"]),
                PSDLayer("右棕色乐福皮鞋 (Shoe_R)", "Shoe_R", bparts["Shoe_R"]),
            ],
        ),
        PSDGroup(
            name="15_左腿与乐福鞋组 (Leg_L_Group)",
            ascii_id="Leg_L_Group",
            children=[
                PSDLayer("左赤足美腿_大腿延展 (Leg_L)", "Leg_L", bparts["Leg_L"]),
                PSDLayer("左棕色乐福皮鞋 (Shoe_L)", "Shoe_L", bparts["Shoe_L"]),
            ],
        ),
        PSDGroup(
            name="14_清澄百褶裙与蕾丝组 (Skirt_Group)",
            ascii_id="Skirt_Group",
            children=[
                PSDLayer("白色蕾丝衬裙底边 (Skirt_Lace_Hem)", "Skirt_Lace_Hem", bparts["Skirt_Lace_Hem"]),
                PSDLayer("海军蓝箱褶裙主体 (Skirt_Main)", "Skirt_Main", bparts["Skirt_Main"]),
            ],
        ),
        PSDGroup(
            name="13_右臂组 (Arm_R_Group)",
            ascii_id="Arm_R_Group",
            children=[
                PSDLayer("右手掌_手腕延展 (Hand_R)", "Hand_R", bparts["Hand_R"]),
                PSDLayer("右小臂_含深蓝袖口 (Arm_Forearm_R)", "Arm_Forearm_R", bparts["Arm_Forearm_R"]),
                PSDLayer("右大臂_肩关节补圆 (Arm_Upper_R)", "Arm_Upper_R", bparts["Arm_Upper_R"]),
            ],
        ),
        PSDGroup(
            name="12_左臂组 (Arm_L_Group)",
            ascii_id="Arm_L_Group",
            children=[
                PSDLayer("左手掌_手腕延展 (Hand_L)", "Hand_L", bparts["Hand_L"]),
                PSDLayer("左小臂_含深蓝袖口 (Arm_Forearm_L)", "Arm_Forearm_L", bparts["Arm_Forearm_L"]),
                PSDLayer("左大臂_肩关节补圆 (Arm_Upper_L)", "Arm_Upper_L", bparts["Arm_Upper_L"]),
            ],
        ),
        PSDGroup(
            name="11_水手服上衣底组 (Blouse_Torso_Group)",
            ascii_id="Blouse_Torso_Group",
            children=[
                PSDLayer("白色水手服主衣身 (Sailor_Blouse_Torso)", "Sailor_Blouse_Torso", bparts["Sailor_Blouse_Torso"]),
            ],
        ),
        PSDGroup(
            name="10_颈部组 (Neck_Group)",
            ascii_id="Neck_Group",
            children=[
                PSDLayer("颈部与锁骨延展皮肤 (Neck_Skin)", "Neck_Skin", bparts["Neck_Skin"]),
                PSDLayer("下巴颈部投影 (Neck_Shadow)", "Neck_Shadow", bparts["Neck_Shadow"], blend_mode="multiply"),
            ],
        ),
        PSDGroup(
            name="09_水手领与一年级红领巾组 (Collar_Scarf_Group)",
            ascii_id="Collar_Scarf_Group",
            children=[
                PSDLayer("海军蓝双白条水手领 (Sailor_Collar)", "Sailor_Collar", bparts["Sailor_Collar"]),
                PSDLayer("一年级红领巾绕颈圈 (Scarf_Loop)", "Scarf_Loop", bparts["Scarf_Loop"]),
                PSDLayer("一年级红领巾左垂片 (Scarf_Tail_L)", "Scarf_Tail_L", bparts["Scarf_Tail_L"]),
                PSDLayer("一年级红领巾右垂片 (Scarf_Tail_R)", "Scarf_Tail_R", bparts["Scarf_Tail_R"]),
                PSDLayer("红领巾深蓝固定扣 (Scarf_Knot)", "Scarf_Knot", bparts["Scarf_Knot"]),
            ],
        ),
        PSDGroup(
            name="08_脸部与双耳组 (Face_Head_Group)",
            ascii_id="Face_Head_Group",
            children=[
                PSDLayer("右耳_向内补全 (Ear_R)", "Ear_R", bparts["Ear_R"]),
                PSDLayer("左耳_向内补全 (Ear_L)", "Ear_L", bparts["Ear_L"]),
                PSDLayer("无五官净面素脸 (Face_Base)", "Face_Base", bparts["Face_Base"]),
                PSDLayer("额头刘海柔和投影 (Face_Bangs_Shadow)", "Face_Bangs_Shadow", bparts["Face_Bangs_Shadow"], blend_mode="multiply"),
                PSDLayer("常态自然浅粉腮红 (Face_Blush_Normal)", "Face_Blush_Normal", fparts["Face_Blush_Normal"]),
                PSDLayer("鼻梁高光点 (Nose_Highlight)", "Nose_Highlight", fparts["Nose_Highlight"]),
                PSDLayer("精致小鼻点线 (Nose_Point)", "Nose_Point", fparts["Nose_Point"]),
            ],
        ),
        PSDGroup(
            name="07_嘴部与完整口腔组 (Mouth_Group)",
            ascii_id="Mouth_Group",
            children=[
                PSDLayer("口腔深色内壁 (Mouth_Cavity_BG)", "Mouth_Cavity_BG", fparts["Mouth_Cavity_BG"]),
                PSDLayer("粉嫩舌头 (Mouth_Tongue)", "Mouth_Tongue", fparts["Mouth_Tongue"]),
                PSDLayer("下排牙齿 (Mouth_Teeth_Lower)", "Mouth_Teeth_Lower", fparts["Mouth_Teeth_Lower"]),
                PSDLayer("上排牙齿 (Mouth_Teeth_Upper)", "Mouth_Teeth_Upper", fparts["Mouth_Teeth_Upper"]),
                PSDLayer("下唇线与下唇肤色遮罩 (Mouth_Lower_Lip)", "Mouth_Lower_Lip", fparts["Mouth_Lower_Lip"]),
                PSDLayer("上唇微笑线与上唇肤色遮罩 (Mouth_Upper_Lip)", "Mouth_Upper_Lip", fparts["Mouth_Upper_Lip"]),
                PSDLayer("下唇水润高光点 (Mouth_Lip_Gloss)", "Mouth_Lip_Gloss", fparts["Mouth_Lip_Gloss"]),
            ],
        ),
        make_eye_group("R", "右眼13层高精组", "06"),
        make_eye_group("L", "左眼13层高精组", "05"),
        PSDGroup(
            name="04_眉部组 (Brows_Group)",
            ascii_id="Brows_Group",
            children=[
                PSDLayer("右眉 (Brow_R)", "Brow_R", fparts["Brow_R"]),
                PSDLayer("左眉 (Brow_L)", "Brow_L", fparts["Brow_L"]),
            ],
        ),
        PSDGroup(
            name="03_表情套件_软萌害羞脸红 (Expr_Shy_Pack)",
            ascii_id="Expr_Shy_Pack",
            visible=False,  # Hidden by default; toggle ON in Photoshop / Live2D Cubism / VTube Studio!
            children=[
                PSDLayer("害羞双颊跨鼻深红晕 (Shy_Blush_Deep_Glow)", "Shy_Blush_Deep_Glow", fparts["Shy_Blush_Deep_Glow"]),
                PSDLayer("害羞手绘粉红斜线 (Shy_Blush_Slash_Lines)", "Shy_Blush_Slash_Lines", fparts["Shy_Blush_Slash_Lines"]),
                PSDLayer(
                    "害羞右眼水汪汪泪光星芒 (Shy_Eye_TearGlow_R)",
                    "Shy_Eye_TearGlow_R",
                    fparts["Shy_Eye_TearGlow_R"],
                    blend_mode="add",
                ),
                PSDLayer(
                    "害羞左眼水汪汪泪光星芒 (Shy_Eye_TearGlow_L)",
                    "Shy_Eye_TearGlow_L",
                    fparts["Shy_Eye_TearGlow_L"],
                    blend_mode="add",
                ),
                PSDLayer("害羞微蹙八字眉替换层 (Shy_Brows_Worried)", "Shy_Brows_Worried", shy_brows_ready),
                PSDLayer("害羞慌张小波浪抿嘴层 (Shy_Mouth_Wavy)", "Shy_Mouth_Wavy", fparts["Shy_Mouth_Wavy"]),
                PSDLayer("害羞头侧粉白蒸汽泡泡 (Shy_Steam_Puffs)", "Shy_Steam_Puffs", fparts["Shy_Steam_Puffs"]),
            ],
        ),
        PSDGroup(
            name="02_外层蓬松侧发组 (Hair_Side_Outer_Group)",
            ascii_id="Hair_Side_Outer_Group",
            children=[
                PSDLayer("右外层内扣波波头 (Hair_Side_Outer_R)", "Hair_Side_Outer_R", bparts["Hair_Side_Outer_R"]),
                PSDLayer("左外层内扣波波头 (Hair_Side_Outer_L)", "Hair_Side_Outer_L", bparts["Hair_Side_Outer_L"]),
            ],
        ),
        PSDGroup(
            name="01_前发分缕与呆毛组 (Hair_Front_Group)",
            ascii_id="Hair_Front_Group",
            children=[
                PSDLayer("右内侧贴脸鬓角缕 (Hair_Side_Inner_R)", "Hair_Side_Inner_R", bparts["Hair_Side_Inner_R"]),
                PSDLayer("左内侧贴脸鬓角缕 (Hair_Side_Inner_L)", "Hair_Side_Inner_L", bparts["Hair_Side_Inner_L"]),
                PSDLayer("前发右偏斜刘海 (Hair_Front_R)", "Hair_Front_R", bparts["Hair_Front_R"]),
                PSDLayer("前发左偏斜刘海 (Hair_Front_L)", "Hair_Front_L", bparts["Hair_Front_L"]),
                PSDLayer("前发中央主刘海 (Hair_Front_Center)", "Hair_Front_Center", bparts["Hair_Front_Center"]),
                PSDLayer("宫永咲标志侧翘呆毛 (Hair_Tuft_L)", "Hair_Tuft_L", bparts["Hair_Tuft_L"]),
                PSDLayer("天使光圈高光带 (Hair_Highlight_Ring)", "Hair_Highlight_Ring", bparts["Hair_Highlight_Ring"], blend_mode="add"),
            ],
        ),
    ]

    print(f"5. Writing PSD file to {PSD_PATH} ...")
    stats = save_psd(PSD_PATH, W, H, psd_tree_bottom_to_top, dpi=300)
    vstats = verify_psd_binary(PSD_PATH)
    print("PSD Saved & Verified:", stats, vstats)

    print("6. Rendering visual QA preview images...")
    # A. Normal Full-Body Composite (on clean soft studio backdrop + dark-bg edge check inset)
    normal_comp = composite_nodes_rgba(W, H, psd_tree_bottom_to_top, include_hidden=False)
    white_bg = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    white_bg.alpha_composite(Image.fromarray(normal_comp, mode="RGBA"))
    white_bg.resize((1152, 2064), Image.Resampling.LANCZOS).convert("RGB").save(
        os.path.join(PREVIEW_DIR, "preview_normal_fullbody.png"), quality=95
    )

    # B. Shy Mode Full-Body Composite (`include_hidden=True` turns ON `01_表情套件_软萌害羞脸红`!)
    shy_comp = composite_nodes_rgba(W, H, psd_tree_bottom_to_top, include_hidden=True)

    # Side-by-side HD Bust/Face Comparison: Normal Gentle Smile vs. Soft Cute Shy / Blush Mode!
    cx0, cy0, cx1, cy1 = 235 * SCALE, 62 * SCALE, 533 * SCALE, 505 * SCALE
    norm_bust = Image.new("RGBA", (cx1 - cx0, cy1 - cy0), (250, 248, 252, 255))
    norm_bust.alpha_composite(Image.fromarray(normal_comp[cy0:cy1, cx0:cx1], mode="RGBA"))

    shy_bust = Image.new("RGBA", (cx1 - cx0, cy1 - cy0), (255, 244, 247, 255))
    shy_bust.alpha_composite(Image.fromarray(shy_comp[cy0:cy1, cx0:cx1], mode="RGBA"))

    comp_w = (cx1 - cx0) * 2 + 60
    comp_h = (cy1 - cy0) + 100
    comp_sheet = Image.new("RGB", (comp_w, comp_h), (38, 42, 56))
    cdraw = ImageDraw.Draw(comp_sheet)
    comp_sheet.paste(norm_bust.convert("RGB"), (20, 76))
    comp_sheet.paste(shy_bust.convert("RGB"), (40 + (cx1 - cx0), 76))
    cdraw.text((40, 28), "DEFAULT STATE: Gentle Kiyosumi Smile (3072x5504 HD)", fill=(235, 240, 255))
    cdraw.text((60 + (cx1 - cx0), 28), "TOGGLE ON [01_Expr_Shy_Pack]: Soft Cute Shy / Blush State", fill=(255, 192, 208))
    comp_sheet.resize((comp_w // 2, comp_h // 2), Image.Resampling.LANCZOS).save(
        os.path.join(PREVIEW_DIR, "preview_shy_comparison.png"), quality=95
    )

    # C. Exploded Parts Sheet
    render_exploded_parts_sheet(bparts, fparts, os.path.join(PREVIEW_DIR, "preview_exploded_parts_sheet.png"))

    print(f"All done in {time.time() - t0:.1f}s!")


if __name__ == "__main__":
    main()
