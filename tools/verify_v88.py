# -*- coding: utf-8 -*-
"""迷你 65816 解释器：只跑本补丁用到的指令子集，验证插桩的真实副作用。

验证目标
--------
1) 画面板 shim（JSL 进入）：标记 == $0D 时 $0750/$0752 = 兵法字形、D9FD 收到
   A=$0806[Y]、X=$0054；标记为其它值时走政治字形与 $0807。RTL 必须回到
   钩子后 6 个 NOP 的末尾。
2) 入口 shim（JML 进入）：$1E60 写成窗口号、A 原样归还、$2140 = $09，
   并 JML 回「入口+5」的 bank0 地址。
"""
import sys

ROM = open(sys.argv[1] if len(sys.argv) > 1 else
           r'D:/Games/SFC/Sangokushi1_Balance_v8.8.sfc', 'rb').read()
WRAM = bytearray(0x20000)          # $00:0000-$00:FFFF + 少量余量


def rom_byte(bank, addr):
    if bank == 0x00 and addr >= 0x8000:
        return ROM[addr - 0x8000]
    if bank == 0x18 and addr >= 0x8000:
        return ROM[0xC0000 + (addr - 0x8000)]
    if bank == 0x01 and addr >= 0x8000:
        return ROM[0x8000 + (addr - 0x8000)]
    raise RuntimeError('取指越界 bank=%02X addr=%04X' % (bank, addr))


