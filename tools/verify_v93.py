#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.3 插桩的单元测试（迷你 65816 解释器，不跑游戏）。

v9.3 钩在 $00:E41F（降服骰调用前）：遍历两个单挑槽，把「忠诚=0 + 是君主 +
非我方 + 势力只剩他一人」的敌方君主忠诚临时改成 99，然后重建 LDA #$0028 /
JSL $01:D1DE / JML $00:E426 回原流程，让游戏原生降服骰掷骰 → 原生归顺。
"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v93 import (build_shim, T_ID, T_F, T_CNT, T_OF, T0, T_SLOT)

# JP 插桩
CODE = build_shim(0xDE, 0xD1, 0xE426)[0]


def rec(i):
    return 0x0800 + 22 * i


def base_world(victim=7, lord_f=2, victim_loyalty=0x00):
    WRAM.clear()
    for i in range(225):
        w8(rec(i), 0x00)
        w16(rec(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCB + 5 * f, 0x00)
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    w16(0x0448, 0x0005)                       # 玩家势力 5
    w8(0x1DCC + 5 * lord_f, victim)           # 势力 lord_f 君主 = victim
    w8(rec(victim) + 0, 0x80 | lord_f)        # 在世、势力 lord_f
    w8(rec(victim) + 8, victim_loyalty)       # 忠诚
    w8(rec(victim) + 9, 0x48)                 # 人德（高字节，须保留）
    for t in (T_ID, T_F, T_CNT, T_OF, T0, T_SLOT):
        w16(t, 0)
    return victim


def put_slots(a, b):
    """单挑槽：$03DE=a, $03E0=b（可带 bit15 战死标记，插桩须 &7FFF）"""
    w16(0x03DE, a)
    w16(0x03E0, b)


def run():
    cpu = CPU(CODE, base=0xC400)
    cpu.a = 0x1234; cpu.x = 0xABCD; cpu.y = 0x5678
    cpu.p = 0x00                              # M=16, X=16（与真实进入时一致）
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡：差 %d' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def show(tag, victim=7):
    print('    %s 受者+0=$%02X 忠诚+8=$%02X 人德+9=$%02X' % (
        tag, r8(rec(victim)), r8(rec(victim) + 8), r8(rec(victim) + 9)))


def main():
    print('=== 用例1：孤独敌方君主 忠诚0 → 改写99（核心用例，对应实机张鲁） ===')
    base_world()
    put_slots(0x8000 | 7, 30)                # 受者在槽0（带bit15战死标记）
    cpu, r = run()
    show('result')
    assert r == 'JML 00:E426', '应回原流程 BCS，实际 %s' % r
    assert r8(rec(7) + 8) == 0x63, '忠诚应写99，实际 $%02X' % r8(rec(7) + 8)
    assert r8(rec(7) + 9) == 0x48, '人德高字节须保留，实际 $%02X' % r8(rec(7) + 9)
    assert cpu.a == 0x0028, '回到原流程时应 A=$0028，实际 $%04X' % cpu.a
    assert cpu.x == 0xABCD and cpu.y == 0x5678, 'X/Y 须原样保护'
    print('  ✓ 通过\n')

    print('=== 用例2：受者在槽1（B=slot1）同样命中 ===')
    base_world()
    put_slots(30, 0x8000 | 7)
    cpu, r = run()
    show('result')
    assert r8(rec(7) + 8) == 0x63, '槽1 受者忠诚应写99'
    assert r8(rec(30) + 8) == 0x00, '我方武将忠诚不该动'
    print('  ✓ 通过\n')

    print('=== 用例3：忠诚非0 → 不改写 ===')
    base_world(victim_loyalty=0x14)
    put_slots(0x8000 | 7, 30)
    run()
    show('result')
    assert r8(rec(7) + 8) == 0x14, '忠诚非0不该改写'
    print('  ✓ 通过\n')

    print('=== 用例4：势力还有一名在世同伴 → 人数=2 不改写 ===')
    base_world()
    w8(rec(60) + 0, 0x82)                    # 同势力2，在世
    put_slots(0x8000 | 7, 30)
    run()
    show('result')
    assert r8(rec(7) + 8) == 0x00, '人数2不该改写'
    print('  ✓ 通过\n')

    print('=== 用例5：不是君主（势力表君主另有人）→ 不改写 ===')
    base_world()
    w8(0x1DCC + 5 * 2, 60)                   # 势力2君主改成60
    put_slots(0x8000 | 7, 30)
    run()
    show('result')
    assert r8(rec(7) + 8) == 0x00, '非君主不该改写'
    print('  ✓ 通过\n')

    print('=== 用例6：是我方君主（势力=玩家5）→ 不改写 ===')
    base_world(lord_f=5)
    put_slots(0x8000 | 7, 30)
    run()
    show('result')
    assert r8(rec(7) + 8) == 0x00, '我方不该改写'
    print('  ✓ 通过\n')

    print('=== 用例7：ID 越界（槽值 $7FFF 全1）→ 跳过不崩 ===')
    base_world()
    put_slots(0xFFFF, 30)
    cpu, r = run()
    assert r == 'JML 00:E426', '越界应安全跳过并回原流程'
    assert r8(rec(7) + 8) == 0x00
    print('  ✓ 通过\n')

    print('=== 用例8：两槽都不是目标 → 不改写、正常回原流程 ===')
    base_world()
    put_slots(30, 31)
    cpu, r = run()
    assert r == 'JML 00:E426'
    assert r8(rec(7) + 8) == 0x00
    print('  ✓ 通过\n')

    print('\n全部 8 组用例通过')


if __name__ == '__main__':
    main()
