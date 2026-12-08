# -*- coding: utf-8 -*-
"""极简 65816 反汇编器：只覆盖本 ROM 出现的常见操作码，用于人工核对分支与常量。"""
import sys

# 模式：imp imm8 imm16 immm dp dpx dpy abs absx absy al alx long ind indx indy dind sr sry
OP = {
    0x00: ('BRK', 'imp'), 0x08: ('PHP', 'imp'), 0x0A: ('ASL A', 'imp'), 0x0B: ('PHD', 'imp'),
    0x18: ('CLC', 'imp'), 0x1A: ('INC A', 'imp'), 0x1B: ('TCS', 'imp'),
    0x28: ('PLP', 'imp'), 0x2A: ('ROL A', 'imp'), 0x2B: ('PLD', 'imp'),
    0x38: ('SEC', 'imp'), 0x3A: ('DEC A', 'imp'), 0x3B: ('TSC', 'imp'),
    0x48: ('PHA', 'imp'), 0x4A: ('LSR A', 'imp'), 0x4B: ('PHK', 'imp'),
    0x58: ('CLI', 'imp'), 0x5A: ('PHY', 'imp'), 0x5B: ('TCD', 'imp'),
    0x68: ('PLA', 'imp'), 0x6A: ('ROR A', 'imp'), 0x6B: ('RTL', 'imp'),
    0x78: ('SEI', 'imp'), 0x7A: ('PLY', 'imp'), 0x7B: ('TDC', 'imp'),
    0x88: ('DEY', 'imp'), 0x8A: ('TXA', 'imp'), 0x8B: ('PHB', 'imp'),
    0x98: ('TYA', 'imp'), 0x9A: ('TXS', 'imp'), 0x9B: ('TXY', 'imp'),
    0xA8: ('TAY', 'imp'), 0xAA: ('TAX', 'imp'), 0xAB: ('PLB', 'imp'),
    0xB8: ('CLV', 'imp'), 0xBA: ('TSX', 'imp'), 0xBB: ('TYX', 'imp'),
    0xC8: ('INY', 'imp'), 0xCA: ('DEX', 'imp'), 0xCB: ('WAI', 'imp'),
    0xD8: ('CLD', 'imp'), 0xDA: ('PHX', 'imp'), 0xDB: ('STP', 'imp'),
    0xE8: ('INX', 'imp'), 0xEA: ('NOP', 'imp'), 0xEB: ('XBA', 'imp'),
    0xF8: ('SED', 'imp'), 0xFA: ('PLX', 'imp'), 0xFB: ('XCE', 'imp'),
    0x40: ('RTI', 'imp'), 0x60: ('RTS', 'imp'), 0x6C: ('JMP (a)', 'ind'),
    0x7C: ('JMP (a,X)', 'indx'), 0xDC: ('JML [a]', 'dind'), 0x5C: ('JML', 'long'),
    0x20: ('JSR', 'abs'), 0xFC: ('JSR (a,X)', 'indx'), 0x22: ('JSL', 'long'),
    0x80: ('BRA', 'rel'), 0x82: ('BRL', 'rell'), 0x10: ('BPL', 'rel'),
    0x30: ('BMI', 'rel'), 0x50: ('BVC', 'rel'), 0x70: ('BVS', 'rel'),
    0x90: ('BCC', 'rel'), 0xB0: ('BCS', 'rel'), 0xD0: ('BNE', 'rel'),
    0xF0: ('BEQ', 'rel'), 0x62: ('PER', 'rell'),
    0xA9: ('LDA', 'imm8'), 0xA2: ('LDX', 'imm8'), 0xA0: ('LDY', 'imm8'),
    0xC9: ('CMP', 'imm8'), 0xE0: ('CPX', 'imm8'), 0xC0: ('CPY', 'imm8'),
    0x29: ('AND', 'imm8'), 0x09: ('ORA', 'imm8'), 0x49: ('EOR', 'imm8'),
    0x69: ('ADC', 'imm8'), 0xE9: ('SBC', 'imm8'), 0x89: ('BIT', 'imm8'),
    0x64: ('STZ', 'dp'), 0x74: ('STZ', 'dpx'), 0x9C: ('STZ', 'abs'),
    0x9E: ('STZ', 'absx'),
    0xA5: ('LDA', 'dp'), 0xA6: ('LDX', 'dp'), 0xA4: ('LDY', 'dp'),
    0xA7: ('LDA', 'dindl'), 0xB7: ('LDA', 'dindly'), 0xB5: ('LDA', 'dpx'),
    0xB6: ('LDA', 'dpy'), 0xB2: ('LDA', 'indy'), 0xB1: ('LDA', 'dpiy'),
    0xAD: ('LDA', 'abs'), 0xBD: ('LDA', 'absx'), 0xB9: ('LDA', 'absy'),
    0xAF: ('LDA', 'long'), 0xBF: ('LDA', 'longx'), 0xAE: ('LDX', 'abs'),
    0xBE: ('LDX', 'absy'), 0xAC: ('LDY', 'abs'), 0xBC: ('LDY', 'absx'),
    0x85: ('STA', 'dp'), 0x86: ('STX', 'dp'), 0x84: ('STY', 'dp'),
    0x87: ('STA', 'dindl'), 0x97: ('STA', 'dindly'), 0x95: ('STA', 'dpx'),
    0x96: ('STX', 'dpy'), 0x94: ('STY', 'dpx'), 0x92: ('STA', 'indy'),
    0x91: ('STA', 'dpiy'), 0x81: ('STA', 'dpiy'), 0x8D: ('STA', 'abs'),
    0x9D: ('STA', 'absx'), 0x99: ('STA', 'absy'), 0x8F: ('STA', 'long'),
    0x9F: ('STA', 'longx'), 0x8E: ('STX', 'abs'), 0x8C: ('STY', 'abs'),
    0x65: ('ADC', 'dp'), 0x6D: ('ADC', 'abs'), 0x7D: ('ADC', 'absx'),
    0x79: ('ADC', 'absy'), 0x63: ('ADC', 'sr'), 0x73: ('ADC', 'sry'),
    0xE5: ('SBC', 'dp'), 0xED: ('SBC', 'abs'), 0xFD: ('SBC', 'absx'),
    0xF9: ('SBC', 'absy'),
    0x25: ('AND', 'dp'), 0x2D: ('AND', 'abs'), 0x3D: ('AND', 'absx'),
    0x39: ('AND', 'absy'), 0x05: ('ORA', 'dp'), 0x0D: ('ORA', 'abs'),
    0x1D: ('ORA', 'absx'), 0x19: ('ORA', 'absy'), 0x45: ('EOR', 'dp'),
    0x4D: ('EOR', 'abs'), 0x5D: ('EOR', 'absx'), 0x59: ('EOR', 'absy'),
    0x24: ('BIT', 'dp'), 0x2C: ('BIT', 'abs'), 0x34: ('BIT', 'dpx'),
    0x3C: ('BIT', 'absx'),
    0xC5: ('CMP', 'dp'), 0xCD: ('CMP', 'abs'), 0xDD: ('CMP', 'absx'),
    0xD9: ('CMP', 'absy'), 0xD5: ('CMP', 'dpx'), 0xC1: ('CMP', 'dpiy'),
    0xE4: ('CPX', 'dp'), 0xEC: ('CPX', 'abs'), 0xC4: ('CPY', 'dp'),
    0xCC: ('CPY', 'abs'),
    0xE6: ('INC', 'dp'), 0xEE: ('INC', 'abs'), 0xFE: ('INC', 'absx'),
    0xF6: ('INC', 'dpx'), 0x1A: ('INC A', 'imp'), 0x3A: ('DEC A', 'imp'),
    0xC6: ('DEC', 'dp'), 0xCE: ('DEC', 'abs'), 0xDE: ('DEC', 'absx'),
    0xD6: ('DEC', 'dpx'),
    0x06: ('ASL', 'dp'), 0x0E: ('ASL', 'abs'), 0x1E: ('ASL', 'absx'),
    0x46: ('LSR', 'dp'), 0x4E: ('LSR', 'abs'), 0x5E: ('LSR', 'absx'),
    0x26: ('ROL', 'dp'), 0x2E: ('ROL', 'abs'), 0x3E: ('ROL', 'absx'),
    0x66: ('ROR', 'dp'), 0x6E: ('ROR', 'abs'), 0x7E: ('ROR', 'absx'),
    0x0A: ('ASL A', 'imp'), 0x4A: ('LSR A', 'imp'), 0x2A: ('ROL A', 'imp'),
    0x6A: ('ROR A', 'imp'),
    0xC2: ('REP', 'imm8'), 0xE2: ('SEP', 'imm8'),
    0x54: ('MVN', 'mvn'), 0x44: ('MVP', 'mvp'),
    0x5B: ('TCD', 'imp'), 0x1B: ('TCS', 'imp'),
    0x02: ('COP', 'imm8'), 0x42: ('WDM', 'imm8'),
}
SIZE = {'imp': 1, 'imm8': 2, 'imm16': 3, 'imm8': 2, 'dp': 2, 'dpx': 2, 'dpy': 2,
        'abs': 3, 'absx': 3, 'absy': 3, 'long': 4, 'longx': 4, 'al': 4, 'alx': 4,
        'rel': 2, 'rell': 3, 'ind': 3, 'indx': 3, 'dind': 3, 'dindl': 2, 'dindly': 2,
        'dpiy': 2, 'dpiy2': 2, 'indy': 2, 'sr': 2, 'sry': 2, 'mvn': 3, 'mvp': 3}


