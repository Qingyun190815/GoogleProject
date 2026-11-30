"""
Step 3: High-precision 4x upscaling, background decontamination (zero white halo),
semantic + anatomical part separation, and occluded-area underpainting extension
for Saki Miyanaga's full-body Kiyosumi High School uniform illustration.
"""

from __future__ import annotations
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


SCALE = 4  # 768x1376 -> 3072x5504 commercial high-precision canvas


def load_and_upscale_clean_rgba(src_path: str, scale: int = SCALE) -> np.ndarray:
    """
    Load RGB base art on white background, perform clean edge-preserving 4x upscale,
    extract smooth anti-aliased Alpha, and unpremultiply white background so there is
    ZERO white halo on any dark backdrop.
    Returns (H, W, 4) uint8 RGBA array at (5504, 3072).
    """
    im = Image.open(src_path).convert("RGB")
    w0, h0 = im.size
    W, H = w0 * scale, h0 * scale

    # Upscale with Lanczos + gentle unsharp mask to keep anime lineart crisp at 4x
    im_up = im.resize((W, H), Image.Resampling.LANCZOS)
    im_sharp = im_up.filter(ImageFilter.UnsharpMask(radius=1.6, percent=65, threshold=3))
    rgb = np.array(im_sharp, dtype=np.float32)

    # Notice: White sailor blouse interior is also near-white!
    # Therefore we MUST NOT simply treat every white pixel as background!
    # Instead, flood-fill background ONLY from the exterior border (and enclosed gaps
    # between arms/torso and between legs)!
    rgb0 = np.array(im, dtype=np.float32)
    # Border/background candidate at 1x: very close to pure white (255,255,255) and low gradient
    near_white_1x = (rgb0[:, :, 0] > 247) & (rgb0[:, :, 1] > 247) & (rgb0[:, :, 2] > 247)
    # Connected components of near_white_1x
    labeled, num_feat = ndimage.label(near_white_1x)

    # Exterior background label(s) touching image border
    border_labels = set(np.unique(labeled[0, :])) | set(np.unique(labeled[-1, :])) | \
                    set(np.unique(labeled[:, 0])) | set(np.unique(labeled[:, -1]))
    border_labels.discard(0)
    bg_1x = np.isin(labeled, list(border_labels))

    # Also check if enclosed arm-body gaps (if any) exist: in our A-pose arms are open at bottom,
    # so arm-waist gap and leg gap are already connected to exterior border!
    # Let's verify any large interior pure-white hole > 150px NOT inside torso (y=340..580, x=300..468)
    for lbl in range(1, num_feat + 1):
        if lbl in border_labels:
            continue
        mask_l = labeled == lbl
        area = int(mask_l.sum())
        if area > 120:
            ys_l, xs_l = np.nonzero(mask_l)
            cy_l, cx_l = ys_l.mean(), xs_l.mean()
            # Keep white sailor blouse & sclera & lace intact!
            in_blouse = (325 < cy_l < 590) and (140 < cx_l < 628)
            in_face = (180 < cy_l < 275) and (310 < cx_l < 460)
            in_lace = (835 < cy_l < 905)
            if not (in_blouse or in_face or in_lace):
                bg_1x |= mask_l

    # Upscale background mask smoothly to 4x to compute exact boundary transition band
    bg_pil = Image.fromarray((bg_1x.astype(np.uint8) * 255), mode="L").resize((W, H), Image.Resampling.BILINEAR)
    bg_soft = np.array(bg_pil, dtype=np.float32) / 255.0

    # In the boundary band (0.01 < bg_soft < 0.99), refine alpha using pixel darkness from white
    # Inside interior (bg_soft <= 0.02), alpha = 1.0 (preserves pure white blouse 100% opaque!)
    max_diff_white = np.max(255.0 - rgb, axis=2) / 255.0  # 0 for pure white, >0 for colored/lineart
    # Smooth silhouette alpha
    sil_alpha = 1.0 - bg_soft
    # Where near silhouette edge (0.02 < bg_soft < 0.98), blend geometric silhouette with color-based matte
    edge_band = (bg_soft > 0.02) & (bg_soft < 0.98)
    color_alpha = np.clip(max_diff_white * 4.5, 0.0, 1.0)
    alpha = sil_alpha.copy()
    alpha[edge_band] = np.clip(0.55 * sil_alpha[edge_band] + 0.45 * color_alpha[edge_band], 0.0, 1.0)
    alpha[bg_soft >= 0.97] = 0.0
    alpha[bg_soft <= 0.02] = 1.0

    # Slight anti-aliasing feather (0.6px sigma) on alpha contour only
    alpha_img = Image.fromarray(np.round(alpha * 255.0).astype(np.uint8), mode="L")
    alpha = np.array(alpha_img, dtype=np.float32) / 255.0

    # Unpremultiply white background in semi-transparent boundary pixels (0.03 < alpha < 0.98)
    semi = (alpha > 0.03) & (alpha < 0.98)
    a_exp = alpha[:, :, None]
    unpremul = np.where(a_exp > 0.03, (rgb - (1.0 - a_exp) * 255.0) / np.maximum(a_exp, 0.12), rgb)
    clean_rgb = rgb.copy()
    clean_rgb[semi] = np.clip(unpremul[semi], 0.0, 255.0)

    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[:, :, :3] = np.round(clean_rgb).astype(np.uint8)
    out[:, :, 3] = np.round(alpha * 255.0).astype(np.uint8)
    return out


def make_poly_mask(W: int, H: int, pts_1x: list[tuple[float, float]], feather_1x: float = 0.8, scale: int = SCALE) -> np.ndarray:
    """Create a smooth float32 [0..1] mask from 1x-space polygon points."""
    im = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(im)
    pts_scaled = [(x * scale, y * scale) for x, y in pts_1x]
    draw.polygon(pts_scaled, fill=255)
    if feather_1x > 0:
        im = im.filter(ImageFilter.GaussianBlur(radius=feather_1x * scale))
    return np.array(im, dtype=np.float32) / 255.0


