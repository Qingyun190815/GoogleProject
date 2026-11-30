"""
V2 Official 4-View Reference Faithful Part Separator for Saki Miyanaga (3072x5504 RGB 8-bit):
- Short-sleeve white summer sailor blouse + independent short sleeves (`Sleeve_Short_L/R`)
- Slender bare arms extending seamlessly inside short sleeves (`Arm_Bare_L/R`) + wrist-capped hands (`Hand_L/R`)
- Navy double-striped sailor collar + deep crimson-red knot & wide dual red scarf tails
- Above-knee double-striped navy pleated skirt (`Skirt_Main`)
- Bare thighs extending into skirt & socks (`Thigh_Bare_L/R`) + charcoal calf-high socks (`Sock_L/R`) + brown loafers (`Shoe_L/R`)
- Choppy dusty-brown short hair + signature VIEWER-LEFT pointed side tuft (`Hair_Tuft_R`),
  delicate wispy bangs, visible small ears, and solid-filled pointed-tip back hair (`Hair_Back`).
"""

from __future__ import annotations
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

from part_separator import (
    SCALE,
    apply_mask_rgba,
    extend_solid_underpaint,
    load_and_upscale_clean_rgba,
    make_ellipse_mask,
    make_poly_mask,
)


def separate_all_v2_body_parts(base_rgba: np.ndarray) -> dict[str, np.ndarray]:
    H, W, _ = base_rgba.shape
    s = SCALE
    rgb = base_rgba[:, :, :3].astype(np.float32)
    alpha_f = base_rgba[:, :, 3].astype(np.float32) / 255.0
    R, G, B = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    y1x = (np.arange(H, dtype=np.float32) / s)[:, None]
    x1x = (np.arange(W, dtype=np.float32) / s)[None, :]
    right_half = (x1x < 384.0).astype(np.float32)  # Viewer left = Character Right (_R)
    left_half = (x1x >= 384.0).astype(np.float32)  # Viewer right = Character Left (_L)

    parts: dict[str, np.ndarray] = {}

    # =========================================================================
    # 1. BROWN LOAFERS, CHARCOAL CALF-HIGH SOCKS & BARE THIGHS
    # =========================================================================
    # 1A. Brown Loafers: y1x >= 1255, warm brown leather (R - B > 14, or dark shoe outline below y=1262)
    in_shoe_y = (y1x >= 1254) & (y1x <= 1360) & (alpha_f > 0.05)
    is_brown_leather = in_shoe_y & (
        ((R - B) > 12)
        | ((y1x >= 1272) & (R > 66))
        | (y1x >= 1286)
    )
    shoe_filled = ndimage.binary_fill_holes(is_brown_leather)
    shoe_mask_f = ndimage.gaussian_filter(shoe_filled.astype(np.float32), sigma=1.1)
    parts["Shoe_R"] = apply_mask_rgba(base_rgba, shoe_mask_f * right_half)
    parts["Shoe_L"] = apply_mask_rgba(base_rgba, shoe_mask_f * left_half)

    # 1B. Charcoal Calf-High Socks: y1x in [1018..1285], dark neutral charcoal (R < 105, G < 105, B < 115, |R-B| < 18)
    in_sock_y = (y1x >= 1018) & (y1x <= 1288) & (alpha_f > 0.05)
    is_sock = in_sock_y & (~shoe_filled) & (R < 118) & (G < 118) & (B < 126) & (np.abs(R - B) < 20)
    sock_filled = ndimage.binary_fill_holes(is_sock)
    sock_mask_f = ndimage.gaussian_filter(sock_filled.astype(np.float32), sigma=1.1)

    sock_r = apply_mask_rgba(base_rgba, sock_mask_f * right_half)
    sock_r_ext = make_ellipse_mask(W, H, (301, 1250, 353, 1296), feather_1x=1.0)
    parts["Sock_R"] = extend_solid_underpaint(sock_r, sock_r_ext, fill_rgb=(59, 58, 63))

    sock_l = apply_mask_rgba(base_rgba, sock_mask_f * left_half)
    sock_l_ext = make_ellipse_mask(W, H, (415, 1250, 467, 1296), feather_1x=1.0)
    parts["Sock_L"] = extend_solid_underpaint(sock_l, sock_l_ext, fill_rgb=(59, 58, 63))

    # 1C. Bare Thighs & Knees: y1x in [778..1038], skin pixels above socks & below skirt!
    # Exclude skirt navy (B > R + 12) and skirt white stripes (y < 792 & R-B < 16)
    in_thigh_y = (y1x >= 775) & (y1x <= 1040) & (alpha_f > 0.05)
    is_skirt_color = (y1x < 795) & (((B - R) > 10) | ((R - B) < 16))
    thigh_raw = in_thigh_y & (~sock_filled) & (~is_skirt_color)
    thigh_mask_f = ndimage.gaussian_filter(thigh_raw.astype(np.float32), sigma=1.1)

    # Extend thigh tops 42px UP into skirt [y=735..795] and calves 28px DOWN into charcoal socks [y=1022..1056]!
    thigh_r = apply_mask_rgba(base_rgba, thigh_mask_f * right_half)
    thigh_r = extend_solid_underpaint(
        thigh_r,
        make_poly_mask(W, H, [(282, 796), (370, 796), (368, 735), (278, 735)], feather_1x=1.0),
        fill_rgb=(218, 174, 152),
        edge_rgb=(110, 74, 62),
    )
    thigh_r = extend_solid_underpaint(
        thigh_r,
        make_poly_mask(W, H, [(291, 1022), (359, 1022), (356, 1058), (294, 1058)], feather_1x=1.0),
        fill_rgb=(252, 217, 198),
    )
    parts["Thigh_Bare_R"] = thigh_r

    thigh_l = apply_mask_rgba(base_rgba, thigh_mask_f * left_half)
    thigh_l = extend_solid_underpaint(
        thigh_l,
        make_poly_mask(W, H, [(398, 796), (486, 796), (490, 735), (400, 735)], feather_1x=1.0),
        fill_rgb=(218, 174, 152),
        edge_rgb=(110, 74, 62),
    )
    thigh_l = extend_solid_underpaint(
        thigh_l,
        make_poly_mask(W, H, [(409, 1022), (477, 1022), (474, 1058), (412, 1058)], feather_1x=1.0),
        fill_rgb=(252, 217, 198),
    )
    parts["Thigh_Bare_L"] = thigh_l

    # =========================================================================
    # 2. ABOVE-KNEE DOUBLE-STRIPED NAVY PLEATED SKIRT (`Skirt_Main`)
    # =========================================================================
    # Blouse hem curve sits around y=602 at edges (x=276, 492) dipping gently to y=616 at center (x=384)
    blouse_hem_y = 602.0 + 13.5 * np.cos(np.clip((x1x - 384.0) / 112.0, -1.0, 1.0) * (np.pi / 2.0))
    skirt_poly = make_poly_mask(
        W, H,
        [(272, 600), (496, 600), (534, 772), (512, 796), (256, 796), (234, 772)],
        feather_1x=0.6,
    )
    # Exclude bare thighs peeking below skirt hem (skin has R-B > 18 and y > 770)
    is_thigh_skin_below = (y1x > 770) & ((R - B) > 18) & (R > 175)
    skirt_raw = (skirt_poly > 0.25) & (y1x >= blouse_hem_y - 1.5) & (~is_thigh_skin_below) & (alpha_f > 0.05)
    skirt_filled = ndimage.binary_fill_holes(skirt_raw)
    skirt_f = ndimage.gaussian_filter(skirt_filled.astype(np.float32), sigma=1.0)

    skirt_main = apply_mask_rgba(base_rgba, skirt_f)
    skirt_waist_ext = make_poly_mask(W, H, [(276, 622), (492, 622), (484, 582), (284, 582)], feather_1x=1.0)
    skirt_main = extend_solid_underpaint(skirt_main, skirt_waist_ext, fill_rgb=(76, 84, 120), edge_rgb=(45, 50, 76))
    parts["Skirt_Main"] = skirt_main

    # =========================================================================
    # 3. SLENDER BARE ARMS (Extending inside Short Sleeves) & WRIST-CAPPED HANDS
    # =========================================================================
    # Bare arms sit outside blouse waist and below short-sleeve hem lines!
    # Viewer Left sleeve bottom diagonal: (234, 444) -> (306, 466)
    # Viewer Right sleeve bottom diagonal: (534, 444) -> (462, 466)
    sleeve_hem_r_y = 444.0 + (x1x - 234.0) * (22.0 / 72.0)
    sleeve_hem_l_y = 444.0 + (534.0 - x1x) * (22.0 / 72.0)

    arm_zone_r = make_poly_mask(
        W, H,
        [(150, 445), (306, 465), (294, 535), (262, 625), (226, 785), (150, 785)],
        feather_1x=0.6,
    )
    arm_zone_l = make_poly_mask(
        W, H,
        [(618, 445), (462, 465), (474, 535), (506, 625), (542, 785), (618, 785)],
        feather_1x=0.6,
    )
    # Only warm skin & skin-shadow & dark arm lineart below sleeve hem
    is_bare_arm_r = (arm_zone_r > 0.35) & (y1x >= sleeve_hem_r_y - 1.5) & (alpha_f > 0.05) & ((R - B) > 10 | (R < 140))
    # Fix operator precedence cleanly:
    is_bare_arm_r = (arm_zone_r > 0.35) & (y1x >= sleeve_hem_r_y - 1.0) & (alpha_f > 0.05) & (((R - B) > 10) | (R < 145))
    is_bare_arm_l = (arm_zone_l > 0.35) & (y1x >= sleeve_hem_l_y - 1.0) & (alpha_f > 0.05) & (((R - B) > 10) | (R < 145))

    # Split Hands at wrist line y=690..700 (clean perpendicular wrist joint with exact skin cap!)
    wrist_line_r_y = 684.0 + (x1x - 190.0) * 0.25
    wrist_line_l_y = 684.0 + (578.0 - x1x) * 0.25

    hand_r_mask = ndimage.gaussian_filter((is_bare_arm_r & (y1x >= wrist_line_r_y - 2.0)).astype(np.float32), sigma=1.0)
    hand_r = apply_mask_rgba(base_rgba, hand_r_mask)
    hand_r = extend_solid_underpaint(
        hand_r,
        make_ellipse_mask(W, H, (201, 678, 217, 698), feather_1x=0.8),
        fill_rgb=(252, 217, 198),
    )
    parts["Hand_R"] = hand_r

    hand_l_mask = ndimage.gaussian_filter((is_bare_arm_l & (y1x >= wrist_line_l_y - 2.0)).astype(np.float32), sigma=1.0)
    hand_l = apply_mask_rgba(base_rgba, hand_l_mask)
    hand_l = extend_solid_underpaint(
        hand_l,
        make_ellipse_mask(W, H, (551, 678, 567, 698), feather_1x=0.8),
        fill_rgb=(252, 217, 198),
    )
    parts["Hand_L"] = hand_l

    # Seamless full bare arms (upper + forearm) extending 34px UP neatly inside short sleeves!
    bare_arm_r_f = ndimage.gaussian_filter((is_bare_arm_r & (y1x <= wrist_line_r_y + 4.0)).astype(np.float32), sigma=1.0)
    arm_bare_r = apply_mask_rgba(base_rgba, bare_arm_r_f)
    arm_bare_r = extend_solid_underpaint(
        arm_bare_r,
        make_poly_mask(W, H, [(260, 459), (296, 466), (302, 422), (268, 418)], feather_1x=0.8),
        fill_rgb=(216, 171, 148),
    )
    parts["Arm_Bare_R"] = arm_bare_r

    bare_arm_l_f = ndimage.gaussian_filter((is_bare_arm_l & (y1x <= wrist_line_l_y + 4.0)).astype(np.float32), sigma=1.0)
    arm_bare_l = apply_mask_rgba(base_rgba, bare_arm_l_f)
    arm_bare_l = extend_solid_underpaint(
        arm_bare_l,
        make_poly_mask(W, H, [(472, 466), (508, 459), (500, 418), (466, 422)], feather_1x=0.8),
        fill_rgb=(216, 171, 148),
    )
    parts["Arm_Bare_L"] = arm_bare_l

    # =========================================================================
    # 4. SHORT SLEEVES, WHITE SAILOR BLOUSE, NAVY COLLAR & CRIMSON RED SCARF
    # =========================================================================
    # Navy sailor collar: y in [278..392], x in [280..488] (B - R > 14 or white double stripe inside collar)
    is_collar_navy_seed = (y1x >= 278) & (y1x <= 392) & (x1x >= 280) & (x1x <= 488) & ((B - R) > 14) & (R < 135)
    collar_dil = ndimage.binary_dilation(is_collar_navy_seed, iterations=12)
    # Exclude collarbone neck skin (R - B > 16 & y < 322) and white inner chest fabric (x in 354..414, y in 318..378, R > 210 & not inside navy stripes)
    is_neck_v = (x1x >= 348) & (x1x <= 420) & (y1x < 325) & ((R - B) > 14) & (R > 175)
    is_inner_v_white = (y1x >= 316) & (y1x <= 378) & (np.abs(x1x - 384.0) < (378.0 - y1x) * 0.44 + 2.0) & (R > 195) & (G > 195) & (B > 195)
    is_red_scarf_raw = (y1x >= 332) & (y1x <= 582) & (x1x >= 298) & (x1x <= 470) & ((R - G) > 22) & ((R - B) > 15)

    collar_poly = make_poly_mask(
        W, H,
        [(344, 279), (424, 279), (488, 314), (455, 360), (392, 392), (376, 392), (313, 360), (280, 314)],
        feather_1x=0.5,
    )
    collar_mask = (collar_poly > 0.35) & (~is_neck_v) & (~is_inner_v_white) & (~is_red_scarf_raw) & (
        is_collar_navy_seed | (collar_dil & (R > 180) & (B > 180)) | ((R < 100) & (G < 105) & (y1x > 280))
    )
    collar_mask = ndimage.binary_fill_holes(collar_mask) & (~is_neck_v) & (~is_inner_v_white) & (~is_red_scarf_raw)
    parts["Sailor_Collar"] = apply_mask_rgba(base_rgba, ndimage.gaussian_filter(collar_mask.astype(np.float32), sigma=1.0))

    # Crimson Red Neckerchief (4 parts: Loop, RED Knot, Tail_R, Tail_L)
    red_dil = ndimage.binary_dilation(is_red_scarf_raw, iterations=7)
    red_outline = red_dil & (y1x >= 335) & (y1x <= 582) & (x1x >= 298) & (x1x <= 470) & (R < 145) & (G < 95) & (B < 105) & (~collar_mask)
    scarf_all = ndimage.binary_fill_holes(is_red_scarf_raw | red_outline) & (~collar_mask)

    # Red fabric square knot at center chest: exact 1x x=[369..399], y=[386..409]
    knot_poly = make_poly_mask(W, H, [(369.5, 386.5), (398.5, 386.5), (395.5, 409.5), (372.5, 409.5)], feather_1x=0.5)
    knot_mask = (knot_poly > 0.4) & scarf_all
    parts["Scarf_Knot"] = apply_mask_rgba(base_rgba, ndimage.gaussian_filter(knot_mask.astype(np.float32), sigma=0.9))

    scarf_no_knot = scarf_all & (~ndimage.binary_erosion(knot_mask, iterations=2))
    # Clean split between loop (y <= 398) and left/right hanging wide tails (y >= 400, center seam x=384.5)
    loop_f = ndimage.gaussian_filter((scarf_no_knot & (y1x <= 398)).astype(np.float32), sigma=1.0)
    tail_r_f = ndimage.gaussian_filter((scarf_no_knot & (y1x >= 400) & (x1x <= 385.5)).astype(np.float32), sigma=1.0)
    tail_l_f = ndimage.gaussian_filter((scarf_no_knot & (y1x >= 400) & (x1x >= 383.5)).astype(np.float32), sigma=1.0)

    parts["Scarf_Loop"] = apply_mask_rgba(base_rgba, loop_f)
    tail_l_rgba = apply_mask_rgba(base_rgba, tail_l_f)
    tail_l_rgba = extend_solid_underpaint(
        tail_l_rgba,
        make_poly_mask(W, H, [(378, 402), (389, 402), (389, 466), (380, 460)], feather_1x=0.8),
        fill_rgb=(142, 54, 58),
    )
    parts["Scarf_Tail_L"] = tail_l_rgba
    parts["Scarf_Tail_R"] = apply_mask_rgba(base_rgba, tail_r_f)

    # Independent Short Sleeves (`Sleeve_Short_R` & `Sleeve_Short_L`, neatly separated at armhole seam!)
    sleeve_r_poly = make_poly_mask(
        W, H,
        [(230, 444), (272, 326), (298, 322), (301, 392), (307, 468), (230, 452)],
        feather_1x=0.6,
    )
    sleeve_r_mask = (sleeve_r_poly > 0.35) & (y1x <= sleeve_hem_r_y + 2.0) & (~collar_mask) & (alpha_f > 0.05)
    sleeve_r_rgba = apply_mask_rgba(base_rgba, ndimage.gaussian_filter(sleeve_r_mask.astype(np.float32), sigma=1.0))
    sleeve_r_rgba = extend_solid_underpaint(
        sleeve_r_rgba,
        make_ellipse_mask(W, H, (280, 326, 324, 412), feather_1x=1.2),
        fill_rgb=(242, 237, 241),
    )
    parts["Sleeve_Short_R"] = sleeve_r_rgba

    sleeve_l_poly = make_poly_mask(
        W, H,
        [(538, 444), (496, 326), (470, 322), (467, 392), (461, 468), (538, 452)],
        feather_1x=0.6,
    )
    sleeve_l_mask = (sleeve_l_poly > 0.35) & (y1x <= sleeve_hem_l_y + 2.0) & (~collar_mask) & (alpha_f > 0.05)
    sleeve_l_rgba = apply_mask_rgba(base_rgba, ndimage.gaussian_filter(sleeve_l_mask.astype(np.float32), sigma=1.0))
    sleeve_l_rgba = extend_solid_underpaint(
        sleeve_l_rgba,
        make_ellipse_mask(W, H, (444, 326, 488, 412), feather_1x=1.2),
        fill_rgb=(242, 237, 241),
    )
    parts["Sleeve_Short_L"] = sleeve_l_rgba

    # White Summer Sailor Blouse Main Torso (`Sailor_Blouse_Torso`) with pristine red-scarf inpainting!
    torso_poly = make_poly_mask(
        W, H,
        [
            (296, 322), (350, 312), (418, 312), (472, 322),
            (468, 395), (462, 468), (458, 512), (492, 604),
            (436, 616), (384, 618), (332, 616), (276, 604),
            (310, 512), (306, 468), (300, 395),
        ],
        feather_1x=0.6,
    )
    torso_mask_f = torso_poly * np.clip(alpha_f * 1.2, 0.0, 1.0) * (y1x <= blouse_hem_y + 2.2)
    torso_rgba = apply_mask_rgba(base_rgba, torso_mask_f)

    # Cleanly remove red scarf & collar imprint on white blouse torso using exact sampled anime white (242, 237, 241)
    scarf_imprint = ndimage.binary_dilation(scarf_all | collar_mask, iterations=12) & (torso_poly > 0.35) & (y1x > 335)
    if scarf_imprint.any():
        imp_f = ndimage.gaussian_filter(scarf_imprint.astype(np.float32), sigma=2.2 * s)[:, :, None]
        synth_blouse = np.zeros_like(rgb)
        synth_blouse[:, :, 0] = 242.0
        synth_blouse[:, :, 1] = 237.0
        synth_blouse[:, :, 2] = 241.0
        torso_rgba[:, :, :3] = np.round(
            torso_rgba[:, :, :3].astype(np.float32) * (1.0 - imp_f) + synth_blouse * imp_f
        ).astype(np.uint8)
    parts["Sailor_Blouse_Torso"] = torso_rgba

    # =========================================================================
    # 5. NECK & CEL-SHADED CHIN SHADOW (`Neck_Skin` + `Neck_Shadow` multiply)
    # =========================================================================
    neck_poly = make_poly_mask(
        W, H,
        [(360, 236), (408, 236), (410, 282), (420, 298), (412, 326), (356, 326), (348, 298), (358, 282)],
        feather_1x=0.7,
    )
    real_neck = (y1x >= 292) & (y1x <= 322) & (x1x >= 352) & (x1x <= 416) & ((R - B) > 12)
    neck_base_rgb = np.zeros_like(rgb)
    neck_base_rgb[:, :, 0] = 251.0
    neck_base_rgb[:, :, 1] = 216.0
    neck_base_rgb[:, :, 2] = 197.0
    cb_blend = ndimage.gaussian_filter(real_neck.astype(np.float32), sigma=1.4 * s)[:, :, None]
    neck_rgb = neck_base_rgb * (1.0 - cb_blend) + rgb * cb_blend
    neck_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    neck_rgba[:, :, :3] = np.round(np.clip(neck_rgb, 0, 255)).astype(np.uint8)
    neck_rgba[:, :, 3] = np.round(neck_poly * 255.0).astype(np.uint8)
    neck_rgba[neck_rgba[:, :, 3] == 0, :3] = 0
    parts["Neck_Skin"] = neck_rgba

    # Crisp anime cel-shaded chin shadow on neck (`multiply`, faithful to 4-view sheet!)
    chin_sh_mask = make_ellipse_mask(W, H, (356, 254, 412, 294), feather_1x=1.0) * neck_poly
    neck_sh = np.zeros((H, W, 4), dtype=np.uint8)
    neck_sh[:, :, 0] = 218
    neck_sh[:, :, 1] = 198
    neck_sh[:, :, 2] = 188
    neck_sh[:, :, 3] = np.round(chin_sh_mask * 215.0).astype(np.uint8)
    neck_sh[neck_sh[:, :, 3] == 0, :3] = 0
    parts["Neck_Shadow"] = neck_sh

    # =========================================================================
    # 6. VISIBLE EARS & CLEAN FEATURELESS FACE BASE (`Face_Base` Nopperabou)
    # =========================================================================
    # Extract crisp original anime ears from V2 art + extend inward behind cheeks!
    ear_r_zone = make_ellipse_mask(W, H, (303, 195, 336, 237), feather_1x=0.7)
    ear_r_skin = (ear_r_zone > 0.3) & (R > 165) & ((R - B) > 10)
    ear_r_outline = ndimage.binary_dilation(ear_r_skin, iterations=5) & (ear_r_zone > 0.3) & (R < 155) & (x1x < 330)
    ear_r_f = ndimage.gaussian_filter((ear_r_skin | ear_r_outline).astype(np.float32), sigma=0.9)
    ear_r = apply_mask_rgba(base_rgba, ear_r_f)
    ear_r = extend_solid_underpaint(ear_r, make_ellipse_mask(W, H, (316, 198, 344, 234), feather_1x=1.0), fill_rgb=(251, 217, 198))
    parts["Ear_R"] = ear_r

    ear_l_zone = make_ellipse_mask(W, H, (432, 195, 465, 237), feather_1x=0.7)
    ear_l_skin = (ear_l_zone > 0.3) & (R > 165) & ((R - B) > 10)
    ear_l_outline = ndimage.binary_dilation(ear_l_skin, iterations=5) & (ear_l_zone > 0.3) & (R < 155) & (x1x > 438)
    ear_l_f = ndimage.gaussian_filter((ear_l_skin | ear_l_outline).astype(np.float32), sigma=0.9)
    ear_l = apply_mask_rgba(base_rgba, ear_l_f)
    ear_l = extend_solid_underpaint(ear_l, make_ellipse_mask(W, H, (424, 198, 452, 234), feather_1x=1.0), fill_rgb=(251, 217, 198))
    parts["Ear_L"] = ear_l

    # Smooth symmetrical anime face silhouette matching V2 chin (384, 271.2) and extending forehead to y=102!
    jaw_pts_1x = [
        (384.0, 102.0),
        (416.0, 106.0), (438.0, 128.0), (446.0, 160.0), (446.0, 194.0),
        (441.5, 216.0), (434.0, 235.0), (422.5, 250.5), (405.5, 262.5),
        (392.0, 269.6), (384.0, 271.2), (376.0, 269.6),
        (362.5, 262.5), (345.5, 250.5), (334.0, 235.0), (326.5, 216.0),
        (322.0, 194.0), (322.0, 160.0), (330.0, 128.0), (352.0, 106.0),
    ]
    pts_arr = np.array(jaw_pts_1x, dtype=np.float64)
    n_pts = len(pts_arr)
    smooth_jaw: list[tuple[float, float]] = []
    for i in range(n_pts):
        p0, p1, p2, p3 = pts_arr[(i - 1) % n_pts], pts_arr[i], pts_arr[(i + 1) % n_pts], pts_arr[(i + 2) % n_pts]
        for t in np.linspace(0.0, 1.0, 12, endpoint=False):
            t2, t3 = t * t, t * t * t
            pt = 0.5 * (
                (2.0 * p1) + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            smooth_jaw.append((float(pt[0]), float(pt[1])))

    face_pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face_pil)
    # Exact sampled Saki anime cel skin color (252, 218, 199)
    fdraw.polygon([(x * s, y * s) for x, y in smooth_jaw], fill=(252, 218, 199, 255))
    face_arr = np.array(face_pil, dtype=np.float32)

    # Crisp thin dark-brown anime jawline contour (only lower half y >= 188) using premultiplied composite
    jaw_line_pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    jdraw = ImageDraw.Draw(jaw_line_pil)
    jaw_arc_ordered = [(x * s, y * s) for x, y in smooth_jaw[4 * 12 : 16 * 12 + 1]]
    jdraw.line(jaw_arc_ordered, fill=(84, 50, 45, 245), width=max(3, int(1.35 * s)), joint="curve")
    jl_arr = np.array(jaw_line_pil, dtype=np.float32)
    jl_a = ndimage.gaussian_filter(jl_arr[:, :, 3] / 255.0, sigma=0.45 * s)[:, :, None]
    fa = face_arr[:, :, 3:4] / 255.0
    la = jl_a * np.clip(fa * 1.15, 0.0, 1.0)
    face_rgb_out = face_arr[:, :, :3] * (1.0 - la) + np.array([84.0, 50.0, 45.0], dtype=np.float32) * la

    face_out = np.zeros((H, W, 4), dtype=np.uint8)
    face_out[:, :, :3] = np.round(np.clip(face_rgb_out, 0, 255)).astype(np.uint8)
    face_out[:, :, 3] = np.round(face_arr[:, :, 3]).astype(np.uint8)
    face_out[face_out[:, :, 3] == 0, :3] = 0
    parts["Face_Base"] = face_out

    # Delicate cel-shaded forehead shadow under bangs (`Face_Bangs_Shadow`, multiply)
    bang_sh_mask = make_poly_mask(
        W, H,
        [(324, 128), (444, 128), (446, 178), (416, 172), (392, 194), (376, 194), (350, 172), (322, 178)],
        feather_1x=2.0,
    ) * (face_arr[:, :, 3] / 255.0)
    bang_sh = np.zeros((H, W, 4), dtype=np.uint8)
    bang_sh[:, :, 0] = 240
    bang_sh[:, :, 1] = 218
    bang_sh[:, :, 2] = 210
    bang_sh[:, :, 3] = np.round(bang_sh_mask * 130.0).astype(np.uint8)
    bang_sh[bang_sh[:, :, 3] == 0, :3] = 0
    parts["Face_Bangs_Shadow"] = bang_sh

    # =========================================================================
    # 7. CHOPPY DUSTY-BROWN SHORT HAIR + SIGNATURE VIEWER-LEFT SIDE TUFT (`Hair_Tuft_R`)
    # =========================================================================
    in_head = (y1x >= 48) & (y1x <= 290) & (alpha_f > 0.04)
    # Exclude bright anime skin (R > 195, G > 155, B > 135) & eye whites (R > 195, G > 195, B > 195)
    is_skin_or_sclera = ((R > 192) & (G > 152) & (B > 132))
    # Exclude eyeball interiors (eyes sit at x=[328..366] & [402..440], y=[169..205]) EXCEPT wispy bangs above y=174!
    in_eye_balls = (
        (((x1x >= 328) & (x1x <= 366)) | ((x1x >= 402) & (x1x <= 440)))
        & (y1x >= 173.5) & (y1x <= 206.0)
    )
    # Exclude lower face interior (y > 200 in x=[326..442]) and neck (y > 258 in x=[354..414]) and collar
    in_lower_face = (x1x >= 326) & (x1x <= 442) & (y1x >= 200) & (y1x <= 272)
    in_neck_zone = (x1x >= 354) & (x1x <= 414) & (y1x >= 256)
    # Exclude exposed ear interiors (x in 304..328 and 440..464, y in 196..236 where skin)
    hair_cand = in_head & (~is_skin_or_sclera) & (~in_eye_balls) & (~in_lower_face) & (~in_neck_zone) & (~collar_mask)

    # Connected component from upper crown (y1x < 135) cleanly retains every fine wispy bang & pointed tip!
    hlbl, _ = ndimage.label(hair_cand)
    crown_ids = set(np.unique(hlbl[y1x[:, 0] < 135, :]))
    crown_ids.discard(0)
    hair_all_mask = np.isin(hlbl, list(crown_ids))
    hair_all_f = ndimage.gaussian_filter(hair_all_mask.astype(np.float32), sigma=0.8) * alpha_f

    # 7A. Signature Saki Long Pointed Side Tuft on VIEWER LEFT (`Hair_Tuft_R`, x=[238..304], y=[114..186])
    tuft_zone = make_poly_mask(
        W, H,
        [(235, 188), (235, 162), (275, 114), (304, 118), (294, 148), (254, 188)],
        feather_1x=0.8,
    )
    tuft_rgba = apply_mask_rgba(base_rgba, hair_all_f * tuft_zone)
    tuft_rgba = extend_solid_underpaint(
        tuft_rgba,
        make_ellipse_mask(W, H, (282, 118, 314, 152), feather_1x=1.2),
        fill_rgb=(116, 82, 78),
    )
    parts["Hair_Tuft_R"] = tuft_rgba

    # Remove protruding tuft tip from outer side hair so Tuft_R bounces freely without ghost behind it!
    no_tuft_tip = 1.0 - make_poly_mask(W, H, [(232, 190), (232, 156), (276, 114), (288, 134), (276, 156), (248, 190)], feather_1x=0.8)

    # 7B. Wispy Straight Front Bangs split into 3 overlapping groups (Left / Center / Right)
    bang_c_zone = make_poly_mask(W, H, [(360, 74), (408, 74), (416, 132), (406, 198), (362, 198), (352, 132)], feather_1x=1.0)
    parts["Hair_Front_Center"] = apply_mask_rgba(base_rgba, hair_all_f * bang_c_zone)

    bang_r_zone = make_poly_mask(W, H, [(322, 74), (366, 74), (358, 142), (354, 190), (314, 190), (312, 128)], feather_1x=1.0)
    bang_r = apply_mask_rgba(base_rgba, hair_all_f * bang_r_zone)
    bang_r = extend_solid_underpaint(
        bang_r,
        make_poly_mask(W, H, [(348, 86), (368, 86), (364, 150), (348, 150)], feather_1x=1.2) * hair_all_f,
        fill_rgb=(116, 82, 78),
    )
    parts["Hair_Front_R"] = bang_r

    bang_l_zone = make_poly_mask(W, H, [(402, 74), (446, 74), (456, 128), (454, 190), (414, 190), (410, 142)], feather_1x=1.0)
    bang_l = apply_mask_rgba(base_rgba, hair_all_f * bang_l_zone)
    bang_l = extend_solid_underpaint(
        bang_l,
        make_poly_mask(W, H, [(400, 86), (420, 86), (420, 150), (404, 150)], feather_1x=1.2) * hair_all_f,
        fill_rgb=(116, 82, 78),
    )
    parts["Hair_Front_L"] = bang_l

    # 7C. Outer Choppy Side Hair (`Hair_Side_Outer_R` & `Hair_Side_Outer_L`) + Crown Bridge
    side_r_zone = make_poly_mask(W, H, [(268, 48), (390, 48), (390, 96), (324, 118), (324, 198), (350, 272), (268, 272)], feather_1x=1.1)
    parts["Hair_Side_Outer_R"] = apply_mask_rgba(base_rgba, hair_all_f * side_r_zone * no_tuft_tip)

    side_l_zone = make_poly_mask(W, H, [(378, 48), (496, 48), (496, 272), (418, 272), (444, 198), (444, 118), (378, 96)], feather_1x=1.1)
    parts["Hair_Side_Outer_L"] = apply_mask_rgba(base_rgba, hair_all_f * side_l_zone)

    # 7D. Anime Horizontal Hair Highlight Band (`Hair_Highlight_Band`, `add` Linear Dodge)
    in_hl = (y1x >= 96) & (y1x <= 134) & (x1x >= 285) & (x1x <= 480) & hair_all_mask
    hl_s = np.clip((R - 134.0) / 52.0, 0.0, 1.0) * in_hl.astype(np.float32)
    hl_s = ndimage.gaussian_filter(hl_s, sigma=1.0 * s)
    hl_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    hl_rgba[:, :, 0] = 205
    hl_rgba[:, :, 1] = 165
    hl_rgba[:, :, 2] = 158
    hl_rgba[:, :, 3] = np.round(np.clip(hl_s * 125.0, 0, 255)).astype(np.uint8)
    hl_rgba[hl_rgba[:, :, 3] == 0, :3] = 0
    parts["Hair_Highlight_Band"] = hl_rgba

    # 7E. Solid Filled Choppy Back Hair (`Hair_Back` — tight behind-head dome so jaw edges stay razor-clean!)
    back_dome = make_ellipse_mask(W, H, (304, 56, 464, 242), feather_1x=0.8)
    lower_tips = hair_all_f * np.clip((y1x - 168.0) / 22.0, 0.0, 1.0)
    back_mask = np.clip(np.maximum(back_dome * 0.96, lower_tips), 0.0, 1.0) * no_tuft_tip
    # Keep neck center behind chin clean while preserving crisp pointed neck tips on left/right!
    center_taper = make_poly_mask(W, H, [(362, 255), (406, 255), (410, 290), (358, 290)], feather_1x=1.5)
    back_mask = np.clip(back_mask * (1.0 - 0.72 * center_taper), 0.0, 1.0)

    t_bh = np.clip((y1x - 58.0) / 210.0, 0.0, 1.0)
    bhr = 104.0 * (1.0 - t_bh) + 74.0 * t_bh
    bhg = 72.0 * (1.0 - t_bh) + 49.0 * t_bh
    bhb = 70.0 * (1.0 - t_bh) + 48.0 * t_bh
    back_synth = np.stack([bhr, bhg, bhb], axis=2)
    keep_tips = ndimage.gaussian_filter(((hair_all_f > 0.45) & (y1x > 218)).astype(np.float32), sigma=1.4 * s)[:, :, None]
    back_rgb = back_synth * (1.0 - keep_tips) + rgb * keep_tips

    back_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    back_rgba[:, :, :3] = np.round(np.clip(back_rgb, 0, 255)).astype(np.uint8)
    back_rgba[:, :, 3] = np.round(back_mask * 255.0).astype(np.uint8)
    back_rgba[back_rgba[:, :, 3] == 0, :3] = 0
    parts["Hair_Back"] = back_rgba

    return parts
