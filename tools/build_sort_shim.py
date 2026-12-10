# -*- coding: utf-8 -*-
"""生成「候选名单按政治降序」插桩：手工汇编 + 迷你 65816 解释器自测。

插桩入口 = 被 JSL 调用（本来这里是 JSL $01:C9CF）。
算法：调用原 C9CF 建表（$046C 起，每项 2 字节武将ID，$00FF 结束），
     然后对这张表做冒泡排序，键 = 政治 $0807,X（X = ID*22），降序。
"""
import sys, random

# ---------------------------------------------------------------- 汇编器
class Asm:
    def __init__(self, base):
        self.base = base
        self.code = bytearray()
        self.labels = {}
        self.fixups = []   # (pos, label, kind)

    @property
    def pc(self):
        return self.base + len(self.code)

    def label(self, name):
        self.labels[name] = self.pc

    def emit(self, *bs):
        self.code += bytes(bs)

    # --- 指令
    def jsl(self, addr, bank):
        self.emit(0x22, addr & 0xFF, addr >> 8, bank)

    def php(self):  self.emit(0x08)
    def plp(self):  self.emit(0x28)
    def phx(self):  self.emit(0xDA)
    def plx(self):  self.emit(0xFA)
    def phy(self):  self.emit(0x5A)
    def ply(self):  self.emit(0x7A)
    def pha(self):  self.emit(0x48)
    def pla(self):  self.emit(0x68)
    def iny(self):  self.emit(0xC8)
    def inx(self):  self.emit(0xE8)
    def tax(self):  self.emit(0xAA)
    def asl_a(self):self.emit(0x0A)
    def clc(self):  self.emit(0x18)
    def rep(self, v): self.emit(0xC2, v)
    def sep(self, v): self.emit(0xE2, v)
    def rts(self):  self.emit(0x60)
    def rtl(self):  self.emit(0x6B)

    def ldx_imm(self, v): self.emit(0xA2, v & 0xFF, v >> 8)
    def cpx_imm(self, v): self.emit(0xE0, v & 0xFF, v >> 8)
    def cmp_imm16(self, v): self.emit(0xC9, v & 0xFF, v >> 8)
    def and_imm16(self, v): self.emit(0x29, v & 0xFF, v >> 8)

    def lda_abs_y(self, a): self.emit(0xB9, a & 0xFF, a >> 8)
    def lda_abs_x(self, a): self.emit(0xBD, a & 0xFF, a >> 8)
    def sta_abs_y(self, a): self.emit(0x99, a & 0xFF, a >> 8)
    def adc_sr_s(self, o):  self.emit(0x63, o)
    def cmp_sr_s(self, o):  self.emit(0xC3, o)

    def _rel(self, op, label):
        self.emit(op, 0)
        self.fixups.append((len(self.code) - 1, label))

    def beq(self, l): self._rel(0xF0, l)
    def bcs(self, l): self._rel(0xB0, l)
    def bcc(self, l): self._rel(0x90, l)
    def bra(self, l): self._rel(0x80, l)

    def jsr(self, addr, bank=None):
        self.emit(0x20, addr & 0xFF, addr >> 8)

    def build(self):
        for pos, lab in self.fixups:
            target = self.labels[lab]
            delta = target - (self.base + pos + 1)
            assert -128 <= delta <= 127, '%s 超出分支范围 %d' % (lab, delta)
            self.code[pos] = delta & 0xFF
        return bytes(self.code)


