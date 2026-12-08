"""Validate native Cubism exports and package school teams for VTube Studio."""

from __future__ import annotations

import argparse
import copy
import ctypes as c
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sys
import tempfile
import uuid

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
VTS_DATA = Path(r"D:\SteamLibrary\steamapps\common\VTube Studio\VTube Studio_Data")
KIYOSUMI_MODELS = {
    "Nodoka_Haramura": "原村和 · Nodoka Haramura",
    "Yuuki_Kataoka": "片冈优希 · Yuuki Kataoka",
    "Hisa_Takei": "竹井久 · Hisa Takei",
    "Mako_Someya": "染谷真子 · Mako Someya",
}
RYUUMONBUCHI_MODELS = {
    "Koromo_Amae": "天江衣 · Koromo Amae",
    "Touka_Ryuumonbuchi": "龙门渕透华 · Touka Ryuumonbuchi",
    "Jun_Inoue": "井上纯 · Jun Inoue",
    "Hajime_Kunihiro": "国广一 · Hajime Kunihiro",
    "Tomoki_Sawamura": "泽村智纪 · Tomoki Sawamura",
}
KAZEKOSHI_MODELS = {
    "Mihoko_Fukuji": "福路美穗子 · Mihoko Fukuji",
    "Kana_Ikeda": "池田华菜 · Kana Ikeda",
    "Miharu_Yoshitome": "吉留未春 · Miharu Yoshitome",
    "Sumiyo_Fukabori": "深堀纯代 · Sumiyo Fukabori",
    "Seika_Bundo": "文堂星夏 · Seika Bundo",
}
TSURUGA_MODELS = {
    "Yumi_Kajiki": "加治木由美 · Yumi Kajiki",
    "Momoko_Toyoko": "东横桃子 · Momoko Toyoko",
    "Satomi_Kanbara": "蒲原智美 · Satomi Kanbara",
    "Kaori_Senoo": "妹尾佳织 · Kaori Senoo",
    "Mutsuki_Tsuyama": "津山睦月 · Mutsuki Tsuyama",
}
ACHIGA_MODELS = {
    "Kuro_Matsumi": "松实玄 · Kuro Matsumi",
    "Yuu_Matsumi": "松实宥 · Yuu Matsumi",
    "Ako_Atarashi": "新子憧 · Ako Atarashi",
    "Arata_Sagimori": "鹭森灼 · Arata Sagimori",
    "Shizuno_Takakamo": "高鸭稳乃 · Shizuno Takakamo",
}
SENRIYAMA_MODELS = {
    "Toki_Onjoji": "园城寺怜 · Toki Onjoji",
    "Izumi_Nijo": "二条泉 · Izumi Nijo",
    "Sera_Eguchi": "江口塞拉 · Sera Eguchi",
    "Hiroko_Funakubo": "船久保浩子 · Hiroko Funakubo",
    "Ryuuka_Shimizudani": "清水谷龙华 · Ryuuka Shimizudani",
}
SHIRAITODAI_MODELS = {
    "Teru_Miyanaga": "宫永照 · Teru Miyanaga",
    "Sumire_Hirose": "弘世堇 · Sumire Hirose",
    "Takami_Shibuya": "涩谷尧深 · Takami Shibuya",
    "Seiko_Matano": "亦野诚子 · Seiko Matano",
    "Awai_Ohoshi": "大星淡 · Awai Ohoshi",
}
SHINDOUJI_MODELS = {
    "Kirame_Hanada": "花田煌 · Kirame Hanada",
    "Yoshiko_Yasukouchi": "安河内美子 · Yoshiko Yasukouchi",
    "Hitomi_Ezaki": "江崎仁美 · Hitomi Ezaki",
    "Mairu_Shirouzu": "白水哩 · Mairu Shirouzu",
    "Himeko_Tsuruta": "鹤田姬子 · Himeko Tsuruta",
}
HIMEMATSU_MODELS = {
    "Suzu_Ueshige": "上重漫 · Suzu Ueshige",
    "Yuko_Mase": "真濑由子 · Yuko Mase",
    "Hiroe_Atago": "爱宕洋榎 · Hiroe Atago",
    "Kinue_Atago": "爱宕绢惠 · Kinue Atago",
    "Kyoko_Suehara": "末原恭子 · Kyoko Suehara",
}
EISUI_MODELS = {
    "Komaki_Jindai": "神代小莳 · Komaki Jindai",
    "Tomoe_Karijuku": "狩宿巴 · Tomoe Karijuku",
    "Haru_Takimi": "泷见春 · Haru Takimi",
    "Hatsumi_Usuzumi": "薄墨初美 · Hatsumi Usuzumi",
    "Kasumi_Iwato": "石户霞 · Kasumi Iwato",
}
MIYAMORI_MODELS = {
    "Shiromi_Kosegawa": "小濑川白望 · Shiromi Kosegawa",
    "Aislinn_Wishart": "艾丝琳·维许阿特 · Aislinn Wishart",
    "Kurumi_Kakura": "鹿仓胡桃 · Kurumi Kakura",
    "Sae_Usuzawa": "臼泽塞 · Sae Usuzawa",
    "Toyone_Anetai": "姊带丰音 · Toyone Anetai",
}
RINKAI_MODELS = {
    "Satoha_Tsujigaito": "辻垣内智叶 · Satoha Tsujigaito",
    "Hao_Huiyu": "郝慧宇 · Hao Huiyu",
    "Myeonghwa_Choe": "雀明华 · Myeonghwa Choe",
    "Megan_Davin": "梅根·达万 · Megan Davin",
    "Nelly_Virsaladze": "内莉·维尔萨拉泽 · Nelly Virsaladze",
}
USUZAN_MODELS = {
    "Naruka_Motouchi": "本内成香 · Naruka Motouchi",
    "Chikako_Himori": "桧森誓子 · Chikako Himori",
    "Yuan_Iwadate": "岩馆摇杏 · Yuan Iwadate",
    "Yukiko_Maya": "真屋由晖子 · Yukiko Maya",
    "Sawaya_Shishihara": "狮子原爽 · Sawaya Shishihara",
}
KENTANI_MODELS = {
    "Miyuki_Tsubakino": "椿野美幸 · Miyuki Tsubakino",
    "Sumiko_Yorifuji": "依藤澄子 · Sumiko Yorifuji",
    "Kozue_Furuzuka": "古冢梢 · Kozue Furuzuka",
    "Yuuka_Morigaki": "森垣友香 · Yuuka Morigaki",
    "Riko_Yasufuku": "安福莉子 · Riko Yasufuku",
}
KOSHIGAYA_MODELS = {
    "Sophia_Arai": "新井索菲亚 · Sophia Arai",
    "Hanako_Asami": "浅见花子 · Hanako Asami",
    "Shiori_Mizumura": "水村史织 · Shiori Mizumura",
    "Tamago_Utsugi": "宇津木玉子 · Tamago Utsugi",
    "Keiko_Yagihara": "八木原景子 · Keiko Yagihara",
}
ROSTERS = {
    "kiyosumi": KIYOSUMI_MODELS,
    "ryuumonbuchi": RYUUMONBUCHI_MODELS,
    "kazekoshi": KAZEKOSHI_MODELS,
    "tsuruga": TSURUGA_MODELS,
    "achiga": ACHIGA_MODELS,
    "senriyama": SENRIYAMA_MODELS,
    "shiraitodai": SHIRAITODAI_MODELS,
    "shindouji": SHINDOUJI_MODELS,
    "himematsu": HIMEMATSU_MODELS,
    "eisui": EISUI_MODELS,
    "miyamori": MIYAMORI_MODELS,
    "rinkai": RINKAI_MODELS,
    "usuzan": USUZAN_MODELS,
    "kentani": KENTANI_MODELS,
    "koshigaya": KOSHIGAYA_MODELS,
}
QA = (
    ("F9", "Face Rig QA", "rig_qa.motion3.json", OUTPUT / "rig_qa.motion3.json"),
    ("F10", "Body Rig QA", "body_qa.motion3.json", OUTPUT / "qa" / "body_qa.motion3.json"),
)
IDENTIFIER = re.compile(r"[0-9a-fA-F]{32}")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def model_file(root: Path, name: str) -> Path:
    """Accept only actual files with paths relative to this particular export."""
    relative = PureWindowsPath(name)
    if relative.anchor or ".." in relative.parts or not relative.name:
        raise ValueError(f"not a model-relative reference: {name!r}")
    path = root.joinpath(*relative.parts).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"model reference missing or outside the export: {name!r}")
    return path


