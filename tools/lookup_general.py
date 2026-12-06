# -*- coding: utf-8 -*-
"""
按游戏内显示的数值反查武将编号。

原理：表里没有名字，只能靠数值匹配。成长公式是确定的，所以即使武将
已经升过级也能反推：

    当前值 = 初值 + (初值 // 20) × k        k = 等级 - (初始经验 + 100) // 100

同一名武将的攻击 / 兵法 / 政治共用同一个 k，用三项交叉校验即可唯一确定。

用法：
    python lookup_general.py --rom ROM --sta 90 --atk 85 --tac 79 --pol 68
    python lookup_general.py --rom ROM --id 221          # 直接列出该编号的初值
"""
import argparse

import sangokushi as sk


def calc_init(cur, k):
    """反解初值：找出所有满足 init + init//20*k == cur 的 init。"""
    return [init for init in range(20, 256) if init + (init // 20) * k == cur]


def lookup(rom, sta=None, atk=None, tac=None, pol=None, lead=None, troop=None):
    """返回 [(编号, k)]，k 为反推出的成长次数（无成长项时为 None）。"""
    out = []
    for r in sk.iter_records(rom):
        ks, ok = [], True
        for key, cur in (('攻击', atk), ('兵法', tac), ('政治', pol)):
            if cur is None:
                continue
            init = r[key]
            step = init // 20
            if step == 0:
                if cur != init:
                    ok = False
                    break
                ks.append(None)
                continue
            delta = cur - init
            if delta < 0 or delta % step != 0:
                ok = False
                break
            ks.append(delta // step)
        if not ok:
            continue
        real = [k for k in ks if k is not None]
        if real and len(set(real)) > 1:
            continue                      # 三项必须共用同一个 k
        if sta is not None and not (r['体力'] <= sta <= 255):
            continue
        if lead is not None and not (r['统率'] <= lead <= 100):
            continue
        if troop is not None and r['兵力'] > troop:
            continue
        out.append((r['id'], real[0] if real else None))
    return out


def format_record(r):
    return ('ID %3d | 体力%3d 攻击%3d 兵法%3d 政治%3d 忠诚%3d 人德%3d '
            '经验%4d 统率%3d 兵力%5d 士气%3d 武器%02X 机动%d'
            % (r['id'], r['体力'], r['攻击'], r['兵法'], r['政治'], r['忠诚'],
               r['人德'], r['经验'], r['统率'], r['兵力'], r['士气'],
               r['武器'], r['机动']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--id', type=int)
    ap.add_argument('--sta', type=int)
    ap.add_argument('--atk', type=int)
    ap.add_argument('--tac', type=int)
    ap.add_argument('--pol', type=int)
    ap.add_argument('--lead', type=int)
    ap.add_argument('--troop', type=int)
    args = ap.parse_args()

    rom = open(args.rom, 'rb').read()

    if args.id is not None:
        print(format_record(sk.parse_record(rom, args.id)))
        return

    hits = lookup(rom, args.sta, args.atk, args.tac, args.pol, args.lead, args.troop)
    if not hits:
        print('无命中。请核对数值，或去掉 --sta/--lead 等约束条件再试。')
        return
    print('命中 %d 条：' % len(hits))
    for vid, k in hits:
        print('  ' + format_record(sk.parse_record(rom, vid)) + ' | 成长次数 k=%s' % k)


if __name__ == '__main__':
    main()
