# -*- coding: utf-8 -*-
"""
数值平衡补丁（v3 / v4 / v5 / v6）—— 可复现生成脚本

用法:
    python balance.py --rom "Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc" --out jp_balance_v6
    python balance.py --rom "横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc" --out cht_balance_v6
    python balance.py --rom "..." --out jp_balance_v5 --variant v5      # 历史版本
    python balance.py --rom "..." --out jp_balance_v4 --variant v4      # 历史版本

版本关系：
    v3 = 无病死 + 24 名武将改表 + 11 条成长条目（吕蒙政治 ×3）
    v4 = v3 去掉吕蒙政治成长，其余字节完全相同
    v5 = v4 之上再做一轮局部微调（10 名武将的十级值、凌統与甘寧拉开差距），
         并把 shim 从「倍率只能是 2/3/4」扩展成「倍率 1/2/3/4 + 固定加数」，
         这样才能表达 q+2 这类中间档的成长量。
    v6 = v5 之上再调張任、徐榮两人的初值与十级值；shim 与 v5 相同。
自动识别日文版/繁中版（靠 0xC976 处的除法 JSL 目标区分），重算 SNES 校验和，输出 .sfc 与 .ips。
"""
import argparse, struct, os

BASE, STRIDE, N = 0x21800, 14, 225
NOILL     = [(0x0C09BF, 0x80), (0x0C09C8, 0x80)]
PATCH_POS = 0x00C976
SHIM_OFF  = 0x0C3316
SHIM_SEG  = 0x18
SHIM_ADDR = 0x8000 + (SHIM_OFF - (SHIM_SEG << 15))        # $B316
TBL_ADDR  = SHIM_ADDR + 0x8A                             # $B3A0（留 0x8A 给代码）
TBL_OFF   = SHIM_OFF + 0x8A

VARIANTS = {'22fcd801': 0x01D8FC, '22f7d801': 0x01D8F7}   # 日文 / 繁中

# v7.2：太史慈（ID130）在野表条目的 +0 状态字节。
# 在野表 stride 5，源在 bank $04 的 $C076，条目 = 源 + ID*5。
# +0=3 走 0x00AE43 的默认分支，把 +2(=6, 孫堅势力) 与玩家势力 $0450 比较，
# 只有孙坚军能发现（100%）。+0=1 走 0x00AE60 的 50% 随机分支，与势力无关。
# 日文条目 0x24300，繁中条目 0x242FC（整段前移 4 字节）。
TAISHICI_ENTRY = {0x01D8FC: 0x24300, 0x01D8F7: 0x242FC}

F = {'体力':0,'攻击':1,'兵法':2,'政治':3,'忠诚':4,'人德':5,'统率':8,'士气':11,'武器':12,'机动':13}

# (ID, 字段, 旧值, 新值)
EDITS = []
def E(i, f, o, n): EDITS.append((i, F[f], o, n))
for i in (145,159,53,69,49): E(i,'机动',5,6)
for i in (214,132,32):      E(i,'机动',6,7)
E(87 ,'体力',89 ,108); E(87 ,'攻击',90 ,118)
E(192,'体力',101,110); E(192,'攻击',90 ,116)
E(144,'体力',81 ,105); E(144,'攻击',84 ,119)
E(57 ,'体力',87 ,107); E(57 ,'攻击',99 ,117)
E(3  ,'体力',97 ,109); E(3  ,'攻击',104,116)
E(208,'体力',94 ,104)
E(28 ,'体力',98 ,106)
E(75 ,'体力',98 ,108)
E(84 ,'体力',96 ,106)
E(213,'体力',84 ,102); E(213,'攻击',88 ,112); E(213,'兵法',72 ,85)
E(213,'统率',55 ,60);  E(213,'机动',5  ,6)
for _i in (211, 29):
    pass