def runtime_files(root: Path, slug: str) -> tuple[dict, dict[Path, bytes]]:
    index_file = model_file(root, f"{slug}.model3.json")
    index = read_json(index_file)
    refs = index["FileReferences"]
    if index["Version"] != 3 or not refs["Textures"]:
        raise ValueError("expected a version-3 model index and at least one texture atlas")
    moc = model_file(root, refs["Moc"])
    if moc.suffix.lower() != ".moc3" or moc.read_bytes()[:4] != b"MOC3":
        raise ValueError(f"invalid native MOC3: {moc.name}")

    references = [refs["Moc"], *refs["Textures"]]
    optional = ("Physics", "Pose", "DisplayInfo", "UserData", "MotionSync")
    references.extend(refs[key] for key in optional if refs.get(key))
    references.extend(item["File"] for item in refs.get("Expressions", []))
    for group in refs.get("Motions", {}).values():
        for item in group:
            references.append(item["File"])
            if item.get("Sound"):
                references.append(item["Sound"])
    files = [index_file, *(model_file(root, ref) for ref in references)]
    atlases = set(refs["Textures"])
    for name in atlases:
        with Image.open(model_file(root, name)) as image:
            if image.format != "PNG":
                raise ValueError(f"expected a PNG texture atlas: {name}")
            image.verify()
    root = root.resolve()
    return refs, {path.relative_to(root): path.read_bytes() for path in files}


