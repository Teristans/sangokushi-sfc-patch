#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v9.1：单挑中「敌方君主且其势力只剩他一人」→ 战死改为归顺我方（两段式）。

v9.0 为什么卡死
--------------
v9.0 把改写放在 $00:EA37——那是单挑里「部队被打光、刚写完 $C0」之后、战果结算的
**中途**。紧接着的 $EA3C 还要按「他已经死了」把兵力/士气并给对手，再由 $E522 的
调用者 `JMP $E5A4` 继续做全灭结算。在结算途中把记录改活，后续记账的前提被抽掉，
实测就是体力归零后画面定住。

v9.1 两段式
-----------
① 战斗中只写标记，零状态改动：
   $00:EA37（`B9 14 08 85 91`，5 字节）→ `JSL $18:B500` + NOP
   五条件全满足时，把「受者 ID / 势力 f / 胜者 +0 / 胜者 +1 / 魔术字」写进
   $7E:1E60~$1E69，不碰任何游戏数据。
   条件：他是某势力君主 / 势力未灭亡 / 不是我方 / 打赢他的是我方武将 /
         记录表里该势力在世人数为 0（他已被置 $C0，故不含自己）。

② 势力进「继任检查」时再改写：
   $01:D2CD（`5A 22 A3 CB 01` = PHY + JSL 找继任）→ `JSL $18:B600` + NOP
   该处实测每回合对每个势力扫一遍（日志里 $D29D 连扫 $0450=14..0）。
   标记命中时改写：+0 = 胜者 +0 | $10、+1 = 胜者 +1、+8（忠诚）= 99，
   然后原样返回 —— 紧接着的 `LDA $046C / BMI $D348` 是游戏自己的
   「无继任者 → 势力灭亡」分支，会照常置灭亡标志、清残留武将、把该势力的城
   变空白、清势力位图。此时他已经是 我方武将，灭亡流程按势力清人不会碰到他。

   栈的处理：被替换的 5 字节里含那条 PHY，而 $D2D2 的 PLY 仍然存在，
   所以插桩里先自己压一次 Y（值不变），离开时留着这 2 字节，让原始 PLY 弹走。

钩点（两版都确认同构）
------
  stage1  JP 文件 0x6A37 / CHT 0x6A27   原字节 B9 14 08 85 91
  stage2  JP 文件 0xD2CD / CHT 0xD2C8   原字节 5A 22 A3 CB 01
