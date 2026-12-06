# -*- coding: utf-8 -*-
"""
模拟成长曲线，不依赖游戏即可预览补丁效果。

用法：
    python sim_growth.py --rom ROM --id 221 --tactic-add 1
    python sim_growth.py --rom ROM --id 221 --levels 2-15
"""
import argparse

import sangokushi as sk


def quotient(init):
    """原例程：(init × 5) ÷ 100 的整数商，等价于 init // 20。"""
    return (init * 5) // 100


def growth_value(init, k, mode, mult=3, tactic_mult=4, tactic_add=1, field=None):
    q = quotient(init)
    if mode == 'orig':
        return q
    if mode == 'v1':
        return q * mult
    # v2
    if field == '兵法':
        return q * tactic_mult + tactic_add
    return q * mult


def final(init, k, q):
    v = init + q * k
    return 255 if v > 255 else v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--id', type=int, required=True)
    ap.add_argument('--levels', default='2-14')
    ap.add_argument('--mult', type=int, default=3)
    ap.add_argument('--tactic-mult', type=int, default=4)
    ap.add_argument('--tactic-add', type=int, default=1)
    args = ap.parse_args()

    rom = open(args.rom, 'rb').read()
    r = sk.parse_record(rom, args.id)
    base_lv = (r['经验'] + 100) // 100      # k = 等级 - 这个常数

    a, b = args.levels.split('-')
    lo, hi = int(a), int(b)

    print('武将 ID %d | 经验 %d -> k = 等级 - %d' % (args.id, r['经验'], base_lv))
    print('初值：攻击 %d  兵法 %d  政治 %d  统率 %d'
          % (r['攻击'], r['兵法'], r['政治'], r['统率']))
    print()
    hdr = '%-5s %-3s | %-17s | %-17s | %-17s' % ('等级', 'k', '原版 攻/法/政/统', 'v1 攻/法/政/统', 'v2 攻/法/政/统')
    print(hdr)
    print('-' * len(hdr))
    for lv in range(lo, hi + 1):
        k = lv - base_lv
        if k < 0:
            continue
        cells = []
        for mode in ('orig', 'v1', 'v2'):
            va = final(r['攻击'], k, growth_value(r['攻击'], k, mode, args.mult,
                                                  args.tactic_mult, args.tactic_add, '攻击'))
            vt = final(r['兵法'], k, growth_value(r['兵法'], k, mode, args.mult,
                                                  args.tactic_mult, args.tactic_add, '兵法'))
            vp = final(r['政治'], k, growth_value(r['政治'], k, mode, args.mult,
                                                  args.tactic_mult, args.tactic_add, '政治'))
            vl = min(100, r['统率'] + 5 * k)
            cells.append('%d/%d/%d/%d' % (va, vt, vp, vl))
        print('%-5d %-3d | %-17s | %-17s | %-17s' % (lv, k, cells[0], cells[1], cells[2]))


if __name__ == '__main__':
    main()
