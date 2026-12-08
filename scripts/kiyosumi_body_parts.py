"""Source-preserving body artwork for front-facing sailor-uniform rigs.

Landmarks and optional per-layer polygons are in full-image coordinates.
They are normalized by default; use ``normalized: false`` for pixels. R/L
name the character's sides, so R is on the viewer's left. The returned
dictionary is ordered from back to front and excludes empty layers.
"""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


BODY_ORDER = (
    "Thigh_Bare_R", "Sock_R", "Shoe_R", "Thigh_Bare_L", "Sock_L", "Shoe_L",
    "Sock_Bow_R", "Sock_Bow_L",
    "Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center", "Waist_Belt_Cat",
    "Arm_Upper_R", "Arm_Lower_R", "Hand_R", "Arm_Upper_L", "Arm_Lower_L", "Hand_L",
    "Sleeve_Short_R", "Sleeve_Short_L", "Sailor_Blouse_Torso",
    "Neck_Collarbone_Continuation", "Neck_Skin", "Sailor_Collar", "Neck_Ribbon",
    "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot",
)

_TORSO = "Sailor_Blouse_Torso"
_INDEX = {name: index for index, name in enumerate(BODY_ORDER)}


def _validate_rgba(source):
    source = np.asarray(source)
    if source.ndim != 3 or source.shape[2] != 4 or source.dtype != np.uint8:
        raise ValueError("Expected an H × W × 4 uint8 RGBA image")
    if not source.shape[0] or not source.shape[1]:
        raise ValueError("Expected a nonempty image canvas")
    return source


def _polygon_mask(shape, polygons):
    image = Image.new("1", (shape[1], shape[0]))
    draw = ImageDraw.Draw(image)
    for polygon in polygons:
        draw.polygon([tuple(point) for point in polygon], fill=1)
    return np.asarray(image)


def _polygon(shape, *points):
    return _polygon_mask(shape, [points])


def _material(source):
    rgb = source[..., :3].astype(np.int16)
    r, g, b = np.moveaxis(rgb, -1, 0)
    light = rgb.max(axis=-1)
    warm = (r > 164) & (g > 102) & (r - b > 16) & (r - g > 4) & (g - b > 3)
    navy = (b - r >= 7) & (b - g >= 3) & (light < 179)
    red = (r - g > 27) & (r - b > 18) & (r - g > 1.3 * (g - b)) & (g < 174)
    brown = (r - b > 11) & (r - g > 4) & (light < 154)
    return warm & ~red, navy, red, brown


def _longest_run(rows, gap):
    closed = ndimage.binary_closing(rows, structure=np.ones(max(1, gap), dtype=bool))
    hits = np.flatnonzero(closed)
    if not hits.size:
        return None
    return max(np.split(hits, np.flatnonzero(np.diff(hits) > 1) + 1), key=len)


