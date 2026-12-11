#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.5 新增三段插桩的单元测试（迷你 65816 解释器，不跑游戏）。

覆盖：
  A. 降服骰插桩（$18:C400）—— 触发条件改为「忠诚 0 或 99」，写入值 99 → 20
  B. P1 降服分支插桩（$18:CE00）—— 势力在世人数 >= 2 的君主强制走失败（原版战死）
  C. P0 归顺入口插桩（$18:CC00）—— 目标是君主则置其原势力灭亡标志
  D. 显示钩回归（$18:C600）—— 与 v9.4 行为一致（99 / 不改 / 我方君主）
"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v95 import (build_duel_shim, build_p1_shim, build_p0_shim,
                       build_disp_shim, D_F, D_L22, D_CNT, D_T0,
                       D0_ID, D0_CL, D0_REC, D0_F, D0_T0,
                       P_SLOT, P_ID, P_REC, P_F, P_CNT, P_T0)

for _t in (D_F, D_L22, D_CNT, D_T0, D0_ID, D0_CL, D0_REC, D0_F, D0_T0,
           P_SLOT, P_ID, P_REC, P_F, P_CNT, P_T0):
    assert 0x7E1E60 <= _t <= 0x7E1E6A, '暂存变量越界：%06X' % _t


def rec(i):
    return 0x0800 + 22 * i


def world(victim=149, lord_f=9, loyalty=0x00, b0=0x80 | 9, extra=()):
    """victim 为某势力君主；extra 为额外同势力在世武将 ID"""
    WRAM.clear()
    for i in range(225):
        w8(rec(i), 0x00)
        w16(rec(i) + 8, 0x0000)
    for f in range(15):
        w8(0x1DCB + 5 * f, 0x00)
        w8(0x1DCC + 5 * f, 0xFF)
        w8(0x1DCD + 5 * f, 0xFF)
    w16(0x0448, 0x0005)                        # 玩家势力 5
    w8(0x1DCC + 5 * lord_f, victim)            # 君主表
    w8(rec(victim) + 0, b0)                    # +0
    w8(rec(victim) + 8, loyalty)
    w8(rec(victim) + 9, 0x48)                  # 人德（高字节）
    for i in extra:
        w8(rec(i) + 0, 0x80 | lord_f)
        w8(rec(i) + 8, 0x40)
    w16(0x03DE, 0x8000 | victim)               # 槽0 = 受者
    w16(0x03E0, 30)                            # 槽1 = 我方武将
    w16(0x0075, victim)
    w8(rec(30) + 0, 0xB5)
    for t in (D_F, D_L22, D_CNT, D_T0):
        w16(t, 0)
    return victim


def clear_tmp():
    for t in (D0_ID, D0_CL, D0_REC, D0_F, D0_T0,
              P_SLOT, P_ID, P_REC, P_F, P_CNT, P_T0):
        w16(t, 0)


# ============ A. 降服骰插桩 ============
DUEL = build_duel_shim(0xDE, 0xD1, 0xE426)[0]


def run_duel(x=0):
    cpu = CPU(DUEL, base=0xC400)
    cpu.x = x
    cpu.a = 0xDEAD
    cpu.p = 0x00                                # M/X = 16
    cpu.sp = 0xFF                               # 解释器 pull8 按 &0xFF 取址，须从 0xFF 起
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    # 解释器把 JSL 视作立即返回（子例程副作用由用例预设），因此应一路走到末尾 JML
    assert r == 'JML 00:E426', '应回到 BCS 处，实际 %s' % r
    return cpu