E(211,'体力',90 ,95);  E(211,'兵法',71 ,76);  E(211,'政治',82 ,87)
E(29 ,'体力',79 ,84);  E(29 ,'兵法',95 ,100); E(29 ,'政治',71 ,76)
E(216,'体力',97 ,99);  E(216,'攻击',108,125); E(216,'兵法',77 ,92)
E(216,'政治',65 ,77);  E(216,'统率',55 ,75);  E(216,'机动',5  ,6)

# 成长条目 (ID, 字段偏移, 倍率, 加数)
# 字段偏移：1=攻击  2=兵法  3=政治   （与 $01:C957 的 Y 传参一致）
_GROWTH_COMMON = [(221,1,3,0),   # 呂蒙 攻击 x3
                  (221,2,4,1),   # 呂蒙 兵法 x4+1
                  (117,1,2,0),(117,2,2,0),   # 曹真 攻击/兵法 x2
                  (112,1,2,0),(112,2,2,0),   # 曹休 攻击/兵法 x2
                  (208,1,2,0),   # 李典 攻击 x2
                  (28 ,1,2,0),   # 樂進 攻击 x2
                  (75 ,1,2,0),   # 兀突骨 攻击 x2
                  (84 ,1,2,0)]   # 沙摩柯 攻击 x2

# v3：吕蒙政治也 x3（历史版本，已被 v4 取代）。条目顺序保持与已发布 v3 一致。
GROWTH_V3 = [(221,1,3,0),(221,2,4,1),(221,3,3,0),
             (117,1,2,0),(117,2,2,0),
             (112,1,2,0),(112,2,2,0),
             (208,1,2,0),(28,1,2,0),(75,1,2,0),(84,1,2,0)]
# v4：取消吕蒙政治成长，其余与 v3 相同
GROWTH_V4 = list(_GROWTH_COMMON)

GROWTH_BY_VARIANT = {'v3': GROWTH_V3, 'v4': GROWTH_V4}
GROWTH = GROWTH_V4          # v4 及以前默认

# ---------------------------------------------------------------------------
# v5：在 v4 基础上的第二轮微调
# ---------------------------------------------------------------------------

# 凌統在 v4 被做成与甘寧逐项相同（99/125/92/77/75/6），v5 拉开差距：
# 年轻、体力略高，攻击/兵法/政治都略低于甘寧。统率与机动保持 v4。
EDITS_V5 = [e for e in EDITS if not (e[0] == 216 and e[1] in (0, 1, 2, 3))]
EDITS_V5 += [
    (216, 0,  97, 101),   # 凌統 体力  → 101（甘寧 99）
    (216, 1, 108, 123),   # 凌統 攻击  → 123（甘寧 125）
    (216, 2,  77,  90),   # 凌統 兵法  →  90（甘寧 92）
    (216, 3,  65,  73),   # 凌統 政治  →  73（甘寧 77）
    ( 46, 0,  90, 103),   # 関平 体力 90 → 103
    (173, 0,  98, 105),   # 馬岱 体力 98 → 105
    (  5, 2,  64,  60),   # 袁煕 兵法 64 → 60
    (  7, 2,  74,  60),   # 袁尚 兵法 74 → 60
    (  9, 2,  75,  60),   # 袁譚 兵法 75 → 60
]

