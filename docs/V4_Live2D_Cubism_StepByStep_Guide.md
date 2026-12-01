# 宫永咲 V4（官方四视图版）Live2D Cubism 逐步绑定与 VTube Studio 导出实操手册

本手册对应 **V4 PSD** 以及补充遮挡区的 **`output/Saki_Miyanaga_V4_RigReady_Live2D.psd`**（`3072 × 5504`，RGB 8-bit，24 组 / 59 个图层）。RigReady 保留 V4 的主要可见五官与发丝原画，通过像素转移修正拆层边缘，并补齐额头、后脑勺、呆毛斜槽、口腔与害羞增强层。当前网页仅用于运动预演，以下 Cubism 网格与参数制作仍需在编辑器中完成；特写修复与验证范围见 [修复记录](Closeup_Rendering_Fix.md)。

特写修复版增加 `Eye_Ink_Group`，位于前发上方；眼白、虹膜与高光仍在发片后方。`Head_Hair_Front_Group` 内的 `Hair_Fringe_Blink_Backfill` 默认隐藏，用于补齐原睫毛遮住的短发末端。网页以 `1 - eyeOpen` 驱动其透明度；在 Cubism 中需建立对应关键帧，独立左右眨眼时应先拆分左右补绘区。

绑定眨眼时，分别将 `Eye_R_Eyelash_Upper`、`Eye_L_Eyelash_Upper` 的透明度绑定到同侧睁眼参数，完全闭眼时隐藏，并切换为 `Eye_R_Closed`、`Eye_L_Closed`。眼白/虹膜组与独立眼线层都需要关键帧，不能仅切换原眼球组。

> 建议在绑定过程中同步运行 **`python d:\GoogleProject\v4_rig_previewer\launch_previewer.py`** 打开本地交互预览器，点击 **🎯 Cubism 枢轴点** 即可在画面上直观对照全部旋转变形器的精准落点，并随时用鼠标/麦克风验证运动规律与软萌害羞效果！

---

## 第一步：导入 PSD、清理参考层与点亮隐藏组

1. 将 `Saki_Miyanaga_V4_RigReady_Live2D.psd` 拖入 **Live2D Cubism Editor（4.2 / 5.0+）**。
2. 在左侧 **【部件 (Parts)】** 面板中确认以下隐藏组的处理：
   - `Head_Anchor_Reference_Group`：仅用于对齐参考，确认位置无误后保持关闭或删除（不打进纹理集以省空间）。
   - 点亮以下 5 个默认隐藏的动态切换组，并在常态默认参数下将它们的 **不透明度（Opacity）设为 `0%`**：
     - `Eye_L_Closed_Alternative`（左眼闭合替换层）
     - `Eye_R_Closed_Alternative`（右眼闭合替换层）
     - `Mouth_Open_Alternative`（高清口腔/牙齿/舌头）
     - `Expr_Shy_Face`（`Shy_Blush`、`Shy_Blush_Lines`、`Shy_Eye_TearGlow_L/R`）
     - `Expr_Shy_Top`（`Shy_Steam_Puffs`）

---

## 第二步：必设剪贴蒙版（Clipping ID）精确表

在 Cubism 检查器中复制蒙版基准图层的 **ArtMesh ID**，批量粘贴到被剪贴图层的 `剪贴 ID` 栏：

| 部位 | 蒙版基准层（复制其 ID） | 被剪贴图层（多选批量填入） |
| :--- | :--- | :--- |
| **左眼组 (`Eye_L_Group`)** | `Eye_L_Sclera` | `Eye_L_Iris_Base`、`Eye_L_Highlight_Main`、`Shy_Eye_TearGlow_L` |
| **右眼组 (`Eye_R_Group`)** | `Eye_R_Sclera` | `Eye_R_Iris_Base`、`Eye_R_Highlight_Main`、`Shy_Eye_TearGlow_R` |
| **张嘴口腔 (`Mouth_Open_Alternative`)** | `Mouth_Cavity` | `Mouth_Tongue`、`Mouth_Teeth` |

> **关键细节**：将 `Shy_Eye_TearGlow_L/R` 分别剪贴在 `Eye_L_Sclera` / `Eye_R_Sclera` 上，这样开启害羞模式时一旦眨眼闭眼，眼底星光泪光会自动跟着眼白消失，绝不会穿帮透在闭眼线上！

---

## 第三步：网格划分（Mesh）与精确像素枢轴坐标表

