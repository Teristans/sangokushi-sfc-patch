# 横山光辉三国志（SFC）个人修改补丁

个人自用记录，不含游戏本体。仓库里只有 IPS 补丁、分析脚本和笔记，ROM 请自备。

<https://github.com/Teristans/sangokushi-sfc-patch>

## 内容

两项修改，可各自单独使用；仓库里的 IPS 都是叠加好的成品。

| 补丁 | 效果 |
|---|---|
| 无病死 | 年度结算取消「病死」，武将只会战死 |
| 武将数值调整 v9.6 | 分档校准 + 成长修正 + 信息框显示修正，外加「孤独君主可被单挑降服」 |

v9.6 的君主部分一句话：**势力只剩君主一人时，单挑打倒他走游戏原生降服归顺（进名册、显示忠誠），还有部将时按原版战死、忠誠显示 `---`**。

## 补丁清单

| 文件 | 基线 | 校验和 |
|---|---|---|
| `patches/no-illness/jp_no-illness_v12.ips` | 日文原版 | 0xCE4E |
| `patches/no-illness/cht_no-illness_v1.ips` | 繁中版 | 0x889D |
| `patches/balance/jp_balance_v9.6.ips` | 日文原版 | 0x48F2 |
| `patches/balance/cht_balance_v9.6.ips` | 繁中版 | 0x02E1 |

v3 ~ v9.5 是过程版，IPS 都留在 `patches/` 里供比对，功能已被 v9.6 取代；每一版改了什么见 git 历史，
原理见 [`docs/06-lord-capture.md`](docs/06-lord-capture.md)。

## 怎么用

### 1. 确认基线

| 基线 | MD5 | CRC32 |
|---|---|---|
| 日文原版 `Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1)` | `8da79ef764d4d21c2c79a4b308c45678` | `D7105424` |
| 繁中版 `横山光辉三国志 (繁) (v1.2)(混沌星辰)` | `9dab5112e2884bf340d06114cababd18` | `D5D776D5` |

`jp_*` 只能打日文原版，`cht_*` 只能打繁中版，交叉使用必坏。
文件大小若是 1,049,088 字节，说明带了 512 字节 copier header，先删掉再打。

### 2. 打补丁

图形界面推荐 [Floating IPS](https://github.com/Alcaro/Flips)，它自带的基线校验能直接告诉你 ROM 对不对；
Lunar IPS / MultiPatch 同理。不想装软件可以用 [Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/)（纯本地）。
命令行：

```bash
flips --apply patches/balance/jp_balance_v9.6.ips "原版.sfc" "输出.sfc"
```

### 3. 校验结果

| 补丁 | 结果 MD5 | 结果 CRC32 |
|---|---|---|
| `jp_balance_v9.6.ips` | `957F87968253FD5F4863DC739766B105` | `65181524` |
| `cht_balance_v9.6.ips` | `04BFFE40882EBE917992C8AFE38635CD` | `F1438737` |

Windows 上算校验：`certutil -hashfile "输出.sfc" MD5`。

## v9.6 做了什么

- **降服**：孤独君主（该势力在世人数 = 1、非玩家势力）被打倒时，在降服判定前把忠诚写 20
  （90% 档），走游戏原生归顺：弹降参台词、进我方名册、归顺后忠诚 33~50。
- **有部将不归顺**：君主还有部将时强行按原版战死，不会被收走。
- **忠誠显示**：孤独君主显示 99（真实数值，可被离间计降低）；还有部将时显示 `---`，一眼看出能不能降服。
- **归顺后清场**：把原势力标为灭亡，不留「君主已归我、势力还活着」的僵尸势力。
- 其余为 v8.9 及更早的数值/成长/信息框修正，见 [`docs/`](docs/)。

## 已知限制

- 只支持日文 Rev 1 与混沌星辰繁中 v1.2；繁中版与日文版同构但未单独实机测试。
- 忠誠值写在「打开情报页 / 信息条」那一刻：添了部将却从不看情报页，记录里可能还是旧值，
  打开一次即刷新。
- 数值补丁不改战斗与离间公式（离间吃政治＋仁德，不吃兵法）。
- 汉化改文风搁置：文本是变长位编码，需要自写编解码器。

## 文档与数据

| 路径 | 内容 |
|---|---|
| [`docs/01`](docs/01-attribute-table.md) · [`02`](docs/02-growth-formula.md) | 属性表结构、成长公式与补丁原理 |
| [`docs/03`](docs/03-address-map.md) · [`04`](docs/04-roster.md) | 地址速查（日/繁对照）、武将 ID 对照 |
| [`docs/05`](docs/05-source-table.md) · [`07`](docs/07-taishici-discovery.md) | 来源数据表、太史慈发现条件 |
| [`docs/06`](docs/06-lord-capture.md) | 君主收服：机制、六个钩子、降服概率表 |
| [`docs/08`](docs/08-tactics-ui.md) · [`09`](docs/09-localization-analysis.md) | 计策界面修正与离间公式、汉化分析 |
| **名册 CSV** | [**群雄割拠 189**](data/roster-189-v9.6.csv)（224 人） · [**三国鼎立 219**](data/roster-219-v9.6.csv)（148 人） |
| [`data/`](data/) | 全部版本的名册表；`v9.6` 是当前快照，数值与 `v7.2` 相同（v8/v9 只改机制、不动属性表） |
| [`tools/`](tools/) | 生成、反汇编、校验脚本（`build_v96.py` / `verify_v96.py` 等） |

> 名册列：`攻击 / 政治 / 兵法` 是该武将**出场等级时的实际值**，`十级攻击 / 十级政治 / 十级兵法` 是**练到 10 级时的值**，
> 右列「本项目调整」写明这个武将改过什么。两份 CSV 的初值已与 v9.6 成品 ROM 的属性表逐项比对，0 项不一致。

## 声明

个人自用，仅供学习 SFC 逆向与存档修改。不分发 ROM，不用于任何商业用途。
游戏版权归横山光辉与原发行方所有。