def _infer(source, skin, navy, brown):
    alpha = source[..., 3]
    solid = alpha >= 127 if np.any(alpha >= 127) else alpha > 0
    visible_y, visible_x = np.nonzero(solid)
    if not visible_y.size:
        raise ValueError("Cannot infer landmarks from transparent artwork")

    h, w = solid.shape
    top, bottom = int(visible_y.min()), int(visible_y.max())
    height = max(bottom - top, 1)

    def row(fraction):
        return int(np.clip(round(top + height * fraction), 0, h - 1))

    row_spans = []
    for iy in np.unique(np.linspace(row(.24), row(.56), 21).astype(int)):
        points = np.flatnonzero(solid[iy])
        if points.size:
            row_spans.append((points[0], points[-1]))
    spans = np.asarray(row_spans or [[visible_x.min(), visible_x.max()]])
    middle = float(np.median(spans.mean(axis=1)))
    width = max(float(np.quantile(spans[:, 1] - spans[:, 0], .80)), 12.)

    def point(x, y):
        return (float(np.clip(middle + x * width, 0, w - 1)), float(y))

    core = slice(max(0, int(middle - width * .18)), min(w, int(middle + width * .18) + 1))
    blue_rows = np.mean((navy & solid)[:, core], axis=1) > .52
    blue_rows[:row(.35)] = False
    blue_rows[row(.86) + 1:] = False
    run = _longest_run(blue_rows, int(height * .025))
    waist, hem = (row(.44), row(.58))
    if run is not None and len(run) > .075 * height:
        waist, hem = int(run[0]), int(run[-1])

    skirt_widths = []
    for iy in np.unique(np.linspace(max(waist, hem - height * .07), hem, 11).astype(int)):
        points = np.flatnonzero(navy[iy] & solid[iy])
        if points.size and points[0] < middle < points[-1]:
            skirt_widths.append(float(points[-1] - points[0]))
    skirt_half = min(.68, .51 * np.median(skirt_widths) / width) if skirt_widths else .43
    skirt_half = max(skirt_half, .30)

    marks = {
        "center": point(0, row(.45)),
        "neck_top": point(0, row(.17)), "neck_base": point(0, row(.221)),
        "collar_tip": point(0, row(.279)), "scarf_knot": point(0, row(.285)),
        "scarf_tip": point(0, min(waist, row(.40))), "skirt_hem_center": point(0, hem + 2),
    }
    for side, sign in (("R", -1), ("L", 1)):
        half = slice(0, int(middle)) if side == "R" else slice(int(middle), w)
        bare = np.count_nonzero(skin[:, half] & solid[:, half], axis=1)
        bare[:max(0, hem + int(.015 * height))] = 0
        bare[row(.87) + 1:] = 0
        skin_rows = np.flatnonzero(bare > max(3, width * .045))
        sock = int(skin_rows[-1] + 1) if skin_rows.size else hem
        shoe_pixels = brown[:, half] & solid[:, half]
        shoe_rows = np.flatnonzero(shoe_pixels.sum(axis=1) > max(2, width * .025))
        shoe_rows = shoe_rows[shoe_rows >= row(.86)]
        shoe = int(shoe_rows[0]) if shoe_rows.size else row(.94)
        marks.update({
            f"shoulder_{side}": point(sign * .28, row(.210)),
            f"sleeve_outer_{side}": point(sign * .39, row(.311)),
            f"sleeve_inner_{side}": point(sign * .22, row(.324)),
            f"elbow_{side}": point(sign * .33, row(.396)),
            f"wrist_{side}": point(sign * .43, row(.490)),
            f"hand_tip_{side}": point(sign * .48, row(.556)),
            f"waist_{side}": point(sign * .25, waist),
            f"skirt_hem_{side}": point(sign * skirt_half, max(waist + 1, hem - height * .022)),
            f"sock_top_{side}": point(sign * .14, max(hem - height * .02, sock)),
            f"shoe_top_{side}": point(sign * .17, shoe),
        })
    return marks, width, height


def infer_body_landmarks(source_rgba):
    """Return editable landmark estimates as pixel-coordinate pairs."""
    source = _validate_rgba(source_rgba)
    skin, navy, _, brown = _material(source)
    marks, _, _ = _infer(source, skin, navy, brown)
    return {name: [round(x, 2), round(y, 2)] for name, (x, y) in marks.items()}


def _points(raw, width, height, normalized):
    points = np.asarray(raw, dtype=float)
    if points.shape[-1:] != (2,) or not np.all(np.isfinite(points)):
        raise ValueError("Landmarks and polygon vertices must be finite [x, y] pairs")
    return points * (width - 1, height - 1) if normalized else points


def _draw_region(shapes, shape, normalized):
    if not shapes:
        return np.zeros(shape, dtype=bool)
    if np.asarray(shapes[0], dtype=float).ndim == 1:
        shapes = [shapes]
    h, w = shape
    points = [_points(vertices, w, h, normalized) for vertices in shapes]
    if any(vertices.ndim != 2 or len(vertices) < 3 for vertices in points):
        raise ValueError("A region polygon requires at least three vertices")
    return _polygon_mask(shape, points)


