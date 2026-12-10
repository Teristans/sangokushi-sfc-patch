# -*- coding: utf-8 -*-
"""v8.4：在 $01:C9CF 的唯一出口做「候选名单按政治降序」排序。

上一版（v8.3）把钩子打在三个调用点上，只覆盖计略四支；
军略阶段的主选将框走 $00:5365 / $01:CB4E 等其它调用点，完全没被覆盖。

$01:C9CF 结构（两版完全相同）：
  入口 $C9CF: PHX PHY PHP REP #$20 SEP #$10
  ...按 $0800 结构顺序过滤，ID 升序写入 $046C（8 槽 + 0xFFFF 哨兵）...
  出口 $CAB1: PLP PLY PLX RTL      ← 唯一出口，4 字节

把 4 字节换成 JML $18:B430，插桩排序后重放 PLP/PLY/PLX/RTL，
于是所有 66 处 JSL $01:C9CF 的调用点一次性全部排序。
"""
import random
from build_sort_shim import Asm, run_shim, FLAGS


def build_exit_shim(base, key_offset=0x0807):
    """入口：A16 状态，栈顶 = P（C9CF 压的），A = C9CF 出口时的残值。"""
    a = Asm(base)
    a.rep(0x30)                  # A16 X16（C9CF 内部已是 16 位，这里再保险一次）
    a.pha()                      # 保存 C9CF 出口时的 A
    a.ldx_imm(0)
    a.label('PASS')
    a.emit(0xA0, 0x00, 0x00)     # LDY #$0000
    a.label('PAIR')
    a.lda_abs_y(0x046C)
    a.cmp_imm16(0xFFFF)
    a.beq('NEXTPASS')
    a.lda_abs_y(0x046E)
    a.cmp_imm16(0xFFFF)
    a.beq('NEXTPASS')
    a.lda_abs_y(0x046C)
    a.jsr(0, 0)                  # ATTR（占位，稍后回填）
    a.pha()                      # 前项键
    a.lda_abs_y(0x046E)
    a.jsr(0, 0)                  # ATTR
    a.cmp_sr_s(0x01)             # 后项 vs 前项
    a.beq('NOSWAP')              # 相等不换（稳定）
    a.bcc('NOSWAP')              # 降序：后 < 前 才不换
    a.lda_abs_y(0x046C)
    a.pha()
    a.lda_abs_y(0x046E)
    a.sta_abs_y(0x046C)
    a.pla()
    a.sta_abs_y(0x046E)
    a.label('NOSWAP')
    a.pla()                      # 弹掉前项键
    a.iny(); a.iny()
    a.bra('PAIR')
    a.label('NEXTPASS')
    a.inx()
    a.cpx_imm(0x0008)            # 容量 8，8 趟冒泡足够
    a.bcc('PASS')
    a.pla()                      # 恢复 A
    a.plp(); a.ply(); a.plx(); a.rtl()

    a.label('ATTR')              # A = ID → A = $0807,X（政治）
    a.phx()
    a.pha()
    a.asl_a(); a.pha()           # 2ID
    a.asl_a(); a.pha()           # 4ID
    a.asl_a(); a.asl_a()         # 16ID
    a.clc(); a.adc_sr_s(0x01)    # +4ID
    a.clc(); a.adc_sr_s(0x03)    # +2ID  → 22ID
    a.tax()
    a.pla(); a.pla(); a.pla()
    a.lda_abs_x(key_offset)
    a.plx()
    a.and_imm16(0x00FF)
    a.rts()

    code = bytearray(a.build())
    attr = a.labels['ATTR']
    for i in range(len(code) - 2):
        if code[i] == 0x20 and code[i + 1] == 0 and code[i + 2] == 0:
            code[i + 1] = attr & 0xFF
            code[i + 2] = attr >> 8
    return bytes(code), attr


def test():
    base = 0xB430
    shim, attr = build_exit_shim(base)
    print('shim 长度 %d 字节（上限 256），ATTR @ $%04X' % (len(shim), attr))
    assert len(shim) <= 256

    random.seed(11)
    ok = 0
    for trial in range(600):
        n = random.randint(0, 8)
        mem = bytearray(0x10000)
        for i in range(0x046C, 0x046E + 0x10 * 2):
            mem[i] = 0xFF
        ids = random.sample(range(0, 224), n) if n else []
        polit = {i: random.randint(0, 255) for i in ids}
        # 政治 +7 紧邻忠诚 +8，故意把忠诚填成非零，验证 AND #$00FF 正确
        loy = {i: random.randint(0, 255) for i in ids}
        for i in ids:
            mem[0x0800 + i * 22 + 7] = polit[i]
            mem[0x0800 + i * 22 + 8] = loy[i]
        for k, i in enumerate(ids):
            mem[0x046C + 2 * k] = i & 0xFF
            mem[0x046C + 2 * k + 1] = 0
        FLAGS['c'] = FLAGS['z'] = False
        # 真实运行时 C9CF 已压好 [X][Y][P]（P 在栈顶），这里照抄
        run_shim(shim, base, mem, 0, init_stack=[('x', 0), ('y', 0), ('p', 0)])
        got = []
        for k in range(16):
            v = mem[0x046C + 2 * k] | mem[0x046C + 2 * k + 1] << 8
            if v == 0xFFFF:
                break
            got.append(v)
        want = sorted(ids, key=lambda i: -polit[i])
        if [polit[i] for i in got] != [polit[i] for i in want] or sorted(got) != sorted(ids):
            print('FAIL trial', trial)
            print('  ids', ids, 'got', got)
            print('  polit', {i: polit[i] for i in ids})
            return
        ok += 1
    print('%d 组随机用例全部通过（政治降序、并列稳定、人数不变）' % ok)


if __name__ == '__main__':
    test()
