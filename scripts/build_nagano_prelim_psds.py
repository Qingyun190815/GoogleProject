"""Build editable and Cubism-import PSDs for Imamiya and Tofukuji."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


SCHOOLS = {
    "imamiya": ("Yoko_Kadomatsu", "Yukari_Douyama", "Mai_Tanaka"),
    "tofukuji": ("Kazuko_Nagamori", "Akiko_Mise", "Chisemi_Kawachi"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("school", choices=SCHOOLS)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER")
    args = parser.parse_args()
    characters = args.characters or SCHOOLS[args.school]
    output = ROOT / "output" / args.school
    for name in characters:
        if name not in SCHOOLS[args.school]:
            parser.error(f"Unknown character for {args.school}: {name}")
        if not (output / "annotations" / f"{name}.json").is_file():
            parser.error(f"Missing portrait annotations for {name}")

    for name in characters:
        annotation_path = output / "annotations" / f"{name}.json"
        annotation = json.loads(annotation_path.read_text(encoding="utf-8"))
        annotation["head"] = expand_head_annotations(annotation["head"])
        report = build_character(
            name, output / "art", output / "psd", annotation,
            native_destination=output / "psd-native", trim_isolated_alpha=True,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
