# 横山光辉三国志（SFC）个人修改补丁

> **这是个人自用的存档级修改记录，不是汉化作品，也不包含游戏本体。**
> 仓库里只有 IPS 补丁、分析脚本和技术笔记。ROM 请自备——版权归原作者与发行方所有。

## 这是什么

针对 SFC《横山光辉三国志》（Yokoyama Mitsuteru Sangokushi，1MB LoROM）的两项修改：

| 补丁 | 效果 | 影响范围 |
|---|---|---|
| **无病死** | 年度结算时取消「病死」判定，武将只会战死 | 全局，所有武将 |
| **吕蒙成长强化** | 不动初始属性，只放大升级时的成长量 | 仅吕蒙（ID 221） |

两个补丁可以叠加，也各自独立。仓库提供的 IPS 都是叠加好的成品。

支持两种 ROM 基线：

- `jp_*` —— 日文原版 `Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc`
- `cht_*` —— 混沌星辰汉化版 `横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc`

## 不含 ROM

ROM 是受版权保护的作品，不在本仓库中分发。补丁是纯差分数据（最大 81 字节），不含任何原始素材。

使用时需要你自己持有对应的 ROM。

## 补丁清单

### 只去病死

| 文件 | 基线 | 校验和 |
|---|---|---|
| `patches/no-illness/jp_no-illness_v12.ips` | 日文原版 | 0xCE4E |
| `patches/no-illness/cht_no-illness_v1.ips` | 繁中版 | 0x889D |

### 去病死 + 吕蒙成长强化

| 文件 | 基线 | 版本 | 校验和 |
|---|---|---|---|
| `patches/lvmeng-growth/jp_no-illness_lvmeng-x3_v1.ips` | 日文原版 | v1：攻击/兵法/政治统一 ×3 | 0xBEDC |
| `patches/lvmeng-growth/cht_no-illness_lvmeng-x3_v1.ips` | 繁中版 | v1 | 0x792B |
| `patches/lvmeng-growth/jp_no-illness_lvmeng-v2.ips` | 日文原版 | v2：兵法单独 ×4+1，其余 ×3 | 0xB525 |
| `patches/lvmeng-growth/cht_no-illness_lvmeng-v2.ips` | 繁中版 | v2 | 0x6F74 |

**推荐用 v2。** v1 保留只为版本可追溯。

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
flips --apply patches/lvmeng-growth/jp_no-illness_lvmeng-v2.ips "原版.sfc" "输出.sfc"
```

#### 方式 C：在线、纯本地

[Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/) 是浏览器里跑的，文件不上传服务器，本地处理，支持 IPS/BPS 等格式。打开网页 → 选 `.ips` → 选 ROM → 点 `Apply patch` → 下载结果。

### 第三步：确认打对了

打完的结果应该是：**大小不变（仍为 1,048,576），校验和变成下表的值**。

| 补丁 | 结果 MD5 | 结果 CRC32 |
|---|---|---|
| `jp_no-illness_lvmeng-v2.ips` | `c9a7a073cf4bb00d1364db6d52fb2bb1` | `BA1083F2` |
| `cht_no-illness_lvmeng-v2.ips` | `ae972facf5fb31cd2b67d22ffa46a1cc` | `77978B51` |

MD5 完全一致 → 打得完全正确，可以进游戏了。

只改了 48 个字节，位置如下（其余字节必须与原版完全相同）：

```
0x007FDC-0x007FDF   4 字节   SNES 校验和（自动重算）
0x00C977-0x00C979   3 字节   成长补丁跳转（JSL $18:B316）
0x0C09BF            1 字节   无病死（BCS -> BRA）
0x0C09C8            1 字节   无病死（BCS -> BRA）
0x0C3316-0x0C333C  39 字节   新增的成长判定代码（bank $18 空白区）
```

也可以用仓库里的脚本自动核验，它会逐项比对位置、校验和、属性表是否被误改：

```bash
cd tools
python verify_patch.py --rom "原版.sfc" --sfc "输出.sfc" --ips ../patches/lvmeng-growth/jp_no-illness_lvmeng-v2.ips
```

### 常见问题

| 现象 | 原因 |
|---|---|
| 工具提示 `wrong ROM` / `checksum mismatch` / 拒绝打补丁 | 基线版本不对。`cht_*` 打到了日文版，或你手上是别的 Rev / 别的汉化组版本 |
| 打完游戏黑屏、花屏、文字乱掉 | 补丁位置和这个 ROM 不匹配；或者打了两次 |
| 打了没效果 | 常见于「在已经打过无病死补丁的 ROM 上再打成长补丁」——本仓库的 IPS **已经是叠加好的**，直接在原版上打一次就行 |
| 吕蒙升级没变化 | 见下文：他 1~2 级本来就不成长，要升到 3 级才能看出差别 |

**IPS 是相对原版的差分，只能打一次。** 别拿它去打已经改过的 ROM。

### 自己重新生成

补丁不是黑盒，脚本可以完整复现：

```bash
cd tools
python build_growth_patch.py \
    --rom "Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc" \
    --out jp_lvmeng_v2 --vid 221 --mode v2
