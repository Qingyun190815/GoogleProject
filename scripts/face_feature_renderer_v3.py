"""Native-size facial parts for the newly generated V3 illustration.

The eye artwork is sampled from the V3 source, rather than replacing its narrow
vertical irises with the procedural V2 eye.  Coordinates deliberately belong to
``saki_v3_base.png`` (768 x 1376); the builder performs final PSD enlargement.
All returned arrays are straight-alpha uint8 RGBA on that same canvas.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


W, H = 768, 1376
SKIN = (251, 212, 190)
INK = (91, 64, 54)
SS = 4
ROI = (285, 125, 485, 300)


def _spline(points, closed=False, subdivisions=12):
    pts = np.asarray(points, dtype=np.float64)
    if not closed:
        pts = np.vstack((pts[0], pts, pts[-1]))
        indices = range(1, len(pts) - 2)
    else:
        indices = range(len(pts))
    out = []
    for i in indices:
        if closed:
            a, b, c, d = [pts[j % len(pts)] for j in (i - 1, i, i + 1, i + 2)]
        else:
            a, b, c, d = pts[i - 1:i + 3]
        for t in np.linspace(0, 1, subdivisions, endpoint=False):
            out.append(tuple(0.5 * (2*b + (-a+c)*t + (2*a-5*b+4*c-d)*t*t + (-a+3*b-3*c+d)*t*t*t)))
    if not closed:
        out.append(tuple(points[-1]))
    return out


def _mask(points, smooth=False):
    points = _spline(points, closed=True) if smooth else points
    xs, ys = zip(*points)
    x0, y0 = max(0, int(min(xs))-3), max(0, int(min(ys))-3)
    x1, y1 = min(W, int(max(xs))+4), min(H, int(max(ys))+4)
    im = Image.new("L", ((x1-x0)*SS, (y1-y0)*SS))
    ImageDraw.Draw(im).polygon([((x-x0)*SS, (y-y0)*SS) for x, y in points], fill=255)
    out = np.zeros((H, W), dtype=np.float32)
    out[y0:y1, x0:x1] = np.asarray(im.resize((x1-x0, y1-y0), Image.Resampling.LANCZOS))/255.0
    return np.clip(out, 0, 1)


def _ellipse(box):
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0+x1)/2, (y0+y1)/2, (x1-x0)/2, (y1-y0)/2
    yy, xx = np.ogrid[:H, :W]
    r = np.sqrt(((xx-cx)/rx)**2 + ((yy-cy)/ry)**2)
    return np.clip((1-r)*min(rx, ry)+0.5, 0, 1).astype(np.float32)


def _layer(rgb, alpha):
    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.rint(np.clip(alpha, 0, 1)*255).astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return out


def _draw(fn):
    x0, y0, x1, y1 = ROI
    im = Image.new("RGBA", ((x1-x0)*SS, (y1-y0)*SS))
    draw = ImageDraw.Draw(im)
    def p(x, y):
        return ((x-x0)*SS, (y-y0)*SS)
    fn(draw, p)
    small = np.asarray(im.resize((x1-x0, y1-y0), Image.Resampling.LANCZOS))
    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[y0:y1, x0:x1] = small
    out[out[:, :, 3] == 0, :3] = 0
    return out


def _curve(points, color=INK, width=0.85):
    return _draw(lambda d, p: d.line([p(*xy) for xy in _spline(points)], fill=(*color, 255), width=max(1, round(width*SS)), joint="curve"))


def _source(base, alpha):
    return _layer(base[:, :, :3], alpha * np.minimum(base[:, :, 3]/250.0, 1.0))


def _extract_skin_line(base, region, background, ink):
    """Recover only dark artwork from a skin-backed source patch.

    Copying the opaque rectangular patch also copied its lightly coloured
    skin/highlight pixels.  Solve the native line's alpha against sampled skin
    instead; pale skin is transparent and the original anti-aliasing survives.
    """
    source = base[:, :, :3].astype(np.float32)
    bg = np.asarray(background, dtype=np.float32)
    fg = np.asarray(ink, dtype=np.float32)
    darkness = np.max((bg-source) / np.maximum(bg-fg, 1.0), axis=2)
    # Ignore source grain and small skin variations, while keeping fractional
    # coverage at the actual ink edge.
    alpha = np.clip((darkness-.035)/.965, 0, 1) * region
    alpha *= np.minimum(base[:, :, 3]/250.0, 1.0)
    return _layer(fg, alpha)


def _native_eye(base, side):
    """Split the native V3 eye into independently movable/painted parts."""
    mirror = side == "L"
    def mx(x):
        return 768-x if mirror else x
    def poly(points, smooth=True):
        return _mask([(mx(x), y) for x, y in points], smooth=smooth)

    # The full opening extends beneath the top lash for blink deformation.
    opening = poly([(321.5,203), (327,194), (336,189), (347,189),
                    (357.5,192), (361.5,201), (360.5,213),
                    (354,220), (344,222), (333,218), (326,213)])
    upper = poly([(320,203.5), (324.5,194), (331,188), (340,185.5),
                  (352,186), (359,190.5), (363,197), (363,202),
                  (359.7,198.5), (356,193.3), (347,190.8),
                  (337,191), (329.5,196), (324.4,204.7), (323.4,210)])
    # Preserve the exact source shade and texture of the original eyelash.
    # The upper strip contains its native anti-aliased skin edge.
    out = {}
    yy, xx = np.ogrid[:H, :W]
    cx, cy = mx(345.5), 204.0
    iris = _ellipse((cx-12.2, 187.8, cx+12.2, 222.1))
    iris *= opening
    raw = base[:, :, :3].astype(np.float32)

    # Fill the iris footprint on the eye white; no stationary iris ghost is
    # left underneath the separately movable iris.
    sclera_rgb = raw.copy()
    replace = ndimage.binary_dilation(iris > 0.02, iterations=1)
    sclera_rgb[replace] = (250, 248, 247)
    # Above the opening only the foreground eyelash is retained.
    out[f"Eye_{side}_Sclera"] = _layer(sclera_rgb, opening)

    # The pupil and white glints are removed from the iris underpaint, so a
    # gaze/highlight offset does not reveal a duplicate behind it.
    pupil = _ellipse((cx-4.2, 194, cx+4.2, 212.0)) * iris
    # Source highlights occupy the upper/outer side of each iris.
    bright = (raw[:, :, 0] > 190) & (raw[:, :, 1] > 180) & (raw[:, :, 2] > 175)
    highlight = iris * ndimage.gaussian_filter(bright.astype(np.float32), sigma=0.25)
    # Do not accidentally count the edge sclera as an iris highlight.
    highlight *= _ellipse((cx-11.4, 190, cx+9.3, 216.5))
    glint_hole = ndimage.binary_dilation(highlight > 0.1, iterations=1)
    iris_rgb = raw.copy()
    hole = (pupil > 0.02) | glint_hole
    hole &= iris > 0.01
    for y in range(187, 224):
        valid = (iris[y] > .7) & (~hole[y]) & (raw[y, :, 0] > 35)
        # Native row colours retain the dark cap and muted red lower crescent.
        if valid.any():
            color = np.median(raw[y, valid], axis=0)
        else:
            t = np.clip((y-198)/22, 0, 1)
            color = np.array((57, 22, 19))*(1-t) + np.array((156, 64, 53))*t
        iris_rgb[y, hole[y]] = color
    # Preserve the continuous dark vertical pupil rather than a round dot.
    out[f"Eye_{side}_Iris_Base"] = _layer(iris_rgb, iris)
    out[f"Eye_{side}_Pupil"] = _source(base, pupil)
    out[f"Eye_{side}_Highlight_Main"] = _source(base, highlight)
    out[f"Eye_{side}_Eyelash_Upper"] = _source(base, upper)

    # Original illustration has almost no lower lid stroke. A narrow extracted
    # arc keeps that restraint; the dark iris rim remains in Iris_Base.
    lower = poly([(326.5,213), (332,217), (337,219.5), (337,220.2),
                  (331,218.2), (326,214.2)], smooth=False)
    out[f"Eye_{side}_Eyelash_Lower"] = _source(base, lower)
    out[f"Eye_{side}_Closed"] = _curve([(mx(323),203), (mx(332),208),
                                                  (mx(345),210), (mx(357),207),
                                                  (mx(362),203)], (49,30,26), 1.9)
    return out


def render_v3_facial_layers(base_rgba: np.ndarray) -> dict[str, np.ndarray]:
    """Return facial PSD parts at the native 768 x 1376 input dimensions.

    Recommended bottom-to-top eye order: Sclera, Iris_Base, Pupil,
    Highlight_Main, Eyelash_Lower, Eyelash_Upper.  Clip the iris, pupil and
    highlight to Sclera in Cubism. Closed eyes, open mouth and shy parts are
    alternatives and should be hidden in the neutral PSD state.
    """
    base = np.asarray(base_rgba, dtype=np.uint8)
    if base.shape != (H, W, 4):
        raise ValueError(f"V3 face coordinates require 768x1376 RGBA; got {base.shape}")
    parts = {}
    yy, xx = np.ogrid[:H, :W]

    # Trace the reference close-up relative to its eye centres (1199/1353,
    # y416), aligned to the native eye centres at 345.5/422.5, y204.  The
    # reference retains its cheek width below the mouth before rounding into
    # the chin.  The earlier contour tapered too soon and ended 4.5px high.
    # Reuse one path for both the alpha silhouette and the outline so edits
    # cannot leave a second, outdated jaw stroke on the clean face.
    lower_jaw = [
        (320,220), (323,234), (325,246), (329,256),
        (336,266), (341,271), (349,276), (357,281),
        (366,286), (378,292), (381,294), (384,294.5),
        (387,294), (390,292), (402,286), (411,281), (419,276),
        (427,271), (432,266), (439,256), (443,246),
        (445,234), (448,220),
    ]
    jaw = ([(384,130), (423,137), (446,163), (452,195)]
           + list(reversed(lower_jaw))
           + [(314,194), (321,162), (344,139)])
    face_a = _mask(jaw, smooth=True)
    skin_rgb = np.zeros((H, W, 3), dtype=np.float32)
    # Sample feature-free native skin rather than estimating its colour from
    # the reference sheet or copying a baked original face.
    sampled_skin = np.median(base[242:251, 366:401, :3], axis=(0, 1))
    skin_rgb[:] = sampled_skin
    # Very subtle native warm skin gradient, not airbrushed volumetric shading.
    skin_rgb[:, :, 0] += np.clip((yy-240)/70, -1, 1)*0.4
    skin_rgb[:, :, 1] += np.clip((yy-240)/70, -1, 1)*0.3
    skin_rgb[:, :, 2] += np.clip((yy-240)/70, -1, 1)*0.1
    face = _layer(skin_rgb, face_a)
    jaw_line = _curve(lower_jaw, (88,62,49), 1.05)
    p = Image.fromarray(face)
    p.alpha_composite(Image.fromarray(jaw_line))
    parts["Face_Base"] = np.array(p)

    # Independently usable ears; the face and the hair cover their inward caps.
    ear_r = _mask([(301,215),(307,216),(318,224),(325,243),
                   (317,244),(307,237),(302,227)], smooth=True)
    ear_l = _mask([(768-x,y) for x,y in [(301,215),(307,216),(318,224),
                                      (325,243),(317,244),(307,237),(302,227)]], smooth=True)
    parts["Ear_R"] = _source(base, ear_r)
    parts["Ear_L"] = _source(base, ear_l)

    parts.update(_native_eye(base, "R"))
    parts.update(_native_eye(base, "L"))
    parts["Brow_R"] = _curve([(326,174),(335,171.5),(346,172),(356,176)], (83,56,46), .85)
    parts["Brow_L"] = _curve([(442,174),(433,171.5),(422,172),(412,176)], (83,56,46), .85)

    # Matte only the source ink.  Source skin or pale lip highlights must not
    # become opaque rectangular patches above the clean movable face.
    mouth_m = _mask([(372,254),(396,254),(396,262),(372,262)])
    nose_m = _ellipse((380.5,230,386.5,239))
    parts["Mouth_Closed"] = _extract_skin_line(base, mouth_m, sampled_skin, (100,72,60))
    parts["Nose_Point"] = _extract_skin_line(base, nose_m, sampled_skin, (84,56,46))

    # Lip opening is an optional alternate artwork set, not visible at rest.
    cavity = _ellipse((374,254.5,394,269.5))
    parts["Mouth_Cavity"] = _layer((87,32,38), cavity)
    parts["Mouth_Tongue"] = _layer((206,111,121), _ellipse((378,263,391,270)) * cavity)
    teeth = _mask([(376.3,255.5),(392,255.5),(391,259.2),(378,259.2)], smooth=True)
    parts["Mouth_Teeth"] = _layer((255,246,235), teeth * cavity)

    blush_a = np.zeros((H,W), dtype=np.float32)
    for cx in (340,424):
        blush_a += .085*np.exp(-(((xx-cx)/11)**2 + ((yy-235.5)/5.2)**2))
    parts["Face_Blush_Normal"] = _layer((235,128,115), blush_a*face_a)
    def normal_dashes(d,p):
        for x in (336,341,346,420,425,430):
            d.line([p(x,233),p(x-.7,237)],fill=(224,137,124,150),width=2)
    dash_layer = _draw(normal_dashes)
    normal_im = Image.fromarray(parts["Face_Blush_Normal"])
    normal_im.alpha_composite(Image.fromarray(dash_layer))
    parts["Face_Blush_Normal"] = np.asarray(normal_im).copy()

    # Optional expression artwork, with no painted duplicate normal mouth.
    shy_a = np.zeros((H,W), dtype=np.float32)
    for cx in (344,423):
        shy_a += .27*np.exp(-(((xx-cx)/25)**2 + ((yy-237)/12)**2))
    shy_a += .09*np.exp(-(((xx-384)/42)**2 + ((yy-233)/9)**2))
    parts["Shy_Blush"] = _layer((227,112,117), shy_a*face_a)
    shy_brow_r = _curve([(325,179),(337,174),(349,171),(358,171)], (91,58,49), 1.0)
    shy_brow_l = _curve([(443,179),(431,174),(419,171),(410,171)], (91,58,49), 1.0)
    shy = Image.fromarray(shy_brow_r)
    shy.alpha_composite(Image.fromarray(shy_brow_l))
    parts["Shy_Brows"] = np.array(shy)
    parts["Shy_Mouth"] = _curve([(375,259),(379,257.7),(383,260),
                                      (387,258.5),(392,259.5)], (104,68,58), .85)
    return parts
