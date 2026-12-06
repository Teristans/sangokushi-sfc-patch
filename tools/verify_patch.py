# -*- coding: utf-8 -*-
"""
校验成品补丁：校验和、改动范围、属性表完整性、IPS 回打一致性。

用法：
    python verify_patch.py --rom 原始ROM --sfc 成品.sfc --ips 成品.ips
"""
import argparse

import sangokushi as sk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--sfc', required=True)
    ap.add_argument('--ips')
    args = ap.parse_args()

    src = open(args.rom, 'rb').read()
    out = open(args.sfc, 'rb').read()

    ok, cksum = sk.checksum_state(out)
    diff = [i for i in range(min(len(src), len(out))) if src[i] != out[i]]

    print('文件大小   : %d' % len(out))
    print('校验和     : %s (0x%04X)' % ('通过' if ok else '错误', cksum))
    print('改动字节   : %d' % len(diff))

    if diff:
        groups = []
        start = prev = diff[0]
        for x in diff[1:]:
            if x == prev + 1:
                prev = x
            else:
                groups.append((start, prev))
                start = prev = x
        groups.append((start, prev))
        print('改动区间   : ' + ', '.join('0x%06X-0x%06X' % g if g[0] != g[1] else '0x%06X' % g[0]
                                       for g in groups))

    tb = sk.TABLE_BASE
    nrec = sk.REC_STRIDE * sk.REC_COUNT
    changed = sum(1 for k in range(nrec) if out[tb + k] != src[tb + k])
    print('属性表     : %s' % ('未改动' if not changed
                             else '改动 %d 个字段（数值平衡版属正常；纯无病死版应为 0）' % changed))

    noill_ok = all(out[o] == sk.NO_ILLNESS_TO for o in sk.NO_ILLNESS_POS)
    print('无病死     : %s' % ('已启用' if noill_ok else '未启用'))

    if args.ips:
        ips = open(args.ips, 'rb').read()
        rebuilt = sk.apply_ips(src, ips)
        print('IPS 回打   : %s' % ('与成品一致' if rebuilt == out else '不一致'))
        print('IPS 大小   : %d 字节' % len(ips))


if __name__ == '__main__':
    main()
