#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描忠诚字段($0808)的读点，并反汇编每个读点邻域，找 --- 显示判据 与 离间计降忠诚。"""
import re

ROM = r'D:/Game/SFC/Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'
rom = open(ROM, 'rb').read()

# 忠诚 = rec+8 => $0808。读指令在 bank0 文件里就是 B9 08 08 / BD 08 08 / AD 08 08
pats = {
    'LDA $0808,Y': b'\xb9\x08\x08',
    'LDA $0808,X': b'\xbd\x08\x08',
    'LDA $0808  ': b'\xad\x08\x08',
    'STA $0808,Y': b'\x99\x08\x08',
    'STA $0808,X': b'\x9d\x08\x08',
    'STA $0808  ': b'\x8d\x08\x08',
}
for name, p in pats.items():
    hits = [m.start() for m in re.finditer(re.escape(p), rom)]
    print('%-12s count=%-3d %s' % (name, len(hits), ' '.join(hex(h) for h in hits)))
