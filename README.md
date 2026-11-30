# 参考四视图的 Live2D 分层素材生成器

当前版本为 V4：按最初四视图重新制作透明头部原画，在原始分辨率拆分脸、眼睛与头发，再与现有身体、水手服分层合成透明 RGB 8-bit PSD。另提供 RigReady 遮挡区补绘版和本地 Canvas2D 交互预览器。

**当前阶段：绑定素材与运动预演。** 尚未完成 Cubism 网格、变形器、参数绑定与物理制作，也未导出 `.cmo3`、`.moc3`、`.model3.json` 或 `.physics3.json`。网页预览器使用 PNG 图层模拟运动，没有使用 Cubism SDK。完整进度及验证范围见 [当前进度](docs/PROGRESS.md)。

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
| RigReady PSD，23 组、58 图层 | [下载补绘版 PSD](output/Saki_Miyanaga_V4_RigReady_Live2D.psd) |
| 完整透明合成 PNG | [查看 PNG](output/Saki_Miyanaga_Reference4View_V4_Live2D.png) |
| 参数名称与害羞表情参数预设 | [查看 JSON 预设](output/cubism_presets/) |

基础 V4 已通过完整 RLE 校验及独立 psd-tools 读取、透明通道和头/胸区域重合成检查。RigReady 已独立核对结构与 RGBA 缓存；尚未完成编辑器实机绑定验收。

预览与拆件位于 `output/previews/v4_*.png` 和 `output/Saki_Miyanaga_V4_Parts/`；逐层位置与默认显隐记录在 PSD 同名 `.parts.json`。

原画已经保存，重建 PSD 不会再次请求图像生成服务。V4 与 RigReady 构建入口按项目目录定位文件；更换头部原画时，必须重新校准 `head_separator_v4.py` 中的部件分区与关键点；更换身体时，必须调整 `part_separator_v3.py`。

## 本地交互预览

```powershell
python v4_rig_previewer/launch_previewer.py
```

默认打开 `http://127.0.0.1:8765/index.html`。预览器包含 57 张 PNG 及 manifest，实现鼠标跟随、眨眼、音量口型、弹簧运动与枢轴点演示。麦克风口型需在浏览器中允许麦克风访问；其它功能可独立使用。本次 GitHub 整理核对了全部资源引用，没有重新进行浏览器或麦克风实测。

旧版生成脚本和参考素材保留在仓库；旧版 PSD、临时 QA 与缓存仅保留本地。当前 V4、RigReady 交付和预览器运行资源已纳入版本管理。

详细说明见 [V4 重制说明](docs/Live2D_V4_Remake.md) 和 [Cubism 逐步绑定指南](docs/V4_Live2D_Cubism_StepByStep_Guide.md)。旧版入口仍为 `scripts/build_saki_v3_psd.py`。
