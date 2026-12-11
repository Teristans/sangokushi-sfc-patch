#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.4 新增「忠诚显示点持久改写」插桩的单元测试（迷你 65816 解释器，不跑游戏）。

插桩挂在三处显示忠诚的代码前（结构均为 LDA $0808,Y / AND #$00FF）：
  若 忠诚==0 且 是君主 且 非我方 且 势力只剩他一人 → 记录 +8 写 99（保留人德高字节），
  然后原样重建 LDA/AND 并把控制权交回原 BNE/BEQ。
"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v94 import build_disp_shim, build_duel_shim, D_F, D_L22, D_CNT, D_T0

# 暂存变量必须落在 v9.3 已实机验证的 $7E:1E60-$1E6B 内
for _t in (D_F, D_L22, D_CNT, D_T0):
    assert 0x7E1E60 <= _t <= 0x7E1E6A, '暂存变量越界：%06X' % _t

# 日文三处显示钩（base 与续跑地址与 build_v94.JOBS 一致）
SHIMS = [
    ('site1 $00:F03A', 0xC600, 0xF03A),
    ('site2 $00:F141', 0xC800, 0xF141),
    ('site3 $00:F924', 0xCA00, 0xF924),
]
CODE = build_disp_shim(0xC600, 0xF03A)[0]


def rec(i):
    return 0x0800 + 22 * i


def base_world(victim=149, lord_f=9, loyalty=0x00):
    WRAM.clear()
    for i in range(225):
        w8(rec(i), 0x00)
        w16(rec(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    w16(0x0448, 0x0005)                       # 玩家势力 5
    w8(0x1DCC + 5 * lord_f, victim)           # 势力 lord_f 君主 = victim
    w8(rec(victim) + 0, 0x80 | lord_f)        # 在世、势力 lord_f
    w8(rec(victim) + 8, loyalty)              # 忠诚
    w8(rec(victim) + 9, 0x48)                 # 人德（高字节，须保留）
    for t in (D_F, D_L22, D_CNT, D_T0):
        w16(t, 0)
    return victim


def run(victim, site=0):
    name, base, ret = SHIMS[site]
    code = build_disp_shim(base, ret)[0]
    cpu = CPU(code, base=base)
    cpu.y = 22 * victim                       # 显示例程进入时 Y = 记录偏移
    cpu.a = 0xDEAD; cpu.x = 0xBEEF
    cpu.p = 0x00                              # M=16, X=16
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡：差 %d' % ((sp0 - cpu.sp) & 0xFF)
    assert cpu.y == 22 * victim, 'Y 必须原样保护（实际 %04X）' % cpu.y
    assert r == 'JML 00:%04X' % ret, '应回原续跑地址，实际 %s' % r
    return cpu, r


def main():
    print('=== 用例1：孤独敌方君主 忠诚0 → 写 99，并返回忠诚=99 ===')
    base_world()
    cpu, r = run(149)
    assert r8(rec(149) + 8) == 0x63, '忠诚应写 99，实际 $%02X' % r8(rec(149) + 8)
    assert r8(rec(149) + 9) == 0x48, '人德高字节须保留，实际 $%02X' % r8(rec(149) + 9)
    assert cpu.a == 0x0063, '重建的 LDA/AND 应读到 99，实际 $%04X' % cpu.a
    assert not (cpu.p & 0x02), 'Z 必须清零（走 BNE 画数字分支）'
    assert cpu.x == 0xBEEF, 'X 须原样保护'
    print('  ✓ 通过  A=$%04X 忠诚=%d' % (cpu.a, r8(rec(149) + 8)))
    print()

    print('=== 用例2：三处显示钩都命中（同一逻辑，续跑地址不同）===')
    for site in range(3):
        base_world()
        cpu, r = run(149, site)
        assert r8(rec(149) + 8) == 0x63, '%s 未命中' % SHIMS[site][0]
        assert cpu.a == 0x0063
    print('  ✓ 通过（三处一致）')
    print()

    print('=== 用例3：忠诚非0（如已 99/20）→ 不改写、原样返回 ===')
    base_world(loyalty=0x14)
    cpu, r = run(149)
    assert r8(rec(149) + 8) == 0x14, '忠诚非0不该改写'
    assert cpu.a == 0x0014, 'A 应为忠诚原值'
    print('  ✓ 通过')
    print()

    print('=== 用例4：不是君主（势力表君主另有其人）→ 不改写 ===')
    base_world()
    w8(0x1DCC + 5 * 9, 100)
    run(149)
    assert r8(rec(149) + 8) == 0x00
    print('  ✓ 通过')
    print()

    print('=== 用例5：玩家自己的君主（势力=玩家5）→ 保持 `---` 不改写 ===')
    base_world(lord_f=5)
    run(149)
    assert r8(rec(149) + 8) == 0x00, '我方君主不该改写'
    print('  ✓ 通过')
    print()

    print('=== 用例6：势力还有第二名在世同伴 → 人数=2 不改写 ===')
    base_world()
    w8(rec(60) + 0, 0x89)                     # 同势力9、在世
    run(149)
    assert r8(rec(149) + 8) == 0x00, '人数2不该改写'
    print('  ✓ 通过')
    print()

    print('=== 用例7：同势力战死记录 $C0 不算在世（即便低4位=势力）===')
    base_world()
    w8(rec(60) + 0, 0xC9)                     # $C0|=9 → bit7=1 但 bit6=1，是死人
    run(149)
    assert r8(rec(149) + 8) == 0x63, '$C0 战死记录不该算人数，应仍命中'
    print('  ✓ 通过')
    print()

    print('=== 用例8：同势力撤退记录 $40 不算在世 ===')
    base_world()
    w8(rec(60) + 0, 0x49)                     # $40|=9
    run(149)
    assert r8(rec(149) + 8) == 0x63, '$40 撤退记录不该算人数'
    print('  ✓ 通过')
    print()

    print('=== 用例9：势力 0 的君主（$C0 死人堆积在势力0）不应被误算 ===')
    base_world(victim=6, lord_f=0)
    for i in (10, 11, 12):
        w8(rec(i) + 0, 0xC0)                  # 三个死人，低4位都是0
    run(6)
    assert r8(rec(6) + 8) == 0x63, '死人不该被算进势力0人数'
    print('  ✓ 通过')
    print()

    print('=== 用例10：v9.3 降服骰插桩未被改动（与已实机验证的 v9.3 逐字节比对）===')
    import os
    duel = build_duel_shim(0xDE, 0xD1, 0xE426)[0]
    v93 = open(os.path.join(r'D:/Game/SFC', 'Sangokushi1_Balance_v9.3.sfc'), 'rb').read()
    ref = v93[0xC4400:0xC4400 + len(duel)]
    assert duel == ref, '降服骰插桩与 v9.3 不一致！'
    print('  ✓ 通过（%d 字节完全一致）' % len(duel))

    print('\n全部 10 组用例通过')


if __name__ == '__main__':
    main()