def core_parameters(dll: c.CDLL, blob: bytes, candidates: set[str]) -> tuple[dict, set[str]]:
    """Return actual MOC3 parameter ranges and detect channels that affect the model."""
    ptr, uint, integer, flt = c.c_void_p, c.c_uint32, c.c_int32, c.c_float
    pointer = c.POINTER

    def fn(name, result, *args):
        native = getattr(dll, name)
        native.restype = result
        native.argtypes = args
        return native

    def aligned(size: int, boundary: int):
        buffer = c.create_string_buffer(size + boundary - 1)
        return buffer, (c.addressof(buffer) + boundary - 1) & -boundary

    moc_memory, address = aligned(len(blob), 64)
    c.memmove(address, blob, len(blob))
    if not fn("csmHasMocConsistency", integer, ptr, uint)(address, len(blob)):
        raise ValueError("VTube Studio's Cubism Core rejected MOC3 integrity/version")
    moc = fn("csmReviveMocInPlace", ptr, ptr, uint)(address, len(blob))
    if not moc:
        raise ValueError("Cubism Core could not load the MOC3")
    size = fn("csmGetSizeofModel", uint, ptr)(moc)
    model_memory, address = aligned(size, 16)
    model = fn("csmInitializeModelInPlace", ptr, ptr, ptr, uint)(moc, address, size)
    if not model:
        raise ValueError("Cubism Core could not initialize the model")
    count = fn("csmGetParameterCount", integer, ptr)(model)
    ids = fn("csmGetParameterIds", pointer(c.c_char_p), ptr)(model)
    ids = [ids[i].decode("utf-8") for i in range(count)]
    limits = [
        fn(f"csmGetParameter{kind}Values", pointer(flt), ptr)(model)[:count]
        for kind in ("Minimum", "Default", "Maximum")
    ]
    ranges = dict(zip(ids, zip(*limits)))
    values = fn("csmGetParameterValues", pointer(flt), ptr)(model)
    drawable_count = fn("csmGetDrawableCount", integer, ptr)(model)
    if not drawable_count:
        raise ValueError("the MOC3 has no drawable meshes")
    vertex_counts = fn("csmGetDrawableVertexCounts", pointer(integer), ptr)(model)
    positions = fn("csmGetDrawableVertexPositions", pointer(pointer(flt)), ptr)
    opacities = fn("csmGetDrawableOpacities", pointer(flt), ptr)
    orders = fn("csmGetDrawableRenderOrders", pointer(integer), ptr)
    update = fn("csmUpdateModel", None, ptr)

    def state():
        update(model)
        xy = positions(model)
        return (
            opacities(model)[:drawable_count],
            orders(model)[:drawable_count],
            tuple(xy[j][:vertex_counts[j] * 2] for j in range(drawable_count)),
        )

    for i, default in enumerate(limits[1]):
        values[i] = default
    neutral = state()
    driven = set()
    for i, name in enumerate(ids):
        if name not in candidates:
            continue
        minimum, default, maximum = ranges[name]
        values[i] = minimum
        changed = state() != neutral
        values[i] = maximum
        if changed or state() != neutral:
            driven.add(name)
        values[i] = default
    return ranges, driven


