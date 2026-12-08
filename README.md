# 天才麻将少女 Live2D 角色工程

正式选手名单已核对 **98 位**，其中 **92 位**已有全身原画与分层 PSD，**35 位**已有 Cubism 工程和已安装的 VTube Studio 模型，**34 位**已在 VTube Studio 界面逐一载入。正式选手批次排除宫永咲和须贺京太郎。

查看各校制作阶段、已载入名单、下载包内容和安装位置。[逐校进度](output/saki_roster/current_model_progress.md) · [下载与安装](docs/PROGRESS.md) · [GitHub Release](https://github.com/Qingyun190815/GoogleProject/releases/tag/roster-2026-12-08)

## 宫永咲 V4 原始项目

V4 按最初四视图重新制作透明头部原画，在原始分辨率拆分脸、眼睛与头发，再与现有身体、水手服分层合成透明 RGB 8-bit PSD。另提供 RigReady 遮挡区补绘版和本地 Canvas2D / WebGL 交互预览器。

![参考与 V4 重制对照](output/previews/v4_preview_reference_comparison.png)

## 生成与验证

```powershell
python -m pip install -r requirements.txt
python scripts/build_saki_v4_psd.py
python scripts/verify_saki_v4_psd.py output/Saki_Miyanaga_Reference4View_V4_Live2D.psd
python scripts/upgrade_v4_rigready.py
```

| 交付 | 文件 |
| --- | --- |
| V4 基础 PSD，3072 × 5504，22 组、54 图层 | [下载 PSD](output/Saki_Miyanaga_Reference4View_V4_Live2D.psd) |
| RigReady PSD，24 组、59 图层 | [下载补绘版 PSD](output/Saki_Miyanaga_V4_RigReady_Live2D.psd) |
| 完整透明合成 PNG | [查看 PNG](output/Saki_Miyanaga_Reference4View_V4_Live2D.png) |
| 参数名称与害羞表情参数预设 | [查看 JSON 预设](output/cubism_presets/) |

宫永咲的 V4 基础 PSD 和 RigReady PSD 均已通过完整 RLE 校验、独立 psd-tools 读取、透明通道检查及头胸区域重合成检查。

预览与基础拆件位于 `output/previews/v4_*.png` 和 `output/Saki_Miyanaga_V4_Parts/`。基础 V4 的位置与默认显隐记录在同名 `.parts.json`，RigReady 的导出几何与显隐记录在预览器 `assets/manifest.json`。

原画已经保存，重建 PSD 不会再次请求图像生成服务。V4 与 RigReady 构建入口按项目目录定位文件；更换头部原画时，必须重新校准 `head_separator_v4.py` 中的部件分区与关键点；更换身体时，必须调整 `part_separator_v3.py`。

## 本地交互预览

```powershell
python v4_rig_previewer/launch_previewer.py
```

默认打开 `http://127.0.0.1:8765/index.html`。预览器包含 58 张原分辨率 PNG 及 manifest，实现鼠标跟随、眨眼、音量口型、弹簧运动与枢轴点演示。连续网格替代逐条平移的图像切片，邻接发片共享变形，五官与刘海交界保持一致；WebGL 不可用时保留完整图层作刚性回退。

已通过 Chromium 高倍特写、闭眼张嘴、双向极限歪头及透明覆盖回归。麦克风口型需在浏览器中允许麦克风访问，本轮没有实测麦克风。修复范围和复现方式见 [特写修复记录](docs/Closeup_Rendering_Fix.md)。

![相同姿态下的特写修复前后](output/previews/v4_closeup_fix_comparison.png)

运行独立素材检查及浏览器回归：

```powershell
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python scripts/verify_rigready_assets.py
python scripts/verify_previewer_rendering.py
```

报告与固定姿态截图分别生成到 `output/qa/` 和 `output/playwright/`，不需要开启麦克风或连接外部服务。

旧版生成脚本和参考素材保留在仓库；旧版 PSD、临时 QA 与缓存仅保留本地。当前 V4、RigReady 交付和预览器运行资源已纳入版本管理。

详细说明见 [V4 重制说明](docs/Live2D_V4_Remake.md) 和 [Cubism 逐步绑定指南](docs/V4_Live2D_Cubism_StepByStep_Guide.md)。旧版入口仍为 `scripts/build_saki_v3_psd.py`。