# 成长条目：(ID, 字段偏移, 倍率, 加数)  1=攻击 2=兵法 3=政治
# 每级增量 = ⌊初值÷20⌋ × 倍率 + 加数；十级值 = 初值 + 增量 ×(10 − k₀)
# v5 相比 v4：樂進的 ×2 被取消（改走原路径 5/级）；曹休攻击从 ×2 换成 ×1+2；
#            其余为新增条目，把十级值压到目标区间。
GROWTH_V5 = [
    (221, 1, 3, 0), (221, 2, 4, 1),        # 呂蒙   攻 ×3 / 法 ×4+1   → 181 / 183
    (117, 1, 2, 0), (117, 2, 2, 0),        # 曹真   攻 / 法 ×2        → 146 / 138
    (112, 2, 2, 0),                        # 曹休   法 ×2（保留）     → 145
    (112, 1, 1, 2),                        # 曹休   攻 q+2            → 144
    ( 75, 1, 2, 0),                        # 兀突骨 攻 ×2
    ( 84, 1, 2, 0),                        # 沙摩柯 攻 ×2
    (208, 1, 1, 2),                        # 李典   攻 q+2            → 140
    ( 46, 1, 1, 2),                        # 関平   攻 q+2            → 146
    ( 14, 1, 1, 2),                        # 王双   攻 q+2            → 143
    (118, 1, 1, 2),                        # 曹仁   攻 q+2            → 137
    (114, 1, 1, 2),                        # 曹洪   攻 q+2            → 140
    (173, 1, 1, 2),                        # 馬岱   攻 q+2            → 141
    (167, 1, 2, 0),                        # 董卓   攻 ×2（只涨 3 级）→ 139
    (100, 1, 2, 2),                        # 徐榮   攻 ×2+2           → 140
    (144, 2, 2, 1),                        # 張任   法 ×2+1           → 121
    (188, 2, 2, 1), (188, 3, 2, 0),        # 法正   法 161 / 政 160
    (  5, 2, 1, 1),                        # 袁煕   法 q+1            →  96
    (  7, 2, 1, 2), (  9, 2, 1, 2),        # 袁尚 / 袁譚 法 q+2       → 105
]

# ---------------------------------------------------------------------------
# v6：第三轮微调（張任 / 徐榮 的初值与十级值对齐）
# ---------------------------------------------------------------------------

# 張任：兵法初值 72 → 90。v5 的 ×2+1 条目必须同时取消——初值变 90 后商值是 4，
#       沿用旧条目会变成每级 9（十级 153），远超前一轮的 121。走原路径得 118。
# 徐榮：体力 88 → 101，攻击 90 → 110，兵法 72 → 90。
#       攻击改 q+1（每级 6，十级 110+6×5=140）；兵法走原路径（每级 4，十级 90+4×5=110）。
EDITS_V6 = [e for e in EDITS_V5 if not (e[0] == 100 and e[1] in (0, 1, 2))]
EDITS_V6 += [
    (144, 2,  72,  90),   # 張任 兵法 72 → 90
    (100, 0,  88, 101),   # 徐榮 体力 88 → 101
    (100, 1,  90, 110),   # 徐榮 攻击 90 → 110
    (100, 2,  72,  90),   # 徐榮 兵法 72 → 90
]

GROWTH_V6 = [g for g in GROWTH_V5 if not (g[0] in (100, 144) and g[1] in (1, 2))]
GROWTH_V6 += [(100, 1, 1, 1)]          # 徐榮 攻 q+1 → 每级 6，十级 140

# ---------------------------------------------------------------------------
# v7：全武将分档校准（在 v6 之上，只动「错档」的 12 人）
# 按《三国演义》定位定档：S=200+/A=165-199/B=135-164/C=<135（十级攻），
# 兵法 S=190+/A=160-189/B=130-159/C=<130。只把落在错误档位的拉回，档内不动。
# 华雄按用户要求维持现状；廖化机动 7 按用户决定保留。
# ---------------------------------------------------------------------------
EDITS_V7 = [e for e in EDITS_V6 if not (e[0] == 216 and e[1] == 1)]
EDITS_V7 += [
    # 顔良攻击初值维持 119，只加成长条目（见 GROWTH_V7）
    (184, 1, 120, 114),   # 文醜 攻击 120→114，十级 162→149（不再反超顔良）
    ( 55, 1, 101, 115),   # 紀靈 攻击 101→115，十级 131→145（与关羽三十合不分胜负）
    (119, 3, 104, 130),   # 曹操 政治 104→130，十级 129→160
    ( 93, 2, 136, 145),   # 荀彧 兵法 136→145，十级 172→187
    ( 24, 2, 128, 140),   # 賈詡 兵法 128→140，十级 164→182
    ( 36, 2,  95, 110),   # 关羽 兵法  95→110，十级 127→150（水淹七军）
    (158, 1,  96, 100),   # 丁奉 攻击  96→100，十级 124→135
    ( 87, 8,  55, 70),    # 周泰 统率  55→70，出场期提升，十级封顶 100
    ( 52, 8,  65, 70),    # 姜維 统率  65→70，出场期提升，十级仍封顶 100
    (220, 1, 176, 180),   # 吕布 攻击 176→180，十级 224→234（反超張飛 231）
    ( 69, 0,  98, 105),   # 黄忠 体力  98→105（体力不参与成长，初值即最终）
    (216, 1, 108, 118),   # 凌統 攻击 108→118（覆盖 v6 的 108→123）；十级 177→172
]
GROWTH_V7 = GROWTH_V6 + [
    ( 48, 1, 1, 1),       # 顔良 攻 ×1+1 → 每级 6，十级 155
    ( 69, 1, 1, 3),       # 黄忠 攻 ×1+3 → 每级 9，十级 172
    (216, 1, 1, 1),       # 凌統 攻 ×1+1 → 每级 6，十级 172（略高于甘寧 167）
]

