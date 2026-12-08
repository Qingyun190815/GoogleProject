"""Source-preserving head separation for the four new Kiyosumi originals.

All annotations use SOURCE pixels; character R means viewer left.  No old
Saki face/eye artwork is reused.  ``infer_head_spec`` supplies hand checked
1024x1536 starting annotations for the saved front originals, scaled with the
input image.  Pass a partial spec to override any of those annotations.

    spec = infer_head_spec(rgba, "hisa")
    result = separate_head_parts(rgba, spec)
    body_mask = (rgba[..., 3] > 0) & ~result.source_mask
    for name, part in result.parts.items():
        # PSDLayer(name, name, part.image, offset_x=part.offset_x,
        #          offset_y=part.offset_y, visible=part.visible)
        ...

Normal layers are an exclusive partition of the input pixels. Underpaint is
added ONLY behind higher opaque original pixels, so neutral RGBA is exact.
If the input has alpha 253/254 throughout (some generated originals do),
normalize opaque interiors BEFORE calling this function to get useful hidden
backing. This module never silently changes the source alpha.

Masks may be source-size boolean arrays, polygons (list of points), or dicts
with ``polygon``, ``polygons``, ``bbox``, ``ellipse``, ``mask``. Optional named
``masks`` override individual part ownership. ``head_mask`` overrides the
entire head/body boundary. ``accessories`` supplies separate named masks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import copy

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


@dataclass
class HeadPart:
    name: str
    image: np.ndarray
    offset_x: int
    offset_y: int
    visible: bool = True
    blend_mode: str = "normal"

    @property
    def bbox(self):
        return (self.offset_x, self.offset_y,
                self.offset_x + self.image.shape[1],
                self.offset_y + self.image.shape[0])

    def full_canvas(self, shape):
        out = np.zeros((*shape[:2], 4), dtype=np.uint8)
        l, t, r, b = self.bbox
        out[t:b, l:r] = self.image
        return out


@dataclass
class HeadSeparation:
    parts: dict[str, HeadPart]
    source_mask: np.ndarray
    neutral_order: tuple[str, ...]
    source_shape: tuple[int, ...]
    diagnostics: dict[str, Any] = field(default_factory=dict)
    spec: dict[str, Any] = field(default_factory=dict)

    def composite_neutral(self):
        canvas = Image.new("RGBA", (self.source_shape[1], self.source_shape[0]))
        for name in self.neutral_order:
            p = self.parts[name]
            if p.visible:
                canvas.alpha_composite(Image.fromarray(p.image), (p.offset_x, p.offset_y))
        return np.array(canvas)

    def as_full_canvas(self, include_hidden=True):
        return {name: p.full_canvas(self.source_shape) for name, p in self.parts.items()
                if include_hidden or p.visible}


def _mask(shape, annotation):
    h, w = shape[:2]
    if annotation is None:
        return np.zeros((h, w), bool)
    if isinstance(annotation, np.ndarray):
        if annotation.shape != (h, w):
            raise ValueError(f"Mask shape {annotation.shape} differs from {(h,w)}")
        return annotation.astype(bool)
    im = Image.new("L", (w, h))
    draw = ImageDraw.Draw(im)
    if isinstance(annotation, dict):
        if "mask" in annotation:
            return _mask(shape, annotation["mask"])
        if "polygons" in annotation:
            for points in annotation["polygons"]:
                draw.polygon([tuple(p) for p in points], fill=255)
        elif "polygon" in annotation:
            draw.polygon([tuple(p) for p in annotation["polygon"]], fill=255)
        elif "ellipse" in annotation:
            draw.ellipse(tuple(annotation["ellipse"]), fill=255)
        elif "bbox" in annotation:
            l, t, r, b = annotation["bbox"]
            draw.rectangle((l, t, r - 1, b - 1), fill=255)
        else:
            raise ValueError("A mask dict requires mask/polygon/polygons/bbox/ellipse")
    else:
        draw.polygon([tuple(p) for p in annotation], fill=255)
    return np.asarray(im) > 0


def _line_mask(shape, points, width):
    im = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(im).line([tuple(p) for p in points], fill=255,
                           width=max(1, int(round(width))), joint="curve")
    return np.array(im) > 0


def _material_mask(rgb, active, spec):
    red_green = rgb[...,0] - rgb[...,1]
    blue_green = rgb[...,2] - rgb[...,1]
    mask = (red_green >= spec.get("minimum_rg", 12)) & (blue_green >= spec.get("minimum_bg", -8))
    if "maximum_bg" in spec:
        mask &= blue_green <= spec["maximum_bg"]
    mask &= active
    dilation = max(0, int(round(spec.get("edge_dilation", 2))))
    return ndimage.binary_dilation(mask, iterations=dilation) if dilation else mask


def _curve(a, b, dip=0, count=25):
    t = np.linspace(0, 1, count)
    return [(float(a[0] * (1-v) + b[0] * v),
             float(a[1] * (1-v) + b[1] * v + 4*v*(1-v)*dip)) for v in t]


def _crop(name, rgba, visible=True):
    yy, xx = np.nonzero(rgba[..., 3])
    if not len(xx):
        return None
    l, t, r, b = int(xx.min()), int(yy.min()), int(xx.max()+1), int(yy.max()+1)
    return HeadPart(name, rgba[t:b, l:r].copy(), l, t, visible)


def _deep_update(base, updates):
    for k, v in updates.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
    return base


def _scale_annotation(value, sx, sy, key=""):
    """Scale the public pixel-coordinate spec, not colors/thresholds."""
    if isinstance(value, dict):
        return {k: _scale_annotation(v, sx, sy, k) for k, v in value.items()}
    if key in {"bbox", "ellipse"}:
        return [value[0]*sx, value[1]*sy, value[2]*sx, value[3]*sy]
    if key in {"polygon", "curve", "closed_curve", "skin_samples", "hair_samples"}:
        return [[p[0]*sx, p[1]*sy] for p in value]
    if key == "polygons":
        return [[[p[0]*sx, p[1]*sy] for p in points] for points in value]
    if key in {"center", "mouth_center", "nose_center"}:
        return [value[0]*sx, value[1]*sy]
    if key in {"width", "height", "iris_rx", "iris_ry", "line_width", "dilate"}:
        return value * (sx if key in {"width", "iris_rx"} else sy)
    if key == "minimum_y":
        return value * sy
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return [_scale_annotation(v, sx, sy) for v in value]
    return value


def _eye(cx, cy, width=50, height=36):
    rx, ry = width/2, height/2
    return {
        "center": [cx, cy], "width": width, "height": height,
        "opening": {"polygon": [[cx-rx,cy-1],[cx-rx*.75,cy-ry*.76],
            [cx-rx*.25,cy-ry],[cx+rx*.4,cy-ry*.92],[cx+rx*.85,cy-ry*.5],
            [cx+rx,cy+1],[cx+rx*.65,cy+ry*.85],[cx,cy+ry],
            [cx-rx*.65,cy+ry*.76]]},
        "iris": {"ellipse": [cx-13,cy-16,cx+13,cy+16]},
        "lash": {"polygon": [[cx-rx-2,cy+1],[cx-rx*.9,cy-ry*.72],
            [cx-rx*.35,cy-ry-5],[cx+rx*.4,cy-ry-5],[cx+rx+3,cy-ry*.4],
            [cx+rx+2,cy+1],[cx+rx*.65,cy-ry*.64],[cx,cy-ry*.76],
            [cx-rx*.6,cy-ry*.4]]},
        "closed_curve": _curve((cx-rx*.9, cy+2), (cx+rx*.9, cy+2), 7),
        "line_width": 2,
    }


def infer_head_spec(source_rgba, character="hisa"):
    """Return editable rapid annotations for the CURRENT saved originals.

    Coordinates scale from 1024x1536. These are not a general face detector;
    diagnostics marks inferred specs as requiring visual inspection.
    """
    key = str(character).lower().replace("_", " ")
    key = next((k for k in ("hisa", "nodoka", "mako", "yuuki") if k in key), key)
    if key not in {"hisa", "nodoka", "mako", "yuuki"}:
        raise ValueError("character must identify Hisa, Nodoka, Mako, or Yuuki")
    if key == "hisa":
        head = [368, 15, 634, 284]
        face = [[438,155],[457,122],[486,87],[519,75],[548,116],[577,141],
                [587,192],[573,235],[552,260],[512,284],[471,265],[445,233],[433,193]]
        neck = [[484,273],[538,272],[541,315],[548,331],[481,331],[484,313]]
        eyes, mouth, nose = (_eye(465,185,49,36),_eye(555,185,49,36)), [512,249], [510,224]
        lower_hair = [
            {"polygon":[[383,205],[430,212],[447,268],[457,306],[448,351],[458,367],
                         [437,365],[414,341],[411,317],[429,275],[396,253]]},
            {"polygon":[[582,204],[625,203],[615,256],[590,286],[593,314],
                         [612,337],[600,357],[573,367],[566,359],[582,333],[565,304],[566,269]]},
        ]
        brows = {"R":{"curve":[[444,151],[461,148],[478,151],[488,156]],"line_width":4},
                 "L":{"curve":[[531,156],[545,151],[562,148],[577,149]],"line_width":4}}
    elif key == "nodoka":
        head = [373, 16, 645, 303]
        face = [[426,162],[449,135],[476,124],[510,122],[546,131],[575,157],
                [587,200],[576,254],[548,282],[511,303],[476,286],[446,261],[433,224]]
        neck = [[482,291],[539,291],[540,331],[547,348],[476,348],[482,329]]
        eyes, mouth, nose = (_eye(460,200,53,40),_eye(555,200,53,40)), [510,266], [509,237]
        lower_hair = [
            {"polygon":[[374,144],[403,161],[404,252],[384,345],[347,427],[320,504],
                         [312,567],[294,609],[264,599],[242,573],[232,540],[236,491],
                         [268,424],[306,352],[329,282],[342,212]]},
            {"polygon":[[638,143],[666,174],[680,252],[704,327],[731,387],[767,460],
                         [785,514],[783,554],[767,581],[741,601],[714,607],[696,579],
                         [704,535],[683,474],[659,416],[637,347],[617,264],[613,182]]},
            {"polygon":[[401,211],[433,213],[433,337],[433,435],[426,500],[408,535],
                         [394,516],[393,447],[397,340]]},
            {"polygon":[[584,211],[615,208],[622,340],[623,442],[621,507],[602,536],
                         [590,511],[594,429],[589,327]]},
        ]
        brows = {"R":{"curve":[[435,151],[453,146],[474,146]],"line_width":3},
                 "L":{"curve":[[534,147],[553,146],[575,151]],"line_width":3}}
    elif key == "mako":
        head = [366, 37, 660, 312]
        face = [[432,174],[455,146],[480,113],[513,108],[547,111],[575,148],
                [591,189],[590,239],[566,276],[515,306],[468,281],[441,249],[430,212]]
        neck = [[486,298],[543,297],[543,332],[550,348],[482,349],[487,332]]
        eyes, mouth, nose = (_eye(472,211,53,38),_eye(557,211,53,38)), [514,268], [514,244]
        lower_hair = []
        brows = {"R":{"curve":[[448,174],[465,168],[480,168],[493,174]],"line_width":4},
                 "L":{"curve":[[535,173],[550,168],[568,169],[579,173]],"line_width":4}}
    else:
        head = [316, 54, 709, 350]
        face = [[431,220],[454,194],[485,181],[514,173],[547,186],[575,208],
                [597,251],[585,302],[560,328],[514,347],[470,330],[445,302],[431,265]]
        neck = [[484,336],[541,337],[542,349],[482,349]]
        eyes, mouth, nose = (_eye(460,247,56,44),_eye(563,247,56,44)), [513,310], [512,285]
        lower_hair = []
        brows = {"R":{"curve":[[438,190],[457,185],[477,190]],"line_width":3},
                 "L":{"curve":[[541,190],[562,185],[584,190]],"line_width":3}}

    left_eye, right_eye = eyes
    cx = (left_eye["center"][0]+right_eye["center"][0])/2
    ey = (left_eye["center"][1]+right_eye["center"][1])/2
    # Hair regions only act on pixels not already classified as skin/features.
    hair_regions = {
        "Hair_Side_Outer_R":{"bbox":[head[0],ey-105,cx-67,head[3]+2]},
        "Hair_Side_Outer_L":{"bbox":[cx+67,ey-105,head[2],head[3]+2]},
        "Hair_Front_R":{"bbox":[cx-88,head[1],cx-18,ey+4]},
        "Hair_Front_L":{"bbox":[cx+18,head[1],cx+88,ey+4]},
        "Hair_Front_Center":{"bbox":[cx-18,head[1],cx+18,ey+24]},
    }
    if key == "hisa":
        hair_regions["Hair_Side_Outer_R"] = {"polygons":[lower_hair[0]["polygon"],
            [[369,110],[435,102],[455,138],[436,211],[435,257],[403,268],[373,217]]]}
        hair_regions["Hair_Side_Outer_L"] = {"polygons":[lower_hair[1]["polygon"],
            [[584,105],[625,109],[633,203],[612,261],[577,267],[576,209]]]}
    if key == "nodoka":
        hair_regions = {"Hair_Pigtail_R":lower_hair[0], "Hair_Pigtail_L":lower_hair[1],
                        **hair_regions,
                        "Hair_Side_Outer_R":lower_hair[2], "Hair_Side_Outer_L":lower_hair[3]}
    result = {"character":key,"inferred":True, "head_region":{"bbox":head},
              "include_regions":lower_hair, "face_region":{"polygon":face},
              "neck_region":{"polygon":neck},"eyes":{"R":left_eye,"L":right_eye},
              "brows":brows,"mouth":{"center":mouth,"width":34,"height":10},
              "nose":{"center":nose,"width":6,"height":8},
              "skin_samples":[[cx,mouth[1]-14],[cx-20,mouth[1]-15],[cx+20,mouth[1]-15]],
              "hair_regions":hair_regions, "accessories":{}}
    if key in {"hisa","nodoka"}:
        # Shoulder-length/pigtail polygons overlap shirt/arm rectangles. Only
        # warm hair material and its 2px ink/AA contour extend source ownership
        # below the head; uniform and skin remain in the body separator.
        result["lower_hair_material"]={"minimum_rg":12,"minimum_bg":-8,"edge_dilation":2}
    if key == "nodoka":
        result["accessories"] = {
            "Hair_Ribbon_R":{"polygon":[[355,59],[383,62],[402,83],[402,117],[381,175],
                                           [367,180],[338,137],[335,124],[357,109],[352,79]]},
            "Hair_Ribbon_L":{"polygon":[[620,75],[645,59],[662,60],[663,106],[684,125],
                                           [670,154],[649,181],[634,173],[615,119]]}}
    elif key == "mako":
        result["ears"] = {"R":{"polygon":[[426,216],[439,211],[449,229],[451,260],
                                            [439,256],[426,244],[422,228]]},
                          "L":{"polygon":[[587,213],[601,217],[607,230],[602,246],
                                            [587,259],[579,257],[582,231]]}}
        result["glasses"] = {"rings":[{"outer":[434,200,506,241],"inner":[439,203,501,236],"minimum_y":213},
                                              {"outer":[522,201,594,242],"inner":[527,204,589,237],"minimum_y":213}],
                              "curves":[[[502,216],[509,212],[518,212],[526,216]],
                                        [[426,211],[438,216]],[[590,216],[602,209]],
                                        [[500,209],[504,217],[501,227]],[[529,209],[524,217],[528,227]]],
                              "line_width":4,"ink_threshold":155}
    elif key == "yuuki":
        result["accessories"] = {"Hair_Clip":{"ellipse":[600,101,650,147]}}
    return _scale_annotation(result, source_rgba.shape[1]/1024, source_rgba.shape[0]/1536)


def separate_head_parts(source_rgba, spec=None, *, character=None, underpaint=True):
    """Separate actual painted neutral pixels and hidden expression artwork.

    Only parts with nonempty artwork are returned. ``neutral_order`` is
    bottom-to-top and excludes default-hidden alternatives. Full source-size
    ``source_mask`` is the exact head/body partition, including long tails.
    """
    src = np.asarray(source_rgba)
    if src.ndim != 3 or src.shape[2] != 4 or src.dtype != np.uint8:
        raise ValueError("source_rgba must be uint8 HxWx4")
    spec = copy.deepcopy(spec or {})
    if character is not None or "character" in spec:
        preset = infer_head_spec(src, character or spec["character"])
        spec = _deep_update(preset, spec)
    elif not spec:
        raise ValueError("Provide a spec or character name")
    shape = src.shape
    active = src[...,3] > 0
    rgb = src[...,:3].astype(np.float32)
    lum = rgb.mean(2)
    domain = _mask(shape, spec.get("head_region", spec.get("head_polygon")))
    extension=np.zeros(shape[:2],bool)
    for region in spec.get("include_regions", spec.get("include_polygons", [])):
        extension |= _mask(shape, region)
    material_spec=spec.get("lower_hair_material")
    if material_spec:
        extension &= _material_mask(rgb, active, material_spec)
    domain|=extension
    face_domain = _mask(shape, spec.get("face_region", spec.get("face_polygon")))
    neck = _mask(shape, spec.get("neck_region", spec.get("neck_polygon")))
    domain |= face_domain | neck
    accessories = {}
    for name, entry in spec.get("accessories", {}).items():
        mask = _mask(shape, entry)
        if isinstance(entry, dict) and "material" in entry:
            mask &= _material_mask(rgb, active, entry["material"])
        accessories[name] = mask
        domain |= mask
    if "head_mask" in spec:
        domain = _mask(shape, spec["head_mask"])
    for region in spec.get("exclude_regions", []):
        domain &= ~_mask(shape, region)
    source_mask = domain & active
    if not source_mask.any():
        raise ValueError("Head region contains no nontransparent source pixels")

    sample_points = spec.get("skin_samples", [])
    samples = [rgb[int(np.clip(round(y),0,shape[0]-1)),int(np.clip(round(x),0,shape[1]-1))]
               for x,y in sample_points]
    color = np.median(samples,axis=0) if samples else np.array([247,213,195],np.float32)
    # This material test excludes green/brown/pink fringe from the face domain.
    delta = np.linalg.norm(rgb-color,axis=2)
    skin = (delta<float(spec.get("skin_tolerance",78))) & (rgb[...,0]>rgb[...,1]+4)
    skin &= rgb[...,1]>rgb[...,2]+3
    face_core = skin & face_domain & source_mask
    face = ndimage.binary_fill_holes(face_core)
    face = ndimage.binary_dilation(face, iterations=max(1,int(round(shape[0]/768))))
    face &= face_domain & source_mask
    owner: dict[str,np.ndarray] = {"Hair_Back":source_mask.copy(), "Neck_Skin":neck&source_mask,
                                  "Face_Base":face}
    for side in ("R","L"):
        if side in spec.get("ears",{}):
            owner[f"Ear_{side}"] = _mask(shape,spec["ears"][side])&source_mask

    eyes = spec.get("eyes",{})
    openings, irises, eye_windows = {}, {}, {}
    for side, eye in eyes.items():
        opening = _mask(shape,eye.get("opening",eye.get("opening_polygon"))) & source_mask
        cx,cy=eye["center"];ew,eh=eye.get("width",50),eye.get("height",36)
        window=_mask(shape,{"bbox":[cx-ew*.63,cy-eh*.94,cx+ew*.63+1,cy+eh*.72+1]})
        eye_windows[side]=window
        # Claim the original lower outline AND detached upper-lid crease,
        # including their AA. Leaving either on Face_Base creates a second
        # eye arc at blink=0. Hair/eyebrow material outside the face is excluded.
        skin_lum=float(np.mean(color))
        ygrid=np.arange(shape[0])[:,None]
        # A lower iris connected to a fringe through the upper lash need not
        # form a closed skin-component hole. Use the anatomical face polygon
        # below eye center as well, otherwise a blue/black lower arc can remain
        # on a static hair partition.
        eye_face=face|(face_domain&(ygrid>=cy-eh*.08))
        material=eye_face&window&((lum<skin_lum-15)|((rgb.max(2)-rgb.min(2)<20)&(rgb.min(2)>175)))
        material=ndimage.binary_dilation(material,iterations=1)&window&eye_face
        opening|=material
        iris = _mask(shape,eye.get("iris",eye.get("iris_polygon"))) & opening
        highlight = iris & (rgb.min(2)>float(eye.get("highlight_threshold",211)))
        lash = _mask(shape,eye.get("lash",eye.get("lash_polygon"))) & source_mask
        lash &= lum<float(eye.get("ink_threshold",125))
        upper_ink=material&(ygrid<cy-eh*.22)&(lum<skin_lum-15)
        lash|=ndimage.binary_dilation(upper_ink,iterations=1)&window&face
        if eye.get("exclude") is not None:
            excluded = _mask(shape,eye["exclude"])
            opening &= ~excluded; iris &= ~excluded; highlight &= ~excluded; lash &= ~excluded
        openings[side],irises[side] = opening,iris
        owner[f"Eye_{side}_Sclera"] = opening
        owner[f"Eye_{side}_Iris_Base"] = iris
        owner[f"Eye_{side}_Highlight_Main"] = highlight
        owner[f"Eye_{side}_Eyelash_Upper"] = lash

    for prefix,key in (("Mouth_Closed","mouth"),("Nose_Point","nose")):
        entry=spec.get(key)
        if entry:
            if "mask" in entry or "polygon" in entry:
                mask=_mask(shape,entry)
            else:
                cx,cy=entry["center"]; w,h=entry.get("width",10),entry.get("height",8)
                mask=_mask(shape,{"bbox":[cx-w/2,cy-h/2,cx+w/2+1,cy+h/2+1]})
                mask &= lum<float(entry.get("ink_threshold",205))
            owner[prefix]=mask&source_mask

    for side,entry in spec.get("brows",{}).items():
        mask = (_line_mask(shape,entry["curve"],entry.get("line_width",3)) if "curve" in entry
                else _mask(shape,entry))
        # A local contrast filter avoids lifting an entire dark hair band.
        local=ndimage.median_filter(lum,size=(max(3,int(round(shape[0]/180))|1),1))
        owner[f"Brow_{side}"] = mask & source_mask & (lum<float(entry.get("ink_threshold",175)))
        if entry.get("contrast_threshold") is not None:
            owner[f"Brow_{side}"] &= local-lum>float(entry["contrast_threshold"])

    # Hair domains never take facial features/skin or neck. User part masks
    # below can override this for difficult interleaving locks.
    protected=np.zeros(shape[:2],bool)
    for name,mask in owner.items():
        if name!="Hair_Back": protected|=mask
    for name,region in spec.get("hair_regions",{}).items():
        owner[name]=_mask(shape,region)&source_mask&~protected
    for name,mask in accessories.items():
        owner[name]=mask&source_mask
    glasses=spec.get("glasses")
    if glasses:
        glass=np.zeros(shape[:2],bool)
        for ring in glasses.get("rings",[]):
            ring_mask=_mask(shape,{"ellipse":ring["outer"]})&~_mask(shape,{"ellipse":ring["inner"]})
            if "minimum_y" in ring:
                ring_mask&=np.arange(shape[0])[:,None]>=ring["minimum_y"]
            glass|=ring_mask
        for curve in glasses.get("curves",[]):
            glass|=_line_mask(shape,curve,glasses.get("line_width",3))
        if "mask" in glasses or "polygon" in glasses:
            glass|=_mask(shape,glasses)
        glass &= lum<float(glasses.get("ink_threshold",155))
        owner["Glasses_Frame"]=glass&source_mask
    for name,region in spec.get("masks",{}).items():
        owner[name]=_mask(shape,region)&source_mask

    standard=["Hair_Back","Neck_Skin","Ear_R","Ear_L","Face_Base","Mouth_Closed","Nose_Point",
              "Eye_R_Sclera","Eye_R_Iris_Base","Eye_R_Highlight_Main",
              "Eye_L_Sclera","Eye_L_Iris_Base","Eye_L_Highlight_Main",
              "Hair_Pigtail_R","Hair_Pigtail_L","Hair_Side_Outer_R","Hair_Side_Outer_L",
              "Hair_Tuft_R","Hair_Front_R","Hair_Front_L","Hair_Front_Center",
              "Eye_R_Eyelash_Upper","Eye_L_Eyelash_Upper","Brow_R","Brow_L"]
    order=[name for name in standard if name in owner]
    order += [name for name in owner if name not in order]
    if "order" in spec:
        requested=list(spec["order"])
        if set(requested)!=set(owner) or len(requested)!=len(set(requested)):
            raise ValueError("spec.order must list every neutral part exactly once")
        order=requested
    # Painter's order establishes exclusive source ownership.
    labels=np.full(shape[:2],-1,np.int16)
    for i,name in enumerate(order): labels[owner[name]]=i
    if np.any(source_mask&(labels<0)):
        raise RuntimeError("Unassigned source pixels")
    layers={}
    for i,name in enumerate(order):
        layer=np.zeros_like(src); selected=(labels==i)&source_mask
        layer[selected]=src[selected];layers[name]=layer

    hidden_counts={}
    def backfill(name,mask,color_or_image):
        if not underpaint or name not in layers:return
        # Original topmost alpha=255 is a necessary condition for adding
        # backing without changing the neutral composite's alpha/RGB.
        mask=mask&source_mask&(src[...,3]==255)&(labels>order.index(name))
        if not mask.any():return
        lay=layers[name]
        lay[mask,:3] = color_or_image[mask] if np.asarray(color_or_image).ndim==3 else color_or_image
        lay[mask,3]=255
        hidden_counts[name]=int(mask.sum())

    clean_skin=face_core&(delta<45)&(rgb[...,0]>220)&(rgb[...,1]>175)
    for window in eye_windows.values():
        clean_skin&=~ndimage.binary_dilation(window,iterations=3)
    for name,mask in owner.items():
        if name!="Face_Base" and not name.startswith("Hair_"):clean_skin&=~mask
    # Normalized Gaussian interpolation from clean skin avoids repeating the
    # original rim/crease or Voronoi blotches beneath a closed eyelid.
    # Work within the face crop; full-body Gaussian filters waste memory/time.
    if clean_skin.any():
        yy,xx=np.nonzero(face_domain)
        l,t,r,b=int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)
        known=clean_skin[t:b,l:r].astype(np.float32)
        sigma=max(2,(r-l)*.065)
        weight=ndimage.gaussian_filter(known,sigma=sigma)
        fallback=np.median(src[clean_skin,:3],axis=0)
        skin_fill=src[...,:3].copy()
        for channel in range(3):
            summed=ndimage.gaussian_filter(src[t:b,l:r,channel].astype(np.float32)*known,sigma=sigma)
            interpolated=np.divide(summed,weight,out=np.full_like(summed,float(fallback[channel])),where=weight>1e-6)
            skin_fill[t:b,l:r,channel]=np.clip(np.rint(interpolated),0,255).astype(np.uint8)
    else:
        skin_fill=np.broadcast_to(np.clip(color,0,255).astype(np.uint8),src[...,:3].shape)
    backfill("Face_Base",face_domain,skin_fill)
    for side in eyes:
        sclera=f"Eye_{side}_Sclera"; iris=f"Eye_{side}_Iris_Base"
        white=src[(labels==order.index(sclera))&(lum>180),:3]
        white_color=np.median(white,axis=0).astype(np.uint8) if len(white) else (250,248,246)
        backfill(sclera,openings[side],white_color)
        known=(labels==order.index(iris))&(lum<210)
        if known.any():
            near=ndimage.distance_transform_edt(~known,return_distances=False,return_indices=True)
            backfill(iris,irises[side],src[near[0],near[1],:3])

    parts={name:p for name in order if (p:=_crop(name,layers[name])) is not None}
    neutral_order=tuple(name for name in order if name in parts)
    # Closed lids and mouth interior are optional new artwork only. Keep all
    # of it hidden at rest; native neutral expression remains unchanged.
    for side,eye in eyes.items():
        if "closed_curve" not in eye:continue
        line=np.zeros_like(src)
        mask=_line_mask(shape,eye["closed_curve"],eye.get("line_width",2))
        native=src[(labels==order.index(f"Eye_{side}_Eyelash_Upper"))&(lum<100),:3]
        ink=np.median(native,axis=0).astype(np.uint8) if len(native) else (48,36,35)
        line[mask,:3]=ink;line[mask,3]=255
        p=_crop(f"Eye_{side}_Closed",line,False)
        if p:parts[p.name]=p
    mouth=spec.get("mouth")
    if mouth and "center" in mouth:
        cx,cy=mouth["center"]; mw=mouth.get("width",34)*.82; mh=max(10,mw*.66)
        cavity=_mask(shape,{"ellipse":[cx-mw/2,cy-1,cx+mw/2,cy+mh]})
        tongue=_mask(shape,{"ellipse":[cx-mw*.34,cy+mh*.63,cx+mw*.34,cy+mh*1.13]})&cavity
        teeth=_mask(shape,{"bbox":[cx-mw*.38,cy-1,cx+mw*.38,cy+max(2,mh*.19)]})&cavity
        for name,mask,color_value in (("Mouth_Cavity",cavity,(85,33,40)),
                                      ("Mouth_Tongue",tongue,(206,111,124)),
                                      ("Mouth_Teeth",teeth,(255,246,235))):
            a=np.zeros_like(src);a[mask,:3]=color_value;a[mask,3]=255
            p=_crop(name,a,False)
            if p:parts[name]=p

    result=HeadSeparation(parts,source_mask,neutral_order,tuple(shape),
                          {"character":spec.get("character"),"annotations_inferred":bool(spec.get("inferred",False)),
                           "source_pixels":int(source_mask.sum()),"underpaint_pixels":hidden_counts,
                           "fully_opaque_head_pixels":int((source_mask&(src[...,3]==255)).sum()),
                           "part_pixel_counts":{n:int((p.image[...,3]>0).sum()) for n,p in parts.items()},
                           "side_convention":"R = viewer left; coordinates are source pixels"},spec)
    expected=np.zeros_like(src);expected[source_mask]=src[source_mask]
    actual=result.composite_neutral()
    # Transparent RGB has no visible meaning; preserve all nonzero-alpha RGBA.
    error=np.abs(actual.astype(np.int16)-expected.astype(np.int16))
    error[expected[...,3]==0,:3]=0
    result.diagnostics["neutral_max_channel_error"]=int(error.max())
    result.diagnostics["neutral_changed_pixels"]=int((error>0).any(2).sum())
    if error.max():
        raise RuntimeError(f"Neutral source reconstruction failed: max error {error.max()}")
    return result
