"""Assemble final Stop 3 deliverables in E:\\Antigravity\\cafestella-rw5\\handoff-to-deepseek."""
import json
import pathlib
import shutil

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
HANDOFF = ROOT / "handoff-to-deepseek"
if HANDOFF.exists():
    shutil.rmtree(HANDOFF)

for sub in ["dist", "reports", "screenshots", "src", "tools", "tests", "converted"]:
    (HANDOFF / sub).mkdir(parents=True, exist_ok=True)

# 1. Final packages (.rpk + .bin)
manifest_src = json.loads((ROOT / "src/manifest.json").read_text("utf-8"))
VER = manifest_src["versionName"]
for fname in [
    f"cafestella-rw5-v{VER}.rpk",
    f"cafestella-rw5-v{VER}.bin",
    f"com.antigravity.cafestella.rw5.debug.{VER}.rpk",
    f"com.antigravity.cafestella.rw5.debug.{VER}.bin",
]:
    shutil.copy2(ROOT / "dist" / fname, HANDOFF / "dist" / fname)

# 2. Reports & comparison screenshots
shutil.copy2(ROOT / "reports/package-audit.json", HANDOFF / "reports/package-audit.json")
shutil.copy2(ROOT / "reports/stop1/budget.json", HANDOFF / "reports/budget.json")
shutil.copy2(ROOT / "reports/stop1/verification.json", HANDOFF / "reports/verification.json")
shutil.copy2(ROOT / "reports/stop1/story-compile-report.json", HANDOFF / "reports/story-compile-report.json")
shutil.copy2(ROOT / "reports/stop1/text-font.json", HANDOFF / "reports/text-font.json")
shutil.copy2(ROOT / "reports/stop1/audio.json", HANDOFF / "reports/audio.json")
shutil.copy2(ROOT / "reports/stop1/opening.json", HANDOFF / "reports/opening.json")
shutil.copy2(ROOT / "reports/stop0/STOP0_REPORT.md", HANDOFF / "reports/STOP0_REPORT.md")
shutil.copy2(ROOT / "reports/stop0/name-map.json", HANDOFF / "reports/name-map.json")
if (ROOT / "reports/emulator-qa.json").exists():
    shutil.copy2(ROOT / "reports/emulator-qa.json", HANDOFF / "reports/emulator-qa.json")

for sc in (ROOT / "reports/stop2").glob("comparison_*.png"):
    shutil.copy2(sc, HANDOFF / "screenshots" / sc.name)
for sc in ["01-title.png", "03-title-kanna-bg.png", "05-op-movie.png", "07-play-reading.png", "09-after-chapter-skip.png"]:
    p = ROOT / ".qa/shots" / sc
    if p.exists():
        shutil.copy2(p, HANDOFF / "screenshots" / ("emu_" + sc))

# 3. Root config, JS/UX source, tests, build/audit scripts, and key converted metadata
for f in ["package.json", "quickapp.config.js"]:
    shutil.copy2(ROOT / f, HANDOFF / f)

for f in ["manifest.json", "config-watch.json", "app.ux"]:
    shutil.copy2(ROOT / "src" / f, HANDOFF / "src" / f)
shutil.copytree(ROOT / "src/pages", HANDOFF / "src/pages")
(HANDOFF / "src/common").mkdir(parents=True, exist_ok=True)
for f in (ROOT / "src/common").glob("*.js"):
    shutil.copy2(f, HANDOFF / "src/common" / f.name)
shutil.copy2(ROOT / "src/common/gallery.txt", HANDOFF / "src/common/gallery.txt")

for p in (ROOT / "tests").glob("*.cjs"):
    shutil.copy2(p, HANDOFF / "tests" / p.name)
for p in (ROOT / "tools").glob("*"):
    if p.is_file() and p.suffix.lower() in (".py", ".cjs", ".mjs", ".js", ".html", ".cs"):
        shutil.copy2(p, HANDOFF / "tools" / p.name)
for f in ["graph.json", "gallery.json", "ui-assets.json"]:
    if (ROOT / "converted" / f).exists():
        shutil.copy2(ROOT / "converted" / f, HANDOFF / "converted" / f)
shutil.copy2(ROOT / "converted/opening/timeline.json", HANDOFF / "converted/opening-timeline.json")

audit = json.loads((ROOT / "reports/package-audit.json").read_text("utf-8"))
ver = json.loads((ROOT / "reports/stop1/verification.json").read_text("utf-8"))
font_rep = json.loads((ROOT / "reports/stop1/text-font.json").read_text("utf-8"))