def _apply_polygons(owner, fallback, polygons, active, normalized, layer_materials):
    for name in polygons:
        if name not in _INDEX:
            raise ValueError(f"Unknown body layer polygon: {name}")
        current = owner == _INDEX[name]
        owner[current] = fallback[current]

    for name in BODY_ORDER:
        if name in polygons:
            override = active & _draw_region(polygons[name], active.shape, normalized)
            if name in layer_materials:
                override &= layer_materials[name]
            owner[override] = _INDEX[name]


def _grow(seed, radius):
    if radius <= 0 or not np.any(seed):
        return seed.copy()
    return ndimage.binary_dilation(seed, iterations=radius)


def _assign_below_blouse(owner, first_row):
    """Attach residual antialiasing past the waist to the nearest body piece."""
    start = max(0, int(first_row))
    lower = owner[start:]
    residual = lower == _INDEX[_TORSO]
    if not residual.any():
        return
    anchored = (lower >= 0) & ~residual
    if anchored.any():
        closest = ndimage.distance_transform_edt(~anchored, return_distances=False, return_indices=True)
        lower[residual] = lower[closest[0][residual], closest[1][residual]]


def _overlaps(source, owner, underpaint, width, height, skirt_layers, belt, covered_legs):
    """Continue independently moving pieces only behind opaque upper art."""
    if not underpaint:
        return {}
    opaque = source[..., 3] == 255
    if not opaque.any():
        return {}

    limb_overlap = max(2, round(height * .012))
    pleat_overlap = max(2, round(width * .016))
    plans = {
        _TORSO: (("Sailor_Collar", "Neck_Ribbon", "Scarf_Loop", "Scarf_Tail_R", "Scarf_Tail_L", "Scarf_Knot"), None),
        "Skirt_Panel_R": (("Skirt_Center",), pleat_overlap),
        "Skirt_Panel_L": (("Skirt_Center",), pleat_overlap),
        "Skirt_Center": ((), pleat_overlap),
        "Waist_Belt_Cat": ((), pleat_overlap),
        "Scarf_Loop": (("Scarf_Knot",), pleat_overlap),
        "Scarf_Tail_R": (("Scarf_Knot",), pleat_overlap),
        "Scarf_Tail_L": (("Scarf_Knot",), pleat_overlap),
    }
    for side in ("R", "L"):
        sock_occluders = (f"Shoe_{side}", f"Sock_Bow_{side}")
        if covered_legs:
            sock_occluders += tuple(skirt_layers)
        plans.update({
            f"Thigh_Bare_{side}": (("Skirt_Panel_R", "Skirt_Panel_L", "Skirt_Center", f"Sock_{side}"), limb_overlap),
            f"Sock_{side}": (sock_occluders, limb_overlap),
            f"Arm_Upper_{side}": ((f"Arm_Lower_{side}", f"Sleeve_Short_{side}"), limb_overlap),
            f"Arm_Lower_{side}": ((f"Hand_{side}",), limb_overlap),
        })

    fills = {}
    skirt = np.logical_or.reduce(list(skirt_layers.values()))
    scarf = np.isin(owner, [_INDEX[name] for name in ("Scarf_Tail_R", "Scarf_Tail_L")])
    skirt_overlays = scarf | (owner == _INDEX["Waist_Belt_Cat"])
    for name, (occluders, radius) in plans.items():
        original = owner == _INDEX[name]
        if not original.any():
            continue
        hidden = np.isin(owner, [_INDEX[layer] for layer in occluders]) & opaque
        if radius is not None:
            hidden &= _grow(original, radius)
        if name == _TORSO:
            hidden &= ~skirt
        if name in skirt_layers:
            hidden |= opaque & skirt_layers[name] & skirt_overlays
        if name == "Waist_Belt_Cat":
            hidden |= opaque & belt & scarf
        if not hidden.any():
            continue

        inside = ndimage.binary_erosion(original, iterations=2)
        if radius is not None and inside.any():
            near = inside & _grow(hidden, radius * 2)
            inside = near if near.any() else inside
        colours = source[..., :3][inside if inside.any() else original]
        colour = np.rint(np.median(colours, axis=0)).astype(np.uint8)
        fills[name] = (hidden, colour)
    return fills


