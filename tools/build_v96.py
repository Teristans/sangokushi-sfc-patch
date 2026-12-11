#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v9.6 = v9.5（降服骰 20 / P0 灭亡标志 / P1 部将在世不归顺，均已实机验证通过）
     + 显示层按「在世人数」决定忠诚可见性：
          人数 == 1（孤独君主）→ 忠诚 0 写 99，显示具体数字
          人数 >= 2（有部将）  → 忠诚写 0，显示 `---`
       这样打开情报页一眼就能判断「这位君主能不能被单挑降服」。

v9.6 改了什么
-------------
v9.5 里显示钩只在「忠诚 == 0」时才继续往下判君主 / 人数，且人数 != 1 就直接返回，
于是出现实机反馈的那个现象：君主先被写成 99、势力后来添了部将、再用离间扣 1
→ 情报页仍显示 98。P1 已经挡住了归顺，但界面上没有提示。

v9.6 把显示钩的分支改成「先认君主、再数人数」：
  · 非君主 / 我方君主 → 一律不动
  · 君主 + 我方以外 + 人数 >= 2 → 把忠诚低字节清 0（人德高字节保留）→ 显示 `---`
  · 君主 + 我方以外 + 人数 == 1 → 仅在忠诚 == 0 时写 99（已有值如 20 原样保留）
最后仍旧重建 `LDA $0808,Y / AND #$00FF`，所以本次绘制立刻用上新值。

为什么「人数 >= 2 写 0」是安全的
------------------------------
君主在原版里忠诚恒为 0（`---`），写 0 等于回到原生状态；全 ROM 只有
`$00:D588`（俘虏处置：忠诚 0 → 按君主处死）与 `$01:D1DE`（降服骰分档）读它，
这两条都与「有部将的君主」的原生表现一致。P1 也在分支上做了双保险。

v9.5 的原始说明（保留）
----------------------
归顺例程 `$00:E5D4` 只写 `+0 = 胜者势力|$10`、`+1` 照抄胜者、调 `$01:D437` 重算忠诚，
**不清 bit7（在世位）**。而继任检查 `$01:D29D` 的判据是：

    D2C2  LDA $0800,X / AND #$C0 / CMP #$80 / BEQ $D2E2
    ；bit7=1 且 bit6=0 → 认为「君主还在世」→ 直接返回，不继任、不灭亡
    D2CD  只有「君主不在世」才 JSL $01:CBA3 挑继任者
    D348  无继任者 → 置灭亡标志 + 清残员 + 清城
    D312  有继任者 → 写君主表 + 把新君主忠诚清 0

CDL 实测：`$D2CD` / `$D348` / `$D312` flag 全为 0x00（从未执行），`$D2C2` / `$D2E2` / `$D30F`
为 0x01 —— 一直在「君主在世 → 返回」这条路上。所以君主归顺后原势力不会自动继任或灭亡。

P0 的做法
---------
在归顺例程入口 `$00:E5D4`（日）/ `$00:E5C4`（繁）判断目标是否为某势力君主，是则直接
置该势力灭亡标志（`$7E:1DCB + 5f |= $80`）。

安全性依据：全 ROM 只有 3 处读 `$1DCB`（`0xD2AF` 继任检查、`0xD348` 灭亡流程自身、
`0x225D` 势力选择界面），归顺流程本身（`$01:D437` / 消息 / 归属写入 / `D477` / `F577` /
`EF4F` / `F899`）都不读它，因此在入口置位不会打断归顺。
置位后下一次继任检查在 `$D2AF` 直接返回，不再产生僵尸势力。

P1 的做法
---------
钩降服判定返回后的分支 `$00:E426`（日）/ `$00:E416`（繁）的 5 字节 `B0 03 4C xx E5`
（BCS 失败 / JMP 归顺），改成 JML 插桩。插桩遍历两个单挑槽，找出「是势力君主 + 非我方」
的目标，若该势力在世人数 >= 2 → 强制走失败分支（原版：君主战死），否则保持降服骰的结果。

