# -*- coding: utf-8 -*-
"""
v8.7：破壊计的信息框显示「兵法」，其余三支显示「政治」。

与 v8.6 的差别（v8.6 判据失效）
------------------------------
v8.6 让例程 C 读 $010B（游戏自己的窗口号）来决定显示哪一项。
但 $010B 只由开窗例程 $C59B 写，而 $C59B 开头是

    BIT $0123 ; BPL -> RTS

$0123 的 bit15 = 0 时直接返回，窗口号根本没有写进 $010B。
所以例程 C 读到的永远是旧值，四支一律走「政治」分支 —— 实机就是这样。

v8.7 改为「入口写标记 + 画面板时读标记」：
  * 四支入口（确认某一支的那一刻）先把标记 $1E80 写成该支的窗口号；
  * 例程 C 画 0x54 格时读 $1E80，== $0D（破壊）就画「兵法」，否则画「政治」。

入口在「选武将」之前执行（先选计略，再选执行武将），所以画面板时标记已经就位。
标记用长寻址 $00:1E80，不受 DBR 影响；$1E80 在 WRAM 里对 ROM 零引用。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sangokushi import fix_checksum, make_ips

JP_SRC = r'D:/Games/SFC/Sangokushi1_Balance_v8.2.sfc'
CT_SRC = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.2.sfc'
JP_ORIG = r'D:/Games/SFC/Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'
CT_ORIG = r'D:/Games/SFC/横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'
JP_OUT = r'D:/Games/SFC/Sangokushi1_Balance_v8.7.sfc'
CT_OUT = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.7.sfc'
IPS_DIR = r'C:/Users/Smart/WorkBuddy/2026-12-06-09-11-09/repo/patches/balance'

SHIM_BANK = 0x18
CELL_SHIM = 0xB430           # 例程 C 用（文件 0xC3430）
ENTRY_SHIMS = {              # 各支入口用
    '離間': 0xB480,
    '扇動': 0xB4A0,
    '破壊': 0xB4C0,
    '引抜': 0xB4E0,
}
MARK = 0x1E60                # WRAM 标记位（ROM 里零引用；$1E17 部队表尾 / $1F00 栈底之间）

# 0x54 格的标签字（窄字库，原版自带）
LABEL_POL = (0x01A2, 0x01B9)   # 政 治
LABEL_MIL = (0x01A4, 0x01B2)   # 兵 法


def build_cell_shim(d9f):
    """例程 C 的 0x54 格：按标记 $1E80 选标签与属性。"""
    s = b''
    s += b'\x08'                 # PHP
    s += b'\xC2\x20'             # REP #$20  (A 16 位)
    s += b'\xDA'                 # PHX
    s += b'\x5A'                 # PHY
    s += b'\xAF' + bytes([MARK & 0xFF, MARK >> 8, 0x00])   # LDA $00:MARK（长寻址，不看 DBR）
    s += b'\x29\xFF\x00'         # AND #$00FF
    s += b'\xC9\x0D\x00'         # CMP #$000D
    s += b'\xD0\x1B'             # BNE -> 政治分支
    # ---- 兵法分支（破壊）----
    s += b'\xA9' + bytes([LABEL_MIL[0] & 0xFF, LABEL_MIL[0] >> 8]) + b'\x8D\x50\x07'
    s += b'\xA9' + bytes([LABEL_MIL[1] & 0xFF, LABEL_MIL[1] >> 8]) + b'\x8D\x52\x07'
    s += b'\xB9\x06\x08'         # LDA $0806,Y（兵法）
    s += b'\x29\xFF\x00'         # AND #$00FF
    s += b'\xA2\x54\x00'         # LDX #$0054
    s += b'\x22' + bytes(d9f) + b'\x01'  # JSL $01:D9xx
    s += b'\x80\x19'             # BRA -> 尾部
    # ---- 政治分支 ----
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
    return s


def build_entry_shim(win, ret_file):
    """入口：把窗口号写进标记，然后重放原来的音效两条指令并跳回。

    ret_file 是「文件偏移」形式的下一条指令地址。四支入口都落在
    文件 0x2Exx（< 0x8000），只能经 bank 0 的 $8000+ 访问，
    所以返回地址是 $00:(ret_file + 0x8000)，不是 $01:ret_file。
    """
    ret = ret_file + 0x8000
    s = b''
    s += b'\x08'                 # PHP
    s += b'\xC2\x20'             # REP #$20
    s += b'\xA9' + bytes([win, 0x00])          # LDA #$00NN
    s += b'\x8F' + bytes([MARK & 0xFF, MARK >> 8, 0x00])   # STA $00:MARK
    s += b'\x28'                 # PLP
    s += b'\xA2\x09'             # LDX #$09   （原指令）
    s += b'\x8E\x40\x21'         # STX $2140  （原指令）
    s += b'\x5C' + bytes([ret & 0xFF, ret >> 8, 0x00])      # JML $00:入口+5
    assert len(s) == 20, len(s)
    return s


def patch(src, orig, dst, cell, d9f, entries, tag):
    rom = bytearray(open(src, 'rb').read())

    # 1) 例程 C 的 0x54 格（10 字节）-> JSL 插桩 + 6 x NOP
    assert rom[cell:cell + 10] == bytes([0xB9, 0x07, 0x08, 0xA2, 0x54, 0x00,
                                         0x22, d9f[0], d9f[1], 0x01]), rom[cell:cell + 10].hex(' ')
    rom[cell:cell + 4] = bytes([0x5C, CELL_SHIM & 0xFF, CELL_SHIM >> 8, SHIM_BANK])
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
    ips_path = os.path.join(IPS_DIR, '%s_balance_v8.7.ips' % ('jp' if tag == 'JP' else 'cht'))
    open(ips_path, 'wb').write(ips)

    print('=== %s ===' % tag)
    print('  0x54 格 %04X: %s -> %s' % (cell, bytes([0xB9, 0x07, 0x08, 0xA2, 0x54, 0x00,
                                                     0x22, d9f[0], d9f[1], 0x01]).hex(' '),
                                      fixed[cell:cell + 10].hex(' ')))
    for name, addr in entries.items():
        print('  %-4s %04X -> JML $%02X:%04X   (标记 #$%02X)' % (name, addr, SHIM_BANK, ENTRY_SHIMS[name], wins[name]))
    print('  插桩: 例程C @%06X (%dB)，入口 %s' % (off_cell, len(build_cell_shim(d9f)),
          ', '.join('%s@%06X' % (k, v) for k, v in offs.items())))
    print('  checksum 0x%04X  IPS %dB -> %s' % (total, len(ips), os.path.basename(ips_path)))
    return fixed


def main():
    jp = patch(JP_SRC, JP_ORIG, JP_OUT, 0x70E3, (0xFD, 0xD9),
               {'離間': 0x2EB3, '扇動': 0x2EED, '破壊': 0x2F32, '引抜': 0x2F5F}, 'JP')
    ct = patch(CT_SRC, CT_ORIG, CT_OUT, 0x70D3, (0xF8, 0xD9),
               {'離間': 0x2EAB, '扇動': 0x2EE5, '破壊': 0x2F2A, '引抜': 0x2F57}, 'CHT')


if __name__ == '__main__':
    main()