1. **自动网格**：全选普通图层点击【自动生成网格 → 标准】。
2. **重点手动加密网格**：`Eye_L/R_Eyelash_Upper`、`Face_Base`（下颌弧线）、`Mouth_Cavity`、`Hair_Tuft_R`、`Skirt_Center / Panel_L / Panel_R`（沿纵褶布线）、`Thigh_Bare_L/R`（膝盖环线加密）。
3. **旋转变形器（Rotation Deformer）精确枢轴落点（3072 × 5504 坐标系）**：

| 变形器名称 | 归属子图层 / 子变形器 | 建议枢轴 `(X, Y)` | 作用说明 |
| :--- | :--- | :---: | :--- |
| `Hip_Master_Warp` | 全身主体（双鞋外） | `(1536, 2900)` | 呼吸沉浮、摆胯与身体总位移 |
| `UpperBody_Z_Rot` | 躯干、双臂、颈部、头部 | `(1536, 2480)` | 上半身侧倾 Z 轴（枢轴在腰线中心） |
| `Neck_Z_Rot` | `Neck_Skin` + `Head_Z_Rot` | `(1536, 1290)` | 颈部半幅随头部转动 |
| `Head_Z_Rot` | `Head_XY_Warp` + `Hair_Back` | `(1536, 1130)` | 头部歪头 Z 轴旋转中心 |
| `Hair_Tuft_R_Rot` | `Hair_Tuft_R` | `(1176, 556)` | 左侧标志大侧翘呆毛根部弹动枢轴 |
| `Scarf_Phys_Root` | `Scarf_Tail_L`, `Scarf_Tail_R` | `(1536, 1692)` | 一年级红领巾结下方双垂片摆动原点 |
| `Arm_R_Shoulder_Rot` / `Arm_L` | `Sleeve_Short` + `Arm_Upper` | `(1150, 1480)` / `(1922, 1480)` | 肩关节旋转（短袖跟转 60%） |
| `Arm_R_Elbow_Rot` / `Arm_L` | `Arm_Lower` + `Hand_Wrist` | `(1030, 2250)` / `(2042, 2250)` | 裸臂手肘弯曲中心 |
| `Hand_R_Wrist_Rot` / `Hand_L` | `Hand_R` / `Hand_L` | `(844, 2824)` / `(2228, 2824)` | 手腕独立转动/挥手 |
| `Skirt_Phys_Root` | `Skirt_Panel_R/Center/L` | `(1536, 2480)` | 三片式双白条海军蓝短裙腰线总摆动 |
| `Leg_R_Knee_Rot` / `Leg_L` | `Sock` + `Ankle_Rot` | `(1316, 3720)` / `(1756, 3720)` | 膝盖微屈与小腿中筒袜联动 |

---

## 第四步：V4 特色“替换层丝滑切换”参数绑定法

V4 PSD 专门为你准备了极其干净的原生闭眼层 (`Eye_L/R_Closed`) 与张嘴口腔组 (`Mouth_Open_Alternative`)，按以下精确参数点位打帧即可实现动画片级丝滑过渡：

### 4.1 眨眼与闭合替换 (`ParamEyeLOpen` / `ParamEyeROpen`：`0.0 ~ 1.0`)
在 `0.0`、`0.18`、`0.25`、`0.55`、`1.0` 打 5 个关键帧：
- **`1.0`（常态睁眼）**：`Eye_Group` 不透明度 `100%`；`Eye_Closed` 不透明度 `0%`。
- **`0.55`（半闭过渡）**：将 `Eye_Eyelash_Upper` 下压至眼眶中线，`Eye_Sclera` 上缘同步下压收拢。
- **`0.25`（切换临界上沿）**：`Eye_Eyelash_Upper` 压成贴近 `Eye_Closed` 弧度的扁平线，`Eye_Group` 不透明度仍 `100%`，`Eye_Closed` 仍 `0%`。
- **`0.18`（瞬切点）**：`Eye_Group` 不透明度切为 `0%`，同时 `Eye_Closed` 切为 `100%`（利用 `0.18 ~ 0.25` 极窄区间隐藏切换痕迹，眨眼瞬间 100% 丝滑！）。
- **`0.0`（完全闭眼）**：保持 `Eye_Closed` 不透明度 `100%`，可向下微落 4px 表现放松闭眼；在 `ParamEyeLSmile = 1.0` 且 `Open = 0.0` 时把 `Eye_Closed` 中段向上拱起呈甜美弯月笑眼 `⌒ ⌒`！

