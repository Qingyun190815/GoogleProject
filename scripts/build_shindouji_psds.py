"""Build editable and Cubism-import PSDs for the five Shindouji portraits."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


OUTPUT = ROOT / "output" / "shindouji"
CHARACTERS = (
    "Kirame_Hanada", "Yoshiko_Yasukouchi", "Hitomi_Ezaki",
    "Mairu_Shirouzu", "Himeko_Tsuruta",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER")
    args = parser.parse_args()
    characters = args.characters or CHARACTERS

    for name in characters:
        if name not in CHARACTERS:
            parser.error(f"Unknown character: {name}")
        if not (OUTPUT / "annotations" / f"{name}.json").is_file():
            parser.error(f"Missing portrait annotations for {name}")

    for name in characters:
        annotation_path = OUTPUT / "annotations" / f"{name}.json"
        annotation = json.loads(annotation_path.read_text(encoding="utf-8"))
        annotation["head"] = expand_head_annotations(annotation["head"])
        report = build_character(
            name, OUTPUT / "art", OUTPUT / "psd", annotation,
            native_destination=OUTPUT / "psd-native", trim_isolated_alpha=True,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
