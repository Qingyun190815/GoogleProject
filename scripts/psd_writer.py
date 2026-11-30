"""
Native Adobe PSD (8BPS, RGB 8-bit) Writer tailored for Live2D Cubism Editor & Photoshop.
Supports:
- Hierarchical Layer Groups / Folders (`lsct` Section Divider)
- Unicode Layer Names (`luni` UTF-16BE) for clean Chinese/Japanese/English names in Cubism
- Live2D-compatible Blend Modes: Normal (`norm`), Multiply (`mul `), Linear Dodge / Add (`lddg`)
- Automatic tight non-transparent bounding-box cropping per layer
- PackBits RLE compression (Type 1) for fast loading and compact file size
- Full RGBA Merged Composite Image preview at EOF
"""

from __future__ import annotations
import struct
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union
import numpy as np
from PIL import Image


BLEND_MODES = {
    "normal": b"norm",
    "multiply": b"mul ",
    "add": b"lddg",          # Linear Dodge (Add) - natively supported by Live2D Cubism
    "linear_dodge": b"lddg",
}


def encode_packbits_row(row_arr: np.ndarray) -> bytes:
    """Fast vectorized-run PackBits RLE encoder for a 1D uint8 numpy scanline."""
    n = len(row_arr)
    if n == 0:
        return b""
    # Find run boundaries using numpy C-speed comparison
    changes = np.empty(n + 1, dtype=np.int32)
    changes[0] = 0
    changes[-1] = n
    diff_idx = np.flatnonzero(row_arr[1:] != row_arr[:-1]) + 1
    run_starts = np.concatenate(([0], diff_idx, [n]))
    run_lens = np.diff(run_starts)
    raw = row_arr.tobytes()

    out = bytearray()
    num_runs = len(run_lens)
    r = 0
    while r < num_runs:
        rlen = int(run_lens[r])
        pos = int(run_starts[r])
        if rlen >= 3:
            val = raw[pos]
            rem = rlen
            while rem >= 3:
                chunk = 128 if rem > 128 else rem
                out.append((257 - chunk) & 0xFF)
                out.append(val)
                rem -= chunk
            if rem > 0:
                # Tiny leftover 1-2 bytes merged if next is also literal, else emit literal
                out.append(rem - 1)
                out.extend(raw[pos + rlen - rem : pos + rlen])
            r += 1
        else:
            lit_start = pos
            lit_end = pos + rlen
            r += 1
            while r < num_runs and int(run_lens[r]) < 3 and (lit_end - lit_start) + int(run_lens[r]) <= 128:
                lit_end += int(run_lens[r])
                r += 1
            out.append((lit_end - lit_start) - 1)
            out.extend(raw[lit_start:lit_end])
    return bytes(out)


def encode_channel_rle(channel_2d: np.ndarray) -> bytes:
    """Encode a 2D uint8 array as PSD RLE channel data (compression=1 + row counts + data)."""
    h, w = channel_2d.shape
    if h == 0 or w == 0:
        return struct.pack(">H", 0)  # Raw 0 bytes for empty layer/group marker
    encoded_rows = [encode_packbits_row(channel_2d[y]) for y in range(h)]
    header = struct.pack(">H", 1)  # 1 = RLE compression
    lengths = struct.pack(f">{h}H", *(len(r) for r in encoded_rows))
    return header + lengths + b"".join(encoded_rows)


def make_pascal_string(ascii_name: str, pad_to: int = 4) -> bytes:
    raw = ascii_name.encode("ascii", errors="replace")[:255]
    total = 1 + len(raw)
    pad = (pad_to - (total % pad_to)) % pad_to
    return struct.pack("B", len(raw)) + raw + (b"\x00" * pad)


def make_luni_block(unicode_name: str) -> bytes:
    """Build `8BIMluni` Additional Layer Info block for UTF-16BE layer name."""
    utf16 = unicode_name.encode("utf-16-be")
    char_count = len(unicode_name)
    payload = struct.pack(">I", char_count) + utf16
    if len(payload) % 2 != 0:
        payload += b"\x00"
    # Pad to 4-byte boundary for broad compatibility
    if len(payload) % 4 != 0:
        payload += b"\x00" * (4 - (len(payload) % 4))
    return b"8BIMluni" + struct.pack(">I", len(payload)) + payload


