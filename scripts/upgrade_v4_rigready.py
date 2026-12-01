r"""
Step 1-3 for V4 Live2D Rigging Pipeline:
Reads the user's exact `Saki_Miyanaga_Reference4View_V4_Live2D.psd` (3072x5504, 54 art layers),
retains V4's native visible facial and hair artwork using exact pixel transfers,
adds hidden anti-clipping backing, and provides HD oral cavity anti-aliasing plus
enriched Soft Shy/Blush expression layers:

1. `Face_Base`: Fills the jagged bangs-cutout forehead smoothly up to crown root (invisible at rest,
   prevents white holes when bangs sway in Live2D physics!).
2. `Hair_Back`: Fills the hollow center behind head & neck with matching dusty-brown back-hair tone
   while keeping V4's exact pointed neck tips intact (prevents holes during +-30 deg head turns!).
3. `Hair_Side_Outer_R`: Repairs the diagonal white cutout slot directly behind `Hair_Tuft_R` so
   bouncing the signature left side tuft never reveals a white slash!
4. `Mouth_Cavity`, `Mouth_Tongue`, `Mouth_Teeth`: Supersampled anti-aliased crisp upgrade matched
   to V4's exact mouth coordinates (eliminates stair-stepping pixels!).
5. `Expr_Shy_Face` & `Expr_Shy_Top`: Keeps V4's original `Shy_Blush` and adds optional crisp
   `Shy_Blush_Lines`, `Shy_Eye_TearGlow_L/R` (Add), `Shy_Brows_Worried`, and `Shy_Steam_Puffs`.
6. Exports:
   - `d:\GoogleProject\output\Saki_Miyanaga_V4_RigReady_Live2D.psd` (strict RLE verified!)
   - `d:\GoogleProject\v4_rig_previewer\assets\` (original-resolution cropped PNGs + exact half-scale logical coordinates)
   - `d:\GoogleProject\output\previews\v4_rigready_before_after.png` (visual QA comparison!)
"""

from __future__ import annotations
import json
import os
import struct
import time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from psd_writer import PSDGroup, PSDLayer, composite_nodes_rgba, save_psd
from build_saki_v2_psd import verify_psd_strict


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_V4_PSD = str(PROJECT_ROOT / "output/Saki_Miyanaga_Reference4View_V4_Live2D.psd")
OUT_RIGREADY_PSD = str(PROJECT_ROOT / "output/Saki_Miyanaga_V4_RigReady_Live2D.psd")
PREVIEW_DIR = str(PROJECT_ROOT / "output/previews")
PREVIEWER_DIR = str(PROJECT_ROOT / "v4_rig_previewer")
ASSETS_DIR = os.path.join(PREVIEWER_DIR, "assets", "layers")


