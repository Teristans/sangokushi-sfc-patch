# 横山光辉三国志（SFC）个人修改补丁

> **这是个人自用的存档级修改记录，不是汉化作品，也不包含游戏本体。**
> 仓库里只有 IPS 补丁、分析脚本和技术笔记。ROM 请自备——版权归原作者与发行方所有。

仓库地址：<https://github.com/Teristans/sangokushi-sfc-patch>

## 这是什么

针对 SFC《横山光辉三国志》（Yokoyama Mitsuteru Sangokushi，1MB LoROM）的两项修改：

| 补丁 | 效果 | 影响范围 |
|---|---|---|
| **无病死** | 年度结算时取消「病死」判定，武将只会战死 | 全局，所有武将 |
| **武将数值调整 v7.2**（当前版本） | 无病死 + 分档校准 + 成长 bank 修复 + 太史慈任意势力可发现 | 见下方明细 |
| 历史版本 v3 ~ v7.1 | 逐步迭代的中间版本，IPS 保留供比对 | 见「补丁清单」 |

两个补丁可以叠加，也各自独立。仓库提供的 IPS 都是叠加好的成品。

支持两种 ROM 基线：

- `jp_*` —— 日文原版 `Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc`
- `cht_*` —— 混沌星辰汉化版 `横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc`

## 不含 ROM

ROM 是受版权保护的作品，不在本仓库中分发。补丁是纯差分数据，不含任何原始素材。

使用时需要你自己持有对应的 ROM。

## 补丁清单

### 只去病死

| 文件 | 基线 | 校验和 |
|---|---|---|
| `patches/no-illness/jp_no-illness_v12.ips` | 日文原版 | 0xCE4E |
| `patches/no-illness/cht_no-illness_v1.ips` | 繁中版 | 0x889D |

### 去病死 + 武将数值调整（v7.2，当前版本）

| 文件 | 基线 | 校验和 |
|---|---|---|
| `patches/balance/jp_balance_v7.2.ips` | 日文原版 | 0x12F8 |
| `patches/balance/cht_balance_v7.2.ips` | 繁中版 | 0xCD47 |

v7.2 在 v7.1 基础上把太史慈的在野状态从「孙坚军专属」改为「任意势力 50% 随机发现」（1 字节）。
v7.1 修复了 v5~v7 成长查表的 bank 错误（`$00:B3A0` → `$18:B3A0`）——此前所有成长条目从未生效。
v7 按《三国演义》定位对 13 名错档武将做了分档校准，档内不动。

改表 59 项、成长条目 24 条，总差分 317 字节。完整数值见下方数据表。

<details>
<summary>历史版本（v7.1 / v7 / v6 / v5 / v4 / v3，可逐字节复现）</summary>

| 版本 | 日文 IPS | 繁中 IPS | 成长条目 |
|---|---|---|---|
| v7.1 | `jp_balance_v7.1.ips` | `cht_balance_v7.1.ips` | 生效 |
| v7 | `jp_balance_v7.ips` | `cht_balance_v7.ips` | 未生效（bank bug） |
| v6 | `jp_balance_v6.ips` | `cht_balance_v6.ips` | 未生效（bank bug） |
| v5 | `jp_balance_v5.ips` | `cht_balance_v5.ips` | 未生效（bank bug） |
| v4 | `jp_balance_v4.ips` | `cht_balance_v4.ips` | 生效 |
| v3 | `jp_balance_v3.ips` | `cht_balance_v3.ips` | 生效 |

`python balance.py --variant v3`（或 v4~v7.1）可逐字节复现。v4 与 v3 的差别仅是取消吕蒙政治成长。
</details>

## 平衡调整明细

调整分两类：**改表**（属性表 `0x21800` 的静态初值）与**改代码**（`$18:B316` 的成长查表，只影响升级增量）。
武将 ID 对照见 [`docs/04-roster.md`](docs/04-roster.md)；完整数值（出场值、十级值、每级增量、改了什么）见：

- [`data/roster-189-v7.2.csv`](data/roster-189-v7.2.csv) —— 189 年剧本，224 行
- [`data/roster-219-v7.2.csv`](data/roster-219-v7.2.csv) —— 219 年剧本，148 行

两表按武将 ID 升序，首列 `ID` 可直接对照 ROM 偏移（`0x21800 + ID×14`），由 `tools/gen_roster_table.py` 生成。
未改动的武将备注列是 `—`；历史版本表保留供比对。

