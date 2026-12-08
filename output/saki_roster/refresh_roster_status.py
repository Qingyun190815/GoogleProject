"""Refresh the Saki roster, copying only model status from disk and UI records."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import sys
import tempfile

ROSTER = Path(__file__).resolve().parent
OUTPUT = ROSTER.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(OUTPUT.parent / "scripts"))
from package_kiyosumi_vts import ROSTERS, VTS_DATA, read_json, runtime_files

CSV = ROSTER / "official_team_roster.csv"
COVERAGE = ROSTER / "official_team_roster_coverage.json"
SUPPLEMENT = ROSTER / "supplemental_team_roster_evidence.json"
SUPPLEMENTAL_CSV = ROSTER / "supplemental_team_roster.csv"
PROGRESS = ROSTER / "current_model_progress.md"
LOADED = "VTube Studio 载入确认"
STAGES = (
    "原画", "分层 PSD", "Cubism 工程", "原生导出", "VTS 安装目录已核对", "VTS 实际载入已确认",
)
EXTRA_MODELS = {
    "achiga": {
        "松实玄": "Kuro_Matsumi", "松实宥": "Yuu_Matsumi", "新子憧": "Ako_Atarashi",
        "鹭森灼": "Arata_Sagimori", "高鸭稳乃": "Shizuno_Takakamo",
    },
    "senriyama": {
        "园城寺怜": "Toki_Onjoji", "清水谷龙华": "Ryuuka_Shimizudani", "江口塞拉": "Sera_Eguchi",
        "船久保浩子": "Hiroko_Funakubo", "二条泉": "Izumi_Nijo",
    },
    "shiraitodai": {
        "宫永照": "Teru_Miyanaga", "弘世堇": "Sumire_Hirose", "涩谷尧深": "Takami_Shibuya",
        "亦野诚子": "Seiko_Matano", "大星淡": "Awai_Ohoshi",
    },
    "shindouji": {
        "花田煌": "Kirame_Hanada", "安河内美子": "Yoshiko_Yasukouchi", "江崎仁美": "Hitomi_Ezaki",
        "白水哩": "Mairu_Shirouzu", "鹤田姬子": "Himeko_Tsuruta",
    },
    "himematsu": {
        "上重漫": "Suzu_Ueshige", "真濑由子": "Yuko_Mase", "爱宕洋榎": "Hiroe_Atago",
        "爱宕绢惠": "Kinue_Atago", "末原恭子": "Kyoko_Suehara",
    },
    "eisui": {
        "神代小莳": "Komaki_Jindai", "狩宿巴": "Tomoe_Karijuku", "泷见春": "Haru_Takimi",
        "薄墨初美": "Hatsumi_Usuzumi", "石户霞": "Kasumi_Iwato",
    },
    "miyamori": {
        "小濑川白望": "Shiromi_Kosegawa", "艾丝琳·维许阿特": "Aislinn_Wishart",
        "鹿仓胡桃": "Kurumi_Kakura", "臼泽塞": "Sae_Usuzawa", "姊带丰音": "Toyone_Anetai",
    },
}


def file_has_signature(path: Path, signature: bytes) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(len(signature)) == signature
    except FileNotFoundError:
        return False


def validated_runtime(folder: Path, slug: str, *, installed: bool = False):
    if not (folder / f"{slug}.model3.json").is_file():
        return None
    try:
        _, files = runtime_files(folder, slug)
        if installed:
            config = read_json(folder / f"{slug}.vtube.json")
            if (config["FileReferences"]["Model"] != f"{slug}.model3.json"
                    or not config.get("ModelID")):
                raise ValueError("VTube Studio config must identify this model")
        return files
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"{folder}: {exc}", file=sys.stderr)
        return None


def status_for(school: str, slug: str, installed_root: Path, loaded: bool):
    if not slug:
        return "待制作", dict.fromkeys(STAGES, False)
    folder = OUTPUT / school
    art = file_has_signature(folder / "art" / f"{slug}.png", b"\x89PNG\r\n\x1a\n")
    psd = file_has_signature(folder / "psd-native" / f"{slug}.psd", b"8BPS")
    editor_file = folder / "cmo3" / f"{slug}.cmo3"
    cubism = editor_file.is_file() and editor_file.stat().st_size > 4
    exported = validated_runtime(folder / "VTubeStudio" / slug, slug)
    installed = validated_runtime(installed_root / slug, slug, installed=True)
    if installed is not None and exported is not None and installed != exported:
        status = "已安装，源导出与安装文件有差异"
    elif installed is not None:
        status = "已安装"
    elif exported is not None:
        status = "已导出，待安装"
    elif cubism:
        status = "Cubism 工程已保存，待导出"
    elif psd:
        status = "已分层，待 Cubism 绑定"
    elif art:
        status = "原画已完成，待分层"
    else:
        status = "待制作"
    return status, dict(zip(STAGES, (art, psd, cubism, exported is not None,
                                     installed is not None, loaded), strict=True))


def write_file(path: Path, content: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(content)
    Path(temporary.name).replace(path)


def markdown(totals, schools, rows, supplemental, timestamp: str) -> str:
    lines = [
        "# 天才麻将少女 Live2D 正式选手制作进度", "",
        f"更新于 {timestamp}。各校麻将队已核对 {totals['按要求制作']} 位制作对象。"
        "资料不足的席位仍待核对。", "",
        "| 学校 | 已核对人数 | 原画 | 分层 PSD | Cubism 工程 | 原生导出 | VTS 已安装 | VTS 界面已载入 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for group in (schools, supplemental):
        for school, counts in group.items():
            cells = (school, counts["人数"], *(counts[k] for k in STAGES))
            lines.append("| " + " | ".join(map(str, cells)) + " |")
    cells = ("**合计**", totals["按要求制作"], *(totals[k] for k in STAGES))
    lines.append("| " + " | ".join(map(str, cells)) + " |")
    lines.extend((
        "", "## 载入记录", "",
        "标有「已确认」的角色曾在 VTube Studio 界面中实际载入。更换模型文件后，当前版本的验收以对应测试记录为准。",
        "",
    ))
    for school in (*schools, *supplemental):
        loaded = [row["姓名中文"] for row in rows if row["学校中文"] == school
                  and row[LOADED].startswith("已确认")]
        if loaded:
            lines.append(f"- **{school}**　{'、'.join(loaded)}")
    lines.extend((
        "", "原生导出核对了正式导出目录中的模型索引、MOC3 和关联资源。安装项还核对了 VTube Studio 配置。",
        "Cubism 工程按 .cmo3 文件记录。验收用暂存版本留在对应模型的 QA 目录。",
        "鹤贺五位已完成原生运行初版。深蓝制服在倾斜时仍有个别袖根和衣摆细缝，待精修。",
        "深堀纯代已在 VTube Studio 实际播放身体 QA，确认身体与裙摆动作。测试后已恢复待机设置。",
        "阿知贺五位已载入，部分发际、肩袖和衣摆仍有细缝。松实宥两条围巾尾已测试独立的摆动参数。",
        "清水谷龙华已在 VTube Studio 复验修订版。最大呼吸幅度下，袖部露底低透明度像素减少 82.6%，颈边、胸侧和袖内仍有局部接缝。",
        "目前的全身动作涵盖身体倾斜、呼吸以及各角色适用的衣摆或配件物理。独立手脚捕捉和真人摄像头联动仍待验证。",
        "宫永咲和须贺京太郎均按要求排除。", "",
        "[官网选手名单](official_team_roster.csv) · [范围与统计](official_team_roster_coverage.json) · "
        "[补充选手名单](supplemental_team_roster.csv) · [补充名单依据](supplemental_team_roster_evidence.json)", "",
    ))
    return "\n".join(lines)


def supplemental_rows():
    manifests = {}
    with SUPPLEMENTAL_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["核对等级"] not in {"A", "B"}:
                continue
            school_key = {"uzuzan": "usuzan"}.get(row["学校键"], row["学校键"])
            if school_key not in manifests:
                manifest = OUTPUT / school_key / "art_manifest.json"
                roles = read_json(manifest).get("角色", []) if manifest.is_file() else []
                manifests[school_key] = {role["姓名日文"]: role["slug"] for role in roles}
            yield dict(row, **{"学校键": school_key}), manifests[school_key].get(row["姓名日文"], "")


def refresh(installed_root: Path, loaded_now: set[str], loaded_earlier: set[str]):
    if not installed_root.is_dir():
        raise ValueError(f"VTube Studio model directory not found: {installed_root}")
    with CSV.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames)
        rows = list(reader)
    if LOADED not in fields:
        fields.append(LOADED)
    labels = {
        school: {label.split(" · ", 1)[0]: slug for slug, label in models.items()}
        for school, models in ROSTERS.items()
    }
    labels.update(EXTRA_MODELS)
    totals = dict.fromkeys(STAGES, 0)
    schools = defaultdict(lambda: {"人数": 0, **dict.fromkeys(STAGES, 0)})
    scoped = [row for row in rows if row["处理"] == "制作"]
    for row in scoped:
        row["本地模型标识"] = row["本地模型标识"] or labels.get(row["学校键"], {}).get(row["姓名中文"], "")
    slugs = {row["本地模型标识"] for row in scoped} - {""}
    extra_rows = list(supplemental_rows())
    extra_slugs = {slug for _, slug in extra_rows} - {""}
    unknown = (loaded_now | loaded_earlier) - slugs - extra_slugs
    if unknown:
        raise ValueError(f"载入记录未匹配到名单: {', '.join(sorted(unknown))}")

    for row in scoped:
        slug = row["本地模型标识"]
        if slug in loaded_now:
            row[LOADED] = "已确认（本轮）"
        elif slug in loaded_earlier and not row.get(LOADED, "").startswith("已确认"):
            row[LOADED] = "已确认（此前）"
        row[LOADED] = row.get(LOADED) or "尚无确认"
        row["模型状态快照"], stages = status_for(row["学校键"], slug, installed_root,
                                                 row[LOADED].startswith("已确认"))
        school = schools[row["学校中文"]]
        school["人数"] += 1
        for name, present in stages.items():
            school[name] += int(present)
            totals[name] += int(present)

    data = read_json(COVERAGE)
    data["合计"].update({
        "已具有本地角色标识": len(slugs), "尚无本地角色标识": len(scoped) - len(slugs), **totals,
    })
    timestamp = datetime.now().astimezone().isoformat(timespec="minutes")
    data["模型状态更新"] = timestamp
    data["各校制作进度"] = dict(schools)
    data["状态说明"] = (
        "模型状态取自正式原画、PSD、Cubism 工程和原生运行目录。安装核对使用 VTube Studio 安装目录、"
        "模型资源和配置。实际载入使用独立的 VTube Studio 界面确认记录。"
    )
    data["VTube Studio 载入记录"] = {
        row["本地模型标识"]: row[LOADED] for row in scoped if row[LOADED].startswith("已确认")
    }
    extra_loads = data.get("补充名单载入记录", {})
    for slug in extra_slugs & loaded_earlier:
        extra_loads.setdefault(slug, "已确认（此前）")
    for slug in extra_slugs & loaded_now:
        extra_loads[slug] = "已确认（本轮）"
    data["补充名单载入记录"] = extra_loads
    supplemental = defaultdict(lambda: {"人数": 0, **dict.fromkeys(STAGES, 0)})
    for row, slug in extra_rows:
        _, stages = status_for(row["学校键"], slug, installed_root, slug in extra_loads)
        school = supplemental[row["学校中文"]]
        school["人数"] += 1
        for stage, present in stages.items():
            school[stage] += int(present)
    combined = {stage: sum(group[stage] for group in supplemental.values()) + count
                for stage, count in totals.items()}
    combined["按要求制作"] = len(scoped) + sum(group["人数"] for group in supplemental.values())
    supplemental_scope = read_json(SUPPLEMENT)["名单合计"]
    if combined["按要求制作"] != supplemental_scope["合并制作对象"]:
        raise ValueError("补充名单人数与范围统计不一致")
    data["补充名单制作进度"] = supplemental
    data["合并制作进度"] = combined

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fields)
    writer.writeheader()
    writer.writerows(rows)
    write_file(CSV, output.getvalue().encode("utf-8-sig"))
    write_file(COVERAGE, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    verified = scoped + [dict(row, **{LOADED: extra_loads[slug]}) for row, slug in extra_rows if slug in extra_loads]
    write_file(PROGRESS, markdown(combined, schools, verified, supplemental, timestamp).encode("utf-8"))
    print(combined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vts-models", type=Path, default=VTS_DATA / "StreamingAssets" / "Live2DModels")
    parser.add_argument("--loaded", nargs="+", default=[], help="models confirmed in the VTube Studio UI this round")
    parser.add_argument("--loaded-earlier", nargs="+", default=[], help="models confirmed before this round")
    args = parser.parse_args()
    refresh(args.vts_models, set(args.loaded), set(args.loaded_earlier))
