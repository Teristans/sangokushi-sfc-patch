#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v8.9：让「破壊」那支的武将信息框显示「兵法」，其余三支（離間 / 扇動 / 引抜）显示「政治」。

做法（只有一处钩子 + 一段插桩，不写任何标记）：

  判据 = $0422。这是游戏自己的「计略子菜单」动作码：
      子菜单定义表 @文件 0x2E8A（繁中 0x2E82），每条目 3 字节 = word 标签指针 + byte 动作码
        離間 $AE96 : $64
        扇動 $AE9C : $68
        破壊 $AEA2 : $6C   ← 就是它
        引抜 $AEA8 : $6F
  菜单绘制例程 0x6C19-0x6C40 把「当前光标所指条目的动作码」写进 $0422；
  选定后这个值一直保留，直到下一个菜单项覆盖。所以计略目标选择期间读到的
  就是「当前是哪一支」。

  例程 C 画 0x54 那一格（政治）时：
      $0422 == $6C  → 标签写「兵法」$01A4/$01B2，值读 $0806（兵法）
      否则          → 标签写「政治」$01A2/$01B9，值读 $0807（政治）

  钩子必须用 JSL(22)——原文那 10 字节是 B9 07 08 A2 54 00 22 FD D9 01，末条就是 22，
  插桩以 RTL(6B) 收尾，必须配对。

