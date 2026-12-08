"""Build layered and Cubism-import PSDs for the four Chikuma Higashi portraits."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


OUTPUT = ROOT / "output" / "chikumahigashi"
CHARACTERS = (
    "Yuri_Tsuchiya", "Serika_Ogawa", "Megumi_Kamigaki", "Hitomi_Munesue",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("characters", nargs="*", metavar="CHARACTER")
    args = parser.parse_args()
    characters = args.characters or CHARACTERS
    unknown = sorted(set(characters).difference(CHARACTERS))
    if unknown:
        parser.error(f"Unknown Chikuma Higashi player: {', '.join(unknown)}")

    for name in characters:
        path = OUTPUT / "annotations" / f"{name}.json"
        if not path.is_file():
            parser.error(f"Missing portrait annotations for {name}")
        annotation = json.loads(path.read_text(encoding="utf-8"))
        annotation["head"] = expand_head_annotations(annotation["head"])
        report = build_character(
            name, OUTPUT / "art", OUTPUT / "psd", annotation,
            native_destination=OUTPUT / "psd-native", trim_isolated_alpha=True,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
