#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v9.0：单挑中「敌方君主且其势力只剩他一人」→ 不战死，改为投降归顺我方。

为什么钩这里
------------
实测（watch_kill.lua）已确认：单挑里部队被打光时走
    00:EA12  LDA $03DE,X / STA $75 ... JSR $FF1C / TAY
             LDA $0800,Y / AND #$FF00 / ORA #$00C0 / STA $0800,Y   ← 无条件把 +0 写成 $C0
也就是「战死」= 这一句。它后面紧接着（EA32 起）是战果结算：
把该部队的 +$12/+$14 并给对手，再弹消息 $014E。

钩点选在 EA37（`B9 14 08 85 91`，5 字节，够放一条 JSL+NOP），
此时死亡位已经写好、EA32 那条 `LDA $0812,Y / STA $8F` 也已经执行过，
所以游戏流程完全不变 —— 我们只把「已经死掉的那条记录」改成我方武将。

判定（全部满足才改，否则一个字节都不动）
----------------------------------------
  ① $75（刚死的人）能在势力表里找到：$1DCC + 5f == $75  → 他是某势力君主
  ② 该势力标志 $1DCB + 5f 的 bit7 == 0               → 势力还活着
  ③ f != $0448（玩家势力）
  ④ 对手 $03DE 的另一槽（$03DE / $03E0 里不是他的那个）的 +0 低四位 == $0448
     → 打赢他的确实是我方武将
  ⑤ 记录表里 +0 属于势力 f 且还活着的条目数 == 0
     （他已经变成 $C0，自己的势力号也没了，所以不用排除他本人）
     → 该势力在世的只剩他一个

改写内容（照抄游戏自己的归顺写法 $E628）
----------------------------------------
  +0 = 胜者 +0 | $10      （势力/旗标随胜者，落在同一城）
  +1 = 胜者 +1
  +8（忠诚）= 99          （否则下次「俘虏处置」$D590 还会把他当君主直接处死）
  势力表：标志 |= $80（灭亡）、君主 = $FF、副君主 = $FF
  城表：原本归该势力的城全部划给玩家（低字节=玩家势力，高字节=0）
  $1DCE 每 5 字节的 15 位「势力存在」位图：清掉 bit f（同 $D3B1 做法）