class CPU:
    def __init__(self, bank, pc, a=0, x=0, y=0, m16=True, x16=True, dbr=0):
        self.bank, self.pc = bank, pc
        self.a, self.x, self.y = a, x, y
        self.m16, self.x16 = m16, x16
        self.dbr = dbr
        self.sp = 0x01FF
        self.calls = []           # 记录 JSL 目标的调用
        self.trace = []
        self.zf = False
        self.cf = False

    # --- 内存 ---
    def rb(self, bank, addr):
        if bank == 0:
            return WRAM[addr]
        return rom_byte(bank, addr)

    def wb(self, bank, addr, v):
        assert bank == 0, '写非 WRAM bank %02X' % bank
        WRAM[addr] = v & 0xFF

    def rd16(self, bank, addr):
        return self.rb(bank, addr) | (self.rb(bank, addr + 1) << 8)

    def wr16(self, bank, addr, v):
        self.wb(bank, addr, v & 0xFF)
        self.wb(bank, addr + 1, (v >> 8) & 0xFF)

    def fetch(self):
        b = rom_byte(self.bank, self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return b

    def f16(self):
        lo = self.fetch()
        return lo | (self.fetch() << 8)

    def push(self, v, wide):
        if wide:
            self.wb(0, self.sp, (v >> 8) & 0xFF); self.sp -= 1
        self.wb(0, self.sp, v & 0xFF); self.sp -= 1

    def pop(self, wide):
        # 65816 的 SP 指向下一个空位：先加再读
        self.sp = (self.sp + 1) & 0xFFFF
        v = self.rb(0, self.sp)
        if wide:
            self.sp = (self.sp + 1) & 0xFFFF
            v |= self.rb(0, self.sp) << 8
        return v

    def run(self, limit=4000):
        for _ in range(limit):
            p = self.pc
            op = self.fetch()
            self.trace.append('%02X:%04X %02X' % (self.bank, p, op))
            if op == 0x08:                       # PHP
                self.push(0x30, False)
            elif op == 0x28:                     # PLP
                self.pop(False)
            elif op == 0xC2:                     # REP
                v = self.fetch()
                if v & 0x20: self.m16 = True
                if v & 0x10: self.x16 = True
            elif op == 0xE2:                     # SEP
                v = self.fetch()
                if v & 0x20: self.m16 = False
                if v & 0x10: self.x16 = False
            elif op == 0x48:                     # PHA
                self.push(self.a, self.m16)
            elif op == 0x68:                     # PLA
                self.a = self.pop(self.m16)
            elif op == 0xDA:                     # PHX
                self.push(self.x, self.x16)
            elif op == 0x5A:                     # PHY
                self.push(self.y, self.x16)
            elif op == 0x7A:                     # PLY
                self.y = self.pop(self.x16)
            elif op == 0xFA:                     # PLX
                self.x = self.pop(self.x16)
            elif op == 0xA9:                     # LDA #imm
                v = self.f16() if self.m16 else self.fetch()
                self.a = v
            elif op == 0xA2:                     # LDX #imm
                v = self.f16() if self.x16 else self.fetch()
                self.x = v
            elif op == 0x29:                     # AND #imm
                v = self.f16() if self.m16 else self.fetch()
                self.a &= v
            elif op == 0xC9:                     # CMP #imm
                v = self.f16() if self.m16 else self.fetch()
                self.zf = (self.a & 0xFFFF) == v if self.m16 else (self.a & 0xFF) == v
                self.cf = (self.a & 0xFFFF) >= v if self.m16 else (self.a & 0xFF) >= v
            elif op == 0xAF:                     # LDA long
                lo = self.f16(); bank = self.fetch()
                self.a = self.rb(bank, lo) | (self.rb(bank, lo + 1) << 8) if self.m16 \
                    else self.rb(bank, lo)
            elif op == 0x8F:                     # STA long
                lo = self.f16(); bank = self.fetch()
                if self.m16: self.wr16(bank, lo, self.a)
                else: self.wb(bank, lo, self.a)
            elif op == 0x8D:                     # STA abs
                ad = self.f16()
                if self.m16: self.wr16(self.dbr, ad, self.a)
                else: self.wb(self.dbr, ad, self.a)
            elif op == 0x8E:                     # STX abs
                ad = self.f16()
                if self.x16: self.wr16(self.dbr, ad, self.x)
                else: self.wb(self.dbr, ad, self.x)
            elif op == 0xB9:                     # LDA abs,Y
                ad = (self.f16() + self.y) & 0xFFFF
                self.a = self.rd16(self.dbr, ad) if self.m16 else self.rb(self.dbr, ad)
            elif op == 0xD0:                     # BNE
                off = self.fetch()
                if not getattr(self, 'zf', True):
                    self.pc = (self.pc + (off - 256 if off >= 128 else off)) & 0xFFFF
            elif op == 0x80:                     # BRA
                off = self.fetch()
                self.pc = (self.pc + (off - 256 if off >= 128 else off)) & 0xFFFF
            elif op == 0x22:                     # JSL
                lo = self.f16(); bank = self.fetch()
                if bank == 0x01 and lo in (0xD9FD, 0xD9F8):   # 日版/繁中的「写数值字符」例程
                    # 模拟「写数值字符」例程：记录 A/X 后立即 RTL 回下一条
                    # （self.pc 已指向 JSL 之后，即 shim 内的返回点）
                    self.calls.append(('JSL:D9xx', bank, lo, self.a & 0xFFFF, self.x))
                else:
                    self.calls.append(('JSL', bank, lo, self.a & 0xFFFF, self.x))
                    self.wb(0, self.sp - 2, 0)
                    self.sp -= 3
                    self.bank, self.pc = bank, lo
            elif op == 0x5C:                     # JML
                lo = self.f16(); bank = self.fetch()
                self.calls.append(('JML', bank, lo, self.a & 0xFFFF, self.x))
                self.bank, self.pc = bank, lo
                return 'JML'
            elif op == 0x6B:                     # RTL
                self.sp += 3
                return 'RTL'
            elif op == 0xEA:                     # NOP
                pass
            else:
                raise RuntimeError('未支持指令 %02X @%02X:%04X' % (op, self.bank, p))
        return 'LIMIT'


def setup_records(recid, mil, pol):
    WRAM[0x0806 + recid * 22] = mil
    WRAM[0x0807 + recid * 22] = pol


print('===== 1. 画面板 shim：JSL 进入，标记判定 =====')
for mark, recid, mil, pol in [(0x0D, 7, 118, 162), (0x06, 7, 118, 162),
                              (0x0B, 7, 118, 162), (0x0F, 7, 118, 162)]:
    WRAM[:] = bytearray(0x20000)
    setup_records(recid, mil, pol)
    WRAM[0x1E60] = mark; WRAM[0x1E61] = 0
    c = CPU(0x18, 0xB430, y=recid * 22, m16=True, x16=True, dbr=0)
    c.sp = 0x01FF
    c.wb(0, c.sp - 2, 0)          # 模拟钩子 JSL 压的 3 字节返回地址
    c.sp -= 3
    ret = c.run()
    lab = (WRAM[0x0750] | WRAM[0x0751] << 8, WRAM[0x0752] | WRAM[0x0753] << 8)
    d9 = [x for x in c.calls if x[0] == 'JSL:D9xx']
    print('  标记 #$%02X -> 标签 $%04X/$%04X  值=$%04X  X=$%04X  SP复原=%s'
          % (mark, lab[0], lab[1], d9[0][3] if d9 else -1, d9[0][4] if d9 else -1,
             c.sp == 0x01FF))

print('\n===== 2. 入口 shim：JML 进入，A 必须原样归还 =====')
JP = (ROM[0x2EB3] == 0x5C)     # 日版入口在 0x2EB3，繁中整体早 8 字节
BASE = 0 if JP else -8
for name, win, shim, ent in [('離間', 0x06, 0xB480, 0x2EB3),
                             ('扇動', 0x0B, 0xB4A0, 0x2EED),
                             ('破壊', 0x0D, 0xB4C0, 0x2F32),
                             ('引抜', 0x0F, 0xB4E0, 0x2F5F)]:
    back = ent + BASE + 5 + 0x8000
    WRAM[:] = bytearray(0x20000)
    c = CPU(0x18, shim, a=0x0075, m16=True, x16=False, dbr=0)
    c.sp = 0x01FF
    why = c.run()
    print('  %-4s A=$%04X(期望 $0075)  $2140=$%02X(期望 $09)  标记=$%04X  跳往 $%02X:%04X(期望 $00:%04X)  SP=%s'
          % (name, c.a & 0xFFFF, WRAM[0x2140], WRAM[0x1E60] | WRAM[0x1E61] << 8,
             c.bank, c.pc, back, 'ok' if c.sp == 0x01FF else 'BAD'))
