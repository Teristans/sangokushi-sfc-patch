# -*- coding: utf-8 -*-
"""
生成 v8.5：v8.2 基线（无排序）+ 破壊计信息框显示兵法

用户决定（2026-12-10）
--------------------
1. 不要排序：v8.3/v8.4 的「政治降序」会影响全部 66 处 JSL $01:C9CF，
   即所有选将界面，用户否决 → v8.5 从 v8.2 起，零排序改动。
2. 消略信息框那格：扇動/引抜/離間 显示政治（v8.1 已生效，保持不动），
   破壊 显示兵法。

为什么是「选中时重刷」
--------------------
信息框由例程 C（0x709E，窄字 8px，字段 体力0x0C 攻撃0x18 忠誠0x24 兵数0x2E
人徳0x3E 統率0x48 政治0x54 レベル0x60 士気0x6A 機動0x76 武器0x7C..0x88）
绘制，v7.3 把 0x54 格改成读 $0807（政治）。但那块面板在「军略阶段选武将」时
就画好了（$75 在 0x2EAE 才写进 $0139），早于选「策略→四支」，所以无法按
「当前计略」分流。唯一可行做法：玩家选中某一支的那一刻，把 0x54 那一格重刷。

重刷做三件事（全部可跨 bank，因为 D9FD / 8F23 都以 RTL 结尾）：
    1. $0750/$0752 写标签（政治 0x1A2/0x1B9，兵法 0x1A4/0x1B2）
    2. JSL $01:D9FD 把属性值写成字符到 $0700+0x54
    3. STZ $0290 / LDX #$90 / LDA #$0700 / JSL $00:8F23 上传 VRAM
       （完全照抄 0x793D 那段原版序列）

落点
----
四支入口（JP / CHT 差 8 字节）：
    離間 0x2EB3 / 0x2EAB   扇動 0x2EED / 0x2EE5
    破壊 0x2F32 / 0x2F2A   引抜 0x2F5F / 0x2F57
原 5 字节都是 A2 09 8E 40 21（LDX #$09; STX $2140），换成 JML + NOP。
插桩放 $18:B430（兵法版）与 $18:B480（政治版），文件 0xC3430 / 0xC3480。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sangokushi import fix_checksum, make_ips, apply_ips, checksum_state

JP_IN = r'D:/Games/SFC/Sangokushi1_Balance_v8.2.sfc'
CHT_IN = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.2.sfc'
JP_OUT = r'D:/Games/SFC/Sangokushi1_Balance_v8.5.sfc'
CHT_OUT = r'D:/Games/SFC/Sangokushi1_CHT_Balance_v8.5.sfc'
IPS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'patches', 'balance')

SHIM_BANK = 0x18
SHIM_ADDR_MIL = 0xB430      # 兵法版
SHIM_ADDR_POL = 0xB480      # 政治版

ENTRY_KEY = bytes([0xA2, 0x09, 0x8E, 0x40, 0x21])   # LDX #$09; STX $2140

CFG = {
    'JP': dict(
        src=JP_IN, out=JP_OUT, jsl_fmt=0xD9FD, ips='jp_balance_v8.5.ips',
        # (入口地址, 是否兵法)
        entries=[(0x2EB3, False), (0x2EED, False), (0x2F32, True), (0x2F5F, False)],
    ),
    'CHT': dict(
        src=CHT_IN, out=CHT_OUT, jsl_fmt=0xD9F8, ips='cht_balance_v8.5.ips',
        entries=[(0x2EAB, False), (0x2EE5, False), (0x2F2A, True), (0x2F57, False)],
    ),
}


def off_of(addr, bank):
    return (bank << 15) + (addr - 0x8000)


def build_shim(jsl_fmt, ret_addr, military):
    """military=True → 兵法版（标签 0x1A4/0x1B2，读 $0806）
       military=False → 政治版（标签 0x1A2/0x1B9，读 $0807）
    """
    s = bytearray()
    s += b'\x08'                                  # PHP
    s += b'\xC2\x20'                              # REP #$20  A16
    s += b'\xA9' + (b'\xA4\x01' if military else b'\xA2\x01')   # 兵/政
    s += b'\x8D\x50\x07'                          # STA $0750
    s += b'\xA9' + (b'\xB2\x01' if military else b'\xB9\x01')   # 法/治
    s += b'\x8D\x52\x07'                          # STA $0752
    # Y = $0139 * 22 = 16*x + 4*x + 2*x
    s += b'\xAD\x39\x01'                          # LDA $0139
    s += b'\x29\xFF\x00'                          # AND #$00FF（防高位残留把 Y 算飞）
    s += b'\x85\x10'                              # STA $10      (x)
    s += b'\x0A'                                  # ASL
    s += b'\x85\x14'                              # STA $14      (2x)
    s += b'\x0A'                                  # ASL
    s += b'\x85\x12'                              # STA $12      (4x)
    s += b'\x0A\x0A'                              # ASL ASL      (16x)
    s += b'\x18'                                  # CLC
    s += b'\x65\x12'                              # ADC $12      (20x)
    s += b'\x18'                                  # CLC
    s += b'\x65\x14'                              # ADC $14      (22x)
    s += b'\xA8'                                  # TAY
    s += b'\xB9' + (b'\x06\x08' if military else b'\x07\x08')   # LDA $0806/07,Y
    s += b'\xC2\x10'                              # REP #$10  X16
    s += b'\xA2\x54\x00'                          # LDX #$0054
    s += bytes([0x22, jsl_fmt & 0xFF, jsl_fmt >> 8, 0x01])      # JSL $01:D9xx
    # 照抄 0x793D：SEP #$10; STZ $0290; LDX #$90; LDA #$0700; JSL $00:8F23
    s += b'\xE2\x10'
    s += b'\x9C\x90\x02'
    s += b'\xA2\x90'
    s += b'\xA9\x00\x07'
    s += b'\x22\x23\x8F\x00'
    s += b'\x28'                                  # PLP
    s += ENTRY_KEY                                 # 重放 LDX #$09; STX $2140
    s += bytes([0x5C, ret_addr & 0xFF, ret_addr >> 8, 0x00])    # JML $00:ret
    return bytes(s)


def build_one(tag):
    cfg = CFG[tag]
    rom = bytearray(open(cfg['src'], 'rb').read())
    orig = bytes(rom)

    shim_mil = build_shim(cfg['jsl_fmt'], 0, True)      # ret 稍后按入口填
    # 两段插桩的 ret 不同，需要按用到的入口分别生成：
    # 兵法版只给破壊用，政治版给其余三支用（各自 ret 不同）→ 每支一份代码
    # 为节省空间：把 ret 作为参数，按入口生成到不同地址。
    f_mil = off_of(SHIM_ADDR_MIL, SHIM_BANK)
    f_pol = off_of(SHIM_ADDR_POL, SHIM_BANK)
    assert all(b == 0xFF for b in rom[f_mil:f_pol + 0x100]), '插桩区不干净'

    # 每支入口一份独立插桩：政治版三支共用不了不同 ret，这里按入口逐个生成
    slots = []
    cur = SHIM_ADDR_MIL
    for addr, mil in cfg['entries']:
        ret = addr + len(ENTRY_KEY)
        code = build_shim(cfg['jsl_fmt'], ret, mil)
        slots.append((addr, mil, cur, code))
        cur += len(code) + 4                     # 留 4 字节间隔

    need = cur - SHIM_ADDR_MIL
    assert need <= 0x200, '插桩总长 %d 超出预留' % need

    for addr, mil, shim_addr, code in slots:
        f = off_of(shim_addr, SHIM_BANK)
        rom[f:f + len(code)] = code
        # 钩子
        assert bytes(rom[addr:addr + 5]) == ENTRY_KEY, \
            '%s 入口 %04X 不匹配: %s' % (tag, addr, rom[addr:addr + 5].hex(' '))
        rom[addr:addr + 4] = bytes([0x5C, shim_addr & 0xFF, shim_addr >> 8, SHIM_BANK])
        rom[addr + 4] = 0xEA                      # NOP 占住第 5 字节

    rom, _ = fix_checksum(bytes(rom))
    ok, s2 = checksum_state(rom)
    assert ok, '%s 校验和自检失败' % tag
    open(cfg['out'], 'wb').write(rom)

    diffs = [i for i in range(len(orig)) if orig[i] != rom[i]]
    segs = []
    if diffs:
        st = prev = diffs[0]
        for i in diffs[1:]:
            if i == prev + 1:
                prev = i
            else:
                segs.append((st, prev - st + 1))
                st = prev = i
        segs.append((st, prev - st + 1))

    ips = make_ips(orig, rom)
    ips_path = os.path.join(IPS_DIR, cfg['ips'])
    open(ips_path, 'wb').write(ips)
    back = apply_ips(orig, ips)
    assert back == rom, '%s IPS 回打不一致' % tag

    print('=== %s ===' % tag)
    print('  checksum 0x%04X   差异 %d 字节 / %d 段   IPS %dB'
          % (s2, len(diffs), len(segs), len(ips)))
    for addr, mil, shim_addr, code in slots:
        print('  %-4s %04X -> $%02X:%04X (%dB, ret=%04X)'
              % ('兵法' if mil else '政治', addr, SHIM_BANK, shim_addr, len(code), addr + 5))
        print('        %s' % code.hex(' '))
    return rom, s2


if __name__ == '__main__':
    for t in ('JP', 'CHT'):
        build_one(t)