**改表**：早期批次把周泰、孟獲、張任、嚴顏、于禁的体力/攻击对标張郃、徐晃档位，
上调劉封、劉備、郝昭、凌統等人初值；v5~v6 按指定十级值微调関平、曹休、袁氏三兄弟、
王双、法正、徐榮、馬岱、張任等；v7 按演义定位修正顔良、文醜、紀靈、黄忠、曹操、荀彧、
賈詡、关羽、丁奉、周泰、姜維、吕布、凌統共 13 人的错档。机动调整 8 人（張飛、典韋、許褚、
黄忠、魏延、廖化、趙雲、夏侯淵）。华雄维持现状，廖化机动 7 按个人偏好保留。

**改代码**：`$01:C957` 是单项成长子程序。v5 起在 `$18:B316` 放 104 字节查表代码，
`$18:B3A0` 放 24 条 `[id 2B][字段 2B][倍率 1B][加数 1B]` 条目；命中则
`成长量 = ⌊初值÷20⌋ × 倍率 + 加数`，未命中走原路径。
典型条目：曹休攻击 ×1+2、法正兵法 ×2+1 / 政治 ×2、顔良攻击 ×1+1、黄忠攻击 ×1+3、徐榮攻击 ×1+1。

> 本作**没有体力成长**：升级例程不写体力字段，体力提升一律用初值上调实现。
> 成长起涨等级由初始经验决定（k₀ = ⌊(经验+100)÷100⌋），早期等级不涨属原版规则。

## 怎么用

### 第一步：确认手上是哪个 ROM

补丁是**针对特定原版 ROM 的差分数据**，基线不对会直接打坏。先对一下：

| 基线 | 文件大小 | MD5 | CRC32 |
|---|---|---|---|
| 日文原版 `Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1)` | 1,048,576 | `8da79ef764d4d21c2c79a4b308c45678` | `D7105424` |
| 繁中版 `横山光辉三国志 (繁) (v1.2)(混沌星辰)` | 1,048,576 | `9dab5112e2884bf340d06114cababd18` | `D5D776D5` |

Windows 上算 MD5 不用装软件：

```powershell
certutil -hashfile "你的ROM.sfc" MD5
```

文件大小是 **1,049,088** 字节的，说明带了 512 字节的 copier header，得先去掉（`Floating IPS` 会自己识别并处理，命令行工具多数也能；手动处理就是删掉最前面 512 字节）。带 header 也能打，但打出来可能校验不过。

### 第二步：打补丁

补丁和基线必须对应——**`jp_*` 只能打日文原版，`cht_*` 只能打繁中版**，交叉使用必坏。

#### 方式 A：图形界面（省事）