def case_duel():
    print('=== A. 降服骰插桩（值 20，条件 0/99）===')
    # A1 孤独君主、忠诚 0 → 写 20
    v = world(loyalty=0x00)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x14 and r8(rec(v) + 9) == 0x48, \
        'A1 期望 +8=$14 +9=$48，实际 %02X/%02X' % (r8(rec(v) + 8), r8(rec(v) + 9))
    print('  ✓ A1 忠诚0 孤独君主 → 写 20（人德保留）')

    # A2 孤独君主、忠诚 99 → 也写 20（新增条件）
    v = world(loyalty=0x63)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x14, 'A2 期望 +8=$14，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A2 忠诚99 孤独君主 → 降为 20')

    # A3 孤独君主、忠诚 50 → 不动（既非 0 也非 99）
    v = world(loyalty=0x32)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x32, 'A3 不应改写，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A3 忠诚50 → 不改写')

    # A4 人数=2 → 不动
    v = world(loyalty=0x00, extra=(60,))
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A4 人数2 不应改写，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A4 势力还有部将 → 不改写')

    # A5 我方君主 → 不动
    v = world(loyalty=0x00, b0=0x80 | 5)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A5 我方君主不应改写'
    print('  ✓ A5 我方君主 → 不改写')

    # A6 非君主（君主表指向别人）→ 不动
    v = world(loyalty=0x00)
    w8(0x1DCC + 5 * 9, 200)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A6 非君主不应改写'
    print('  ✓ A6 非君主 → 不改写')

    # A7 槽 1（X=2）也能命中
    v = world(loyalty=0x00)
    w16(0x03DE, 30); w16(0x03E0, 0x8000 | v)
    clear_tmp(); run_duel(2)
    assert r8(rec(v) + 8) == 0x14, 'A7 槽1 应写 20，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A7 槽 1（X=2）命中')


# ============ B. P1 插桩 ============
P1 = build_p1_shim(0xE42B, 0xE5D4)[0]


def run_p1(carry, x=0):
    cpu = CPU(P1, base=0xCE00)
    cpu.x = x
    cpu.a = 0xDEAD
    cpu.p = 0x01 if carry else 0x00             # bit0 = C
    cpu.sp = 0xFF                               # 同上
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    return r


def case_p1():
    print('=== B. P1 降服分支插桩 ===')
    # B1 君主 + 人数 2 + 骰子成功 → 强制失败
    v = world(loyalty=0x63, extra=(60,))
    clear_tmp()
    r = run_p1(carry=False, x=0)
    assert r == 'JML 00:E42B', 'B1 期望强制失败，实际 %s' % r
    print('  ✓ B1 君主 + 人数2 + 骰子成功 → 强制全灭分支')

    # B2 君主 + 人数 3 → 仍强制失败
    v = world(loyalty=0x63, extra=(60, 61))
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E42B', 'B2'
    print('  ✓ B2 人数 3 → 强制全灭分支')

    # B3 君主 + 人数 1 + 骰子成功 → 放行到归顺
    v = world(loyalty=0x14)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B3'
    print('  ✓ B3 孤独君主 + 骰子成功 → 放行归顺')

    # B4 君主 + 人数 1 + 骰子失败 → 失败
    v = world(loyalty=0x14)
    clear_tmp()
    assert run_p1(True, 0) == 'JML 00:E42B', 'B4'
    print('  ✓ B4 孤独君主 + 骰子失败 → 失败分支')

    # B5 非君主 + 人数 2 + 骰子成功 → 放行（普通武将不受影响）
    v = world(loyalty=0x40, extra=(60,))
    w8(0x1DCC + 5 * 9, 200)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B5'
    print('  ✓ B5 非君主 → 不受拦截')

    # B6 我方君主 + 人数 2 → 放行
    v = world(loyalty=0x63, b0=0x80 | 5, extra=(60,))
    w8(rec(60) + 0, 0x80 | 5)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B6'
    print('  ✓ B6 我方君主 → 不受拦截')

    # B7 槽 1（X=2）
    v = world(loyalty=0x63, extra=(60,))
    w16(0x03DE, 30); w16(0x03E0, 0x8000 | v)
    clear_tmp()
    assert run_p1(False, 2) == 'JML 00:E42B', 'B7'
    print('  ✓ B7 槽 1（X=2）命中')


# ============ C. P0 插桩 ============
P0 = build_p0_shim(0xE5DA)[0]


