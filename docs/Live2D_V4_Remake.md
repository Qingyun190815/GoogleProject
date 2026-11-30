# V4 头部重制

V4 根据最初四视图右侧大头特写，使用内置 imagegen 重新制作完整透明头部原画。身体与制服沿用现有分层；新头部的脸型、眼型、头发、肤色明暗来自新原画。

与 V3 的区别是：不再用旧程序的净面多边形和眼睛绘制覆盖新原画。头部在原始分辨率拆分，最后统一映射到 3072 × 5504 PSD，避免先缩小再放大造成头部线条损失。眼白、虹膜、高光、睫毛、眉、鼻、嘴与头发保留为可独立编辑部件；虹膜中的原生瞳孔形状保持在虹膜层。

文件：

- `assets/reference/saki_v4_head_generated.png`：新透明头部原画。
- `output/Saki_Miyanaga_Reference4View_V4_Live2D.psd`：新版分层文件。
- `output/Saki_Miyanaga_Reference4View_V4_Live2D.png`：完整透明合成 PNG。
- `output/Saki_Miyanaga_V4_Parts/`：裁剪的独立部件 PNG，按同名 `.parts.json` 中的 offset 还原位置。
- `output/previews/v4_preview_face_detail.png`：新版头部与领口预览。
- `output/previews/v4_preview_normal_fullbody.png`：新版全身预览。
- `output/previews/v4_preview_dark_background.png`：透明边缘的深色底检查。
- `output/previews/v4_preview_exploded_parts_sheet.png`：独立部件一览。
- `output/previews/v4_preview_expressions.png`：常态、闭眼、张嘴及脸红的静态合成检查。

PSD 中 `Head_Anchor_Reference_Group` 默认隐藏，仅保存新原画供比对；它没有覆盖在正常可动部件上。旧版 V3 文件保持可用。

## 复现与校验

```powershell
python scripts/build_saki_v4_psd.py
python scripts/verify_saki_v4_psd.py output/Saki_Miyanaga_Reference4View_V4_Live2D.psd
```

构建检查完整 PSD/RLE；独立检查由 psd-tools 完成，包括图层层级、透明通道、隐藏原画组和头/胸区域重合成。`.validation.json` 中另记录新头部原画与拆层合成的脸部像素偏差，衡量拆层是否改变了新原画，不表示与最初参考逐像素一致。

当前文件仍是用于 Cubism 绑定的素材 PSD，没有伪造 `.moc3`、网格或物理文件。生成提示词保存于 `Saki_V4_Imagegen_Prompt.txt`。