| 工具 | 平台 | 用法 |
|---|---|---|
| [Floating IPS (flips)](https://github.com/Alcaro/Flips) | Win / macOS / Linux | 打开后选 `Apply Patch`，先选 `.ips`，再选你的 ROM，自动生成 `ROM (patched).sfc`。**它内置的 ROM 校验能直接告诉你基线对不对**，最推荐 |
| Lunar IPS | Windows | 点 `Apply IPS Patch`，先选 `.ips` 再选 ROM，就地改写原文件 |
| MultiPatch | macOS | 拖拽两者到窗口即可 |

#### 方式 B：命令行 / 无界面

```bash
# 打补丁（flips 需单独下载，github.com/Alcaro/Flips/releases）
flips --apply patches/balance/jp_balance_v7.2.ips "原版.sfc" "输出.sfc"
```

#### 方式 C：在线、纯本地

[Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/) 是浏览器里跑的，文件不上传服务器，本地处理，支持 IPS/BPS 等格式。打开网页 → 选 `.ips` → 选 ROM → 点 `Apply patch` → 下载结果。

### 第三步：确认打对了

打完的结果应该是：**大小不变（仍为 1,048,576），校验和变成下表的值**。

| 补丁 | 结果 MD5 | 结果 CRC32 |
|---|---|---|
| `jp_balance_v7.2.ips` | `9b8eab2cce51b1ea32f4bbae4dea90bc` | `C19F3F9D` |
| `cht_balance_v7.2.ips` | `944f10ce90d52cc1ecd096e66e0e89f3` | `59089D09` |
| `jp_balance_v7.ips`（历史，成长未生效） | `18dd988f9c418f1149e75658eb8c166e` | `22028A1D` |
| `cht_balance_v7.ips`（历史，成长未生效） | `a43b84cce55594e100ded7a931bf9b2c` | `F97C8776` |
| `jp_balance_v6.ips`（历史，成长未生效） | `c421152e8dfe1c97e2428b70950d2a6c` | `8637B76B` |
| `cht_balance_v6.ips`（历史） | `7c34570e0ceff161a7f2bc95284947d7` | `181BE862` |
| `jp_balance_v5.ips`（历史） | `60fe518b4d936e4404ec5d5e8044cf7c` | `AA98084D` |
| `cht_balance_v5.ips`（历史） | `7ce599e1e3e77d2ea90c565fc75bf450` | `B50F8256` |
| `jp_balance_v4.ips`（历史） | `49fd2e898b66c1f7146eea9c0d111fa7` | `4C4BE93D` |
| `cht_balance_v4.ips`（历史） | `7853b234fde2a660ac310fc1fa60218e` | `482C81EF` |
| `jp_balance_v3.ips`（历史） | `7a78063694dc4c9c43340e57dd44f811` | `3B795B68` |
| `cht_balance_v3.ips`（历史） | `99da4ab370e5ae8e653b5e46ae06c3dd` | `402C219B` |

MD5 完全一致 → 打得完全正确，可以进游戏了。

v7.2 共改 317 个字节，分布如下（其余字节必须与原版完全相同）：

```
0x007FDC-0x007FDF    4 字节   SNES 校验和（自动重算）
0x00C977-0x00C979    3 字节   成长跳转（JSL $18:B316）
0x0C09BF / 0x0C09C8  2 字节   无病死（BCS -> BRA）
0x0C3316-0x0C337D  104 字节   成长查表代码
0x0C33A0-0x0C342F  144 字节   24 条成长条目
0x021800 起 59 个零散字节    武将属性表改动（见上方明细表）
0x024300（繁中 0x0242FC）  1 字节   太史慈在野状态 +0: 3→1
```

也可以用仓库里的脚本自动核验，它会逐项比对位置、校验和、属性表是否被误改：

```bash
cd tools
python verify_patch.py --rom "原版.sfc" --sfc "输出.sfc" --ips ../patches/balance/jp_balance_v7.2.ips
```

### 常见问题

| 现象 | 原因 |
|---|---|
| 工具提示 `wrong ROM` / 拒绝打补丁 | 基线不对：`jp_*` 只能打日文版，`cht_*` 只能打繁中版 |
| 打完黑屏或没效果 | 版本打错，或重复打了一次 —— IPS 只能打一次 |
| 升级后数值没按表变化 | 需用游戏自带存档功能存一次盘触发重算；模拟器即时存档不触发 |

### 自己重新生成

补丁不是黑盒，脚本可以完整复现：

```bash
cd tools
python balance.py --rom "Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc" --out jp_balance_v7.2
python balance.py --rom "横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc" --out cht_balance_v7.2
```

脚本会自动识别日文 / 繁中版（靠 `0xC976` 处的除法 JSL 目标区分），重算 SNES 校验和，并生成 `.sfc` 与 `.ips`。

参数说明：

```
--rom      原始 ROM
--out      输出前缀
--variant  v7.2（默认）| v7.1 | v7 | v6 | v5 | v4 | v3   # v7.2 当前；v7~v5 历史（成长未生效）；v4/v3 更早
--no-noillness   不打无病死
```

每个版本的全部改动都写死在 `balance.py` 里：`EDITS` / `EDITS_V5` / `EDITS_V6` / `EDITS_V7` 是改表清单，
`GROWTH_V3` ~ `GROWTH_V7` 是成长条目，由 `CFG` 组合成变体。
`CFG` 的第四项是条目表 bank：v5~v7 固定 `0x00` 以复现旧成品，v7.1 / v7.2 为 `SHIM_SEG=$18`。
v7.2 的太史慈改动由 `TAISHICI_ENTRY`（按版本定位条目）单独处理。
改值只需编辑对应列表；`--variant v7`/`v6`/`v5`/`v4`/`v3` 可逐字节复现历史成品（已核对 MD5 一致）。

其他工具：

```bash
# 按游戏内数值反查武将编号（升过级也能反推）
python lookup_general.py --rom ROM --sta 90 --atk 85 --tac 79 --pol 68

# 不启动游戏，预览成长曲线
python sim_growth.py --rom ROM --id 221 --levels 2-14

# 生成 data/roster-*-v7.2.csv（默认 v7.2；--sfc 会跟成品 ROM 逐字节对初值）
python gen_roster_table.py --variant v7.2 --sfc ../Sangokushi1_Balance_v7.2.sfc
python gen_roster_table.py --variant v6 --sfc ../Sangokushi1_Balance_v6.sfc   # 复现 v6 的表

# 校验成品
python verify_patch.py --rom ROM --sfc 成品.sfc --ips 成品.ips

# 反汇编任意区域（自带 65816 反汇编器，跟踪 M/X 位宽与分支落点）
python dis65816.py ROM 0x0C0986 0x80
```

模拟器脚本（Mesen 2，放在 `tools/` 下）：

| 脚本 | 用途 |
|---|---|
| `probe_lord.lua` | 打印各势力 → 君主 ID 对照与对应记录的字段 |
| `watch_capture2.lua` | 监视武将记录 `+0/+1/+2` 与在野表的写入，按 PC/武将汇总（**不写文件**，只用 `emu.log`，见 [`docs/06`](docs/06-lord-capture.md)） |
| `watch_capture.lua` | 第一版，用 `io.open` 写文件；Mesen 2 沙箱无 `io`，**已作废** |

## 技术要点

游戏**没有独立成长率字段**，成长由初值和等级派生：

```
成长后数值 = 初值 + ⌊初值 ÷ 20⌋ × k
k = 当前等级 − ⌊(初始经验 + 100) ÷ 100⌋
```

「不动初值、只提高成长」需要改代码：在 `$01:C957` 插查表 shim，按「武将 ID + 字段偏移」命中后重算增量。
补丁的改表/改代码分工、bank 修复与版本演进见下方资料索引。

资料索引：
[`docs/01` 属性表](docs/01-attribute-table.md) ·
[`docs/02` 成长公式](docs/02-growth-formula.md) ·
[`docs/03` 地址速查](docs/03-address-map.md) ·
[`docs/04` 武将 ID 对照](docs/04-roster.md) ·
[`docs/05` 来源数据表](docs/05-source-table.md) ·
[`docs/06` 君主收服侦察](docs/06-lord-capture.md) ·
[`docs/07` 太史慈发现条件](docs/07-taishici-discovery.md) ·
[`data/` 名册 CSV](data/)

## 计策判定机制：离间计吃政治＋仁德，不吃兵法

实机受控实验（同一目标伊籍，先后由呂蒙与魯粛施放离间）确认了 `$01:B579` 的判定公式。
这段例程全程**不读取兵法字段**，所以把呂蒙兵法堆到 183 对离间没有任何帮助。

```
抗性  = 目标政治 × (随机数 0~3 + 18) ÷ 10
判定  = 施法方(政治 + 仁德) − 抗性        ← 借位则失败
扣忠诚 = 差值 × (55 − |50 − 目标忠诚|) ÷ 250
```

施法方 ID 取自 `$75`、目标方 ID 取自 `$87`，最终写 `$0808,X` 降的是**目标**忠诚。
政治读取点在 `$B5A1` / `$B5C0`，仁德在 `$B5C8`，忠诚写入在 `$B5F9`，均属同一段；
全 ROM 9 处忠诚写入例程的邻域内没有一条兵法读取。

代入验证（伊籍政治 94、忠诚 72 → 抗性 169~197，系数 33）：

| 施法方 | 政治＋仁德 | 结果 |
|---|---:|---|
| 呂蒙（出场 68＋79＝147） | 147 | 必失败 |
| 呂蒙（十级 92＋79＝171） | 171 | 仅随机数 0 成功且扣 0 点 |
| 魯粛（出场 132＋88＝220） | 220 | 必成功，扣 3~6 点 |

呂蒙政治未随成长提升（按用户要求取消政治成长），是他离间效果差的直接原因。
本仓库的数值补丁不含对此判定的改动；若要让兵法参与离间，需要另行插桩改写 `$B579`。

## 状态与已知限制

- 无病死已实测通过；成长补丁 v7.2 修正了 v5~v7 的 bank bug，按公式吕蒙 3 级 92、4 级 105，**待实机复核**。
- 静态验证覆盖：指令编码、分支落点、堆栈配平、bank 正确性、属性表越界、IPS 回打一致、太史慈条目 1 字节差分。
- 只支持日文 Rev 1 与混沌星辰 v1.2 繁中版；别的版本 `balance.py` 会直接拒绝。
- 属性表有同名武将的异剧本副本（伊籍 ID 0/224，ID 106/158），属原版数据。
- 汉化改文风已搁置：文本经变长位编码，需自写编解码器。

## 待实测清单

用 v7.2 重开一局（或用游戏自带存档触发重算）后核对：

| 项 | 要点 |
|---|---|
| 成长生效 | 吕蒙兵法 3 级 92、4 级 105、十级 183；顔良/黄忠/凌統 十级 155/172/172 |
| 关键顺序 | 吕布 234 > 張飛 231；顔良 155 > 文醜 149；凌統 172 > 甘寧 167 |
| v6/v7 改表 | 張任兵法 90（十级 118）；徐榮 体 101/攻 110/法 90（十级攻 140）；曹操政治 130 |
| 太史慈 | 194 年后用非孙坚势力在青州反复搜索可发现（50% 随机） |
| 无回归 | 未列出的武将数值与升级收益与原来一致 |

逐条数值对照用 `data/roster-189-v7.2.csv`。

## 声明

个人自用，仅供学习 SFC 逆向与存档修改。不分发 ROM，不用于任何商业用途。

游戏版权归横山光辉、以及原发行方所有。
