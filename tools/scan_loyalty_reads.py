#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""列出 ROM 中所有读忠诚字段（$0808,X / $0808,Y / $0808）的位置及紧随的判定指令。
用于判断「把君主忠诚从 0 改成 99」会影响哪些原生逻辑。"""
import os
import re
import sys

BASE = r'D:/Game/SFC'
JP = 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'


def rom_bytes(name):
    if name:
        return open(os.path.join(BASE, name), 'rb').read()
    cands = [f for f in os.listdir(BASE)
             if f.lower().endswith('.sfc') and ('繁' in f) and 'Balance' not in f]
    return open(os.path.join(BASE, cands[0]), 'rb').read()


def scan(rom, tag):
    print('===== %s =====' % tag)
    pats = [
        (b'\xb9\x08\x08', 'LDA $0808,Y'),
        (b'\xbd\x08\x08', 'LDA $0808,X'),
        (b'\xad\x08\x08', 'LDA $0808'),
        (b'\xbf\x08\x08\x00', 'LDA $0808 long,X'),
    ]
    for p, nm in pats:
        hits = [m.start() for m in re.finditer(re.escape(p), rom)]
        print('  %-18s count=%d' % (nm, len(hits)))
        for o in hits:
            print('    0x%06X  CPU $%04X  %s' % (o, o + 0x8000,
                                                 rom[o:o + 14].hex(' ')))
    print()


if __name__ == '__main__':
    scan(rom_bytes(JP), 'JP')
    scan(rom_bytes(''), 'CHT')
