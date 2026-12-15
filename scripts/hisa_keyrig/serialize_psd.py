"""Serialize the already projected layer stream from psd.mjs and round-trip it."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.constants import Compression

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from psd_writer import PSDLayer, save_psd


def build(data: dict, target: Path) -> None:
    w, h = data["width"], data["height"]
    layers = []
    for item in data["layers"]:
        name = item["id"]
        with Image.open(io.BytesIO(base64.b64decode(item["data"]))) as image:
            if image.mode != "RGBA":
                raise ValueError(f"Unexpected layer format {name} {image.mode}")
            rgba = np.asarray(image)
        if not rgba[:, :, 3].any():
            raise ValueError(f"Empty layer {name}")
        opacity = item["opacity"]
        layers.append(PSDLayer(name, name, rgba, item["x"], item["y"],
                               opacity=opacity or 255, visible=opacity > 0))
    if len(set(layer.name for layer in layers)) != len(layers):
        raise ValueError("Duplicate art mesh IDs")
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        pending = Path(scratch) / target.name
        stats = save_psd(str(pending), w, h, layers)
        doc = PSDImage.open(pending)
        if doc.size != (w, h) or doc.depth != 8 or len(doc) != len(layers):
            raise ValueError("PSD dimensions, bit depth or record count changed")
        if doc._record.image_data.compression != Compression.RLE:
            raise ValueError("The merged image is not RLE")
        for decoded, original in zip(doc, layers, strict=True):
            if any(c.compression != Compression.RLE for c in decoded._channels):
                raise ValueError(f"Non-RLE channel in {decoded.name}")
            if (original.name != decoded.name or original.visible != decoded.visible
                    or original.opacity != decoded.opacity):
                raise ValueError(f"Layer metadata changed for {original.name}")
            x, y = decoded.left - original.offset_x, decoded.top - original.offset_y
            expected = original.image[y:y+decoded.height, x:x+decoded.width]
            if not np.array_equal(np.asarray(decoded.topil()), expected):
                raise ValueError(f"Layer pixels changed for {original.name}")
        if doc.topil().mode != "RGBA":
            raise ValueError("PSD lost its merged transparency")
        pending.replace(target)
    stats.update(path=target.name, compression="RLE", rgba_roundtrip=True,
                 hidden=[layer.name for layer in layers if not layer.visible])
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    build(json.load(sys.stdin), Path(sys.argv[1]))