def make_lsct_block(divider_type: int, blend_key: bytes = b"pass") -> bytes:
    """
    Build `8BIMlsct` Section Divider Setting block for PSD Layer Groups.
    divider_type:
      1 = open folder
      2 = closed folder
      3 = bounding section divider (hidden end-of-group marker at bottom of group)
    """
    if divider_type in (1, 2):
        payload = struct.pack(">I", divider_type) + b"8BIM" + blend_key
    else:
        payload = struct.pack(">I", divider_type)
    return b"8BIMlsct" + struct.pack(">I", len(payload)) + payload


@dataclass
class PSDLayer:
    name: str
    ascii_id: str
    image: np.ndarray  # Full-canvas RGBA uint8 (H, W, 4) or cropped with offset
    offset_x: int = 0
    offset_y: int = 0
    opacity: int = 255
    visible: bool = True
    blend_mode: str = "normal"
    auto_crop: bool = True


@dataclass
class PSDGroup:
    name: str
    ascii_id: str
    children: List[Union["PSDGroup", PSDLayer]] = field(default_factory=list)
    opacity: int = 255
    visible: bool = True
    is_open: bool = True


@dataclass
class _FlatRecord:
    name: str
    ascii_id: str
    top: int
    left: int
    bottom: int
    right: int
    channels_bytes: List[Tuple[int, bytes]]  # [(chan_id, encoded_bytes), ...]
    blend_key: bytes
    opacity: int
    visible: bool
    lsct_type: Optional[int] = None


def _crop_layer_rgba(rgba: np.ndarray, ox: int, oy: int, auto_crop: bool) -> Tuple[int, int, int, int, np.ndarray]:
    h, w, _ = rgba.shape
    if not auto_crop:
        return oy, ox, oy + h, ox + w, rgba
    alpha = rgba[:, :, 3]
    ys, xs = np.nonzero(alpha > 0)
    if len(ys) == 0:
        # Keep a tiny 1x1 transparent pixel at center so Cubism never complains about empty artmesh
        cy, cx = h // 2 + oy, w // 2 + ox
        return cy, cx, cy + 1, cx + 1, np.zeros((1, 1, 4), dtype=np.uint8)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    # Expand by 2px margin inside canvas for clean anti-aliased interpolation in Live2D
    y0 = max(0, y0 - 2)
    x0 = max(0, x0 - 2)
    y1 = min(h, y1 + 2)
    x1 = min(w, x1 + 2)
    return oy + y0, ox + x0, oy + y1, ox + x1, rgba[y0:y1, x0:x1]


def _flatten_nodes_bottom_to_top(nodes: List[Union[PSDGroup, PSDLayer]]) -> List[_FlatRecord]:
    """
    Convert top-to-bottom visual tree (or bottom-to-top list) into PSD bottom-to-top flat records.
    Note: `nodes` is passed in BOTTOM-TO-TOP painter's order (first item is backmost layer,
    last item is frontmost layer), matching intuitive compositing order!
    """
    records: List[_FlatRecord] = []
    empty_chan = struct.pack(">H", 0)  # 2-byte raw empty channel

    for node in nodes:
        if isinstance(node, PSDLayer):
            top, left, bottom, right, sub = _crop_layer_rgba(
                node.image, node.offset_x, node.offset_y, node.auto_crop
            )
            chans = [
                (-1, encode_channel_rle(sub[:, :, 3])),  # Alpha
                (0, encode_channel_rle(sub[:, :, 0])),   # Red
                (1, encode_channel_rle(sub[:, :, 1])),   # Green
                (2, encode_channel_rle(sub[:, :, 2])),   # Blue
            ]
            blend_key = BLEND_MODES.get(node.blend_mode, b"norm")
            records.append(
                _FlatRecord(
                    name=node.name,
                    ascii_id=node.ascii_id,
                    top=top,
                    left=left,
                    bottom=bottom,
                    right=right,
                    channels_bytes=chans,
                    blend_key=blend_key,
                    opacity=int(np.clip(node.opacity, 0, 255)),
                    visible=node.visible,
                    lsct_type=None,
                )
            )
        elif isinstance(node, PSDGroup):
            # 1. Bottom marker: Bounding section divider (`</Layer group>`, lsct=3)
            empty_chans = [(-1, empty_chan), (0, empty_chan), (1, empty_chan), (2, empty_chan)]
            records.append(
                _FlatRecord(
                    name="</Layer group>",
                    ascii_id="</Layer group>",
                    top=0,
                    left=0,
                    bottom=0,
                    right=0,
                    channels_bytes=empty_chans,
                    blend_key=b"norm",
                    opacity=255,
                    visible=True,
                    lsct_type=3,
                )
            )
            # 2. Children (bottom-to-top)
            records.extend(_flatten_nodes_bottom_to_top(node.children))
            # 3. Top marker: Group Header (`lsct` = 1 open or 2 closed)
            records.append(
                _FlatRecord(
                    name=node.name,
                    ascii_id=node.ascii_id,
                    top=0,
                    left=0,
                    bottom=0,
                    right=0,
                    channels_bytes=empty_chans,
                    blend_key=b"norm",
                    opacity=int(np.clip(node.opacity, 0, 255)),
                    visible=node.visible,
                    lsct_type=1 if node.is_open else 2,
                )
            )
    return records


