# -*- coding: utf-8 -*-
"""v8.6: 破壊计的信息框显示「兵法」，其余三支显示「政治」。

背景（静态逆向结论）
- 信息框由例程 C 绘制：bank0 $F0A0（文件 0x70A0），窄字 8px。
  它把表 C（$18:98C2，69 word）复制到 $0700，然后逐格写数值，最后上传 VRAM。
- 74 号格（0x54）是「政治/兵法」那一格：标签占 $0750/$0752，数值由
  `LDX #$0054; JSL $01:D9FD` 写成字符。
- 游戏自己用 $010B 存「当前窗口号」，$01:8075 有一张按窗口号分派的跳转表：
    離間 06 -> $8292 / 扇動 0B -> $8400 / 破壊 0D -> $84AE / 引抜 0F -> $8576
  窗口号由 $00:C59B（开窗例程）用 STX $010B 写入，且全屏幕重绘（$C4A0）不会清它。

做法
- 把 0x54 格那 10 字节换成 `JSL $18:B430` + 6×NOP。
- 插桩 $18:B430（文件 0xC3430，67 字节）：
    $010B == 0x0D ? 兵法（标签 0x1A4/0x1B2，值 $0806）: 政治（标签 0x1A2/0x1B9，值 $0807）
  然后照常 JSL $01:D9FD 写字符，由例程 C 原有的尾部统一上传。
- 不新增任何上传、不改任何其它界面。

基线：v8.2（= v8.1 + 破壊兵数罚项修复），不含 v8.3/v8.4 的排序、也不含 v8.5 的入口钩。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from sangokushi import fix_checksum, make_ips                     # noqa: E402

SHIM_FILE_OFF = 0xC3430
SHIM_ADDR = 0xB430
SHIM_BANK = 0x18


def build_shim(d9):
    """d9 = $01:D9FD(日) / $01:D9F8(繁)。返回 67 字节插桩。"""
    b = bytearray()
    b += b'\x08'                      # PHP
    b += b'\xDA'                      # PHX
    b += b'\x5A'                      # PHY
    b += b'\xAD\x0B\x01'              # LDA $010B
    b += b'\xC9\x0D\x00'              # CMP #$000D   (破壊窗口)
    b += b'\xD0\x1B'                  # BNE POL      (-> +0x1B)
    b += b'\xA9\xA4\x01'              # LDA #$01A4   「兵」
    b += b'\x8D\x50\x07'              # STA $0750
    b += b'\xA9\xB2\x01'              # LDA #$01B2   「法」
    b += b'\x8D\x52\x07'              # STA $0752
    b += b'\xB9\x06\x08'              # LDA $0806,Y  兵法
    b += b'\x29\xFF\x00'              # AND #$00FF
    b += b'\xA2\x54\x00'              # LDX #$0054
    b += bytes([0x22, d9 & 0xFF, d9 >> 8, 0x01])   # JSL $01:D9FD
    b += b'\x80\x19'                  # BRA DONE
    # POL:
    b += b'\xA9\xA2\x01'              # LDA #$01A2   「政」
    b += b'\x8D\x50\x07'              # STA $0750
    b += b'\xA9\xB9\x01'              # LDA #$01B9   「治」
    b += b'\x8D\x52\x07'              # STA $0752
    b += b'\xB9\x07\x08'              # LDA $0807,Y  政治
    b += b'\x29\xFF\x00'              # AND #$00FF
    b += b'\xA2\x54\x00'              # LDX #$0054
    b += bytes([0x22, d9 & 0xFF, d9 >> 8, 0x01])   # JSL $01:D9FD
    # DONE:
    b += b'\x7A'                      # PLY
    b += b'\xFA'                      # PLX
    b += b'\x28'                      # PLP
    b += b'\x6B'                      # RTL
    return bytes(b)


def patch(src, orig, dst, cell, d9, tag):
    rom = bytearray(open(src, 'rb').read())

    expect = bytes([0xB9, 0x07, 0x08, 0xA2, 0x54, 0x00, 0x22, d9 & 0xFF, d9 >> 8, 0x01])
    assert rom[cell:cell + 10] == expect, '%s: 0x54 格字节不符 %s' % (tag, rom[cell:cell + 10].hex(' '))

    shim = build_shim(d9)
    assert len(shim) == 67, len(shim)
    assert all(x == 0xFF for x in rom[SHIM_FILE_OFF:SHIM_FILE_OFF + len(shim)]), '%s: 插桩区非空' % tag
    rom[SHIM_FILE_OFF:SHIM_FILE_OFF + len(shim)] = shim

    # BNE POL 落点自检：9 -> 11+0x1B = 38；BRA DONE：36 -> 38+0x19 = 63
    assert 11 + shim[10] == 38 and 38 + shim[37] == 63, '分支落点错'

    rom[cell:cell + 4] = bytes([0x22, SHIM_ADDR & 0xFF, SHIM_ADDR >> 8, SHIM_BANK])
    rom[cell + 4:cell + 10] = b'\xEA' * 6

    fixed, s = fix_checksum(bytes(rom))
    open(dst, 'wb').write(fixed)
    print('%s: %s -> %s  校验和 0x%04X' % (tag, os.path.basename(src), os.path.basename(dst), s))

    ips = make_ips(open(orig, 'rb').read(), fixed)   # IPS 一律以原版为基线
    return fixed, ips, s


def main():
    JP_SRC = r'D:/Games/SFC/Sangokushi1_Balance_v8.2.sfc'
    CT_SRC = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.2.sfc'
    JP_OUT = r'D:/Games/SFC/Sangokushi1_Balance_v8.6.sfc'
    CT_OUT = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.6.sfc'

    JP_ORIG = r'D:/Games/SFC/Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'
    CT_ORIG = r'D:/Games/SFC/横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'
    jp, jp_ips, jp_s = patch(JP_SRC, JP_ORIG, JP_OUT, 0x70E3, 0xD9FD, 'JP ')
    ct, ct_ips, ct_s = patch(CT_SRC, CT_ORIG, CT_OUT, 0x70D3, 0xD9F8, 'CHT')

    open(os.path.join(HERE, '..', 'patches', 'balance', 'jp_balance_v8.6.ips'), 'wb').write(jp_ips)
    open(os.path.join(HERE, '..', 'patches', 'balance', 'cht_balance_v8.6.ips'), 'wb').write(ct_ips)
    print('IPS: jp %d B / cht %d B' % (len(jp_ips), len(ct_ips)))

    for tag, org, new in (('JP ', JP_SRC, JP_OUT), ('CHT', CT_SRC, CT_OUT)):
        a = open(org, 'rb').read()
        b = open(new, 'rb').read()
        segs = []
        i = 0
        while i < len(a):
            if a[i] != b[i]:
                j = i
                while j < len(a) and a[j] != b[j]:
                    j += 1
                segs.append((i, j - i))
                i = j
            else:
                i += 1
        print('%s 差异 %d 段 / %d 字节: %s' % (tag, len(segs), sum(l for _, l in segs),
              ' '.join('%06Xx%d' % s for s in segs)))


if __name__ == '__main__':
    main()