def matching_qa(motion: dict, limits: dict, driven: set[str]) -> bytes | None:
    curves = []
    segments = points = 0
    for original in motion["Curves"]:
        name = original["Id"]
        if original["Target"] != "Parameter" or name not in driven:
            continue
        curve = copy.deepcopy(original)
        values = curve["Segments"]
        minimum, _, maximum = limits[name]
        values[1] = min(maximum, max(minimum, values[1]))
        points += 1
        i = 2
        while i < len(values):
            segment_type = values[i]
            if segment_type not in (0, 1, 2, 3):
                raise ValueError(f"unsupported QA curve segment: {segment_type}")
            point_count = 3 if segment_type == 1 else 1
            for v in range(i + 2, i + 2 + point_count * 2, 2):
                values[v] = min(maximum, max(minimum, values[v]))
            i += 1 + point_count * 2
            segments += 1
            points += point_count
        curves.append(curve)
    if not curves:
        return None
    amended = copy.deepcopy(motion)
    amended["Curves"] = curves
    amended["Meta"].update(CurveCount=len(curves), TotalSegmentCount=segments, TotalPointCount=points)
    return json_bytes(amended)


def icon_bytes(source: Path) -> bytes:
    with Image.open(source) as image:
        portrait = ImageOps.exif_transpose(image).convert("RGBA")
        bounds = portrait.getbbox()
        if bounds:
            portrait = portrait.crop(bounds)
        icon = ImageOps.fit(portrait, (512, 512), Image.Resampling.LANCZOS, centering=(0.5, 0.0))
        stream = io.BytesIO()
        icon.save(stream, "PNG")
        return stream.getvalue()


def check_config(config_path: Path, slug: str) -> dict:
    config = read_json(config_path)
    if config["FileReferences"]["Model"] != f"{slug}.model3.json" or not IDENTIFIER.fullmatch(str(config["ModelID"])):
        raise ValueError(f"unexpected existing model identity in {config_path}")
    return config


def allocate_model_id(slug: str, available: dict, occupied: dict) -> str:
    if slug in available:
        model_id = available[slug].lower()
        if occupied.get(model_id, {slug}) != {slug}:
            raise ValueError(f"existing model identity conflicts with another VTube Studio model: {model_id}")
        return model_id
    model_id = uuid.uuid4().hex
    while model_id in occupied:
        model_id = uuid.uuid4().hex
    occupied[model_id] = {slug}
    return model_id


def update_config(
    template: dict, slug: str, display_name: str, model_id: str,
    limits: dict, driven: set[str], actions, use_icon: bool,
) -> dict:
    config = copy.deepcopy(template)
    config["Name"] = display_name
    config["ModelID"] = model_id
    config["FileReferences"].update(
        Model=f"{slug}.model3.json", Icon="icon.png" if use_icon else "",
        IdleAnimation="", IdleAnimationWhenTrackingLost="",
    )
    config["SavedActiveExpressions"] = []
    config["ModelSaveMetadata"]["TotalSaveCount"] = 0
    config["Hotkeys"] = []
    config["HotkeySettings"]["UseKeyboardHotkeys"] = True
    keep = []
    for mapping in config["ParameterSettings"]:
        name = mapping["OutputLive2D"]
        if name in driven:
            minimum, _, maximum = limits[name]
            for key in ("OutputRangeLower", "OutputRangeUpper"):
                mapping[key] = min(maximum, max(minimum, mapping[key]))
            keep.append(mapping)
    config["ParameterSettings"] = keep
    for key, label, file_name in actions:
        hotkey = copy.deepcopy(next(item for item in template["Hotkeys"] if item["Action"] == "TriggerAnimation"))
        hotkey.update(Name=label, File=file_name, HotkeyID=uuid.uuid4().hex, Folder="", IsGlobal=False, IsActive=True)
        hotkey["Triggers"].update(Trigger1=key, Trigger2="", Trigger3="", ScreenButton=-1)
        config["Hotkeys"].append(hotkey)
    return config


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
        stage = Path(file.name)
        file.write(data)
    try:
        os.replace(stage, path)
    finally:
        stage.unlink(missing_ok=True)


