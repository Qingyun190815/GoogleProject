"""
V2 Official 4-View Reference Faithful Builder:
Assembles `d:\GoogleProject\output\Saki_Miyanaga_Official4View_Live2D.psd` (3072x5504 RGB 8-bit),
performs full RLE scanline-by-scanline binary verification (0 bad scanlines),
and renders 3 HD QA visual sheets!
"""

from __future__ import annotations
import os
import struct
import time
import numpy as np
from PIL import Image, ImageDraw

from psd_writer import PSDGroup, PSDLayer, composite_nodes_rgba, save_psd
from part_separator import SCALE, load_and_upscale_clean_rgba
from part_separator_v2 import separate_all_v2_body_parts
from face_feature_renderer_v2 import render_v2_facial_and_shy_layers


V2_BASE_IMG = r"d:\GoogleProject\assets\reference\saki_v2_official_base.png"
OUT_DIR = r"d:\GoogleProject\output"
PREVIEW_DIR = r"d:\GoogleProject\output\previews"
V2_PSD_PATH = os.path.join(OUT_DIR, "Saki_Miyanaga_Official4View_Live2D.psd")


def _mask_out(target_rgba: np.ndarray, occluder_f: np.ndarray) -> np.ndarray:
    out = target_rgba.copy()
    keep = np.clip(1.0 - occluder_f, 0.0, 1.0)
    out[:, :, 3] = np.round(out[:, :, 3].astype(np.float32) * keep).astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return out


