# -*- coding: utf-8 -*-
"""
v8.8：修 v8.7 的两个致命 bug（实机「选任一计略就花屏死机」）。

v8.7 的 bug
-----------
1) 例程 C 的钩子写成了 `5C xx xx 18`（JML），而插桩末尾是 `6B`（RTL）。
   JML 不压返回地址，RTL 从栈上弹出一个垃圾值当 PC —— 一进计略选将界面
   就开始画信息框，立刻跑飞，表现就是花屏+死机。四处钩子只有这一处是
   JSL 的调用点（原文 `22 FD D9 01` 就是 JSL），所以必须用 `22`。
   （对照：v8.6 同一位置写的是 `22`，所以 v8.6 不崩，只是功能不生效。）

2) 入口 shim 为了写标记用了 LDA，把进入时的 A 破坏了。
   入口 0x2EAE 是 `A5 75 / 8D 39 01`（LDA $75; STA $0139），后续 JSL 判定
   例程可能还要用 A。现在改成 REP #$20 后 PHA ... PLA，原样归还。

保持不变
--------
* 标记仍是 $1E60（WRAM 空白区，快照 $1E18-$1F20 全 0，ROM 零引用）。
* 判据仍是「入口写标记、例程 C 画 0x54 格时读标记」：== $0D（破壊）画
  「兵法」+ $0806，否则画「政治」+ $0807。不动排序，保持原版 ID 顺序。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sangokushi import fix_checksum, make_ips

JP_SRC = r'D:/Games/SFC/Sangokushi1_Balance_v8.2.sfc'
CT_SRC = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.2.sfc'
JP_ORIG = r'D:/Games/SFC/Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'
CT_ORIG = r'D:/Games/SFC/横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'
JP_OUT = r'D:/Games/SFC/Sangokushi1_Balance_v8.8.sfc'
CT_OUT = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.8.sfc'
IPS_DIR = r'C:/Users/Smart/WorkBuddy/2026-12-06-09-11-09/repo/patches/balance'

SHIM_BANK = 0x18
CELL_SHIM = 0xB430           # 例程 C 用（文件 0xC3430），JSL 进入
ENTRY_SHIMS = {              # 各支入口用，JML 进入
    '離間': 0xB480,
    '扇動': 0xB4A0,
    '破壊': 0xB4C0,
    '引抜': 0xB4E0,
}
MARK = 0x1E60                # WRAM 标记位（$1E18-$1F20 快照全 0）

LABEL_POL = (0x01A2, 0x01B9)   # 政 治（窄字库，原版自带）
LABEL_MIL = (0x01A4, 0x01B2)   # 兵 法


def build_cell_shim(d9f):
    """例程 C 的 0x54 格。例程 C 全程 M=16 / X=16（原文到处是 3 字节立即数），
    这里 PHP 保存上下文，REP #$20 明确 16 位，末尾 PLP 原样恢复。"""
    s = b''
    s += b'\x08'                 # PHP
    s += b'\xC2\x20'             # REP #$20
    s += b'\xDA'                 # PHX
    s += b'\x5A'                 # PHY
    s += b'\xAF' + bytes([MARK & 0xFF, MARK >> 8, 0x00])   # LDA $00:MARK
    s += b'\x29\xFF\x00'         # AND #$00FF
    s += b'\xC9\x0D\x00'         # CMP #$000D
    s += b'\xD0\x1B'             # BNE -> 政治分支
    # ---- 兵法（破壊）----
    s += b'\xA9' + bytes([LABEL_MIL[0] & 0xFF, LABEL_MIL[0] >> 8]) + b'\x8D\x50\x07'
    s += b'\xA9' + bytes([LABEL_MIL[1] & 0xFF, LABEL_MIL[1] >> 8]) + b'\x8D\x52\x07'
    s += b'\xB9\x06\x08'         # LDA $0806,Y（兵法）
    s += b'\x29\xFF\x00'
    s += b'\xA2\x54\x00'         # LDX #$0054
    s += b'\x22' + bytes(d9f) + b'\x01'   # JSL $01:D9xx
    s += b'\x80\x19'             # BRA -> 尾部
    # ---- 政治 ----
    s += b'\xA9' + bytes([LABEL_POL[0] & 0xFF, LABEL_POL[0] >> 8]) + b'\x8D\x50\x07'
    s += b'\xA9' + bytes([LABEL_POL[1] & 0xFF, LABEL_POL[1] >> 8]) + b'\x8D\x52\x07'
    s += b'\xB9\x07\x08'         # LDA $0807,Y（政治）
    s += b'\x29\xFF\x00'
    s += b'\xA2\x54\x00'
    s += b'\x22' + bytes(d9f) + b'\x01'
    # ---- 尾部 ----
    s += b'\x7A'                 # PLY
    s += b'\xFA'                 # PLX
    s += b'\x28'                 # PLP
    s += b'\x6B'                 # RTL
    assert len(s) == 73, len(s)
    # 分支目标自检：BNE 的下一条 +0x1B 必须正好落在政治分支首字节（0xA9）
    i_bne = 15                   # 0x08/0xC2 0x20/0xDA/0x5A/0xAF..(4)/0x29..(3)/0xC9..(3) = 15
    assert i_bne + 2 + 0x1B == 44, i_bne + 2 + 0x1B
    assert s[44] == 0xA9, hex(s[44])
    # BRA 的下一条 +0x19 必须正好落在尾部 PLY（0x7A）
    i_bra = 42
    assert i_bra + 2 + 0x19 == 69, i_bra + 2 + 0x19
    assert s[69] == 0x7A, hex(s[69])
    return s


