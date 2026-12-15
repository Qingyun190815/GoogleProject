"""Build the portable Takei Hisa runtime sidecars from this rig's native keyforms.

Run python scripts/hisa_keyrig/vts.py after baking model.json.  This command
only writes generated JSON in the staging directory, never installed models.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import uuid

BASE = Path(__file__).resolve().parents[2] / "output/Hisa_KeyRig/native"
STEM = "Hisa_KeyArt"
NAME = "竹井久 · 夕照"
OUT = BASE / STEM
MODEL, VTS, PHYSICS, DISPLAY = [f"{STEM}.{suffix}.json" for suffix in ("model3", "vtube", "physics3", "cdi3")]

# Left and right refer to the performer, not screen coordinates.
CHANNELS = {
    "Head": ("头部", {"AngleX": "左右转头", "AngleY": "抬头与低头", "AngleZ": "左右歪头"}),
    "Eyes": ("目光", {"EyeLOpen": "左眼开合", "EyeROpen": "右眼开合",
                     "EyeBallX": "视线水平", "EyeBallY": "视线垂直"}),
    "Face": ("表情", {"BrowLY": "左眉高低", "BrowRY": "右眉高低", "MouthOpenY": "开口",
                     "MouthForm": "嘴角", "Cheek": "脸红"}),
    "Torso": ("身体", {"BodyAngleX": "转身", "BodyAngleZ": "侧倾", "Breath": "呼吸"}),
    "Wind": ("发束与制服", {"HairFront": "前发", "HairSwingL": "左侧发束",
                         "HairSwingR": "右侧发束", "Ribbon": "领巾", "Skirt": "裙摆"}),
    "Arms": ("手臂", {"ArmL": "左肩", "ArmR": "右肩", "ElbowL": "左肘",
                     "ElbowR": "右肘", "HandL": "左手腕与指尖", "HandR": "右手腕与指尖"}),
}
LABELS = {"Param"+key: value for _, table in CHANNELS.values() for key, value in table.items()}

# VTube face inputs, calibrated ranges, output ranges and smoothing.
TRACK = (
    ("FaceAngleX", "AngleX", -28, 28, -30, 30, 12),
    ("FaceAngleY", "AngleY", -22, 22, -30, 30, 14),
    ("FaceAngleZ", "AngleZ", -36, 36, -30, 30, 16),
    ("FaceAngleX", "BodyAngleX", -39, 39, -10, 10, 31),
    ("FaceAngleZ", "BodyAngleZ", -48, 48, -10, 10, 34),
    ("EyeOpenLeft", "EyeLOpen", .12, .89, 0, 1, 5),
    ("EyeOpenRight", "EyeROpen", .12, .89, 0, 1, 5),
    ("EyeRightX", "EyeBallX", -.88, .88, 1, -1, 9),
    ("EyeRightY", "EyeBallY", -.83, .83, -1, 1, 9),
    ("BrowLeftY", "BrowLY", .09, .92, -.85, .87, 13),
    ("BrowRightY", "BrowRY", .09, .92, -.85, .87, 13),
    ("MouthOpen", "MouthOpenY", .02, .86, 0, 1, 3),
    ("MouthSmile", "MouthForm", .05, .95, -.73, 1, 9),
    ("MouthSmile", "Cheek", .53, 1, 0, .48, 35),
)

# Independent pendulums. A short fringe follows the head, loose ends lag,
# while the collar and skirt react predominantly to the slower torso keys.
CHAINS = {
    "HairFront": (3.1, [("AngleX","X",16), ("AngleY","Y",5), ("AngleZ","Angle",41)],
                  [(6,.78,.79,1.26)]),
    "HairSwingL": (3.65, [("AngleX","X",24), ("AngleZ","Angle",52), ("BodyAngleX","X",7)],
                   [(8,.82,.87,1.09), (9,.89,.84,.91)]),
    "HairSwingR": (3.5, [("AngleX","X",23), ("AngleZ","Angle",50), ("BodyAngleX","X",7)],
                   [(8,.81,.85,1.11), (9,.88,.88,.94)]),
    "Ribbon": (3.7, [("BodyAngleX","X",28), ("BodyAngleZ","Angle",54), ("AngleX","X",6)],
               [(9,.79,.83,1.2), (8,.84,.82,1.03)]),
    "Skirt": (2.45, [("BodyAngleX","X",33), ("BodyAngleZ","Angle",36)],
              [(14,.8,.85,.97)]),
}

# Expression overrides deliberately leave the speech and gaze inputs live.
EXPRESSIONS = {
    "Smile": ("F5", "微笑", {"MouthForm": .96, "Cheek": .31, "BrowLY": .18, "BrowRY": .2}),
    "Wink": ("F6", "眨右眼", {"EyeROpen": 0, "BrowRY": .23, "MouthForm": .85}),
    "Blush": ("F7", "害羞", {"Cheek": .98, "BrowRY": .1, "BrowLY": .17, "MouthForm": .34}),
    "Welcome": ("F9", "展臂", {"ArmL": .37, "ArmR": .36, "ElbowL": .16, "ElbowR": .18,
                            "HandL": -.25, "HandR": .28}),
}
IDLE = "Breath.motion3.json"
WAVE = "Wave.motion3.json"


def identity(suffix):
    return uuid.uuid5(uuid.NAMESPACE_URL, f"urn:hisa:keyart:evening:{suffix}").hex


def display():
    return {
        "Version": 3,
        "Parameters": [
            {"Id": "Param"+key, "GroupId": "ParamGroup"+gid, "Name": name}
            for gid, (_, table) in CHANNELS.items() for key, name in table.items()
        ],
        "ParameterGroups": [
            {"Id": "ParamGroup"+gid, "GroupId": "", "Name": name}
            for gid, (name, _) in CHANNELS.items()
        ],
        "Parts": [{"Id": "PartRoot", "Name": NAME}],
    }


def physics():
    settings = []
    labels = []
    for i, (key, (scale, sources, links)) in enumerate(CHAINS.items(), 1):
        pid = "Param"+key
        uid = "PhysicsSetting"+str(i)
        labels.append({"Id": uid, "Name": LABELS[pid]})
        vertices = []
        y = 0
        for length, mobility, delay, acceleration in [(0, 1, 1, 1), *links]:
            y += length
            vertices.append({"Position": {"X": 0, "Y": y}, "Mobility": mobility,
                             "Delay": delay, "Acceleration": acceleration, "Radius": length})
        settings.append({
            "Id": uid,
            "Input": [
                {"Source": {"Target": "Parameter", "Id": "Param"+src},
                 "Weight": weight, "Type": axis, "Reflect": False}
                for src, axis, weight in sources
            ],
            "Output": [{"Destination": {"Target": "Parameter", "Id": pid},
                        "VertexIndex": len(links), "Scale": scale, "Weight": 100,
                        "Type": "Angle", "Reflect": False}],
            "Vertices": vertices,
            "Normalization": {
                "Position": {"Minimum": -10, "Maximum": 10, "Default": 0},
                "Angle": {"Minimum": -30, "Maximum": 30, "Default": 0},
            },
        })
    return {"Version": 3, "Meta": {
        "PhysicsSettingCount": len(settings), "Fps": 60,
        "TotalInputCount": sum(len(s["Input"]) for s in settings),
        "TotalOutputCount": sum(len(s["Output"]) for s in settings),
        "VertexCount": sum(len(s["Vertices"]) for s in settings),
        "EffectiveForces": {"Gravity": {"X": 0, "Y": -1}, "Wind": {"X": 0, "Y": 0}},
        "PhysicsDictionary": labels,
    }, "PhysicsSettings": settings}


def motion(tracks, duration, loop=False):
    # Restricted cubic curves with horizontal tangents ease through every stop.
    curves, segments = [], 0
    for key, frames in tracks.items():
        if frames[0][0] != 0 or frames[-1][0] != duration:
            raise ValueError(f"Incomplete timeline: {key}")
        points = list(frames[0])
        for (t0, v0), (t1, v1) in zip(frames, frames[1:]):
            if t1 <= t0:
                raise ValueError(f"Unsorted timeline: {key}")
            dt = (t1-t0)/3
            points.extend((1, round(t0+dt, 6), v0, round(t1-dt, 6), v1, t1, v1))
            segments += 1
        curves.append({"Target": "Parameter", "Id": "Param"+key, "Segments": points})
    return {"Version": 3, "Meta": {
        "Duration": duration, "Fps": 60, "Loop": loop, "AreBeziersRestricted": True,
        "CurveCount": len(curves), "TotalSegmentCount": segments,
        "TotalPointCount": len(curves)+3*segments, "UserDataCount": 0, "TotalUserDataSize": 0,
    }, "Curves": curves}


def hotkey(key, label, action, filename="", timeout=0):
    return {
        "HotkeyID": identity("key-"+key), "Name": label, "Action": action,
        "File": filename, "Folder": "", "AutoCreated": False,
        "Triggers": {"Trigger1": key, "Trigger2": "", "Trigger3": "", "ScreenButton": -1},
        "IsGlobal": False, "IsActive": True, "Minimized": False, "StopsOnLastFrame": False,
        "DeactivateAfterKeyUp": False, "OnlyLoadOneRandomItem": False,
        "DeactivateAfterSeconds": bool(timeout), "DeactivateAfterSecondsAmount": timeout or 10,
        "FadeSecondsAmount": .09 if timeout else .28,
        "OnScreenHotkeyColor": {"r": 1, "g": 1, "b": 1, "a": 1},
        "Position": {"X": 0, "Y": 0, "Z": 0, "Rotation": 0},
        "HandGestureSettings": {"GestureLeft": "", "GestureRight": "", "GestureCombinator": "AND",
                                "AllowMirroredGesture": False, "DeactivateExpWhenGestureNotDetected": False,
                                "SecondsUntilDetection": .5, "SecondsDetected": 0, "PercentDetected": 0},
        "SoundConfig": {"SoundActive": False, "StopWhenInactive": False, "StopFadeOutSeconds": 2,
                        "SoundSlots": []},
        "TwitchTriggers": {"Active": False}, "LoadModelSettings": {"LoadAtCurrentPosition": True},
        "ColorOverlay": {"On": False, "IsStaticColor": False, "Display": -1, "WindowName": "",
                         "StaticColor": {"r": 0, "g": 0, "b": 0, "a": 1}},
        "ColorScreenMultiplyPreset": {"ArtMeshMultiplyAndScreenColors": []},
    }


def config(icon):
    actions = [
        hotkey(key, name, "ToggleExpression", k+".exp3.json", .66 if k=="Wink" else 0)
        for k, (key, name, _) in EXPRESSIONS.items()
    ]
    actions.insert(3, hotkey("F8", "轻挥手", "TriggerAnimation", WAVE))
    actions.append(hotkey("F10", "解除表情", "RemoveAllExpressions"))
    return {
        "Version": 1, "Name": NAME, "ModelID": identity("model"),
        "FileReferences": {"Icon": icon, "Model": MODEL, "IdleAnimation": IDLE,
                           "IdleAnimationWhenTrackingLost": ""},
        "ModelSaveMetadata": {"TotalSaveCount": 0},
        "SavedModelPosition": {
            "Position": {"x": 0, "y": 0, "z": 0}, "Rotation": {"x": 0, "y": 0, "z": 0, "w": 1},
            "Scale": {"x": 1, "y": 1, "z": 1},
        },
        "ModelPositionMovement": {"Use": True, "X": 5, "Y": 4, "Z": 4,
                                  "SmoothingX": 14, "SmoothingY": 16, "SmoothingZ": 18},
        "ItemSettings": {"OnlyMoveWhenPinned": False, "AllowNormalHotkeyTriggers": True,
                         **{"Multiplier_HeadAngle"+a: 1 for a in "XYZ"},
                         **{"Shift_HeadAngle"+a: 0 for a in "XY"},
                         **{"Smoothing_HeadAngle"+a: 15 for a in "XYZ"}},
        "PhysicsSettings": {"Use": True, "UseLegacyPhysics": False, "Live2DPhysicsFPS": 3,
                            "PhysicsStrength": 72, "WindStrength": 0, "DraggingPhysicsStrength": 12},
        "GeneralSettings": {"ModelVolume": 90, "TimeUntilTrackingLostIdleAnimation": 0,
                            "EnableExpressionSaving": False},
        "ParameterSettings": [
            {"Folder": "", "Name": LABELS["Param"+out], "Input": src, "InputRangeLower": lo,
             "InputRangeUpper": hi, "OutputRangeLower": lower, "OutputRangeUpper": upper,
             "ClampInput": True, "ClampOutput": True, "UseBlinking": False,
             "UseBreathing": False, "OutputLive2D": "Param"+out, "Smoothing": smooth,
             "Minimized": False}
            for src, out, lo, hi, lower, upper, smooth in TRACK
        ],
        "Hotkeys": actions,
        "HotkeySettings": {"UseOnScreenHotkeys": False, "UseKeyboardHotkeys": True,
                           "SendOnScreenHotkeysToPC": False, "OnScreenHotkeyAlpha": 85},
        "ArtMeshDetails": {"ArtMeshesExcludedFromPinning": [], "ArtMeshesThatDeleteItemsOnDrop": [],
                           "ArtMeshMultiplyAndScreenColors": [], "ArtMeshSceneLightingMultipliers": [],
                           "ModelArtMeshGroups": []},
        "ParameterCustomization": {"ParametersExcludedFromVNetSmoothing": [], "SoundTriggers": []},
        "PhysicsCustomizationSettings": {"PhysicsMultipliersPerPhysicsGroup": [],
                                         "WindMultipliersPerPhysicsGroup": [],
                                         "DraggingPhysicsMultipliersPerPhysicsGroup": []},
        "FolderInfo": {"HotkeyFolders": [], "ConfigItemFolders": []},
        "UserCustomization": {"PreferredLanguageSetBy": "", "PreferredLanguage": "",
                              "AvailableLanguages": [], "UserParamFolderInfo": [], "UserParamInfo": []},
        "SavedActiveExpressions": [], "ModelFolder": "<VTS_MODEL_BASE_PATH_PLACEHOLDER>",
    }


def build():
    references = {
        "Moc": STEM+".moc3", "Textures": ["texture.png"], "Physics": PHYSICS, "DisplayInfo": DISPLAY,
        "Expressions": [{"Name": name, "File": "expressions/"+k+".exp3.json"}
                        for k, (_, name, _) in EXPRESSIONS.items()],
        "Motions": {
            "Idle": [{"File": "animations/"+IDLE, "FadeInTime": .3, "FadeOutTime": .3}],
            "Greeting": [{"File": "animations/"+WAVE, "FadeInTime": .22, "FadeOutTime": .25}],
        },
    }
    files = {
        MODEL: {"Version": 3, "FileReferences": references,
                "Groups": [{"Target": "Parameter", "Name": "LipSync", "Ids": ["ParamMouthOpenY"]},
                           {"Target": "Parameter", "Name": "EyeBlink", "Ids": ["ParamEyeLOpen", "ParamEyeROpen"]}]},
        DISPLAY: display(), PHYSICS: physics(), VTS: config("icon.png" if (OUT/"icon.png").is_file() else ""),
        "animations/"+IDLE: motion({
            "Breath": [(0, .06), (1.84, .82), (4.32, .04), (6.37, .92), (9.16, .06)]
        }, 9.16, loop=True),
        "animations/"+WAVE: motion({
            "ArmR": [(0, 0), (.55, .29), (1.24, .26), (1.83, .29), (2.6, 0)],
            "ElbowR": [(0, 0), (.16, .02), (.64, .43), (1.02, .35), (1.48, .48), (1.92, .38), (2.6, 0)],
            "HandR": [(0, 0), (.43, -.29), (.71, .73), (1.04, -.6), (1.39, .7),
                      (1.74, -.61), (2.04, .53), (2.6, 0)],
        }, 2.6),
    }
    for k, (_, _, params) in EXPRESSIONS.items():
        files["expressions/"+k+".exp3.json"] = {
            "Type": "Live2D Expression", "FadeInTime": .085 if k=="Wink" else .26,
            "FadeOutTime": .145 if k=="Wink" else .32,
            "Parameters": [{"Id": "Param"+key, "Value": value, "Blend": "Overwrite"}
                           for key, value in params.items()],
        }
    return files


def validate(files, rig):
    limits = rig["parameters"]
    def check(key, *values):
        if key not in limits or any(not limits[key]["min"] <= v <= limits[key]["max"] for v in values):
            raise ValueError(f"Invalid parameter or range: {key} {values}")

    cdi = files[DISPLAY]
    if {p["Id"] for p in cdi["Parameters"]} != set(limits):
        raise ValueError("Native and display parameter lists differ")
    folders = {p["Id"] for p in cdi["ParameterGroups"]}
    if any(p["GroupId"] not in folders for p in cdi["Parameters"]):
        raise ValueError("Unresolved parameter group")
    refs = files[MODEL]["FileReferences"]
    if refs["Textures"] != [rig["texture"]]:
        raise ValueError("Unexpected texture atlas")
    for group in files[MODEL]["Groups"]:
        for pid in group["Ids"]:
            check(pid)
    for expr in refs["Expressions"]:
        for p in files[expr["File"]]["Parameters"]:
            check(p["Id"], p["Value"])
    driven = set()
    for m in files[VTS]["ParameterSettings"]:
        pid = m["OutputLive2D"]
        check(pid, m["OutputRangeLower"], m["OutputRangeUpper"])
        driven.add(pid)
    for group in refs["Motions"].values():
        for info in group:
            data = files[info["File"]]
            for curve in data["Curves"]:
                pid, points = curve["Id"], curve["Segments"]
                check(pid, points[1])
                for j in range(2, len(points), 7):
                    check(pid, points[j+2], points[j+4], points[j+6])
                driven.add(pid)
    for chain in files[PHYSICS]["PhysicsSettings"]:
        for src in chain["Input"]:
            check(src["Source"]["Id"])
        for dst in chain["Output"]:
            pid = dst["Destination"]["Id"]
            check(pid)
            if not 0 < dst["VertexIndex"] < len(chain["Vertices"]):
                raise ValueError(f"Unknown particle in {chain['Id']}")
            driven.add(pid)
    actions = files[VTS]["Hotkeys"]
    for key in actions:
        if key["Action"] == "ToggleExpression":
            driven.update(p["Id"] for p in files["expressions/"+key["File"]]["Parameters"])
        elif key["Action"] == "TriggerAnimation":
            files["animations/"+key["File"]]
    if set(limits) != driven:
        raise ValueError(f"Channels without a driver: {set(limits)-driven}")
    if not set(limits).issubset({key for mesh in rig["meshes"] for key in mesh["params"]}):
        raise ValueError("Native channels without mesh bindings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check existing sidecars, moc and atlas without writing.")
    args = parser.parse_args()
    rig = json.loads((BASE/"model.json").read_text(encoding="utf-8-sig"))
    files = build()
    if args.check:
        for path, data in files.items():
            if json.loads((OUT/path).read_text(encoding="utf-8-sig")) != data:
                raise ValueError(f"Stale generated file: {path}")
        for name, magic in [(STEM+".moc3", b"MOC3"), ("texture.png", b"\x89PNG\r\n\x1a\n")]:
            with (OUT/name).open("rb") as f:
                if f.read(len(magic)) != magic:
                    raise ValueError(f"Bad file header: {name}")
    validate(files, rig)
    if not args.check:
        for path, data in files.items():
            target = OUT/path
            target.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n"
            if not target.exists() or target.read_text(encoding="utf-8") != text:
                target.write_text(text, encoding="utf-8", newline="\n")
    print(f"Validated {len(rig['parameters'])} channels, {len(TRACK)} mappings, "
          f"{len(CHAINS)} chains, {len(files[VTS]['Hotkeys'])} hotkeys, {len(files)} JSON files.")


if __name__ == "__main__":
    main()
