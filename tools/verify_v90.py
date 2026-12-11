#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.0 插桩的迷你 65816 解释器 + 四组单元测试（不跑游戏，只跑插桩本身）。"""
import sys
from build_v90 import build_shim

WRAM = {}

def r8(a):   return WRAM.get(a & 0xFFFF, 0)
def w8(a, v): WRAM[a & 0xFFFF] = v & 0xFF
def r16(a):  return r8(a) | (r8(a + 1) << 8)
def w16(a, v):
    w8(a, v & 0xFF); w8(a + 1, (v >> 8) & 0xFF)


class CPU:
    def __init__(self, code, base=0xB500):
        self.c = code; self.base = base
        self.a = 0; self.x = 0; self.y = 0
        self.p = 0x30          # M=1, X=1 初始
        self.sp = 0x1FF
        self.stack = {}
        self.pc = 0            # 相对 code 的偏移

    # flags
    @property
    def m8(self): return bool(self.p & 0x20)
    @property
    def x8(self): return bool(self.p & 0x10)
    def setz(self, v, w):
        if v & ((1 << w) - 1) == 0: self.p |= 0x02
        else: self.p &= ~0x02
        if v & (1 << (w - 1)): self.p |= 0x80
        else: self.p &= ~0x80
    def push8(self, v): self.stack[self.sp] = v & 0xFF; self.sp = (self.sp - 1) & 0xFF
    def pull8(self): v = self.stack.get((self.sp + 1) & 0xFF, 0); self.sp = (self.sp + 1) & 0xFF; return v

    def run(self, maxsteps=200000):
        steps = 0
        while steps < maxsteps:
            steps += 1
            op = self.c[self.pc]
            self.pc += 1
            if op == 0x08: self.push8(self.p)
            elif op == 0x28: self.p = self.pull8()
            elif op == 0x48:
                if self.m8: self.push8(self.a)
                else:
                    self.push8(self.a >> 8); self.push8(self.a & 0xFF)
            elif op == 0x68:
                if self.m8: self.a = self.pull8()
                else:
                    lo = self.pull8(); hi = self.pull8(); self.a = (hi << 8) | lo
                self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0xDA:
                if self.x8: self.push8(self.x)
                else:
                    self.push8(self.x >> 8); self.push8(self.x & 0xFF)
            elif op == 0xFA:
                if self.x8: self.x = self.pull8()
                else:
                    lo = self.pull8(); hi = self.pull8(); self.x = (hi << 8) | lo
            elif op == 0x5A:
                if self.x8: self.push8(self.y)
                else:
                    self.push8(self.y >> 8); self.push8(self.y & 0xFF)
            elif op == 0x7A:
                if self.x8: self.y = self.pull8()
                else:
                    lo = self.pull8(); hi = self.pull8(); self.y = (hi << 8) | lo
            elif op == 0xC2:
                self.p &= ~self.c[self.pc]; self.pc += 1
            elif op == 0xE2:
                self.p |= self.c[self.pc]; self.pc += 1
            elif op == 0xA9:
                if self.m8: self.a = self.c[self.pc]; self.pc += 1
                else:
                    self.a = self.c[self.pc] | (self.c[self.pc + 1] << 8); self.pc += 2
                self.a &= 0xFF if self.m8 else 0xFFFF
                self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0xA2:
                if self.x8: self.x = self.c[self.pc]; self.pc += 1
                else:
                    self.x = self.c[self.pc] | (self.c[self.pc + 1] << 8); self.pc += 2
                self.setz(self.x, 8 if self.x8 else 16)
            elif op == 0xA0:
                if self.x8: self.y = self.c[self.pc]; self.pc += 1
                else:
                    self.y = self.c[self.pc] | (self.c[self.pc + 1] << 8); self.pc += 2
                self.setz(self.y, 8 if self.x8 else 16)
            elif op == 0xE0:
                v = self.c[self.pc] if self.x8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.x8 else 2
                self.cmp(self.x, v, 8 if self.x8 else 16)
            elif op == 0xC0:
                v = self.c[self.pc] if self.x8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.x8 else 2
                self.cmp(self.y, v, 8 if self.x8 else 16)
            elif op == 0xC9:
                v = self.c[self.pc] if self.m8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.m8 else 2
                self.cmp(self.a, v, 8 if self.m8 else 16)
            elif op == 0x29:
                v = self.c[self.pc] if self.m8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.m8 else 2
                self.a &= v; self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0x09:
                v = self.c[self.pc] if self.m8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.m8 else 2
                self.a |= v; self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0xE9:
                v = self.c[self.pc] if self.m8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.m8 else 2
                self.adc(v ^ (0xFF if self.m8 else 0xFFFF), 8 if self.m8 else 16)
            elif op == 0x69:
                v = self.c[self.pc] if self.m8 else (self.c[self.pc] | (self.c[self.pc + 1] << 8))
                self.pc += 1 if self.m8 else 2
                self.adc(v, 8 if self.m8 else 16)
            elif op == 0xAF or op == 0xBF or op == 0xAC:
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                if op == 0xBF: a += self.x
                if op == 0xAF or op == 0xBF:
                    self.a = r16(a) if not self.m8 else r8(a)
                    self.setz(self.a, 8 if self.m8 else 16)
                else:
                    self.y = r16(a) if not self.x8 else r8(a)
                    self.setz(self.y, 8 if self.x8 else 16)
            elif op == 0xAE:
                # 真实 65816：AE = LDX abs（2 字节地址），没有 LDX long。
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8)
                self.pc += 2
                self.x = r16(a) if not self.x8 else r8(a)
                self.setz(self.x, 8 if self.x8 else 16)
            elif op in (0x8F, 0x9F):
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                if op == 0x9F: a += self.x
                # 两种都是 STA（写 A）：8F=STA long, 9F=STA long,X
                if self.m8: w8(a, self.a)
                else: w16(a, self.a)
            elif op == 0x8E:
                # 真实 65816：8E = STX abs（2 字节地址），没有 STX long。
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8)
                self.pc += 2
                if self.x8: w8(a, self.x)
                else: w16(a, self.x)
            elif op == 0x9C:
                # 真实 65816：9C = STZ abs（2 字节地址），没有 STZ long。
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8)
                self.pc += 2
                w16(a, 0) if not self.m8 else w8(a, 0)
            elif op == 0x85:
                a = self.c[self.pc]; self.pc += 1
                if self.m8: w8(a, self.a)
                else: w16(a, self.a)
            elif op == 0x22:
                # JSL：不进入子例程，视作立即返回（子例程副作用由用例预先设置）
                self.pc += 3
            elif op == 0x6F:
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                self.adc(r16(a) if not self.m8 else r8(a), 8 if self.m8 else 16)
            elif op == 0x2F:
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                self.a &= (r16(a) if not self.m8 else r8(a))
                self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0x0F:
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                self.a |= (r16(a) if not self.m8 else r8(a))
                self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0xCF:
                a = self.c[self.pc] | (self.c[self.pc + 1] << 8) | (self.c[self.pc + 2] << 16)
                self.pc += 3
                self.cmp(self.a, r16(a) if not self.m8 else r8(a), 8 if self.m8 else 16)
            elif op == 0xB9:
                a = (self.c[self.pc] | (self.c[self.pc + 1] << 8)) + self.y
                self.pc += 2
                self.a = r16(a) if not self.m8 else r8(a)
                self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0x98: self.a = self.y; self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0x8A: self.a = self.x; self.setz(self.a, 8 if self.m8 else 16)
            elif op == 0xAA:
                self.x = self.a if not self.x8 else (self.a & 0xFF)
                self.setz(self.x, 8 if self.x8 else 16)
            elif op == 0xA8:
                self.y = self.a if not self.x8 else (self.a & 0xFF)
                self.setz(self.y, 8 if self.x8 else 16)
            elif op == 0x0A:
                w = 8 if self.m8 else 16
                self.p = (self.p & ~1) | (1 if self.a & (1 << (w - 1)) else 0)
                self.a = (self.a << 1) & ((1 << w) - 1); self.setz(self.a, w)
            elif op == 0x2A:
                w = 8 if self.m8 else 16
                c = 1 if self.p & 1 else 0
                self.p = (self.p & ~1) | (1 if self.a & (1 << (w - 1)) else 0)
                self.a = ((self.a << 1) | c) & ((1 << w) - 1); self.setz(self.a, w)
            elif op == 0x1A:
                w = 8 if self.m8 else 16
                self.a = (self.a + 1) & ((1 << w) - 1); self.setz(self.a, w)
            elif op == 0x3A:
                w = 8 if self.m8 else 16
                self.a = (self.a - 1) & ((1 << w) - 1); self.setz(self.a, w)
            elif op == 0x18: self.p &= ~1
            elif op == 0x38: self.p |= 1
            elif op == 0xE8:
                self.x = (self.x + 1) & (0xFF if self.x8 else 0xFFFF)
                self.setz(self.x, 8 if self.x8 else 16)
            elif op == 0xCA:
                self.x = (self.x - 1) & (0xFF if self.x8 else 0xFFFF)
                self.setz(self.x, 8 if self.x8 else 16)
            elif op == 0xC8:
                self.y = (self.y + 1) & (0xFF if self.x8 else 0xFFFF)
                self.setz(self.y, 8 if self.x8 else 16)
            elif op == 0x88:
                self.y = (self.y - 1) & (0xFF if self.x8 else 0xFFFF)
                self.setz(self.y, 8 if self.x8 else 16)
            elif op in (0xD0, 0xF0, 0x90, 0xB0, 0x80):
                d = self.c[self.pc]; self.pc += 1
                if d > 127: d -= 256
                z = bool(self.p & 2); c = bool(self.p & 1)
                take = (op == 0xD0 and not z) or (op == 0xF0 and z) or \
                       (op == 0x90 and not c) or (op == 0xB0 and c) or op == 0x80
                if take: self.pc += d
            elif op == 0x4C:
                self.pc = (self.c[self.pc] | (self.c[self.pc + 1] << 8)) - self.base
            elif op == 0x5C:
                lo = self.c[self.pc]; hi = self.c[self.pc + 1]; bk = self.c[self.pc + 2]
                return 'JML %02X:%04X' % (bk, lo | (hi << 8))
            elif op == 0x6B: return 'RTL'
            else:
                raise RuntimeError('未支持的操作码 %02X @ %04X' % (op, self.base + self.pc - 1))
        raise RuntimeError('步数超限')

    def cmp(self, a, b, w):
        m = (1 << w) - 1
        self.p = (self.p & ~1) | (1 if (a & m) >= (b & m) else 0)
        self.setz((a - b) & m, w)

    def adc(self, v, w):
        m = (1 << w) - 1
        c = 1 if self.p & 1 else 0
        r = self.a + v + c
        self.p = (self.p & ~1) | (1 if r > m else 0)
        self.a = r & m
        self.setz(self.a, w)