def write_checked_files(root: Path, files: dict[Path, bytes]) -> dict[Path, str]:
    """Keep separately managed files intact and undo partial changes on copy failure."""
    previous = {}
    expected = {relative: sha256(data) for relative, data in files.items()}
    try:
        for relative, data in files.items():
            path = root / relative
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"destination escaped the model folder: {path}")
            old = path.read_bytes() if path.is_file() else None
            if old != data:
                atomic_write(path, data)
                previous[path] = old
        for relative, digest in expected.items():
            if sha256((root / relative).read_bytes()) != digest:
                raise OSError(f"SHA256 verification failed: {root / relative}")
    except BaseException:
        for path, old in reversed(list(previous.items())):
            if old is None:
                path.unlink()
            else:
                atomic_write(path, old)
        raise
    return expected


def install(root: Path, slug: str, runtime: dict, supplemental: dict) -> None:
    destination = root / slug
    if destination.exists():
        if destination.is_symlink() or destination.resolve().parent != root.resolve():
            raise ValueError(f"unsafe installed model path: {destination}")
        config_path = destination / f"{slug}.vtube.json"
        live_before = config_path.read_bytes()
        check_config(config_path, slug)
        missing = {
            relative: data
            for relative, data in supplemental.items()
            if not (destination / relative).exists()
        }
        hashes = write_checked_files(destination, {**runtime, **missing})
        if config_path.read_bytes() != live_before:
            raise OSError("VTube Studio changed its live configuration during installation")
        print(f"  synced {len(hashes)} files; preserved the installed .vtube.json and existing extras")
    else:
        # Stage outside Live2DModels to avoid the scanner discovering a partial model.
        stage = Path(tempfile.mkdtemp(prefix=f".{slug}.", dir=root.parent))
        try:
            hashes = write_checked_files(stage, {**runtime, **supplemental})
            stage.rename(destination)
        finally:
            if stage.is_dir() and stage.resolve().parent == root.parent.resolve():
                shutil.rmtree(stage)
        print(f"  installed {len(hashes)} files; verified SHA256 for each")
    print(f"  {destination}")


