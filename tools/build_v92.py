#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
!!! 已废弃（DEPRECATED，2026-12-11）!!!
  本脚本产出的 v9.2 方案**已被 v9.3 / v9.4 取代并彻底移除**：
  它钩在 $00:EA2C（体力归零、正要写 $C0 处死那一刻）强行改写，实机表现为
  「头像先黑、有人不进名册」，根因是处死后才改写、且降服判定（$01:D1DE 读忠诚）
  在体力归零前就已判失败。保留本文件仅作历史与教训记录，**不要再用于构建**。
  现行构建：tools/build_v94.py（v9.3 降服骰钩 + v9.4 忠诚显示钩）。

v9.2：单挑中「敌方君主且其势力只剩他一人」→ 当场归顺，并弹「降参」台词。

v9.1 的问题
-----------
v9.1 在 $EA37 只写标记、等他所属势力进「继任检查」时才改写记录。功能上成立，
但观感是「先弹『部队全灭』→ 战斗结束 → 人才出现在我方」，割裂。

v9.2 的做法：把改写挪到写 $C0 的那一刻（$EA2C），当场归顺；并且把
「部队全灭」那条消息的 ID 换成一个 RAM 变量，命中时填 $0141（原版降参台词）。

三处改动
--------
① $00:EA2C（`09 C0 00 99 00 08`，6 字节）→ `JML $18:C000` + NOP NOP
   原指令是「+0 = 原高字节 | $00C0」（无条件处死）+ 写回记录。
   插桩里：
     - 默认把消息 ID $1E74 设成 $014E（部队全灭，原版行为）；
     - 五条件全满足 → 不写 $C0，改写 +0 = 胜者+0|$10、+1 = 胜者+1、+8（忠诚）= 99，
       消息 ID 改成 $0141，置魔术字；
     - 否则照原样 ORA #$00C0 写回；
     - 两条路都以 `JML $00:EA32` 回到原流程，$EA12 的其余部分（兵力移交、
       战功、消息、收尾）一概不动。
   条件：他是某势力君主 / 该势力未灭亡 / 不是我方 / 打赢他的是我方武将 /
         记录表里该势力在世人数 == 1（只有他自己）。

② $00:EA88（`A9 4E 01`，3 字节）→ `AD 78 1E`（`LDA $1E74`）
   原指令是 `LDA #$014E`（写死「部队全灭」消息 ID）。改成从 RAM 读，
   于是这条消息在君主投降时自动变成 $0141（原版 $00:E5D4 降参路径用的台词）。

③ $01:D2CD（`5A 22 A3 CB 01`，5 字节）→ `JSL $18:C200` + NOP
   他的 +0 已被改成本方势力，继任检查会认为「君主还活着」而不灭亡势力。
   插桩命中标记时把 $046C 写成 $FFFF，让紧接着的 `LDA $046C / BMI $D348`
   走游戏自己的「无继任者 → 势力灭亡」分支（置灭亡标志、清残留、城池变空白、清位图）。

钩点（两版都确认同构）
------
  L1  JP 文件 0x6A2C / CHT 0x6A1C   原字节 09 C0 00 99 00 08
  L2  JP 文件 0x6A88 / CHT 0x6A78   原字节 A9 4E 01
  L3  JP 文件 0xD2CD / CHT 0xD2C8   原字节 5A 22 A3 CB 01