### 4.2 张嘴口腔替换 (`ParamMouthOpenY`：`0.0 ~ 1.0` × `ParamMouthForm`：`-1.0 ~ +1.0`)
在 `ParamMouthOpenY` 上打 `0.0`、`0.12`、`0.16`、`0.5`、`1.0` 关键帧：
- **`0.0 ~ 0.12`**：`Mouth_Closed` 不透明度 `100%`，`Mouth_Open_Alternative` 不透明度 `0%`。
- **`0.16`（微张瞬切点）**：`Mouth_Closed` 切为 `0%`，`Mouth_Open_Alternative`（`Mouth_Cavity` + `Mouth_Tongue` + `Mouth_Teeth`）切为 `100%` 且纵向压扁至 `25%` 高度形成小缝隙！
- **`0.5`（中度张嘴）**：`Mouth_Cavity` 恢复 `75%` 高度，配合 `ParamMouthForm = +1` 拉宽成微笑发声口、`Form = -1` 收窄成圆润 `O / U` 音！
- **`1.0`（饱满元音 A）**：`Mouth_Cavity` 放大至 `115%`，露出上排洁白 `Mouth_Teeth` 与下方粉嫩 `Mouth_Tongue`！

---

## 第五步：头部大角度九轴（对照四视图侧视/背视校准）

1. **`ParamAngleX = ±30`（左右转头）**：
   - 五官、前发三缕向转头方向平移，`Nose_Point` 额外多移动 `15%`；
   - 远侧眼睛横向压缩 `12%`，远侧耳朵内收、近侧耳朵略微外探；
   - **`Hair_Back`（已实心补全！）向反方向平移** 营造圆润后脑勺体积；
   - **标志大呆毛 `Hair_Tuft_R` 三维透视**：参照四视图侧视与背视，向画面左转 (`AngleX < 0`) 时呆毛略微缩短后收，向画面右转 (`AngleX > 0`) 时横向舒展拉长！
2. **`ParamAngleY = ±30`（抬头低头）**：抬头时五官与前发上移、`Neck_Skin` 露长；低头反之。
3. 全选头部变形器执行 **【建模】→【形状的自动生成（四角合成）】** 精修四个斜角。

---

## 第六步：多段摆锤物理（Physics）与“软萌害羞”一键热键导出

### 6.1 多段物理调参预设（照抄填入 Cubism 物理面板）

| 物理组 | 目标部件 | 摆锤段数 | 第1段 (长/摇/迟/复) | 第2段 (长/摇/迟/复) | 质感说明 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **大侧翘呆毛** | `Hair_Tuft_R` | 2 段 | `14 / 0.88 / 0.84 / 1.28` | `9 / 0.92 / 0.80 / 1.38` | Q弹轻快，宫永咲最灵动特征 |
| **前发三缕** | `Hair_Front_R/C/L` | 3 段 | `12 / 0.78 / 0.90 / 1.08` | `10 / 0.84 / 0.86 / 1.02` | 第3段 `8/0.88/0.84/0.96`，错开阻尼 |
| **两侧短发** | `Hair_Side_Outer_R/L` | 2 段 | `16 / 0.74 / 0.91 / 0.96` | `12 / 0.82 / 0.87 / 0.90` | 贴合清爽尖尾短发质感 |
| **宽大红领巾** | `Scarf_Tail_R/L` | 2 段 | `22 / 0.84 / 0.90 / 0.88` | `18 / 0.90 / 0.85 / 0.84` | 左右两片长度微差制造错相飘动 |
| **三片式短裙** | `Skirt_Panel_R/C/L` | 2 段 | `20 / 0.74 / 0.92 / 0.90` | `16 / 0.82 / 0.88 / 0.86` | `Panel_L/R` 幅度设为 `Center` 的 1.35 倍 |

### 6.2 软萌害羞开关 (`ParamShyMode`) 与现成 JSON 配置直接复用
1. 在 Cubism 新建参数 **`ParamShyMode`**（`0.0 ~ 1.0`，默认 `0.0`），将其绑定至 `Expr_Shy_Face`（`Shy_Blush`、`Shy_Blush_Lines`、`Shy_Eye_TearGlow_L/R`）和 `Expr_Shy_Top`（`Shy_Steam_Puffs` 同步上浮 28px）的不透明度 `0% -> 100%`。
2. 编辑 **`4096 × 4096` 纹理集**，导出 `.moc3`、`.model3.json`、`.physics3.json` 到 VTube Studio 模型文件夹。
3. 直接将我已帮你写好的两份标准配置文件复制到模型文件夹中：
   - **`output/cubism_presets/Saki_V4.cdi3.json`**（全参数与部件中文名显示表）
   - **`output/cubism_presets/Shy_Blush.exp3.json`**（0.35s 柔和淡入的软萌害羞+微蹙八字眉表情文件，在 VTube Studio 热键栏绑定 `F1` 即可一键脸红！）