def verify_psd_strict(psd_path: str) -> dict:
    """Full structural + PackBits RLE scanline-width verification for every layer and merged image."""
    with open(psd_path, "rb") as f:
        data = f.read()

    def dec_rle_len(buf: bytes) -> int:
        out_len = 0
        i = 0
        n = len(buf)
        while i < n:
            b = buf[i]
            i += 1
            if b < 128:
                c = b + 1
                out_len += c
                i += c
            elif b > 128:
                out_len += 257 - b
                i += 1
        return out_len

    sig, ver, _, ch, H, W, depth, cm = struct.unpack(">4sH6sHIIHH", data[:26])
    assert (sig, ver, ch, depth, cm) == (b"8BPS", 1, 4, 8, 3), "Header mismatch!"
    pos = 26
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
    lm_len = struct.unpack(">I", data[pos : pos + 4])[0]
    lm_end = pos + 4 + lm_len
    pos += 8
    lcnt = abs(struct.unpack(">h", data[pos : pos + 2])[0])
    pos += 2

    recs = []
    group_stack = 0
    art_layers = 0
    for _ in range(lcnt):
        t, l, b, r, nch = struct.unpack(">iiiiH", data[pos : pos + 18])
        pos += 18
        chs = [struct.unpack(">hI", data[pos + k * 6 : pos + k * 6 + 6]) for k in range(nch)]
        pos += nch * 6
        extra_len = struct.unpack(">I", data[pos + 12 : pos + 16])[0]
        pos += 16
        extra_end = pos + extra_len
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
        plen = data[pos]
        pos += ((1 + plen + 3) // 4) * 4
        lsct_val = None
        while pos + 12 <= extra_end:
            _, akey, alen = struct.unpack(">4s4sI", data[pos : pos + 12])
            pos += 12
            apay = data[pos : pos + alen]
            pos += alen
            if akey == b"lsct":
                lsct_val = struct.unpack(">I", apay[:4])[0]
        pos = extra_end
        if lsct_val == 3:
            group_stack += 1
        elif lsct_val in (1, 2):
            group_stack -= 1
            assert group_stack >= 0
        else:
            art_layers += 1
        recs.append((b - t, r - l, chs))

    assert group_stack == 0, f"Unclosed group stack: {group_stack}"

    bad_layer = 0
    for h, w, chs in recs:
        for _, clen in chs:
            chunk = data[pos : pos + clen]
            pos += clen
            comp = struct.unpack(">H", chunk[:2])[0]
            if comp == 1:
                rcnts = struct.unpack(f">{h}H", chunk[2 : 2 + 2 * h])
                rp = 2 + 2 * h
                for rl in rcnts:
                    if dec_rle_len(chunk[rp : rp + rl]) != w:
                        bad_layer += 1
                    rp += rl

    pos = lm_end
    m_comp = struct.unpack(">H", data[pos : pos + 2])[0]
    pos += 2
    assert m_comp == 1
    m_rcnts = struct.unpack(f">{4 * H}H", data[pos : pos + 8 * H])
    pos += 8 * H
    bad_merged = 0
    for rl in m_rcnts:
        if dec_rle_len(data[pos : pos + rl]) != W:
            bad_merged += 1
        pos += rl

    assert bad_layer == 0 and bad_merged == 0 and pos == len(data), (
        f"Verify failed: bad_layer={bad_layer}, bad_merged={bad_merged}, eof={pos == len(data)}"
    )
    return {
        "file_size_mb": round(len(data) / (1024 * 1024), 2),
        "width": W,
        "height": H,
        "art_layers": art_layers,
        "bad_layer_scanlines": bad_layer,
        "bad_merged_scanlines": bad_merged,
        "eof_exact": True,
    }


def render_v2_exploded_sheet(bparts: dict[str, np.ndarray], fparts: dict[str, np.ndarray], out_path: str) -> None:
    sheet_w, sheet_h = 2240, 1580
    bg = Image.new("RGBA", (sheet_w, sheet_h), (242, 244, 249, 255))
    draw = ImageDraw.Draw(bg)
    for gy in range(0, sheet_h, 32):
        draw.line([(0, gy), (sheet_w, gy)], fill=(231, 234, 242, 255), width=1)
    for gx in range(0, sheet_w, 32):
        draw.line([(gx, 0), (gx, sheet_h)], fill=(231, 234, 242, 255), width=1)

    def card(rgba: np.ndarray, box: tuple[int, int, int, int], label: str, tint=None):
        x0, y0, x1, y1 = box
        cw, ch = x1 - x0, y1 - y0
        draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=tint or (255, 255, 255, 238), outline=(202, 210, 224, 255), width=2)
        ys, xs = np.nonzero(rgba[:, :, 3] > 2)
        if len(ys) > 0:
            crop = Image.fromarray(rgba[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1], mode="RGBA")
            avail_w, avail_h = max(10, cw - 20), max(10, ch - 44)
            sf = min(avail_w / crop.width, avail_h / crop.height, 2.2)
            nw, nh = max(1, int(round(crop.width * sf))), max(1, int(round(crop.height * sf)))
            bg.alpha_composite(crop.resize((nw, nh), Image.Resampling.LANCZOS), (x0 + (cw - nw) // 2, y0 + 12 + (avail_h - nh) // 2))
        txt_col = (232, 238, 252, 255) if tint else (58, 68, 94, 255)
        draw.text((x0 + 10, y1 - 22), label, fill=txt_col)

    draw.rounded_rectangle([24, 18, sheet_w - 24, 74], radius=12, fill=(56, 66, 98, 255))
    draw.text(
        (42, 36),
        "SAKI MIYANAGA V2 (OFFICIAL 4-VIEW SUMMER UNIFORM) - 3072x5504 LIVE2D PART SEPARATION & SHY PACK",
        fill=(255, 255, 255, 255),
    )

    # Col 1: Hair, Head, Face, Eyes, Mouth, Shy Pack
    card(bparts["Hair_Back"], (28, 92, 305, 345), "Hair_Back (Pointed + Filled)")
    card(bparts["Hair_Side_Outer_R"], (318, 92, 488, 345), "Side_Outer_R")
    card(bparts["Hair_Side_Outer_L"], (502, 92, 672, 345), "Side_Outer_L")

    card(bparts["Hair_Tuft_R"], (28, 360, 182, 535), "Saki_Tuft_R (Left)")
    card(bparts["Hair_Front_R"], (194, 360, 344, 535), "Bang_R")
    card(bparts["Hair_Front_Center"], (356, 360, 508, 535), "Bang_Center")
    card(bparts["Hair_Front_L"], (520, 360, 672, 535), "Bang_L")

    card(bparts["Face_Base"], (28, 550, 278, 818), "Face_Base (Anime Cel Skin)")
    card(bparts["Ear_R"], (292, 550, 412, 676), "Ear_R (Canon)")
    card(bparts["Ear_L"], (426, 550, 546, 676), "Ear_L (Canon)")
    card(bparts["Neck_Skin"], (560, 550, 672, 818), "Neck_Ext")
    card(fparts["Brow_R"], (292, 690, 412, 818), "Brow_R (Top)")
    card(fparts["Brow_L"], (426, 690, 546, 818), "Brow_L (Top)")

    card(fparts["Eye_L_Sclera"], (28, 834, 178, 1002), "Eye_Sclera", tint=(54, 60, 78, 240))
    card(fparts["Eye_L_Iris_Base"], (192, 834, 344, 1002), "Crimson_Iris")
    card(fparts["Eye_L_Pupil"], (358, 834, 508, 1002), "Eye_Pupil")
    card(fparts["Eye_L_Highlight_Main"], (522, 834, 672, 1002), "Highlight", tint=(54, 60, 78, 240))

    card(fparts["Eye_L_Eyelash_Upper"], (28, 1018, 232, 1180), "Eyelash_Upper")
    card(fparts["Eye_L_Eyelash_Wing"], (246, 1018, 386, 1180), "Lash_Wing")
    card(fparts["Eye_L_Eyelash_Lower"], (400, 1018, 530, 1180), "Lash_Lower")
    card(fparts["Face_Blush_Normal"], (544, 1018, 672, 1180), "Canon_3Dash")

    card(fparts["Mouth_Cavity_BG"], (28, 1196, 178, 1360), "Mouth_Cavity")
    card(fparts["Mouth_Tongue"], (192, 1196, 344, 1360), "Tongue")
    card(fparts["Mouth_Teeth_Upper"], (358, 1196, 508, 1360), "Upper_Teeth", tint=(54, 60, 78, 240))
    card(fparts["Mouth_Upper_Lip"], (522, 1196, 672, 1360), "Saki_Smile_Mask")

    card(fparts["Shy_Blush_Deep_Glow"], (28, 1376, 245, 1550), "Shy_Blush_Glow")
    card(fparts["Shy_Blush_Slash_Lines"], (260, 1376, 462, 1550), "Shy_Slash_Lines")
    card(fparts["Shy_Eye_TearGlow_L"], (476, 1376, 672, 1550), "Shy_Tear_Sparkle", tint=(54, 60, 78, 240))

    # Col 2: Summer Sailor Blouse, Short Sleeves, Red Knot & Wide Scarf, Double-Striped Skirt
    card(bparts["Sailor_Blouse_Torso"], (694, 92, 1042, 495), "Summer_Blouse_Torso (Cleaned)")
    card(bparts["Sailor_Collar"], (1058, 92, 1412, 325), "Navy_Sailor_Collar")
    card(bparts["Scarf_Loop"], (1058, 340, 1228, 495), "Red_Scarf_Loop")
    card(bparts["Scarf_Knot"], (1242, 340, 1412, 495), "Red_Fabric_Knot")

    card(bparts["Scarf_Tail_R"], (694, 512, 862, 790), "Scarf_Tail_R (Wide)")
    card(bparts["Scarf_Tail_L"], (876, 512, 1042, 790), "Scarf_Tail_L (Wide)")
    card(fparts["Shy_Mouth_Wavy"], (1058, 512, 1228, 642), "Shy_Wavy_Mouth")
    card(fparts["Shy_Steam_Puffs"], (1242, 512, 1412, 642), "Shy_Steam_FX", tint=(74, 62, 84, 240))
    card(fparts["Shy_Brows_Worried"], (1058, 656, 1412, 790), "Shy_Worried_Brows (Top)")

    card(bparts["Skirt_Main"], (694, 808, 1240, 1295), "Double-Striped Navy Pleated Skirt (Waist Ext)")
    card(bparts["Sleeve_Short_R"], (694, 1312, 960, 1550), "Sleeve_Short_R (Cap)")
    card(bparts["Sleeve_Short_L"], (974, 1312, 1240, 1550), "Sleeve_Short_L (Cap)")

    # Col 3: Bare Arms, Hands, Bare Thighs, Charcoal Socks, Brown Loafers
    card(bparts["Arm_Bare_R"], (1434, 92, 1658, 520), "Arm_Bare_R (Into Sleeve)")
    card(bparts["Arm_Bare_L"], (1674, 92, 1898, 520), "Arm_Bare_L (Into Sleeve)")
    card(bparts["Hand_R"], (1914, 92, 2212, 298), "Hand_R (Wrist Cap)")
    card(bparts["Hand_L"], (1914, 314, 2212, 520), "Hand_L (Wrist Cap)")

    card(bparts["Thigh_Bare_R"], (1260, 808, 1524, 1250), "Thigh_Bare_R (Bidirectional Ext)")
    card(bparts["Thigh_Bare_L"], (1540, 808, 1804, 1250), "Thigh_Bare_L (Bidirectional Ext)")
    card(bparts["Sock_R"], (1260, 1266, 1524, 1550), "Charcoal_Sock_R")
    card(bparts["Sock_L"], (1540, 1266, 1804, 1550), "Charcoal_Sock_L")

    card(bparts["Shoe_R"], (1822, 540, 2212, 1035), "Brown_Loafer_R")
    card(bparts["Shoe_L"], (1822, 1052, 2212, 1550), "Brown_Loafer_L")

    bg.convert("RGB").save(out_path, quality=95)


def main() -> None:
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)

    print("1. Loading & 4x upscaling V2 Official 4-View base illustration (3072x5504)...", flush=True)
    base_rgba = load_and_upscale_clean_rgba(V2_BASE_IMG, scale=SCALE)
    H, W, _ = base_rgba.shape

    print("2. Separating V2 summer uniform, short sleeves, bare arms, striped skirt, socks & choppy hair...", flush=True)
    bparts = separate_all_v2_body_parts(base_rgba)

    print("3. Rendering V2 4-view faithful multi-layer eyes, oral cavity & Soft Shy/Blush pack...", flush=True)
    fparts = render_v2_facial_and_shy_layers(W, H, bparts["Face_Base"])

    # Clip blush layers strictly to face + ears and outside eyeballs (hair naturally sits ABOVE group 05!)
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
    skin_allow = np.clip(
        (
            bparts["Face_Base"][:, :, 3].astype(np.float32)
            + bparts["Ear_L"][:, :, 3].astype(np.float32)
            + bparts["Ear_R"][:, :, 3].astype(np.float32)
        )
        / 255.0,
        0.0,
        1.0,
    )
    blush_occ = np.clip((1.0 - skin_allow) + both_eyes_a, 0.0, 1.0)
    fparts["Shy_Blush_Deep_Glow"] = _mask_out(fparts["Shy_Blush_Deep_Glow"], blush_occ)
    fparts["Shy_Blush_Slash_Lines"] = _mask_out(fparts["Shy_Blush_Slash_Lines"], blush_occ)

    lash_occ = np.clip(
        (fparts["Eye_L_Eyelash_Upper"][:, :, 3].astype(np.float32) + fparts["Eye_R_Eyelash_Upper"][:, :, 3].astype(np.float32)) / 255.0,
        0.0,
        1.0,
    )
    fparts["Shy_Eye_TearGlow_L"] = _mask_out(fparts["Shy_Eye_TearGlow_L"], lash_occ)
    fparts["Shy_Eye_TearGlow_R"] = _mask_out(fparts["Shy_Eye_TearGlow_R"], lash_occ)

    def make_eye_group(side: str, cn_name: str, num: str) -> PSDGroup:
        return PSDGroup(
            name=f"{num}_{cn_name} (Eye_{side})",
            ascii_id=f"Eye_{side}",
            children=[
                PSDLayer(f"眼白底 (Eye_{side}_Sclera)", f"Eye_{side}_Sclera", fparts[f"Eye_{side}_Sclera"]),
                PSDLayer(f"眼白阴影 (Eye_{side}_Sclera_Shadow)", f"Eye_{side}_Sclera_Shadow", fparts[f"Eye_{side}_Sclera_Shadow"], blend_mode="multiply"),
                PSDLayer(f"暗红酒棕虹膜底 (Eye_{side}_Iris_Base)", f"Eye_{side}_Iris_Base", fparts[f"Eye_{side}_Iris_Base"]),
                PSDLayer(f"虹膜上半深红盖 (Eye_{side}_Iris_UpperDark)", f"Eye_{side}_Iris_UpperDark", fparts[f"Eye_{side}_Iris_UpperDark"], blend_mode="multiply"),
                PSDLayer(f"虹膜下半石榴亮月牙 (Eye_{side}_Iris_LowerGlow)", f"Eye_{side}_Iris_LowerGlow", fparts[f"Eye_{side}_Iris_LowerGlow"], blend_mode="add"),
                PSDLayer(f"瞳孔核 (Eye_{side}_Pupil)", f"Eye_{side}_Pupil", fparts[f"Eye_{side}_Pupil"]),
                PSDLayer(f"副高光珠 (Eye_{side}_Highlight_Sub)", f"Eye_{side}_Highlight_Sub", fparts[f"Eye_{side}_Highlight_Sub"]),
                PSDLayer(f"主圆白高光 (Eye_{side}_Highlight_Main)", f"Eye_{side}_Highlight_Main", fparts[f"Eye_{side}_Highlight_Main"]),
                PSDLayer(f"下眼睑细线 (Eye_{side}_Eyelash_Lower)", f"Eye_{side}_Eyelash_Lower", fparts[f"Eye_{side}_Eyelash_Lower"]),
                PSDLayer(f"上眼皮同色遮罩 (Eye_{side}_Eyelid_Mask)", f"Eye_{side}_Eyelid_Mask", fparts[f"Eye_{side}_Eyelid_Mask"]),
                PSDLayer(f"上睫毛主弓 (Eye_{side}_Eyelash_Upper)", f"Eye_{side}_Eyelash_Upper", fparts[f"Eye_{side}_Eyelash_Upper"]),
                PSDLayer(f"外眼角微翘睫毛尖 (Eye_{side}_Eyelash_Wing)", f"Eye_{side}_Eyelash_Wing", fparts[f"Eye_{side}_Eyelash_Wing"]),
                PSDLayer(f"双眼皮褶线 (Eye_{side}_Double_Eyelid)", f"Eye_{side}_Double_Eyelid", fparts[f"Eye_{side}_Double_Eyelid"]),
            ],
        )

    brows_normal_group = PSDGroup(
        name="02_常态透刘海眉部组 (Brows_Normal_Group)",
        ascii_id="Brows_Normal_Group",
        children=[
            PSDLayer("右眉 (Brow_R)", "Brow_R", fparts["Brow_R"]),
            PSDLayer("左眉 (Brow_L)", "Brow_L", fparts["Brow_L"]),
        ],
    )
    shy_top_group = PSDGroup(
        name="01_害羞套件_八字眉与蒸汽 (Expr_Shy_Top)",
        ascii_id="Expr_Shy_Top",
        visible=False,
        children=[
            PSDLayer("害羞微蹙八字眉 (Shy_Brows_Worried)", "Shy_Brows_Worried", fparts["Shy_Brows_Worried"]),
            PSDLayer("害羞头侧粉白蒸汽泡泡 (Shy_Steam_Puffs)", "Shy_Steam_Puffs", fparts["Shy_Steam_Puffs"]),
        ],
    )
    shy_face_group = PSDGroup(
        name="05_害羞套件_跨鼻红晕与泪眼 (Expr_Shy_Face)",
        ascii_id="Expr_Shy_Face",
        visible=False,
        children=[
            PSDLayer("害羞跨鼻蜜桃深红晕 (Shy_Blush_Deep_Glow)", "Shy_Blush_Deep_Glow", fparts["Shy_Blush_Deep_Glow"]),
            PSDLayer("害羞手绘珊瑚粉斜线 (Shy_Blush_Slash_Lines)", "Shy_Blush_Slash_Lines", fparts["Shy_Blush_Slash_Lines"]),
            PSDLayer("害羞右眼水润泪光星芒 (Shy_Eye_TearGlow_R)", "Shy_Eye_TearGlow_R", fparts["Shy_Eye_TearGlow_R"], blend_mode="add"),
            PSDLayer("害羞左眼水润泪光星芒 (Shy_Eye_TearGlow_L)", "Shy_Eye_TearGlow_L", fparts["Shy_Eye_TearGlow_L"], blend_mode="add"),
            PSDLayer("害羞慌张小波浪抿嘴层 (Shy_Mouth_Wavy)", "Shy_Mouth_Wavy", fparts["Shy_Mouth_Wavy"]),
        ],
    )

    # Bottom-to-Top Painter's Order (18 organized groups, 77 independent art layers!)
    psd_tree = [
        PSDGroup(
            name="18_尖尾短碎后发组 (Hair_Back_Group)",
            ascii_id="Hair_Back_Group",
            children=[PSDLayer("尖尾短碎后发_内侧填实 (Hair_Back)", "Hair_Back", bparts["Hair_Back"])],
        ),
        PSDGroup(
            name="17_右腿中筒袜与皮鞋组 (Leg_R_Group)",
            ascii_id="Leg_R_Group",
            children=[
                PSDLayer("右裸大腿_双向延展 (Thigh_Bare_R)", "Thigh_Bare_R", bparts["Thigh_Bare_R"]),
                PSDLayer("右深灰黑中筒袜 (Sock_R)", "Sock_R", bparts["Sock_R"]),
                PSDLayer("右棕色乐福皮鞋 (Shoe_R)", "Shoe_R", bparts["Shoe_R"]),
            ],
        ),
        PSDGroup(
            name="16_左腿中筒袜与皮鞋组 (Leg_L_Group)",
            ascii_id="Leg_L_Group",
            children=[
                PSDLayer("左裸大腿_双向延展 (Thigh_Bare_L)", "Thigh_Bare_L", bparts["Thigh_Bare_L"]),
                PSDLayer("左深灰黑中筒袜 (Sock_L)", "Sock_L", bparts["Sock_L"]),
                PSDLayer("左棕色乐福皮鞋 (Shoe_L)", "Shoe_L", bparts["Shoe_L"]),
            ],
        ),
        PSDGroup(
            name="15_双白条海军蓝短裙组 (Skirt_Group)",
            ascii_id="Skirt_Group",
            children=[PSDLayer("双白条海军蓝百褶裙 (Skirt_Main)", "Skirt_Main", bparts["Skirt_Main"])],
        ),
        PSDGroup(
            name="14_右裸臂与手掌组 (Arm_R_Group)",
            ascii_id="Arm_R_Group",
            children=[
                PSDLayer("右手掌_手腕补圆 (Hand_R)", "Hand_R", bparts["Hand_R"]),
                PSDLayer("右纤细裸臂_深入袖口 (Arm_Bare_R)", "Arm_Bare_R", bparts["Arm_Bare_R"]),
            ],
        ),
        PSDGroup(
            name="13_左裸臂与手掌组 (Arm_L_Group)",
            ascii_id="Arm_L_Group",
            children=[
                PSDLayer("左手掌_手腕补圆 (Hand_L)", "Hand_L", bparts["Hand_L"]),
                PSDLayer("左纤细裸臂_深入袖口 (Arm_Bare_L)", "Arm_Bare_L", bparts["Arm_Bare_L"]),
            ],
        ),
        PSDGroup(
            name="12_夏季短袖水手服组 (Blouse_Torso_Group)",
            ascii_id="Blouse_Torso_Group",
            children=[
                PSDLayer("右短袖筒_肩关节补圆 (Sleeve_Short_R)", "Sleeve_Short_R", bparts["Sleeve_Short_R"]),
                PSDLayer("左短袖筒_肩关节补圆 (Sleeve_Short_L)", "Sleeve_Short_L", bparts["Sleeve_Short_L"]),
                PSDLayer("夏季白水手服主衣身 (Sailor_Blouse_Torso)", "Sailor_Blouse_Torso", bparts["Sailor_Blouse_Torso"]),
            ],
        ),
        PSDGroup(
            name="11_颈部与锁骨组 (Neck_Group)",
            ascii_id="Neck_Group",
            children=[
                PSDLayer("颈部与锁骨延展皮肤 (Neck_Skin)", "Neck_Skin", bparts["Neck_Skin"]),
                PSDLayer("赛璐璐下巴颈部投影 (Neck_Shadow)", "Neck_Shadow", bparts["Neck_Shadow"], blend_mode="multiply"),
            ],
        ),
        PSDGroup(
            name="10_水手领与红结大领巾组 (Collar_Scarf_Group)",
            ascii_id="Collar_Scarf_Group",
            children=[
                PSDLayer("海军蓝双白条水手领 (Sailor_Collar)", "Sailor_Collar", bparts["Sailor_Collar"]),
                PSDLayer("一年级暗红领巾绕颈圈 (Scarf_Loop)", "Scarf_Loop", bparts["Scarf_Loop"]),
                PSDLayer("暗红宽领巾左垂片 (Scarf_Tail_L)", "Scarf_Tail_L", bparts["Scarf_Tail_L"]),
                PSDLayer("暗红宽领巾右垂片 (Scarf_Tail_R)", "Scarf_Tail_R", bparts["Scarf_Tail_R"]),
                PSDLayer("红色领巾方结 (Scarf_Knot)", "Scarf_Knot", bparts["Scarf_Knot"]),
            ],
        ),
        PSDGroup(
            name="09_脸部与双耳组 (Face_Head_Group)",
            ascii_id="Face_Head_Group",
            children=[
                PSDLayer("右小耳_向内延展 (Ear_R)", "Ear_R", bparts["Ear_R"]),
                PSDLayer("左小耳_向内延展 (Ear_L)", "Ear_L", bparts["Ear_L"]),
                PSDLayer("无五官净面赛璐璐素脸 (Face_Base)", "Face_Base", bparts["Face_Base"]),
                PSDLayer("额头细碎刘海投影 (Face_Bangs_Shadow)", "Face_Bangs_Shadow", bparts["Face_Bangs_Shadow"], blend_mode="multiply"),
                PSDLayer("常态原作三竖点微腮红 (Face_Blush_Normal)", "Face_Blush_Normal", fparts["Face_Blush_Normal"]),
                PSDLayer("鼻梁微光 (Nose_Highlight)", "Nose_Highlight", fparts["Nose_Highlight"]),
                PSDLayer("原作小巧居中鼻点 (Nose_Point)", "Nose_Point", fparts["Nose_Point"]),
            ],
        ),
        PSDGroup(
            name="08_嘴部与完整口腔组 (Mouth_Group)",
            ascii_id="Mouth_Group",
            children=[
                PSDLayer("口腔深色内壁 (Mouth_Cavity_BG)", "Mouth_Cavity_BG", fparts["Mouth_Cavity_BG"]),
                PSDLayer("粉嫩舌头 (Mouth_Tongue)", "Mouth_Tongue", fparts["Mouth_Tongue"]),
                PSDLayer("下排牙齿 (Mouth_Teeth_Lower)", "Mouth_Teeth_Lower", fparts["Mouth_Teeth_Lower"]),
                PSDLayer("上排牙齿 (Mouth_Teeth_Upper)", "Mouth_Teeth_Upper", fparts["Mouth_Teeth_Upper"]),
                PSDLayer("下唇零色差肤色遮罩 (Mouth_Lower_Lip)", "Mouth_Lower_Lip", fparts["Mouth_Lower_Lip"]),
                PSDLayer("上唇微笑线与肤色遮罩 (Mouth_Upper_Lip)", "Mouth_Upper_Lip", fparts["Mouth_Upper_Lip"]),
                PSDLayer("下唇微光点 (Mouth_Lip_Gloss)", "Mouth_Lip_Gloss", fparts["Mouth_Lip_Gloss"]),
            ],
        ),
        make_eye_group("R", "右眼13层原作高精组", "07"),
        make_eye_group("L", "左眼13层原作高精组", "06"),
        shy_face_group,
        PSDGroup(
            name="04_外层尖碎侧发与大呆毛组 (Hair_Side_Group)",
            ascii_id="Hair_Side_Group",
            children=[
                PSDLayer("宫永咲左侧标志大侧翘呆毛 (Hair_Tuft_R)", "Hair_Tuft_R", bparts["Hair_Tuft_R"]),
                PSDLayer("右外层尖碎短侧发 (Hair_Side_Outer_R)", "Hair_Side_Outer_R", bparts["Hair_Side_Outer_R"]),
                PSDLayer("左外层尖碎短侧发 (Hair_Side_Outer_L)", "Hair_Side_Outer_L", bparts["Hair_Side_Outer_L"]),
            ],
        ),
        PSDGroup(
            name="03_前发分缕组 (Hair_Front_Group)",
            ascii_id="Hair_Front_Group",
            children=[
                PSDLayer("前发右偏细缕 (Hair_Front_R)", "Hair_Front_R", bparts["Hair_Front_R"]),
                PSDLayer("前发左偏细缕 (Hair_Front_L)", "Hair_Front_L", bparts["Hair_Front_L"]),
                PSDLayer("前发中央主刘海 (Hair_Front_Center)", "Hair_Front_Center", bparts["Hair_Front_Center"]),
                PSDLayer("原作横向天使高光亮带 (Hair_Highlight_Band)", "Hair_Highlight_Band", bparts["Hair_Highlight_Band"], blend_mode="add"),
            ],
        ),
        brows_normal_group,
        shy_top_group,
    ]

    print(f"4. Writing & strictly verifying V2 PSD -> {V2_PSD_PATH} ...", flush=True)
    stats = save_psd(V2_PSD_PATH, W, H, psd_tree, dpi=300)
    vstats = verify_psd_strict(V2_PSD_PATH)
    print("V2 PSD Saved & Strictly Verified:", stats, vstats, flush=True)

    print("5. Rendering V2 HD preview sheets...", flush=True)
    # Normal fullbody
    norm_rgba = composite_nodes_rgba(W, H, psd_tree, include_hidden=False)
    wb = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    wb.alpha_composite(Image.fromarray(norm_rgba, mode="RGBA"))
    wb.resize((1152, 2064), Image.Resampling.LANCZOS).convert("RGB").save(
        os.path.join(PREVIEW_DIR, "v2_preview_normal_fullbody.png"), quality=95
    )

    # Shy state: turn OFF normal brows (`02`), turn ON shy face (`05`) & shy top (`01`)!
    brows_normal_group.visible = False
    shy_face_group.visible = True
    shy_top_group.visible = True
    shy_rgba = composite_nodes_rgba(W, H, psd_tree, include_hidden=False)

    # Side-by-side HD bust comparison
    cx0, cy0, cx1, cy1 = 215 * SCALE, 42 * SCALE, 553 * SCALE, 500 * SCALE
    nb = Image.new("RGBA", (cx1 - cx0, cy1 - cy0), (252, 251, 254, 255))
    nb.alpha_composite(Image.fromarray(norm_rgba[cy0:cy1, cx0:cx1], mode="RGBA"))
    sb = Image.new("RGBA", (cx1 - cx0, cy1 - cy0), (255, 245, 248, 255))
    sb.alpha_composite(Image.fromarray(shy_rgba[cy0:cy1, cx0:cx1], mode="RGBA"))

    cw, ch = (cx1 - cx0) * 2 + 60, (cy1 - cy0) + 96
    sheet = Image.new("RGB", (cw, ch), (42, 46, 62))
    sd = ImageDraw.Draw(sheet)
    sheet.paste(nb.convert("RGB"), (20, 74))
    sheet.paste(sb.convert("RGB"), (40 + (cx1 - cx0), 74))
    sd.text((36, 26), "V2 DEFAULT (4-VIEW CANON): Gentle Saki Smile (3072x5504 HD)", fill=(235, 240, 255))
    sd.text((56 + (cx1 - cx0), 26), "V2 TOGGLE ON [Expr_Shy]: Soft Cute Shy / Blush Mode", fill=(255, 195, 210))
    sheet.resize((cw // 2, ch // 2), Image.Resampling.LANCZOS).save(
        os.path.join(PREVIEW_DIR, "v2_preview_shy_comparison.png"), quality=95
    )

    # Exploded Parts Sheet
    render_v2_exploded_sheet(bparts, fparts, os.path.join(PREVIEW_DIR, "v2_preview_exploded_parts_sheet.png"))
    print(f"V2 Complete in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