# ---------------------------------------------------------------------------
# v7.3：离间计相关界面「兵法」改用「政治」排序/资格
#
# 背景：离间计判定（$01:B579）实际吃「施法方政治 + 仁德」，完全不吃兵法；
#       但离间计选将流程有三处仍按兵法取值，造成误导：
#   1. 排序评分 $00:F145：LDA $0806,Y（兵法）参与候选武将排序
#   2. 施法资格筛选 $01:EF78：LDA $0806,Y（兵法）查阈值表 $EE66,X
#   3. 候选界面信息框 $00:70E3：LDA $0806,Y（兵法）显示在「兵法」格
# 本版把这 3 处的 +6（兵法）改为 +7（政治），与判定口径一致（仅政治，单字节替换）。
#
# 注意：属性页（武将面板）本来就同时显示「政治力」和「兵法力」两行（例程 A/B，
#       $6FE8/$78E0），不要改；之前误改属性页导致两格同值已回退。
#       候选界面信息框是例程 C（$709E），字段为 体力/攻击/兵数/人德/统率/兵法/等级/士気/机动力/骑弓步，
#       其中「兵法」格（坐标 0x54）正是用户要改成政治的显示点。
#
# 两版偏移（日文 / 繁中）：均为 B9 06 08 序列中「06」所在字节（即 +6 兵法 → +7 政治）。
#   排序评分  0xF158 / 0xF153   （$F145 内，B9 06 08 29 FF 00 18 65 5A）
#   施法资格  0xEF79 / 0xEF74   （B9 06 08 29 FF 00 AA A9 0C 00）
#   候选显示  0x70E4 / 0x70D4   （B9 06 08 A2 54 00）
UI_TACTICS_FIELD = {
    0x01D8FC: [0xF158, 0xEF79, 0x70E4],   # 日文版
    0x01D8F7: [0xF153, 0xEF74, 0x70D4],   # 繁中版
}

# 变体配置：(改表清单, 成长条目, shim 版本, 条目表 bank)
# v5~v7 的 tbl_bank=0 是历史 bug，保留以便逐字节复现旧成品；v7.1 修正为 $18。
CFG = {
    'v3'  : (EDITS,    GROWTH_V3, 'v4', SHIM_SEG),
    'v4'  : (EDITS,    GROWTH_V4, 'v4', SHIM_SEG),
    'v5'  : (EDITS_V5, GROWTH_V5, 'v5', 0x00),
    'v6'  : (EDITS_V6, GROWTH_V6, 'v5', 0x00),
    'v7'  : (EDITS_V7, GROWTH_V7, 'v5', 0x00),
    'v7.1': (EDITS_V7, GROWTH_V7, 'v5', SHIM_SEG),
    'v7.2': (EDITS_V7, GROWTH_V7, 'v5', SHIM_SEG),   # + 太史慈在野表 +0: 3→1
    'v7.3': (EDITS_V7, GROWTH_V7, 'v5', SHIM_SEG),   # v7.2 + 离间界面 兵法→政治
}