基线：v8.9 成品。插桩落 $18:B500（文件 0xC3500，v8.9 插桩在 $18:B430，不冲突）。
"""
import hashlib
import os

BASE = r'D:/Games/SFC'
SHIM_FILE = 0xC3500          # $18:B500 空白区
SHIM_BANK = 0x18

JOBS = [
    ('JP',  'Sangokushi1_Balance_v8.9.sfc',     'Sangokushi1_Balance_v9.0.sfc',
     0x6A37, False),
    ('CHT', 'Sangokushi1_CHT_Balance_v8.9.sfc', 'Sangokushi1_CHT_Balance_v9.0.sfc',
     0x6A27, True),
]

HOOK_OLD = bytes.fromhex('b9140885 91'.replace(' ', ''))   # B9 14 08 85 91

# ---- 自用暂存（$7E:1E60 起；v8.8 探针实测该区游戏从不写） ----
S_ID     = 0x7E1E60     # 受者 ID
S_F      = 0x7E1E62     # 势力号 f
S_CNT    = 0x7E1E64     # 同势力在世人数
S_WINOFF = 0x7E1E66     # 胜者记录偏移
S_VICOFF = 0x7E1E68     # 受者记录偏移
S_MASK   = 0x7E1E6A     # 势力位图掩码
S_T0     = 0x7E1E70     # 临时
S_T1     = 0x7E1E72     # 临时
S_T2     = 0x7E1E74     # 临时
S_PF     = 0x7E1E76     # 玩家势力


class Asm:
    BASE = 0xB500            # $18:B500

    def __init__(self):
        self.b = bytearray()
        self.lab = {}
        self.fix = []
        self.jfix = []
        self.lst = []

    def emit(self, name, *bs):
        off = len(self.b)
        self.b += bytes(bs)
        self.lst.append((off, name, ' '.join('%02X' % x for x in bs[0:5])))
        return off

    def label(self, n):
        self.lab[n] = len(self.b)

    def br(self, op, target, name):
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([op, 0])
        self.fix.append((off, target))

    def cj(self, cond, target, name):
        """远条件跳转：条件成立时走 JMP，不成立时跳过 JMP 继续"""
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

    # --- 常用 ---
    def lda_i(self, v):      self.emit('LDA #$%04X' % v, 0xA9, v & 0xFF, v >> 8)
    def lda_l(self, a):      self.emit('LDA $%06X' % a, 0xAF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def lda_lx(self, a):     self.emit('LDA $%06X,X' % a, 0xBF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_l(self, a):      self.emit('STA $%06X' % a, 0x8F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_lx(self, a):     self.emit('STA $%06X,X' % a, 0x9F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def adc_l(self, a):      self.emit('ADC $%06X' % a, 0x6F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def and_l(self, a):      self.emit('AND $%06X' % a, 0x2F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def and_lx(self, a):     self.emit('AND $%06X,X' % a, 0x3F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ora_l(self, a):      self.emit('ORA $%06X' % a, 0x0F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_l(self, a):      self.emit('CMP $%06X' % a, 0xCF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_lx(self, a):     self.emit('CMP $%06X,X' % a, 0xDF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def stz_l(self, a):      self.emit('STZ $%06X' % a, 0x9C, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldx_l(self, a):      self.emit('LDX $%06X' % a, 0xAE, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldy_l(self, a):      self.emit('LDY $%06X' % a, 0xAC, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def stx_l(self, a):      self.emit('STX $%06X' % a, 0x8E, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldx_i(self, v):      self.emit('LDX #$%04X' % v, 0xA2, v & 0xFF, v >> 8)
    def ldy_i(self, v):      self.emit('LDY #$%04X' % v, 0xA0, v & 0xFF, v >> 8)
    def cpx_i(self, v):      self.emit('CPX #$%04X' % v, 0xE0, v & 0xFF, v >> 8)
    def cpy_i(self, v):      self.emit('CPY #$%04X' % v, 0xC0, v & 0xFF, v >> 8)
    def cmp_i(self, v):      self.emit('CMP #$%04X' % v, 0xC9, v & 0xFF, v >> 8)
    def and_i(self, v):      self.emit('AND #$%04X' % v, 0x29, v & 0xFF, v >> 8)
    def ora_i(self, v):      self.emit('ORA #$%04X' % v, 0x09, v & 0xFF, v >> 8)
    def op(self, name, *bs): self.emit(name, *bs)

    def resolve(self):
        for off, target in self.fix:
            d = self.lab[target] - (off + 2)
            assert -128 <= d <= 127, (off, target, d)
            self.b[off + 1] = d & 0xFF
        for pos, target in self.jfix:
            addr = self.BASE + self.lab[target]
            self.b[pos] = addr & 0xFF
            self.b[pos + 1] = addr >> 8


def build_shim():
    a = Asm()
    a.op('PHP', 0x08)
    a.op('REP #$30', 0xC2, 0x30)
    a.op('PHA', 0x48)
    a.op('PHX', 0xDA)
    a.op('PHY', 0x5A)

    # ---- 受者 ID 与记录偏移 ----
    a.lda_l(0x7E0075)
    a.and_i(0x00FF)
    a.cj(0xF0, 'end', 'BEQ end')                    # ID 0 → 不管
    a.sta_l(S_ID)
    a.sta_l(S_T0)                                    # I
    a.op('ASL A', 0x0A)                              # 2I
    a.sta_l(S_T1)
    a.op('ASL A', 0x0A)                              # 4I
    a.op('ASL A', 0x0A)                              # 8I
    a.op('CLC', 0x18)
    a.adc_l(S_T1)                                    # 10I
    a.op('CLC', 0x18)
    a.adc_l(S_T0)                                    # 11I
    a.op('ASL A', 0x0A)                              # 22I
    a.op('TAX', 0xAA)
    a.stx_l(S_VICOFF)

    # ---- 在势力表里找他：$1DCC+5f == ID ----
    a.ldy_i(0x0000)
    a.label('findf')
    a.op('TYA', 0x98)
    a.sta_l(S_T2)
    a.op('ASL A', 0x0A)                              # 4f
    a.op('ASL A', 0x0A)
    a.op('CLC', 0x18)
    a.adc_l(S_T2)                                    # 5f
    a.op('TAX', 0xAA)
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(S_ID)
    a.br(0xF0, 'foundf', 'BEQ foundf')
    a.op('INY', 0xC8)
    a.cpy_i(0x000F)
    a.br(0x90, 'findf', 'BCC findf')
    a.j('end', 'BRA end')

    a.label('foundf')
    a.stx_l(S_F)                                     # 暂时存 5f
    a.lda_lx(0x7E1DCB)
    a.and_i(0x0080)
    a.cj(0xD0, 'end', 'BNE end')                     # 已灭亡 → 不管
    # f = X/5 → 用循环算（X 此时 = 5f）
    a.op('TXA', 0x8A)
    a.sta_l(S_T0)
    a.stz_l(S_F)
    a.label('divf')
    a.lda_l(S_F)
    a.op('INC A', 0x1A)
    a.sta_l(S_F)
    a.lda_l(S_T0)
    a.op('SEC', 0x38)
    a.op('SBC #$0005', 0xE9, 0x05, 0x00)
    a.sta_l(S_T0)
    a.br(0xB0, 'divf', 'BCS divf')                   # 直到借位
    # 修正：最后一次多减了 5 且 f 多加了 1
    a.lda_l(S_F)
    a.op('DEC A', 0x3A)
    a.sta_l(S_F)

    # ---- f != 玩家势力 ----
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.sta_l(S_PF)
    a.cmp_l(S_F)
    a.cj(0xF0, 'end', 'BEQ end')

    # ---- 胜者：$03DE / $03E0 里不是他的那个 ----
    a.lda_l(0x7E03DE)
    a.and_i(0x7FFF)
    a.cmp_l(S_ID)
    a.br(0xF0, 'w1', 'BEQ w1')
    a.br(0x80, 'havew', 'BRA havew')
    a.label('w1')
    a.lda_l(0x7E03E0)
    a.and_i(0x7FFF)
    a.label('havew')
    a.cj(0xF0, 'end', 'BEQ end')                     # 对手为空 → 不管
    a.sta_l(S_T0)
    a.op('ASL A', 0x0A)
    a.sta_l(S_T1)
    a.op('ASL A', 0x0A)
    a.op('ASL A', 0x0A)
    a.op('CLC', 0x18)
    a.adc_l(S_T1)
    a.op('CLC', 0x18)
    a.adc_l(S_T0)
    a.op('ASL A', 0x0A)
    a.op('TAX', 0xAA)
    a.stx_l(S_WINOFF)
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(S_PF)
    a.cj(0xD0, 'end', 'BNE end')                     # 打赢他的不是我方 → 不管

    # ---- 数一数该势力还有几个在世 ----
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
    a.op('INC A', 0x1A)
    a.sta_l(S_CNT)
    a.br(0x80, 'cntck', 'BRA cntck')
    a.label('cntnx')
    a.op('TXA', 0x8A)
    a.op('CLC', 0x18)
    a.op('ADC #$0016', 0x69, 0x16, 0x00)
    a.op('TAX', 0xAA)
    a.cpx_i(0x1340)
    a.br(0x90, 'cntlp', 'BCC cntlp')
    a.label('cntck')
    a.lda_l(S_CNT)
    a.cj(0xD0, 'end', 'BNE end')                     # 还有同伴 → 不管

    # ---- 归顺：+0 = 胜者+0|$10，+1 = 胜者+1，忠诚 = 99 ----
    a.ldx_l(S_WINOFF)
    a.lda_lx(0x7E0800)
    a.ora_i(0x0010)
    a.ldx_l(S_VICOFF)
    a.sta_lx(0x7E0800)
    a.ldx_l(S_WINOFF)
    a.lda_lx(0x7E0801)
    a.ldx_l(S_VICOFF)
    a.sta_lx(0x7E0801)
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)                                  # 保留人德
    a.ora_i(0x0063)                                  # 忠诚 = 99
    a.sta_lx(0x7E0808)

    # ---- 势力表：灭亡标志 / 君主 / 副君主 ----
    a.lda_l(S_F)
    a.sta_l(S_T2)
    a.op('ASL A', 0x0A)
    a.op('ASL A', 0x0A)
    a.op('CLC', 0x18)
    a.adc_l(S_T2)                                    # 5f
    a.op('TAX', 0xAA)
    a.lda_lx(0x7E1DCB)
    a.ora_i(0x0080)
    a.sta_lx(0x7E1DCB)
    a.op('SEP #$20', 0xE2, 0x20)
    a.op('LDA #$FF', 0xA9, 0xFF)
    a.sta_lx(0x7E1DCC)
    a.sta_lx(0x7E1DCD)
    a.op('REP #$20', 0xC2, 0x20)

    # ---- 城表：该势力的城划给玩家 ----
    a.ldx_i(0x0000)
    a.label('citylp')
    a.lda_lx(0x7E1B41)
    a.and_i(0x00FF)
    a.cmp_l(S_F)
    a.br(0xD0, 'citynx', 'BNE citynx')
    a.lda_l(S_PF)
    a.sta_lx(0x7E1B41)
    a.label('citynx')
    a.op('TXA', 0x8A)
    a.op('CLC', 0x18)
    a.op('ADC #$0015', 0x69, 0x15, 0x00)
    a.op('TAX', 0xAA)
    a.cpx_i(0x028B)
    a.br(0x90, 'citylp', 'BCC citylp')

    # ---- 15 位「势力存在」位图：清 bit f ----
    a.lda_i(0xFFFF)
    a.op('CLC', 0x18)
    a.ldy_l(S_F)
    a.op('INY', 0xC8)
    a.label('msklp')
    a.op('ROL A', 0x2A)
    a.op('DEY', 0x88)
    a.br(0xD0, 'msklp', 'BNE msklp')
    a.sta_l(S_MASK)
    a.ldx_i(0x0000)
    a.label('bitlp')
    a.lda_lx(0x7E1DCE)
    a.and_l(S_MASK)
    a.sta_lx(0x7E1DCE)
    a.op('TXA', 0x8A)
    a.op('CLC', 0x18)
    a.op('ADC #$0005', 0x69, 0x05, 0x00)
    a.op('TAX', 0xAA)
    a.cpx_i(0x004B)
    a.br(0x90, 'bitlp', 'BCC bitlp')

    a.label('end')
    a.op('PLY', 0x7A)
    a.op('PLX', 0xFA)
    a.op('PLA', 0x68)
    a.op('PLP', 0x28)
    a.emit('LDA $0814,Y  (还原)', 0xB9, 0x14, 0x08)
    a.sta_l(0x7E0091)
    a.op('RTL', 0x6B)

    a.resolve()
    return bytes(a.b), a.lst, a.lab, a.fix


def build_hook(shim_addr):
    b = bytes([0x22, shim_addr & 0xFF, shim_addr >> 8, SHIM_BANK, 0xEA])
    assert len(b) == 5
    return b


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    shim, lst, lab, _ = build_shim()
    print('插桩 %d 字节' % len(shim))
    for off, name, hx in lst:
        print('  %04X  %-24s %s' % (off, name, hx))
    print('\n标签: ' + ', '.join('%s=%04X' % (k, v) for k, v in lab.items()))

    for tag, base_name, out_name, hook_off, is_cht in JOBS:
        src = os.path.join(BASE, base_name)
        rom = bytearray(open(src, 'rb').read())
        print('\n===== %s  基线 %s =====' % (tag, base_name))

        cur = bytes(rom[hook_off:hook_off + 5])
        assert cur == HOOK_OLD, '%06X 期望 %s 实际 %s' % (hook_off, HOOK_OLD.hex(' '), cur.hex(' '))
        hook = build_hook(0xB500)
        rom[hook_off:hook_off + 5] = hook
        print('  钩点 %06X  %s -> %s' % (hook_off, cur.hex(' '), hook.hex(' ')))

        assert all(x == 0xFF for x in rom[SHIM_FILE:SHIM_FILE + len(shim)]), '插桩区不是空白'
        rom[SHIM_FILE:SHIM_FILE + len(shim)] = shim
        print('  插桩 文件 %06X ($18:B500)  %d 字节' % (SHIM_FILE, len(shim)))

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
                segs.append((i, j))
                i = j
            else:
                i += 1
        print('  checksum 0x%04X  complement 0x%04X' % (s, c))
        print('  与原版差 %d 段 / %d 字节' % (len(segs), sum(j - i for i, j in segs)))
        print('  ROM MD5 %s' % hashlib.md5(d).hexdigest())

        ips = bytearray(b'PATCH')
        for i, j in segs:
            ips += ips_record(i, d[i:j])
        ips += b'EOF'
        ips_name = ('cht_balance_v9.0.ips' if is_cht else 'jp_balance_v9.0.ips')
        ips_path = os.path.join('..', 'patches', 'balance', ips_name)
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