def make_ellipse_mask(W: int, H: int, bbox_1x: tuple[float, float, float, float], feather_1x: float = 0.8, scale: int = SCALE) -> np.ndarray:
    im = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(im)
    x0, y0, x1, y1 = [v * scale for v in bbox_1x]
    draw.ellipse([x0, y0, x1, y1], fill=255)
    if feather_1x > 0:
        im = im.filter(ImageFilter.GaussianBlur(radius=feather_1x * scale))
    return np.array(im, dtype=np.float32) / 255.0


def apply_mask_rgba(base_rgba: np.ndarray, mask_f: np.ndarray) -> np.ndarray:
    """Multiply base_rgba alpha by float32 [0..1] mask_f cleanly."""
    out = base_rgba.copy()
    new_a = np.round(out[:, :, 3].astype(np.float32) * np.clip(mask_f, 0.0, 1.0)).astype(np.uint8)
    out[:, :, 3] = new_a
    # Zero RGB where fully transparent to keep RLE super compact
    zero = new_a == 0
    out[zero, :3] = 0
    return out


def extend_solid_underpaint(
    part_rgba: np.ndarray,
    ext_mask_f: np.ndarray,
    fill_rgb: tuple[int, int, int],
    edge_rgb: tuple[int, int, int] | None = None,
) -> np.ndarray:
    """
    Place a smooth solid/shaded underpaint extension BEHIND `part_rgba` wherever `ext_mask_f > 0`,
    so joints and occluded regions never show gaps when rotated or deformed in Live2D!
    """
    H, W, _ = part_rgba.shape
    under = np.zeros((H, W, 4), dtype=np.float32)
    under[:, :, 0] = fill_rgb[0]
    under[:, :, 1] = fill_rgb[1]
    under[:, :, 2] = fill_rgb[2]
    under[:, :, 3] = np.clip(ext_mask_f, 0.0, 1.0) * 255.0

    if edge_rgb is not None:
        # Optional subtle border darkening along outer edge of extension
        eroded = ndimage.grey_erosion(under[:, :, 3], size=(7, 7))
        rim = np.clip((under[:, :, 3] - eroded) / 255.0, 0.0, 1.0)[:, :, None]
        under[:, :, :3] = under[:, :, :3] * (1.0 - 0.35 * rim) + np.array(edge_rgb, dtype=np.float32) * (0.35 * rim)

    # Porter-Duff: `part_rgba` OVER `under`
    fg = part_rgba.astype(np.float32)
    fa = fg[:, :, 3:4] / 255.0
    ba = under[:, :, 3:4] / 255.0
    out_a = fa + ba * (1.0 - fa)
    safe_a = np.where(out_a > 1e-5, out_a, 1.0)
    out_rgb = np.where(out_a > 1e-5, (fg[:, :, :3] * fa + under[:, :, :3] * ba * (1.0 - fa)) / safe_a, 0.0)

    res = np.zeros((H, W, 4), dtype=np.uint8)
    res[:, :, :3] = np.round(np.clip(out_rgb, 0.0, 255.0)).astype(np.uint8)
    res[:, :, 3:4] = np.round(np.clip(out_a * 255.0, 0.0, 255.0)).astype(np.uint8)
    return res