def jsl(a):
    return bytes([0x22, a & 0xFF, (a>>8)&0xFF, (a>>16)&0xFF])

def build_shim(div, tbl_len):
    c = bytearray()
    def at(): return len(c)
    c += jsl(div)
    c += bytes([0x85,0x5E])                      # STA $5E     保存商
    c += bytes([0xA2,0x00,0x00])                 # LDX #$0000
    p_loop = at()
    c += bytes([0xE0, tbl_len & 0xFF, tbl_len>>8])
    b_plain = at(); c += bytes([0xF0,0x00])
    c += bytes([0xA5,0x75])                      # LDA $75     ID
    c += bytes([0xDF, TBL_ADDR&0xFF, TBL_ADDR>>8, SHIM_SEG])
    b_n1 = at(); c += bytes([0xD0,0x00])
    c += bytes([0x98])                           # TYA         字段号（Y 被除法例程保留）
    c += bytes([0xDF, (TBL_ADDR+2)&0xFF, (TBL_ADDR+2)>>8, SHIM_SEG])
    b_n2 = at(); c += bytes([0xD0,0x00])
    c += bytes([0xE2,0x20])                      # SEP #$20
    c += bytes([0xBF, (TBL_ADDR+4)&0xFF, (TBL_ADDR+4)>>8, SHIM_SEG])
    c += bytes([0x85,0x62, 0x64,0x63])           # 倍率 -> $62
    c += bytes([0xBF, (TBL_ADDR+5)&0xFF, (TBL_ADDR+5)>>8, SHIM_SEG])
    c += bytes([0x85,0x64, 0x64,0x65])           # 加数 -> $64
    c += bytes([0xC2,0x20])                      # REP #$20
    c += bytes([0xA5,0x62, 0xC9,0x04,0x00])
    b_m4 = at(); c += bytes([0xF0,0x00])
    c += bytes([0xC9,0x03,0x00])
    b_m3 = at(); c += bytes([0xF0,0x00])
    c += bytes([0xA5,0x5E, 0x0A])
    b_a1 = at(); c += bytes([0x80,0x00])
    c += bytes([0xA5,0x5E, 0x0A, 0x18, 0x65,0x5E])
    b_a2 = at(); c += bytes([0x80,0x00])
    c += bytes([0xA5,0x5E, 0x0A, 0x0A])
    p_add = at()
    c += bytes([0x18, 0x65,0x64, 0x6B])
    p_plain = at()
    c += bytes([0xA5,0x5E, 0x6B])
    p_next = at()
    c += bytes([0xE8]*6)
    b_loop = at(); c += bytes([0x80,0x00])
    for pos, tgt in ((b_plain,p_plain),(b_n1,p_next),(b_n2,p_next),
                     (b_m4,p_add-4+0),(b_m3,p_add-10+2),(b_a1,p_add),(b_a2,p_add),(b_loop,p_loop)):
        pass
    # 精确落点（见 README 中的分支偏移核对）
    def fx(pos, tgt): c[pos+1] = (tgt-(pos+2)) & 0xFF
    fx(b_plain, p_plain); fx(b_n1, p_next); fx(b_n2, p_next)
    fx(b_m4, 74); fx(b_m3, 66); fx(b_a1, p_add); fx(b_a2, p_add); fx(b_loop, p_loop)
    return bytes(c)

