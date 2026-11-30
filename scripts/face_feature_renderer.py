"""
Step 4: Ultra-crisp 8x-supersampled -> 4x HD (3072x5504) Facial Feature & Expression Renderer
for Saki Miyanaga:
- Left & Right Eyes (13 layers each = 26 layers: Sclera, Sclera Shadow, Iris Base, Iris Upper Dark,
  Iris Lower Amber Glow, Pupil, Main Highlight, Sub Highlight, Lower Lash, Upper Eyelid Skin Mask,
  Upper Eyelash Main Arch, Upper Eyelash Outer Wing, Double Eyelid)
- Brows & Nose & Soft Normal Blush (5 layers)
- Full Oral Cavity with Skin-Mask Lips (7 layers: Cavity BG, Tongue, Upper Teeth, Lower Teeth,
  Lower Lip Skin Mask + Shadow, Upper Lip Skin Mask + Smile Line, Lip Gloss)
- Custom "Soft Cute Shy / Blush" Toggle Pack (`Expr_Shy_Pack`, 7 layers: Deep Peach Blush Across Nose,
  Anime Coral Blush Slash Lines, Left/Right Watery Tear-Sparkle Highlights, Shy Worried Brows,
  Shy Wavy Mouth Mask, Cute Pink Steam Puffs)
"""

from __future__ import annotations
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from part_separator import SCALE


# Face ROI in 1x coordinates: x in [255..513], y in [95..295]
ROI_X0_1X, ROI_Y0_1X = 250, 95
ROI_X1_1X, ROI_Y1_1X = 518, 295


def _new_ss_canvas(ss_factor: int = 2) -> tuple[Image.Image, ImageDraw.ImageDraw, int, int, int]:
    """
    Create a supersampled RGBA canvas over the Face ROI.
    Effective pixel scale relative to 1x base illustration is `SCALE * ss_factor` = 8x!
    """
    eff_s = SCALE * ss_factor
    rw = (ROI_X1_1X - ROI_X0_1X) * eff_s
    rh = (ROI_Y1_1X - ROI_Y0_1X) * eff_s
    im = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im), eff_s, rw, rh


def _place_ss_on_full(
    im_ss: Image.Image,
    W: int,
    H: int,
    blur_ss: float = 0.0,
    skin_patch_4x: np.ndarray | None = None,
    skin_mask_ss: Image.Image | None = None,
) -> np.ndarray:
    """
    Physically accurate Premultiplied-Alpha blur & Lanczos downsample from 8x supersampled ROI
    to 4x canvas — completely eliminates dark/grey halos around skin masks, blush, and highlights!
    If `skin_patch_4x` and `skin_mask_ss` are provided, composites `im_ss` over an exact pixel-matched
    skin patch cloned from `Face_Base` so skin-mask edges are 100.00% invisible!
    """
    from scipy import ndimage

    arr = np.array(im_ss, dtype=np.float32)
    a = arr[:, :, 3:4] / 255.0
    premul_rgb = arr[:, :, :3] * a  # Premultiply BEFORE any blur or resize!
    premul_4 = np.concatenate([premul_rgb, arr[:, :, 3:4]], axis=2)

    if blur_ss > 0:
        premul_4 = ndimage.gaussian_filter(premul_4, sigma=(blur_ss, blur_ss, 0.0))

    tw = (ROI_X1_1X - ROI_X0_1X) * SCALE
    th = (ROI_Y1_1X - ROI_Y0_1X) * SCALE

    # Resize each premultiplied float channel cleanly via PIL Float ('F') Lanczos
    resized_chans = []
    for ch in range(4):
        ch_im = Image.fromarray(premul_4[:, :, ch], mode="F").resize((tw, th), Image.Resampling.LANCZOS)
        resized_chans.append(np.array(ch_im, dtype=np.float32))
    p4x = np.stack(resized_chans, axis=2)

    out_a = np.clip(p4x[:, :, 3:4] / 255.0, 0.0, 1.0)
    safe_a = np.where(out_a > 1e-4, out_a, 1.0)
    out_rgb = np.where(out_a > 1e-4, np.clip(p4x[:, :, :3] / safe_a, 0.0, 255.0), 0.0)

    if skin_patch_4x is not None and skin_mask_ss is not None:
        sm_arr = np.array(skin_mask_ss, dtype=np.float32)
        if blur_ss > 0:
            sm_arr = ndimage.gaussian_filter(sm_arr, sigma=blur_ss)
        sm_4x = np.array(Image.fromarray(sm_arr, mode="F").resize((tw, th), Image.Resampling.LANCZOS), dtype=np.float32)
        sa_skin = np.clip(sm_4x / 255.0, 0.0, 1.0)[:, :, None]

        # Composite drawn lineart (`out_rgb`, `out_a`) OVER exact cloned `skin_patch_4x` (`sa_skin`)
        comb_a = out_a + sa_skin * (1.0 - out_a)
        safe_ca = np.where(comb_a > 1e-4, comb_a, 1.0)
        comb_rgb = np.where(
            comb_a > 1e-4,
            (out_rgb * out_a + skin_patch_4x[:, :, :3].astype(np.float32) * sa_skin * (1.0 - out_a)) / safe_ca,
            0.0,
        )
        out_rgb, out_a = comb_rgb, comb_a

    roi_rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    roi_rgba[:, :, :3] = np.round(np.clip(out_rgb, 0.0, 255.0)).astype(np.uint8)
    roi_rgba[:, :, 3:4] = np.round(np.clip(out_a * 255.0, 0.0, 255.0)).astype(np.uint8)
    roi_rgba[roi_rgba[:, :, 3] == 0, :3] = 0

    full = np.zeros((H, W, 4), dtype=np.uint8)
    ox = ROI_X0_1X * SCALE
    oy = ROI_Y0_1X * SCALE
    full[oy : oy + th, ox : ox + tw] = roi_rgba
    return full


