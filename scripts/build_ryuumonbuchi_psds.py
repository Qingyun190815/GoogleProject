"""Build organized and Cubism-ready PSDs for the five Ryūmonbuchi portraits."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from build_kiyosumi_psds import ROOT, build_character
from kiyosumi_head_parts import _eye


OUTPUT = ROOT / "output" / "ryuumonbuchi"
CHARACTERS = (
    "Koromo_Amae",
    "Touka_Ryuumonbuchi",
    "Jun_Inoue",
    "Hajime_Kunihiro",
    "Tomoki_Sawamura",
)


def expand_head_annotations(head: dict) -> dict:
    """Expand the two eye anchors into the common face separator format."""
    anchors = head["eye_anchors"]
    if set(anchors) != {"R", "L"}:
        raise ValueError("Eye anchors must define R (viewer left) and L (viewer right)")
    eyes = {}
    for side, anchor in anchors.items():
        (x, y), (width, height) = anchor["center"], anchor["size"]
        if min(width, height) <= 0:
            raise ValueError("Eye dimensions must be positive")
        eye = _eye(x, y, width, height)
        eye["iris"] = {
            "ellipse": [
                x - width * .28,
                y - height * .45,
                x + width * .28,
                y + height * .45,
            ],
        }
        eye.update(anchor.get("overrides", {}))
        eyes[side] = eye
    spec = {key: value for key, value in head.items() if key != "eye_anchors"}
    spec["eyes"] = eyes
    return spec


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER")
    parser.add_argument("--artwork", type=Path, default=OUTPUT / "art")
    parser.add_argument("--destination", type=Path, default=OUTPUT / "psd")
    parser.add_argument("--native-destination", type=Path, default=OUTPUT / "psd-native")
    parser.add_argument("--annotations", type=Path, default=OUTPUT / "annotations",
                        help="directory containing one JSON file per character")
    args = parser.parse_args()

    characters = args.characters or CHARACTERS
    unknown = set(characters).difference(CHARACTERS)
    if unknown:
        parser.error(f"unknown characters: {', '.join(sorted(unknown))}")
    missing = [name for name in characters if not (args.annotations / f"{name}.json").is_file()]
    if missing:
        parser.error(f"missing portrait annotations: {', '.join(sorted(missing))}")

    for character in characters:
        annotation_file = args.annotations / f"{character}.json"
        annotations_for_character = json.loads(annotation_file.read_text(encoding="utf-8"))
        annotation = {
            "head": expand_head_annotations(annotations_for_character["head"]),
            "body": annotations_for_character["body"],
        }
        report = build_character(
            character, args.artwork, args.destination, annotation,
            native_destination=args.native_destination,
        )
        print(f"{character}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