def _dec_packbits(buf: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(buf)
    while i < n:
        b = buf[i]
        i += 1
        if b < 128:
            c = b + 1
            out.extend(buf[i : i + c])
            i += c
        elif b > 128:
            out.extend([buf[i]] * (257 - b))
            i += 1
    return bytes(out)


def read_psd_tree_full(path: str):
    """Parse V4 PSD into full-canvas (H, W, 4) RGBA dict + exact hierarchical structure."""
    data = open(path, "rb").read()
    sig, ver, _, ch, H, W, depth, cm = struct.unpack(">4sH6sHIIHH", data[:26])
    pos = 26
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
    pos += 8
    lcnt = abs(struct.unpack(">h", data[pos : pos + 2])[0])
    pos += 2

    recs = []
    for _ in range(lcnt):
        t, l, b, r, nch = struct.unpack(">iiiiH", data[pos : pos + 18])
        pos += 18
        chs = [struct.unpack(">hI", data[pos + k * 6 : pos + k * 6 + 6]) for k in range(nch)]
        pos += nch * 6
        bm_sig, bm_key, opacity, clipping, flags, filler, extra_len = struct.unpack(">4s4sBBBBI", data[pos : pos + 16])
        pos += 16
        extra_end = pos + extra_len
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]
        plen = data[pos]
        pname = data[pos + 1 : pos + 1 + plen].decode("latin1", errors="replace")
        pos += ((1 + plen + 3) // 4) * 4
        uname = pname
        lsct = None
        while pos + 12 <= extra_end:
            _, akey, alen = struct.unpack(">4s4sI", data[pos : pos + 12])
            pos += 12
            apay = data[pos : pos + alen]
            pos += alen
            if akey == b"luni" and len(apay) >= 4:
                uc = struct.unpack(">I", apay[:4])[0]
                uname = apay[4 : 4 + uc * 2].decode("utf-16-be", errors="replace")
            elif akey == b"lsct" and len(apay) >= 4:
                lsct = struct.unpack(">I", apay[:4])[0]
        pos = extra_end
        recs.append({
            "name": uname,
            "ascii": pname,
            "bbox": (l, t, r, b),
            "chs": chs,
            "lsct": lsct,
            "vis": not bool(flags & 0x02),
            "opacity": opacity,
            "bm": bm_key.decode("ascii", errors="replace"),
        })

    # Decode pixel buffers for every art layer
    layers_cropped: dict[str, tuple[tuple[int, int, int, int], np.ndarray]] = {}
    for rec in recs:
        l, t, r, b = rec["bbox"]
        w, h = r - l, b - t
        chan_imgs = {}
        for cid, clen in rec["chs"]:
            chunk = data[pos : pos + clen]
            pos += clen
            if w <= 0 or h <= 0:
                continue
            comp = struct.unpack(">H", chunk[:2])[0]
            if comp == 0:
                arr = np.frombuffer(chunk[2 : 2 + w * h], dtype=np.uint8).reshape((h, w))
            elif comp == 1:
                rcnts = struct.unpack(f">{h}H", chunk[2 : 2 + 2 * h])
                rp = 2 + 2 * h
                rows = [np.frombuffer(_dec_packbits(chunk[rp + sum(rcnts[:k]) : rp + sum(rcnts[:k+1])]), dtype=np.uint8) for k in range(0)]
                rows = []
                for rl in rcnts:
                    rows.append(np.frombuffer(_dec_packbits(chunk[rp : rp + rl]), dtype=np.uint8))
                    rp += rl
                arr = np.vstack(rows)
            else:
                continue
            chan_imgs[cid] = arr
        if rec["lsct"] is None and w > 0 and h > 0 and 0 in chan_imgs:
            rgba = np.zeros((h, w, 4), dtype=np.uint8)
            rgba[:, :, 0] = chan_imgs[0]
            rgba[:, :, 1] = chan_imgs[1]
            rgba[:, :, 2] = chan_imgs[2]
            rgba[:, :, 3] = chan_imgs.get(-1, np.full((h, w), 255, dtype=np.uint8))
            layers_cropped[rec["name"]] = ((l, t, r, b), rgba)
    return W, H, recs, layers_cropped


def _place_over_underpaint(
    orig_bbox: tuple[int, int, int, int],
    orig_rgba: np.ndarray,
    new_bbox: tuple[int, int, int, int],
    under_rgba: np.ndarray,
) -> tuple[tuple[int, int, int, int], np.ndarray]:
    """Composite `orig_rgba` OVER `under_rgba` within combined union bbox without modifying a single opaque pixel of `orig_rgba`!"""
    ol, ot, or_, ob = orig_bbox
    nl, nt, nr, nb = new_bbox
    ul, ut = min(ol, nl), min(ot, nt)
    ur, ub = max(or_, nr), max(ob, nb)
    uw, uh = ur - ul, ub - ut

    base = np.zeros((uh, uw, 4), dtype=np.float32)
    base[nt - ut : nb - ut, nl - ul : nr - ul] = under_rgba.astype(np.float32)

    fg = np.zeros((uh, uw, 4), dtype=np.float32)
    fg[ot - ut : ob - ut, ol - ul : or_ - ul] = orig_rgba.astype(np.float32)

    fa = fg[:, :, 3:4] / 255.0
    ba = base[:, :, 3:4] / 255.0
    out_a = fa + ba * (1.0 - fa)
    safe_a = np.where(out_a > 1e-5, out_a, 1.0)
    out_rgb = np.where(out_a > 1e-5, (fg[:, :, :3] * fa + base[:, :, :3] * ba * (1.0 - fa)) / safe_a, 0.0)

    res = np.zeros((uh, uw, 4), dtype=np.uint8)
    res[:, :, :3] = np.round(np.clip(out_rgb, 0, 255)).astype(np.uint8)
    res[:, :, 3:4] = np.round(np.clip(out_a * 255.0, 0, 255)).astype(np.uint8)
    res[res[:, :, 3] == 0, :3] = 0
    return (ul, ut, ur, ub), res


def _premul_blur_resize(im_ss: Image.Image, target_w: int, target_h: int, blur_ss: float = 0.0) -> np.ndarray:
    arr = np.array(im_ss, dtype=np.float32)
    a = arr[:, :, 3:4] / 255.0
    premul = np.concatenate([arr[:, :, :3] * a, arr[:, :, 3:4]], axis=2)
    if blur_ss > 0:
        premul = ndimage.gaussian_filter(premul, sigma=(blur_ss, blur_ss, 0.0))
    chans = [
        np.array(Image.fromarray(premul[:, :, c], mode="F").resize((target_w, target_h), Image.Resampling.LANCZOS), dtype=np.float32)
        for c in range(4)
    ]
    p = np.stack(chans, axis=2)
    oa = np.clip(p[:, :, 3:4] / 255.0, 0.0, 1.0)
    safe = np.where(oa > 1e-4, oa, 1.0)
    orgb = np.where(oa > 1e-4, np.clip(p[:, :, :3] / safe, 0, 255), 0)
    out = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    out[:, :, :3] = np.round(orgb).astype(np.uint8)
    out[:, :, 3:4] = np.round(oa * 255.0).astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return out


def _region(layers, key, box):
    """Read a document-coordinate RGBA region without resizing its pixels."""
    left, top, right, bottom = box
    out = np.zeros((bottom-top, right-left, 4), dtype=np.uint8)
    (al, at, ar, ab), art = layers[key]
    x0, y0, x1, y1 = max(left,al), max(top,at), min(right,ar), min(bottom,ab)
    if x1>x0 and y1>y0:
        out[y0-top:y1-top,x0-left:x1-left] = art[y0-at:y1-at,x0-al:x1-al]
    return out


def _replace_region(layers, key, box, replacement):
    """Replace, including cleared alpha, rather than source-over a repair."""
    old_box, _ = layers[key]
    union = (min(old_box[0],box[0]),min(old_box[1],box[1]),max(old_box[2],box[2]),max(old_box[3],box[3]))
    art = _region(layers,key,union)
    art[box[1]-union[1]:box[3]-union[1],box[0]-union[0]:box[2]-union[0]] = replacement
    art[art[...,3]==0,:3] = 0
    layers[key] = (union,art)


def _repair_eye_material_partitions(layers):
    """Clean every stationary eye boundary; retain original art as movable ink.

    The native upper lash occludes the ends of several fringe strands. Static
    partitions must not retain that lash's ink, skin highlights or AA contour.
    A narrow directional repair removes the lid folds while retaining vertical
    hair boundaries. Eye ink is then unmixed against the ACTUAL final backdrop
    (including foreground hair), and belongs above that hair in the layer tree.
    """
    hair_keys = ("Hair_Side_Outer_R","Hair_Side_Outer_L","Hair_Front_R","Hair_Front_L","Hair_Front_Center")
    eye_keys = [f"Eye_{s}_{k}" for s in ("R","L") for k in ("Sclera","Iris_Base","Highlight_Main","Eyelash_Upper")]
    boxes = [layers[key][0] for key in eye_keys]
    box = (min(b[0] for b in boxes)-28,min(b[1] for b in boxes)-52,
           max(b[2] for b in boxes)+28,max(b[3] for b in boxes)+28)
    h,w = box[3]-box[1],box[2]-box[0]
    gy,gx = np.mgrid[box[1]:box[3],box[0]:box[2]]
    reference = _region(layers,"Head_Anchor_Reference",box)
    original_eye = {key:_region(layers,key,box) for key in eye_keys}
    native_rgb = reference[...,:3].astype(np.float32)
    clean_rgb = native_rgb.copy()
    face_original = _region(layers,"Face_Base",box)
    owner = np.zeros((h,w),dtype=np.uint8)
    for index,key in enumerate(hair_keys,start=1):
        owner[_region(layers,key,box)[...,3]>64] = index
    _,nearest = ndimage.distance_transform_edt(owner==0,return_indices=True)
    nearest_owner = owner[nearest[0],nearest[1]]
    # Real opening support, including the anti-aliased outer wing. Unlike a
    # brown-RGB test this does not call an iris/lash AA pixel permanent hair.
    main_mask = np.zeros((h,w),dtype=bool)
    fold_mask = np.zeros((h,w),dtype=bool)
    side_scope = {}
    native_eye_support = np.zeros((h,w),dtype=bool)
    for side in ("R","L"):
        sclera = original_eye[f"Eye_{side}_Sclera"][...,3]>32
        main = ndimage.binary_dilation(sclera,iterations=8)
        main &= (face_original[...,3]>0)|sclera
        main_mask |= main
        support = original_eye[f"Eye_{side}_Eyelash_Upper"][...,3]>0
        native_eye_support |= support|sclera
        sb=layers[f"Eye_{side}_Sclera"][0]
        lb=layers[f"Eye_{side}_Eyelash_Upper"][0]
        side_scope[side]=(gx>=lb[0]-8)&(gx<lb[2]+8)&(gy>=lb[1]-10)&(gy<sb[3]+10)
    # The low native lid-fold arc is separate from the high eyebrow. Its
    # source-coordinate witness is narrow (16 px), never a forehead rectangle.
    curve_x=np.array([1332,1352,1380,1408,1436,1466],dtype=np.float32)
    curve_y=np.array([720,714,710,713,720,734],dtype=np.float32)
    for side in ("R","L"):
        xs=curve_x if side=="R" else 3071-curve_x[::-1]
        ys=curve_y if side=="R" else curve_y[::-1]
        for global_x in range(int(xs[0]),int(xs[-1])+1):
            cx=global_x-box[0]
            if not 0<=cx<w: continue
            cy=float(np.interp(global_x,xs,ys))-box[1]
            top=max(4,int(np.floor(cy-8)))
            bottom=min(h-5,int(np.ceil(cy+8)))
            if bottom<=top: continue
            a=np.median(native_rgb[top-4:top,cx],axis=0)
            b=np.median(native_rgb[bottom+1:bottom+5,cx],axis=0)
            t=np.linspace(0,1,bottom-top+1,dtype=np.float32)[:,None]
            clean_rgb[top:bottom+1,cx]=a*(1-t)+b*t
            fold_mask[top:bottom+1,cx]=True
    semantic=main_mask|fold_mask
    # Clean skin comes from the original surrounding painted skin, not a new
    # face drawing. Normalized convolution crosses the hidden eye opening only.
    rgb=reference[...,:3].astype(np.int16)
    r,g,b=rgb.transpose(2,0,1)
    known=(reference[...,3]>240)&(r>235)&(g>170)&(b>125)&(r-b>25)
    known &= ~ndimage.binary_dilation(native_eye_support|fold_mask,iterations=12)
    weight=ndimage.gaussian_filter(known.astype(np.float32),sigma=30)
    fallback=np.median(rgb[known],axis=0) if known.any() else np.array((250,211,193))
    skin=np.zeros_like(native_rgb)
    for channel in range(3):
        total=ndimage.gaussian_filter(native_rgb[...,channel]*known,sigma=30)
        skin[...,channel]=np.divide(total,weight,out=np.full_like(total,float(fallback[channel])),where=weight>1e-6)
    clean_rgb[main_mask]=skin[main_mask]
    # Rebuild the skin below the old eye on one surface, so no static layer
    # keeps a second copy of an open-eye outline.
    face=face_original.copy()
    face[semantic,:3]=np.clip(np.rint(skin[semantic]),0,255).astype(np.uint8)
    face[semantic,3]=255
    _replace_region(layers,"Face_Base",box,face)
    back=_region(layers,"Hair_Back",box)
    back[semantic,:3]=(99,58,58)
    _replace_region(layers,"Hair_Back",box,back)
    for key in hair_keys:
        art=_region(layers,key,box)
        art[semantic]=0
        _replace_region(layers,key,box,art)
    # Directionally restored fold pixels can be true fringe. Matte only that
    # dark surface onto its original adjacent strand; skin remains on Face_Base.
    hair_candidate=fold_mask&~main_mask&(clean_rgb[...,0]<230)&(clean_rgb[...,1]<180)
    dark_reference=np.array((123,76,74),dtype=np.float32)
    coverage=np.clip(np.max((skin-clean_rgb)/np.maximum(skin-dark_reference,1),axis=2),0,1)
    coverage[~hair_candidate]=0
    coverage[coverage<.025]=0
    coverage=np.ceil(coverage*255)/255
    alpha=coverage[...,None]
    color=np.divide(clean_rgb-skin*(1-alpha),np.maximum(alpha,1/255),out=np.zeros_like(clean_rgb),where=alpha>0)
    for index,key in enumerate(hair_keys,start=1):
        take=(nearest_owner==index)&(coverage>0)
        patch=np.zeros_like(reference)
        patch[take,:3]=np.clip(np.rint(color[take]),0,255).astype(np.uint8)
        patch[take,3]=np.rint(coverage[take]*255).astype(np.uint8)
        layers[key]=_place_over_underpaint(layers[key][0],layers[key][1],box,patch)
    # Small real-pixel overlaps join the new hidden tips to their existing
    # shafts. Without these, the old clipped/AA root can expose a pale seam
    # above an otherwise correct triangular continuation at high zoom.
    shafts=[
        ([(1353,718),(1381,718),(1380,740),(1377,756),(1368,746),(1358,734)],(123,75,73)),
        ([(1674,718),(1708,718),(1702,737),(1679,756),(1674,742)],(120,73,71)),
        ([(1290,738),(1308,738),(1305,755),(1297,782),(1293,766)],(86,54,53)),
        ([(1432,739),(1447,739),(1450,775),(1439,757)],(119,72,70)),
        ([(1747,738),(1758,738),(1757,756),(1751,777),(1748,756)],(123,76,74)),
    ]
    root_repair=np.zeros((h,w),dtype=bool)
    for points,tone in shafts:
        root_y=points[0][1]
        left,right=points[0][0],points[1][0]
        shape=Image.new("L",(w*4,h*4))
        ImageDraw.Draw(shape).polygon([((x-box[0])*4,(y-box[1])*4) for x,y in points],fill=255)
        shape_alpha=np.array(shape.resize((w,h),Image.Resampling.LANCZOS),dtype=np.float32)/255
        root_patch=np.zeros_like(reference)
        # Include the original shaft's upper AA shoulders too (the witnessed
        # holes at 1348,704 and 1710,702 sit just outside the hidden-tip polygon).
        for global_x in range(left-6,right+7):
            cx=global_x-box[0]
            samples=native_rgb[max(0,root_y-box[1]-24):max(1,root_y-box[1]-12),cx]
            column=np.median(samples,axis=0) if len(samples) else np.array(tone,dtype=np.float32)
            guide_hair=column[0]<220 and column[1]<160 and column[0]-column[1]>10
            if left+2<=global_x<=right-2:
                column=np.clip(column,np.array(tone)-18,np.array(tone)+18)
            if not guide_hair:
                column=np.array(tone,dtype=np.float32)
            top=max(box[1],root_y-20)
            bottom=min(root_y+22,751)
            for global_y in range(top,bottom+1):
                cy=global_y-box[1]
                alpha=1.0 if global_y<root_y and guide_hair else shape_alpha[cy,cx]
                if alpha<=0: continue
                root_patch[cy,cx,:3]=np.clip(np.rint(column),0,255).astype(np.uint8)
                root_patch[cy,cx,3]=round(alpha*255)
        root_repair|=root_patch[...,3]>0
        for index,key in enumerate(hair_keys,start=1):
            patch=root_patch.copy()
            patch[nearest_owner!=index]=0
            if patch[...,3].any():
                layers[key]=_place_over_underpaint(box,patch,layers[key][0],layers[key][1])
    # The normal eye balls stay separate. No original lash context is copied
    # onto the face or hair. Ink is restored from the native complete reference.
    underneath=Image.new("RGBA",(w,h))
    order=["Hair_Back","Ear_R","Ear_L","Face_Base","Nose_Point","Mouth_Closed"]
    order += [f"Eye_{s}_{k}" for s in ("R","L") for k in ("Sclera","Iris_Base","Highlight_Main")]
    order += list(hair_keys)+["Hair_Tuft_R"]
    for key in order:
        underneath.alpha_composite(Image.fromarray(_region(layers,key,box)))
    background=np.asarray(underneath)[...,:3].astype(np.float32)
    for side in ("R","L"):
        key=f"Eye_{side}_Eyelash_Upper"
        support=side_scope[side]&(semantic|root_repair|(original_eye[key][...,3]>0))
        target=native_rgb
        dark=np.max((background-target)/np.maximum(background-np.array((25,15,12),dtype=np.float32),1),axis=2)
        light=np.max((target-background)/np.maximum(255-background,1),axis=2)
        a=np.clip(np.maximum(dark,light),0,1)
        a[~support]=0
        contrast=np.max(np.abs(target-background),axis=2)
        # A native dark iris/pupil already supplied by the ball is not lash
        # ink. Likewise a tiny skin-gradient difference is not an opaque lid.
        a[contrast<2]=0
        skin_context=(rgb[...,0]>225)&(rgb[...,1]>150)&(rgb[...,2]>110)
        a[skin_context&(contrast<12)]=0
        a[a<.008]=0
        a=np.ceil(a*255)/255
        # Opaque native core keeps its original pigment; only edge/context
        # coverage is unmixed. Both dark ink and light lid accents can fade.
        core=support&(rgb[...,0]<75)&(rgb[...,1]<70)&(dark>.04)&(contrast>8)
        a[core]=1
        aa=a[...,None]
        foreground=np.divide(target-background*(1-aa),np.maximum(aa,1/255),out=np.zeros_like(target),where=aa>0)
        result=np.zeros_like(reference)
        result[...,:3]=np.clip(np.rint(foreground),0,255).astype(np.uint8)
        result[...,3]=np.rint(a*255).astype(np.uint8)
        result[result[...,3]==0,:3]=0
        _replace_region(layers,key,box,result)
    # Hidden, blink-driven continuations of the few shafts whose ends are
    # occluded by the native upper lash. They never change the default open art.
    fill_box=(1280,708,1768,792)
    fill=np.zeros((fill_box[3]-fill_box[1],fill_box[2]-fill_box[0],4),dtype=np.uint8)
    ss=4
    for points,tone in shafts:
        im=Image.new("RGBA",(fill.shape[1]*ss,fill.shape[0]*ss))
        draw=ImageDraw.Draw(im)
        mapped=[((x-fill_box[0])*ss,(y-fill_box[1])*ss) for x,y in points]
        draw.polygon(mapped,fill=(*tone,255))
        # Keep the joined root open; only the new tapered outer edge has ink.
        line=[mapped[1],*mapped[2:],mapped[0]]
        edge=tuple(max(25,int(c)-35) for c in tone)
        draw.line(line,fill=(*edge,255),width=5,joint="curve")
        art=_premul_blur_resize(im,fill.shape[1],fill.shape[0],blur_ss=.5)
        fill=np.array(Image.alpha_composite(Image.fromarray(fill),Image.fromarray(art)))
    layers["Hair_Fringe_Blink_Backfill"]=(fill_box,fill)
    print(f"Cleaned stationary eye materials in {int(semantic.sum())} source pixels; native eye ink reconstructed above fringe; five hidden blink fringe continuations added.",flush=True)


def _move_tuft_edge_fragments(layers):
    """Keep the source tuft's detached antialias edge on its moving tuft."""
    box = (910,728,958,824)
    side = _region(layers,"Hair_Side_Outer_R",box)
    count = int((side[...,3]>64).sum())
    if count:
        # Exact RGBA goes UNDER the existing tuft, matching the original
        # side-before-tuft painter order. No source silhouette pixel is deleted.
        layers["Hair_Tuft_R"] = _place_over_underpaint(layers["Hair_Tuft_R"][0],layers["Hair_Tuft_R"][1],box,side)
        side[:] = 0
        _replace_region(layers,"Hair_Side_Outer_R",box,side)
    print(f"Reassigned {count} opaque tuft-edge pixels and their AA neighbours from side hair to tuft.",flush=True)


def upgrade_v4_layers(W: int, H: int, layers: dict[str, tuple[tuple[int, int, int, int], np.ndarray]]):
    upgraded = {k: (v[0], v[1].copy()) for k, v in layers.items()}

    # Sample exact V4 skin & hair colors directly from V4 layers!
    fb_bbox, fb_rgba = layers["Face_Base"]
    fb_opaque = fb_rgba[fb_rgba[:, :, 3] > 240][:, :3]
    skin_rgb = tuple(int(v) for v in np.median(fb_opaque, axis=0))
    print("Sampled exact V4 Face_Base skin RGB:", skin_rgb, flush=True)

    hs_bbox, hs_rgba = layers["Hair_Side_Outer_L"]
    hs_opaque = hs_rgba[hs_rgba[:, :, 3] > 240][:, :3]
    hair_mid_rgb = tuple(int(v) for v in np.median(hs_opaque, axis=0))
    hair_dark_rgb = (max(0, hair_mid_rgb[0] - 24), max(0, hair_mid_rgb[1] - 18), max(0, hair_mid_rgb[2] - 16))
    print("Sampled exact V4 hair mid/dark RGB:", hair_mid_rgb, hair_dark_rgb, flush=True)

    # -------------------------------------------------------------------------
    # FIX 1: Move native fringe fragments out of Face_Base before skin backing.
    # No expanded colour threshold may repaint a visible fringe/eyelid edge.
    # -------------------------------------------------------------------------
    fl, ft, fr, fb = fb_bbox
    nl, nt, nr, nb = fl, 390, fr, fb
    nw, nh = nr - nl, nb - nt
    im_fh = Image.new("RGBA", (nw, nh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im_fh)
    d.ellipse([24, 10, nw - 24, 490], fill=(*skin_rgb, 255))
    d.polygon([(26, 250), (nw - 26, 250), (nw - 46, 480), (46, 480)], fill=(*skin_rgb, 255))
    under_fh = _premul_blur_resize(im_fh, nw, nh, blur_ss=2.5)
    fb_clean = fb_rgba.copy()
    hair_keys = ("Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Front_R", "Hair_Front_L", "Hair_Front_Center")
    # A compact shared grid finds the actual adjacent native strand. This
    # distinguishes hair fragments from nearby independent eyebrow/lid ink.
    ql, qt, qr, qb = max(0, fl-24), max(0, min(390, ft)), min(W, fr+24), min(H, 835)
    hair_owner = np.zeros((qb-qt, qr-ql), dtype=np.uint8)
    feature_mask = np.zeros_like(hair_owner, dtype=bool)
    for index, key in enumerate(hair_keys, start=1):
        (al, at, ar, ab), art = layers[key]
        x0, y0, x1, y1 = max(ql,al), max(qt,at), min(qr,ar), min(qb,ab)
        if x1>x0 and y1>y0:
            region = hair_owner[y0-qt:y1-qt, x0-ql:x1-ql]
            region[art[y0-at:y1-at,x0-al:x1-al,3]>64] = index
    for key in ("Brow_R", "Brow_L", "Eye_R_Eyelash_Upper", "Eye_L_Eyelash_Upper"):
        (al, at, ar, ab), art = layers[key]
        x0, y0, x1, y1 = max(ql,al), max(qt,at), min(qr,ar), min(qb,ab)
        if x1>x0 and y1>y0:
            feature_mask[y0-qt:y1-qt,x0-ql:x1-ql] |= art[y0-at:y1-at,x0-al:x1-al,3]>64
    hair_distance, nearest_hair = ndimage.distance_transform_edt(hair_owner==0,return_indices=True)
    feature_distance = ndimage.distance_transform_edt(~feature_mask)
    nearest_owner = hair_owner[nearest_hair[0],nearest_hair[1]]
    fy, fx = np.mgrid[ft:fb, fl:fr]
    candidates = (fb_rgba[...,3]>0)&(fb_rgba[...,0]<222)&(fy<835)&(fx>fl+28)&(fx<fr-28)
    local_hair_distance = hair_distance[ft-qt:min(fb,qb)-qt,fl-ql:fr-ql]
    local_feature_distance = feature_distance[ft-qt:min(fb,qb)-qt,fl-ql:fr-ql]
    cut_h = max(0,min(fb,qb)-ft)
    candidates[cut_h:] = False
    candidates[:cut_h] &= (local_hair_distance<=12)&((local_feature_distance>3)|(local_hair_distance+.5<local_feature_distance))
    # Sample only nearby original skin for covered backing; retain all native
    # visible face shading, blush, jaw and eye ink outside transferred pixels.
    clean_skin = (fb_rgba[...,3]>240)&(fb_rgba[...,0]>235)&(fb_rgba[...,1]>160)
    _, nearest_skin = ndimage.distance_transform_edt(~clean_skin,return_indices=True)
    skin_backing = fb_rgba[nearest_skin[0],nearest_skin[1],:3]
    fb_clean[candidates,:3] = skin_backing[candidates]
    face_hair_transfers = {}
    assigned = nearest_owner[ft-qt:min(fb,qb)-qt,fl-ql:fr-ql]
    for index,key in enumerate(hair_keys,start=1):
        take = np.zeros_like(candidates)
        take[:cut_h] = candidates[:cut_h]&(assigned==index)
        patch = np.zeros_like(fb_rgba)
        patch[take] = fb_rgba[take]
        face_hair_transfers[key] = patch
    print(f"Transferred {int(candidates.sum())} native fringe pixels from Face_Base to their adjacent hair layers; no dilated skin repaint.",flush=True)
    upgraded["Face_Base"] = _place_over_underpaint(fb_bbox, fb_clean, (nl, nt, nr, nb), under_fh)

    # -------------------------------------------------------------------------
    # FIX 2: COMPLETE HAIR SURGERY (Welding y=890 cut side-hair tips back onto
    # `Hair_Side_Outer_R/L`, sealing crown vertical seams via true-pixel overlap bleed,
    # cleaning eye-level noise from `Hair_Back`, and tightening inner cranial fill!)
    # -------------------------------------------------------------------------
    hb_orig_bbox, hb_orig_rgba = layers["Hair_Back"]
    hl, ht, hr, hb = hb_orig_bbox
    # Build full-canvas reference of Hair_Back so we can cleanly transfer outer side-hair tips!
    hb_full = np.zeros((H, W, 4), dtype=np.uint8)
    hb_full[ht:hb, hl:hr] = hb_orig_rgba
    # Remove stray eyelid outline noise specks in original V4 Hair_Back above y=775!
    hb_full[:775, :, :] = 0

    # Define exact masks for the outer side-hair lower tips that were sliced off at y=890 into Hair_Back:
    # Viewer Left (Hair_Side_Outer_R lower 3 tips): outside diagonal from (1245, 882) -> (1278, 1080)
    yy_hb, xx_hb = np.mgrid[875:1115, 980:2090]
    side_r_diag_x = 1238.0 + (yy_hb - 882.0) * (42.0 / 200.0)
    side_l_diag_x = 1838.0 - (yy_hb - 882.0) * (42.0 / 200.0)
    hb_sub = hb_full[875:1115, 980:2090]
    hb_sub_a = hb_sub[:, :, 3] > 0

    # Exclusive source ownership preserves the original alpha exactly at the
    # y=890 weld. A softened transfer followed by a dilated deletion creates
    # uncovered pixels, even when both halves carry the correct RGB.
    mask_tips_r = hb_sub_a & (xx_hb < side_r_diag_x)
    mask_tips_l = hb_sub_a & (xx_hb > side_l_diag_x)

    # Extract those crisp lower tips and weld them seamlessly onto Hair_Side_Outer_R / L!
    tips_r_rgba = hb_sub.copy()
    tips_r_rgba[~mask_tips_r] = 0

    tips_l_rgba = hb_sub.copy()
    tips_l_rgba[~mask_tips_l] = 0

    # Remove exactly the pixels copied above, including fractional silhouette
    # coverage. No neighbouring source alpha is discarded or duplicated.
    hb_sub_clean = hb_sub.copy()
    hb_sub_clean[mask_tips_r | mask_tips_l] = 0
    hb_full[875:1115, 980:2090] = hb_sub_clean

    # Now build seamless inner Hair_Back cranial fill:
    # Inset 16px strictly along upper crown (y < 720) so it NEVER pokes above crown outline,
    # while filling closely behind ears (y >= 720, inset only 3px) so ZERO white gap appears behind ears at +-25 deg!
    nl, nt, nr, nb = 895, 200, 2081, 1411
    nw, nh = nr - nl, nb - nt
    im_hb = Image.new("RGBA", (nw, nh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im_hb)
    d.ellipse([1120 - nl, 240 - nt, 1950 - nl, 1025 - nt], fill=(*hair_dark_rgb, 255))
    d.polygon(
        [(1145 - nl, 690 - nt), (1925 - nl, 690 - nt), (1835 - nl, 1115 - nt), (1235 - nl, 1115 - nt)],
        fill=(*hair_dark_rgb, 255),
    )
    under_hb = _premul_blur_resize(im_hb, nw, nh, blur_ss=3.0)

    # Strictly clip inner cranial fill against V4 Head_Anchor_Reference silhouette (16px inset on crown, 3px behind ears!)
    ref_bbox, ref_rgba = layers["Head_Anchor_Reference"]
    rl, rt, rr, rb = ref_bbox
    ref_sil = np.zeros((nh, nw), dtype=np.float32)
    ix0, iy0 = max(nl, rl), max(nt, rt)
    ix1, iy1 = min(nr, rr), min(nb, rb)
    if ix1 > ix0 and iy1 > iy0:
        ref_a = ndimage.binary_fill_holes(ref_rgba[iy0 - rt : iy1 - rt, ix0 - rl : ix1 - rl, 3] > 80)
        eroded_crown = ndimage.binary_erosion(ref_a, iterations=16)
        eroded_ear = ndimage.binary_erosion(ref_a, iterations=3)
        gy_ref = np.arange(iy0, iy1)[:, None]
        combined_ref = np.where(gy_ref < 730, eroded_crown, eroded_ear)
        ref_sil[iy0 - nt : iy1 - nt, ix0 - nl : ix1 - nl] = ndimage.gaussian_filter(combined_ref.astype(np.float32), sigma=2.2)
    under_hb[:, :, 3] = np.round(under_hb[:, :, 3].astype(np.float32) * ref_sil).astype(np.uint8)
    # Keep neck center below y=1115 spotless
    under_hb[1115 - nt :, 1420 - nl : 1650 - nl, 3] = 0
    under_hb[under_hb[:, :, 3] == 0, :3] = 0

    hb_clean_crop = hb_full[ht:hb, hl:hr]
    upgraded["Hair_Back"] = _place_over_underpaint(hb_orig_bbox, hb_clean_crop, (nl, nt, nr, nb), under_hb)

    # Weld lower tips onto Hair_Side_Outer_R & Hair_Side_Outer_L cleanly (100% seamless full-length side hair!)
    upgraded["Hair_Side_Outer_R"] = _place_over_underpaint(
        layers["Hair_Side_Outer_R"][0], layers["Hair_Side_Outer_R"][1], (980, 875, 2090, 1115), tips_r_rgba
    )
    upgraded["Hair_Side_Outer_L"] = _place_over_underpaint(
        layers["Hair_Side_Outer_L"][0], layers["Hair_Side_Outer_L"][1], (980, 875, 2090, 1115), tips_l_rgba
    )
    for key, patch in face_hair_transfers.items():
        upgraded[key] = _place_over_underpaint(upgraded[key][0],upgraded[key][1],fb_bbox,patch)

    # -------------------------------------------------------------------------
    # FIX 2A: TRUE-PIXEL CROWN OVERLAP BLEED between the 5 vertically-sliced hair panels
    # (Hair_Side_Outer_R | Hair_Front_R | Hair_Front_Center | Hair_Front_L | Hair_Side_Outer_L)
    # Build the unified original top hair canvas (y=196..560) and give each underlying adjacent
    # panel a 28px real-hair feathered overlap underneath its neighbor -> ZERO vertical slits ever!
    # -------------------------------------------------------------------------
    crown_canvas = np.zeros((H, W, 4), dtype=np.uint8)
    for hk in ("Hair_Side_Outer_R", "Hair_Side_Outer_L", "Hair_Front_R", "Hair_Front_L", "Hair_Front_Center"):
        (kl, kt, kr, kb), krgba = upgraded[hk]
        # Composite onto crown_canvas
        dst = crown_canvas[kt:kb, kl:kr].astype(np.float32)
        src = krgba.astype(np.float32)
        sa = src[:, :, 3:4] / 255.0
        da = dst[:, :, 3:4] / 255.0
        oa = sa + da * (1.0 - sa)
        safe = np.where(oa > 1e-5, oa, 1.0)
        orgb = np.where(oa > 1e-5, (src[:, :, :3] * sa + dst[:, :, :3] * da * (1.0 - sa)) / safe, 0.0)
        crown_canvas[kt:kb, kl:kr, :3] = np.round(orgb).astype(np.uint8)
        crown_canvas[kt:kb, kl:kr, 3:4] = np.round(oa * 255.0).astype(np.uint8)

    def add_crown_overlap(layer_key: str, x_min: int, x_max: int, y_min: int = 192, y_max: int = 585):
        orig_bb, orig_im = upgraded[layer_key]
        patch = crown_canvas[y_min:y_max, x_min:x_max].copy()
        # Feather outer overlap edges softly (vertical gradient fading out at bottom y_max so bangs tips stay clean!)
        ph, pw, _ = patch.shape
        vy = np.linspace(1.0, 0.0, ph, dtype=np.float32)[:, None]
        v_fade = np.clip((1.0 - np.linspace(0.0, 1.0, ph, dtype=np.float32)) * 3.0, 0.0, 1.0)[:, None]
        # Horizontal bell fading smoothly at x_min and x_max
        hx = np.linspace(0.0, 1.0, pw, dtype=np.float32)[None, :]
        h_fade = np.minimum(np.clip(hx * 4.0, 0.0, 1.0), np.clip((1.0 - hx) * 4.0, 0.0, 1.0))
        patch[:, :, 3] = np.round(patch[:, :, 3].astype(np.float32) * v_fade * h_fade).astype(np.uint8)
        patch[patch[:, :, 3] == 0, :3] = 0
        upgraded[layer_key] = _place_over_underpaint(orig_bb, orig_im, (x_min, y_min, x_max, y_max), patch)

    # Layer stacking order (bottom -> top): Side_Outer_R/L -> Front_R/L -> Front_Center
    # Give lower layers generous real-pixel crown overlap under upper neighbors!
    add_crown_overlap("Hair_Side_Outer_R", 1255, 1345, 210, 560)  # overlaps under Hair_Front_R (x=1297)
    add_crown_overlap("Hair_Side_Outer_L", 1735, 1825, 210, 560)  # overlaps under Hair_Front_L (x=1785)
    add_crown_overlap("Hair_Front_R",      1440, 1525, 192, 575)  # overlaps under Hair_Front_Center (x=1476)
    add_crown_overlap("Hair_Front_L",      1555, 1640, 192, 575)  # overlaps under Hair_Front_Center (x=1604)

    # -------------------------------------------------------------------------
    # FIX 2B: `Neck_Skin` — Extend neck upward 125px behind chin/jawline (to y=1010)
    # Eliminates the V-shaped white chin-to-neck separation gap during head tilt & turn!
    # -------------------------------------------------------------------------
    nk_bbox, nk_rgba = layers["Neck_Skin"]
    nkl, nkt, nkr, nkb = nk_bbox
    nk_top = nk_rgba[:55]
    nk_op = nk_top[nk_top[:, :, 3] > 230][:, :3]
    neck_sh_rgb = tuple(int(v) for v in np.median(nk_op, axis=0)) if len(nk_op) > 0 else (214, 166, 145)
    print("Sampled exact V4 Neck_Skin shadow RGB:", neck_sh_rgb, flush=True)
    ext_top = 1010
    enw, enh = nkr - nkl, nkb - ext_top
    im_nk = Image.new("RGBA", (enw, enh), (0, 0, 0, 0))
    dnk = ImageDraw.Draw(im_nk)
    dnk.polygon(
        [(58, 8), (enw - 58, 8), (enw - 52, nkt - ext_top + 65), (52, nkt - ext_top + 65)],
        fill=(*neck_sh_rgb, 255),
    )
    under_nk = _premul_blur_resize(im_nk, enw, enh, blur_ss=2.0)
    upgraded["Neck_Skin"] = _place_over_underpaint(nk_bbox, nk_rgba, (nkl, ext_top, nkr, nkb), under_nk)

    # -------------------------------------------------------------------------
    # FIX 2C: Decontaminate white anti-aliasing fringe on red scarf tails!
    # -------------------------------------------------------------------------
    for sk in ("Scarf_Tail_R", "Scarf_Tail_L"):
        sbb, sim = upgraded[sk]
        sa = sim[:, :, 3].astype(np.float32) / 255.0
        srgb = sim[:, :, :3].astype(np.float32)
        semi = (sa > 0.04) & (sa < 0.96)
        unp = np.where(sa[:, :, None] > 0.04, (srgb - (1.0 - sa[:, :, None]) * 255.0) / np.maximum(sa[:, :, None], 0.25), srgb)
        srgb[semi] = np.clip(unp[semi], 0.0, 255.0)
        sim_clean = sim.copy()
        sim_clean[:, :, :3] = np.round(srgb).astype(np.uint8)
        upgraded[sk] = (sbb, sim_clean)

    # The source collar mask also captured neighbouring blouse/scarf pixels
    # along its outside contour. Give those original pixels to their material
    # instead of letting a moving navy collar carry a white/red fringe. White
    # stripes well inside the collar, including their connected end caps, are
    # explicitly protected; no navy/stripe colours are repainted.
    collar_bb, collar_rgba = upgraded["Sailor_Collar"]
    crgb = collar_rgba[...,:3].astype(np.int16)
    ca = collar_rgba[...,3]
    contour_distance = ndimage.distance_transform_edt(ca>128)
    white_material = (crgb.min(axis=2)>190)&((crgb.max(axis=2)-crgb.min(axis=2))<28)&(ca>0)
    stripe_core = white_material&(contour_distance>5)
    stripe_protected = ndimage.binary_dilation(stripe_core,iterations=5)
    white_border = white_material&(contour_distance<=3)&~stripe_protected
    red_border = (ca>0)&(contour_distance<=6)&((crgb[...,0]-crgb[...,1])>25)&((crgb[...,0]-crgb[...,2])>20)
    for mask,destination in ((white_border,"Sailor_Blouse_Torso"),(red_border,"Scarf_Loop")):
        if mask.any():
            patch = np.zeros_like(collar_rgba)
            patch[mask] = collar_rgba[mask]
            upgraded[destination] = _place_over_underpaint(collar_bb,patch,upgraded[destination][0],upgraded[destination][1])
    collar_clean = collar_rgba.copy()
    collar_clean[white_border|red_border] = 0
    upgraded["Sailor_Collar"] = (collar_bb,collar_clean)
    print(f"Transferred collar-neighbour pixels: {int(white_border.sum())} white to blouse, {int(red_border.sum())} red to scarf; stripe core unchanged.",flush=True)

    # -------------------------------------------------------------------------
    # FIX 3: `Hair_Side_Outer_R` — Repair the diagonal white slot directly behind `Hair_Tuft_R`!
    # Apply onto already tip-welded `upgraded["Hair_Side_Outer_R"]` so welded lower tips are preserved!
    # -------------------------------------------------------------------------
    sr_bbox, sr_rgba = upgraded["Hair_Side_Outer_R"]
    sl, st, sr, sb = sr_bbox
    sw, sh = sr - sl, sb - st
    # Detect interior transparent holes inside the convex/closed hair silhouette of Hair_Side_Outer_R
    # Wait: the slot goes from x≈980..1240, y≈515..735 — right where `Hair_Tuft_R` passes!
    tuft_bbox, tuft_rgba = layers["Hair_Tuft_R"]
    tl, tt, tr, tb = tuft_bbox
    # Build dilated tuft overlap mask inside Hair_Side_Outer_R's local grid (only inside x >= 1110, where side hair body sits!)
    under_sr = np.zeros((sh, sw, 4), dtype=np.uint8)
    # Map tuft pixels into sr local coords
    ix0, iy0 = max(sl, tl), max(st, tt)
    ix1, iy1 = min(sr, tr), min(sb, tb)
    if ix1 > ix0 and iy1 > iy0:
        t_alpha = tuft_rgba[iy0 - tt : iy1 - tt, ix0 - tl : ix1 - tl, 3] > 20
        gx = np.arange(ix0, ix1)[None, :]
        gy = np.arange(iy0, iy1)[:, None]
        patch_mask = ndimage.binary_dilation(t_alpha, iterations=14) & (gx >= 1030) & (gx <= 1285) & (gy >= 460) & (gy <= 765)
        patch_soft = ndimage.gaussian_filter(patch_mask.astype(np.float32), sigma=3.0)
        # Keep patch strictly inside the full horizontal span of Hair_Side_Outer_R (seals entire diagonal white slot!)
        sr_a = sr_rgba[:, :, 3] > 30
        row_has = sr_a.any(axis=1)
        envelope = np.zeros_like(sr_a)
        for ry in np.flatnonzero(row_has):
            xs_r = np.flatnonzero(sr_a[ry])
            if len(xs_r) >= 2:
                envelope[ry, xs_r[0] : xs_r[-1] + 1] = True
        env_sub = envelope[iy0 - st : iy1 - st, ix0 - sl : ix1 - sl]
        final_p = np.clip(patch_soft * env_sub.astype(np.float32) * 1.4, 0.0, 1.0)
        sub_u = under_sr[iy0 - st : iy1 - st, ix0 - sl : ix1 - sl]
        sub_u[:, :, 0] = hair_mid_rgb[0]
        sub_u[:, :, 1] = hair_mid_rgb[1]
        sub_u[:, :, 2] = hair_mid_rgb[2]
        sub_u[:, :, 3] = np.round(final_p * 255.0).astype(np.uint8)
        sub_u[sub_u[:, :, 3] == 0, :3] = 0
    upgraded["Hair_Side_Outer_R"] = _place_over_underpaint(sr_bbox, sr_rgba, sr_bbox, under_sr)

    # -------------------------------------------------------------------------
    # FIX 4: Upgrade `Mouth_Cavity`, `Mouth_Tongue`, `Mouth_Teeth` to crisp 4x supersampled HD!
    # Exact V4 positions: Mouth_Cavity [69x53 @ (1503, 1020)], Mouth_Tongue [48x23 @ (1516, 1050)],
    # Mouth_Teeth [56x16 @ (1510, 1022)]. Zero pixelation!
    # -------------------------------------------------------------------------
    mc_l, mc_t, mc_r, mc_b = layers["Mouth_Cavity"][0]
    mw, mh = mc_r - mc_l, mc_b - mc_t
    ss = 4
    # Cavity
    im_mc = Image.new("RGBA", (mw * ss, mh * ss), (0, 0, 0, 0))
    dmc = ImageDraw.Draw(im_mc)
    dmc.ellipse([2 * ss, 2 * ss, (mw - 2) * ss, (mh - 2) * ss], fill=(104, 34, 42, 255))
    dmc.ellipse([6 * ss, 14 * ss, (mw - 6) * ss, (mh - 3) * ss], fill=(134, 46, 56, 255))
    upgraded["Mouth_Cavity"] = ((mc_l, mc_t, mc_r, mc_b), _premul_blur_resize(im_mc, mw, mh, blur_ss=1.2))

    # Tongue (smooth cute rounded pink tongue inside cavity bottom)
    mt_l, mt_t, mt_r, mt_b = layers["Mouth_Tongue"][0]
    tw, th = mt_r - mt_l, mt_b - mt_t
    im_mt = Image.new("RGBA", (tw * ss, th * ss), (0, 0, 0, 0))
    dmt = ImageDraw.Draw(im_mt)
    dmt.ellipse([1 * ss, 1 * ss, (tw - 1) * ss, (th - 1) * ss], fill=(224, 118, 126, 255))
    upgraded["Mouth_Tongue"] = ((mt_l, mt_t, mt_r, mt_b), _premul_blur_resize(im_mt, tw, th, blur_ss=1.0))

    # Teeth (crisp soft-rounded anime upper teeth bar)
    mth_l, mth_t, mth_r, mth_b = layers["Mouth_Teeth"][0]
    thw, thh = mth_r - mth_l, mth_b - mth_t
    im_mth = Image.new("RGBA", (thw * ss, thh * ss), (0, 0, 0, 0))
    dmth = ImageDraw.Draw(im_mth)
    dmth.rounded_rectangle([1 * ss, 1 * ss, (thw - 1) * ss, (thh - 1) * ss], radius=6 * ss, fill=(254, 251, 250, 255))
    upgraded["Mouth_Teeth"] = ((mth_l, mth_t, mth_r, mth_b), _premul_blur_resize(im_mth, thw, thh, blur_ss=0.8))

    # -------------------------------------------------------------------------
    # FIX 5: Enrich Soft Cute Shy / Blush Expression Pack strictly aligned to V4 face coords!
    # V4 Eyes: Right eye (viewer left) Sclera @(1261,728) [202x167], Left eye (viewer right) Sclera @(1610,728) [181x163]
    # V4 Shy_Blush @(1268, 864) [531x176]; V4 Brows @(1223,622) & @(1601,623)
    # -------------------------------------------------------------------------
    extras: dict[str, tuple[tuple[int, int, int, int], np.ndarray]] = {}

    # 5a. Shy_Blush_Lines (Hand-drawn coral-pink anime diagonal blush strokes over Shy_Blush!)
    bl_l, bl_t, bl_r, bl_b = 1270, 860, 1798, 990
    bw, bh = bl_r - bl_l, bl_b - bl_t
    im_bl = Image.new("RGBA", (bw * 2, bh * 2), (0, 0, 0, 0))
    dbl = ImageDraw.Draw(im_bl)
    for k in range(5):
        # Viewer left cheek (1305..1420)
        x0 = (1305 - bl_l + k * 24) * 2
        dbl.line([(x0, (945 - bl_t) * 2), (x0 + 22, (905 - bl_t) * 2)], fill=(238, 90, 102, 215), width=8)
        # Viewer right cheek (1645..1760)
        x1 = (1645 - bl_l + k * 24) * 2
        dbl.line([(x1, (945 - bl_t) * 2), (x1 + 22, (905 - bl_t) * 2)], fill=(238, 90, 102, 215), width=8)
    extras["Shy_Blush_Lines"] = ((bl_l, bl_t, bl_r, bl_b), _premul_blur_resize(im_bl, bw, bh, blur_ss=1.0))

    # 5b. Shy_Eye_TearGlow_L & Shy_Eye_TearGlow_R (`add` luminous watery crescent + sparkle star inside V4 iris!)
    for side, (il, it, ir, ib) in [("R", layers["Eye_R_Iris_Base"][0]), ("L", layers["Eye_L_Iris_Base"][0])]:
        ew, eh = ir - il + 40, ib - it + 30
        ex0, ey0 = il - 20, it - 10
        im_tg = Image.new("RGBA", (ew * 2, eh * 2), (0, 0, 0, 0))
        dtg = ImageDraw.Draw(im_tg)
        cx_i, cy_i = (il + ir) / 2.0 - ex0, (it + ib) / 2.0 - ey0
        # Watery lower crescent inside iris bottom
        dtg.arc(
            [(cx_i - 42) * 2, (cy_i - 10) * 2, (cx_i + 42) * 2, (cy_i + 62) * 2],
            start=20,
            end=160,
            fill=(255, 240, 246, 235),
            width=12,
        )
        # Crisp 4-point sparkle star on opposite lower side of V4's main highlight
        sx = (cx_i + (26 if side == "L" else -26)) * 2
        sy = (cy_i + 24) * 2
        rl, rs = 26, 6
        dtg.polygon(
            [(sx, sy - rl), (sx + rs, sy - rs), (sx + rl, sy), (sx + rs, sy + rs),
             (sx, sy + rl), (sx - rs, sy + rs), (sx - rl, sy), (sx - rs, sy - rs)],
            fill=(255, 255, 255, 248),
        )
        extras[f"Shy_Eye_TearGlow_{side}"] = ((ex0, ey0, ex0 + ew, ey0 + eh), _premul_blur_resize(im_tg, ew, eh, blur_ss=1.2))

    # 5c. Shy_Steam_Puffs (Pastel pink anime shyness steam clouds hovering outside V4's temples!)
    sp_l, sp_t, sp_r, sp_b = 880, 310, 2190, 560
    spw, sph = sp_r - sp_l, sp_b - sp_t
    im_sp = Image.new("RGBA", (spw, sph), (0, 0, 0, 0))
    dsp = ImageDraw.Draw(im_sp)
    clusters = [
        [(990, 420, 32), (962, 396, 25), (1002, 384, 24), (975, 442, 22), (932, 344, 15)],
        [(2075, 435, 32), (2102, 412, 25), (2062, 398, 24), (2090, 456, 22), (2135, 358, 15)],
    ]
    for cl in clusters:
        for px, py, pr in cl:
            dsp.ellipse([px - sp_l - pr - 5, py - sp_t - pr - 5, px - sp_l + pr + 5, py - sp_t + pr + 5], fill=(234, 142, 156, 220))
        for px, py, pr in cl:
            dsp.ellipse([px - sp_l - pr, py - sp_t - pr, px - sp_l + pr, py - sp_t + pr], fill=(255, 245, 248, 244))
    extras["Shy_Steam_Puffs"] = ((sp_l, sp_t, sp_r, sp_b), _premul_blur_resize(im_sp, spw, sph, blur_ss=0.8))

    _repair_eye_material_partitions(upgraded)
    _move_tuft_edge_fragments(upgraded)
    return upgraded, extras


def main():
    t0 = time.time()
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    os.makedirs(ASSETS_DIR, exist_ok=True)

    print("1. Decoding all 54 layers from user's V4 PSD...", flush=True)
    W, H, orig_recs, orig_layers = read_psd_tree_full(SRC_V4_PSD)

    print("2. Applying source-pixel transfers, hidden backing, HD oral cavity and Shy Pack extras...", flush=True)
    up_layers, extras = upgrade_v4_layers(W, H, orig_layers)

    def mk_layer(name: str, src_dict=up_layers, bm="normal", visible=True, opacity=255) -> PSDLayer:
        (l, t, r, b), rgba = src_dict[name]
        return PSDLayer(
            name=name,
            ascii_id=name,
            image=rgba,
            offset_x=l,
            offset_y=t,
            opacity=opacity,
            visible=visible,
            blend_mode=bm,
            auto_crop=True,
        )

    # Exact V4 Painter's Order (Bottom-to-Top) preserving EVERY original group & layer name
    # while enriching `Expr_Shy_Face` and adding `Expr_Shy_Top` (steam puffs)!
    psd_tree = [
        PSDGroup("Head_Hair_Back_Group", "Head_Hair_Back_Group", [mk_layer("Hair_Back")]),
        PSDGroup("Leg_R_Group", "Leg_R_Group", [mk_layer("Thigh_Bare_R"), mk_layer("Sock_R"), mk_layer("Shoe_R")]),
        PSDGroup("Leg_L_Group", "Leg_L_Group", [mk_layer("Thigh_Bare_L"), mk_layer("Sock_L"), mk_layer("Shoe_L")]),
        PSDGroup("Skirt_Group", "Skirt_Group", [mk_layer("Skirt_Panel_R"), mk_layer("Skirt_Panel_L"), mk_layer("Skirt_Center")]),
        PSDGroup("Arm_R_Group", "Arm_R_Group", [mk_layer("Arm_Upper_R"), mk_layer("Arm_Lower_R"), mk_layer("Hand_R")]),
        PSDGroup("Arm_L_Group", "Arm_L_Group", [mk_layer("Arm_Upper_L"), mk_layer("Arm_Lower_L"), mk_layer("Hand_L")]),
        PSDGroup("Blouse_Group", "Blouse_Group", [mk_layer("Sleeve_Short_R"), mk_layer("Sleeve_Short_L"), mk_layer("Sailor_Blouse_Torso")]),
        PSDGroup("Neck_Continuation_Group", "Neck_Continuation_Group", [mk_layer("Neck_Collarbone_Continuation")]),
        PSDGroup("Head_Neck_Group", "Head_Neck_Group", [mk_layer("Neck_Skin")]),
        PSDGroup("Collar_Scarf_Group", "Collar_Scarf_Group", [
            mk_layer("Sailor_Collar"), mk_layer("Scarf_Loop"), mk_layer("Scarf_Tail_R"), mk_layer("Scarf_Tail_L"), mk_layer("Scarf_Knot")
        ]),
        PSDGroup("Head_Face_Group", "Head_Face_Group", [
            mk_layer("Ear_R"), mk_layer("Ear_L"), mk_layer("Face_Base"), mk_layer("Nose_Point")
        ]),
        PSDGroup("Mouth_Open_Alternative", "Mouth_Open_Alternative", [
            mk_layer("Mouth_Cavity"), mk_layer("Mouth_Tongue"), mk_layer("Mouth_Teeth")
        ], visible=False),
        PSDGroup("Mouth_Normal", "Mouth_Normal", [mk_layer("Mouth_Closed")]),
        PSDGroup("Eye_R_Group", "Eye_R_Group", [
            mk_layer("Eye_R_Sclera"), mk_layer("Eye_R_Iris_Base"), mk_layer("Eye_R_Highlight_Main")
        ]),
        PSDGroup("Eye_L_Group", "Eye_L_Group", [
            mk_layer("Eye_L_Sclera"), mk_layer("Eye_L_Iris_Base"), mk_layer("Eye_L_Highlight_Main")
        ]),
        PSDGroup("Expr_Shy_Face", "Expr_Shy_Face", [
            mk_layer("Shy_Blush"),
            mk_layer("Shy_Blush_Lines", extras),
            mk_layer("Shy_Eye_TearGlow_R", extras, bm="add"),
            mk_layer("Shy_Eye_TearGlow_L", extras, bm="add"),
        ], visible=False),
        PSDGroup("Head_Hair_Side_Group", "Head_Hair_Side_Group", [
            mk_layer("Hair_Side_Outer_R"), mk_layer("Hair_Side_Outer_L"), mk_layer("Hair_Tuft_R")
        ]),
        PSDGroup("Head_Hair_Front_Group", "Head_Hair_Front_Group", [
            mk_layer("Hair_Fringe_Blink_Backfill", visible=False),
            mk_layer("Hair_Front_R"), mk_layer("Hair_Front_L"), mk_layer("Hair_Front_Center")
        ]),
        PSDGroup("Eye_Ink_Group", "Eye_Ink_Group", [mk_layer("Eye_R_Eyelash_Upper"), mk_layer("Eye_L_Eyelash_Upper")]),
        PSDGroup("Eye_R_Closed_Alternative", "Eye_R_Closed_Alternative", [mk_layer("Eye_R_Closed")], visible=False),
        PSDGroup("Eye_L_Closed_Alternative", "Eye_L_Closed_Alternative", [mk_layer("Eye_L_Closed")], visible=False),
        PSDGroup("Brows_Normal", "Brows_Normal", [mk_layer("Brow_R"), mk_layer("Brow_L")]),
        PSDGroup("Expr_Shy_Top", "Expr_Shy_Top", [mk_layer("Shy_Steam_Puffs", extras)], visible=False),
        PSDGroup("Head_Anchor_Reference_Group", "Head_Anchor_Reference_Group", [mk_layer("Head_Anchor_Reference")], visible=False),
    ]

    print(f"3. Saving & strictly verifying V4-RigReady PSD -> {OUT_RIGREADY_PSD} ...", flush=True)
    stats = save_psd(OUT_RIGREADY_PSD, W, H, psd_tree, dpi=300)
    vstats = verify_psd_strict(OUT_RIGREADY_PSD)
    print("V4-RigReady Verified:", stats, vstats, flush=True)

    # 4. Export original-resolution cropped PNGs. Only the manifest coordinate
    # system is 0.5x; texture resolution and fractional crop extents are kept.
    print("4. Exporting cropped PNG assets & manifest for V4 Interactive Rig Previewer...", flush=True)
    SCALE_WEB = 0.5  # 1536 x 2752 logical canvas; source textures remain 3072 x 5504.
    manifest_layers = []

    def export_tree(nodes, parent_group="", parent_vis=True):
        for n in nodes:
            if isinstance(n, PSDGroup):
                if n.name == "Head_Anchor_Reference_Group":
                    continue
                export_tree(n.children, n.name, parent_vis and n.visible)
            elif isinstance(n, PSDLayer):
                sub = n.image
                ys, xs = np.nonzero(sub[:, :, 3] > 0)
                if len(ys) == 0:
                    continue
                y0, y1 = max(0, int(ys.min()) - 1), min(sub.shape[0], int(ys.max()) + 2)
                x0, x1 = max(0, int(xs.min()) - 1), min(sub.shape[1], int(xs.max()) + 2)
                crop = sub[y0:y1, x0:x1]
                gx0, gy0 = n.offset_x + x0, n.offset_y + y0
                gw, gh = x1 - x0, y1 - y0
                w_web = gw * SCALE_WEB
                h_web = gh * SCALE_WEB
                fn = f"{n.ascii_id}.png"
                Image.fromarray(crop, mode="RGBA").save(
                    os.path.join(ASSETS_DIR, fn)
                )
                manifest_layers.append({
                    "id": n.ascii_id,
                    "group": parent_group,
                    "file": f"assets/layers/{fn}",
                    "x": gx0 * SCALE_WEB,
                    "y": gy0 * SCALE_WEB,
                    "w": w_web,
                    "h": h_web,
                    "orig_x": gx0,
                    "orig_y": gy0,
                    "orig_w": gw,
                    "orig_h": gh,
                    "blend": n.blend_mode,
                    "visible": parent_vis and n.visible,
                })

    export_tree(psd_tree)
    with open(os.path.join(PREVIEWER_DIR, "assets", "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"canvasW": W * SCALE_WEB, "canvasH": H * SCALE_WEB, "origW": W, "origH": H, "texturePixelRatio": 1.0/SCALE_WEB, "layers": manifest_layers}, f, indent=2)
    print(f"Exported {len(manifest_layers)} web previewer layers.", flush=True)

    # 5. Render Before/After Anti-Clipping QA Sheet!
    qa = Image.new("RGB", (1640, 1080), (36, 40, 52))
    qd = ImageDraw.Draw(qa)

    def paste_pair(orig_k, cx0, cy0, title):
        for col_idx, (src, tag) in enumerate([(orig_layers, "V4 Original"), (up_layers, "V4 RigReady (Fixed)")]):
            bx = cx0 + col_idx * 260
            qd.rounded_rectangle([bx, cy0, bx + 245, cy0 + 305], radius=10, fill=(248, 250, 254), outline=(140, 150, 175), width=2)
            rgba = src[orig_k][1]
            im_c = Image.fromarray(rgba, mode="RGBA")
            sf = min(225 / im_c.width, 255 / im_c.height, 2.5)
            nw, nh = max(1, int(im_c.width * sf)), max(1, int(im_c.height * sf))
            card_bg = Image.new("RGBA", (nw, nh), (248, 250, 254, 255))
            card_bg.alpha_composite(im_c.resize((nw, nh), Image.Resampling.LANCZOS))
            qa.paste(card_bg.convert("RGB"), (bx + (245 - nw) // 2, cy0 + 10 + (260 - nh) // 2))
            qd.text((bx + 10, cy0 + 278), f"{title} - {tag}", fill=(50, 60, 88))

    paste_pair("Face_Base", 20, 20, "Face_Base")
    paste_pair("Hair_Back", 560, 20, "Hair_Back")
    paste_pair("Hair_Side_Outer_R", 1100, 20, "Side_Outer_R")

    # Bottom row: Composite Static V4-RigReady Default vs Enriched Soft Shy Mode vs Mouth Open!
    norm_full = composite_nodes_rgba(W, H, psd_tree, include_hidden=False)
    # Turn ON shy layers for preview
    for g in psd_tree:
        if g.name in ("Expr_Shy_Face", "Expr_Shy_Top"):
            g.visible = True
    shy_full = composite_nodes_rgba(W, H, psd_tree, include_hidden=False)

    # Turn ON Mouth_Open + Eye_Closed for preview
    for g in psd_tree:
        if g.name in ("Mouth_Open_Alternative", "Eye_L_Closed_Alternative", "Eye_R_Closed_Alternative"):
            g.visible = True
        elif g.name in ("Mouth_Normal", "Eye_L_Group", "Eye_R_Group"):
            g.visible = False
    act_full = composite_nodes_rgba(W, H, psd_tree, include_hidden=False)

    for idx, (comp_arr, label, bg_rgb) in enumerate([
        (norm_full, "1. V4-RigReady Default (Repaired Layer Boundaries)", (252, 252, 255)),
        (shy_full, "2. V4-RigReady + Enriched Soft Shy / Blush Mode", (255, 245, 248)),
        (act_full, "3. V4-RigReady + HD Mouth_Open + Eye_Closed + Shy", (246, 252, 248)),
    ]):
        crop_im = Image.new("RGBA", (1340, 1460), (*bg_rgb, 255))
        crop_im.alpha_composite(Image.fromarray(comp_arr[180:1640, 865:2205], mode="RGBA"))
        thumb = crop_im.resize((520, 566), Image.Resampling.LANCZOS).convert("RGB")
        px = 20 + idx * 540
        qa.paste(thumb, (px, 385))
        qd.text((px + 8, 358), label, fill=(235, 242, 255))

    qa.save(os.path.join(PREVIEW_DIR, "v4_rigready_before_after.png"), quality=95)
    print(f"All V4-RigReady steps finished in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
