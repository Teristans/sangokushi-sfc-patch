#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v9.3：单挑降服判定前，把「忠诚=0 且势力只剩他一人」的敌方君主忠诚临时改成 99，
      让游戏原生降服骰 ($01:D1DE) 掷骰成功 → 走 $00:E5D4 原生归顺：
      自动进名册、头像正常、弹降参台词。

与 v9.2 的区别
--------------
v9.2 钩在 $EA2C（体力归零、正要写 $C0 处死那一刻）强行改写记录 + 强制灭亡，
      stage1/stage2 复杂，实测头像黑、不进名册。
v9.3 改为钩在**降服判定之前**：降服骰在体力还很高时就会触发（实测体力29/体力1
      都命中过），它读 $0808,Y（忠诚），忠诚=0 直接 SEC=判定失败 → 战死。
      只要在它之前把忠诚改成 99，就能进入原生降服 → 原生归顺，全程走游戏自己的
      路径，不碰 stage1/stage2，无副作用。

机制铁证（来自反汇编 + 实机探针 diag_surrender_probe.lua）
----------------------------------------------------------
  降服骰 $01:D1DE:
    D1FF  LDA $0808,Y      读目标忠诚
    D208  BEQ $D1F3        忠诚==0 → SEC/RTL（降服判定失败 → 战死、头像黑）
    忠诚非0 → 按忠诚分档掷骰（越低越易降服）
  调用者 $00:E41F (JP 文件 0x641F / CHT 文件 0x640F):
    A9 28 00         LDA #$0028
    22 DE D1 01      JSL $01:D1DE     ← JP 目标 D1DE / CHT 目标 D1D9
    B0 03            BCS $E42B        成功(CLC)→不跳→JMP $E5D4 归顺；失败(SEC)→跳走
    4C D4 E5         JMP $E5D4

插桩逻辑（逐条复刻实机验证成功的 diag_surrender_sim.lua）
----------------------------------------------------------
  遍历两个单挑槽 $03DE/$03E0：
    id = word & $7FFF, 1<=id<=224
    +8(忠诚)==0 且 f=+0低4位 且 $1DCC+5f==id(是君主) 且 $0448!=f(非我方)
    且 countFaction(f)==1（势力只剩他） → +8 低字节写 99（保留人德高字节）
  末尾重建 LDA #$0028 / JSL $01:D1DE / JML 回 BCS 处。

钩点（两版都从 ROM 字节确认）
----------------------------
  JP  : 文件 0x641F  $00:E41F  原字节 A9 28 00 22 DE D1 01 → JML $18:C400 + NOP NOP
  CHT : 文件 0x640F  $00:E40F  原字节 A9 28 00 22 D9 D1 01 → JML $18:C400 + NOP NOP