依据：`$01:D1DE` 降服骰忠诚 0 → 必失败；忠诚 99 → 50%；忠诚 20 → 90%。
v9.4 的显示钩把孤独君主忠诚持久写成 99，导致「势力后来添了部将」时君主被打倒仍有 50%
归顺 —— 这会绕过「只有孤独君主才归顺」的设计，也是僵尸势力的来源。P1 把它挡回原版。

降服值 20
---------
`$00:E5D4` 归顺时会调 `$01:D437` 重算忠诚：新忠诚 = (52 - 忠诚/2) × (8~12) / 10。
  · 用 99 归顺 → (52-49)=3 → 新忠诚 2~3（极低，容易被敌方离间）
  · 用 20 归顺 → (52-10)=42 → 新忠诚 33~50（合理）
所以降服判定前写 20 而不是 99。触发条件放宽为「忠诚 == 0 或 == 99」，
这样 v9.4 显示钩写进去的 99 也会被降到 20。显示层不受影响（非 0 就显示数字）。

钩点汇总（两版均从 ROM 字节确认）
--------------------------------
  降服骰（v9.3）      JP 文件 0x641F / CHT 0x640F   7B  A9 28 00 22 xx D1 01
  降服分支（v9.5 P1） JP 文件 0x6426 / CHT 0x6416   5B  B0 03 4C D4 E5 / 4C C4 E5
  归顺入口（v9.5 P0） JP 文件 0x65D4 / CHT 0x65C4   6B  BD DE 03 8D 39 01
  忠诚显示（v9.4/9.6）JP 0x7034 / 0x713B / 0x791E   6B  B9 08 08 29 FF 00
                      CHT 0x7024 / 0x712B / 0x790E

插桩区（$18 银行，均为空白 FF，各段间隔 512B）
  $18:C400 降服骰   $18:C600/C800/CA00 显示   $18:CC00 P0   $18:CE00 P1