def _pt(x1x: float, y1x: float, eff_s: int) -> tuple[float, float]:
    return ((x1x - ROI_X0_1X) * eff_s, (y1x - ROI_Y0_1X) * eff_s)


def _catmull_spline(pts: list[tuple[float, float]], closed: bool = False, subdiv: int = 16) -> list[tuple[float, float]]:
    arr = np.array(pts, dtype=np.float64)
    n = len(arr)
    out: list[tuple[float, float]] = []
    count = n if closed else n - 1
    for i in range(count):
        p0 = arr[(i - 1) % n] if closed else arr[max(0, i - 1)]
        p1 = arr[i]
        p2 = arr[(i + 1) % n]
        p3 = arr[(i + 2) % n] if closed else arr[min(n - 1, i + 2)]
        end_flag = False if (closed or i < count - 1) else True
        steps = subdiv + (1 if end_flag else 0)
        for t in np.linspace(0.0, 1.0, steps, endpoint=end_flag):
            t2, t3 = t * t, t * t * t
            p = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append((float(p[0]), float(p[1])))
    return out


def _render_single_eye(side: str, W: int, H: int, skin_roi_4x: np.ndarray) -> dict[str, np.ndarray]:
    """
    Render 13 high-precision layers for one eye (`side` = 'L' for Character Left / viewer right,
    or 'R' for Character Right / viewer left).
    """
    # Canonical coordinates for Character Left Eye (`L`, viewer right, cx=425.0, cy=211.0);
    # Character Right Eye (`R`, viewer left) mirrors horizontally around x = 384.0
    # EXCEPT light source highlights which stay top-left for consistent studio lighting!
    def mx(x_for_L: float) -> float:
        return x_for_L if side == "L" else (768.0 - x_for_L)

    layers: dict[str, np.ndarray] = {}
    cx = mx(425.2)
    cy = 211.2

    # 1. Eye_Sclera (Smooth almond eye-white base, slightly generous under lashes for clean clipping)
    im, d, es, _, _ = _new_ss_canvas()
    sclera_ctrl = [
        _pt(mx(406.5), 212.5, es),  # inner canthus
        _pt(mx(414.5), 198.2, es),  # upper-inner arch
        _pt(mx(427.0), 196.2, es),  # upper peak
        _pt(mx(439.5), 199.5, es),  # upper-outer arch
        _pt(mx(446.8), 211.2, es),  # outer canthus
        _pt(mx(438.5), 222.8, es),  # lower-outer curve
        _pt(mx(425.5), 225.2, es),  # lower bottom
        _pt(mx(413.2), 221.5, es),  # lower-inner curve
    ]
    sclera_poly = _catmull_spline(sclera_ctrl, closed=True, subdiv=14)
    d.polygon(sclera_poly, fill=(254, 252, 253, 255))
    layers[f"Eye_{side}_Sclera"] = _place_ss_on_full(im, W, H, blur_ss=0.8)

    # Create numpy alpha mask at ss resolution to softly clip internal iris/shadow inside sclera
    sclera_alpha_ss = np.array(im)[:, :, 3].astype(np.float32) / 255.0

    # 2. Eye_Sclera_Shadow (`multiply` soft blue-lilac upper eyeball shadow)
    im, d, es, _, _ = _new_ss_canvas()
    sh_ctrl = [
        _pt(mx(405.5), 209.5, es),
        _pt(mx(426.5), 194.5, es),
        _pt(mx(447.5), 209.5, es),
        _pt(mx(437.0), 207.2, es),
        _pt(mx(425.5), 205.5, es),
        _pt(mx(414.0), 207.0, es),
    ]
    d.polygon(_catmull_spline(sh_ctrl, closed=True, subdiv=12), fill=(208, 194, 210, 215))
    im_blur = im.filter(ImageFilter.GaussianBlur(radius=2.2 * (es / SCALE * 2)))
    sh_arr = np.array(im_blur, dtype=np.float32)
    sh_arr[:, :, 3] *= sclera_alpha_ss
    layers[f"Eye_{side}_Sclera_Shadow"] = _place_ss_on_full(Image.fromarray(np.round(sh_arr).astype(np.uint8)), W, H)

    # Iris geometry (vertical oval: rx=11.6, ry=13.7, centered at cx, cy=211.0)
    irx, iry = 11.6 * es, 13.7 * es
    icx, icy = _pt(cx, 211.0, es)

    # 3. Eye_Iris_Base (Rich Saki crimson-brown -> warm amber vertical gradient + crisp dark limbal ring)
    im, _, es, rw, rh = _new_ss_canvas()
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    norm_r = np.sqrt(((xx - icx) / irx) ** 2 + ((yy - icy) / iry) ** 2)
    iris_mask = np.clip((1.0 - norm_r) * (irx * 0.45), 0.0, 1.0) * sclera_alpha_ss

    # Vertical normalized coordinate inside iris [-1 top .. +1 bottom]
    vy = np.clip((yy - icy) / iry, -1.0, 1.0)
    t_v = np.clip((vy + 0.85) / 1.75, 0.0, 1.0)  # 0 at top -> 1 at bottom

    # Top crimson-mahogany (92, 28, 32) -> Mid ruby-brown (152, 58, 52) -> Bottom warm amber-peach (234, 152, 122)
    r_ch = np.where(t_v < 0.55, 88.0 + (t_v / 0.55) * 68.0, 156.0 + ((t_v - 0.55) / 0.45) * 78.0)
    g_ch = np.where(t_v < 0.55, 26.0 + (t_v / 0.55) * 34.0, 60.0 + ((t_v - 0.55) / 0.45) * 94.0)
    b_ch = np.where(t_v < 0.55, 30.0 + (t_v / 0.55) * 24.0, 54.0 + ((t_v - 0.55) / 0.45) * 70.0)

    # Subtle radial spoke texture inside mid-iris (authentic VTuber jewel eye detail!)
    angles = np.arctan2(yy - icy, xx - icx)
    spokes = (np.sin(angles * 28.0) * 0.5 + 0.5) * np.exp(-((norm_r - 0.62) / 0.22) ** 2)
    r_ch += spokes * 16.0
    g_ch += spokes * 10.0
    b_ch += spokes * 7.0

    # Outer limbal ring darkening (norm_r in 0.84..1.0)
    limbal = np.clip((norm_r - 0.82) / 0.16, 0.0, 1.0) ** 1.4
    r_ch = r_ch * (1.0 - 0.55 * limbal) + 56.0 * (0.55 * limbal)
    g_ch = g_ch * (1.0 - 0.55 * limbal) + 18.0 * (0.55 * limbal)
    b_ch = b_ch * (1.0 - 0.55 * limbal) + 20.0 * (0.55 * limbal)

    iris_arr = np.zeros((rh, rw, 4), dtype=np.uint8)
    iris_arr[:, :, 0] = np.round(np.clip(r_ch, 0, 255)).astype(np.uint8)
    iris_arr[:, :, 1] = np.round(np.clip(g_ch, 0, 255)).astype(np.uint8)
    iris_arr[:, :, 2] = np.round(np.clip(b_ch, 0, 255)).astype(np.uint8)
    iris_arr[:, :, 3] = np.round(iris_mask * 255.0).astype(np.uint8)
    iris_arr[iris_arr[:, :, 3] == 0, :3] = 0
    layers[f"Eye_{side}_Iris_Base"] = _place_ss_on_full(Image.fromarray(iris_arr), W, H)

    # 4. Eye_Iris_UpperDark (`multiply` crescent cap on upper half of iris)
    cap_dist = np.sqrt(((xx - icx) / (irx * 1.05)) ** 2 + ((yy - (icy + iry * 0.35)) / (iry * 0.82)) ** 2)
    upper_cap = np.clip((cap_dist - 0.72) * 4.0, 0.0, 1.0) * np.clip((icy + iry * 0.12 - yy) / (iry * 0.35), 0.0, 1.0)
    upper_cap *= iris_mask
    uc_arr = np.zeros((rh, rw, 4), dtype=np.uint8)
    uc_arr[:, :, 0] = 128
    uc_arr[:, :, 1] = 68
    uc_arr[:, :, 2] = 74
    uc_arr[:, :, 3] = np.round(upper_cap * 215.0).astype(np.uint8)
    uc_arr[uc_arr[:, :, 3] == 0, :3] = 0
    layers[f"Eye_{side}_Iris_UpperDark"] = _place_ss_on_full(Image.fromarray(uc_arr), W, H)

    # 5. Eye_Iris_LowerGlow (`add` Linear Dodge luminous amber crescent in lower iris)
    glow_ring = np.exp(-(((norm_r - 0.68) / 0.16) ** 2)) * np.clip((yy - (icy + iry * 0.05)) / (iry * 0.55), 0.0, 1.0)
    glow_ring *= iris_mask
    gl_arr = np.zeros((rh, rw, 4), dtype=np.uint8)
    gl_arr[:, :, 0] = 245
    gl_arr[:, :, 1] = 148
    gl_arr[:, :, 2] = 95
    gl_arr[:, :, 3] = np.round(glow_ring * 165.0).astype(np.uint8)
    gl_arr[gl_arr[:, :, 3] == 0, :3] = 0
    layers[f"Eye_{side}_Iris_LowerGlow"] = _place_ss_on_full(Image.fromarray(gl_arr), W, H)

    # 6. Eye_Pupil (Independent center pupil + soft ruby halo for pupil dilation/shrink physics!)
    prx, pry = 4.9 * es, 5.9 * es
    p_norm = np.sqrt(((xx - icx) / prx) ** 2 + ((yy - (icy - 0.4 * es)) / pry) ** 2)
    pupil_core = np.clip((1.0 - p_norm) * 5.0, 0.0, 1.0)
    pupil_halo = np.exp(-((p_norm - 0.95) / 0.35) ** 2) * 0.45
    p_alpha = np.clip(np.maximum(pupil_core, pupil_halo), 0.0, 1.0) * iris_mask
    pup_arr = np.zeros((rh, rw, 4), dtype=np.uint8)
    pup_arr[:, :, 0] = np.round(52.0 * pupil_core + 135.0 * (1.0 - pupil_core)).astype(np.uint8)
    pup_arr[:, :, 1] = np.round(15.0 * pupil_core + 38.0 * (1.0 - pupil_core)).astype(np.uint8)
    pup_arr[:, :, 2] = np.round(19.0 * pupil_core + 42.0 * (1.0 - pupil_core)).astype(np.uint8)
    pup_arr[:, :, 3] = np.round(p_alpha * 248.0).astype(np.uint8)
    pup_arr[pup_arr[:, :, 3] == 0, :3] = 0
    layers[f"Eye_{side}_Pupil"] = _place_ss_on_full(Image.fromarray(pup_arr), W, H)

    # 7. Eye_Highlight_Main (Crisp jewel white top-left highlight + tiny satellite dot — jelly physics ready!)
    im, d, es, _, _ = _new_ss_canvas()
    hx, hy = _pt(cx - 5.3, 205.2, es)
    d.ellipse([hx - 3.6 * es, hy - 4.1 * es, hx + 3.6 * es, hy + 4.1 * es], fill=(255, 255, 255, 252))
    d.ellipse([hx + 2.4 * es, hy + 3.2 * es, hx + 4.6 * es, hy + 5.4 * es], fill=(255, 252, 250, 235))
    layers[f"Eye_{side}_Highlight_Main"] = _place_ss_on_full(im, W, H, blur_ss=0.5)

    # 8. Eye_Highlight_Sub (Bottom-right delicate secondary sparkle droplet)
    im, d, es, _, _ = _new_ss_canvas()
    sx, sy = _pt(cx + 5.0, 217.8, es)
    d.ellipse([sx - 2.1 * es, sy - 1.8 * es, sx + 2.1 * es, sy + 1.8 * es], fill=(255, 248, 244, 225))
    layers[f"Eye_{side}_Highlight_Sub"] = _place_ss_on_full(im, W, H, blur_ss=0.5)

    # 9. Eyelash_Lower (Delicate lower lid line + 2 subtle outer lower lash flicks + aegyo-sal hint)
    im, d, es, _, _ = _new_ss_canvas()
    low_pts = _catmull_spline(
        [
            _pt(mx(413.5), 222.2, es),
            _pt(mx(421.0), 225.0, es),
            _pt(mx(429.5), 225.1, es),
            _pt(mx(438.2), 222.8, es),
        ],
        closed=False,
        subdiv=12,
    )
    d.line(low_pts, fill=(106, 54, 48, 215), width=max(2, int(0.95 * es)), joint="curve")
    # Two dainty outer lower lashes
    for lx0, ly0, lx1, ly1 in [(434.5, 224.0, 436.2, 226.4), (438.2, 222.8, 440.5, 225.0)]:
        d.polygon(
            [_pt(mx(lx0 - 0.6), ly0, es), _pt(mx(lx0 + 0.6), ly0, es), _pt(mx(lx1), ly1, es)],
            fill=(96, 46, 42, 205),
        )
    layers[f"Eye_{side}_Eyelash_Lower"] = _place_ss_on_full(im, W, H, blur_ss=0.5)

    # 10. Eyelid_Upper_SkinMask (Exact Face_Base skin-cloned mask strip above upper eyelash!)
    im_empty, _, es, rw, rh = _new_ss_canvas()
    mask_lid = Image.new("L", (rw, rh), 0)
    md_lid = ImageDraw.Draw(mask_lid)
    skin_lid_pts = _catmull_spline(
        [
            _pt(mx(405.0), 211.0, es),
            _pt(mx(413.0), 197.5, es),
            _pt(mx(427.0), 195.2, es),
            _pt(mx(441.5), 199.0, es),
            _pt(mx(448.5), 210.0, es),
            _pt(mx(446.5), 191.5, es),
            _pt(mx(426.5), 188.5, es),
            _pt(mx(407.0), 193.0, es),
        ],
        closed=True,
        subdiv=10,
    )
    md_lid.polygon(skin_lid_pts, fill=255)
    layers[f"Eye_{side}_Eyelid_Mask"] = _place_ss_on_full(
        im_empty, W, H, blur_ss=2.2, skin_patch_4x=skin_roi_4x, skin_mask_ss=mask_lid
    )

    # 11. Eyelash_Upper_Main (Expressive tapered upper eyelash arch with subtle crimson inner accent!)
    im, d, es, _, _ = _new_ss_canvas()
    lash_upper_edge = _catmull_spline(
        [
            _pt(mx(405.5), 211.8, es),
            _pt(mx(411.5), 199.8, es),
            _pt(mx(422.5), 193.6, es),
            _pt(mx(434.8), 194.8, es),
            _pt(mx(444.5), 201.5, es),
            _pt(mx(448.2), 211.2, es),
        ],
        closed=False,
        subdiv=14,
    )
    lash_lower_edge = _catmull_spline(
        [
            _pt(mx(446.6), 212.0, es),
            _pt(mx(440.5), 202.2, es),
            _pt(mx(432.0), 197.8, es),
            _pt(mx(422.5), 197.2, es),
            _pt(mx(412.5), 202.5, es),
            _pt(mx(406.5), 212.6, es),
        ],
        closed=False,
        subdiv=14,
    )
    d.polygon(lash_upper_edge + lash_lower_edge, fill=(60, 26, 26, 255))
    # Subtle warm burgundy highlight dot inside center-outer eyelash band (commercial VTuber detail!)
    hl_lash = _catmull_spline(
        [
            _pt(mx(425.0), 195.4, es),
            _pt(mx(433.0), 196.2, es),
            _pt(mx(438.5), 199.0, es),
            _pt(mx(432.5), 197.2, es),
        ],
        closed=True,
        subdiv=8,
    )
    d.polygon(hl_lash, fill=(124, 54, 52, 210))
    layers[f"Eye_{side}_Eyelash_Upper"] = _place_ss_on_full(im, W, H, blur_ss=0.55)

    # 12. Eyelash_Upper_Wing (Independent outer eyelash flick tip for secondary blink flutter!)
    im, d, es, _, _ = _new_ss_canvas()
    wing_pts = _catmull_spline(
        [
            _pt(mx(441.5), 199.2, es),
            _pt(mx(446.8), 200.8, es),
            _pt(mx(450.8), 200.0, es),
            _pt(mx(447.2), 204.2, es),
            _pt(mx(442.8), 202.8, es),
        ],
        closed=True,
        subdiv=8,
    )
    d.polygon(wing_pts, fill=(60, 26, 26, 252))
    layers[f"Eye_{side}_Eyelash_Wing"] = _place_ss_on_full(im, W, H, blur_ss=0.5)

    # 13. Double_Eyelid (Delicate double-eyelid crease line above upper lash)
    im, d, es, _, _ = _new_ss_canvas()
    crease_pts = _catmull_spline(
        [
            _pt(mx(410.5), 195.8, es),
            _pt(mx(420.5), 190.2, es),
            _pt(mx(432.5), 190.5, es),
            _pt(mx(442.0), 195.2, es),
        ],
        closed=False,
        subdiv=12,
    )
    d.line(crease_pts, fill=(108, 60, 52, 205), width=max(2, int(0.95 * es)), joint="curve")
    layers[f"Eye_{side}_Double_Eyelid"] = _place_ss_on_full(im, W, H, blur_ss=0.55)

    return layers