def run_p0(x=0):
    cpu = CPU(P0, base=0xCC00)
    cpu.x = x
    cpu.a = 0x1234
    cpu.p = 0x00
    cpu.sp = 0xFF                               # 同上
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def case_p0():
    print('=== C. P0 归顺入口插桩 ===')
    # C1 君主 → 置原势力灭亡标志
    v = world(loyalty=0x63)
    w8(0x1DCB + 5 * 9, 0x00)
    w16(0x0139, 0)
    clear_tmp()
    cpu, r = run_p0(0)
    assert r == 'JML 00:E5DA', 'C1 回跳地址错：%s' % r
    assert r8(0x1DCB + 5 * 9) & 0x80, 'C1 应置灭亡标志，实际 %02X' % r8(0x1DCB + 5 * 9)
    assert r16(0x0139) == (0x8000 | v), 'C1 $0139 应写原值，实际 %04X' % r16(0x0139)
    assert cpu.x == 0, 'C1 X 应恢复为 0，实际 %04X' % cpu.x
    print('  ✓ C1 君主归顺 → 原势力置灭亡标志、$0139 原值、X 恢复')

    # C2 非君主 → 不置标志
    v = world(loyalty=0x40)
    w8(0x1DCC + 5 * 9, 200)
    w8(0x1DCB + 5 * 9, 0x00)
    clear_tmp()
    cpu, r = run_p0(0)
    assert r8(0x1DCB + 5 * 9) == 0x00, 'C2 不应置标志'
    assert r16(0x0139) == (0x8000 | v), 'C2 $0139 仍应写原值'
    print('  ✓ C2 非君主 → 不置标志')

    # C3 槽 1（X=2）
    v = world(loyalty=0x63)
    w16(0x03DE, 30); w16(0x03E0, 0x8000 | v)
    w8(0x1DCB + 5 * 9, 0x00)
    clear_tmp()
    cpu, r = run_p0(2)
    assert r8(0x1DCB + 5 * 9) & 0x80, 'C3 槽1 应置标志'
    assert cpu.x == 2, 'C3 X 应恢复为 2'
    print('  ✓ C3 槽 1（X=2）命中，X 恢复')

    # C4 已灭亡的势力重复置位不应出错
    v = world(loyalty=0x63)
    w8(0x1DCB + 5 * 9, 0x80)
    clear_tmp()
    run_p0(0)
    assert r8(0x1DCB + 5 * 9) == 0x80, 'C4 应保持 $80'
    print('  ✓ C4 重复置位幂等')


# ============ D. 显示钩回归 ============
def run_disp(v, base=0xC600, ret=0xF03A):
    code = build_disp_shim(base, ret)[0]
    cpu = CPU(code, base=base)
    cpu.y = 22 * v
    cpu.a = 0xDEAD
    cpu.x = 0xBEEF
    cpu.p = 0x00
    cpu.sp = 0xFF                               # 同上
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0
    assert cpu.y == 22 * v, 'Y 必须保护'
    assert r == 'JML 00:%04X' % ret, '续跑地址错 %s' % r
    return cpu


def case_disp():
    print('=== D. 显示钩回归（v9.4 行为）===')
    v = world(loyalty=0x00)
    clear_tmp(); run_disp(v)
    assert r8(rec(v) + 8) == 0x63 and r8(rec(v) + 9) == 0x48, 'D1'
    print('  ✓ D1 孤独君主 忠诚0 → 写 99（人德保留）')

    v = world(loyalty=0x14)
    clear_tmp(); run_disp(v)
    assert r8(rec(v) + 8) == 0x14, 'D2'
    print('  ✓ D2 忠诚非0 → 不改写')

    v = world(loyalty=0x00, extra=(60,))
    clear_tmp(); run_disp(v)
    assert r8(rec(v) + 8) == 0x00, 'D3'
    print('  ✓ D3 人数2 → 不改写')

    v = world(loyalty=0x00, b0=0x80 | 5)
    clear_tmp(); run_disp(v)
    assert r8(rec(v) + 8) == 0x00, 'D4'
    print('  ✓ D4 我方君主 → 不改写')


if __name__ == '__main__':
    case_duel()
    case_p1()
    case_p0()
    case_disp()
    print('\n全部 21 组用例通过（A7 + B7 + C4 + D4）')