"""
import hashlib
import os

BASE = r'D:/Game/SFC'
SHIM_BANK = 0x18

JOBS = [
    dict(tag='JP',
         base='Sangokushi1_Balance_v8.9.sfc',
         out='Sangokushi1_Balance_v9.6.sfc',
         duel_hook=0x641F, duel_slo=0xDE, duel_shi=0xD1, duel_ret=0xE426,
         duel_old=bytes.fromhex('a9280022ded101'),
         p1_hook=0x6426, p1_old=bytes.fromhex('b0034cd4e5'),
         p1_fail=0xE42B, p1_succ=0xE5D4,
         p0_hook=0x65D4, p0_old=bytes.fromhex('bdde038d3901'), p0_ret=0xE5DA,
         disp=[(0x7034, 0xC600, 0xF03A),
               (0x713B, 0xC800, 0xF141),
               (0x791E, 0xCA00, 0xF924)],
         ips='jp_balance_v9.6.ips',
         orig='Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'),
    dict(tag='CHT',
         base='Sangokushi1_CHT_Balance_v8.9.sfc',
         out='Sangokushi1_CHT_Balance_v9.6.sfc',
         duel_hook=0x640F, duel_slo=0xD9, duel_shi=0xD1, duel_ret=0xE416,
         duel_old=bytes.fromhex('a9280022d9d101'),
         p1_hook=0x6416, p1_old=bytes.fromhex('b0034cc4e5'),
         p1_fail=0xE41B, p1_succ=0xE5C4,
         p0_hook=0x65C4, p0_old=bytes.fromhex('bdde038d3901'), p0_ret=0xE5CA,
         disp=[(0x7024, 0xC600, 0xF02A),
               (0x712B, 0xC800, 0xF131),
               (0x790E, 0xCA00, 0xF914)],
         ips='cht_balance_v9.6.ips',
         orig='横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'),
]

HOOK_OLD = bytes.fromhex('b9080829ff00')       # LDA $0808,Y; AND #$00FF

# ---- 暂存：$7E:1E60-$1E6B（v9.3/v9.4 已两轮实机验证安全）----
# 降服骰 / 显示 / P0 / P1 四段互不同时执行（分别发生在单挑结算、菜单显示、归顺、单挑结算后），可复用。
T_ID   = 0x7E1E60
T_F    = 0x7E1E62
T_CNT  = 0x7E1E64
T_OF   = 0x7E1E66
T0     = 0x7E1E68
T_SLOT = 0x7E1E6A

# P0 专用（同一块）
D0_ID  = 0x7E1E60     # 槽内原值（含 bit15）
D0_CL  = 0x7E1E62     # 去 bit15 的 ID
D0_REC = 0x7E1E64     # 22 * ID
D0_F   = 0x7E1E66     # 势力 / 后用作乘法暂存
D0_T0  = 0x7E1E68     # 乘法暂存

# P1 专用（同一块）
P_SLOT = 0x7E1E60
P_ID   = 0x7E1E62
P_REC  = 0x7E1E64
P_F    = 0x7E1E66
P_CNT  = 0x7E1E68     # 计数；君主判定阶段临时当乘法暂存
P_T0   = 0x7E1E6A

# v9.4 显示钩（沿用）
D_F    = 0x7E1E62
D_L22  = 0x7E1E66
D_CNT  = 0x7E1E64
D_T0   = 0x7E1E68


class Asm:
    def __init__(self, base):
        self.BASE = base
        self.b = bytearray()
        self.lab = {}
        self.fix = []
        self.jfix = []
        self.lst = []

    def emit(self, name, *bs):
        off = len(self.b)
        self.b += bytes(bs)
        self.lst.append((off, name, ' '.join('%02X' % x for x in bs[0:6])))
        return off

    def label(self, n):
        self.lab[n] = len(self.b)

    def br(self, op, target, name=''):
        if op == 0x80:
            self.j(target, name)
        else:
            self.cj(op, target, name)

    def cj(self, cond, target, name=''):
        inv = {0xF0: 0xD0, 0xD0: 0xF0, 0x90: 0xB0, 0xB0: 0x90}[cond]
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([inv, 0x03, 0x4C, 0, 0])
        self.jfix.append((off + 3, target))

    def j(self, target, name=''):
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([0x4C, 0, 0])
        self.jfix.append((off + 1, target))

    def jml(self, bank, addr, name=''):
        self.emit(name or ('JML $%02X:%04X' % (bank, addr)), 0x5C,
                  addr & 0xFF, (addr >> 8) & 0xFF, bank)

    def lda_i(self, v):   self.emit('LDA #$%04X' % v, 0xA9, v & 0xFF, v >> 8)
    def lda_l(self, a):   self.emit('LDA $%06X' % a, 0xAF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def lda_lx(self, a):  self.emit('LDA $%06X,X' % a, 0xBF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_l(self, a):   self.emit('STA $%06X' % a, 0x8F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_lx(self, a):  self.emit('STA $%06X,X' % a, 0x9F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def adc_l(self, a):   self.emit('ADC $%06X' % a, 0x6F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_l(self, a):   self.emit('CMP $%06X' % a, 0xCF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldx_i(self, v):   self.emit('LDX #$%04X' % v, 0xA2, v & 0xFF, v >> 8)
    def cpx_i(self, v):   self.emit('CPX #$%04X' % v, 0xE0, v & 0xFF, v >> 8)
    def cmp_i(self, v):   self.emit('CMP #$%04X' % v, 0xC9, v & 0xFF, v >> 8)
    def and_i(self, v):   self.emit('AND #$%04X' % v, 0x29, v & 0xFF, v >> 8)
    def ora_i(self, v):   self.emit('ORA #$%04X' % v, 0x09, v & 0xFF, v >> 8)
    def op(self, *bs):    self.emit(' '.join('%02X' % x for x in bs), *bs)

    def resolve(self):
        for off, target in self.fix:
            d = self.lab[target] - (off + 2)
            assert -128 <= d <= 127, ('相对跳转超界', hex(off), target, d)
            self.b[off + 1] = d & 0xFF
        for pos, target in self.jfix:
            addr = self.BASE + self.lab[target]
            self.b[pos] = addr & 0xFF
            self.b[pos + 1] = addr >> 8


def times22(a, src, dst):
    """dst = 22 * src（src/dst 均为 long 地址，src 可被复用）"""
    a.lda_l(src); a.sta_l(dst)          # dst = x
    a.op(0x0A); a.sta_l(dst)            # dst = 2x
    a.op(0x0A, 0x0A)                    # A = 8x
    a.op(0x18); a.adc_l(dst)            # 10x
    a.op(0x18); a.adc_l(src)            # 11x
    a.op(0x0A); a.sta_l(dst)            # 22x


def times5_to_x(a, src, tmp):
    """X = 5 * src（src/tmp 为 long 地址）"""
    a.lda_l(src); a.op(0x0A, 0x0A); a.sta_l(tmp)   # 4x
    a.lda_l(src); a.op(0x18); a.adc_l(tmp); a.op(0xAA)   # 5x → X


def build_duel_shim(surrender_lo, surrender_hi, ret_addr):
    """v9.3 降服骰插桩；v9.5 改：触发条件 忠诚==0 或 ==99，写入值 20"""
    a = Asm(0xC400)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0x48, 0xDA, 0x5A)          # PHA; PHX; PHY
    a.lda_i(0); a.sta_l(T_SLOT)
    a.label('slot_loop')
    a.lda_l(T_SLOT)
    a.op(0x0A)
    a.op(0x18, 0x69, 0xDE, 0x03)
    a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0x7FFF)
    a.sta_l(T_ID)
    a.cmp_i(1)
    a.br(0x90, 'next_slot', 'BCC next (id<1)')
    a.lda_l(T_ID)
    a.cmp_i(224)
    a.br(0xB0, 'next_slot', 'BCS next (id>224)')
    a.lda_l(T_ID)
    times22(a, T_ID, T_OF)
    a.lda_l(T_OF); a.op(0xAA)
    a.lda_lx(0x7E0808)
    a.and_i(0x00FF)
    # v9.5：忠诚 0 或 99 都视为「需要改写」（99 是显示钩写进去的）
    a.br(0xF0, 'loyalty_hit', 'BEQ loyalty_hit (忠诚0)')
    a.cmp_i(0x0063)
    a.br(0xD0, 'next_slot', 'BNE next (既非0也非99)')
    a.label('loyalty_hit')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(T_F)
    a.lda_l(T_F)
    a.op(0x0A, 0x0A)
    a.sta_l(T0)
    a.lda_l(T_F)
    a.op(0x18); a.adc_l(T0)
    a.op(0xAA)
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(T_ID)
    a.br(0xD0, 'next_slot', 'BNE next (不是君主)')
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.cmp_l(T_F)
    a.br(0xF0, 'next_slot', 'BEQ next (我方势力)')
    a.lda_i(0); a.sta_l(T_CNT)
    a.ldx_i(0)
    a.label('cnt_loop')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (非在世)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(T_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (异势力)')
    a.lda_l(T_CNT); a.op(0x1A); a.sta_l(T_CNT)
    a.label('cnt_next')
    a.op(0x8A)
    a.op(0x18, 0x69, 0x16, 0x00)
    a.op(0xAA)
    a.br(0x80, 'cnt_loop', 'BRA cnt_loop')
    a.label('cnt_done')
    a.lda_l(T_CNT)
    a.cmp_i(1)
    a.br(0xD0, 'next_slot', 'BNE next (人数!=1)')
    a.lda_l(T_OF); a.op(0xAA)
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)
    a.ora_i(0x0014)                  # v9.5：20（原 99）
    a.sta_lx(0x7E0808)
    a.br(0x80, 'restore', 'BRA restore (已命中)')
    a.label('next_slot')
    a.lda_l(T_SLOT); a.op(0x1A); a.sta_l(T_SLOT)
    a.cmp_i(2)
    a.br(0x90, 'slot_loop', 'BCC slot_loop')
    a.label('restore')
    a.op(0x7A, 0xFA, 0x68, 0x28)    # PLY; PLX; PLA; PLP
    a.lda_i(0x0028)
    a.emit('JSL $01:%04X' % ((surrender_hi << 8) | surrender_lo),
           0x22, surrender_lo, surrender_hi, 0x01)
    a.jml(0x00, ret_addr, 'JML $00:%04X (回分支)' % ret_addr)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_p1_shim(fail_addr, succ_addr):
    """P1：降服判定后 —— 目标是「势力还有部将的君主」时强制走失败（原版战死）"""
    a = Asm(0xCE00)
    a.op(0x08, 0xC2, 0x30)          # PHP（保存降服骰给出的 C）; REP #$30
    a.op(0xDA, 0x5A)                # PHX; PHY
    a.lda_i(0); a.sta_l(P_SLOT)
    a.label('slot_loop')
    a.lda_l(P_SLOT)
    a.op(0x0A)
    a.op(0x18, 0x69, 0xDE, 0x03)
    a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0x7FFF)
    a.sta_l(P_ID)
    a.cmp_i(1)
    a.br(0x90, 'next', 'BCC next (id<1)')
    a.lda_l(P_ID)
    a.cmp_i(224)
    a.br(0xB0, 'next', 'BCS next (id>224)')
    times22(a, P_ID, P_REC)
    a.lda_l(P_REC); a.op(0xAA)
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'next', 'BNE next (非在世)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(P_F)
    a.lda_l(0x7E0448); a.and_i(0x00FF); a.cmp_l(P_F)
    a.br(0xF0, 'next', 'BEQ next (我方势力)')
    # 君主判定：22 * (君主表[f] 低字节) == 22*id
    times5_to_x(a, P_F, P_T0)
    a.lda_lx(0x7E1DCC); a.and_i(0x00FF)
    a.sta_l(P_CNT)                  # 暂用 P_CNT 存君主 ID
    a.op(0x0A); a.sta_l(P_T0)       # 2x
    a.op(0x0A, 0x0A)                # 8x
    a.op(0x18); a.adc_l(P_T0)       # 10x
    a.op(0x18); a.adc_l(P_CNT)      # 11x
    a.op(0x0A)                      # 22x
    a.cmp_l(P_REC)
    a.br(0xD0, 'next', 'BNE next (不是君主)')
    # 数同势力在世人数
    a.lda_i(0); a.sta_l(P_CNT)
    a.ldx_i(0)
    a.label('cnt_loop')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (非在世)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(P_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (异势力)')
    a.lda_l(P_CNT); a.op(0x1A); a.sta_l(P_CNT)
    a.label('cnt_next')
    a.op(0x8A)
    a.op(0x18, 0x69, 0x16, 0x00)
    a.op(0xAA)
    a.br(0x80, 'cnt_loop', 'BRA cnt_loop')
    a.label('cnt_done')
    a.lda_l(P_CNT)
    a.cmp_i(2)
    a.br(0xB0, 'hit', 'BCS hit (人数>=2 → 拦截)')
    a.label('next')
    a.lda_l(P_SLOT); a.op(0x1A); a.sta_l(P_SLOT)
    a.cmp_i(2)
    a.br(0x90, 'slot_loop', 'BCC slot_loop')
    # 未命中：按降服骰原始结果
    a.op(0x7A, 0xFA, 0x28)          # PLY; PLX; PLP（恢复 C）
    a.br(0xB0, 'fail', 'BCS fail (原判定失败)')
    a.jml(0x00, succ_addr, 'JML $00:%04X (原判定成功→归顺)' % succ_addr)
    a.label('hit')
    a.op(0x7A, 0xFA, 0x28)          # PLY; PLX; PLP
    a.label('fail')
    a.jml(0x00, fail_addr, 'JML $00:%04X (强制失败)' % fail_addr)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_p0_shim(ret_addr):
    """P0：归顺入口 —— 目标是君主则把其原势力置灭亡标志（消除僵尸势力）"""
    a = Asm(0xCC00)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0xDA)                      # PHX
    a.lda_lx(0x7E03DE)              # 重建 LDA $03DE,X
    a.sta_l(0x000139)               # 重建 STA $0139
    a.sta_l(D0_ID)                  # 原值（含 bit15）
    a.and_i(0x7FFF)
    a.sta_l(D0_CL)
    times22(a, D0_CL, D0_REC)
    a.lda_l(D0_REC); a.op(0xAA)
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(D0_F)
    # 君主判定
    times5_to_x(a, D0_F, D0_T0)
    a.lda_lx(0x7E1DCC); a.and_i(0x00FF)
    a.sta_l(D0_T0)                  # 君主 ID
    a.op(0x0A); a.sta_l(D0_F)       # 2x（D0_F 不再需要 f，下面重算）
    a.op(0x0A, 0x0A)                # 8x
    a.op(0x18); a.adc_l(D0_F)       # 10x
    a.op(0x18); a.adc_l(D0_T0)      # 11x
    a.op(0x0A)                      # 22x
    a.cmp_l(D0_REC)
    a.br(0xD0, 'done', 'BNE done (不是君主)')
    # 置灭亡标志：$7E:1DCB + 5f |= $80
    a.lda_l(D0_REC); a.op(0xAA)
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(D0_F)
    times5_to_x(a, D0_F, D0_T0)
    a.lda_lx(0x7E1DCB)
    a.ora_i(0x0080)
    a.sta_lx(0x7E1DCB)
    a.label('done')
    a.lda_l(D0_ID)                  # 恢复 A = 槽内原值
    a.op(0xFA, 0x28)                # PLX; PLP
    a.jml(0x00, ret_addr, 'JML $00:%04X (续跑 STA $75)' % ret_addr)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_disp_shim(base16, ret_cpu):
    """v9.6：显示忠诚前按「君主 + 人数」决定可见性
    · 非君主 / 我方君主           → 不动
    · 君主 + 敌方 + 人数 >= 2     → 忠诚低字节清 0（显示 `---`，人德保留）
    · 君主 + 敌方 + 人数 == 1     → 仅忠诚 0 时写 99（已有值如 20 原样保留）
    """
    a = Asm(base16)
    a.op(0x08, 0xC2, 0x30)              # PHP; REP #$30
    a.op(0x5A, 0xDA)                    # PHY; PHX（Y = 22*ID，全程不动）

    # 势力 f = 记录 +0 低半字节
    a.op(0x98); a.op(0x18, 0x69, 0x00, 0x08); a.op(0xAA)     # TYA; CLC; ADC #$0800; TAX
    a.lda_lx(0x7E0000)
    a.and_i(0x000F)
    a.sta_l(D_F)

    a.lda_l(0x7E0448); a.and_i(0x00FF); a.cmp_l(D_F)
    a.br(0xF0, 'done', 'BEQ done (我方势力)')

    # 君主判定：22 * 君主表[f] == Y ?
    a.lda_l(D_F); a.op(0x0A, 0x0A); a.op(0x18); a.adc_l(D_F)
    a.op(0xAA)                                              # X = 5f
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)

    a.sta_l(D_T0)
    a.op(0x0A); a.sta_l(D_L22)
    a.op(0x0A, 0x0A)
    a.op(0x18); a.adc_l(D_L22)
    a.op(0x18); a.adc_l(D_T0)
    a.op(0x0A); a.sta_l(D_L22)

    a.op(0x98)                          # TYA
    a.cmp_l(D_L22)
    a.br(0xD0, 'done', 'BNE done (不是君主)')

    # 数同势力在世人数
    a.lda_i(0); a.sta_l(D_CNT)
    a.ldx_i(0)
    a.label('cnt')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (非在世)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(D_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (异势力)')
    a.lda_l(D_CNT); a.op(0x1A); a.sta_l(D_CNT)
    a.label('cnt_next')
    a.op(0x8A)                          # TXA
    a.op(0x18, 0x69, 0x16, 0x00)        # +22
    a.op(0xAA)
    a.br(0x80, 'cnt', 'BRA cnt')
    a.label('cnt_done')
    a.lda_l(D_CNT)
    a.cmp_i(1)
    a.br(0xF0, 'alone', 'BEQ alone (人数==1)')

    # 人数 >= 2 → 隐藏：忠诚低字节清 0（高字节 = 人德，保留）
    a.op(0x98); a.op(0x18, 0x69, 0x08, 0x08); a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0xFF00)
    a.sta_lx(0x7E0000)
    a.br(0x80, 'done', 'BRA done (已隐藏)')

    a.label('alone')
    a.op(0x98); a.op(0x18, 0x69, 0x08, 0x08); a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0x00FF)
    a.br(0xD0, 'done', 'BNE done (已有忠诚值)')
    a.lda_lx(0x7E0000)
    a.and_i(0xFF00)
    a.ora_i(0x0063)
    a.sta_lx(0x7E0000)

    a.label('done')
    a.op(0xFA, 0x7A, 0x28)              # PLX; PLY; PLP
    a.emit('LDA $0808,Y; AND #$00FF', 0xB9, 0x08, 0x08, 0x29, 0xFF, 0x00)
    a.jml(0x00, ret_cpu, 'JML $00:%04X (续跑)' % ret_cpu)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def hook_jml(shim_addr, n_bytes=6):
    """JML $18:Cxxx（4 字节）+ NOP 填充到 n_bytes"""
    b = bytes([0x5C, shim_addr & 0xFF, shim_addr >> 8, SHIM_BANK])
    return b + b'\xEA' * (n_bytes - 4)


def shim_file(shim_addr):
    return 0x18 * 0x8000 + shim_addr - 0x8000


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'patches', 'balance')
    for j in JOBS:
        tag = j['tag']
        rom = bytearray(open(os.path.join(BASE, j['base']), 'rb').read())
        orig = open(os.path.join(BASE, j['orig']), 'rb').read()
        print('\n===== %s  基线 %s =====' % (tag, j['base']))

        # ---- 1) 降服骰钩（7B，v9.3，值改 20）----
        duel, dlst, _ = build_duel_shim(j['duel_slo'], j['duel_shi'], j['duel_ret'])
        old = bytes(rom[j['duel_hook']:j['duel_hook'] + 7])
        assert old == j['duel_old'], '%s 降服钩点 %06X 期望 %s 实际 %s' % (
            tag, j['duel_hook'], j['duel_old'].hex(' '), old.hex(' '))
        rom[j['duel_hook']:j['duel_hook'] + 7] = hook_jml(0xC400, 7)
        sf = shim_file(0xC400)
        assert all(x == 0xFF for x in rom[sf:sf + len(duel)]), '降服插桩区非空白'
        rom[sf:sf + len(duel)] = duel
        print('  降服骰钩 %06X %s -> %s | 插桩 %dB @ $18:C400' % (
            j['duel_hook'], old.hex(' '), bytes(rom[j['duel_hook']:j['duel_hook'] + 7]).hex(' '), len(duel)))

        # ---- 2) P1 降服分支钩（5B）----
        p1, p1lst, _ = build_p1_shim(j['p1_fail'], j['p1_succ'])
        old = bytes(rom[j['p1_hook']:j['p1_hook'] + 5])
        assert old == j['p1_old'], '%s P1 钩点 %06X 期望 %s 实际 %s' % (
            tag, j['p1_hook'], j['p1_old'].hex(' '), old.hex(' '))
        rom[j['p1_hook']:j['p1_hook'] + 5] = hook_jml(0xCE00, 5)
        sf = shim_file(0xCE00)
        assert all(x == 0xFF for x in rom[sf:sf + len(p1)]), 'P1 插桩区非空白'
        rom[sf:sf + len(p1)] = p1
        print('  P1 钩 %06X %s -> %s | 插桩 %dB @ $18:CE00' % (
            j['p1_hook'], old.hex(' '), bytes(rom[j['p1_hook']:j['p1_hook'] + 5]).hex(' '), len(p1)))

        # ---- 3) P0 归顺入口钩（6B）----
        p0, p0lst, _ = build_p0_shim(j['p0_ret'])
        old = bytes(rom[j['p0_hook']:j['p0_hook'] + 6])
        assert old == j['p0_old'], '%s P0 钩点 %06X 期望 %s 实际 %s' % (
            tag, j['p0_hook'], j['p0_old'].hex(' '), old.hex(' '))
        rom[j['p0_hook']:j['p0_hook'] + 6] = hook_jml(0xCC00, 6)
        sf = shim_file(0xCC00)
        assert all(x == 0xFF for x in rom[sf:sf + len(p0)]), 'P0 插桩区非空白'
        rom[sf:sf + len(p0)] = p0
        print('  P0 钩 %06X %s -> %s | 插桩 %dB @ $18:CC00' % (
            j['p0_hook'], old.hex(' '), bytes(rom[j['p0_hook']:j['p0_hook'] + 6]).hex(' '), len(p0)))

        # ---- 4) 三段显示钩（6B each，v9.4 原样）----
        for file_off, shim_addr, ret_cpu in j['disp']:
            disp, _, _ = build_disp_shim(shim_addr, ret_cpu)
            old = bytes(rom[file_off:file_off + 6])
            assert old == HOOK_OLD, '%s 显示钩点 %06X 期望 %s 实际 %s' % (
                tag, file_off, HOOK_OLD.hex(' '), old.hex(' '))
            rom[file_off:file_off + 6] = hook_jml(shim_addr, 6)
            sf = shim_file(shim_addr)
            assert all(x == 0xFF for x in rom[sf:sf + len(disp)]), '%s 显示插桩区非空白' % tag
            rom[sf:sf + len(disp)] = disp
            print('  显示钩 %06X -> $18:%04X | 插桩 %dB' % (file_off, shim_addr, len(disp)))

        # ---- checksum ----
        rom = bytearray(rom)
        rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
        s = (sum(rom) + 0x1FE) & 0xFFFF
        comp = s ^ 0xFFFF
        rom[0x7FDC:0x7FDE] = s.to_bytes(2, 'little')
        rom[0x7FDE:0x7FE0] = comp.to_bytes(2, 'little')
        rom = bytes(rom)

        open(os.path.join(BASE, j['out']), 'wb').write(rom)

        # ---- IPS（原版为基线）----
        segs = []
        i = 0
        n = len(rom)
        while i < n:
            if rom[i] != orig[i]:
                k = i
                while k < n and rom[k] != orig[k]:
                    k += 1
                segs.append((i, k))
                i = k
            else:
                i += 1
        ips = bytearray(b'PATCH')
        for a0, a1 in segs:
            assert a1 - a0 <= 0xFFFF
            ips += ips_record(a0, rom[a0:a1])
        ips += b'EOF'
        open(os.path.join(outdir, j['ips']), 'wb').write(bytes(ips))

        nbytes = sum(b - a for a, b in segs)
        print('  checksum @7FDC=0x%04X  补码=0x%04X  与原版 %d 段 / %d 字节  IPS %dB' % (
            s, comp, len(segs), nbytes, len(ips)))
        print('  成品 %s  MD5 %s' % (j['out'], hashlib.md5(rom).hexdigest()[:16]))


if __name__ == '__main__':
    main()