```

脚本会自动识别日文 / 繁中版（靠 `0xC976` 处的除法 JSL 目标区分），重算 SNES 校验和，并生成 `.sfc` 与 `.ips`，最后用 IPS 回打自检。

参数说明：

```
--rom          原始 ROM
--out          输出前缀
--vid          武将编号（0-224），吕蒙 = 221
--mode         v1 | v2
--mult         非兵法项的倍率，默认 3
--tactic-mult  兵法倍率（2 的幂），默认 4
--tactic-add   兵法额外加常数，默认 1
--no-noillness 不打无病死
```

其他工具：

```bash
# 按游戏内数值反查武将编号（升过级也能反推）
python lookup_general.py --rom ROM --sta 90 --atk 85 --tac 79 --pol 68

# 不启动游戏，预览成长曲线
python sim_growth.py --rom ROM --id 221 --levels 2-14

# 校验成品
python verify_patch.py --rom ROM --sfc 成品.sfc --ips 成品.ips
```

## 吕蒙数值对照

初值（一个字未改）：体力 90、攻击 85、兵法 79、政治 68、统率 60、经验 170。
初始经验 170 → 成长常数 k = 2，所以 **1~2 级不会成长**，3 级起才涨。这是他前期偏弱的直接原因。

| 等级 | k | 原版 攻/法/政/统 | v1 攻/法/政/统 | v2 攻/法/政/统 |
|---|---|---|---|---|
| 2 | 0 | 85/79/68/60 | 85/79/68/60 | 85/79/68/60 |
| 3 | 1 | 89/82/71/65 | 97/88/77/65 | 97/92/77/65 |
| 4 | 2 | 93/85/74/70 | 109/97/86/70 | 109/105/86/70 |
| 5 | 3 | 97/88/77/75 | 121/106/95/75 | 121/118/95/75 |
| 6 | 4 | 101/91/80/80 | 133/115/104/80 | 133/131/104/80 |
| 7 | 5 | 105/94/83/85 | 145/124/113/85 | 145/144/113/85 |
| 8 | 6 | 109/97/86/90 | 157/133/122/90 | 157/157/122/90 |
| 9 | 7 | 113/100/89/95 | 169/142/131/95 | 169/170/131/95 |
| 10 | 8 | 117/103/92/100 | 181/151/140/100 | 181/183/140/100 |

统率走的是另一条公式（`k × 5`，上限 100），两个版本都不改它。

## 技术要点

游戏**没有独立成长率字段**。成长快慢由初值和等级派生：

```
成长后数值 = 初值 + ⌊初值 ÷ 20⌋ × k
k = 当前等级 − ⌊(初始经验 + 100) ÷ 100⌋
```

所以「不动初值、只提高成长」只能改代码，不能改表。做法是在单项成长子程序里插一段 39 字节的代码，判断武将编号与字段偏移，命中就放大计算出的成长量。

细节见 `docs/`：

- [`docs/01-attribute-table.md`](docs/01-attribute-table.md) —— 武将属性表与运行时内存结构
- [`docs/02-growth-formula.md`](docs/02-growth-formula.md) —— 升级公式、验证过程、补丁原理
- [`docs/03-address-map.md`](docs/03-address-map.md) —— 两版地址速查

## 状态与已知限制

- 无病死：**已实测通过**（207 年 1 月无病死，战死正常保留）。
- 成长补丁：**只做了静态验证**（指令编码、堆栈配平、分支偏移、DP 占用、属性表零改动、IPS 回打一致），尚未在模拟器里跑过。验证点：吕蒙 2→3 级，兵法 79→92、攻击 85→97、政治 68→77。
- 只覆盖 1MB LoROM Rev 1 与混沌星辰 v1.2 繁中版。别的版本地址会错，脚本会直接拒绝而不是乱改。
- 汉化改文风的事没做。文本经过变长位编码（`$01:DA28`），改写需要自写编解码器，已搁置。

## 声明

个人自用，仅供学习 SFC 逆向与存档修改。不分发 ROM，不用于任何商业用途。

游戏版权归横山光辉、以及原发行方所有。
