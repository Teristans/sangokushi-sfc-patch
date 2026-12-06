# -*- coding: utf-8 -*-
"""
生成「无病死 + 指定武将升级成长强化」补丁。

用法示例：
    python build_growth_patch.py --rom "Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc" \
                                 --out jp_lvmeng_v2 --vid 221 --mode v2

参数：
    --rom        原始 ROM 路径（日文原版或混沌星辰繁中版均可，脚本自动识别）
    --out        输出文件名前缀（不含扩展名），会生成 .sfc 与 .ips
    --vid        武将编号（0-224），吕蒙 = 221
    --mode       v1 = 全部属性同倍率；v2 = 兵法单独放大，其余按 --mult
    --mult       非兵法项的倍率，默认 3
    --tactic-mult  兵法倍率（仅 v2 有效，须为 2 的幂），默认 4
    --tactic-add   兵法额外加常数（仅 v2 有效），默认 1
    --no-noillness 只做成长补丁，不打无病死
"""
import argparse
import os
import sys

import sangokushi as sk


def detect_variant(rom):
    """根据 0xC976 处的除法 JSL 目标判断是日文原版还是繁中版。"""
    cur = rom[sk.GROWTH_HOOK_POS:sk.GROWTH_HOOK_POS + 4]
    for name, expect in sk.DIV_HOOK_BYTES.items():
        if cur == expect:
            return name
    raise SystemExit(
        '0x%06X 处字节为 %s，既不是日文原版 %s 也不是繁中版 %s。'
        '请确认 ROM 版本（必须是 1MB LoROM、Rev 1）。'
        % (sk.GROWTH_HOOK_POS, cur.hex(' '),
           sk.DIV_HOOK_BYTES['jp'].hex(' '), sk.DIV_HOOK_BYTES['cht'].hex(' ')))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--vid', type=int, default=221)
    ap.add_argument('--mode', choices=['v1', 'v2'], default='v2')
    ap.add_argument('--mult', type=int, default=3)
    ap.add_argument('--tactic-mult', type=int, default=4)
    ap.add_argument('--tactic-add', type=int, default=1)
    ap.add_argument('--no-noillness', action='store_true')
    args = ap.parse_args()

    if not 0 <= args.vid < sk.REC_COUNT:
        raise SystemExit('武将编号必须在 0-%d 之间' % (sk.REC_COUNT - 1))

    src = open(args.rom, 'rb').read()
    if len(src) != 0x100000:
        raise SystemExit('ROM 大小 %d，应为 1048576（1MB LoROM）' % len(src))

    variant = detect_variant(src)
    div = sk.DIV_ROUTINE[variant]
    d = bytearray(src)

    # 1) 无病死：年度结算里的两个 BCS 改成 BRA
    if not args.no_noillness:
        for off in sk.NO_ILLNESS_POS:
            if d[off] != sk.NO_ILLNESS_FROM:
                raise SystemExit('0x%06X 应为 0x%02X（BCS），实际 0x%02X'
                                 % (off, sk.NO_ILLNESS_FROM, d[off]))
            d[off] = sk.NO_ILLNESS_TO

    # 2) 成长 shim
    if any(b != 0xFF for b in d[sk.SHIM_OFF:sk.SHIM_OFF + 128]):
        raise SystemExit('空白区 0x%06X 已被占用，无法写入' % sk.SHIM_OFF)

    if args.mode == 'v1':
        shim = sk.build_shim(div, args.vid, args.mult)
    else:
        shim = sk.build_shim_v2(div, args.vid,
                                mult_tactic=args.tactic_mult,
                                add_tactic=args.tactic_add)

    d[sk.SHIM_OFF:sk.SHIM_OFF + len(shim)] = shim
    d[sk.GROWTH_HOOK_POS:sk.GROWTH_HOOK_POS + 4] = bytes(
        [0x22, sk.SHIM_ADDR & 0xFF, sk.SHIM_ADDR >> 8, sk.SHIM_SEG])

    # 3) 校验和
    patched, cksum = sk.fix_checksum(d)
    patched = bytes(patched)

    sfc_path = args.out + '.sfc'
    ips_path = args.out + '.ips'
    open(sfc_path, 'wb').write(patched)
    open(ips_path, 'wb').write(sk.make_ips(src, patched))

    print('ROM 版本   : %s（除法例程 $%02X:%04X）' % (variant.upper(), div >> 16, div & 0xFFFF))
    print('武将编号   : %d' % args.vid)
    print('补丁模式   : %s' % args.mode)
    print('无病死     : %s' % ('未启用' if args.no_noillness else '已启用'))
    print('shim       : %d 字节 @ $%02X:%04X' % (len(shim), sk.SHIM_SEG, sk.SHIM_ADDR))
    print('校验和     : 0x%04X' % cksum)
    print('输出       : %s / %s' % (sfc_path, ips_path))

    # 自检：IPS 回打后应与成品完全一致
    if sk.apply_ips(src, open(ips_path, 'rb').read()) == patched:
        print('IPS 自检   : 通过')
    else:
        print('IPS 自检   : 失败')
        sys.exit(1)


if __name__ == '__main__':
    main()
