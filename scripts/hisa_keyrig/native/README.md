# 竹井久原生工程导出

导出器使用本次三张原画所生成的独立网格、分件和参数数据。运行包与编辑器工程从同一份网格数据构建，建模过程无需联网。

在项目根目录运行以下命令。前提是已用本次建模脚本生成 `output/Hisa_KeyRig/native/model.json`、`texture.png` 和 `parts/*.png`，且已将运行时物理设置保存为 `Hisa_KeyArt/Hisa_KeyArt.physics3.json`。

```powershell
node scripts/hisa_keyrig/native/runtime.mjs
node scripts/hisa_keyrig/native/project.mjs
python -B scripts/hisa_keyrig/native/check.py
python -B scripts/hisa_keyrig/native/check_project.py
```

- `runtime.mjs` 生成运行包中的 `Hisa_KeyArt.moc3` 并同步单张纹理图集。每个网格使用独立参数网格。顶点和透明度的终点均取自本次原画绑定数据，参数共同作用时按各自相对中立姿势的偏移量组合。
- `project.mjs` 生成 `output/Hisa_KeyRig/project/Hisa_KeyArt.cmo3`。工程包含分组、原始透明分件、纹理图集及双向坐标映射、眼部蒙版、逐网格关键形和物理设置。工程默认显示可单独编辑的模型图像。若物理文件缺失，工程不写入物理设置，补齐文件后请重新导出。
- `check.py` 调用本机 VTube Studio 的 Live2D Cubism Core，核对实际加载的三角形、顶点、蒙版、图层顺序、UV 和透明度，并逐个测量参数变化。此脚本使用 NumPy。其他机器请按安装位置调整 `CORE` 路径。
- `check_project.py` 从导出的 CAFF 归档回读编辑器工程，校验图集和每张分件的内容、贴图坐标、参数引用、关键形组合和物理设置。此检查不启动编辑器，也无法代替界面实载验收。

## 第三方代码

`stretchy/` 保存 [Stretchy Studio](https://github.com/MangoLion/stretchystudio/tree/24a83a27ba43e43e9d2e3de5e33994594e6199c2/src/io/live2d) 中与文件格式相关的 MIT 授权代码及本工程的修改。来源包括 `moc3writer.js` 的布局、`cmo3writer.js` 的序列化结构、`cmo3/deformerEmit.js` 的参数绑定辅助方法、`cmo3/pngHelpers.js` 的占位图标、`cmo3/constants.js`、`caffPacker.js` 和 `xmlbuilder.js`。修改包括根据本次网格生成多轴关键形、按裁剪分件定位素材、加入图集区域绑定及外部物理参数转换。请保留 [MIT 许可和版权声明](stretchy/LICENSE)。

导出器与源码包不含 Live2D Cubism Core 二进制文件。各角色原画的权利归属与导出器开源许可分别处理。