def package(args, slug, display_name, template, dll, qa_motions, occupied, available) -> None:
    root = args.export_root / slug
    if root.is_symlink() or root.resolve().parent != args.export_root.resolve():
        raise ValueError(f"unsafe model export folder: {root}")
    refs, runtime = runtime_files(root, slug)
    tracked = {item["OutputLive2D"] for item in template["ParameterSettings"]}
    tracked.update(curve["Id"] for motion in qa_motions.values() for curve in motion["Curves"])
    physics_inputs, physics_outputs = set(), set()
    if refs.get("Physics"):
        physics = read_json(model_file(root, refs["Physics"]))
        for setting in physics["PhysicsSettings"]:
            physics_inputs.update(item["Source"]["Id"] for item in setting["Input"])
            physics_outputs.update(item["Destination"]["Id"] for item in setting["Output"])
    moc_blob = runtime[Path(*PureWindowsPath(refs["Moc"]).parts)]
    limits, driven = core_parameters(dll, moc_blob, tracked | physics_outputs)
    unknown = (physics_inputs | physics_outputs) - limits.keys()
    if unknown:
        raise ValueError(f"physics references unknown MOC parameters: {sorted(unknown)}")

    actions, supplemental = [], {}
    for key, label, filename, _ in QA:
        if filename not in qa_motions:
            continue
        motion = matching_qa(qa_motions[filename], limits, driven)
        if motion:
            supplemental[Path("animations") / filename] = motion
            actions.append((key, label, filename))
    png = args.icons.get(slug)
    if png is None:
        default_art = args.art_root / f"{slug}.png"
        png = default_art if default_art.is_file() else None
    if png is not None:
        supplemental[Path("icon.png")] = icon_bytes(png)

    cfg_path = Path(f"{slug}.vtube.json")
    if (root / cfg_path).is_file():
        config = check_config(root / cfg_path, slug)
        model_id = config["ModelID"].lower()
        if occupied.get(model_id, {slug}) != {slug}:
            raise ValueError(f"portable model identity conflicts with another VTube Studio model: {model_id}")
        if args.install and available.get(slug, model_id).lower() != model_id:
            print("  preserving separate published and current local VTube Studio IDs")
        if png is not None and not config["FileReferences"].get("Icon"):
            config["FileReferences"]["Icon"] = "icon.png"
            supplemental[cfg_path] = json_bytes(config)
        else:
            supplemental[cfg_path] = (root / cfg_path).read_bytes()
    else:
        model_id = allocate_model_id(slug, available, occupied)
        config = update_config(template, slug, display_name, model_id, limits, driven, actions, png is not None)
        supplemental[cfg_path] = json_bytes(config)
    if set(runtime) & set(supplemental):
        raise ValueError("could not package QA files without replacing native export references")
    write_checked_files(root, supplemental)
    print(f"{slug}: {len(limits)} runtime parameters; {len(driven & tracked)} active tracked/QA channels")
    if physics_outputs:
        print(f"  active physics outputs: {', '.join(sorted(physics_outputs & driven)) or 'none'}")
        idle = physics_outputs - driven
        if idle:
            print(f"  physics outputs without mesh response: {', '.join(sorted(idle))}")
    print(f"  MOC SHA256 {sha256(moc_blob)}")
    print(f"  prepared QA: {', '.join(action[0] for action in actions) or 'none'}")
    if args.install:
        install(args.vts_models, slug, runtime, supplemental)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=ROSTERS, default="kiyosumi", help="school roster (default: kiyosumi)")
    parser.add_argument("--model", action="append", metavar="SLUG", help="repeat to select a subset of the chosen roster")
    parser.add_argument("--export-root", type=Path, help="defaults to output/<group>/VTubeStudio")
    parser.add_argument("--art-root", type=Path, help="defaults to output/<group>/art")
    parser.add_argument("--icon", action="append", default=[], metavar="SLUG=FILE", help="override the local icon image")
    parser.add_argument("--template", type=Path, default=OUTPUT / "VTubeStudio/Saki_Miyanaga_V5_FullBody/Saki_Miyanaga_V5_FullBody.vtube.json")
    parser.add_argument("--core", type=Path, default=VTS_DATA / "Plugins/x86_64/Live2DCubismCore.dll")
    parser.add_argument("--vts-models", type=Path, default=VTS_DATA / "StreamingAssets/Live2DModels")
    parser.add_argument("--install", action="store_true", help="also copy to VTube Studio; unload the affected model first")
    args = parser.parse_args()
    models = ROSTERS[args.group]
    group_root = OUTPUT / args.group
    args.export_root = args.export_root or group_root / "VTubeStudio"
    args.art_root = args.art_root or group_root / "art"
    invalid = set(args.model or ()) - models.keys()
    if invalid:
        parser.error(f"unknown {args.group} model(s): {', '.join(sorted(invalid))}; choose from {', '.join(models)}")
    args.icons = {}
    for value in args.icon:
        key, _, file = value.partition("=")
        if key not in models or not file or key in args.icons:
            parser.error(f"invalid or duplicate --icon: {value!r}")
        args.icons[key] = Path(file)
    selected = list(dict.fromkeys(args.model or [
        slug for slug in models if (args.export_root / slug / f"{slug}.model3.json").is_file()
    ]))
    if not selected:
        parser.error("no native exports found; export .model3.json/.moc3 and texture atlases from Cubism first")
    if args.install and not args.vts_models.is_dir():
        parser.error(f"VTube Studio Live2DModels folder does not exist: {args.vts_models}")
    try:
        template = read_json(args.template)
        dll = c.CDLL(str(args.core.resolve()))
    except (OSError, ValueError) as error:
        parser.error(f"cannot read the VTube Studio configuration template or load Cubism Core: {error}")
    qa_motions = {}
    for _, _, filename, source in QA:
        sibling = args.template.parent / "animations" / filename
        motion_path = source if source.is_file() else sibling
        if not motion_path.is_file():
            print(f"QA source unavailable, skipping {filename}", file=sys.stderr)
            continue
        try:
            qa_motions[filename] = read_json(motion_path)
        except (OSError, ValueError) as error:
            parser.error(f"invalid QA motion source {motion_path}: {error}")

    occupied, available = {}, {}
    for parent in (args.export_root, args.vts_models):
        for path in parent.glob("*/*.vtube.json"):
            try:
                model_id = read_json(path)["ModelID"]
            except (OSError, ValueError, KeyError):
                continue
            if isinstance(model_id, str) and IDENTIFIER.fullmatch(model_id):
                occupied.setdefault(model_id.lower(), set()).add(path.parent.name)
                if path.parent.name in models:
                    available[path.parent.name] = model_id
    failures = 0
    for slug in selected:
        try:
            package(args, slug, models[slug], template, dll, qa_motions, occupied, available)
        except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
            print(f"{slug}: {error}", file=sys.stderr)
            failures += 1
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