def composite_nodes_rgba(width: int, height: int, nodes: List[Union[PSDGroup, PSDLayer]], include_hidden: bool = False) -> np.ndarray:
    """Composite bottom-to-top node tree into a single RGBA float/uint8 image for preview & merged PSD."""
    canvas = np.zeros((height, width, 4), dtype=np.float32)

    def _apply(items: List[Union[PSDGroup, PSDLayer]], parent_alpha: float = 1.0):
        nonlocal canvas
        for item in items:
            if not item.visible and not include_hidden:
                continue
            eff_opacity = parent_alpha * (item.opacity / 255.0)
            if isinstance(item, PSDGroup):
                _apply(item.children, eff_opacity)
            elif isinstance(item, PSDLayer):
                top, left, bottom, right, sub = _crop_layer_rgba(
                    item.image, item.offset_x, item.offset_y, item.auto_crop
                )
                # Clip to canvas
                cy0, cx0 = max(0, top), max(0, left)
                cy1, cx1 = min(height, bottom), min(width, right)
                if cy1 <= cy0 or cx1 <= cx0:
                    continue
                src = sub[cy0 - top:cy1 - top, cx0 - left:cx1 - left].astype(np.float32) / 255.0
                dst = canvas[cy0:cy1, cx0:cx1]

                sa = src[:, :, 3:4] * eff_opacity
                da = dst[:, :, 3:4]
                sc = src[:, :, :3]
                dc = dst[:, :, :3]

                if item.blend_mode == "multiply":
                    blended_rgb = dc * sc
                    # Standard Porter-Duff blend with backdrop
                    out_rgb_premul = sa * ((1.0 - da) * sc + da * blended_rgb) + (1.0 - sa) * (da * dc)
                elif item.blend_mode in ("add", "linear_dodge"):
                    blended_rgb = np.clip(dc + sc, 0.0, 1.0)
                    out_rgb_premul = sa * ((1.0 - da) * sc + da * blended_rgb) + (1.0 - sa) * (da * dc)
                else:
                    out_rgb_premul = sa * sc + (1.0 - sa) * (da * dc)

                out_a = sa + da * (1.0 - sa)
                safe_a = np.where(out_a > 1e-6, out_a, 1.0)
                out_rgb = np.where(out_a > 1e-6, out_rgb_premul / safe_a, 0.0)
                canvas[cy0:cy1, cx0:cx1, :3] = np.clip(out_rgb, 0.0, 1.0)
                canvas[cy0:cy1, cx0:cx1, 3:4] = np.clip(out_a, 0.0, 1.0)

    _apply(nodes, 1.0)
    return np.round(canvas * 255.0).astype(np.uint8)


def build_resolution_resource(dpi: int = 300) -> bytes:
    """Build Photoshop Image Resource 0x03ED (ResolutionInfo) for 300 DPI."""
    fixed_dpi = dpi << 16  # 16.16 fixed point
    res_data = struct.pack(">ihhihh", fixed_dpi, 1, 2, fixed_dpi, 1, 2)
    # 8BIM + ID(0x03ED) + empty Pascal string (2 zero bytes) + length + data
    return b"8BIM" + struct.pack(">H", 0x03ED) + b"\x00\x00" + struct.pack(">I", len(res_data)) + res_data