def build_shim(base):
    a = Asm(base)
    a.jsl(0xC9CF, 0x01)          # 原例程（建表）
    # 关键：先把 P 存下来，再切 16 位，然后在 16 位态下压 X/Y。
    # 三处钩子进入时的 A/X 位宽并不相同（0xB8A1 处是 8 位 A），
    # 若在 REP 之前 PHX 会导致出栈宽度错位；A 不保存（三处调用点返回后都重新 LDA）。
    a.php()
    a.rep(0x30)                  # A16 X16
    a.phx(); a.phy()
    a.ldx_imm(0)
    a.label('PASS')
    a.ldx_y0 = None
    a.emit(0xA0, 0x00, 0x00)     # LDY #$0000
    a.label('PAIR')
    a.lda_abs_y(0x046C)
    a.cmp_imm16(0xFFFF)
    a.beq('NEXTPASS')
    a.lda_abs_y(0x046E)
    a.cmp_imm16(0xFFFF)
    a.beq('NEXTPASS')
    a.lda_abs_y(0x046C)
    a.jsr(0, 0)                  # 占位，稍后填 ATTR 地址
    a.pha()
    a.lda_abs_y(0x046E)
    a.jsr(0, 0)
    a.cmp_sr_s(0x01)
    a.beq('NOSWAP')              # 相等不换，保持原顺序（稳定性）
    a.bcc('NOSWAP')              # 降序：A(后项) < 前项 才不换；> 则交换
    a.lda_abs_y(0x046C)
    a.pha()
    a.lda_abs_y(0x046E)
    a.sta_abs_y(0x046C)
    a.pla()
    a.sta_abs_y(0x046E)
    a.label('NOSWAP')
    a.pla()
    a.iny(); a.iny()
    a.bra('PAIR')
    a.label('NEXTPASS')
    a.inx()
    a.cpx_imm(0x0008)            # 最多 8 个候选，8 趟冒泡足够
    a.bcc('PASS')
    a.ply(); a.plx(); a.plp()
    a.rtl()

    a.label('ATTR')              # A = ID → A = 政治
    a.phx()
    a.pha()
    a.asl_a(); a.pha()
    a.asl_a(); a.pha()
    a.asl_a(); a.asl_a()
    a.clc(); a.adc_sr_s(0x01)
    a.clc(); a.adc_sr_s(0x03)
    a.tax()
    a.pla(); a.pla(); a.pla()
    a.lda_abs_x(0x0807)
    a.plx()
    a.and_imm16(0x00FF)
    a.rts()

    code = bytearray(a.build())
    attr_addr = a.labels['ATTR']
    # 回填两个 JSR ATTR（操作数在第 1、2 字节）
    for i in range(len(code) - 2):
        if code[i] == 0x20 and code[i + 1] == 0 and code[i + 2] == 0:
            code[i + 1] = attr_addr & 0xFF
            code[i + 2] = attr_addr >> 8
    return bytes(code), attr_addr


# ---------------------------------------------------------------- 迷你解释器
TRACE = None

