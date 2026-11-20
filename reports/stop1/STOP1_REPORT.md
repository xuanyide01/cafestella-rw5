# Stop 1 交付报告：基础数据与 25 MB 体积预算表

> 项目：`com.antigravity.cafestella.rw5`（《星光咖啡馆与死神之蝶》REDMI Watch 5 432×514 移植）  
> 阶段状态：**Stop 1 已完成并通过全量校验**（`reports/stop1/verification.json`：`PASS`），等待验收后进入 Stop 2。

---

## 1. 交付产物清单

| 类别 | 产物路径 | 关键指标 / 说明 |
|---|---|---|
| 剧情图与选项/结局 | `converted/graph.json`, `src/common/graph.js` | 561 节点、189 章节、32 选项支、7 结局（含 `.checkAnyClear` 门控凉音线）、18 个 `adultSlots` 预留位 |
| 剧情分片 | `src/common/story/00/00.txt` .. `14/34.txt` | 41,590 条文本记录，707 个分片，单分片上限 ≤ 24,576 B（实测最大 24,575 B） |
| CG / BG / 立绘映射 | `converted/image-map.json`, `converted/gallery.json`, `src/common/gallery.txt` | 4,293/4,293 图片请求全映射（0 失败），73 个 CG 画廊分组（已标记 `censoredAllAges` / `adultPending`） |
| 立绘规划与层图集 | `reports/stop1/portrait-plan.json`, `src/common/images/`, `src/common/faces/` | 3,551/3,551 立绘解析（0 缺失），965 底层图（953 TLG + 12 PNG），116 身体底图 + 3,293 表情块打包为 824 张 256×256 144 色图集 |
| 原作 UI 素材 | `src/common/ui/`, `src/common/logo.png`, `converted/ui-assets.json` | 12 个文件（95,777 B）：SC 标题主视觉、`deactivelogo_cn` 透明 Logo、`192×192 RGBA` 圆角图标、`title.pimg` 紫/粉按钮、`select_normal/over` 选项条、`Window.pimg` 可可羊皮纸对话框等 |
| OP 抽帧与时间轴 | `src/common/opening/`, `converted/opening/timeline.json` | 来自 `video.xp3#1`（实测验证为简体中文版）；224×126 JPEG (q=30) @ 5 fps，477 帧，时长 95,460 ms |
| 标题曲 / 目录曲 / OP 音频 | `src/common/title-bgm.opus`, `menu-bgm.opus`, `opening-bgm.opus` | `bgm91.opus`（title-bgm, 256.81s）、`bgm01.opus` Morning Coffee（menu-bgm, 284.52s）、`SongOP.opus`（opening-bgm, 93.00s），统一 32 kbps Opus |
| 字体子集 | `src/common/cafestella-text.otf`, `reports/stop1/text-font.json` | 源字体 `data.xp3#31` (`SourceHanSansSC-Regular.otf`)；`desubroutinize=True`, `hinting=False`；3,559 codepoints / 3,561 glyphs；**0 缺失字符**；698,516 B |

---

## 2. 给 DeepSeek 侧预留的成人内容接口说明

1. **`adultSlots`（18 个节点插槽）**：已在 `converted/graph.json` 中标出，对应 18 个 `x_*.ks.scn` 插入位置。
2. **`reports/stop1/adult-pending-images.json`（31 个全年龄替换/待补图项）**：
   - `censoredAllAges`（25 个变体，来自 `ev108a`/`ev109a`/`ev210a`/`ev301a`/`ev403a_censored.pimg`）：均已完成基础压缩图占位映射，DeepSeek 解包 `adult.xp3` 同名无码 `.pimg` 后可直接按 `asset` ID 替换。
   - `adultPending`（6 个变体 `a771..a776`，对应 `ev602a.pimg`，原作仅存于 `adult.xp3`）：基础包使用深色带框占位图保证无崩溃，供 DeepSeek 注入原图。

---

## 3. 25,000,000 字节 & ≤ 4,100 条目体积预算表

> 计量口径：以打包进 `.rpk` 后的 `ZIP_DEFLATED` (compresslevel=6) 字节数与条目数核算，同时列出未压缩磁盘字节数。

### 三大类汇总（已实测）

| 大类 | 条目数 | 未压缩字节 | .rpk ZIP 压缩后字节 | 占比（相对 25,000,000 B） |
|---|---:|---:|---:|---:|
| **图像（BG/CG + 立绘 + 表情图集 + UI + OP 帧）** | 2,163 | 12,265,733 | 12,237,962 | 48.95% |
| **音频（标题曲 + 目录曲 + OP 曲，32k Opus）** | 3 | 2,955,897 | 2,950,829 | 11.80% |
| **文本 + 字体 + 元数据（707 分片 + graph + gallery + OTF）** | 710 | 15,801,628 | 2,522,175 | 10.09% |
| **Stop 1 基础资源实测合计** | **2,876** | **31,023,258** | **17,710,812** | **70.84%** |
| Stop 2 前端代码 / manifest 预估 | ~25 | ~120,000 | ~120,000 | 0.48% |
| **留给 DeepSeek（18 条成人线 + 成人 CG/立绘 + 余量）** | **1,199** | — | **7,169,188** | **28.68%** |
| **规格上限（Spec Limit）** | **4,100** | — | **25,000,000** | **100.00%** |

### 分项明细（`reports/stop1/budget.json`）

| 子项 | 条目数 | 未压缩字节 | ZIP 压缩后字节 | 参数说明 |
|---|---:|---:|---:|---|
| 静态图 `src/common/images/*.jpg` | 734 | 6,850,316 | 6,878,106 | ≤ 432×286 JPEG q=22 |
| 立绘底图 `src/common/images/*.png` | 116 | 1,079,771 | 1,093,230 | 高度 272 px，144 色量化 PNG |
| 表情图集 `src/common/faces/*.png` | 824 | 2,710,364 | 2,606,207 | 256×256 4 合 1，144 色量化 PNG |
| 原作 UI + 图标 `src/common/ui/` & `logo.png` | 12 | 95,777 | 95,912 | 含 192×192 RGBA 圆形图标 |
| OP 帧序列 `src/common/opening/` | 477 | 1,529,505 | 1,564,507 | 224×126 JPEG q=30 @ 5 fps |
| `title-bgm.opus` (`bgm91`) | 1 | 1,078,545 | ~1,078,545 | 256.81s @ 32 kbps |
| `menu-bgm.opus` (`bgm01`) | 1 | 1,501,130 | ~1,501,130 | 284.52s @ 32 kbps |
| `opening-bgm.opus` (`SongOP`) | 1 | 376,222 | ~376,222 | 93.00s @ 32 kbps |
| 剧情分片 `src/common/story/` | 707 | 14,883,886 | 1,893,732 | ≤ 24,576 B/片 UTF-8 JSON |
| `graph.js` + `gallery.txt` + `cafestella-text.otf` | 3 | 917,742 | 628,443 | `desubroutinize=True`, `hinting=False` |

---

## 4. 校验结果（`tools/verify_stop1.py`）

- `nodes`: 561，`storyChunks`: 707，`maxChunkBytes`: 24,575
- `imageMapCount`: 4,293，`unresolved`: 0，`checkedImageFiles`: 1,674（全部尺寸 ≤ 432×286）
- `logo.png`: 192×192 RGBA，四角透明
- `opFrames`: 477（224×126 JPEG）
- `audioTracks`: 3（OggS 头校验通过）
- `fontStringsVerified`: 191,665 条全量文本与画廊字符串字形 100% 命中，0 缺字
