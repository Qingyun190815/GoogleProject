"""Source-resolution, source-preserving V4 head separation.

Normal artwork is a pixel partition of the 1254-square generated head.  No jaw,
eye opening, iris or pupil is procedurally redrawn.  Only covered areas beneath
movable facial features/brows receive underpaint. Coordinates are source pixels.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

SOURCE_SIZE = (1254, 1254)
LANDMARKS = {
    "eye_r": (503.0, 649.0),
    "eye_l": (790.0, 649.0),
    "crown": (618.5, 54.0),
    "chin": (649.0, 998.0),
    "nose": (645.5, 767.5),
    "mouth": (647.0, 860.0),
    "neck_bottom": (647.0, 1161.0),
}
NORMAL_ORDER = [
    "Hair_Back", "Neck_Skin", "Ear_R", "Ear_L", "Face_Base",
    "Eye_R_Sclera", "Eye_R_Iris_Base", "Eye_R_Highlight_Main", "Eye_R_Eyelash_Upper",
    "Eye_L_Sclera", "Eye_L_Iris_Base", "Eye_L_Highlight_Main", "Eye_L_Eyelash_Upper",
    "Mouth_Closed", "Nose_Point", "Hair_Side_Outer_R", "Hair_Side_Outer_L",
    "Hair_Tuft_R", "Hair_Front_R", "Hair_Front_L", "Hair_Front_Center",
    "Brow_R", "Brow_L",
]


def _poly(shape, points):
    im = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(im).polygon(points, fill=255)
    return np.asarray(im) > 0


def _ellipse(shape, box):
    im = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(im).ellipse(box, fill=255)
    return np.asarray(im) > 0


def _source_part(source, mask):
    out = np.zeros_like(source)
    out[mask] = source[mask]
    return out


def _underpaint(part, mask, colors):
    bg = np.zeros_like(part)
    if np.asarray(colors).ndim == 1:
        bg[..., :3] = colors
    else:
        bg[..., :3] = colors
    bg[..., 3] = np.where(mask, 255, 0).astype(np.uint8)
    out = np.asarray(Image.alpha_composite(Image.fromarray(bg), Image.fromarray(part))).copy()
    out[out[...,3] == 0,:3] = 0
    return out


def separate_head_v4(source_rgba: np.ndarray) -> dict[str, np.ndarray]:
    """Return 23 normal RGBA parts in the original 1254-square coordinates."""
    src = np.asarray(source_rgba, dtype=np.uint8)
    if src.shape != (1254, 1254, 4):
        raise ValueError(f"V4 head requires 1254x1254 RGBA, got {src.shape}")
    h, w = src.shape[:2]
    y, x = np.mgrid[:h,:w]
    rgb = src[..., :3].astype(np.int16)
    r, g, b = rgb.transpose(2,0,1)
    active = src[...,3] > 0
    visible = src[...,3] > 128
    shape = src.shape

    # Skin components identify the original painted cheek/jaw, ears and neck.
    # The 3px source expansion includes the actual ink contour and antialiasing;
    # it does not create a new contour or sample from V3 geometry.
    skin = (r > 160) & (g > 100) & (r-b > 33) & (g-b > 12) & visible
    components, _ = ndimage.label(skin)
    face_id = components[810,646]
    neck_id = components[1090,646]
    ear_r_id = components[750,350]
    ear_l_id = components[750,922]
    if not all((face_id, neck_id, ear_r_id, ear_l_id)):
        raise ValueError("Saved V4 head landmarks no longer identify painted skin")

    face_core = components == face_id
    # Separate bright forehead skin wedges belong to the face as well.
    strong_skin = (r > 200) & (g > 158) & (b > 128) & (g-b > 13) & (r-b > 33)
    face_core |= strong_skin & (y > 380) & (y < 620) & (x > 380) & (x < 904) & visible
    face_region = ndimage.binary_dilation(ndimage.binary_fill_holes(face_core), iterations=3)
    ear_r = ndimage.binary_dilation(ndimage.binary_fill_holes(components == ear_r_id), iterations=3)
    ear_l = ndimage.binary_dilation(ndimage.binary_fill_holes(components == ear_l_id), iterations=3)
    neck = ndimage.binary_dilation(ndimage.binary_fill_holes(components == neck_id), iterations=3)

    # Label ownership is exclusive: every source pixel appears in one normal
    # part, before hidden underpaint is added underneath it.
    names = list(NORMAL_ORDER)
    ids = {name:i+1 for i,name in enumerate(names)}
    owner = np.full((h,w), ids["Hair_Back"], dtype=np.uint8)
    owner[neck & active] = ids["Neck_Skin"]
    owner[ear_r & active] = ids["Ear_R"]
    owner[ear_l & active] = ids["Ear_L"]
    owner[face_region & active] = ids["Face_Base"]

    # Skin-colour connectivity cannot cross the ear's dark inner contour.
    # Preserve that original ink in the anatomical ear, rather than leaving
    # a detached black/brown island on the back-hair layer.
    ear_inner_r = (x>=383)&(x<=423)&(y>=716)&(y<=763)
    ear_inner_l = ((x>=871)&(x<=911)&(y>=716)&(y<=763)) | ((x>=859)&(x<=895)&(y>=761)&(y<=792))
    remaining = owner == ids["Hair_Back"]
    owner[remaining & ear_inner_r & active] = ids["Ear_R"]
    owner[remaining & ear_inner_l & active] = ids["Ear_L"]
    # Below the last nape tips, the complete source contour belongs to the
    # neck, including its dark outline and low-alpha generation edge pixels.
    # This allows the builder's neck transition to affect the whole contour.
    lower_neck = (y>=1040)&(x>=475)&(x<=820)&active
    owner[lower_neck & (owner==ids["Hair_Back"])] = ids["Neck_Skin"]

    eye_masks = {}
    iris_masks = {}
    highlight_masks = {}
    lash_masks = {}
    crease_hair = np.zeros((h,w),dtype=bool)
    crease_background = src[...,:3].copy()
    # Thin native eyelid creases are darker than their vertical neighbours.
    # Extract those strokes, rather than claiming a rectangular skin/hair patch.
    crease_delta = np.zeros((h,w),dtype=np.float32)
    crease_rgb = src[534:576,385:906,:3].astype(np.float32)
    crease_median = ndimage.median_filter(crease_rgb,size=(9,1,1))
    crease_background[534:576,385:906] = np.rint(crease_median).astype(np.uint8)
    crease_delta[534:576,385:906] = np.mean(
        crease_median-crease_rgb,axis=2)
    # Polygon boundaries only decide source-pixel ownership. The pixels and
    # their curved native eye/iris edges are copied, not drawn from polygons.
    for side, shift in (("R",0),("L",286)):
        def poly(points):
            # The opening is mirrored around x=646.5. Translating its shape
            # put the outer canthus on the wrong side of the iris and left a
            # stationary crescent of source sclera/lash on the face.
            return _poly(shape, [(1293-px if side=="L" else px,py) for px,py in points])
        eye = poly([(393,646),(405,615),(423,591),(449,576),(478,566),
                    (512,566),(542,577),(564,594),(576,625),
                    (566,652),(553,684),(540,714),(517,721),
                    (480,721),(455,711),(432,688),(413,663)])
        iris = poly([(461,580),(538,580),(550,608),(552,646),
                     (548,687),(540,716),(530,720),(481,720),
                     (466,714),(457,687),(454,646),(455,606)])
        iris &= eye
        lash = poly([(390,651),(399,623),(414,597),(437,579),
                     (463,568),(490,563),(520,568),(549,580),
                     (570,600),(579,628),(569,625),(564,612),
                     (552,602),(536,590),(510,585),(488,585),
                     (462,591),(441,602),(425,620),(414,647),
                     (410,670),(412,681),(403,668)])
        upper_rim = poly([(390,651),(399,623),(414,597),(437,576),
                          (463,562),(490,557),(520,559),(549,569),
                          (570,586),(582,615),(581,635),(565,626),
                          (548,602),(520,589),(486,589),(450,605),
                          (424,635),(411,678),(400,667)])
        # The top arch extends several pixels above the original coarse
        # polygon. Claim its ink only, not the brown fringe beside that arch.
        rim_ink = upper_rim & (r<90)
        lash |= ndimage.binary_dilation(rim_ink,iterations=1)&upper_rim
        crease_zone = poly([(450,535),(535,535),(574,552),(582,574),
                            (566,571),(540,559),(473,560),(450,552)])
        crease_ink = crease_zone & (crease_delta>5.0) & (r<225)
        crease = ndimage.binary_dilation(crease_ink,iterations=1) & crease_zone
        lash |= crease
        crease_hair |= crease & (y<565) & (crease_background[...,0]<220) & (crease_background[...,1]<180)
        # Claim all native neutral white/grey antialiasing around the opening.
        # Warm skin and brown fringe fail this material test; no box of hair
        # is removed. The highlights are assigned their own part below.
        eye_window = ((x>=390)&(x<=579)&(y>=565)&(y<=725)) if side=="R" else ((x>=714)&(x<=902)&(y>=565)&(y<=725))
        native_white = eye_window & (r>170)&(g>168)&(b>165)&(np.abs(r-g)<23)&(np.abs(g-b)<20)
        eye |= ndimage.binary_dilation(native_white,iterations=1)&eye_window
        if side == "L":
            # The native right eye is a few pixels narrower at the outer tip.
            eye &= x < 896
            lash &= x < 899
        hl_zone = _ellipse(shape,(450+shift,633,481+shift,664))
        hl = hl_zone & (r > 203) & (g > 200) & (b > 190)
        hl = ndimage.binary_dilation(hl,iterations=1) & hl_zone
        eye_masks[side], iris_masks[side] = eye, iris
        highlight_masks[side], lash_masks[side] = hl, lash
        owner[eye & active] = ids[f"Eye_{side}_Sclera"]
        owner[iris & active] = ids[f"Eye_{side}_Iris_Base"]
        owner[hl & active] = ids[f"Eye_{side}_Highlight_Main"]
        owner[lash & active] = ids[f"Eye_{side}_Eyelash_Upper"]

    mouth_zone = (x >= 609) & (x <= 686) & (y >= 850) & (y <= 870)
    mouth = ndimage.binary_dilation(mouth_zone & (r < 225),iterations=1) & mouth_zone
    nose_zone = (x >= 638) & (x <= 653) & (y >= 756) & (y <= 780)
    nose = ndimage.binary_dilation(nose_zone & (r < 220),iterations=1) & nose_zone
    owner[mouth & active] = ids["Mouth_Closed"]
    owner[nose & active] = ids["Nose_Point"]

    # Extract the original thin eyebrows, including where they cross a fringe.
    # Vertical median underpaint restores the hair colour under that fine ink.
    source_float = src[..., :3].astype(np.float32)
    median = source_float.copy()
    median[450:526,340:950] = ndimage.median_filter(source_float[450:526,340:950],size=(9,1,1))
    delta = np.mean(median-source_float,axis=2)
    brows = {}
    for side, center, span in (("R",509,155),("L",785,140)):
        curve = 466 + ((x-center)/span)**2*49
        band = (np.abs(y-curve)<8) & (y>=456) & (y<=521)
        band &= (x>=350)&(x<=573) if side == "R" else (x>=702)&(x<=927)
        mask = ndimage.binary_dilation((delta>7)&band,iterations=1)&band
        brows[side] = mask
        owner[mask & active] = ids[f"Brow_{side}"]

    # All remaining source pixels are hair, apart from low-opacity residue
    # which stays assigned to the back layer rather than being discarded.
    hair_owner = owner == ids["Hair_Back"]
    tuft = _poly(shape,[(70,654),(114,540),(203,424),(318,350),
                       (365,350),(327,418),(217,512),(117,608)])
    front_hair = hair_owner & (y<721)
    owner[front_hair & (x<426)] = ids["Hair_Side_Outer_R"]
    owner[front_hair & (x>875)] = ids["Hair_Side_Outer_L"]
    owner[front_hair & (x>=426) & (x<=590)] = ids["Hair_Front_R"]
    owner[front_hair & (x>=710) & (x<=875)] = ids["Hair_Front_L"]
    owner[front_hair & (x>=591) & (x<=709)] = ids["Hair_Front_Center"]
    owner[hair_owner & tuft] = ids["Hair_Tuft_R"]
    parts = {name:_source_part(src,(owner==ident)&active) for name,ident in ids.items()}

    # Closest original clean skin retains its native warm gradient in hidden
    # holes. Visible painted skin, blush, shading and jaw ink remain untouched.
    known_skin = face_core & strong_skin & (r>235) & (g>175) & ~mouth & ~nose
    # Exclude ink/skin antialiasing samples before interpolating hidden skin.
    # Normal pixels outside the holes never use this reconstructed colour.
    known_skin &= ndimage.binary_erosion(face_core,iterations=3)
    weights = ndimage.gaussian_filter(known_skin.astype(np.float32),sigma=34)
    skin_fill = np.zeros_like(src[...,:3])
    skin_median = np.median(src[known_skin,:3],axis=0)
    for c in range(3):
        summed = ndimage.gaussian_filter(src[...,c].astype(np.float32)*known_skin,sigma=34)
        interp = np.divide(summed,weights,out=np.full_like(summed,float(skin_median[c])),where=weights>1e-6)
        skin_fill[...,c] = np.clip(np.rint(interp),0,255).astype(np.uint8)
    face_holes = mouth | nose
    for side in ("R","L"):
        face_holes |= eye_masks[side] | lash_masks[side]
    face_holes &= visible
    face_holes &= ~crease_hair
    parts["Face_Base"] = _underpaint(parts["Face_Base"],face_holes,skin_fill)
    # A crease crossing a fringe needs hair backing when the eye is hidden.
    # Keep it on the back layer, below the eye group, so source registration
    # does not bake the original eye stroke back into a foreground hair part.
    parts["Hair_Back"] = _underpaint(parts["Hair_Back"],crease_hair&visible,crease_background)

    for side in ("R","L"):
        iris, eye = iris_masks[side], eye_masks[side]
        # A genuine whole white opening behind the movable native iris.
        covered = iris & ~lash_masks[side]
        parts[f"Eye_{side}_Sclera"] = _underpaint(parts[f"Eye_{side}_Sclera"],covered,(250,248,247))
        # Restore native row colours only under the removed white glint.
        native_iris = parts[f"Eye_{side}_Iris_Base"]
        repaired = source_float.copy()
        glint = highlight_masks[side] & iris
        for row in range(631,667):
            valid = iris[row] & ~glint[row] & (r[row]<190) & (r[row]>35)
            color = np.median(src[row,valid,:3],axis=0) if valid.any() else (90,30,27)
            repaired[row,glint[row]] = color
        parts[f"Eye_{side}_Iris_Base"] = _underpaint(native_iris,glint,repaired.astype(np.uint8))

    # Determine which hair source partition lay under each extracted brow.
    # Never paint a source eyebrow into a static hair layer as a duplicate.
    hair_names = [k for k in NORMAL_ORDER if k.startswith("Hair_")]
    for side,mask in brows.items():
        for name in hair_names:
            if name == "Hair_Back":
                domain = (y>=721)
            elif name == "Hair_Tuft_R":
                domain = tuft
            elif name == "Hair_Side_Outer_R":
                domain = (x<426)&~tuft
            elif name == "Hair_Side_Outer_L":
                domain = (x>875)&~tuft
            elif name == "Hair_Front_R":
                domain = (x>=426)&(x<=590)&~tuft
            elif name == "Hair_Front_L":
                domain = (x>=710)&(x<=875)&~tuft
            else:
                domain = (x>=591)&(x<=709)&~tuft
            hidden = mask & domain & ~face_region & visible
            if hidden.any():
                parts[name] = _underpaint(parts[name],hidden,median.astype(np.uint8))
        skin_brow = mask & face_region & visible
        if skin_brow.any():
            parts["Face_Base"] = _underpaint(parts["Face_Base"],skin_brow,skin_fill)

    # Optional artwork is deliberately separate from NORMAL_ORDER. Builders
    # must hide these alternatives at rest; the source eye/mouth stays intact.
    for side,shift in (("R",0),("L",286)):
        im = Image.new("RGBA",(w,h))
        d = ImageDraw.Draw(im)
        control = [(1293-px if side=="L" else px,py) for px,py in
                   [(400,642),(422,659),(448,673),(479,681),
                    (513,682),(542,674),(565,659)]]
        d.line(control,fill=(45,28,22,255),width=5,joint="curve")
        parts[f"Eye_{side}_Closed"] = np.asarray(im).copy()
    cavity_mask = _ellipse(shape,(618,849,677,894))
    cavity = np.zeros_like(src)
    cavity[...,:3] = (87,31,38)
    cavity[...,3] = np.where(cavity_mask,255,0).astype(np.uint8)
    parts["Mouth_Cavity"] = cavity
    tongue = np.zeros_like(src)
    tongue[...,:3] = (205,111,122)
    tongue[...,3] = np.where(_ellipse(shape,(630,878,669,900))&cavity_mask,255,0).astype(np.uint8)
    parts["Mouth_Tongue"] = tongue
    teeth = np.zeros_like(src)
    teeth[...,:3] = (255,246,235)
    teeth[...,3] = np.where((x>624)&(x<672)&(y>850)&(y<861)&cavity_mask,255,0).astype(np.uint8)
    parts["Mouth_Teeth"] = teeth
    blush = np.zeros_like(src)
    blush[...,:3] = (230,116,120)
    glow = np.zeros((h,w),dtype=np.float32)
    for cx in (481,807):
        glow += .25*np.exp(-(((x-cx)/85.0)**2+((y-780)/39.0)**2))
    blush[...,3] = np.rint(np.clip(glow*face_region,0,1)*255).astype(np.uint8)
    blush[blush[...,3]==0,:3] = 0
    parts["Shy_Blush"] = blush
    return parts