插桩落 $18:B500（stage1）/ $18:B600（stage2）。基线：v8.9 成品。
"""
import hashlib
import os

BASE = r'D:/Games/SFC'
SHIM1_FILE = 0xC3500          # $18:B500
SHIM2_FILE = 0xC3600          # $18:B600
SHIM_BANK = 0x18

JOBS = [
    ('JP',  'Sangokushi1_Balance_v8.9.sfc',     'Sangokushi1_Balance_v9.1.sfc',
     0x6A37, 0xD2CD, False),
    ('CHT', 'Sangokushi1_CHT_Balance_v8.9.sfc', 'Sangokushi1_CHT_Balance_v9.1.sfc',
     0x6A27, 0xD2C8, True),
]

HOOK1_OLD = bytes.fromhex('b914088591')
HOOK2_OLD = bytes.fromhex('5a22a3cb01')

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

MAGIC = 0xC0DE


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

    def br(self, op, target, name):
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([op, 0])
        self.fix.append((off, target))

    def cj(self, cond, target, name):
        """条件成立 → JMP（可远）；不成立 → 跳过 JMP 继续"""
        inv = {0xF0: 0xD0, 0xD0: 0xF0, 0x90: 0xB0, 0xB0: 0x90}[cond]
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([inv, 0x03, 0x4C, 0, 0])
        self.jfix.append((off + 3, target))

    def j(self, target, name):
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([0x4C, 0, 0])
        self.jfix.append((off + 1, target))

    # --- 指令 ---
    def lda_i(self, v):   self.emit('LDA #$%04X' % v, 0xA9, v & 0xFF, v >> 8)
    def lda_l(self, a):   self.emit('LDA $%06X' % a, 0xAF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def lda_lx(self, a):  self.emit('LDA $%06X,X' % a, 0xBF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_l(self, a):   self.emit('STA $%06X' % a, 0x8F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_lx(self, a):  self.emit('STA $%06X,X' % a, 0x9F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def adc_l(self, a):   self.emit('ADC $%06X' % a, 0x6F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_l(self, a):   self.emit('CMP $%06X' % a, 0xCF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def stz_l(self, a):   self.emit('STZ $%06X' % a, 0x9C, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldx_i(self, v):   self.emit('LDX #$%04X' % v, 0xA2, v & 0xFF, v >> 8)
    def ldx_l(self, a):   self.emit('LDX $%06X' % a, 0xAE, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def stx_l(self, a):   self.emit('STX $%06X' % a, 0x8E, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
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
    a = Asm(0xB500)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0x48, 0xDA, 0x5A)          # PHA; PHX; PHY

    a.stz_l(S_MAGIC)                                   # 先清旧标记
    a.lda_l(0x7E0075)
    a.and_i(0x00FF)
    a.cj(0xF0, 's1end', 'BEQ s1end (ID=0)')
    a.sta_l(S_ID)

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
    a.j('s1end', 'JMP s1end')

    a.label('foundf')
    a.lda_lx(0x7E1DCB)
    a.and_i(0x0080)
    a.cj(0xD0, 's1end', 'BNE s1end (已灭亡)')
    a.op(0x8A)                                        # TXA → 5f
    a.sta_l(T0)
    a.stz_l(S_F)
    a.label('divf')
    a.lda_l(S_F)
    a.op(0x1A)
    a.sta_l(S_F)
    a.lda_l(T0)
    a.op(0x38, 0xE9, 0x05, 0x00)                      # SEC; SBC #$0005
    a.sta_l(T0)
    a.br(0xB0, 'divf', 'BCS divf')
    a.lda_l(S_F)
    a.op(0x3A)
    a.sta_l(S_F)                                      # f = 5f/5

    # ---- 不是我方势力 ----
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.sta_l(S_PF)
    a.cmp_l(S_F)
    a.cj(0xF0, 's1end', 'BEQ s1end (是我方)')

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
    a.cj(0xF0, 's1end', 'BEQ s1end (对手空)')
    rec_off(a)
    a.op(0xAA)                                        # TAX
    a.stx_l(S_WOFF)
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(S_PF)
    a.cj(0xD0, 's1end', 'BNE s1end (赢家非我方)')
    a.lda_lx(0x7E0800)
    a.and_i(0x00FF)                                   # 只取 +0 这个字节
    a.sta_l(S_W0)
    a.ldx_l(S_WOFF)
    a.lda_lx(0x7E0801)
    a.and_i(0x00FF)                                   # 只取 +1 这个字节
    a.sta_l(S_W1)

    # ---- 该势力在世人数 ----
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
    a.op(0x1A)
    a.sta_l(S_CNT)
    a.br(0x80, 'cntck', 'BRA cntck')                  # 有一个就够
    a.label('cntnx')
    a.op(0x8A, 0x18, 0x69, 0x16, 0x00)                # TXA; CLC; ADC #$0016
    a.op(0xAA)                                        # TAX
    a.cpx_i(0x1340)
    a.br(0x90, 'cntlp', 'BCC cntlp')
    a.label('cntck')
    a.lda_l(S_CNT)
    a.cj(0xD0, 's1end', 'BNE s1end (还有同伴)')

    a.lda_i(MAGIC)
    a.sta_l(S_MAGIC)

    a.label('s1end')
    a.op(0x7A, 0xFA, 0x68, 0x28)                      # PLY; PLX; PLA; PLP
    a.emit('LDA $0814,Y (还原)', 0xB9, 0x14, 0x08)
    a.emit('STA $91 (还原)', 0x85, 0x91)
    a.op(0x6B)                                        # RTL
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_stage2():
    a = Asm(0xB600)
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

    a.lda_l(S_ID)
    rec_off(a)
    a.op(0xAA)                                        # TAX
    a.lda_l(S_W0)
    a.ora_i(0x0010)
    a.sta_lx(0x7E0800)
    a.lda_l(S_W1)
    a.sta_lx(0x7E0801)
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)                                   # 保留人德
    a.ora_i(0x0063)                                   # 忠诚 = 99
    a.sta_lx(0x7E0808)
    a.stz_l(S_MAGIC)

    a.label('s2end')
    a.op(0xFA, 0x68, 0x28, 0x6B)                      # PLX; PLA; PLP; RTL
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_hooks():
    h1 = bytes([0x22, 0x00, 0xB5, SHIM_BANK, 0xEA])
    h2 = bytes([0x22, 0x00, 0xB6, SHIM_BANK, 0xEA])
    return h1, h2


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    s1, l1, lab1 = build_stage1()
    s2, l2, lab2 = build_stage2()
    print('stage1 %d 字节   stage2 %d 字节' % (len(s1), len(s2)))
    for tag, l in (('S1', l1), ('S2', l2)):
        print('--- %s ---' % tag)
        for off, name, hx in l:
            print('  %04X  %-34s %s' % (off, name, hx))

    for tag, base_name, out_name, o1, o2, is_cht in JOBS:
        rom = bytearray(open(os.path.join(BASE, base_name), 'rb').read())
        print('\n===== %s  基线 %s =====' % (tag, base_name))
        c1 = bytes(rom[o1:o1 + 5]); c2 = bytes(rom[o2:o2 + 5])
        assert c1 == HOOK1_OLD, 'stage1 %06X 期望 %s 实际 %s' % (o1, HOOK1_OLD.hex(' '), c1.hex(' '))
        assert c2 == HOOK2_OLD, 'stage2 %06X 期望 %s 实际 %s' % (o2, HOOK2_OLD.hex(' '), c2.hex(' '))
        h1, h2 = build_hooks()
        rom[o1:o1 + 5] = h1
        rom[o2:o2 + 5] = h2
        print('  stage1 %06X  %s -> %s' % (o1, c1.hex(' '), h1.hex(' ')))
        print('  stage2 %06X  %s -> %s' % (o2, c2.hex(' '), h2.hex(' ')))
        assert all(x == 0xFF for x in rom[SHIM1_FILE:SHIM1_FILE + len(s1)]), '插桩1 区不是空白'
        assert all(x == 0xFF for x in rom[SHIM2_FILE:SHIM2_FILE + len(s2)]), '插桩2 区不是空白'
        rom[SHIM1_FILE:SHIM1_FILE + len(s1)] = s1
        rom[SHIM2_FILE:SHIM2_FILE + len(s2)] = s2
        print('  插桩1 文件 %06X ($18:B500) %d 字节' % (SHIM1_FILE, len(s1)))
        print('  插桩2 文件 %06X ($18:B600) %d 字节' % (SHIM2_FILE, len(s2)))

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
        ips_name = ('cht_balance_v9.1.ips' if is_cht else 'jp_balance_v9.1.ips')
        ips_path = os.path.join('..', 'patches', 'balance', ips_name)
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
