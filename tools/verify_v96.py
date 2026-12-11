#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.6 四段插桩的单元测试（迷你 65816 解释器，不跑游戏）。

覆盖：
  A. 降服骰插桩（$18:C400）—— 条件「忠诚 0 或 99」→ 写 20
  B. P1 降服分支插桩（$18:CE00）—— 在世人数 >= 2 的君主强制走失败
  C. P0 归顺入口插桩（$18:CC00）—— 目标是君主则置其原势力灭亡标志
  D. 显示钩（$18:C600 / C800 / CA00）—— v9.6 新规则：
       非君主 / 我方君主   → 不动
       君主 + 敌方 + 人数1 → 忠诚 0 → 99；已有值保持
       君主 + 敌方 + 人数>=2 → 忠诚清 0（`---`）
"""
from verify_v90 import CPU, WRAM, r8, w8, r16, w16
from build_v96 import (build_duel_shim, build_p1_shim, build_p0_shim,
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
    assert r == 'JML 00:E426', '应回到 BCS 处，实际 %s' % r
    return cpu


def case_duel():
    print('=== A. 降服骰插桩（值 20，条件 0/99）===')
    v = world(loyalty=0x00)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x14 and r8(rec(v) + 9) == 0x48, \
        'A1 期望 +8=$14 +9=$48，实际 %02X/%02X' % (r8(rec(v) + 8), r8(rec(v) + 9))
    print('  ✓ A1 忠诚0 孤独君主 → 写 20（人德保留）')

    v = world(loyalty=0x63)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x14, 'A2 期望 +8=$14，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A2 忠诚99 孤独君主 → 降为 20')

    v = world(loyalty=0x32)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x32, 'A3 不应改写，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A3 忠诚50 → 不改写')

    v = world(loyalty=0x00, extra=(60,))
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A4 人数2 不应改写，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ A4 势力还有部将 → 不改写')

    v = world(loyalty=0x00, b0=0x80 | 5)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A5 我方君主不应改写'
    print('  ✓ A5 我方君主 → 不改写')

    v = world(loyalty=0x00)
    w8(0x1DCC + 5 * 9, 200)
    clear_tmp(); run_duel(0)
    assert r8(rec(v) + 8) == 0x00, 'A6 非君主不应改写'
    print('  ✓ A6 非君主 → 不改写')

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
    cpu.sp = 0xFF
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    return r


def case_p1():
    print('=== B. P1 降服分支插桩 ===')
    world(loyalty=0x63, extra=(60,))
    clear_tmp()
    assert run_p1(carry=False, x=0) == 'JML 00:E42B', 'B1'
    print('  ✓ B1 君主 + 人数2 + 骰子成功 → 强制全灭分支')

    world(loyalty=0x63, extra=(60, 61))
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E42B', 'B2'
    print('  ✓ B2 人数 3 → 强制全灭分支')

    world(loyalty=0x14)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B3'
    print('  ✓ B3 孤独君主 + 骰子成功 → 放行归顺')

    world(loyalty=0x14)
    clear_tmp()
    assert run_p1(True, 0) == 'JML 00:E42B', 'B4'
    print('  ✓ B4 孤独君主 + 骰子失败 → 失败分支')

    world(loyalty=0x40, extra=(60,))
    w8(0x1DCC + 5 * 9, 200)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B5'
    print('  ✓ B5 非君主 → 不受拦截')

    world(loyalty=0x63, b0=0x80 | 5, extra=(60,))
    w8(rec(60) + 0, 0x80 | 5)
    clear_tmp()
    assert run_p1(False, 0) == 'JML 00:E5D4', 'B6'
    print('  ✓ B6 我方君主 → 不受拦截')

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
    cpu.sp = 0xFF
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    return cpu, r


def case_p0():
    print('=== C. P0 归顺入口插桩 ===')
    v = world(loyalty=0x63)
    w8(0x1DCB + 5 * 9, 0x00)
    w16(0x0139, 0)
    clear_tmp()
    cpu, r = run_p0(0)
    assert r == 'JML 00:E5DA', 'C1 回跳地址错：%s' % r
    assert r8(0x1DCB + 5 * 9) & 0x80, 'C1 应置灭亡标志，实际 %02X' % r8(0x1DCB + 5 * 9)
    assert r16(0x0139) == (0x8000 | v), 'C1 $0139 应写原值，实际 %04X' % r16(0x0139)
    assert cpu.x == 0, 'C1 X 应恢复为 0'
    print('  ✓ C1 君主归顺 → 原势力置灭亡标志、$0139 原值、X 恢复')

    v = world(loyalty=0x40)
    w8(0x1DCC + 5 * 9, 200)
    w8(0x1DCB + 5 * 9, 0x00)
    clear_tmp()
    cpu, r = run_p0(0)
    assert r8(0x1DCB + 5 * 9) == 0x00, 'C2 不应置标志'
    assert r16(0x0139) == (0x8000 | v), 'C2 $0139 仍应写原值'
    print('  ✓ C2 非君主 → 不置标志')

    v = world(loyalty=0x63)
    w16(0x03DE, 30); w16(0x03E0, 0x8000 | v)
    w8(0x1DCB + 5 * 9, 0x00)
    clear_tmp()
    cpu, r = run_p0(2)
    assert r8(0x1DCB + 5 * 9) & 0x80, 'C3 槽1 应置标志'
    assert cpu.x == 2, 'C3 X 应恢复为 2'
    print('  ✓ C3 槽 1（X=2）命中，X 恢复')

    world(loyalty=0x63)
    w8(0x1DCB + 5 * 9, 0x80)
    clear_tmp()
    run_p0(0)
    assert r8(0x1DCB + 5 * 9) == 0x80, 'C4 应保持 $80'
    print('  ✓ C4 重复置位幂等')


# ============ D. 显示钩（v9.6 新规则）============
DISP_SITES = [(0xC600, 0xF03A), (0xC800, 0xF141), (0xCA00, 0xF924)]


def run_disp(v, base=0xC600, ret=0xF03A):
    code = build_disp_shim(base, ret)[0]
    cpu = CPU(code, base=base)
    cpu.y = 22 * v
    cpu.a = 0xDEAD
    cpu.x = 0xBEEF
    cpu.p = 0x00
    cpu.sp = 0xFF
    sp0 = cpu.sp
    r = cpu.run()
    assert ((sp0 - cpu.sp) & 0xFF) == 0, '栈不平衡 %d' % ((sp0 - cpu.sp) & 0xFF)
    assert cpu.y == 22 * v, 'Y 必须保护'
    assert cpu.x == 0xBEEF, 'X 必须保护，实际 %04X' % cpu.x
    assert r == 'JML 00:%04X' % ret, '续跑地址错 %s' % r
    return cpu


def case_disp():
    print('=== D. 显示钩（v9.6：孤独→99 / 有部将→---）===')
    # D1 孤独君主、忠诚 0 → 写 99，人德保留，绘制时读到 99
    v = world(loyalty=0x00)
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x63 and r8(rec(v) + 9) == 0x48, \
        'D1 期望 +8=$63 +9=$48，实际 %02X/%02X' % (r8(rec(v) + 8), r8(rec(v) + 9))
    assert cpu.a == 0x0063, 'D1 绘制时应读到 $63，实际 %04X' % cpu.a
    print('  ✓ D1 孤独君主 忠诚0 → 写 99（人德保留，绘制读到 99）')

    # D2 孤独君主、忠诚 20（脚本设定）→ 原样保留
    v = world(loyalty=0x14)
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x14 and cpu.a == 0x0014, \
        'D2 期望保持 $14，实际 %02X / A=%04X' % (r8(rec(v) + 8), cpu.a)
    print('  ✓ D2 孤独君主 忠诚20 → 保持 20')

    # D3 孤独君主、忠诚 98（曾被离间）→ 保持 98（不强行改）
    v = world(loyalty=0x62)
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x62 and cpu.a == 0x0062, 'D3 保持 98'
    print('  ✓ D3 孤独君主 忠诚98 → 保持 98')

    # D4 君主 + 人数2、忠诚 0 → 仍 0（显示 ---）
    v = world(loyalty=0x00, extra=(60,))
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x00 and cpu.a == 0x0000, \
        'D4 期望 0，实际 %02X / A=%04X' % (r8(rec(v) + 8), cpu.a)
    print('  ✓ D4 君主 + 人数2 忠诚0 → 0（---）')

    # D5 君主 + 人数2、忠诚 99 → 清 0（本次新增：隐藏）
    v = world(loyalty=0x63, extra=(60,))
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x00, 'D5 期望清 0，实际 %02X' % r8(rec(v) + 8)
    assert r8(rec(v) + 9) == 0x48, 'D5 人德应保留'
    assert cpu.a == 0x0000, 'D5 绘制时应读到 0，实际 %04X' % cpu.a
    print('  ✓ D5 君主 + 人数2 忠诚99 → 清 0（显示 ---，人德保留）')

    # D6 君主 + 人数2、忠诚 98（离间后添部将的实机场景）→ 清 0
    v = world(loyalty=0x62, extra=(60,))
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x00, 'D6 期望清 0，实际 %02X' % r8(rec(v) + 8)
    print('  ✓ D6 君主 + 人数2 忠诚98 → 清 0（实机场景）')

    # D7 我方君主 + 人数2 + 忠诚 99 → 不动
    v = world(loyalty=0x63, b0=0x80 | 5)
    w8(rec(60) + 0, 0x80 | 5); w8(rec(60) + 8, 0x40)
    clear_tmp()
    cpu = run_disp(v)
    assert r8(rec(v) + 8) == 0x63 and cpu.a == 0x0063, 'D7 我方君主不应改动'
    print('  ✓ D7 我方君主 → 不改动')

    # D8 非君主 + 人数1 + 忠诚0 → 不写 99
    v = world(loyalty=0x00)
    w8(0x1DCC + 5 * 9, 200)
    clear_tmp()
    run_disp(v)
    assert r8(rec(v) + 8) == 0x00, 'D8 非君主不应写 99'
    print('  ✓ D8 非君主 → 不写 99')

    # D9 三个显示点行为一致（含各自的续跑地址）
    for base, ret in DISP_SITES:
        v = world(loyalty=0x63, extra=(60,))
        w8(rec(60) + 8, 0x40)
        clear_tmp()
        run_disp(v, base, ret)
        assert r8(rec(v) + 8) == 0x00, 'D9 %04X 未隐藏' % base
        v = world(loyalty=0x00)
        clear_tmp()
        run_disp(v, base, ret)
        assert r8(rec(v) + 8) == 0x63, 'D9 %04X 未写 99' % base
    print('  ✓ D9 三处显示点（C600/C800/CA00）行为一致')


if __name__ == '__main__':
    case_duel()
    case_p1()
    case_p0()
    case_disp()
    print('\n全部 25 组用例通过（A7 + B7 + C4 + D9）')