def dis(d, start, n, basebank=None, m16=True, x16=True):
    """m16/x16: 进入时的累加器/索引位宽（SEP/REP 会被跟踪）。"""
    out = []
    p = start
    end = start + n
    M = 16 if m16 else 8
    X = 16 if x16 else 8
    while p < end:
        op = d[p]
        if op not in OP:
            out.append((p, 1, 'db $%02X   <未收录>' % op))
            p += 1
            continue
        mn, mode = OP[op]
        sz = SIZE[mode]
        if mode == 'imm8':
            if op in (0xC2, 0xE2):       # REP/SEP 的立即数恒为 8 位
                sz = 2
            elif op in (0xA2, 0xA0, 0xE0, 0xC0):
                sz = 2 if X == 8 else 3
            else:
                sz = 2 if M == 8 else 3
        if op == 0xC2:      # REP 清位 -> 16 位
            v = d[p + 1]
            if v & 0x20: M = 16
            if v & 0x10: X = 16
        elif op == 0xE2:    # SEP 置位 -> 8 位
            v = d[p + 1]
            if v & 0x20: M = 8
            if v & 0x10: X = 8
        b = d[p:p + sz]
        arg = ''
        if mode == 'imm8':
            if sz == 3:
                arg = '#$%04X' % (b[1] | b[2] << 8)
            else:
                arg = '#$%02X' % b[1]
        elif mode in ('dp', 'dpx', 'dpy', 'dindl', 'dindly', 'dpiy', 'indy', 'sr', 'sry'):
            suf = {'dp': '', 'dpx': ',X', 'dpy': ',Y', 'dindl': ' l', 'dindly': ' l,Y',
                   'dpiy': ' ,Y', 'indy': ' ,Y', 'sr': ',S', 'sry': ',S,Y'}[mode]
            arg = '$%02X%s' % (b[1], suf)
        elif mode in ('abs', 'absx', 'absy', 'ind'):
            suf = {'abs': '', 'absx': ',X', 'absy': ',Y', 'ind': ''}[mode]
            a = b[1] | b[2] << 8
            arg = '$%04X%s' % (a, suf)
        elif mode in ('long', 'longx'):
            a = b[1] | b[2] << 8
            arg = '$%02X:%04X%s' % (b[3], a, ',X' if mode == 'longx' else '')
        elif mode in ('rel', 'rell'):
            off = b[1] if mode == 'rel' else (b[1] | b[2] << 8)
            if off >= (1 << (7 if mode == 'rel' else 15)):
                off -= (1 << (8 if mode == 'rel' else 16))
            tgt = p + sz + off
            arg = '$%04X' % (0x8000 + (tgt - 0x8000)) if basebank is not None else '$%04X' % tgt
        elif mode in ('mvn', 'mvp'):
            arg = '$%02X <- $%02X' % (b[1], b[2])
        elif mode == 'dind':
            a = b[1] | b[2] << 8
            arg = '[$%04X]' % a
        elif mode == 'indx':
            a = b[1] | b[2] << 8
            arg = '($%04X,X)' % a
        out.append((p, sz, '%-9s %s' % (mn, arg)))
        p += sz
    return out


def show(d, start, n, m16=True, x16=True):
    for p, sz, txt in dis(d, start, n, m16=m16, x16=x16):
        bs = ' '.join('%02X' % x for x in d[p:p + sz])
        print('%06X  %-11s  %s' % (p, bs, txt))


if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read()
    a = int(sys.argv[2], 0)
    n = int(sys.argv[3], 0)
    m16 = not (len(sys.argv) > 4 and sys.argv[4] == 'm8')
    x16 = not (len(sys.argv) > 5 and sys.argv[5] == 'x8')
    show(rom, a, n, m16=m16, x16=x16)