def separate_all_body_parts(base_rgba: np.ndarray) -> dict[str, np.ndarray]:
    """
    Separate `base_rgba` (5504x3072) into clean, anatomically complete Live2D layers
    with hidden-surface completion and Nopperabou (featureless smooth skin) face base.
    """
    H, W, _ = base_rgba.shape
    s = SCALE
    rgb = base_rgba[:, :, :3].astype(np.float32)
    alpha_f = base_rgba[:, :, 3].astype(np.float32) / 255.0
    R, G, B = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    parts: dict[str, np.ndarray] = {}

    # Coordinate grids in 1x reference space for super clean vectorized anatomical equations
    y1x = (np.arange(H, dtype=np.float32) / s)[:, None]
    x1x = (np.arange(W, dtype=np.float32) / s)[None, :]

    # =========================================================================
    # 1. SHOES & BARE LEGS (Kiyosumi canon: bare legs without socks + brown loafers)
    # =========================================================================
    # Shoes are located at y1x >= 1252, leather dark brown (R < 165, G < 135, B < 128)
    in_shoe_zone = (y1x >= 1250) & (y1x <= 1368)
    is_leather = in_shoe_zone & (R < 178) & (G < 142) & (B < 135) & (alpha_f > 0.05)
    # Close tiny highlight specks inside shoe leather (white specular reflection on loafer toe!)
    shoe_filled = ndimage.binary_fill_holes(is_leather)
    # Smooth 2px anti-aliased boundary inside character alpha
    shoe_mask_f = ndimage.gaussian_filter(shoe_filled.astype(np.float32), sigma=1.2)

    right_half = (x1x < 384.0).astype(np.float32)  # Viewer left = Character Right (_R)
    left_half = (x1x >= 384.0).astype(np.float32)  # Viewer right = Character Left (_L)

    parts["Shoe_R"] = apply_mask_rgba(base_rgba, shoe_mask_f * right_half)
    parts["Shoe_L"] = apply_mask_rgba(base_rgba, shoe_mask_f * left_half)

    # Bare Legs: y1x in [888..1315], skin pixels NOT shoe leather, plus upward thigh extension under skirt!
    in_leg_zone = (y1x >= 886) & (y1x <= 1318)
    # Exclude white lace petticoat at top of thighs (lace is low-saturation greyish/bluish white: R-B < 18 and y1x < 903)
    is_lace_color = (y1x < 904) & ((R - B) < 16) & ((B - G) >= -4)
    leg_raw_mask = in_leg_zone & (~shoe_filled) & (~is_lace_color) & (alpha_f > 0.05)
    leg_mask_f = ndimage.gaussian_filter(leg_raw_mask.astype(np.float32), sigma=1.2)

    # Upward thigh extension into skirt [y=830..898] + downward ankle extension into loafer [y=1260..1308]
    thigh_ext_r = make_poly_mask(W, H, [(291, 898), (366, 898), (364, 832), (288, 832)], feather_1x=1.0)
    ankle_ext_r = make_ellipse_mask(W, H, (307, 1252, 355, 1308), feather_1x=1.0)
    leg_r_base = apply_mask_rgba(base_rgba, leg_mask_f * right_half)
    leg_r_base = extend_solid_underpaint(leg_r_base, thigh_ext_r, fill_rgb=(245, 206, 192), edge_rgb=(120, 78, 68))
    leg_r_base = extend_solid_underpaint(leg_r_base, ankle_ext_r, fill_rgb=(252, 228, 213))
    parts["Leg_R"] = leg_r_base

    thigh_ext_l = make_poly_mask(W, H, [(402, 898), (477, 898), (480, 832), (404, 832)], feather_1x=1.0)
    ankle_ext_l = make_ellipse_mask(W, H, (413, 1252, 461, 1308), feather_1x=1.0)
    leg_l_base = apply_mask_rgba(base_rgba, leg_mask_f * left_half)
    leg_l_base = extend_solid_underpaint(leg_l_base, thigh_ext_l, fill_rgb=(245, 206, 192), edge_rgb=(120, 78, 68))
    leg_l_base = extend_solid_underpaint(leg_l_base, ankle_ext_l, fill_rgb=(252, 228, 213))
    parts["Leg_L"] = leg_l_base

    # =========================================================================
    # 2. NAVY BOX-PLEATED SKIRT & WHITE LACE PETTICOAT HEM
    # =========================================================================
    # Skirt zone: x in [204..564], y in [560..903] (arms outside x=[204..564] above y=750 are excluded by polygon)
    skirt_poly = make_poly_mask(
        W, H,
        [(292, 565), (476, 565), (566, 855), (562, 904), (206, 904), (202, 855)],
        feather_1x=0.6,
    )
    in_skirt = (skirt_poly > 0.1) & (alpha_f > 0.05)

    # Navy fabric vs White lace trim at bottom hem (y1x > 840):
    # Navy skirt has B > R + 12 OR dark navy pleat lineart (R < 95, G < 105, B < 135) above lace
    is_navy_skirt = in_skirt & (
        (y1x < 840)
        | ((B - R) > 12)
        | ((R < 92) & (G < 98) & (y1x < 893) & (~((y1x > 852) & (R > 125))))
    )
    # Exclude white blouse hem at top of skirt (y1x < 592 where blouse is bright white R > 165, G > 165, B > 175)
    is_blouse_bottom = (y1x < 592) & (R > 150) & (G > 150) & (B > 160)
    # Also exclude thin dark bottom lineart of white blouse at y1x around 570..589
    blouse_hem_curve_y = 576.0 + 11.5 * np.cos((x1x - 384.0) / 95.0 * (np.pi / 2.0))
    above_blouse_hem = y1x < blouse_hem_curve_y
    navy_skirt_clean = is_navy_skirt & (~is_blouse_bottom) & (~above_blouse_hem)
    navy_skirt_clean = ndimage.binary_fill_holes(navy_skirt_clean)
    navy_skirt_f = ndimage.gaussian_filter(navy_skirt_clean.astype(np.float32), sigma=1.1)

    # Extend top of skirt waist upward by 22px (underneath white sailor blouse hem!)
    skirt_waist_ext = make_poly_mask(W, H, [(296, 588), (472, 588), (466, 556), (302, 556)], feather_1x=0.9)
    skirt_main = apply_mask_rgba(base_rgba, navy_skirt_f)
    skirt_main = extend_solid_underpaint(skirt_main, skirt_waist_ext, fill_rgb=(58, 68, 102), edge_rgb=(36, 44, 70))
    parts["Skirt_Main"] = skirt_main

    # White lace trim at skirt bottom (y1x in [840..904], not navy skirt, not bare thigh skin)
    is_thigh_skin = (y1x > 878) & ((R - B) > 15) & (R > 185)
    lace_raw = in_skirt & (y1x >= 840) & (~navy_skirt_clean) & (~is_thigh_skin)
    lace_f = ndimage.gaussian_filter(lace_raw.astype(np.float32), sigma=1.0)
    # Extend lace upper band 14px upward under the navy skirt hem so lace can bounce independently!
    lace_up_ext = ndimage.shift(lace_f, shift=(-12 * s, 0), order=1) * 0.95
    lace_part = apply_mask_rgba(base_rgba, lace_f)
    lace_part = extend_solid_underpaint(lace_part, lace_up_ext * navy_skirt_f, fill_rgb=(238, 240, 248))
    parts["Skirt_Lace_Hem"] = lace_part

    # =========================================================================
    # 3. ARMS & HANDS (Left & Right separated cleanly along shoulder armhole seam)
    # =========================================================================
    # Armhole seam polygon for Viewer Left (Character Right Arm _R):
    arm_r_zone = make_poly_mask(
        W, H,
        [
            (70, 315), (287, 323), (296, 355), (301, 392), (298, 445),
            (290, 505), (245, 620), (205, 758), (70, 758),
        ],
        feather_1x=0.6,
    )
    # Exclude navy sailor collar tip on shoulder (collar is dark navy B - R > 18 at y < 355)
    is_collar_navy = (y1x < 398) & (x1x > 282) & (x1x < 486) & (
        ((B - R) > 16) | ((R < 95) & (G < 105) & (B > 65) & (y1x < 365))
    )
    is_collar_navy = ndimage.binary_fill_holes(is_collar_navy)

    arm_r_all = (arm_r_zone > 0.3) & (~is_collar_navy) & (alpha_f > 0.05)

    # Split Arm_R into: Upper Arm (y=323..500), Forearm + Navy Cuff (y=490..665), Hand (skin below cuff)
    # Cuff bottom line on Viewer Left goes from (134, 634) to (185, 663):
    cuff_line_r = 634.0 + (x1x - 134.0) * (29.0 / 51.0)
    is_hand_r = arm_r_all & (y1x > cuff_line_r - 2.0) & ((R - B) > 10)
    hand_r_f = ndimage.gaussian_filter(is_hand_r.astype(np.float32), sigma=1.0)
    wrist_ext_r = make_poly_mask(W, H, [(139, 640), (173, 658), (186, 634), (152, 616)], feather_1x=1.0)
    hand_r_rgba = apply_mask_rgba(base_rgba, hand_r_f)
    hand_r_rgba = extend_solid_underpaint(hand_r_rgba, wrist_ext_r, fill_rgb=(248, 215, 200))
    parts["Hand_R"] = hand_r_rgba

    # Forearm R vs Upper Arm R around elbow (y ~ 492)
    elbow_split_r = 485.0 + (x1x - 210.0) * 0.22
    forearm_r_f = ndimage.gaussian_filter((arm_r_all & (~is_hand_r) & (y1x >= elbow_split_r - 6.0)).astype(np.float32), sigma=1.2)
    upper_arm_r_f = ndimage.gaussian_filter((arm_r_all & (y1x < elbow_split_r + 6.0)).astype(np.float32), sigma=1.2)

    forearm_r_rgba = apply_mask_rgba(base_rgba, forearm_r_f)
    elbow_cap_r = make_ellipse_mask(W, H, (214, 468, 272, 516), feather_1x=1.2)
    forearm_r_rgba = extend_solid_underpaint(forearm_r_rgba, elbow_cap_r, fill_rgb=(244, 245, 250))
    parts["Arm_Forearm_R"] = forearm_r_rgba

    upper_arm_r_rgba = apply_mask_rgba(base_rgba, upper_arm_r_f)
    shoulder_cap_r = make_ellipse_mask(W, H, (268, 326, 320, 392), feather_1x=1.2)
    upper_arm_r_rgba = extend_solid_underpaint(upper_arm_r_rgba, shoulder_cap_r, fill_rgb=(246, 247, 252))
    parts["Arm_Upper_R"] = upper_arm_r_rgba

    # Viewer Right (Character Left Arm _L - exact mirror around x=384):
    arm_l_zone = make_poly_mask(
        W, H,
        [
            (698, 315), (481, 323), (472, 355), (467, 392), (470, 445),
            (478, 505), (523, 620), (563, 758), (698, 758),
        ],
        feather_1x=0.6,
    )
    arm_l_all = (arm_l_zone > 0.3) & (~is_collar_navy) & (alpha_f > 0.05)
    cuff_line_l = 634.0 + (634.0 - x1x) * (29.0 / 51.0)
    is_hand_l = arm_l_all & (y1x > cuff_line_l - 2.0) & ((R - B) > 10)
    hand_l_f = ndimage.gaussian_filter(is_hand_l.astype(np.float32), sigma=1.0)
    wrist_ext_l = make_poly_mask(W, H, [(629, 640), (595, 658), (582, 634), (616, 616)], feather_1x=1.0)
    hand_l_rgba = apply_mask_rgba(base_rgba, hand_l_f)
    hand_l_rgba = extend_solid_underpaint(hand_l_rgba, wrist_ext_l, fill_rgb=(248, 215, 200))
    parts["Hand_L"] = hand_l_rgba

    elbow_split_l = 485.0 + (558.0 - x1x) * 0.22
    forearm_l_f = ndimage.gaussian_filter((arm_l_all & (~is_hand_l) & (y1x >= elbow_split_l - 6.0)).astype(np.float32), sigma=1.2)
    upper_arm_l_f = ndimage.gaussian_filter((arm_l_all & (y1x < elbow_split_l + 6.0)).astype(np.float32), sigma=1.2)

    forearm_l_rgba = apply_mask_rgba(base_rgba, forearm_l_f)
    elbow_cap_l = make_ellipse_mask(W, H, (496, 468, 554, 516), feather_1x=1.2)
    forearm_l_rgba = extend_solid_underpaint(forearm_l_rgba, elbow_cap_l, fill_rgb=(244, 245, 250))
    parts["Arm_Forearm_L"] = forearm_l_rgba

    upper_arm_l_rgba = apply_mask_rgba(base_rgba, upper_arm_l_f)
    shoulder_cap_l = make_ellipse_mask(W, H, (448, 326, 500, 392), feather_1x=1.2)
    upper_arm_l_rgba = extend_solid_underpaint(upper_arm_l_rgba, shoulder_cap_l, fill_rgb=(246, 247, 252))
    parts["Arm_Upper_L"] = upper_arm_l_rgba

    # =========================================================================
    # 4. KIYOSUMI 1ST-YEAR RED SCARF, NAVY SAILOR COLLAR & WHITE BLOUSE TORSO
    # =========================================================================
    # Red 1st-year neckerchief: capture all red & dark-burgundy shadow/tip pixels down to y=545!
    in_scarf_box = (y1x >= 340) & (y1x <= 545) & (x1x >= 304) & (x1x <= 464)
    is_red_scarf = in_scarf_box & (((R - G) > 22) & ((R - B) > 16))
    # Include dark burgundy/black outline & tips immediately bordering red scarf (below knot y > 418)
    red_dilated = ndimage.binary_dilation(is_red_scarf, iterations=8)
    dark_line_near_red = red_dilated & in_scarf_box & (R < 145) & (G < 88) & (B < 98) & (y1x > 418)
    scarf_red_full = ndimage.binary_fill_holes(is_red_scarf | dark_line_near_red)

    # Navy scarf knot ring at center chest: exact 1x span x=[369..399], y=[391..422.5]
    knot_box = make_poly_mask(W, H, [(369.0, 390.5), (399.0, 390.5), (396.8, 422.8), (371.2, 422.8)], feather_1x=0.5)
    is_knot = (knot_box > 0.4) & (R < 155) & (G < 145)
    is_knot = ndimage.binary_fill_holes(is_knot)
    knot_f = ndimage.gaussian_filter(is_knot.astype(np.float32), sigma=0.9)
    parts["Scarf_Knot"] = apply_mask_rgba(base_rgba, knot_f)

    # Split red scarf cleanly (excluding knot interior so red doesn't bleed through knot):
    scarf_red_no_knot = scarf_red_full & (~ndimage.binary_erosion(is_knot, iterations=3))
    tail_seam_x = 388.5 + (y1x - 420.0) * 0.035  # Exact seam between left and right red ribbon tails!
    scarf_loop_f = ndimage.gaussian_filter((scarf_red_no_knot & (y1x <= 408)).astype(np.float32), sigma=1.0)
    scarf_tail_r_f = ndimage.gaussian_filter((scarf_red_no_knot & (y1x >= 412) & (x1x <= tail_seam_x + 1.2)).astype(np.float32), sigma=1.0)
    scarf_tail_l_f = ndimage.gaussian_filter((scarf_red_no_knot & (y1x >= 412) & (x1x >= tail_seam_x - 1.2)).astype(np.float32), sigma=1.0)

    parts["Scarf_Loop"] = apply_mask_rgba(base_rgba, scarf_loop_f)
    # Give Scarf_Tail_L subtle dark-red underpaint behind Tail_R overlap so they can swing apart cleanly!
    tail_l_rgba = apply_mask_rgba(base_rgba, scarf_tail_l_f)
    tail_l_ext = make_poly_mask(W, H, [(380, 412), (393, 412), (393, 485), (383, 478)], feather_1x=0.8)
    tail_l_rgba = extend_solid_underpaint(tail_l_rgba, tail_l_ext, fill_rgb=(156, 42, 48))
    parts["Scarf_Tail_L"] = tail_l_rgba
    parts["Scarf_Tail_R"] = apply_mask_rgba(base_rgba, scarf_tail_r_f)

    # Navy Sailor Collar (with white double stripes! y in [296..396])
    # Exclude skin neck area inside V-neck (skin has R > 195 and R - B > 15)
    is_neck_skin_in_v = (x1x > 346) & (x1x < 422) & (y1x < 353) & ((R - B) > 14) & (R > 175)
    collar_zone = make_poly_mask(
        W, H,
        [(344, 297), (424, 297), (484, 323), (455, 368), (395, 396), (373, 396), (313, 368), (284, 323)],
        feather_1x=0.5,
    )
    collar_mask = (collar_zone > 0.35) & (~is_neck_skin_in_v) & (~is_red_scarf) & (
        ((B - R) > 12) | ((y1x < 394) & (R > 175) & (B > 185) & (ndimage.binary_dilation(is_collar_navy, iterations=9)))
        | ((R < 95) & (G < 100) & (y1x > 297) & (y1x < 396))
    )
    # Exclude hair tips overlapping top of collar at y < 303
    is_brown_hair_tip = (y1x < 304) & ((R - B) > 14) & (R < 145)
    collar_mask = collar_mask & (~is_brown_hair_tip)
    collar_mask = ndimage.binary_fill_holes(collar_mask)
    collar_f = ndimage.gaussian_filter(collar_mask.astype(np.float32), sigma=1.0)
    parts["Sailor_Collar"] = apply_mask_rgba(base_rgba, collar_f)

    # White Sailor Blouse Torso: x between left & right armhole seams, y from 320 to blouse_hem_curve_y
    torso_poly = make_poly_mask(
        W, H,
        [
            (289, 325), (348, 315), (420, 315), (479, 325),
            (471, 358), (467, 395), (469, 450), (468, 515), (476, 576),
            (435, 586), (384, 589), (333, 586), (292, 576),
            (300, 515), (299, 450), (301, 395), (297, 358),
        ],
        feather_1x=0.7,
    )
    torso_mask_f = torso_poly * np.clip(alpha_f * 1.2, 0.0, 1.0)
    torso_rgba = apply_mask_rgba(base_rgba, torso_mask_f)

    # Inpaint/clean the red scarf imprint & collar shadow on `Sailor_Blouse_Torso` so swinging the red scarf
    # reveals pristine white sailor blouse fabric + subtle center placket line!
    scarf_imprint = ndimage.binary_dilation(scarf_red_full | is_knot | collar_mask, iterations=12) & (torso_poly > 0.35)
    if scarf_imprint.any():
        # Smooth white blouse vertical shading gradient (soft grey-blue bust shadow around y=420..455, crisp white below)
        blouse_r = np.where(y1x < 455, 224.0, 248.0)
        blouse_g = np.where(y1x < 455, 226.0, 249.0)
        blouse_b = np.where(y1x < 455, 236.0, 252.0)
        blouse_r = ndimage.gaussian_filter(blouse_r, sigma=12 * s)
        blouse_g = ndimage.gaussian_filter(blouse_g, sigma=12 * s)
        blouse_b = ndimage.gaussian_filter(blouse_b, sigma=12 * s)
        # Subtle center vertical seam line at x1x == 384
        seam_line = np.exp(-0.5 * ((x1x - 384.0) / 0.6) ** 2) * 32.0
        imp_f = ndimage.gaussian_filter(scarf_imprint.astype(np.float32), sigma=2.0 * s)[:, :, None]
        synth = np.stack([blouse_r - seam_line, blouse_g - seam_line, blouse_b - seam_line * 0.8], axis=2)
        torso_rgba[:, :, :3] = np.round(
            torso_rgba[:, :, :3].astype(np.float32) * (1.0 - imp_f) + synth * imp_f
        ).astype(np.uint8)

    parts["Sailor_Blouse_Torso"] = torso_rgba

    # =========================================================================
    # 5. NECK & CHIN SHADOW (`Neck_Skin` + `Neck_Shadow` multiply)
    # =========================================================================
    # Neck extends upward to y=248 (well inside chin!) and downward to y=354 (under collar V-neck!)
    neck_poly = make_poly_mask(
        W, H,
        [(356, 248), (412, 248), (414, 298), (426, 316), (418, 353), (350, 353), (342, 316), (354, 298)],
        feather_1x=0.7,
    )
    # Clean uniform neck skin base with gentle collarbone contour from original art at y=300..350
    neck_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    # Sample real neck pixels at y=296..350 where skin is visible
    real_neck_skin = (y1x >= 295) & (y1x <= 350) & (x1x >= 346) & (x1x <= 422) & ((R - B) > 14) & (R > 180)
    # Base warm neck skin gradient (top (240, 191, 177) -> bottom (248, 222, 208))
    t_neck = np.clip((y1x - 280.0) / 60.0, 0.0, 1.0)
    nr = 239.0 * (1.0 - t_neck) + 249.0 * t_neck
    ng = 190.0 * (1.0 - t_neck) + 221.0 * t_neck
    nb = 176.0 * (1.0 - t_neck) + 207.0 * t_neck
    neck_synth = np.stack([nr, ng, nb], axis=2)

    # Blend in real collarbone detail at y >= 304
    collarbone_blend = ndimage.gaussian_filter((real_neck_skin & (y1x >= 303)).astype(np.float32), sigma=1.5 * s)[:, :, None]
    neck_rgb_final = neck_synth * (1.0 - collarbone_blend) + rgb * collarbone_blend
    neck_rgba[:, :, :3] = np.round(np.clip(neck_rgb_final, 0.0, 255.0)).astype(np.uint8)
    neck_rgba[:, :, 3] = np.round(neck_poly * 255.0).astype(np.uint8)
    neck_rgba[neck_rgba[:, :, 3] == 0, :3] = 0
    parts["Neck_Skin"] = neck_rgba

    # Independent Chin-on-Neck Drop Shadow (`multiply` layer) so tilting head up/down moves shadow naturally!
    chin_shadow_mask = make_ellipse_mask(W, H, (353, 265, 415, 302), feather_1x=2.2) * neck_poly
    neck_shadow_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    # Soft rose-taupe multiply tint
    neck_shadow_rgba[:, :, 0] = 232
    neck_shadow_rgba[:, :, 1] = 192
    neck_shadow_rgba[:, :, 2] = 188
    neck_shadow_rgba[:, :, 3] = np.round(chin_shadow_mask * 190.0).astype(np.uint8)
    neck_shadow_rgba[neck_shadow_rgba[:, :, 3] == 0, :3] = 0
    parts["Neck_Shadow"] = neck_shadow_rgba

    # =========================================================================
    # 6. EARS & SMOOTH FEATURELESS FACE BASE (`Face_Base` Nopperabou)
    # =========================================================================
    # Ears (`Ear_R` at viewer left x=312..334, `Ear_L` at viewer right x=434..456, y=214..247)
    ear_r_mask = make_ellipse_mask(W, H, (313, 214, 342, 246), feather_1x=0.6)
    ear_r_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    ear_r_rgba[:, :, 0] = 252
    ear_r_rgba[:, :, 1] = 222
    ear_r_rgba[:, :, 2] = 205
    ear_r_rgba[:, :, 3] = np.round(ear_r_mask * 255.0).astype(np.uint8)
    # Add inner ear warm blush fold & fine outline
    ear_r_pil = Image.fromarray(ear_r_rgba, mode="RGBA")
    ed_r = ImageDraw.Draw(ear_r_pil)
    ed_r.arc([313 * s, 215 * s, 336 * s, 245 * s], start=105, end=260, fill=(98, 56, 48, 235), width=max(2, int(1.3 * s)))
    ed_r.ellipse([317 * s, 223 * s, 329 * s, 239 * s], fill=(238, 184, 168, 210))
    parts["Ear_R"] = np.array(ear_r_pil)

    ear_l_pil = Image.fromarray(np.zeros((H, W, 4), dtype=np.uint8), mode="RGBA")
    ear_l_arr = np.array(ear_l_pil)
    ear_l_mask = make_ellipse_mask(W, H, (426, 214, 455, 246), feather_1x=0.6)
    ear_l_arr[:, :, 0] = 252
    ear_l_arr[:, :, 1] = 222
    ear_l_arr[:, :, 2] = 205
    ear_l_arr[:, :, 3] = np.round(ear_l_mask * 255.0).astype(np.uint8)
    ear_l_pil = Image.fromarray(ear_l_arr, mode="RGBA")
    ed_l = ImageDraw.Draw(ear_l_pil)
    ed_l.arc([432 * s, 215 * s, 455 * s, 245 * s], start=280, end=75, fill=(98, 56, 48, 235), width=max(2, int(1.3 * s)))
    ed_l.ellipse([439 * s, 223 * s, 451 * s, 239 * s], fill=(238, 184, 168, 210))
    parts["Ear_L"] = np.array(ear_l_pil)

    # Smooth symmetrical anime jawline & forehead silhouette for `Face_Base`:
    # Matches original chin (384, 285.2), jawline through (350, 270), (331, 248), (322, 218),
    # and extends forehead smoothly up to y=126 underneath bangs!
    jaw_pts_1x = [
        (384.0, 126.0),
        (418.0, 130.0), (441.0, 148.0), (449.0, 176.0), (448.5, 206.0),
        (445.0, 228.0), (438.5, 247.0), (427.0, 263.0), (409.0, 276.0),
        (393.0, 283.8), (384.0, 285.5), (375.0, 283.8),
        (359.0, 276.0), (341.0, 263.0), (329.5, 247.0), (323.0, 228.0),
        (319.5, 206.0), (319.0, 176.0), (327.0, 148.0), (350.0, 130.0),
    ]
    # Upsample jawline polygon with Catmull-Rom spline so curve at 4x (3072x5504) is silky smooth!
    pts_arr = np.array(jaw_pts_1x, dtype=np.float64)
    n_pts = len(pts_arr)
    smooth_jaw: list[tuple[float, float]] = []
    for i in range(n_pts):
        p0 = pts_arr[(i - 1) % n_pts]
        p1 = pts_arr[i]
        p2 = pts_arr[(i + 1) % n_pts]
        p3 = pts_arr[(i + 2) % n_pts]
        for t in np.linspace(0.0, 1.0, 12, endpoint=False):
            t2, t3 = t * t, t * t * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            smooth_jaw.append((float(pt[0]), float(pt[1])))

    face_fill_pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face_fill_pil)
    scaled_jaw = [(x * s, y * s) for x, y in smooth_jaw]
    # Base porcelain-peach skin matching sampled median (255, 234, 217)
    fdraw.polygon(scaled_jaw, fill=(255, 234, 217, 255))

    face_arr = np.array(face_fill_pil, dtype=np.float32)
    # Add subtle porcelain vertical & cheek edge shading matching original anime studio lighting:
    # Slightly warmer/rosier toward outer cheeks & forehead top
    dist_cx = np.abs(x1x - 384.0) / 65.0
    forehead_shade = np.clip((172.0 - y1x) / 38.0, 0.0, 1.0) * 0.45
    edge_warmth = np.clip(dist_cx ** 2.2, 0.0, 1.0) * 0.35 + forehead_shade
    face_arr[:, :, 0] = 255.0 - edge_warmth * 3.0
    face_arr[:, :, 1] = 234.0 - edge_warmth * 16.0
    face_arr[:, :, 2] = 217.0 - edge_warmth * 20.0

    # Draw crisp dark-brown anime jawline contour along lower jaw (y1x > 195)
    jaw_line_pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    jdraw = ImageDraw.Draw(jaw_line_pil)
    lower_arc = [(x * s, y * s) for x, y in smooth_jaw if y >= 198.0]
    # Split or order along bottom: in smooth_jaw, index 4..16 goes clockwise from right temple (448.5, 206) -> chin -> left temple (319.5, 206)!
    jaw_arc_ordered = [(x * s, y * s) for x, y in smooth_jaw[3 * 12 : 17 * 12 + 1]]
    jdraw.line(jaw_arc_ordered, fill=(92, 50, 44, 240), width=max(3, int(1.45 * s)), joint="curve")
    jaw_line_pil = jaw_line_pil.filter(ImageFilter.GaussianBlur(radius=0.45 * s))
    jl_arr = np.array(jaw_line_pil, dtype=np.float32)

    # Composite jawline contour onto `face_arr` clipped to dilated face mask
    fa = face_arr[:, :, 3:4] / 255.0
    la = (jl_arr[:, :, 3:4] / 255.0) * np.clip(fa * 1.2, 0.0, 1.0)
    face_rgb_out = face_arr[:, :, :3] * (1.0 - la) + jl_arr[:, :, :3] * la
    face_out = np.zeros((H, W, 4), dtype=np.uint8)
    face_out[:, :, :3] = np.round(np.clip(face_rgb_out, 0.0, 255.0)).astype(np.uint8)
    face_out[:, :, 3] = np.round(face_arr[:, :, 3]).astype(np.uint8)
    face_out[face_out[:, :, 3] == 0, :3] = 0
    parts["Face_Base"] = face_out

    # Soft Bangs Shadow on Forehead (`Face_Bangs_Shadow`, multiply mode)
    bang_sh_mask = make_poly_mask(
        W, H,
        [(324, 145), (444, 145), (446, 198), (416, 184), (398, 201), (362, 202), (344, 186), (322, 198)],
        feather_1x=2.8,
    ) * (face_arr[:, :, 3] / 255.0)
    bang_sh_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    bang_sh_rgba[:, :, 0] = 242
    bang_sh_rgba[:, :, 1] = 212
    bang_sh_rgba[:, :, 2] = 205
    bang_sh_rgba[:, :, 3] = np.round(bang_sh_mask * 150.0).astype(np.uint8)
    bang_sh_rgba[bang_sh_rgba[:, :, 3] == 0, :3] = 0
    parts["Face_Bangs_Shadow"] = bang_sh_rgba

    # =========================================================================
    # 7. HAIR SEPARATION (Connected-Component from Crown preserves every fine bang tip
    #    while cleanly excluding floating eyebrows, eyes, nose, and mouth!)
    # =========================================================================
    in_head_box = (y1x >= 68) & (y1x <= 304) & (alpha_f > 0.04)
    is_skin_bright = (R > 186) & (G > 142) & ((R - B) > 12) & (y1x > 146)
    is_eye_white = (y1x > 194) & (y1x < 230) & (x1x > 322) & (x1x < 446) & (R > 200) & (G > 200) & (B > 205)
    # Exclude central eye/mouth zone while allowing bang tips down to y=203 and inner cheek locks outside [337..431]
    in_eye_or_mouth = (
        ((x1x >= 337.0) & (x1x <= 431.0) & (y1x >= 203.5) & (y1x <= 286.0))
        | ((x1x >= 321.0) & (x1x <= 447.0) & (y1x >= 194.5) & (y1x <= 230.0) & (x1x > 336.5) & (x1x < 431.5))
        | ((y1x >= 297) & is_collar_navy)
        | ((x1x > 351) & (x1x < 417) & (y1x > 274))
    )
    hair_candidates = in_head_box & (~in_eye_or_mouth) & (~is_skin_bright) & (~is_eye_white)

    # Keep ONLY components connected to the upper hair crown (y1x < 162)!
    # This automatically preserves every delicate bang strand crossing near the eyebrows
    # while rejecting floating eyebrow strokes & jawline segments!
    hair_lbl, _ = ndimage.label(hair_candidates)
    crown_labels = set(np.unique(hair_lbl[y1x[:, 0] < 162, :]))
    crown_labels.discard(0)
    hair_all_mask = np.isin(hair_lbl, list(crown_labels))
    # Also strip thin lower jawline only inside face height (y in 242..276), preserving inward hair tips beside neck (y >= 276)!
    hair_all_mask &= ~((x1x > 336.0) & (x1x < 432.0) & (y1x > 242.0) & (y1x < 276.5))
    hair_all_f = ndimage.gaussian_filter(hair_all_mask.astype(np.float32), sigma=0.85) * alpha_f

    # 7A. Signature Saki Side Hair Tuft (`Hair_Tuft_L`, sticking out at viewer-right x=460..520, y=135..170)
    tuft_zone = make_poly_mask(
        W, H,
        [(452, 132), (478, 134), (522, 156), (522, 169), (476, 168), (455, 158)],
        feather_1x=0.8,
    )
    tuft_f = hair_all_f * tuft_zone
    tuft_rgba = apply_mask_rgba(base_rgba, tuft_f)
    # Extend root of tuft inward into side hair so bobbing the tuft never detaches!
    tuft_root_ext = make_ellipse_mask(W, H, (440, 136, 472, 163), feather_1x=1.2)
    tuft_rgba = extend_solid_underpaint(tuft_rgba, tuft_root_ext, fill_rgb=(98, 64, 57))
    parts["Hair_Tuft_L"] = tuft_rgba

    # 7B. Front Bangs split into 3 overlapping locks so each strand sways independently:
    # - `Hair_Front_Center`: x=350..412, y=95..203
    bang_center_zone = make_poly_mask(
        W, H,
        [(366, 92), (402, 92), (413, 148), (404, 198), (350, 203), (353, 148)],
        feather_1x=1.0,
    )
    parts["Hair_Front_Center"] = apply_mask_rgba(base_rgba, hair_all_f * bang_center_zone)

    # - `Hair_Front_R` (viewer-left bangs sweeping toward right eyebrow): x=312..365, y=95..198
    bang_r_zone = make_poly_mask(
        W, H,
        [(334, 92), (372, 92), (362, 155), (345, 196), (313, 196), (316, 135)],
        feather_1x=1.0,
    )
    bang_r_rgba = apply_mask_rgba(base_rgba, hair_all_f * bang_r_zone)
    bang_r_ext = make_poly_mask(W, H, [(352, 100), (374, 100), (366, 165), (350, 165)], feather_1x=1.2)
    bang_r_rgba = extend_solid_underpaint(bang_r_rgba, bang_r_ext * hair_all_f, fill_rgb=(96, 63, 56))
    parts["Hair_Front_R"] = bang_r_rgba

    # - `Hair_Front_L` (viewer-right bangs sweeping toward left eyebrow): x=402..456, y=95..198
    bang_l_zone = make_poly_mask(
        W, H,
        [(396, 92), (434, 92), (452, 135), (455, 196), (423, 196), (406, 155)],
        feather_1x=1.0,
    )
    bang_l_rgba = apply_mask_rgba(base_rgba, hair_all_f * bang_l_zone)
    bang_l_ext = make_poly_mask(W, H, [(394, 100), (416, 100), (418, 165), (402, 165)], feather_1x=1.2)
    bang_l_rgba = extend_solid_underpaint(bang_l_rgba, bang_l_ext * hair_all_f, fill_rgb=(96, 63, 56))
    parts["Hair_Front_L"] = bang_l_rgba

    # 7C. Inner Cheek Framing Locks (`Hair_Side_Inner_R` & `Hair_Side_Inner_L`)
    inner_r_zone = make_poly_mask(
        W, H,
        [(306, 150), (326, 150), (336, 205), (337, 245), (318, 245), (308, 205)],
        feather_1x=0.8,
    )
    parts["Hair_Side_Inner_R"] = apply_mask_rgba(base_rgba, hair_all_f * inner_r_zone)

    inner_l_zone = make_poly_mask(
        W, H,
        [(442, 150), (462, 150), (460, 205), (450, 245), (431, 245), (432, 205)],
        feather_1x=0.8,
    )
    parts["Hair_Side_Inner_L"] = apply_mask_rgba(base_rgba, hair_all_f * inner_l_zone)

    # 7D. Outer Bob Side Hair (`Hair_Side_Outer_R` & `Hair_Side_Outer_L`) + Crown Top
    # Covers entire rounded bob silhouette on left and right + seamless crown bridge at top!
    crown_and_side_r = make_poly_mask(
        W, H,
        [(270, 70), (392, 70), (392, 118), (332, 138), (322, 220), (355, 298), (270, 298)],
        feather_1x=1.2,
    )
    parts["Hair_Side_Outer_R"] = apply_mask_rgba(base_rgba, hair_all_f * crown_and_side_r * (1.0 - 0.85 * tuft_zone))

    crown_and_side_l = make_poly_mask(
        W, H,
        [(376, 70), (498, 70), (498, 298), (413, 298), (446, 220), (436, 138), (376, 118)],
        feather_1x=1.2,
    )
    # Remove protruding tip of tuft from Outer_L so Tuft_L moves freely without ghost copy behind it!
    no_tuft_tip = 1.0 - make_poly_mask(W, H, [(472, 136), (524, 150), (524, 172), (474, 168)], feather_1x=0.8)
    parts["Hair_Side_Outer_L"] = apply_mask_rgba(base_rgba, hair_all_f * crown_and_side_l * no_tuft_tip)

    # 7E. Hair Angel Highlight Ring (`Hair_Highlight_Ring`, `add` Linear Dodge blend mode!)
    # Extract luminous highlight band across y=112..148 and enhance into an independent shimmer layer!
    in_hl_band = (y1x >= 110) & (y1x <= 150) & (x1x >= 305) & (x1x <= 463) & hair_all_mask
    hl_strength = np.clip((R - 102.0) / 58.0, 0.0, 1.0) * in_hl_band.astype(np.float32)
    hl_strength = ndimage.gaussian_filter(hl_strength, sigma=1.1 * s)
    hl_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    hl_rgba[:, :, 0] = 185
    hl_rgba[:, :, 1] = 135
    hl_rgba[:, :, 2] = 118
    hl_rgba[:, :, 3] = np.round(np.clip(hl_strength * 145.0, 0.0, 255.0)).astype(np.uint8)
    hl_rgba[hl_rgba[:, :, 3] == 0, :3] = 0
    parts["Hair_Highlight_Ring"] = hl_rgba

    # 7F. Solid Filled Back Hair (`Hair_Back`) — completely fills behind head & neck so 45-deg head turns NEVER show holes!
    back_dome = make_ellipse_mask(W, H, (284, 74, 484, 299), feather_1x=0.9)
    # Combine original outer lower bob silhouette with solid dark-brown interior behind face/neck
    lower_bob_sil = hair_all_f * np.clip((y1x - 180.0) / 30.0, 0.0, 1.0)
    back_mask = np.clip(np.maximum(back_dome * 0.98, lower_bob_sil), 0.0, 1.0) * no_tuft_tip

    back_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    # Rich dark cocoa-brown inner hair gradient (crown slightly warmer, behind-neck deep shadow)
    t_bh = np.clip((y1x - 80.0) / 210.0, 0.0, 1.0)
    bhr = 86.0 * (1.0 - t_bh) + 62.0 * t_bh
    bhg = 55.0 * (1.0 - t_bh) + 37.0 * t_bh
    bhb = 50.0 * (1.0 - t_bh) + 34.0 * t_bh
    back_synth = np.stack([bhr, bhg, bhb], axis=2)
    # Keep original crisp hair tips at outer edges where hair_all_f > 0.5 and y > 235
    keep_tips = ndimage.gaussian_filter(((hair_all_f > 0.5) & (y1x > 235)).astype(np.float32), sigma=1.5 * s)[:, :, None]
    back_rgb = back_synth * (1.0 - keep_tips) + rgb * keep_tips
    back_rgba[:, :, :3] = np.round(np.clip(back_rgb, 0.0, 255.0)).astype(np.uint8)
    back_rgba[:, :, 3] = np.round(back_mask * 255.0).astype(np.uint8)
    back_rgba[back_rgba[:, :, 3] == 0, :3] = 0
    parts["Hair_Back"] = back_rgba

    return parts