基线：v8.2 成品（= 原版 + 破坏罚项修复 + 政治格），不触碰别的东西。
"""
import hashlib
import os

BASE = r'D:/Games/SFC'
SHIM_FILE = 0xC3430          # $18:B430 空白区
SHIM_BANK = 0x18

# 每一版： (名称, 基线, 输出, 钩点文件偏移, JSL 目标例程, 是否繁中)
JOBS = [
    ('JP',  'Sangokushi1_Balance_v8.2.sfc',     'Sangokushi1_Balance_v8.9.sfc',
     0x70E3, 0xD9FD, 'jp_balance_v8.9.ips', False),
    ('CHT', 'Sangokushi1_CHT_Balance_v8.2.sfc', 'Sangokushi1_CHT_Balance_v8.9.sfc',
     0x70D3, 0xD9F8, 'cht_balance_v8.9.ips', True),
]

HOOK_OLD = 'b9 07 08 a2 54 00 22'      # 末两字节是 JSL 的高/低，单独接


def build_cell_shim(d9_lo, d9_hi):
    """$0422 == $6C ? 兵法 : 政治  —— 返回插桩字节（RTL 收尾）"""
    s = bytearray()
    s += b'\x08'                      # PHP
    s += b'\xC2\x20'                  # REP #$20   (A/X/Y 16 位)
    s += b'\xDA'                      # PHX
    s += b'\x5A'                      # PHY
    s += b'\xAF\x22\x04\x00'          # LDA $00:0422   长寻址，不看 DBR
    s += b'\x29\xFF\x00'              # AND #$00FF
    s += b'\xC9\x6C\x00'              # CMP #$006C
    i_bne = len(s)
    s += b'\xD0\x00'                  # BNE -> 政治分支（位移待填）
    # ---- 兵法分支 ----
    s += b'\xA9\xA4\x01'              # LDA #$01A4 '兵'
    s += b'\x8D\x50\x07'              # STA $0750
    s += b'\xA9\xB2\x01'              # LDA #$01B2 '法'
    s += b'\x8D\x52\x07'              # STA $0752
    s += b'\xB9\x06\x08'              # LDA $0806,Y   -> 兵法值
    i_bra = len(s)
    s += b'\x80\x00'                  # BRA -> 公共段（位移待填）
    # ---- 政治分支 ----
    i_pol = len(s)
    s += b'\xA9\xA2\x01'              # LDA #$01A2 '政'
    s += b'\x8D\x50\x07'              # STA $0750
    s += b'\xA9\xB9\x01'              # LDA #$01B9 '治'
    s += b'\x8D\x52\x07'              # STA $0752
    s += b'\xB9\x07\x08'              # LDA $0807,Y   -> 政治值
    i_common = len(s)
    s += b'\x29\xFF\x00'              # AND #$00FF
    s += b'\xA2\x54\x00'              # LDX #$0054
    s += bytes([0x22, d9_lo, d9_hi, 0x01])   # JSL $01:D9xx  写数值字符
    s += b'\x7A'                      # PLY
    s += b'\xFA'                      # PLX
    s += b'\x28'                      # PLP
    s += b'\x6B'                      # RTL
    # 填分支位移（65816: 相对下一条指令）
    s[i_bne + 1] = (i_pol - (i_bne + 2)) & 0xFF
    s[i_bra + 1] = (i_common - (i_bra + 2)) & 0xFF
    assert i_bne + 2 + s[i_bne + 1] == i_pol
    assert i_bra + 2 + s[i_bra + 1] == i_common
    assert s[-1] == 0x6B
    return bytes(s)


def build_hook(shim_addr):
    """10 字节钩子：JSL $18:shim + 6×NOP"""
    b = bytes([0x22, shim_addr & 0xFF, shim_addr >> 8, SHIM_BANK]) + b'\xEA' * 6
    assert len(b) == 10
    return b


def ips_record(off, data):
    assert off < 0x1000000 and len(data) <= 0xFFFF
    r = off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    return r


def main():
    print('插桩长度 %d 字节' % len(build_cell_shim(0xFD, 0xD9)))

    for tag, base_name, out_name, hook_off, d9, ips_name, is_cht in JOBS:
        shim = build_cell_shim(d9 & 0xFF, d9 >> 8)
        src = os.path.join(BASE, base_name)
        rom = bytearray(open(src, 'rb').read())
        print('\n===== %s  基线 %s  %d 字节 =====' % (tag, base_name, len(rom)))

        # 1) 钩点核验
        cur = rom[hook_off:hook_off + 10]
        old = bytes.fromhex(HOOK_OLD.replace(' ', '')) + bytes([d9 & 0xFF, d9 >> 8, 0x01])
        assert cur == old, '%06X 期望 %s 实际 %s' % (hook_off, old.hex(' '), cur.hex(' '))
        hook = build_hook(0xB430)                 # $18:B430 的低 16 位
        rom[hook_off:hook_off + 10] = hook
        print('  钩点 %06X  %s -> %s' % (hook_off, old.hex(' '), hook.hex(' ')))

        # 2) 插桩落位（原有内容必须是 FF）
        assert all(x == 0xFF for x in rom[SHIM_FILE:SHIM_FILE + len(shim)]), '插桩区不是空白'
        rom[SHIM_FILE:SHIM_FILE + len(shim)] = shim
        print('  插桩 文件 %06X ($18:B430)  %d 字节' % (SHIM_FILE, len(shim)))

        # 3) 校验和
        rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
        s = (sum(rom) + 0x1FE) & 0xFFFF
        c = s ^ 0xFFFF
        rom[0x7FDC] = s & 0xFF
        rom[0x7FDD] = s >> 8
        rom[0x7FDE] = c & 0xFF
        rom[0x7FDF] = c >> 8

        dst = os.path.join(BASE, out_name)
        open(dst, 'wb').write(rom)
        d = open(dst, 'rb').read()

        # 4) 与原版差异
        orig_name = ('横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc' if is_cht
                     else 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc')
        orig = open(os.path.join(BASE, orig_name), 'rb').read()
        segs, i, n = [], 0, len(d)
        while i < n:
            if orig[i] != d[i]:
                j = i
                while j < n and orig[j] != d[j]:
                    j += 1
                segs.append((i, j))
                i = j
            else:
                i += 1
        print('  checksum 0x%04X  complement 0x%04X' % (s, c))
        print('  与原版差 %d 段 / %d 字节' % (len(segs), sum(j - i for i, j in segs)))
        print('  ROM MD5 %s' % hashlib.md5(d).hexdigest())

        # 5) IPS（以原版为基线；文件头 + 记录 + EOF）
        ips = bytearray(b'PATCH')
        for i, j in segs:
            ips += ips_record(i, d[i:j])
        ips += b'EOF'
        ips_path = os.path.join('..', 'patches', 'balance', ips_name)
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