插桩落 $18:C400（文件 0xC4400），基线 v8.9（该区全 FF）。
"""
import hashlib
import os

BASE = r'D:/Game/SFC'
SHIM_FILE = 0xC4400          # $18:C400
SHIM_BANK = 0x18

# 两版：基线 → 成品，降服骰 JSL 目标，返回地址（BCS 处），是否繁中
JOBS = [
    ('JP',  'Sangokushi1_Balance_v8.9.sfc',     'Sangokushi1_Balance_v9.3.sfc',
     0x641F, 0xD1DE, 0xE426, False),
    ('CHT', 'Sangokushi1_CHT_Balance_v8.9.sfc', 'Sangokushi1_CHT_Balance_v9.3.sfc',
     0x640F, 0xD1D9, 0xE416, True),
]

HOOK_OLD = bytes.fromhex('a92800 22xxxx01'.replace('xxxx', '0000'))
# 逐版校验用完整字节：JP a9280022ded101 / CHT a9280022d9d101
HOOK_OLD_BY_TAG = {
    'JP':  bytes.fromhex('a9280022ded101'),
    'CHT': bytes.fromhex('a9280022d9d101'),
}

# ---- 暂存（$7E:1E60 起；v8.8 探针实测游戏从不写；v9.3 基于 v8.9 该区空闲）----
T_ID   = 0x7E1E60     # 当前槽武将 ID
T_F    = 0x7E1E62     # 势力号
T_CNT  = 0x7E1E64     # 同势力在世人数
T_OF   = 0x7E1E66     # 22*ID（记录偏移）
T0     = 0x7E1E68     # 临时
T_SLOT = 0x7E1E6A     # 槽索引 0/1


class Asm:
    def __init__(self, base):
        self.BASE = base
        self.b = bytearray()
        self.lab = {}
        self.fix = []
        self.jfix = []
        self.lst = []

    def emit(self, name, *bs):
        off = len(self.b)
        self.b += bytes(bs)
        self.lst.append((off, name, ' '.join('%02X' % x for x in bs[0:6])))
        return off

    def label(self, n):
        self.lab[n] = len(self.b)

    def br(self, op, target, name=''):
        # 插桩较长，短相对跳转会超 ±127；统一转成长跳转形式：
        #   条件跳转 = 反条件 skip3 + JMP target；BRA = 直接 JMP target
        # JMP abs 的目标由 resolve() 填 BASE+label，始终落在本 bank 内，安全。
        if op == 0x80:
            self.j(target, name)
        else:
            self.cj(op, target, name)

    def cj(self, cond, target, name=''):
        inv = {0xF0: 0xD0, 0xD0: 0xF0, 0x90: 0xB0, 0xB0: 0x90}[cond]
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([inv, 0x03, 0x4C, 0, 0])
        self.jfix.append((off + 3, target))

    def j(self, target, name=''):
        off = len(self.b)
        self.lst.append((off, name, ''))
        self.b += bytes([0x4C, 0, 0])
        self.jfix.append((off + 1, target))

    def jml(self, bank, addr, name=''):
        self.emit(name or ('JML $%02X:%04X' % (bank, addr)), 0x5C,
                  addr & 0xFF, (addr >> 8) & 0xFF, bank)

    def lda_i(self, v):   self.emit('LDA #$%04X' % v, 0xA9, v & 0xFF, v >> 8)
    def lda_l(self, a):   self.emit('LDA $%06X' % a, 0xAF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def lda_lx(self, a):  self.emit('LDA $%06X,X' % a, 0xBF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_l(self, a):   self.emit('STA $%06X' % a, 0x8F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def sta_lx(self, a):  self.emit('STA $%06X,X' % a, 0x9F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def adc_l(self, a):   self.emit('ADC $%06X' % a, 0x6F, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def cmp_l(self, a):   self.emit('CMP $%06X' % a, 0xCF, a & 0xFF, (a >> 8) & 0xFF, a >> 16)
    def ldx_i(self, v):   self.emit('LDX #$%04X' % v, 0xA2, v & 0xFF, v >> 8)
    def cpy_i(self, v):   self.emit('CPY #$%04X' % v, 0xC0, v & 0xFF, v >> 8)
    def cpx_i(self, v):   self.emit('CPX #$%04X' % v, 0xE0, v & 0xFF, v >> 8)
    def cmp_i(self, v):   self.emit('CMP #$%04X' % v, 0xC9, v & 0xFF, v >> 8)
    def and_i(self, v):   self.emit('AND #$%04X' % v, 0x29, v & 0xFF, v >> 8)
    def ora_i(self, v):   self.emit('ORA #$%04X' % v, 0x09, v & 0xFF, v >> 8)
    def op(self, *bs):    self.emit(' '.join('%02X' % x for x in bs), *bs)

    def resolve(self):
        for off, target in self.fix:
            d = self.lab[target] - (off + 2)
            assert -128 <= d <= 127, ('相对跳转超界', hex(off), target, d)
            self.b[off + 1] = d & 0xFF
        for pos, target in self.jfix:
            addr = self.BASE + self.lab[target]
            self.b[pos] = addr & 0xFF
            self.b[pos + 1] = addr >> 8


def rec_off22(a):
    """A(ID) → A = 22*ID；T0/T_OF 当暂存。"""
    a.sta_l(T0)                 # T0 = ID
    a.op(0x0A)                  # 2I
    a.sta_l(T_OF)
    a.op(0x0A, 0x0A)            # 8I
    a.op(0x18); a.adc_l(T_OF)   # 10I
    a.op(0x18); a.adc_l(T0)     # 11I
    a.op(0x0A)                  # 22I
    a.sta_l(T_OF)               # T_OF = 22*ID


def build_shim(surrender_lo, surrender_hi, ret_addr):
    a = Asm(0xC400)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0x48, 0xDA, 0x5A)          # PHA; PHX; PHY

    # T_SLOT = 0
    a.lda_i(0); a.sta_l(T_SLOT)

    a.label('slot_loop')
    # 槽地址 = $03DE + 2*slot；读 word → id = & $7FFF
    a.lda_l(T_SLOT)
    a.op(0x0A)                      # 2*slot
    a.op(0x18, 0x69, 0xDE, 0x03)    # CLC; ADC #$03DE
    a.op(0xAA)                      # TAX : X = 槽地址
    a.lda_lx(0x7E0000)              # LDA $7E0000,X = 槽 word
    a.and_i(0x7FFF)
    a.sta_l(T_ID)

    # if id<1 or id>224 -> next slot
    a.cmp_i(1)
    a.br(0x90, 'next_slot', 'BCC next (id<1)')
    a.lda_l(T_ID)
    a.cmp_i(224)
    a.br(0xB0, 'next_slot', 'BCS next (id>224)')

    # 记录偏移 22*id，X = 偏移
    a.lda_l(T_ID)
    rec_off22(a)
    a.lda_l(T_OF); a.op(0xAA)       # TAX : X = 22*id

    # 忠诚 +8 低字节 == 0
    a.lda_lx(0x7E0808)
    a.and_i(0x00FF)
    a.br(0xD0, 'next_slot', 'BNE next (忠诚非0)')

    # f = +0 低4位
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(T_F)

    # 势力表 $1DCC+5f 的君主ID == id
    a.lda_l(T_F)
    a.op(0x0A, 0x0A)                # 4f
    a.sta_l(T0)
    a.lda_l(T_F)
    a.op(0x18); a.adc_l(T0)         # 5f
    a.op(0xAA)                      # TAX
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(T_ID)
    a.br(0xD0, 'next_slot', 'BNE next (不是君主)')

    # 玩家势力 $0448 != f
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.cmp_l(T_F)
    a.br(0xF0, 'next_slot', 'BEQ next (我方势力)')

    # countFaction(f): 遍历225人，bit7=1 且 +0低4位==f
    a.lda_i(0); a.sta_l(T_CNT)
    a.ldx_i(0)
    a.label('cnt_loop')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00FF)
    a.and_i(0x0080)                 # bit7（在世）
    a.br(0xF0, 'cnt_next', 'BEQ cnt_next')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(T_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next')
    a.lda_l(T_CNT); a.op(0x1A); a.sta_l(T_CNT)   # cnt++
    a.label('cnt_next')
    a.op(0x8A)                      # TXA
    a.op(0x18, 0x69, 0x16, 0x00)    # CLC; ADC #$0016 (+22)
    a.op(0xAA)                      # TAX
    a.br(0x80, 'cnt_loop', 'BRA cnt_loop')
    a.label('cnt_done')

    a.lda_l(T_CNT)
    a.cmp_i(1)
    a.br(0xD0, 'next_slot', 'BNE next (人数!=1)')

    # === 命中：+8 低字节写 99，保留高字节人德 ===
    a.lda_l(T_OF); a.op(0xAA)       # TAX : X = 22*id
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)                 # 保留人德
    a.ora_i(0x0063)                 # 忠诚 99
    a.sta_lx(0x7E0808)
    a.br(0x80, 'restore', 'BRA restore (已命中)')

    a.label('next_slot')
    a.lda_l(T_SLOT); a.op(0x1A); a.sta_l(T_SLOT)   # slot++
    a.cmp_i(2)
    a.br(0x90, 'slot_loop', 'BCC slot_loop')

    a.label('restore')
    a.op(0x7A, 0xFA, 0x68, 0x28)    # PLY; PLX; PLA; PLP

    # 重建被覆盖的原指令并回原流程
    a.lda_i(0x0028)                 # LDA #$0028（PLP 后 M=0，16位）
    a.emit('JSL $01:%04X' % ((surrender_hi << 8) | surrender_lo),
           0x22, surrender_lo, surrender_hi, 0x01)
    a.jml(0x00, ret_addr, 'JML $00:%04X (回 BCS)' % ret_addr)

    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_hook():
    # 65816 JML = 5C lo hi bank = 4 字节（不是 5）。原指令 LDA #$0028(3) +
    # JSL $01:xxxx(4) 共 7 字节 → JML(4) + NOP NOP NOP(3) = 7 字节，长度必须相等。
    return bytes([0x5C, 0x00, 0xC4, SHIM_BANK, 0xEA, 0xEA, 0xEA])


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    for tag, base_name, out_name, hook_off, slo, shi, ret, is_cht in [
        (t, b, o, h, s & 0xFF, s >> 8, r, c)
        for (t, b, o, h, s, r, c) in JOBS
    ]:
        shim, lst, lab = build_shim(slo, shi, ret)
        print('\n===== %s  基线 %s =====' % (tag, base_name))
        print('插桩 %d 字节 @ $18:C400' % len(shim))
        for off, name, hx in lst:
            print('  C%04X  %-32s %s' % (off, name, hx))

        rom = bytearray(open(os.path.join(BASE, base_name), 'rb').read())
        old = bytes(rom[hook_off:hook_off + 7])
        exp = HOOK_OLD_BY_TAG[tag]
        assert old == exp, '%s 钩点 %06X 期望 %s 实际 %s' % (
            tag, hook_off, exp.hex(' '), old.hex(' '))
        hook = build_hook()
        rom[hook_off:hook_off + 7] = hook
        assert all(x == 0xFF for x in rom[SHIM_FILE:SHIM_FILE + len(shim)]), '插桩区不是空白'
        rom[SHIM_FILE:SHIM_FILE + len(shim)] = shim
        print('  钩点 %06X  %s -> %s' % (hook_off, old.hex(' '), hook.hex(' ')))

        rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
        s = (sum(rom) + 0x1FE) & 0xFFFF
        c = s ^ 0xFFFF
        rom[0x7FDC] = s & 0xFF
        rom[0x7FDD] = s >> 8
        rom[0x7FDE] = c & 0xFF
        rom[0x7FDF] = c >> 8

        dst = os.path.join(BASE, out_name)
        open(dst, 'wb').write(rom)
        d = open(dst, 'rb').read()
        orig_name = ('横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc' if is_cht
                     else 'Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc')
        orig = open(os.path.join(BASE, orig_name), 'rb').read()
        segs, i = [], 0
        while i < len(d):
            if orig[i] != d[i]:
                j = i
                while j < len(d) and orig[j] != d[j]:
                    j += 1
                segs.append((i, j)); i = j
            else:
                i += 1
        print('  checksum 0x%04X  与原版差 %d 段 / %d 字节' % (
            s, len(segs), sum(j - i for i, j in segs)))
        print('  ROM MD5 %s' % hashlib.md5(d).hexdigest())
        ips = bytearray(b'PATCH')
        for i, j in segs:
            ips += ips_record(i, d[i:j])
        ips += b'EOF'
        ips_name = ('cht_balance_v9.3.ips' if is_cht else 'jp_balance_v9.3.ips')
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ips_path = os.path.join(repo_root, 'patches', 'balance', ips_name)
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (
            ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
