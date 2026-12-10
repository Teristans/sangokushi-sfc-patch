# -*- coding: utf-8 -*-
"""v8.4：候选名单「按政治降序」改挂在 $01:C9CF 的唯一出口上。

v8.3 的错误：钩子打在 3 处计略专用的 JSL $01:C9CF 上，但军略阶段的主选将框
走的是 $00:5365 / $01:CB4E 等其它调用点，完全没被覆盖，所以实机看到的仍是
原版 ID 升序（吕蒙 ID221 排在鲁肃 ID222 前面）。

v8.4 改为：
1) 插桩 100 字节 -> 文件 0xC3430（bank $18 地址 $B430）
2) $01:C9CF 出口 0xCAB1 的 4 字节 `PLP PLY PLX RTL` 换成 `JML $18:B430`
   —— C9CF 只有一个出口，于是全 ROM 66 处 JSL $01:C9CF 一并生效。

插桩：排序 $046C 起 8 个槽（0xFFFF 哨兵），键 = 政治 $0807,X，降序，相等不换。
"""
import sys, os, struct, hashlib, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, r'C:\Users\Smart\WorkBuddy\2026-12-06-09-11-09\.workbuddy\tmp\sfc-逆向临时文件\脚本')

from sangokushi import fix_checksum, checksum_state, make_ips, apply_ips
from build_exit_shim import build_exit_shim

OUT = r'D:/Games/SFC'
IPS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'patches', 'balance')

SHIM_FILE = 0xC3430
SHIM_BASE = 0xB430
SHIM_BANK = 0x18

HOOK = 0xCAB1                       # $01:C9CF 出口 PLP/PLY/PLX/RTL
OLD_TAIL = bytes([0x28, 0x7A, 0xFA, 0x6B])
NEW_TAIL = bytes([0x5C, SHIM_BASE & 0xFF, SHIM_BASE >> 8, SHIM_BANK])

TARGETS = {
    'jp': {
        'src': os.path.join(OUT, 'Sangokushi1_Balance_v8.2.sfc'),
        'dst': os.path.join(OUT, 'Sangokushi1_Balance_v8.4.sfc'),
        'orig': os.path.join(OUT, 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'),
        'ips': os.path.join(IPS_DIR, 'jp_balance_v8.4.ips'),
    },
    'cht': {
        'src': os.path.join(OUT, 'Sangokushi1_CHT_Balance_v8.2.sfc'),
        'dst': os.path.join(OUT, 'Sangokushi1_CHT_Balance_v8.4.sfc'),
        'orig': os.path.join(OUT, '横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'),
        'ips': os.path.join(IPS_DIR, 'cht_balance_v8.4.ips'),
    },
}


def build(tag):
    cfg = TARGETS[tag]
    rom = bytearray(open(cfg['src'], 'rb').read())
    shim, attr = build_exit_shim(SHIM_BASE)
    assert SHIM_BASE + len(shim) <= 0xB500, '插桩超界'
    assert all(b == 0xFF for b in rom[SHIM_FILE:SHIM_FILE + len(shim) + 8]), '插桩区不空'
    assert bytes(rom[HOOK:HOOK + 4]) == OLD_TAIL, '%s:%06X 出口不是 PLP/PLY/PLX/RTL（实际 %s）' % (
        tag, HOOK, bytes(rom[HOOK:HOOK + 4]).hex(' '))
    # v8.2 里不应残留 v8.3 的旧钩子
    for old in (0x2E74, 0x2E6C, 0xB8A1, 0xB9E8):
        assert not bytes(rom[old:old + 4]) == bytes([0x22, 0x30, 0xB4, 0x18]), \
            '%s:%06X 仍有旧钩子，基线不干净' % (tag, old)

    rom[HOOK:HOOK + 4] = NEW_TAIL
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
    print('%s: 插桩 %dB @%06X  ATTR $%04X  钩子 %06X' % (tag, len(shim), SHIM_FILE, attr, HOOK))
    print('    校验和 $%04X  IPS %dB  与原版差异 %d 字节' % (s, len(ips), len(diff)))
    print('    MD5 %s' % hashlib.md5(rom).hexdigest())
    print('    CRC32 %08X  大小 %d' % (zlib.crc32(rom) & 0xFFFFFFFF, len(rom)))
    return rom


if __name__ == '__main__':
    for tag in ('jp', 'cht'):
        build(tag)
