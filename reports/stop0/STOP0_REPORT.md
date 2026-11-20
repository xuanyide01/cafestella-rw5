# CafeStella RW5 · Stop 0 保护方案与交付报告

## 1. 保护方案判定

《星光咖啡馆与死神之蝶》（Steam 版，`G:\SteamLibrary\steamapps\common\CafeStella`）全部 **14 个 `.xp3` 归档**采用 **KiriKiri Z `CxdecV2` + `Hxv4`** 加密与文件名哈希混淆，与《GINKA》同源但**关键参数与块位置不同**：

1. **`Hxv4` 索引块位置**：不在文件尾部，而是直接作为顶级 `Hxv4` chunk（14 字节：`<QIH` = `offset:u64, size:u32, flags:u16`）内嵌于标准 XP3 索引流中；因此文件末尾无 `Hxv4` 标记。
2. **条目构成**：
   - `data.xp3` 索引 `1` 为明文诱饵 `startup.tjs`（316 B `TJS2100` 字节码，仅弹窗 `"startup failed: corrupted execution file"`），不进入 `Hxv4` 表。
   - 全部 14 个归档各含 1 条 `Hxv4` 垃圾诱饵条目（`is_garbage=true`，如 `倀` `U+5000`）。
   - 其余所有真实条目在明文 XP3 索引中使用 `U+5000+id`（`倀/倁/倂…`）占位，并通过 `Hxv4` 索引表映射 `(path_hash, file_hash, id, key)`。
3. **CafeStella Steam 实测验证通过的 `Hxv4` 参数**：
   - `bootStrap`: `"Cafe Stella and the Reapers Butterflies (C)YUZUSOFT/JUNOS INC. All Rights Reserved."`
   - `warning`: `"Warning! Extracting this game data may infringe on author's rights."`
   - `paramsHex`: `060301020500070405020400010301020001e6016500`
     - `mask = 486` (`0x01e6`), `offset = 101` (`0x0065`), `flags = 1`, `randomType = 0` (`Xoroshiro128PlusPlus`)
   - `archiveUniqueKey`: `"{Kanna+Natsume+Nozomi+Mei+Suzune}"`
   - `upperKeyHex`: `79d53d8b5f13ab6d`
   - `filterKey`: `0x82a46a061bde696e`
   - `hxv4_flags = 0`（`data/main/evimage/bgimage/fgimage/scn/uipsd/bgm/video/voice`）使用 `index_key2`；`hxv4_flags = 1`（`patch/adult/patch_adult/video2`）使用 `index_key1`。
4. **二次封装格式**：解开 `Hxv4` 流过滤后，内部资源还包含 `SimpleCrypt`（`\xfe\xfe\x00/\x01/\x02`）、`TJS2100\0` 字节码、`TJS/4s0\0`（ChaCha8 + LZ4 立绘 `.pbd`）、`PSB\0`（剧本 `.ks.scn` 与 `.pimg`）、`TLG5.0`、`OGG_OPUS`、`TFT\0`、`AJPM`。

---

## 2. 可复现工具链（DeepSeek 侧可直接拿去解 `adult.xp3` / `patch_adult.xp3`）

