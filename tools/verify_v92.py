#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""!!! 已废弃（DEPRECATED，2026-12-11）!!!
  v9.2 方案已被 v9.3 / v9.4 取代，本测试只对已废弃的 v9.2 插桩有效。
  现行测试：tools/verify_v94.py。

v9.2 插桩的单元测试（迷你 65816 解释器，不跑游戏）。

v9.2 与 v9.1 的进入状态不同：v9.2 钩在 $00:EA2C，此时受者**还没被写 $C0**，
所以 +0 仍是 $80|f。进入时 A = (记录 +0/+1 的 16 位读) & $FF00。
"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v92 import (build_stage1, build_stage2, S_ID, S_F, S_W0, S_W1,
                       S_MAGIC, S_CNT, S_MSG, MAGIC, MSG_KILL, MSG_SURR)

S1_CODE = build_stage1()[0]
S2_CODE = build_stage2()[0]


def rec(i):
    return 0x0800 + 22 * i


def base_world(victim=7, lord_f=2, faction_flag=0x00):
    WRAM.clear()
    for i in range(225):
        w8(rec(i), 0x00)
        w16(rec(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCB + 5 * f, 0x00)
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    w16(0x0448, 0x0005)                     # 玩家势力 5
    w8(0x1DCC + 5 * lord_f, victim)         # 该势力君主 = victim
    w8(0x1DCB + 5 * lord_f, faction_flag)   # 势力标志
    w8(rec(victim) + 0, 0x80 | lord_f)      # ★ 还没被置 $C0
    w8(rec(victim) + 1, 0x27)               # 所在城
    w8(rec(victim) + 8, 0x00)               # 忠诚 0（君主）
    w8(rec(victim) + 9, 0x48)               # 人德
    w8(rec(30) + 0, 0xB5)                   # 我方胜者（势力 5）
    w8(rec(30) + 1, 0x2E)
    w8(rec(30) + 8, 0x63)
    for f in (0x1E60, 0x1E62, 0x1E64, 0x1E66, 0x1E68, 0x1E6A, 0x1E6C, 0x1E74):
        w16(f, 0x0000)


def run_s1(slot=0, victim=7):
    """模拟 $EA12 走到 $EA2C 时的状态：A = (+0/+1)&$FF00, Y = 22*victim, X = 槽号"""
    cpu = CPU(S1_CODE, base=0xC000)
    cpu.a = (r8(rec(victim) + 1) << 8)       # 原 $EA29 的结果
    cpu.x = slot
    cpu.y = 22 * victim
    cpu.p = 0x00                              # M=16, X=16
    w16(0x03DE, 0x8000 | victim) if slot == 0 else w16(0x03DE, 30)
    w16(0x03E0, 30) if slot == 0 else w16(0x03E0, 0x8000 | victim)
    w16(0x0075, victim)
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡：差 %d 字节' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def run_s2(f=2, cand=0xFFFF):
    cpu = CPU(S2_CODE, base=0xC200)
    cpu.a = 0x2222; cpu.x = 0x5555; cpu.y = 5 * f
    cpu.p = 0x00
    w16(0x0450, f)
    w16(0x046C, cand)                       # $01:CBA3 的结果（解释器跳过 JSL）
    sp0 = cpu.sp
    r = cpu.run()
    # 插桩自己压了一次 Y，留给 $D2D2 的 PLY；所以离开时应恰好剩 2 字节
    assert ((sp0 - cpu.sp) & 0xFF) == 2, '栈不平衡：剩 %d 字节' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def show(tag, victim=7):
    print('    %s 记录%d: +0=$%02X +1=$%02X +8=$%02X +9=$%02X' % (
        tag, victim, r8(rec(victim)), r8(rec(victim) + 1),
        r8(rec(victim) + 8), r8(rec(victim) + 9)))
    print('    消息ID=$%04X 标记 MAGIC=$%04X  F=%d' % (r16(S_MSG), r16(S_MAGIC), r16(S_F)))


def main():
    print('=== 用例1：君主 + 势力只剩他 + 我方武将赢 → 当场归顺、弹降参 ===')
    base_world()
    cpu, r = run_s1()
    show('stage1')
    assert r == 'JML 00:EA32', '应回原流程继续，实际 %s' % r
    assert r8(rec(7)) == 0xB5, '+0 应为 胜者+0|$10'
    assert r8(rec(7) + 1) == 0x2E, '+1 应随胜者（落在当前城）'
    assert r8(rec(7) + 8) == 0x63 and r8(rec(7) + 9) == 0x48, '忠诚 99 / 人德保留'
    assert r16(S_MSG) == MSG_SURR, '消息应为降参 $0141，实际 $%04X' % r16(S_MSG)
    assert r16(S_MAGIC) == MAGIC, '应置标记（供 stage2 灭亡势力）'
    assert (r16(0x03DE) & 0x8000) == 0, '受者槽0 bit15 战死标记应被清除'
    print('  ✓ 通过\n')

    print('=== 用例2：该势力还有一名在世同伴 → 照原样处死、弹全灭 ===')
    base_world()
    w8(rec(60) + 0, 0x82)
    run_s1()
    show('stage1')
    assert r8(rec(7)) == 0xC0, '应照原样写 $C0'
    assert r16(S_MSG) == MSG_KILL, '消息应为 $014E'
    assert r16(S_MAGIC) == 0
    print('  ✓ 通过\n')

    print('=== 用例3：打赢他的不是我方武将 → 照原样处死 ===')
    base_world()
    w8(rec(30) + 0, 0x8A)
    run_s1()
    show('stage1')
    assert r8(rec(7)) == 0xC0
    assert r16(S_MSG) == MSG_KILL
    print('  ✓ 通过\n')

    print('=== 用例4：死者不是君主 → 照原样处死 ===')
    base_world()
    w8(0x1DCC + 10, 0x21)
    run_s1()
    show('stage1')
    assert r8(rec(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例5：君主属于玩家势力 → 照原样处死 ===')
    base_world(lord_f=5)
    run_s1()
    show('stage1')
    assert r8(rec(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例6：势力已灭亡（标志 bit7）→ 照原样处死 ===')
    base_world(faction_flag=0x80)
    run_s1()
    show('stage1')
    assert r8(rec(7)) == 0xC0
    print('  ✓ 通过\n')

    print('=== 用例7：受者在槽1（X=2）→ 判定与归顺同样成立 ===')
    base_world()
    cpu, r = run_s1(slot=2)
    show('stage1')
    assert r8(rec(7)) == 0xB5 and r8(rec(7) + 1) == 0x2E
    assert r16(S_MSG) == MSG_SURR
    print('  ✓ 通过\n')

    print('=== 用例8：stage2 标记命中 → 强制「无继任者」并清标记 ===')
    base_world()
    run_s1()
    cpu, r = run_s2(f=2)
    print('    $046C=$%04X  MAGIC=$%04X' % (r16(0x046C), r16(S_MAGIC)))
    assert r == 'RTL'
    assert r16(0x046C) == 0xFFFF, '应强制无继任者 → 走游戏自己的灭亡分支'
    assert r16(S_MAGIC) == 0, '应清标记'
    print('  ✓ 通过\n')

    print('=== 用例9：stage2 扫描的是别的势力 → 不动 ===')
    base_world()
    run_s1()
    cpu, r = run_s2(f=3, cand=0x0003)       # 假设 CBA3 找到候选 3
    print('    $046C=$%04X  MAGIC=$%04X' % (r16(0x046C), r16(S_MAGIC)))
    assert r16(0x046C) == 0x0003, '$046C 不该改'
    assert r16(S_MAGIC) == MAGIC, '标记应保留'
    print('  ✓ 通过\n')

    print('=== 用例10：势力号相符但君主已换人 → 不动 ===')
    base_world()
    run_s1()
    w8(0x1DCC + 10, 0x22)
    cpu, r = run_s2(f=2, cand=0x0004)
    print('    $046C=$%04X  MAGIC=$%04X' % (r16(0x046C), r16(S_MAGIC)))
    assert r16(0x046C) == 0x0004
    print('  ✓ 通过')

    print('\n全部 10 组用例通过')


if __name__ == '__main__':
    main()
