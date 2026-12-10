#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.1 两段式插桩的单元测试（迷你 65816 解释器，不跑游戏）。"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v91 import build_stage1, build_stage2, S_ID, S_F, S_W0, S_W1, S_MAGIC, MAGIC

S1_CODE = build_stage1()[0]
S2_CODE = build_stage2()[0]


def rec(i):
    return 0x0800 + 22 * i


def base_world(victim=7, lord_f=2):
    WRAM.clear()
    for i in range(225):
        w8(rec(i), 0x00)
        w16(rec(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCB + 5 * f, 0x00)
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    w16(0x0448, 0x0005)                     # 玩家势力 5
    w8(0x1DCC + 5 * lord_f, victim)         # 势力 2 的君主 = victim
    w8(rec(victim) + 0, 0xC0)               # 已被置为战死
    w8(rec(victim) + 1, 0x85)
    w8(rec(victim) + 8, 0x00)               # 忠诚 0（君主）
    w8(rec(victim) + 9, 0x48)               # 人德
    w16(rec(victim) + 0x14, 0x1234)         # 士气，验证 $91 还原
    w8(rec(30) + 0, 0xB5)                   # 我方胜者
    w8(rec(30) + 1, 0x2E)
    w8(rec(30) + 8, 0x63)
    w16(0x03DE, 0x8000 | victim)
    w16(0x03E0, 30)
    w16(0x0075, victim)


def run_s1():
    cpu = CPU(S1_CODE)
    cpu.a = 0x1111; cpu.x = 2; cpu.y = 22 * 7
    cpu.p = 0x00
    r = cpu.run()
    return cpu, r


def run_s2(f=2, lord=7):
    cpu = CPU(S2_CODE, base=0xB600)
    cpu.a = 0x2222; cpu.x = 0x5555; cpu.y = 5 * f
    cpu.p = 0x00
    w16(0x0450, f)
    w16(0x046C, 0xFFFF)                     # 无继任者（$01:CBA3 的结果，解释器跳过 JSL）
    sp0 = cpu.sp
    r = cpu.run()
    # 插桩自己压了一次 Y，留给 $D2D2 的 PLY；所以离开时应恰好剩 2 字节
    assert ((sp0 - cpu.sp) & 0xFF) == 2, '栈不平衡：剩 %d 字节' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def show(tag):
    print('    %s 记录7: +0=$%02X +1=$%02X +8=$%02X +9=$%02X' % (
        tag, r8(rec(7)), r8(rec(7) + 1), r8(rec(7) + 8), r8(rec(7) + 9)))
    print('    标记: ID=%d F=%d W0=$%02X W1=$%02X MAGIC=$%04X' % (
        r16(S_ID), r16(S_F), r16(S_W0), r16(S_W1), r16(S_MAGIC)))


def main():
    print('=== 用例1：君主 + 势力只剩他 + 我方武将赢 → 只写标记 ===')
    base_world()
    cpu, r = run_s1()
    show('stage1')
    assert r == 'RTL'
    assert r16(S_MAGIC) == MAGIC, '应置标记'
    assert r16(S_ID) == 7 and r16(S_F) == 2
    assert r16(S_W0) == 0x00B5 and r16(S_W1) == 0x002E
    assert r8(rec(7)) == 0xC0, 'stage1 不该改记录'
    assert r16(0x0091) == 0x1234, '$91 没还原（应等于受者 +0x14）'
    assert cpu.y == 22 * 7, 'Y 没还原'
    assert cpu.x == 2, 'X 没还原'
    print('  ✓ 通过\n')

    print('=== 用例2：该势力还有一名在世同伴 → 不置标记 ===')
    base_world()
    w8(rec(60) + 0, 0x82)
    run_s1()
    show('stage1')
    assert r16(S_MAGIC) == 0
    print('  ✓ 通过\n')

    print('=== 用例3：打赢他的不是我方武将 → 不置标记 ===')
    base_world()
    w8(rec(30) + 0, 0x8A)
    run_s1()
    show('stage1')
    assert r16(S_MAGIC) == 0
    print('  ✓ 通过\n')

    print('=== 用例4：他不是君主 → 不置标记 ===')
    base_world()
    w8(0x1DCC + 10, 0x21)
    run_s1()
    show('stage1')
    assert r16(S_MAGIC) == 0
    print('  ✓ 通过\n')

    print('=== 用例5：标记命中 → 改写为归顺，并清标记 ===')
    base_world()
    run_s1()
    cpu, r = run_s2(f=2)
    show('stage2')
    assert r == 'RTL'
    assert r8(rec(7)) == 0xB5, '+0 应为胜者 +0|$10'
    assert r8(rec(7) + 1) == 0x2E, '+1 应随胜者'
    assert r8(rec(7) + 8) == 0x63 and r8(rec(7) + 9) == 0x48, '忠诚 99 / 人德保留'
    assert r16(S_MAGIC) == 0, '应清标记'
    print('  ✓ 通过\n')

    print('=== 用例6：标记还在，但扫描的是别的势力 → 不动 ===')
    base_world()
    run_s1()
    w8(rec(7) + 0, 0xC0)                    # 复原
    cpu, r = run_s2(f=3)
    show('stage2')
    assert r8(rec(7)) == 0xC0, '不该改'
    assert r16(S_MAGIC) == MAGIC, '标记应保留'
    print('  ✓ 通过\n')

    print('=== 用例7：势力号相符但君主已换人 → 不动 ===')
    base_world()
    run_s1()
    w8(0x1DCC + 10, 0x22)
    cpu, r = run_s2(f=2)
    show('stage2')
    assert r8(rec(7)) == 0xC0
    print('  ✓ 通过')

    print('\n全部 7 组用例通过')


if __name__ == '__main__':
    main()