def build_shim_v5(div, tbl_addr, tbl_len, tbl_bank=0x00):
    """v5 版 shim：倍率支持 1/2/3/4，且任何倍率都可加固定数。

    tbl_bank 是条目表所在的 bank。v5~v7 历史版本传 0（当初重构时漏写 bank，
    导致查表永远不命中、成长条目实际未生效）；v7.1 起必须传 SHIM_SEG=$18。

    与 v4 版的区别只有一处 —— 插入 `CMP #$0001 / BEQ m1` 分支（m1 = q + 加数）。
    v4 版对未命中 3/4 的条目一律按 ×2 处理，因此「×1 + 2」这种中间档根本表达不了；
    v5 需要的 q+1 / q+2 全靠这条分支。

    用标签回填分支偏移，不再手算绝对落点。
    """
    c = bytearray(); lab = {}; fix = []

    def L(n): lab[n] = len(c)
    def e(*xs): c.extend(xs)
    def br(op, name):
        start = len(c)                 # 指令起始下标：相对偏移以「指令结束后」为基准
        e(op, 0)
        fix.append((start, name))
    def lng(op, addr):
        # 长寻址 operand 的第三字节是 bank；tbl_addr 只有 16 位，bank 要单独补上
        full = addr if op == 0x22 else ((tbl_bank << 16) | addr)
        e(op, full & 0xFF, (full >> 8) & 0xFF, (full >> 16) & 0xFF)

    e(0x22, div & 0xFF, (div >> 8) & 0xFF, (div >> 16) & 0xFF)   # JSL 除法 -> 商在 A
    e(0x85, 0x5E)                       # STA $5E
    e(0xA2, 0x00, 0x00)                 # LDX #$0000
    L('loop')
    e(0xE0, tbl_len & 0xFF, tbl_len >> 8)                        # CPX #表长
    br(0xF0, 'plain')
    e(0xA5, 0x75)                       # LDA $75（武将 ID）
    lng(0xDF, tbl_addr)                 # CMP 表,X
    br(0xD0, 'next')
    e(0x98)                             # TYA（字段号，除法例程保留 Y）
    lng(0xDF, tbl_addr + 2)
    br(0xD0, 'next')
    e(0xE2, 0x20)                       # SEP #$20
    lng(0xBF, tbl_addr + 4); e(0x85, 0x62, 0x64, 0x63)           # 倍率 -> $62
    lng(0xBF, tbl_addr + 5); e(0x85, 0x64, 0x64, 0x65)           # 加数 -> $64
    e(0xC2, 0x20)                       # REP #$20
    e(0xA5, 0x62)                       # LDA $62
    e(0xC9, 0x04, 0x00); br(0xF0, 'm4')
    e(0xC9, 0x03, 0x00); br(0xF0, 'm3')
    e(0xC9, 0x01, 0x00); br(0xF0, 'm1')
    e(0xA5, 0x5E, 0x0A)                 # 默认 ×2：LDA $5E / ASL
    br(0x80, 'add')
    L('m3'); e(0xA5, 0x5E, 0x0A, 0x18, 0x65, 0x5E)                # ×3
    br(0x80, 'add')
    L('m1'); e(0xA5, 0x5E, 0x18, 0x65, 0x64, 0x6B)                # ×1：q + 加数，直接返回
    L('m4'); e(0xA5, 0x5E, 0x0A, 0x0A)                            # ×4
    L('add'); e(0x18, 0x65, 0x64, 0x6B)                           # + 加数，返回
    L('plain'); e(0xA5, 0x5E, 0x6B)                               # 原路径：商本身
    L('next'); e(*([0xE8] * 6))                                   # INX ×6（条目 6 字节）
    br(0x80, 'loop')

    for pos, name in fix:
        off = lab[name] - (pos + 2)     # pos+2 = 该分支指令结束后的地址
        if not -128 <= off <= 127:
            raise SystemExit('分支 %s 超出 8 位范围' % name)
        c[pos + 1] = off & 0xFF
    return bytes(c)