所有工具均位于 `E:\Antigravity\cafestella-rw5\tools\`：

| 脚本 / 工具 | 用途 | 复现命令 |
| :--- | :--- | :--- |
| `probe_xp3_headers.py` | 只读扫描 14 个 XP3 头部与原始索引，导出 `*.raw_entries.json` | `python E:\Antigravity\cafestella-rw5\tools\probe_xp3_headers.py` |
| `fetch_hxv4_chunks.py` | 提取全部 14 个 `Hxv4` 控制块到 `probe\hxv4_chunks\` | `python E:\Antigravity\cafestella-rw5\tools\fetch_hxv4_chunks.py` |
| `hxv4_crypto.py` | 纯 Python 密钥派生（Argon2i v1.3 + HChaCha20 + SHAKE-256 + SipHash-2-4 + BLAKE2s-256），生成 `cafestella_hxv4_scheme.json` | `python E:\Antigravity\cafestella-rw5\tools\hxv4_crypto.py` |
| `decrypt_all_hxv4_indices.py` | 离线解密 14 个 `Hxv4` 索引并输出 `hxv4_decrypted_tables.json`，校验 `main.xp3`（55/55 Adler-32 通过） | `python E:\Antigravity\cafestella-rw5\tools\decrypt_all_hxv4_indices.py` |
| `CafeStellaHxv4Tool.cs` / `.exe` | 原生 C# 探测与全量解密解包工具（支持任意归档，含 `adult.xp3` 与 `patch_adult.xp3`） | `E:\Antigravity\cafestella-rw5\tools\CafeStellaHxv4Tool.exe extract G:\SteamLibrary\steamapps\common\CafeStella E:\Antigravity\cafestella-rw5\reports\stop0 adult.xp3 <outDir> ALL` |
| `decode_all_extracted.py` | 二次解码 `SimpleCrypt` / `TJS/4s0` / `TJS2100` / `PSB`（调用 FreeMote `PsbDecompile.exe`） | `python E:\Antigravity\cafestella-rw5\tools\decode_all_extracted.py` |
| `resolve_hxv4_names.py` | 哈希碰撞还原目录/文件名，输出 `name-map.json` | `python E:\Antigravity\cafestella-rw5\tools\resolve_hxv4_names.py` |
| `verify_stop0.py` | 校验 `startup.tjs` + 随机 20 个跨归档条目（`Adler-32` + 格式可读性） | `python E:\Antigravity\cafestella-rw5\tools\verify_stop0.py` |

> **DeepSeek 解成人包快速命令**：
> ```powershell
> E:\Antigravity\cafestella-rw5\tools\CafeStellaHxv4Tool.exe extract G:\SteamLibrary\steamapps\common\CafeStella E:\Antigravity\cafestella-rw5\reports\stop0 adult.xp3 <你的输出目录> ALL
> E:\Antigravity\cafestella-rw5\tools\CafeStellaHxv4Tool.exe extract G:\SteamLibrary\steamapps\common\CafeStella E:\Antigravity\cafestella-rw5\reports\stop0 patch_adult.xp3 <你的输出目录> ALL
> ```
> 若按名字定位特定文件，可先用 `hxv4_crypto.calculate_file_hash(filename)` 查 `hxv4_decrypted_tables.json` 对应条目，再用 `extract ... <indices>` 按序号精确抽取。

---

## 3. 校验结果（`startup.tjs` + 随机 20 条目）

详见 [`verification_20_entries.json`](file:///E:/Antigravity/cafestella-rw5/reports/stop0/verification_20_entries.json)：

- **`data.xp3` `startup.tjs`（index 1）**：`316 B`，`TJS2100\0` 字节码，Adler-32 `0xa39a360d` **通过**，字符串池含 `"startup failed: corrupted execution file"`。
- **随机 20 个跨归档真实条目**（10 个归属归档各随机抽取 2 条，涵盖 `TJS2100`、`SimpleCrypt`、`PSB`、`PNG`、`TLG5.0`、`OGG_OPUS`、`TEXT(.opus.sli)`、`JPEG`、`MP4`、`WMV_ASF`）：**`20 / 20` Adler-32 校验全部通过（0 误差）**，全部文件头与二次解码均可读。
- **全量探针期 Adler-32 统计**：10 个归属归档探针期内抽检共计 **`989 / 989` 条目 Adler-32 100% 通过**。

---

## 4. `name-map.json` 还原度与寻址方案

产物路径：[`name-map.json`](file:///E:/Antigravity/cafestella-rw5/reports/stop0/name-map.json)（26.3 MB，覆盖全部 14 个归档）：

- **目录哈希（`path_hash`）**：**`45 / 46`（97.83%）已还原**（唯一未还原目录 `ae39b1cf9ae0a751` 为 `data.xp3` 中 23 个含 `trans_crossfade.tjs` 的转场脚本目录）。
- **核心归档文件名还原率**：
  - `main.xp3`：**`55 / 55`（100.00%）**
  - `evimage.xp3`：**`528 / 528`（100.00%）**
  - `fgimage.xp3`：**`2,165 / 2,165`（100.00%）**
  - `bgm.xp3`：**`100 / 100`（100.00%）**（已确认标题曲为 `BGM91.opus`）
  - `scn.xp3`：**`68 / 69`（98.55%）**（余 1 条 `#35` 已从反编译 PSB `name` 字段确认为 `208.ナツメ08（初Ｈ）ver1.01.ks`）
  - `bgimage.xp3`：**`92 / 118`（77.97%）**
  - `uipsd.xp3`：**`119 / 155`（76.77%）**
  - `data.xp3`：**`887 / 1,238`（71.65%）**（含 `OTF` 15/15、`TTF` 2/2、`TFT_FONT` 20/20、`AJPM` 6/6、`PSB` 107/108）
  - `patch.xp3`：**`30 / 46`（65.22%）**
  - `video.xp3`：`0 / 12`（静态词表未命中；已探明 `#1`、`#7` 为唯二 `MP4` 即 OP 影片，其余 10 条为 `WMV_ASF`）
- **未命中条目的可用寻址方案**：
  1. **主回退寻址（序号寻址）**：`name-map.json` 对每条记录固定给出 `fallbackId = "<archive>#<index>"`（例如 `video.xp3#7`、`uipsd.xp3#47`），`CafeStellaHxv4Tool.exe extract ... <index>` 可直接按序号无损抽出并自动按魔数加扩展名。
  2. **运行期 O(1) 哈希精确寻址**：剧本/配置引用任意明文文件名 `fn` 时，直接计算 `calculate_file_hash(fn)`（BLAKE2s-256 over UTF-16LE `fn.lower() + "xp3hnp"`），即可在 `name-map.json` / `hxv4_decrypted_tables.json` 中以 `O(1)` 定位精确的 `(archive, index)`，无需静态穷举全部未引用资源。