def save_psd(
    path: str,
    width: int,
    height: int,
    nodes_bottom_to_top: List[Union[PSDGroup, PSDLayer]],
    dpi: int = 300,
) -> dict:
    """Write a complete RGB 8-bit PSD file and return summary stats."""
    records = _flatten_nodes_bottom_to_top(nodes_bottom_to_top)

    # 1. File Header (26 bytes)
    file_header = struct.pack(
        ">4sH6sHIIHH",
        b"8BPS",
        1,              # Version 1 = PSD
        b"\x00" * 6,
        4,              # 4 channels (RGBA)
        height,
        width,
        8,              # 8 bits per channel
        3,              # 3 = RGB mode
    )

    # 2. Color Mode Data (4 bytes)
    color_mode_section = struct.pack(">I", 0)

    # 3. Image Resources Section
    res_block = build_resolution_resource(dpi)
    image_resources_section = struct.pack(">I", len(res_block)) + res_block

    # 4. Layer & Mask Information Section
    layer_records_bin = bytearray()
    channel_data_bin = bytearray()

    for rec in records:
        layer_records_bin.extend(struct.pack(">iiii", rec.top, rec.left, rec.bottom, rec.right))
        layer_records_bin.extend(struct.pack(">H", len(rec.channels_bytes)))
        for chan_id, cbytes in rec.channels_bytes:
            layer_records_bin.extend(struct.pack(">hI", chan_id, len(cbytes)))
            channel_data_bin.extend(cbytes)

        flags = 0 if rec.visible else 0x02  # bit 1 = invisible
        layer_records_bin.extend(
            struct.pack(
                ">4s4sBBBB",
                b"8BIM",
                rec.blend_key,
                rec.opacity,
                0,      # clipping = base
                flags,
                0,      # filler
            )
        )

        # Extra Data Field
        extra = bytearray()
        extra.extend(struct.pack(">I", 0))  # Layer mask data length = 0
        extra.extend(struct.pack(">I", 0))  # Layer blending ranges length = 0
        extra.extend(make_pascal_string(rec.ascii_id, pad_to=4))
        extra.extend(make_luni_block(rec.name))
        if rec.lsct_type is not None:
            extra.extend(make_lsct_block(rec.lsct_type))

        layer_records_bin.extend(struct.pack(">I", len(extra)))
        layer_records_bin.extend(extra)

    layer_info_payload = bytearray()
    # A negative count declares that the first merged alpha channel is the
    # composite transparency, rather than an unrelated extra/spot channel.
    layer_info_payload.extend(struct.pack(">h", -len(records)))
    layer_info_payload.extend(layer_records_bin)
    layer_info_payload.extend(channel_data_bin)
    if len(layer_info_payload) % 2 != 0:
        layer_info_payload.append(0)

    global_mask_info = struct.pack(">I", 0)
    lm_payload = struct.pack(">I", len(layer_info_payload)) + layer_info_payload + global_mask_info
    layer_and_mask_section = struct.pack(">I", len(lm_payload)) + lm_payload

    # 5. Merged Composite Image Data Section (R, G, B, A order, RLE compressed)
    merged_rgba = composite_nodes_rgba(width, height, nodes_bottom_to_top, include_hidden=False)
    # PSD merged RGB is stored over white; readers remove that matte using
    # the transparency channel. Layer channel data remains straight RGBA.
    # Matte every partial-alpha pixel too, or independent readers darken its
    # edges when they remove a white contribution that was never written.
    merged_alpha = merged_rgba[:, :, 3:4].astype(np.uint16)
    rgb_clean = (
        (
            merged_rgba[:, :, :3].astype(np.uint16) * merged_alpha
            + 255 * (255 - merged_alpha)
            + 127
        )
        // 255
    ).astype(np.uint8)

    all_rows_encoded: List[bytes] = []
    for ch_arr in (rgb_clean[:, :, 0], rgb_clean[:, :, 1], rgb_clean[:, :, 2], merged_rgba[:, :, 3]):
        for y in range(height):
            all_rows_encoded.append(encode_packbits_row(ch_arr[y]))

    image_data_section = (
        struct.pack(">H", 1)  # 1 = RLE
        + struct.pack(f">{4 * height}H", *(len(r) for r in all_rows_encoded))
        + b"".join(all_rows_encoded)
    )

    with open(path, "wb") as f:
        f.write(file_header)
        f.write(color_mode_section)
        f.write(image_resources_section)
        f.write(layer_and_mask_section)
        f.write(image_data_section)

    art_layers = sum(1 for r in records if r.lsct_type is None)
    groups = sum(1 for r in records if r.lsct_type in (1, 2))
    return {
        "path": path,
        "width": width,
        "height": height,
        "art_layers": art_layers,
        "groups": groups,
        "total_records": len(records),
    }
