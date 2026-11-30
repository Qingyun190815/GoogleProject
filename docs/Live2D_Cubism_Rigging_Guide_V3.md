# V3 参考四视图分层 PSD 制作与绑定说明

## 交付范围

本次根据用户给出的正面、侧面、背面与脸部特写参考，使用内置 imagegen 重新生成正面全身底图，并沿用当前 Python 工程导出分层 PSD。参考图用于外观设计；侧面、背面没有被当成已完成的转头关键帧。

PSD 画布为 3072 × 5504，RGB 8-bit，透明背景。新底图先统一到 768 × 1376 的定位坐标，再对拆件进行 4 倍放大。画布尺寸代表输出像素数，不代表原生绘画具有同等分辨率的细节。

输出文件：

- `output/Saki_Miyanaga_Reference4View_V3_Live2D.psd`：分层主文件。
- `output/Saki_Miyanaga_Reference4View_V3_Live2D.png`：完整输出分辨率的透明合成 PNG。
- `output/Saki_Miyanaga_Reference4View_V3_Live2D.parts.json`：每个裁剪 PNG 的位置、尺寸、默认显隐及眼部剪贴建议。
- `output/Saki_Miyanaga_Reference4View_V3_Live2D.validation.json`：构建时的结构与 RLE 验证记录。
- `output/Saki_Miyanaga_Reference4View_V3_Live2D.independent-validation.json`：独立读取验证记录。
- `output/Saki_Miyanaga_V3_Parts/`：各部件独立透明 PNG。PNG 为紧凑裁剪尺寸；按 `.parts.json` 中的 offset 放回完整画布。
- `output/previews/v3_preview_normal_fullbody.png`：常态透明预览。
- `output/previews/v3_preview_dark_background.png`：深色背景边缘检查。
- `output/previews/v3_preview_face_detail.png`：头部与领口细节。
- `output/previews/v3_preview_shy_comparison.png`：常态与害羞的静态合成比较。
- `output/previews/v3_preview_exploded_parts_sheet.png`：部件一览。

## 图层与显隐

脸型修订：以参考特写的双眼中心对齐，保留眼、鼻、嘴和眉毛的位置，拓宽中下脸颊并将下巴从原生坐标 y290 调整至 y294.5。脸部透明轮廓和下颌描边共用同一条曲线；耳下后颈发改置于脸后，避免遮住新下颌。修订前的 PSD、合成图、面部预览和面部脚本保存在 `output/qa/before_face_adjustment/`。

`L/R` 采用角色自身左右，即 `R` 位于画面左侧。正常状态显示脸、眼、闭口、常态眉，以及身体、服装、头发组。

- 每只眼：眼白 → 虹膜 → 瞳孔 → 高光 → 下睫毛 → 上睫毛。虹膜和高光来自新版底图，净面与被遮挡区域有补绘。
- `Eye_R_Closed_Alternative`、`Eye_L_Closed_Alternative` 默认隐藏；使用时与对应睁眼组互斥。
- `Mouth_Open_Alternative` 默认隐藏，含口腔、舌头、牙齿。显示时隐藏 `Mouth_Normal`。这只是两套美术状态，仍需设计连续张合的网格与参数。
- `Expr_Shy_Face`、`Expr_Shy_Top` 默认隐藏。害羞状态显示这两组，并隐藏 `Brows_Normal`、`Mouth_Normal`。
- 上臂、前臂和手掌分别拆开；裙子分为左、中、右三片。关节有基础隐藏区补色，动作较大时需继续检查遮挡和补画。
- 头发使用源图的固有高光，不再额外叠加一层 Add 发光带。

## 在 Cubism 中继续制作

1. 导入 PSD 并检查部件顺序、隐藏状态和透明边缘。
2. 为眼白、虹膜、瞳孔、高光建立所需剪贴关系。当前 PSD 的静态开口已经裁好，变形与视线移动时仍需设置剪贴。
3. 创建网格、父子变形器及眼睛开合、视线、嘴巴、头部与身体角度参数。静态闭眼和开口备选层可作为美术参考。
4. 按实际动作补画遮挡区，制作发丝、领巾和裙子的物理。
5. 完成绑定后导出运行时数据。官方说明中，`.moc3` 是程序使用的模型数据，导出还包括 `.model3.json` 和贴图。

官方文档：[导入 PSD](https://docs.live2d.com/en/cubism-editor-manual/psd-import/)、[导出运行时模型](https://docs.live2d.com/en/cubism-editor-manual/export-moc3-motion3-files/)。

本工程目前没有创建 `.cmo3`、`.moc3`、运行时网格、物理或追踪配置。校验包含 PSD 独立解析和静态合成；没有宣称已在 Cubism 或 VTube Studio 中实机运行。

## 复现

```powershell
python -m pip install -r requirements.txt
python scripts/build_saki_v3_psd.py
python scripts/verify_saki_v3_psd.py output/Saki_Miyanaga_Reference4View_V3_Live2D.psd
```

构建入口根据脚本所在路径定位工程，不依赖固定盘符。V3 的遮罩只适用于本次保存的生成图，不能直接用于任意人物图。

参考原图：`assets/reference/saki_v3_4view_reference.png`。生成原图：`assets/reference/saki_v3_generated.png`。统一坐标后的底图：`assets/reference/saki_v3_base.png`。生成提示词见 `Saki_V3_Imagegen_Prompt.txt`。
