#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
probeB：把例程 C（信息框）的 6 个数值格临时改成直接显示 6 个候选状态变量。

用途：确定「離間 / 扇動 / 破壊 / 引抜」四支计略在选目标时，哪个变量不同。
基线：v8.2 成品（原版 + 破坏罚项修复），不破坏任何别的东西。

  格        原代码              改成                含义
  体力0C    B9 04 08            AD 1C 04     LDA $041C   命令 ID
  攻撃18    B9 05 08            AD 22 04     LDA $0422   菜单项辅助值
  人徳3E    B9 09 08            AD 26 04     LDA $0426   菜单数组游标
  統率48    B9 0C 08            AD 24 04     LDA $0424   菜单项数
  政治54    B9 07 08            AD 20 04     LDA $0420   ★ 当前菜单项编号
  士気6A    B9 0F 08            AD 60 1E     LDA $1E60   v8.8 用过的标记（应恒为 0）

三个字节一一对应，指令长度不变，不需要 NOP 填充。
"""
import hashlib
import os

SRC = r'D:/Games/SFC/Sangokushi1_Balance_v8.2.sfc'
DST = r'D:/Games/SFC/Sangokushi1_probeB.sfc'

# (偏移, 原 3 字节, 新 3 字节, 说明)
PATCHES = [
    (0x70B1, 'b9 04 08', 'ad 1c 04', '体力格  <- $041C  命令 ID'),
    (0x70BB, 'b9 05 08', 'ad 22 04', '攻撃格  <- $0422'),
    (0x70CF, 'b9 09 08', 'ad 26 04', '人徳格  <- $0426  菜单游标'),
    (0x70D9, 'b9 0c 08', 'ad 24 04', '統率格  <- $0424  菜单项数'),
    (0x70E3, 'b9 07 08', 'ad 20 04', '政治格  <- $0420  当前菜单项编号 ★'),
    (0x70F7, 'b9 0f 08', 'ad 60 1e', '士気格  <- $1E60'),
]


def main():
    rom = bytearray(open(SRC, 'rb').read())
    print('源 ROM %s  %d 字节' % (os.path.basename(SRC), len(rom)))

    for off, old_hex, new_hex, note in PATCHES:
        old = bytes.fromhex(old_hex.replace(' ', ''))
        new = bytes.fromhex(new_hex.replace(' ', ''))
        assert len(old) == len(new) == 3, note
        cur = bytes(rom[off:off + 3])
        assert cur == old, '%06X 期望 %s 实际 %s (%s)' % (off, old.hex(' '), cur.hex(' '), note)
        rom[off:off + 3] = new
        print('  %06X  %s -> %s   %s' % (off, old.hex(' '), new.hex(' '), note))

    # 校验和：清 4B 后 sum+0x1FE 取低 16 位，补码存 0x7FDC
    rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
    s = (sum(rom) + 0x1FE) & 0xFFFF
    c = s ^ 0xFFFF
    rom[0x7FDC] = s & 0xFF
    rom[0x7FDD] = s >> 8
    rom[0x7FDE] = c & 0xFF
    rom[0x7FDF] = c >> 8

    open(DST, 'wb').write(rom)
    d = open(DST, 'rb').read()
    print('\n输出 %s  %d 字节' % (DST, len(d)))
    print('checksum 0x%04X  complement 0x%04X  MD5 %s'
          % (s, c, hashlib.md5(d).hexdigest()))

    # 与原版差异段统计
    orig = open(r'D:/Games/SFC/Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc', 'rb').read()
    segs, i, n = [], 0, len(d)
    while i < n:
        if orig[i] != d[i]:
            j = i
            while j < n and orig[j] != d[j]:
                j += 1
            segs.append(j - i)
            i = j
        else:
            i += 1
    print('与原版差 %d 段 / %d 字节' % (len(segs), sum(segs)))


if __name__ == '__main__':
    main()