def build_entry_shim(win, ret_file):
    """入口：写标记后重放原来的音效两条指令并跳回，A 原样归还。

    ret_file 是文件偏移形式的下一条指令地址。四支入口落在文件 0x2Exx
    (< 0x8000)，只能经 bank 0 访问，所以返回地址是 $00:(ret_file+0x8000)。
    这里用 JML 走、JML 回，不碰栈（入口处栈上可能有调用者的返回地址）。
    """
    ret = ret_file + 0x8000
    s = b''
    s += b'\x08'                 # PHP
    s += b'\xC2\x20'             # REP #$20
    s += b'\x48'                 # PHA          （压 16 位原 A）
    s += b'\xA9' + bytes([win, 0x00])          # LDA #$00NN
    s += b'\x8F' + bytes([MARK & 0xFF, MARK >> 8, 0x00])   # STA $00:MARK
    s += b'\x68'                 # PLA          （原样归还 A）
    s += b'\x28'                 # PLP
    s += b'\xA2\x09'             # LDX #$09   （原指令）
    s += b'\x8E\x40\x21'         # STX $2140  （原指令）
    s += b'\x5C' + bytes([ret & 0xFF, ret >> 8, 0x00])      # JML $00:ret
    assert len(s) == 22, len(s)
    return s


def patch(src, orig, dst, cell, d9f, entries, tag):
    rom = bytearray(open(src, 'rb').read())

    # 1) 例程 C 的 0x54 格（10 字节）-> JSL 插桩 + 6 x NOP
    expect = bytes([0xB9, 0x07, 0x08, 0xA2, 0x54, 0x00,
                    0x22, d9f[0], d9f[1], 0x01])
    assert rom[cell:cell + 10] == expect, rom[cell:cell + 10].hex(' ')
    # 0x22 = JSL（压 3 字节返回地址，与插桩末尾的 RTL 配对）；0x5C 是 JML，会崩
    rom[cell:cell + 4] = bytes([0x22, CELL_SHIM & 0xFF, CELL_SHIM >> 8, SHIM_BANK])
    rom[cell + 4:cell + 10] = b'\xEA' * 6

    # 2) 四支入口（各 5 字节 A2 09 8E 40 21）-> JML 插桩 + NOP
    for name, addr in entries.items():
        assert rom[addr:addr + 5] == bytes([0xA2, 0x09, 0x8E, 0x40, 0x21]), \
            '%s @%04X: %s' % (name, addr, rom[addr:addr + 5].hex(' '))
        sh = ENTRY_SHIMS[name]
        rom[addr:addr + 4] = bytes([0x5C, sh & 0xFF, sh >> 8, SHIM_BANK])
        rom[addr + 4] = 0xEA

    # 3) 写插桩主体
    def put(addr, blob):
        off = 0xC0000 + (addr - 0x8000)
        assert all(b == 0xFF for b in rom[off:off + len(blob)]), '目标区非空 @%06X' % off
        rom[off:off + len(blob)] = blob
        return off

    off_cell = put(CELL_SHIM, build_cell_shim(d9f))
    wins = {'離間': 0x06, '扇動': 0x0B, '破壊': 0x0D, '引抜': 0x0F}
    offs = {}
    for name, addr in entries.items():
        offs[name] = put(ENTRY_SHIMS[name], build_entry_shim(wins[name], addr + 5))

    fixed, total = fix_checksum(bytes(rom))
    open(dst, 'wb').write(fixed)
    ips = make_ips(open(orig, 'rb').read(), fixed)
    ips_path = os.path.join(IPS_DIR, '%s_balance_v8.8.ips' % ('jp' if tag == 'JP' else 'cht'))
    open(ips_path, 'wb').write(ips)

    print('=== %s ===' % tag)
    print('  0x54 格 %04X: %s' % (cell, expect.hex(' ')))
    print('               -> %s' % fixed[cell:cell + 10].hex(' '))
    for name, addr in entries.items():
        print('  %-4s %04X -> JML $%02X:%04X   (标记 #$%02X)'
              % (name, addr, SHIM_BANK, ENTRY_SHIMS[name], wins[name]))
    print('  插桩: 例程C @%06X (%dB, JSL 进入), 入口 %s' % (
        off_cell, len(build_cell_shim(d9f)),
        ', '.join('%s@%06X(%dB)' % (k, v, 22) for k, v in offs.items())))
    print('  checksum 0x%04X  IPS %dB -> %s' % (total, len(ips), os.path.basename(ips_path)))
    return fixed


def main():
    patch(JP_SRC, JP_ORIG, JP_OUT, 0x70E3, (0xFD, 0xD9),
          {'離間': 0x2EB3, '扇動': 0x2EED, '破壊': 0x2F32, '引抜': 0x2F5F}, 'JP')
    patch(CT_SRC, CT_ORIG, CT_OUT, 0x70D3, (0xF8, 0xD9),
          {'離間': 0x2EAB, '扇動': 0x2EE5, '破壊': 0x2F2A, '引抜': 0x2F57}, 'CHT')


if __name__ == '__main__':
    main()