插桩落 $18:C000 / $18:C200（避开 v8.9 在 $18:B430 的信息框插桩，两者间隔 512B）。基线：v8.9 成品。
"""
import hashlib
import os

BASE = r'D:/Game/SFC'
SHIM1_FILE = 0xC4000          # $18:C000
SHIM2_FILE = 0xC4200          # $18:C200
SHIM_BANK = 0x18

JOBS = [
    ('JP',  'Sangokushi1_Balance_v8.9.sfc',     'Sangokushi1_Balance_v9.2.sfc',
     0x6A2C, 0x6A88, 0xD2CD, False),
    ('CHT', 'Sangokushi1_CHT_Balance_v8.9.sfc', 'Sangokushi1_CHT_Balance_v9.2.sfc',
     0x6A1C, 0x6A78, 0xD2C8, True),
]

HOOK1_OLD = bytes.fromhex('09c000990008')
HOOK2_OLD = bytes.fromhex('a94e01')
HOOK3_OLD = bytes.fromhex('5a22a3cb01')

# ---- 自用暂存（$7E:1E60 起；v8.8 探针实测该区游戏从不写） ----
S_ID    = 0x7E1E60     # 受者 ID
S_F     = 0x7E1E62     # 势力号 f
S_W0    = 0x7E1E64     # 胜者记录 +0
S_W1    = 0x7E1E66     # 胜者记录 +1
S_MAGIC = 0x7E1E68     # 魔术字
S_PF    = 0x7E1E6A     # 玩家势力
S_CNT   = 0x7E1E6C     # 同势力在世人数
S_WOFF  = 0x7E1E6E     # 胜者记录偏移
T0      = 0x7E1E70
T1      = 0x7E1E72
S_MSG   = 0x7E1E74     # 本回合要弹的消息 ID（$014E 或 $0141）

MAGIC = 0xC0DE
MSG_KILL = 0x014E      # 原版：部队全灭
MSG_SURR = 0x0141      # 原版 $00:E5D4 降参路径的台词

EA12_CONT = 0xEA32     # 归顺/处死之后继续跑「兵力移交」的位置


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
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([op, 0])
        self.fix.append((off, target))

    def cj(self, cond, target, name=''):
        """条件成立 → JMP（可远）；不成立 → 跳过 JMP 继续"""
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

    # --- 指令 ---
    def lda_i(self, v):   self.emit('LDA #$%04X' % v, 0xA9, v & 0xFF, v >> 8)
    def lda_l(self, a):   self.emit('LDA $%06X' % a, 0xAF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def lda_lx(self, a):  self.emit('LDA $%06X,X' % a, 0xBF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_l(self, a):   self.emit('STA $%06X' % a, 0x8F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_lx(self, a):  self.emit('STA $%06X,X' % a, 0x9F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def adc_l(self, a):   self.emit('ADC $%06X' % a, 0x6F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_l(self, a):   self.emit('CMP $%06X' % a, 0xCF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def stz_l(self, a):
        # 65816 没有 STZ long：0x9C 是 STZ abs（3 字节），旧代码发 4 字节，
        # 多出的 bank 字节被 CPU 当操作码 -> 指令流跑飞（v9.2 第二次实机卡死的根因）。
        # 改用 PHA; LDA #$0000; STA long; PLA：全合法且保护 A。
        self.emit('PHA (保护A)', 0x48)
        self.lda_i(0)
        self.sta_l(a)
        self.emit('PLA (恢复A)', 0x68)
    def ldx_i(self, v):   self.emit('LDX #$%04X' % v, 0xA2, v & 0xFF, v >> 8)
    # 注意：65816 没有 LDX long/STX long。此前这里的 stx_l/ldx_l 用
    # 0x8E/0xAE + 3 字节地址生成了非法指令（真实 CPU 按 abs 只吃 2 字节），
    # 是 v9.2 实机卡死的根因。已改用 STA/LDA long + TAX 中转，见 build_stage1。
    def ldy_i(self, v):   self.emit('LDY #$%04X' % v, 0xA0, v & 0xFF, v >> 8)
    def cpx_i(self, v):   self.emit('CPX #$%04X' % v, 0xE0, v & 0xFF, v >> 8)
    def cpy_i(self, v):   self.emit('CPY #$%04X' % v, 0xC0, v & 0xFF, v >> 8)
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


def rec_off(a):
    """A（ID）→ A = 22*ID；T0/T1 当暂存"""
    a.sta_l(T0)
    a.op(0x0A)                  # ASL A → 2I
    a.sta_l(T1)
    a.op(0x0A, 0x0A)            # 8I
    a.op(0x18)                  # CLC
    a.adc_l(T1)                 # 10I
    a.op(0x18)
    a.adc_l(T0)                 # 11I
    a.op(0x0A)                  # 22I


def build_stage1():
    a = Asm(0xC000)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0x48, 0xDA, 0x5A)          # PHA; PHX; PHY

    # 默认消息 = 部队全灭（原版行为）
    a.lda_i(MSG_KILL)
    a.sta_l(S_MSG)
    a.stz_l(S_MAGIC)

    a.lda_l(0x7E0075)
    a.and_i(0x00FF)
    a.cj(0xF0, 'fail', 'BEQ fail (ID=0)')
    a.sta_l(S_ID)

    # f = 受者记录 +0 的低四位（Y 此刻就是记录偏移）
    a.op(0x98, 0xAA)                # TYA; TAX → X = 记录偏移
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(S_F)

    # ---- 在势力表里找他：$1DCC + 5f == ID ----
    a.ldy_i(0x0000)
    a.label('findf')
    a.op(0x98)                                        # TYA
    a.op(0x0A, 0x0A)                                  # 4Y
    a.sta_l(T0)
    a.op(0x98, 0x18)                                  # TYA; CLC
    a.adc_l(T0)                                       # 5Y
    a.op(0xAA)                                        # TAX
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(S_ID)
    a.br(0xF0, 'foundf', 'BEQ foundf')
    a.op(0xC8)                                        # INY
    a.cpy_i(0x000F)
    a.br(0x90, 'findf', 'BCC findf')
    a.j('fail', 'JMP fail (不是君主)')

    a.label('foundf')
    a.lda_lx(0x7E1DCB)
    a.and_i(0x0080)
    a.cj(0xD0, 'fail', 'BNE fail (已灭亡)')

    # ---- 不是我方势力 ----
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.sta_l(S_PF)
    a.cmp_l(S_F)
    a.cj(0xF0, 'fail', 'BEQ fail (是我方)')

    # ---- 胜者 = $03DE / $03E0 里不是他的那个 ----
    a.lda_l(0x7E03DE)
    a.and_i(0x7FFF)
    a.cmp_l(S_ID)
    a.br(0xF0, 'w1', 'BEQ w1')
    a.br(0x80, 'havew', 'BRA havew')
    a.label('w1')
    a.lda_l(0x7E03E0)
    a.and_i(0x7FFF)
    a.label('havew')
    a.cj(0xF0, 'fail', 'BEQ fail (对手空)')
    rec_off(a)
    a.op(0xAA)                                        # TAX
    # ★ 修复卡死：65816 无 STX long/LDX long。原 stx/ldx_l 用 0x8E/0xAE + 4 字节，
    #   真实 CPU 按 STX/LDX abs(3字节) 解码，多出的 bank 字节被当作下一条操作码 -> 跑飞。
    #   TAX 后 A==X，直接 STA long 保存；后面用 LDA long + TAX 恢复。
    a.sta_l(S_WOFF)                                   # A(=22*胜者ID) 存入 S_WOFF（合法 8F）
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(S_PF)
    a.cj(0xD0, 'fail', 'BNE fail (赢家非我方)')
    a.lda_lx(0x7E0800)
    a.and_i(0x00FF)                                   # 只取 +0 这个字节
    a.sta_l(S_W0)
    a.lda_l(S_WOFF)                                   # 合法 AF；A 随后被下面 LDA 覆盖
    a.op(0xAA)                                        # TAX：X = 胜者记录偏移
    a.lda_lx(0x7E0801)
    a.and_i(0x00FF)                                   # 只取 +1 这个字节
    a.sta_l(S_W1)

    # ---- 该势力在世人数必须正好 1（他本人）----
    a.stz_l(S_CNT)
    a.ldx_i(0x0000)
    a.label('cntlp')
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'cntnx', 'BNE cntnx')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(S_F)
    a.br(0xD0, 'cntnx', 'BNE cntnx')
    a.lda_l(S_CNT)
    a.op(0x1A)                                        # INC A
    a.sta_l(S_CNT)
    a.cmp_i(0x0002)
    a.cj(0xB0, 'fail', 'BCS fail (>=2 还有同伴)')
    a.label('cntnx')
    a.op(0x8A, 0x18, 0x69, 0x16, 0x00)                # TXA; CLC; ADC #$0016
    a.op(0xAA)                                        # TAX
    a.cpx_i(0x1356)                                   # 225*22
    a.br(0x90, 'cntlp', 'BCC cntlp')
    a.lda_l(S_CNT)
    a.cmp_i(0x0001)
    a.cj(0xD0, 'fail', 'BNE fail (人数不是 1)')

    # ================= 成立：归顺 =================
    a.lda_i(MSG_SURR)
    a.sta_l(S_MSG)

    a.lda_l(S_ID)
    rec_off(a)
    a.op(0xAA)                                        # TAX
    a.lda_l(S_W0)
    a.ora_i(0x0010)                                   # 照 $00:E628：胜者归属 | $10
    a.sta_lx(0x7E0800)
    a.lda_l(S_W1)                                     # +1 照抄胜者（落在他所在的城）
    a.sta_lx(0x7E0801)
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)                                   # 保留人德
    a.ora_i(0x0063)                                   # 忠诚 = 99
    a.sta_lx(0x7E0808)

    # ★ 第四次修复：清受者单挑槽的战死标记 bit15。
    #   $EA1A 的 `STA $03DE,X |= $8000` 在 hook 之前已把受者槽标记成战死，
    #   diag_slot 实测：正常时 $03E0=$0095(bit15=0)，归顺后 $03E0=$8095(bit15=1)，
    #   正是「头像先黑 + 不进名册」的元凶。原生归顺保持 bit15=0，这里补上。
    #   受者 ID 在 S_ID；槽0=$03DE、槽1=$03E0，按低15位匹配定位。
    a.lda_l(0x7E03DE)
    a.and_i(0x7FFF)
    a.cmp_l(S_ID)
    a.cj(0xD0, 'clr_s1', 'BNE clr_s1 (受者不在槽0)')
    a.lda_l(0x7E03DE)                                 # 受者在槽0 → 清 bit15
    a.and_i(0x7FFF)
    a.sta_l(0x7E03DE)
    a.br(0x80, 'clr_done', 'BRA clr_done')
    a.label('clr_s1')
    a.lda_l(0x7E03E0)                                 # 受者在槽1 → 清 bit15
    a.and_i(0x7FFF)
    a.sta_l(0x7E03E0)
    a.label('clr_done')

    a.lda_i(MAGIC)
    a.sta_l(S_MAGIC)

    # ★ 第三次修复：清 $4D，让调用者 $653B 的 `LDA $4D / BEQ $6542`
    #   跳过整个 $E5A4 全灭结算。原因：$E5A4 内部 $E628 会用 $046C（非真胜者，
    #   实测=32 而真胜者=33）覆盖上面写好的归顺，且 $E642 在 $4D>=8 时写
    #   $00C0 二次处死（用户观察「头像先黑」）。台词已由 hook② 在 $EA88 弹
    #   出 $0141（实测已弹降参台词），故无需 $E5A4。STZ abs $004D 在 REP #$30
    #   下清 $4D/$4E 两字节（$4D 是 16 位访问），位置在 PLP 之前、M=16。
    a.op(0x9C, 0x4D, 0x00)                            # STZ $004D
    a.op(0x7A, 0xFA, 0x68, 0x28)                      # PLY; PLX; PLA; PLP
    a.jml(0x00, EA12_CONT, 'JML $00:EA32 (继续兵力移交)')

    # ================= 不成立：照原样处死 =================
    a.label('fail')
    a.op(0x7A, 0xFA, 0x68)                            # PLY; PLX; PLA
    a.ora_i(0x00C0)                                   # 原 $EA2C
    a.sta_l(S_W0)
    a.op(0x98, 0xAA)                                  # TYA; TAX（X = 记录偏移）
    a.lda_l(S_W0)
    a.sta_lx(0x7E0800)                                # 原 $EA2F
    a.op(0x28)                                        # PLP
    a.jml(0x00, EA12_CONT, 'JML $00:EA32 (原路径)')

    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_stage2():
    a = Asm(0xC200)
    a.op(0x5A)                                        # PHY：复制原指令，留给 $D2D2 的 PLY
    a.op(0x08, 0xC2, 0x30)                            # PHP; REP #$30
    a.op(0x48, 0xDA)                                  # PHA; PHX
    a.emit('JSL $01:CBA3 (原指令 找继任)', 0x22, 0xA3, 0xCB, 0x01)

    a.lda_l(S_MAGIC)
    a.cmp_i(MAGIC)
    a.cj(0xD0, 's2end', 'BNE s2end (无标记)')
    a.lda_l(0x7E0450)
    a.and_i(0x00FF)
    a.cmp_l(S_F)
    a.cj(0xD0, 's2end', 'BNE s2end (势力不符)')
    a.sta_l(T0)
    a.op(0x0A, 0x0A, 0x18)
    a.adc_l(T0)                                       # 5f
    a.op(0xAA)
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(S_ID)
    a.cj(0xD0, 's2end', 'BNE s2end (君主不符)')

    # 强制「无继任者」→ 游戏自己的势力灭亡分支（$D348）
    a.lda_i(0xFFFF)
    a.sta_l(0x7E046C)
    a.stz_l(S_MAGIC)

    a.label('s2end')
    a.op(0xFA, 0x68, 0x28, 0x6B)                      # PLX; PLA; PLP; RTL
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_hooks():
    h1 = bytes([0x5C, 0x00, 0xC0, SHIM_BANK, 0xEA, 0xEA])   # JML $18:C000 + NOP NOP
    h2 = bytes([0xAD, 0x74, 0x1E])                           # LDA $1E74
    h3 = bytes([0x22, 0x00, 0xC2, SHIM_BANK, 0xEA])          # JSL $18:C200 + NOP
    return h1, h2, h3


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    s1, l1, _ = build_stage1()
    s2, l2, _ = build_stage2()
    print('stage1 %d 字节   stage2 %d 字节' % (len(s1), len(s2)))
    for tag, l in (('S1', l1), ('S2', l2)):
        print('--- %s ---' % tag)
        for off, name, hx in l:
            print('  %04X  %-36s %s' % (off, name, hx))

    for tag, base_name, out_name, o1, o2, o3, is_cht in JOBS:
        rom = bytearray(open(os.path.join(BASE, base_name), 'rb').read())
        print('\n===== %s  基线 %s =====' % (tag, base_name))
        c1 = bytes(rom[o1:o1 + 6]); c2 = bytes(rom[o2:o2 + 3]); c3 = bytes(rom[o3:o3 + 5])
        assert c1 == HOOK1_OLD, 'L1 %06X 期望 %s 实际 %s' % (o1, HOOK1_OLD.hex(' '), c1.hex(' '))
        assert c2 == HOOK2_OLD, 'L2 %06X 期望 %s 实际 %s' % (o2, HOOK2_OLD.hex(' '), c2.hex(' '))
        assert c3 == HOOK3_OLD, 'L3 %06X 期望 %s 实际 %s' % (o3, HOOK3_OLD.hex(' '), c3.hex(' '))
        h1, h2, h3 = build_hooks()
        rom[o1:o1 + 6] = h1
        rom[o2:o2 + 3] = h2
        rom[o3:o3 + 5] = h3
        print('  L1 %06X  %s -> %s' % (o1, c1.hex(' '), h1.hex(' ')))
        print('  L2 %06X  %s -> %s' % (o2, c2.hex(' '), h2.hex(' ')))
        print('  L3 %06X  %s -> %s' % (o3, c3.hex(' '), h3.hex(' ')))
        assert all(x == 0xFF for x in rom[SHIM1_FILE:SHIM1_FILE + len(s1)]), '插桩1 区不是空白'
        assert all(x == 0xFF for x in rom[SHIM2_FILE:SHIM2_FILE + len(s2)]), '插桩2 区不是空白'
        rom[SHIM1_FILE:SHIM1_FILE + len(s1)] = s1
        rom[SHIM2_FILE:SHIM2_FILE + len(s2)] = s2
        print('  插桩1 文件 %06X ($18:C000) %d 字节' % (SHIM1_FILE, len(s1)))
        print('  插桩2 文件 %06X ($18:C200) %d 字节' % (SHIM2_FILE, len(s2)))

        rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
        s = (sum(rom) + 0x1FE) & 0xFFFF
        c = s ^ 0xFFFF
        rom[0x7FDC] = s & 0xFF
        rom[0x7FDD] = s >> 8
        rom[0x7FDE] = c & 0xFF
        rom[0x7FDF] = c >> 8

        dst = os.path.join(BASE, out_name)
        open(dst, 'wb').write(rom)
        d = open(dst, 'rb').read()
        orig_name = ('横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc' if is_cht
                     else 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc')
        orig = open(os.path.join(BASE, orig_name), 'rb').read()
        segs, i = [], 0
        while i < len(d):
            if orig[i] != d[i]:
                j = i
                while j < len(d) and orig[j] != d[j]:
                    j += 1
                segs.append((i, j)); i = j
            else:
                i += 1
        print('  checksum 0x%04X  complement 0x%04X' % (s, c))
        print('  与原版差 %d 段 / %d 字节' % (len(segs), sum(j - i for i, j in segs)))
        print('  ROM MD5 %s' % hashlib.md5(d).hexdigest())
        ips = bytearray(b'PATCH')
        for i, j in segs:
            ips += ips_record(i, d[i:j])
        ips += b'EOF'
        ips_name = ('cht_balance_v9.2.ips' if is_cht else 'jp_balance_v9.2.ips')
        ips_path = os.path.join('..', 'patches', 'balance', ips_name)
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