def separate_body_parts(source_rgba, annotations=None, *, body_mask=None, underpaint=True):
    """Return back-to-front native-canvas RGBA layers for the supplied body pixels.

    ``body_mask`` can supply exact ownership after a separate head pass. Where
    it is omitted, ``body_start_y`` or an inferred neck boundary selects the
    body. ``landmarks`` refines estimation, while ``polygons`` replaces
    automatic ownership for individual layers. ``regions`` can give the
    entire ``Skirt``, ``Arm_R``, ``Arm_L``, ``Collar`` or ``Scarf`` outline
    before it is split into layers. ``polygon_materials`` optionally restricts
    explicit polygons to skin, navy, red, green or brown fabric and outlines.
    ``scarf_style`` is ``auto``, ``single``, ``split`` or ``none``.
    ``covered_legs`` puts tights on the leg with no separate bare thigh layer.
    When supplying ``body_mask``, neck pixels use the collarbone layer by
    default so the separate head artwork owns ``Neck_Skin``. Override with
    ``separate_neck_skin: true`` if the source has not provided that layer.
    ``fallback: true`` returns only ``Body_Base``.
    The finished stack reproduces every owned visible pixel.
    """
    source = _validate_rgba(source_rgba)
    if annotations is not None and not isinstance(annotations, Mapping):
        raise TypeError("Body annotations must be a mapping")
    options = annotations or {}
    h, w = source.shape[:2]
    all_visible = source[..., 3] > 0
    if not all_visible.any():
        return {}

    normalized = options.get("normalized", True)
    skin, navy, red, brown = _material(source)
    marks, figure_width, figure_height = _infer(source, skin, navy, brown)
    for key, point in options.get("landmarks", {}).items():
        if key not in marks:
            raise ValueError(f"Unknown body landmark: {key}")
        point = _points(point, w, h, normalized)
        if point.shape != (2,):
            raise ValueError(f"Expected a coordinate pair for {key}")
        marks[key] = tuple(point)

    y, x = np.ogrid[:h, :w]
    separate_neck = options.get("separate_neck_skin", body_mask is None)
    if body_mask is None:
        start = options.get("body_start_y")
        if start is None:
            start = marks["neck_top"][1]
        elif normalized:
            start *= h - 1
        active = all_visible & (y >= start)
    else:
        body_mask = np.asarray(body_mask, dtype=bool)
        if body_mask.shape != (h, w):
            raise ValueError("body_mask must match the source image dimensions")
        active = all_visible & body_mask
    if not active.any():
        return {}
    if options.get("fallback", False):
        body = np.zeros_like(source)
        body[active] = source[active]
        return {"Body_Base": body}

    regions = options.get("regions", {})
    unsupported = regions.keys() - {"Skirt", "Arm_R", "Arm_L", "Collar", "Scarf"}
    if unsupported:
        raise ValueError(f"Unknown body regions: {', '.join(sorted(unsupported))}")

    def region(name, default):
        return _draw_region(regions[name], (h, w), normalized) if name in regions else default

    center = marks["center"][0]
    shoulder_r, shoulder_l = marks["shoulder_R"], marks["shoulder_L"]
    waist_r, waist_l = marks["waist_R"], marks["waist_L"]
    hem_r, hem_l = marks["skirt_hem_R"], marks["skirt_hem_L"]
    hem_center = marks["skirt_hem_center"]
    edge = max(1, round(figure_width * .004))
    skin_edge = _grow(skin & active, edge)
    brown_edge = _grow(brown & active, edge)
    r, g, b = np.moveaxis(source[..., :3].astype(np.int16), -1, 0)
    green = (g - r >= 8) & (g - b >= 3) & (g < 168)
    owner = np.where(active, _INDEX[_TORSO], -1).astype(np.int8)
    lower_limit = min(hem_r[1], hem_l[1], hem_center[1]) - edge
    covered_legs = options.get("covered_legs", False)

    def assign(name, mask):
        owner[active & mask] = _INDEX[name]

    for side, half in (("R", x < center), ("L", x >= center)):
        if not covered_legs:
            assign(f"Thigh_Bare_{side}", half & (y >= lower_limit))
        sock_top = lower_limit if covered_legs else marks[f"sock_top_{side}"][1]
        sock = (y >= sock_top + figure_height * .013) | ((y >= sock_top - edge * 2) & ~skin)
        assign(f"Sock_{side}", half & sock)
        shoe_top = marks[f"shoe_top_{side}"][1]
        shoe = (y >= shoe_top + figure_height * .032) | ((y >= shoe_top - edge * 2) & brown_edge)
        assign(f"Shoe_{side}", half & shoe)

    fallback = owner.copy()
    skirt = region("Skirt", _polygon((h, w), waist_r, waist_l, hem_l, hem_center, hem_r))
    skirt = skirt | (_grow(skirt, edge * 2) & _grow(navy & active, edge) & ~skin)
    fraction = np.clip((y - min(waist_r[1], waist_l[1])) / max(1, hem_center[1] - min(waist_r[1], waist_l[1])), 0, 1)
    pleat_r = center + .39 * ((waist_r[0] - center) * (1 - fraction) + (hem_r[0] - center) * fraction)
    pleat_l = center + .39 * ((waist_l[0] - center) * (1 - fraction) + (hem_l[0] - center) * fraction)
    skirt_layers = {
        "Skirt_Panel_R": skirt & (x < pleat_r),
        "Skirt_Panel_L": skirt & (x > pleat_l),
        "Skirt_Center": skirt & (x >= pleat_r) & (x <= pleat_l),
    }
    for name, footprint in skirt_layers.items():
        assign(name, footprint)

    for side, sign in (("R", -1), ("L", 1)):
        shoulder = marks[f"shoulder_{side}"]
        outer = marks[f"sleeve_outer_{side}"]
        inner = marks[f"sleeve_inner_{side}"]
        elbow, wrist, tip = (marks[f"{key}_{side}"] for key in ("elbow", "wrist", "hand_tip"))
        arm_center = np.interp(y, [(outer[1] + inner[1]) / 2, elbow[1], wrist[1], tip[1]],
                               [(outer[0] + inner[0]) / 2, elbow[0], wrist[0], tip[0]])
        arm = (np.abs(x - arm_center) < figure_width * .14) & (sign * (x - center) > figure_width * .17)
        arm &= (y >= min(outer[1], inner[1]) - edge) & (y <= tip[1] + edge) & skin_edge
        arm = region(f"Arm_{side}", arm)
        assign(f"Arm_Upper_{side}", arm & (y < elbow[1]))
        assign(f"Arm_Lower_{side}", arm & (y >= elbow[1]) & (y < wrist[1]))
        assign(f"Hand_{side}", arm & (y >= wrist[1]))

        sleeve = _polygon((h, w), shoulder, (outer[0] + sign * edge, outer[1]),
                          inner, (shoulder[0] - sign * figure_width * .04, shoulder[1] + figure_height * .025))
        assign(f"Sleeve_Short_{side}", sleeve & ~skin)

    neck_top, neck_base = marks["neck_top"], marks["neck_base"]
    neck = (np.abs(x - neck_top[0]) < figure_width * .11) & (y <= neck_base[1] + edge) & skin_edge
    neck &= y >= neck_top[1]
    assign("Neck_Collarbone_Continuation", neck)
    if separate_neck:
        assign("Neck_Skin", neck & (y <= neck_base[1] - figure_height * .013))

    collar_tip, knot, scarf_tip = (marks[key] for key in ("collar_tip", "scarf_knot", "scarf_tip"))
    collar_domain = _polygon((h, w), (neck_top[0] - figure_width * .11, neck_top[1]), shoulder_r,
                              (shoulder_r[0], shoulder_r[1] + figure_height * .048), collar_tip,
                              (shoulder_l[0], shoulder_l[1] + figure_height * .048), shoulder_l,
                              (neck_top[0] + figure_width * .11, neck_top[1]))
    collar = (collar_domain & _grow(navy & collar_domain & active, max(2, edge * 3))) & ~skin
    collar = region("Collar", collar)
    assign("Sailor_Collar", collar)

    style = options.get("scarf_style", "auto")
    if style not in ("auto", "single", "split", "none"):
        raise ValueError("scarf_style must be auto, single, split or none")
    if style != "none":
        scarf_domain = (np.abs(x - knot[0]) <= figure_width * .24) & (y >= knot[1] - figure_height * .041)
        scarf_domain &= (y <= scarf_tip[1] + edge) & ~skin & ~collar
        red_seed = red & scarf_domain & active
        green_seed = green & scarf_domain & active
        colorful = red_seed | green_seed
        is_colorful = np.count_nonzero(colorful) > max(12, figure_width * figure_height * .001)
        scarf_seed = colorful if is_colorful else navy & scarf_domain & active
        narrow = (np.abs(x - knot[0]) < figure_width * .108) | (y <= knot[1] + edge)
        scarf = (scarf_domain & _grow(scarf_seed, edge)) & (narrow if not is_colorful else True)
        scarf = region("Scarf", scarf)
        knot_region = (np.abs(x - knot[0]) <= figure_width * .037) & (np.abs(y - knot[1]) < figure_height * .010)
        assign("Scarf_Loop", scarf & (y < knot[1]) & ~knot_region)
        tail = scarf & (y >= knot[1]) & ~knot_region
        if style == "split" or (style == "auto" and is_colorful):
            assign("Scarf_Tail_R", tail & (x < knot[0]))
            assign("Scarf_Tail_L", tail & (x >= knot[0]))
        else:
            assign("Scarf_Tail_R", tail)
        assign("Scarf_Knot", scarf & knot_region)

    # Explicit masks are useful at clothing outlines too subtle to infer
    # from color. Resolve ownership only after all guides have been evaluated.
    palettes = {"skin": skin_edge, "navy": navy, "red": red, "green": green, "brown": brown_edge}
    layer_materials = {}
    polygons = options.get("polygons", {})
    for name, material in options.get("polygon_materials", {}).items():
        if name not in polygons or material not in palettes:
            raise ValueError(f"Invalid polygon material for {name}: {material}")
        layer_materials[name] = _grow(palettes[material] & active, edge)
    _apply_polygons(owner, fallback, polygons, active, normalized, layer_materials)
    _assign_below_blouse(owner, max(waist_r[1], waist_l[1]) + figure_height * .025)
    belt = _draw_region(polygons.get("Waist_Belt_Cat", []), active.shape, normalized)
    fills = _overlaps(source, owner, underpaint, figure_width, figure_height, skirt_layers, belt, covered_legs)
    layers = {}
    for index, name in enumerate(BODY_ORDER):
        pixels = owner == index
        if not pixels.any():
            continue
        artwork = np.zeros_like(source)
        artwork[pixels] = source[pixels]
        if name in fills:
            hidden, colour = fills[name]
            artwork[hidden, :3] = colour
            artwork[hidden, 3] = 255
        layers[name] = artwork
    return layers
