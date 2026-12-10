# -*- coding: utf-8 -*-
"""v8.3：在 v8.2 基础上加「计略选将列表按政治降序」插桩。

改动只有两类：
1) 插桩代码 107 字节 -> 文件 0xC3430（bank $18 地址 $B430，整段空白区）
2) 3 处钩子：JSL $01:C9CF -> JSL $18:B430
   日文 0x2E74（离间/扇动共用的建表）、0xB8A1（破坏内部重建）、0xB9E8（引抜内部重建）
   繁中 0x2E6C、0xB8A1、0xB9E8（后两处两版同址）

插桩内容：先调原 C9CF 建表（$046C 起每项 2 字节 ID，0xFFFF 结束，容量 8），
再对该表做冒泡排序，键 = 政治 $0807,X（X=ID*22），降序，相等不交换。
"""
import sys, os, struct, hashlib, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, r'C:\Users\Smart\WorkBuddy\2026-12-06-09-11-09\.workbuddy\tmp\sfc-逆向临时文件\脚本')

from sangokushi import fix_checksum, checksum_state, make_ips, apply_ips
import build_sort_shim as B

OUT = r'D:/Games/SFC'
IPS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'patches', 'balance')

SHIM_FILE = 0xC3430          # bank $18 addr $B430
SHIM_BASE = 0xB430
SHIM_BANK = 0x18

TARGETS = {
    'jp': {
        'src': os.path.join(OUT, 'Sangokushi1_Balance_v8.2.sfc'),
        'dst': os.path.join(OUT, 'Sangokushi1_Balance_v8.3.sfc'),
        'orig': os.path.join(OUT, 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'),
        'ips': os.path.join(IPS_DIR, 'jp_balance_v8.3.ips'),
        'hooks': [0x2E74, 0xB8A1, 0xB9E8],
    },
    'cht': {
        'src': os.path.join(OUT, 'Sangokushi1_CHT_Balance_v8.2.sfc'),
        'dst': os.path.join(OUT, 'Sangokushi1_CHT_Balance_v8.3.sfc'),
        'orig': os.path.join(OUT, '横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'),
        'ips': os.path.join(IPS_DIR, 'cht_balance_v8.3.ips'),
        'hooks': [0x2E6C, 0xB8A1, 0xB9E8],
    },
}

OLD_JSL = bytes([0x22, 0xCF, 0xC9, 0x01])   # JSL $01:C9CF
NEW_JSL = bytes([0x22, SHIM_BASE & 0xFF, SHIM_BASE >> 8, SHIM_BANK])


def build(tag):
    cfg = TARGETS[tag]
    rom = bytearray(open(cfg['src'], 'rb').read())
    shim, attr = B.build_shim(SHIM_BASE)
    assert SHIM_BASE + len(shim) <= 0xB500, '插桩超界'
    assert all(b == 0xFF for b in rom[SHIM_FILE:SHIM_FILE + len(shim) + 8]), '插桩区不空'

    for h in cfg['hooks']:
        assert rom[h:h + 4] == OLD_JSL, '%s:%06X 不是 JSL C9CF（实际 %s）' % (tag, h, rom[h:h + 4].hex(' '))
        rom[h:h + 4] = NEW_JSL

    rom[SHIM_FILE:SHIM_FILE + len(shim)] = shim
    rom, s = fix_checksum(bytes(rom))
    ok, s2 = checksum_state(rom)
    assert ok, '校验和重算失败'

    open(cfg['dst'], 'wb').write(rom)
    orig = open(cfg['orig'], 'rb').read()
    ips = make_ips(orig, rom)
    open(cfg['ips'], 'wb').write(ips)
    back = apply_ips(orig, ips)
    assert back == rom, 'IPS 回打不一致'

    diff = [i for i in range(len(rom)) if rom[i] != orig[i]]
    print('%s: 插桩 %dB @%06X  ATTR $%04X  钩子 %s' %
          (tag, len(shim), SHIM_FILE, attr, ['%06X' % h for h in cfg['hooks']]))
    print('    校验和 $%04X  IPS %dB  与原版差异 %d 字节' % (s, len(ips), len(diff)))
    print('    MD5 %s' % hashlib.md5(rom).hexdigest())
    print('    CRC32 %08X  大小 %d' % (zlib.crc32(rom) & 0xFFFFFFFF, len(rom)))
    return rom


if __name__ == '__main__':
    for tag in ('jp', 'cht'):
        build(tag)