def rec_base(i): return 0x0800 + 22 * i


def scen_common(victim=7, lord_f=2):
    WRAM.clear()
    for i in range(225):
        w8(rec_base(i), 0x00)
        w16(rec_base(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCB + 5 * f, 0x00)
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    for c in range(31):
        w16(0x1B41 + 21 * c, 0x00FF)     # 无主
    for f in range(15):
        w16(0x1DCE + 5 * f, 0xFFFF)
    # 玩家势力 = 5
    w16(0x0448, 0x0005)
    # 君主
    w8(0x1DCC + 5 * lord_f, victim)
    # 受者：已死（+0=$C0），忠诚 0，人德 0x48
    w8(rec_base(victim) + 0, 0xC0)
    w8(rec_base(victim) + 1, 0x85)
    w8(rec_base(victim) + 8, 0x00)
    w8(rec_base(victim) + 9, 0x48)
    w16(rec_base(victim) + 0x14, 0x1234)
    # 我方武将 30
    w8(rec_base(30) + 0, 0xB5)
    w8(rec_base(30) + 1, 0x2E)
    w8(rec_base(30) + 8, 0x63)
    # 另一些无关武将
    for i in (50, 51, 52):
        w8(rec_base(i) + 0, 0x8A)
    w16(0x03DE, 0x8000 | victim)
    w16(0x03E0, 30)
    w16(0x0075, victim)


def run_shim():
    code, lst, lab, _ = build_shim()
    cpu = CPU(code)
    cpu.a = 0x1111; cpu.x = 0; cpu.y = 22 * 7      # 进钩子时 Y = ID*22
    cpu.p = 0x30
    r = cpu.run()
    return cpu, r


def report(name, victim=7):
    print('  %s: 受者+0=$%02X +1=$%02X +8=$%02X +9=$%02X' % (
        name, r8(rec_base(victim)), r8(rec_base(victim) + 1),
        r8(rec_base(victim) + 8), r8(rec_base(victim) + 9)))
    print('    势力表: 标志=$%02X 君主=$%02X 副君主=$%02X' % (
        r8(0x1DCB + 10), r8(0x1DCC + 10), r8(0x1DCD + 10)))
    print('    城 3 = $%04X  城 4 = $%04X  城 5 = $%04X' % (
        r16(0x1B41 + 63), r16(0x1B41 + 84), r16(0x1B41 + 105)))
    print('    位图: 势力2 项=$%04X  势力0 项=$%04X' % (r16(0x1DCE + 10), r16(0x1DCE)))
    print('    $7E:0091 = $%04X (应等于受者 +0x14 = $1234)' % r16(0x0091))


def main():
    print('=== 用例1：君主 + 势力只剩他 + 我方武将赢 → 应归顺 ===')
    scen_common()
    w16(0x1B41 + 63, 0x0002); w16(0x1B41 + 84, 0x0002); w16(0x1B41 + 105, 0x0005)
    cpu, r = run_shim()
    report('结果')
    assert r == 'RTL'
    assert r8(rec_base(7)) == 0xB5, '受者 +0 未改成我方'
    assert r8(rec_base(7) + 1) == 0x2E, '受者 +1 未随胜者'
    assert r8(rec_base(7) + 8) == 0x63 and r8(rec_base(7) + 9) == 0x48, '忠诚/人德'
    assert r8(0x1DCB + 10) == 0x80 and r8(0x1DCC + 10) == 0xFF and r8(0x1DCD + 10) == 0xFF
    assert r16(0x1B41 + 63) == 0x0005 and r16(0x1B41 + 84) == 0x0005
    assert r16(0x1B41 + 105) == 0x0005, '不该动别人的城'
    assert r16(0x1DCE + 10) == 0xFFFB, 'bit2 未清（实际 $%04X）' % r16(0x1DCE + 10)
    assert r16(0x1DCE) == 0xFFFB, '位图应逐项清 bit2'
    assert r16(0x0091) == 0x1234, '$91 没还原'
    assert cpu.a & 0xFFFF == 0x1234
    print('  ✓ 通过\n')

    print('=== 用例2：势力还有一名在世同伴 → 不该动 ===')
    scen_common()
    w8(rec_base(60) + 0, 0x82)          # 同势力 2，活着
    w16(0x1B41 + 63, 0x0002)
    run_shim()
    report('结果')
    assert r8(rec_base(7)) == 0xC0, '不该归顺'
    assert r8(0x1DCB + 10) == 0x00
    print('  ✓ 通过\n')

    print('=== 用例3：赢他的是敌方武将 → 不该动 ===')
    scen_common()
    w8(rec_base(30) + 0, 0x8A)          # 胜者属于势力 10
    run_shim()
    report('结果')
    assert r8(rec_base(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例4：死者不是君主 → 不该动 ===')
    scen_common(victim=7, lord_f=2)
    w8(0x1DCC + 10, 0x21)               # 势力2 的君主不是他
    run_shim()
    report('结果')
    assert r8(rec_base(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例5：君主属于玩家势力 → 不该动 ===')
    scen_common(victim=7, lord_f=5)     # 势力5 = 玩家
    run_shim()
    report('结果')
    assert r8(rec_base(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例6：势力已灭亡（标志 bit7）→ 不该动 ===')
    scen_common()
    w8(0x1DCB + 10, 0x80)
    run_shim()
    report('结果')
    assert r8(rec_base(7)) == 0xC0
    print('  ✓ 通过')
    print('\n全部 6 组用例通过')


if __name__ == '__main__':
    main()