def build_table(growth):
    return b''.join(struct.pack('<HHBB', v,f,m,a) for v,f,m,a in growth)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--variant', default='v7.3', choices=sorted(CFG),
                    help='v7.3=当前版本（= v7.2 + 离间界面 兵法→政治）  v7.2/v7.1/v7/v6/v5/v4/v3=历史版本')
    ap.add_argument('--no-noillness', action='store_true')
    a = ap.parse_args()
    edits, growth, shimver, tbl_bank = CFG[a.variant]

    src = open(a.rom,'rb').read()
    d = bytearray(src)
    if bytes(d[PATCH_POS:PATCH_POS+4]).hex() not in VARIANTS:
        raise SystemExit('未知版本：0xC976 = %s（支持 %s）' %
                         (bytes(d[PATCH_POS:PATCH_POS+4]).hex(), list(VARIANTS)))
    div = VARIANTS[bytes(d[PATCH_POS:PATCH_POS+4]).hex()]

    if not a.no_noillness:
        for off,val in NOILL:
            if d[off] != 0xB0: raise SystemExit('0x%06X 不是 BCS(0xB0)' % off)
            d[off] = val

    for i,f,o,n in edits:
        p = BASE + STRIDE*i + f
        if d[p] != o: raise SystemExit('ID%d 偏移%d 期望 %d 实际 %d' % (i,f,o,d[p]))
        d[p] = n

    if a.variant in ('v7.2', 'v7.3'):
        p = TAISHICI_ENTRY[div]
        if d[p] != 3: raise SystemExit('太史慈在野条目 0x%06X 的 +0 期望 3 实际 %d' % (p,d[p]))
        d[p] = 1
        print('太史慈在野条目 0x%06X: +0 3→1（势力专属→任意势力随机发现）' % p)

    if a.variant == 'v7.3':
        for off in UI_TACTICS_FIELD[div]:
            if d[off] != 0x06: raise SystemExit('0x%06X 期望 06(兵法) 实际 %02X' % (off, d[off]))
            d[off] = 0x07
        print('离间选将 3 处 兵法→政治：%s' % ', '.join('0x%06X' % o for o in UI_TACTICS_FIELD[div]))

    if any(x != 0xFF for x in d[SHIM_OFF:SHIM_OFF+512]):
        raise SystemExit('空白区 0x%06X 已被占用' % SHIM_OFF)
    tbl = build_table(growth)
    shim = (build_shim_v5(div, TBL_ADDR, len(tbl), tbl_bank)
            if shimver == 'v5' else build_shim(div, len(tbl)))
    if len(shim) > 0x8A: raise SystemExit('shim %d 字节，超出 0x8A 预留' % len(shim))
    d[SHIM_OFF:SHIM_OFF+len(shim)] = shim
    d[TBL_OFF:TBL_OFF+len(tbl)] = tbl
    d[PATCH_POS:PATCH_POS+4] = bytes([0x22, SHIM_ADDR&0xFF, SHIM_ADDR>>8, SHIM_SEG])

    d[0x7FDC:0x7FE0] = b'\x00'*4
    s = (sum(d)+0x1FE) & 0xFFFF
    d[0x7FDC:0x7FE0] = struct.pack('<HH', s^0xFFFF, s)
    d = bytes(d)

    open(a.out+'.sfc','wb').write(d)
    recs=[]; i=0; M=min(len(src),len(d))
    while i<M:
        if src[i]!=d[i]:
            j=i
            while j<M and src[j]!=d[j]: j+=1
            recs.append((i,d[i:j])); i=j
        else: i+=1
    ips=bytearray(b'PATCH')
    for off,data in recs: ips += struct.pack('>I',off)[1:]+struct.pack('>H',len(data))+data
    ips += b'EOF'
    open(a.out+'.ips','wb').write(bytes(ips))

    print('版本: %s (除法 %s)  变体 %s  shim %s' %
          ('日文' if div==0x01D8FC else '繁中', hex(div), a.variant, shimver))
    print('改表 %d 项，成长条目 %d 条，shim %d 字节，校验和 0x%04X' % (len(edits), len(growth), len(shim), s))
    print('差异 %d 字节  ->  %s.sfc / %s.ips' % (sum(len(x[1]) for x in recs), a.out, a.out))

if __name__ == '__main__':
    main()
