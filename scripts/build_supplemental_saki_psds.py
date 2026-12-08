"""Build layered and Cubism import PSDs for five documented solo entrants."""

from __future__ import annotations

import argparse
import json

from build_kiyosumi_psds import ROOT, build_character
from build_ryuumonbuchi_psds import expand_head_annotations


ENTRANTS = {
    "sanomo": "Nagi_Shinmen",
    "imizusogo": "Yuzuki_Terasaki",
    "kyushusekizan": "Rise_Fujiwara",
    "kuratsuki": "Ayaka_Noguchi",
    "hidashogyo": "Natsu_Fushiya",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="+", choices=ENTRANTS)
    args = parser.parse_args()
    for group in dict.fromkeys(args.groups):
        output = ROOT / "output" / group
        name = ENTRANTS[group]
        annotation_path = output / "annotations" / f"{name}.json"
        annotation = json.loads(annotation_path.read_bytes())
        annotation["head"] = expand_head_annotations(annotation["head"])
        report = build_character(
            name, output / "art", output / "psd", annotation,
            native_destination=output / "psd-native", trim_isolated_alpha=True,
        )
        print(f"{name}: {len(report['layers'])} layers, {report['native_psd']}", flush=True)


if __name__ == "__main__":
    main()
