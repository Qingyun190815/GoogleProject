"""Build Cubism-import PSDs for Sangamaki, Karouto, and Urabandai."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


SCHOOLS = {
    "Kei_Arakawa": "sangamaki",
    "Yuuna_Tsuaki": "karouto",
    "Ichigo_Sasano": "karouto",
    "Manami_Moriai": "urabandai",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER")
    args = parser.parse_args()
    characters = args.characters or SCHOOLS
    unknown = sorted(set(characters).difference(SCHOOLS))
    if unknown:
        parser.error(f"Unknown supplementary player: {', '.join(unknown)}")

    for name in characters:
        output = ROOT / "output" / SCHOOLS[name]
        annotation_path = output / "annotations" / f"{name}.json"
        if not annotation_path.is_file():
            parser.error(f"Missing portrait annotations for {name}")
        annotation = json.loads(annotation_path.read_text(encoding="utf-8"))
        annotation["head"] = expand_head_annotations(annotation["head"])
        report = build_character(
            name, output / "art", output / "psd", annotation,
            native_destination=output / "psd-native", trim_isolated_alpha=True,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
