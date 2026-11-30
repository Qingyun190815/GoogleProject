"""Source-preserving parts for the V3 illustration, in 768 x 1376 layout space.

These masks belong to saki_v3_base.png. They intentionally do not reuse the
absolute landmarks from V2. Work at native size; the builder scales cropped
parts for the PSD, so a large output canvas does not multiply working memory.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


def polygon(shape, points, feather=0.0):
    h, w = shape[:2]
    im = Image.new("L", (w, h))
    ImageDraw.Draw(im).polygon(points, fill=255)
    if feather:
        im = im.filter(ImageFilter.GaussianBlur(feather))
    return np.array(im, dtype=np.float32) / 255.0


def ellipse(shape, box):
    h, w = shape[:2]
    im = Image.new("L", (w, h))
    ImageDraw.Draw(im).ellipse(box, fill=255)
    return np.array(im, dtype=np.float32) / 255.0


def masked(base, mask):
    out = base.copy()
    out[..., 3] = np.rint(base[..., 3].astype(np.float32) * np.clip(mask, 0, 1)).astype(np.uint8)
    out[out[..., 3] == 0, :3] = 0
    return out


def underpaint(part, mask, color):
    """Add hidden overlap behind a part; preserve every existing source pixel."""
    bg = np.zeros_like(part)
    bg[..., :3] = color
    bg[..., 3] = np.rint(np.clip(mask, 0, 1) * 255).astype(np.uint8)
    out = np.array(Image.alpha_composite(Image.fromarray(bg), Image.fromarray(part)))
    out[out[..., 3] == 0, :3] = 0
    return out


def _v3_hair_parts(base):
    """Extract the V3 fringe along its actual tips, not eye-sized cut-outs.

    A forehead eyebrow crossing a brown strand is repaired by interpolation
    along that strand.  Its skin-backed portion is rejected by the hair matte;
    there are consequently no rectangular holes where eyebrows used to be.
    """
    h, w = base.shape[:2]
    y, x = np.mgrid[:h, :w]
    hair_source = base.copy()
    source_rgb = base[..., :3].astype(np.float32)
    # Seven-pixel vertical interpolation removes thin horizontal baked brows
    # while retaining the nearly vertical cel strand boundaries underneath.
    vertical_median = ndimage.median_filter(source_rgb[148:187, 301:466], size=(7, 1, 1))
    source_roi = source_rgb[148:187, 301:466]
    darkening = np.mean(vertical_median-source_roi, axis=2)
    brow_roi = (darkening > 9.0)
    # Limit the repair to the original eyebrow/eyelid region. The eye lash at
    # y >= 185 is never used to synthesize the upper hair.
    ry, rx = np.mgrid[148:187, 301:466]
    brow_roi &= (ry >= 153) & (ry <= 183)
    repaired = hair_source[148:187, 301:466, :3]
    repaired[brow_roi] = np.rint(vertical_median[brow_roi]).astype(np.uint8)
    r, g, b = hair_source[..., :3].astype(np.int16).transpose(2, 0, 1)

    # Each polygon follows a source strand's tip. Colour rejects the little
    # intervening skin wedges; spatial bounds exclude eyes and their creases.
    fringe_shapes = [
        [(309,131),(324,132),(327,161),(328,181),(329,193),
         (325,187),(320,174),(316,155)],
        [(327,120),(351,121),(350,146),(347,166),(346,182),
         (343,182),(337,171),(333,154)],
        [(349,116),(364,122),(363,154),(362,178),(366,190),
         (361,186),(356,171),(353,150)],
        [(360,94),(398,94),(411,129),(404,167),(398,188),
         (392,211),(386,205),(376,195),(368,181),(362,148)],
        [(400,118),(413,121),(410,155),(408,180),(403,193),
         (398,200),(401,178)],
        [(412,123),(430,124),(430,148),(429,166),(426,183),
         (424,187),(418,180),(414,157)],
        [(430,126),(441,125),(446,148),(443,175),(440,188),
         (438,193),(434,179),(432,157)],
    ]
    allowed = (y <= 143)
    for points in fringe_shapes:
        allowed |= polygon(base.shape, points) > 0

    # Source-preserving side silhouettes extend to the choppy nape tips.
    left_side = polygon(base.shape, [
        (228,45),(320,45),(319,150),(317,180),(319,210),
        (324,234),(333,256),(352,279),(358,301),(337,289),
        (326,273),(320,264),(314,254),(302,258),(293,246),
        (283,257),(269,242),(257,212),(228,205)
    ]) > 0
    right_side = polygon(base.shape, [
        (447,45),(501,45),(501,304),(409,304),(416,279),
        (433,259),(444,238),(448,214),(445,194),(443,171),
        (444,146)
    ]) > 0
    allowed |= left_side | right_side
    # Ears are native facial parts, not small dark islands of the hair.
    ear_r = polygon(base.shape, [(299,213),(306,215),(312,224),
                                 (321,232),(326,243),(320,246),
                                 (310,241),(302,232)]) > 0
    ear_l = polygon(base.shape, [(768-px,py) for px,py in
                                 [(299,213),(306,215),(312,224),
                                  (321,232),(326,243),(320,246),
                                  (310,241),(302,232)]]) > 0
    allowed &= ~(ear_r | ear_l)

    # The muted pink hair band has little G-B separation, unlike warm skin.
    # This keeps its complete source artwork even when R exceeds 190.
    skin = (r > 200) & (g > 158) & (b > 128) & (g-b > 13)
    white = (r > 205) & (g > 202) & (b > 195)
    head = (base[...,3] > 16) & (y >= 47) & (y <= 303) & (x >= 228) & (x <= 501)
    hair = head & allowed & ~skin & ~white
    # Keep the source antialiasing of the continuous crown highlight. It is
    # fully inside the source silhouette and never belongs to facial skin.
    hair |= head & (y < 138)

    front = masked(hair_source, hair)
    parts = {}
    # Back continuation is intentionally compact and hidden behind the face.
    # All visible extracted hair stays in front parts, avoiding old eye/brow
    # pixels reappearing from a duplicate back-layer image.
    back_mask = ellipse(base.shape, (281,59,488,265))
    nape_fill_r = polygon(base.shape, [(294,207),(324,212),(351,245),
                                       (371,278),(359,289),(342,283),
                                       (326,270),(309,248)])
    nape_fill_l = polygon(base.shape, [(768-px,py) for px,py in
                                       [(294,207),(324,212),(351,245),
                                        (371,278),(359,289),(342,283),
                                        (326,270),(309,248)]])
    # Continue the hidden side mass up to the original source silhouette, so
    # the freshly reconstructed jaw cannot reveal a white triangular gap.
    back_mask = np.maximum(back_mask, np.maximum(nape_fill_r,nape_fill_l)*head)
    back = np.zeros_like(base)
    back[..., :3] = (103,70,66)
    back[..., 3] = np.rint(back_mask*255).astype(np.uint8)
    nape = hair & (y >= 218) & ((x < 330) | (x > 438))
    back = np.array(Image.alpha_composite(Image.fromarray(back), Image.fromarray(masked(hair_source,nape))))
    back[back[...,3] == 0,:3] = 0
    # Nape strands sit behind the jaw. Keeping these in the foreground side
    # hair would hide the reference-matched cheek contour when it is widened.
    lower_nape = masked(front, y >= 238)
    back = np.array(Image.alpha_composite(Image.fromarray(back), Image.fromarray(lower_nape)))
    parts["Hair_Back"] = back
    front = masked(front, y < 238)

    tuft = polygon(base.shape, [(228,203),(239,163),(288,122),
                                (308,123),(295,154),(263,181)])
    parts["Hair_Tuft_R"] = masked(front, tuft)
    remaining = 1-tuft
    center = (x >= 361) & (x <= 409)
    # Nape tips belong to the side hair, not distant islands on a fringe layer.
    side_r = (x < 319) | ((y > 218) & (x < 384))
    side_l = (x > 450) | ((y > 218) & (x >= 384))
    parts["Hair_Side_Outer_R"] = masked(front, remaining*side_r)
    parts["Hair_Side_Outer_L"] = masked(front, remaining*side_l)
    parts["Hair_Front_R"] = masked(front, remaining*~side_r*~side_l*(x <= 362))
    parts["Hair_Front_L"] = masked(front, remaining*~side_r*~side_l*(x >= 408))
    parts["Hair_Front_Center"] = masked(front, remaining*center*~side_r*~side_l)
    return parts


def separate_v3_body_parts(base: np.ndarray) -> dict[str, np.ndarray]:
    if base.shape != (1376, 768, 4):
        raise ValueError("V3 masks require normalized 768 x 1376 RGBA art")
    h, w = base.shape[:2]
    y, x = np.mgrid[:h, :w]
    rgb = base[..., :3].astype(np.int16)
    r, g, b = rgb.transpose(2, 0, 1)
    a = base[..., 3] > 16
    p = {}
    skin = (r > 160) & (r - b > 20) & (g > 100)

    # One-pixel shared source overlap at joints prevents a transparent cut seam.
    for side, half in (("R", x < 384), ("L", x >= 384)):
        leg = a & half & (x > 260) & (x < 505) & (y >= 788)
        shoe = leg & (y >= 1258) & ((r - b > 10) | (y > 1292))
        shoe = ndimage.binary_fill_holes(shoe)
        p[f"Shoe_{side}"] = masked(base, shoe)
        sock = leg & (y >= 1027) & (y <= 1295) & ~shoe & (r < 125) & (g < 125)
        sock = ndimage.binary_fill_holes(sock)
        sock_part = masked(base, sock)
        offset = 0 if side == "R" else 124
        p[f"Sock_{side}"] = underpaint(sock_part, ellipse(base.shape, (300 + offset, 1254, 348 + offset, 1288)), (58, 57, 60))
        thigh = leg & (y <= 1046) & (skin | ((r < 155) & (y > 814))) & ~sock
        part = masked(base, thigh)
        top_box = (282, 766, 369, 816) if side == "R" else (399, 766, 486, 816)
        part = underpaint(part, polygon(base.shape, [(top_box[0], top_box[1]), (top_box[2], top_box[1]), (top_box[2], top_box[3]), (top_box[0], top_box[3])]), (220, 174, 151))
        bottom_box = (291, 1027, 353, 1060) if side == "R" else (415, 1027, 477, 1060)
        p[f"Thigh_Bare_{side}"] = underpaint(part, ellipse(base.shape, bottom_box), (251, 214, 193))

    # Material-based hem preserves the original pleats and both white stripes.
    skirt = a & (y >= 627) & (y <= 814) & (x >= 233) & (x <= 534) & ~skin
    skirt = ndimage.binary_fill_holes(skirt)
    labels, _ = ndimage.label(skirt)
    skirt_ids = np.unique(labels[(y > 650) & (y < 770) & (x > 320) & (x < 450)])
    skirt = np.isin(labels, skirt_ids[skirt_ids != 0])
    waist = polygon(base.shape, [(276, 615), (490, 615), (494, 653), (272, 653)])
    skirt_part = underpaint(masked(base, skirt), waist, (73, 82, 114))
    p["Skirt_Panel_R"] = masked(skirt_part, x <= 335)
    p["Skirt_Center"] = masked(skirt_part, (x >= 334) & (x <= 435))
    p["Skirt_Panel_L"] = masked(skirt_part, x >= 434)

    sleeve_r = polygon(base.shape, [(279, 333), (300, 344), (305, 411), (302, 488), (231, 467), (244, 429)])
    sleeve_l = np.fliplr(sleeve_r)
    hem_r = 466 + (x - 234) * 22 / 68
    hem_l = 466 + (534 - x) * 22 / 68
    for side, zone, hem, half in (("R", sleeve_r, hem_r, x < 384), ("L", sleeve_l, hem_l, x >= 384)):
        sleeve = masked(base, zone * (y <= hem + 1) * a)
        shoulder_box = (282, 347, 310, 403) if side == "R" else (458, 347, 486, 403)
        p[f"Sleeve_Short_{side}"] = underpaint(sleeve, ellipse(base.shape, shoulder_box), (241, 237, 241))
        inner_r = 303 - np.clip(y - 500, 0, 300) * 0.22
        arm_zone = a & half & (y >= hem) & (y < 806) & ((x < inner_r) | (x > 768 - inner_r))
        arm_zone &= skin | (r < 150)
        # The colour selection includes outlines only when adjacent to skin.
        near_skin = ndimage.binary_dilation(skin & arm_zone, iterations=2)
        arm_zone &= near_skin
        wrist = 710 + ((x - 196) if side == "R" else (572 - x)) * 0.22
        elbow = 566 + ((x - 242) if side == "R" else (526 - x)) * 0.30
        hand = masked(base, arm_zone & (y >= wrist - 1))
        cap = (196, 697, 225, 727) if side == "R" else (543, 697, 572, 727)
        p[f"Hand_{side}"] = underpaint(hand, ellipse(base.shape, cap), (251, 214, 193))
        lower = masked(base, arm_zone & (y >= elbow - 1) & (y <= wrist + 1))
        elbow_cap = (229, 555, 271, 583) if side == "R" else (497, 555, 539, 583)
        p[f"Arm_Lower_{side}"] = underpaint(lower, ellipse(base.shape, elbow_cap), (251, 214, 193))
        upper = masked(base, arm_zone & (y <= elbow + 1))
        shoulder_cap = (253, 458, 296, 493) if side == "R" else (472, 458, 515, 493)
        p[f"Arm_Upper_{side}"] = underpaint(upper, ellipse(base.shape, shoulder_cap), (220, 173, 149))

    # Collar includes the source stripes and their outline, but no exposed skin.
    collar_zone = polygon(base.shape, [(353, 301), (414, 301), (490, 335), (455, 375), (385, 417), (312, 375), (278, 336)]) > 0
    navy = collar_zone & a & (b - r > 7) & (r < 155)
    collar = collar_zone & ndimage.binary_dilation(navy, iterations=3) & ~skin
    red = (r - g > 26) & (r - b > 18) & (r < 220)
    scarf_zone = (y > 348) & (y < 607) & (x > 297) & (x < 472)
    scarf_zone &= (y < 432) | ((x > 332) & (x < 434))
    scarf = red & scarf_zone & a
    scarf = ndimage.binary_fill_holes(scarf)
    scarf = ndimage.binary_dilation(scarf, iterations=1) & scarf_zone & a & ~collar
    p["Sailor_Collar"] = masked(base, collar)
    knot = polygon(base.shape, [(370, 414), (396, 414), (398, 421), (391, 432), (376, 432), (370, 421)]) > 0
    p["Scarf_Knot"] = masked(base, scarf & knot)
    p["Scarf_Loop"] = masked(base, scarf & (y <= 422) & ~knot)
    for side, half in (("R", x <= 385), ("L", x >= 383)):
        part = masked(base, scarf & (y >= 422) & half & ~knot)
        root = polygon(base.shape, [(376 if side == "R" else 383, 424), (385 if side == "R" else 392, 424), (385 if side == "R" else 392, 442), (376 if side == "R" else 383, 442)])
        p[f"Scarf_Tail_{side}"] = underpaint(part, root, (151, 61, 65))

    torso_zone = polygon(base.shape, [(298, 342), (350, 335), (418, 335), (470, 342), (466, 483), (471, 533), (499, 634), (437, 641), (332, 641), (269, 634), (297, 533), (301, 483)])
    torso = masked(base, torso_zone * a * (y <= 645))
    # Extend a clean white blouse under moving scarf/collar without a red ghost.
    remove = ndimage.binary_dilation(collar | scarf, iterations=3) & (torso_zone > 0) & (y > 343)
    torso[remove, :3] = (241, 237, 241)
    p["Sailor_Blouse_Torso"] = torso
    neck_zone = polygon(base.shape, [(359, 265), (408, 265), (411, 310), (418, 344), (351, 344), (356, 310)])
    # The source chin edge is removed, rather than being baked into the neck.
    neck = masked(base, neck_zone * skin * (y >= 319))
    clean_neck = np.zeros_like(base)
    clean_neck[..., :3] = (252, 212, 190)
    clean_neck[..., 3] = np.rint(neck_zone * 255).astype(np.uint8)
    shadow = polygon(base.shape, [(357, 278), (410, 278), (410, 307), (400, 314), (385, 318), (371, 314), (357, 306)], feather=0.7)
    clean_neck[..., :3] = np.rint(clean_neck[..., :3] * (1 - shadow[..., None]) + np.array([210, 155, 132]) * shadow[..., None]).astype(np.uint8)
    neck = np.array(Image.alpha_composite(Image.fromarray(clean_neck), Image.fromarray(neck)))
    p["Neck_Skin"] = neck

    p.update(_v3_hair_parts(base))
    return p