def run_shim(shim, base, mem, ret_addr, init_stack=None):
    pc = base
    A = 0
    X = 0
    Y = 0
    stack = list(init_stack) if init_stack else []
    steps = 0
    while True:
        steps += 1
        if TRACE is not None:
            TRACE.append((pc, A, X, Y, len(stack)))
        assert steps < 2000000
        op = shim[pc - base] if base <= pc < base + len(shim) else mem[pc]
        if base <= pc < base + len(shim):
            op = shim[pc - base]
            b1 = shim[pc - base + 1] if pc - base + 1 < len(shim) else 0
            b2 = shim[pc - base + 2] if pc - base + 2 < len(shim) else 0
        else:
            op = mem[pc]
            b1, b2 = mem[pc + 1], mem[pc + 2]
        if op == 0x22:            # JSL：模拟 C9CF 直接返回
            pc += 4
        elif op == 0x08:          # PHP
            stack.append(('p', 0)); pc += 1
        elif op == 0x28:
            stack.pop(); pc += 1
        elif op == 0xDA:
            stack.append(('x', X)); pc += 1
        elif op == 0xFA:
            X = stack.pop()[1]; pc += 1
        elif op == 0x5A:
            stack.append(('y', Y)); pc += 1
        elif op == 0x7A:
            Y = stack.pop()[1]; pc += 1
        elif op == 0x48:
            stack.append(('a', A)); pc += 1
        elif op == 0x68:
            A = stack.pop()[1]; pc += 1
        elif op == 0xC8:
            Y = (Y + 1) & 0xFFFF; pc += 1
        elif op == 0xE8:
            X = (X + 1) & 0xFFFF; pc += 1
        elif op == 0xAA:
            X = A & 0xFFFF; pc += 1
        elif op == 0x0A:
            A = (A << 1) & 0xFFFF; pc += 1
        elif op == 0x18:
            pc += 1
        elif op == 0xC2:
            pc += 2
        elif op == 0xE2:
            pc += 2
        elif op == 0xA2:
            X = b1 | b2 << 8; pc += 3
        elif op == 0xA0:
            Y = b1 | b2 << 8; pc += 3
        elif op == 0xE0:
            v = b1 | b2 << 8
            # 用简单标志位模拟
            cur = (X & 0xFFFF) - v
            FLAG_C = cur >= 0
            pc += 3
            if op == 0xE0:
                pass
            FLAGS['c'] = FLAG_C
        elif op == 0xC9:
            v = b1 | b2 << 8
            FLAGS['c'] = (A & 0xFFFF) >= v
            FLAGS['z'] = (A & 0xFFFF) == v
            pc += 3
        elif op == 0x29:
            A &= b1 | b2 << 8; pc += 3
        elif op == 0xB9:
            addr = (b1 | b2 << 8) + Y
            assert 0 <= addr < 0xFFFE, 'attr 越界 %04X (X=%04X)' % (addr, X)
            A = mem[addr] | mem[addr + 1] << 8
            pc += 3
        elif op == 0x99:
            addr = (b1 | b2 << 8) + Y
            mem[addr] = A & 0xFF; mem[addr + 1] = (A >> 8) & 0xFF
            pc += 3
        elif op == 0xBD:
            addr = (b1 | b2 << 8) + X
            assert 0 <= addr < 0xFFFE, 'attr 越界 %04X (X=%04X)' % (addr, X)
            A = mem[addr] | mem[addr + 1] << 8
            pc += 3
        elif op == 0x63:
            off = b1
            v = stack[-((off + 1) // 2)][1] if off else 0
            A = (A + v) & 0xFFFF
            pc += 2
        elif op == 0xC3:
            off = b1
            v = stack[-((off + 1) // 2)][1] if off else 0
            FLAGS['c'] = (A & 0xFFFF) >= v
            FLAGS['z'] = (A & 0xFFFF) == v
            pc += 2
        elif op in (0x20,):
            target = b1 | b2 << 8
            stack.append(('r', pc + 3))
            pc = target
        elif op == 0x60:
            pc = stack.pop()[1]
        elif op == 0x6B:
            return
        elif op in (0xF0, 0xB0, 0x90, 0x80):
            d = b1 if b1 < 0x80 else b1 - 256
            take = (op == 0x80) or (op == 0xF0 and FLAGS['z']) \
                or (op == 0xB0 and FLAGS['c']) or (op == 0x90 and not FLAGS['c'])
            pc = pc + 2 + d if take else pc + 2
        else:
            raise RuntimeError('未实现 opcode %02X @ %06X' % (op, pc))

FLAGS = {'c': False, 'z': False}


def test():
    base = 0xB430
    shim, attr = build_shim(base)
    print('shim 长度 %d 字节，ATTR @ $%04X' % (len(shim), attr))
    assert len(shim) <= 256
    random.seed(1)
    ok = 0
    for trial in range(300):
        n = random.randint(0, 8)          # 原版 C9CF 的容量上限就是 8（CPY #$0010）
        mem = bytearray(0x10000)
        for i in range(0x046C, 0x046E + 0x10 * 2):
            mem[i] = 0xFF
        ids = random.sample(range(0, 225), n) if n else []
        polit = {i: random.randint(0, 200) for i in ids}
        for i in ids:
            mem[0x0800 + i * 22 + 7] = polit[i]
        for k, i in enumerate(ids):
            mem[0x046C + 2 * k] = i & 0xFF
            mem[0x046C + 2 * k + 1] = 0
        # 第 n 项已是 0xFFFF 哨兵（上面预填）
        run_shim(shim, base, mem, 0)
        got = []
        for k in range(16):
            v = mem[0x046C + 2 * k] | mem[0x046C + 2 * k + 1] << 8
            if v == 0xFFFF:
                break
            got.append(v)
        want = sorted(ids, key=lambda i: -polit[i])
        if [polit[i] for i in got] != [polit[i] for i in want] or sorted(got) != sorted(ids):
            print('FAIL trial', trial, 'ids', ids, 'got', got)
            print('  polit', {i: polit[i] for i in ids})
            return
        ok += 1
    print('全部 %d 组随机用例通过（降序正确）' % ok)


if __name__ == '__main__':
    test()