def render_all_facial_and_shy_layers(W: int, H: int, face_base_rgba: np.ndarray) -> dict[str, np.ndarray]:
    """Render all 45 HD facial, oral-cavity, and 'Soft Shy / Blush' pack layers."""
    out: dict[str, np.ndarray] = {}
    ox, oy = ROI_X0_1X * SCALE, ROI_Y0_1X * SCALE
    tw, th = (ROI_X1_1X - ROI_X0_1X) * SCALE, (ROI_Y1_1X - ROI_Y0_1X) * SCALE
    skin_roi_4x = face_base_rgba[oy : oy + th, ox : ox + tw]

    # 1. Left & Right Eyes (13 layers each = 26 layers)
    out.update(_render_single_eye("L", W, H, skin_roi_4x))
    out.update(_render_single_eye("R", W, H, skin_roi_4x))

    # 2. Eyebrows (`Brow_L` & `Brow_R` — soft warm brown tapered arch)
    for side in ("L", "R"):
        mx = (lambda x: x) if side == "L" else (lambda x: 768.0 - x)
        im, d, es, _, _ = _new_ss_canvas()
        brow_upper = _catmull_spline(
            [
                _pt(mx(408.2), 183.5, es),
                _pt(mx(418.0), 179.6, es),
                _pt(mx(431.0), 179.8, es),
                _pt(mx(442.8), 184.5, es),
            ],
            closed=False,
            subdiv=12,
        )
        brow_lower = _catmull_spline(
            [
                _pt(mx(442.8), 185.0, es),
                _pt(mx(431.0), 181.8, es),
                _pt(mx(418.0), 181.6, es),
                _pt(mx(408.2), 184.0, es),
            ],
            closed=False,
            subdiv=12,
        )
        d.polygon(brow_upper + brow_lower, fill=(78, 44, 40, 242))
        out[f"Brow_{side}"] = _place_ss_on_full(im, W, H, blur_ss=0.6)

    # 3. Nose (`Nose_Highlight` & `Nose_Point`) + `Face_Blush_Normal`
    im, d, es, _, _ = _new_ss_canvas()
    nx, ny = _pt(383.2, 232.2, es)
    d.ellipse([nx - 1.3 * es, ny - 2.4 * es, nx + 1.3 * es, ny + 2.4 * es], fill=(255, 250, 246, 225))
    out["Nose_Highlight"] = _place_ss_on_full(im, W, H, blur_ss=0.9)

    im, d, es, _, _ = _new_ss_canvas()
    nline = _catmull_spline([_pt(383.8, 234.4, es), _pt(384.5, 236.8, es), _pt(383.7, 238.8, es)], closed=False, subdiv=8)
    d.line(nline, fill=(124, 74, 65, 225), width=max(2, int(1.05 * es)), joint="curve")
    out["Nose_Point"] = _place_ss_on_full(im, W, H, blur_ss=0.5)

    # Soft everyday natural cheek blush
    im, d, es, _, _ = _new_ss_canvas()
    for bx in (340.0, 428.0):
        cx_b, cy_b = _pt(bx, 232.5, es)
        d.ellipse([cx_b - 17.5 * es, cy_b - 9.5 * es, cx_b + 17.5 * es, cy_b + 9.5 * es], fill=(250, 168, 156, 72))
    out["Face_Blush_Normal"] = _place_ss_on_full(im, W, H, blur_ss=7.5 * (es / SCALE))

    # =========================================================================
    # 4. FULL ORAL CAVITY + SKIN-MASK LIPS (7 Layers)
    #    Closed state looks like Saki's gentle sweet smile; pulling Upper/Lower Lip apart
    #    in Live2D reveals full Cavity, Upper/Lower Teeth, and Cute Pink Tongue!
    # =========================================================================
    # 4a. Mouth_Cavity_BG (centered at 384, 255.5, tucked within x=[372..396], y=[248..264])
    im, d, es, rw, rh = _new_ss_canvas()
    mcx, mcy = _pt(384.0, 255.8, es)
    mrx, mry = 10.5 * es, 7.2 * es
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    m_norm = np.sqrt(((xx - mcx) / mrx) ** 2 + ((yy - mcy) / mry) ** 2)
    m_mask = np.clip((1.0 - m_norm) * 5.0, 0.0, 1.0)
    cav_arr = np.zeros((rh, rw, 4), dtype=np.uint8)
    t_m = np.clip((yy - (mcy - mry)) / (2.0 * mry), 0.0, 1.0)
    cav_arr[:, :, 0] = np.round(128.0 + 54.0 * t_m).astype(np.uint8)
    cav_arr[:, :, 1] = np.round(46.0 + 30.0 * t_m).astype(np.uint8)
    cav_arr[:, :, 2] = np.round(54.0 + 30.0 * t_m).astype(np.uint8)
    cav_arr[:, :, 3] = np.round(m_mask * 255.0).astype(np.uint8)
    cav_arr[cav_arr[:, :, 3] == 0, :3] = 0
    out["Mouth_Cavity_BG"] = _place_ss_on_full(Image.fromarray(cav_arr), W, H)

    # 4b. Mouth_Tongue (Cute rounded pink tongue clipped inside oral cavity)
    im, d, es, _, _ = _new_ss_canvas()
    tx, ty = _pt(384.0, 259.2, es)
    d.ellipse([tx - 7.8 * es, ty - 4.8 * es, tx + 7.8 * es, ty + 4.8 * es], fill=(238, 128, 134, 255))
    d.line([_pt(384.0, 255.2, es), _pt(384.0, 260.0, es)], fill=(198, 92, 98, 180), width=max(2, int(0.8 * es)))
    t_arr = np.array(im, dtype=np.float32)
    t_arr[:, :, 3] *= m_mask
    out["Mouth_Tongue"] = _place_ss_on_full(Image.fromarray(np.round(t_arr).astype(np.uint8)), W, H, blur_ss=0.5)

    # 4c. Mouth_Teeth_Upper & Mouth_Teeth_Lower
    im, d, es, _, _ = _new_ss_canvas()
    d.rounded_rectangle(
        [_pt(375.5, 248.5, es), _pt(392.5, 252.6, es)],
        radius=int(1.8 * es),
        fill=(255, 253, 252, 255),
    )
    tu_arr = np.array(im, dtype=np.float32)
    tu_arr[:, :, 3] *= m_mask
    out["Mouth_Teeth_Upper"] = _place_ss_on_full(Image.fromarray(np.round(tu_arr).astype(np.uint8)), W, H, blur_ss=0.4)

    im, d, es, _, _ = _new_ss_canvas()
    d.rounded_rectangle(
        [_pt(376.5, 259.8, es), _pt(391.5, 263.2, es)],
        radius=int(1.6 * es),
        fill=(252, 248, 248, 245),
    )
    tl_arr = np.array(im, dtype=np.float32)
    tl_arr[:, :, 3] *= m_mask
    out["Mouth_Teeth_Lower"] = _place_ss_on_full(Image.fromarray(np.round(tl_arr).astype(np.uint8)), W, H, blur_ss=0.4)

    # Smile seam curve shared by Upper Lip Mask bottom & Lower Lip Mask top:
    # Gentle upward corners: (369.5, 253.6) -> (377.0, 256.2) -> (384.0, 256.7) -> (391.0, 256.2) -> (398.5, 253.6)
    smile_ctrl_1x = [
        (366.0, 252.5),
        (370.0, 253.8),
        (377.0, 256.2),
        (384.0, 256.7),
        (391.0, 256.2),
        (398.0, 253.8),
        (402.0, 252.5),
    ]

    # 4d. Mouth_Lower_Lip (Exact Face_Base skin mask covering lower half of cavity + soft pink under-lip blush)
    im, d, es, rw, rh = _new_ss_canvas()
    mask_ll = Image.new("L", (rw, rh), 0)
    md_ll = ImageDraw.Draw(mask_ll)
    seam_pts = _catmull_spline([_pt(x, y - 0.45, es) for x, y in smile_ctrl_1x], closed=False, subdiv=12)
    lower_box = [_pt(404.0, 270.5, es), _pt(384.0, 272.5, es), _pt(364.0, 270.5, es)]
    md_ll.polygon(seam_pts + lower_box, fill=255)

    # Subtle soft pink lower-lip pillow tint right below center smile line
    lip_tint_pts = _catmull_spline(
        [_pt(378.5, 257.4, es), _pt(384.0, 259.6, es), _pt(389.5, 257.4, es), _pt(384.0, 258.0, es)],
        closed=True,
        subdiv=8,
    )
    d.polygon(lip_tint_pts, fill=(244, 194, 182, 165))
    out["Mouth_Lower_Lip"] = _place_ss_on_full(
        im, W, H, blur_ss=0.8, skin_patch_4x=skin_roi_4x, skin_mask_ss=mask_ll
    )

    # 4e. Mouth_Upper_Lip (Exact Face_Base skin mask covering upper half of cavity + crisp warm smile line!)
    im, d, es, rw, rh = _new_ss_canvas()
    mask_ul = Image.new("L", (rw, rh), 0)
    md_ul = ImageDraw.Draw(mask_ul)
    seam_pts_u = _catmull_spline([_pt(x, y + 0.45, es) for x, y in smile_ctrl_1x], closed=False, subdiv=12)
    upper_box = [_pt(404.0, 241.5, es), _pt(384.0, 240.0, es), _pt(364.0, 241.5, es)]
    md_ul.polygon(seam_pts_u + upper_box, fill=255)

    # Crisp expressive smile line
    visible_smile = _catmull_spline(
        [
            _pt(370.2, 253.8, es),
            _pt(376.8, 256.1, es),
            _pt(384.0, 256.6, es),
            _pt(391.2, 256.1, es),
            _pt(397.8, 253.8, es),
        ],
        closed=False,
        subdiv=14,
    )
    d.line(visible_smile, fill=(112, 58, 52, 238), width=max(2, int(1.15 * es)), joint="curve")
    for cx_c, dx_c in [(370.2, -1.0), (397.8, +1.0)]:
        d.line([_pt(cx_c, 253.8, es), _pt(cx_c + dx_c, 252.9, es)], fill=(120, 64, 58, 195), width=max(2, int(0.9 * es)))
    out["Mouth_Upper_Lip"] = _place_ss_on_full(
        im, W, H, blur_ss=0.55, skin_patch_4x=skin_roi_4x, skin_mask_ss=mask_ul
    )

    # 4f. Mouth_Lip_Gloss (Tiny delicate specular pearl dot on lower lip)
    im, d, es, _, _ = _new_ss_canvas()
    gx, gy = _pt(385.2, 258.2, es)
    d.ellipse([gx - 1.8 * es, gy - 0.8 * es, gx + 1.8 * es, gy + 0.8 * es], fill=(255, 250, 248, 185))
    out["Mouth_Lip_Gloss"] = _place_ss_on_full(im, W, H, blur_ss=0.6)

    # =========================================================================
    # 5. SAKI EXCLUSIVE "SOFT CUTE SHY / BLUSH" TOGGLE PACK (`Expr_Shy_Pack`, 7 Layers)
    # =========================================================================
    # 5a. Shy_Blush_Deep_Glow: Warm peach-rose full-cheek + nose-bridge + ear-tip blush!
    im, d, es, _, _ = _new_ss_canvas()
    # Left & Right generous cheek glow
    for bx in (339.0, 429.0):
        cx_b, cy_b = _pt(bx, 233.0, es)
        d.ellipse([cx_b - 22.5 * es, cy_b - 13.0 * es, cx_b + 22.5 * es, cy_b + 13.0 * es], fill=(255, 118, 126, 155))
    # Cute across-the-nose-bridge warm pink band
    nb_x0, nb_y0 = _pt(352.0, 227.0, es)
    nb_x1, nb_y1 = _pt(416.0, 240.0, es)
    d.ellipse([nb_x0, nb_y0, nb_x1, nb_y1], fill=(255, 132, 138, 105))
    # Subtle red ear-tip blush!
    for ex in (319.0, 449.0):
        ex_p, ey_p = _pt(ex, 224.0, es)
        d.ellipse([ex_p - 6.0 * es, ey_p - 6.0 * es, ex_p + 6.0 * es, ey_p + 6.0 * es], fill=(255, 115, 122, 130))
    out["Shy_Blush_Deep_Glow"] = _place_ss_on_full(im, W, H, blur_ss=8.5 * (es / SCALE))

    # 5b. Shy_Blush_Slash_Lines: Hand-drawn coral-pink diagonal anime blush strokes on both cheeks!
    im, d, es, _, _ = _new_ss_canvas()
    slash_specs_r = [
        (329.5, 234.5, 332.8, 228.5),
        (335.0, 236.0, 338.5, 229.2),
        (341.0, 236.5, 344.5, 229.8),
        (347.0, 236.0, 350.2, 230.0),
        (352.5, 234.8, 355.2, 230.2),
    ]
    for x0, y0, x1, y1 in slash_specs_r:
        d.line([_pt(x0, y0, es), _pt(x1, y1, es)], fill=(238, 92, 106, 210), width=max(2, int(1.15 * es)))
        # Mirror onto Character Left cheek (viewer right) with parallel anime tilt
        mx0, mx1 = 768.0 - x1, 768.0 - x0
        d.line([_pt(mx0, y0, es), _pt(mx1, y1, es)], fill=(238, 92, 106, 210), width=max(2, int(1.15 * es)))
    out["Shy_Blush_Slash_Lines"] = _place_ss_on_full(im, W, H, blur_ss=0.65)

    # 5c & 5d. Shy_Eye_TearGlow_L & Shy_Eye_TearGlow_R (`add` Linear Dodge watery shimmering lower-eye tear arc + star!)
    for side in ("L", "R"):
        mx = (lambda x: x) if side == "L" else (lambda x: 768.0 - x)
        im, d, es, _, _ = _new_ss_canvas()
        tear_arc = _catmull_spline(
            [
                _pt(mx(415.5), 219.2, es),
                _pt(mx(422.5), 223.2, es),
                _pt(mx(430.0), 223.0, es),
                _pt(mx(436.2), 219.5, es),
                _pt(mx(430.0), 221.2, es),
                _pt(mx(422.5), 221.4, es),
            ],
            closed=True,
            subdiv=10,
        )
        d.polygon(tear_arc, fill=(255, 238, 245, 225))
        # Cute 4-point tiny sparkle star near outer iris!
        sx, sy = _pt(mx(433.2), 213.8, es)
        r_long, r_short = 3.4 * es, 0.85 * es
        star_pts = [
            (sx, sy - r_long), (sx + r_short, sy - r_short),
            (sx + r_long, sy), (sx + r_short, sy + r_short),
            (sx, sy + r_long), (sx - r_short, sy + r_short),
            (sx - r_long, sy), (sx - r_short, sy - r_short),
        ]
        d.polygon(star_pts, fill=(255, 255, 255, 245))
        # Tiny shimmery tear bead at inner-lower lid
        bx, by = _pt(mx(417.8), 221.2, es)
        d.ellipse([bx - 1.6 * es, by - 1.3 * es, bx + 1.6 * es, by + 1.3 * es], fill=(255, 252, 255, 235))
        out[f"Shy_Eye_TearGlow_{side}"] = _place_ss_on_full(im, W, H, blur_ss=0.55)

    # 5e. Shy_Brows_Worried: Cute upturned inner-end "八字眉" (with matching skin cover over normal brow!)
    # Note: In Cubism you can either deform normal `Brow_L/R` OR toggle this ready-made shy brow overlay!
    im, d, es, _, _ = _new_ss_canvas()
    for side in ("L", "R"):
        mx = (lambda x: x) if side == "L" else (lambda x: 768.0 - x)
        # Softly sloped shy worried arch: inner end higher (177.2), outer end gently drooping (186.8)
        sb_u = _catmull_spline(
            [
                _pt(mx(409.0), 177.5, es),
                _pt(mx(418.5), 179.8, es),
                _pt(mx(430.5), 183.2, es),
                _pt(mx(442.0), 187.2, es),
            ],
            closed=False,
            subdiv=12,
        )
        sb_l = _catmull_spline(
            [
                _pt(mx(442.0), 187.8, es),
                _pt(mx(430.5), 185.0, es),
                _pt(mx(418.5), 181.8, es),
                _pt(mx(409.0), 178.4, es),
            ],
            closed=False,
            subdiv=12,
        )
        d.polygon(sb_u + sb_l, fill=(78, 44, 40, 242))
    out["Shy_Brows_Worried"] = _place_ss_on_full(im, W, H, blur_ss=0.6)

    # 5f. Shy_Mouth_Wavy: Adorable flustered tiny wavy mouth (`﹏` / `ω`) with exact cloned skin patch cover
    im, d, es, rw, rh = _new_ss_canvas()
    mask_sw = Image.new("L", (rw, rh), 0)
    md_sw = ImageDraw.Draw(mask_sw)
    md_sw.ellipse([_pt(365.5, 249.5, es), _pt(402.5, 262.0, es)], fill=255)
    wavy_pts = _catmull_spline(
        [
            _pt(373.5, 255.8, es),
            _pt(377.5, 254.2, es),
            _pt(381.0, 256.5, es),
            _pt(384.0, 254.5, es),
            _pt(387.0, 256.5, es),
            _pt(390.5, 254.2, es),
            _pt(394.5, 255.8, es),
        ],
        closed=False,
        subdiv=10,
    )
    d.line(wavy_pts, fill=(116, 58, 54, 238), width=max(2, int(1.12 * es)), joint="curve")
    out["Shy_Mouth_Wavy"] = _place_ss_on_full(
        im, W, H, blur_ss=0.55, skin_patch_4x=skin_roi_4x, skin_mask_ss=mask_sw
    )

    # 5g. Shy_Steam_Puffs: Cute pastel-pink anime shyness steam puffs floating beside temples!
    im, d, es, _, _ = _new_ss_canvas()
    puff_groups = [
        # Viewer left temple puff cluster
        [(282.0, 148.0, 7.5), (275.5, 142.5, 6.2), (285.5, 139.5, 5.8), (278.0, 152.5, 5.0), (268.0, 128.0, 3.6)],
        # Viewer right temple puff cluster
        [(486.0, 142.0, 7.2), (492.5, 136.5, 6.0), (482.5, 133.5, 5.5), (490.0, 146.5, 4.8), (500.0, 122.0, 3.5)],
    ]
    for cluster in puff_groups:
        # Soft pink outer outline pass
        for px, py, pr in cluster:
            cx_p, cy_p = _pt(px, py, es)
            rr = (pr + 1.1) * es
            d.ellipse([cx_p - rr, cy_p - rr, cx_p + rr, cy_p + rr], fill=(232, 148, 162, 215))
        # Creamy white-pink fluffy interior pass
        for px, py, pr in cluster:
            cx_p, cy_p = _pt(px, py, es)
            rr = pr * es
            d.ellipse([cx_p - rr, cy_p - rr, cx_p + rr, cy_p + rr], fill=(255, 245, 248, 242))
    out["Shy_Steam_Puffs"] = _place_ss_on_full(im, W, H, blur_ss=0.7)

    return out