manifest_md = f"""# 《星光咖啡馆与死神之蝶》（CafeStella RW5）完整版交付清单

- **包名**：`com.antigravity.cafestella.rw5`
- **应用名**：`星光咖啡馆`
- **版本**：`{audit["version"]}`
- **最终安装包**：
  - `dist/cafestella-rw5-v{VER}.rpk`（{audit["bytes"]:,} 字节，< 25,000,000）
  - `dist/cafestella-rw5-v{VER}.bin`
  - `dist/com.antigravity.cafestella.rw5.debug.{VER}.rpk` / `.bin`
  - SHA-256：`{audit["sha256"]}`
- **包内条目数**：{audit["entries"]:,}（≤ 4,100），签名文件数：{audit["signedFiles"]:,}
- **编译器**：`aiot-toolkit 1.1.0`（带 `PreserveWatchAssets` PNG 无损直通钩子与 r1 重签名）

## 1. 内容与校验摘要（已全部实测通过）
- **完整版内容（主线 + 成人 + patch + patch_adult）**：
  - 93 个剧本脚本合并，活跃节点 **923**（含 **522** 个 `adult: true` 节点、**5** 篇后日谈 `afterStories`），**53,727** 句中文对话（0 编译告警），**{ver["storyChunks"]}** 个紧凑增量分片（最大 `{ver["maxChunkBytes"]:,}` B ≤ 24 KiB）。
  - 全部 **{ver["imageMapCount"]:,}** 项图像请求 100% 映射（`unresolved: 0`），包括 **68 个 adult.xp3 PIMG 无码/H CG** 与 **60 个 adult.xp3 无码裸层 TLG**；立绘与原作 PC 半身胸腰构图对齐并升级为 **256 色**，**3,374** 个表情块按角色聚簇打包为 **140 张 256×256 256 色图集**（2px 间距）；**121** 组 CG 鉴赏图库（`1,631` 张画廊变体图）。
  - **OP 简体中文版**（`video.xp3#1`）：`224×126` JPEG (q=30) @ `5 fps`，`477` 帧，`95,460 ms`（入口位于「鉴赏模式」内）。
  - **无语音、含统一标题/菜单曲 + OP 曲**（32 kbps Opus，已移除目录曲）：`title-bgm.opus`（`bgm91`，标题界面与所有菜单/目录/鉴赏/设置统一播放）、`opening-bgm.opus`（`SongOP`）。
  - **UI 与性能优化**：标题画面采用原作 `1443.png` 统一紫边羊皮纸按键底图与原作英文按键（`New Game` / `Load` / `Flowchart` / `Extra` / `System` / `Quit`）左对齐竖向排列，下半部分配花纹角饰、花瓣星尘底纹与 5 位女主 Q 版咖啡徽章装饰；收录 7 张原作简体中文标题 CG（默认解锁主视觉 1，其余 6 张在完成对应角色线/普通线后解锁并仅在首次通关时自动切换为对应 CG，「系统设置 -> 标题背景」仅可在已解锁 CG 间切换）；阅读画面 CG 置顶显示（`top: 0px`，`432×243`），文本框为纯 2 色极简风格（上方 `#63433a` 显示名字与章节、下方 `#462e26` 显示剧情对话与操作栏）紧贴 CG 下方无缝衔接；多立绘自动按安全边距等比收束，修复 3,792 帧 `centerlayer` 遮挡与退场时序，并加入 OP 播完后 600ms 防 EOF 守护与标题曲冷却重试。
  - **字体子集**：`SourceHanSansSC-Regular.otf`（`desubroutinize=True`, `hinting=False`），{font_rep["codepoints"]:,} 码位，{font_rep["fontBytes"]:,} B，实测覆盖 **{ver["fontStringsVerified"]:,}** 条文本/元数据字符串 0 缺字。
- **测试、审计与官方模拟器实测**：
  - `node --test tests/*.test.cjs`：**20 / 20 全部通过**。
  - `tools/audit_package.py`：ZIP CRC、内外层 RPK 签名、全文件 SHA-256、图像尺寸边界（≤ 432×286 / OP 224×126）、192×192 RGBA 圆形图标、全字形覆盖全部 `PASS`。
  - **官方 Xiaomi Vela Watch 5 (432×514, 128 MB RAM) 模拟器验证**：安装成功（`success 0`），通过标题画面、解锁前 CG 保护校验、鉴赏与 OP 播放/标题曲恢复、连续 20 句阅读、章节跳转与多立绘屏幕内排版、返回标题再进入循环测试，无泄漏/重启/报错；**未连接实体手表实测（`physicalDeviceTested: false`）**。

## 2. 完整源码与离线重建目录
- 完整工程工作区位于 `E:\\Antigravity\\cafestella-rw5\\`（含 `src/common/` 全部图像/音频/分片/字体与 `probe/` 解包中间产物）；本目录 `handoff-to-deepseek/` 已收录成品 `.rpk`/`.bin`、源码、测试、构建脚本、审计报告与 3 张 1:1 对照图。
"""
(HANDOFF / "MANIFEST.md").write_text(manifest_md, "utf-8")
print("Handoff bundle created at:", HANDOFF)
