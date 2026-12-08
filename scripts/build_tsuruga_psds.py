"""Build layered and Cubism-import PSDs for the Tsuruga portraits."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


OUTPUT = ROOT / "output" / "tsuruga"
CHARACTERS = ("Mutsuki_Tsuyama", "Kaori_Senoo", "Satomi_Kanbara", "Momoko_Toyoko", "Yumi_Kajiki")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", choices=CHARACTERS, metavar="CHARACTER")
    args = parser.parse_args()

    for name in args.characters or CHARACTERS:
        guide = OUTPUT / "annotations" / f"{name}.json"
        if not guide.is_file():
            parser.error(f"Missing portrait annotations for {name}")
        annotation = json.loads(guide.read_text(encoding="utf-8"))
        annotation["head"] = expand_head_annotations(annotation["head"])
        # The source PNGs contain isolated specks at up to 10/255 opacity.
        report = build_character(
            name, OUTPUT / "art", OUTPUT / "psd", annotation,
            native_destination=OUTPUT / "psd-native", alpha_floor=10,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
