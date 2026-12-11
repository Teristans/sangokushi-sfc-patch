#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v9.4 = v9.3（降服骰前改写忠诚，已实机验证通过）
     + 【新】忠诚显示点持久改写：把「忠诚=0 且势力只剩他一人」的君主忠诚写成 99，
            让情报页把 `---` 显示成具体数字 99，为离间计等功能打基础。

v9.3（不改动，逐字节照搬）
--------------------------
  钩 $00:E41F（降服骰调用前，日文；繁中 $00:E40F）
  插桩 $18:C400：两槽遍历 → 忠诚0 + 君主 + 非我方 + 人数=1 → 写 99
  ⇒ 裸机单挑孤独君主必定能进入原生降服 → 原生归顺（实机四点全过）。

v9.4 新增（本文件）
-------------------
  游戏显示忠诚的三处代码，结构完全相同：
      B9 08 08        LDA $0808,Y      ; Y = 22*ID（记录偏移）
      29 FF 00        AND #$00FF       ; 取忠诚低字节
      D0/F0 xx        BNE/BEQ ...
  忠诚 == 0 时画字库 $0179 三次（显示 `---`），非 0 才画数字。
  所以只要把 RAM 里的忠诚改成非 0，情报页自然显示数字，不需要改显示逻辑。

  钩法：把上面 6 字节（LDA+AND）换成 JML $18:Cxxx(4) + NOP NOP(2)，
  插桩里先判断再「原样重建 LDA/AND 并把结果交给原 BNE/BEQ」：

      f      = 记录 +0 低 4 位（势力）
      lord   = $7E:1DCC + 5f 低字节（该势力君主 ID）
      id*22  == Y            ← 是君主（不做除法，直接乘回来比）
      f != $7E:0448          （非玩家势力；玩家自己的君主保持 `---`）
      countFaction(f) == 1   （势力只剩他一人）
      → 记录 +8 低字节 = 99（保留高字节人德）

  判定条件与 v9.3 完全一致，区别只是触发时机：v9.3 在降服骰前，v9.4 在显示忠诚时。
  显示时改写是持久的（写进 RAM 记录），所以之后离间计/属性页看到的都是 99。

插桩位置（两版都从 ROM 字节确认，模式均为 B9 08 08 29 FF 00）
--------------------------------------------------------------
  日文 : 文件 0x7034 → $18:C600 / 0x713B → $18:C800 / 0x791E → $18:CA00
  繁中 : 文件 0x7024 → $18:C600 / 0x712B → $18:C800 / 0x790E → $18:CA00
  三处的续跑地址（原 6 字节之后）：
  日文 $00:F03A / $00:F141 / $00:F924      繁中 $00:F02A / $00:F131 / $00:F914
"""
import hashlib
import os

BASE = r'D:/Game/SFC'

# v9.3 降服骰插桩（与 build_v93.py 逐字节一致，勿改）
SHIM_FILE = 0xC4400          # $18:C400
SHIM_BANK = 0x18

# v9.4 新增的三段显示钩插桩
DISP_SHIMS = [0xC600, 0xC800, 0xCA00]          # 低 16 位（bank $18）

JOBS = [
    dict(tag='JP',
         base='Sangokushi1_Balance_v8.9.sfc',
         out='Sangokushi1_Balance_v9.4.sfc',
         duel_hook=0x641F, duel_slo=0xDE, duel_shi=0xD1, duel_ret=0xE426,
         duel_old=bytes.fromhex('a9280022ded101'),
         disp=[(0x7034, 0xC600, 0xF03A),
               (0x713B, 0xC800, 0xF141),
               (0x791E, 0xCA00, 0xF924)],
         ips='jp_balance_v9.4.ips',
         orig='Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc'),
    dict(tag='CHT',
         base='Sangokushi1_CHT_Balance_v8.9.sfc',
         out='Sangokushi1_CHT_Balance_v9.4.sfc',
         duel_hook=0x640F, duel_slo=0xD9, duel_shi=0xD1, duel_ret=0xE416,
         duel_old=bytes.fromhex('a9280022d9d101'),
         disp=[(0x7024, 0xC600, 0xF02A),
               (0x712B, 0xC800, 0xF131),
               (0x790E, 0xCA00, 0xF914)],
         ips='cht_balance_v9.4.ips',
         orig='横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc'),
]

HOOK_OLD = bytes.fromhex('b9080829ff00')       # LDA $0808,Y; AND #$00FF

# ---- v9.3 暂存（$7E:1E60 起；实机已验证不与游戏冲突）----
T_ID   = 0x7E1E60
T_F    = 0x7E1E62
T_CNT  = 0x7E1E64
T_OF   = 0x7E1E66
T0     = 0x7E1E68
T_SLOT = 0x7E1E6A

# ---- v9.4 显示钩暂存：复用 v9.3 那 12 字节（$7E:1E60-$1E6B），该区间已两轮实机验证安全 ----
# 两段插桩不会同时执行（显示发生在菜单/情报页，降服骰发生在单挑结算），故可复用。
D_F    = 0x7E1E62     # 势力        （= v9.3 的 T_F）
D_L22  = 0x7E1E66     # 22*君主ID   （= v9.3 的 T_OF）
D_CNT  = 0x7E1E64     # 同势力在世人数（= v9.3 的 T_CNT）
D_T0   = 0x7E1E68     # 乘法暂存    （= v9.3 的 T0）
# 注：Y（记录偏移）始终在 Y 寄存器里，不用内存暂存（TYA 随时可取）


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
    a.sta_l(T0)
    a.op(0x0A)
    a.sta_l(T_OF)
    a.op(0x0A, 0x0A)
    a.op(0x18); a.adc_l(T_OF)
    a.op(0x18); a.adc_l(T0)
    a.op(0x0A)
    a.sta_l(T_OF)


def build_duel_shim(surrender_lo, surrender_hi, ret_addr):
    """v9.3 原样（逐字节一致）"""
    a = Asm(0xC400)
    a.op(0x08, 0xC2, 0x30)          # PHP; REP #$30
    a.op(0x48, 0xDA, 0x5A)          # PHA; PHX; PHY
    a.lda_i(0); a.sta_l(T_SLOT)
    a.label('slot_loop')
    a.lda_l(T_SLOT)
    a.op(0x0A)
    a.op(0x18, 0x69, 0xDE, 0x03)
    a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0x7FFF)
    a.sta_l(T_ID)
    a.cmp_i(1)
    a.br(0x90, 'next_slot', 'BCC next (id<1)')
    a.lda_l(T_ID)
    a.cmp_i(224)
    a.br(0xB0, 'next_slot', 'BCS next (id>224)')
    a.lda_l(T_ID)
    rec_off22(a)
    a.lda_l(T_OF); a.op(0xAA)
    a.lda_lx(0x7E0808)
    a.and_i(0x00FF)
    a.br(0xD0, 'next_slot', 'BNE next (忠诚非0)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.sta_l(T_F)
    a.lda_l(T_F)
    a.op(0x0A, 0x0A)
    a.sta_l(T0)
    a.lda_l(T_F)
    a.op(0x18); a.adc_l(T0)
    a.op(0xAA)
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)
    a.cmp_l(T_ID)
    a.br(0xD0, 'next_slot', 'BNE next (不是君主)')
    a.lda_l(0x7E0448)
    a.and_i(0x00FF)
    a.cmp_l(T_F)
    a.br(0xF0, 'next_slot', 'BEQ next (我方势力)')
    a.lda_i(0); a.sta_l(T_CNT)
    a.ldx_i(0)
    a.label('cnt_loop')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00FF)
    a.and_i(0x0080)
    a.br(0xF0, 'cnt_next', 'BEQ cnt_next')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(T_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next')
    a.lda_l(T_CNT); a.op(0x1A); a.sta_l(T_CNT)
    a.label('cnt_next')
    a.op(0x8A)
    a.op(0x18, 0x69, 0x16, 0x00)
    a.op(0xAA)
    a.br(0x80, 'cnt_loop', 'BRA cnt_loop')
    a.label('cnt_done')
    a.lda_l(T_CNT)
    a.cmp_i(1)
    a.br(0xD0, 'next_slot', 'BNE next (人数!=1)')
    a.lda_l(T_OF); a.op(0xAA)
    a.lda_lx(0x7E0808)
    a.and_i(0xFF00)
    a.ora_i(0x0063)
    a.sta_lx(0x7E0808)
    a.br(0x80, 'restore', 'BRA restore (已命中)')
    a.label('next_slot')
    a.lda_l(T_SLOT); a.op(0x1A); a.sta_l(T_SLOT)
    a.cmp_i(2)
    a.br(0x90, 'slot_loop', 'BCC slot_loop')
    a.label('restore')
    a.op(0x7A, 0xFA, 0x68, 0x28)    # PLY; PLX; PLA; PLP
    a.lda_i(0x0028)
    a.emit('JSL $01:%04X' % ((surrender_hi << 8) | surrender_lo),
           0x22, surrender_lo, surrender_hi, 0x01)
    a.jml(0x00, ret_addr, 'JML $00:%04X (回 BCS)' % ret_addr)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def build_disp_shim(base16, ret_cpu):
    """显示忠诚前：孤独君主忠诚 0 → 99（持久写入记录）。"""
    a = Asm(base16)
    a.op(0x08, 0xC2, 0x30)              # PHP; REP #$30
    a.op(0x5A, 0xDA)                    # PHY; PHX（Y = 22*ID，全程不动）

    # 忠诚 = 记录 +8 低字节
    a.op(0x98); a.op(0x18, 0x69, 0x08, 0x08); a.op(0xAA)     # TYA; CLC; ADC #$0808; TAX
    a.lda_lx(0x7E0000)
    a.and_i(0x00FF)
    a.br(0xD0, 'done', 'BNE done (忠诚非0)')

    # f = +0 低 4 位
    a.op(0x98); a.op(0x18, 0x69, 0x00, 0x08); a.op(0xAA)     # TYA; CLC; ADC #$0800; TAX
    a.lda_lx(0x7E0000)
    a.and_i(0x000F)
    a.sta_l(D_F)

    # 君主 ID = $7E1DCC + 5f
    a.lda_l(D_F); a.op(0x0A, 0x0A); a.op(0x18); a.adc_l(D_F)
    a.op(0xAA)
    a.lda_lx(0x7E1DCC)
    a.and_i(0x00FF)

    # 22 * 君主ID 写进 D_L22（不做除法）
    a.sta_l(D_T0)
    a.op(0x0A); a.sta_l(D_L22)
    a.op(0x0A, 0x0A)
    a.op(0x18); a.adc_l(D_L22)
    a.op(0x18); a.adc_l(D_T0)
    a.op(0x0A); a.sta_l(D_L22)

    a.op(0x98)                          # TYA
    a.cmp_l(D_L22)
    a.br(0xD0, 'done', 'BNE done (不是君主)')

    # 非玩家势力
    a.lda_l(0x7E0448); a.and_i(0x00FF); a.cmp_l(D_F)
    a.br(0xF0, 'done', 'BEQ done (我方势力)')

    # 数同势力在世人数：bit7=1 且 bit6=0（$C0=战死、$40=撤退 均排除）
    a.lda_i(0); a.sta_l(D_CNT)
    a.ldx_i(0)
    a.label('cnt')
    a.cpx_i(225 * 22)
    a.br(0xB0, 'cnt_done', 'BCS cnt_done')
    a.lda_lx(0x7E0800)
    a.and_i(0x00C0)
    a.cmp_i(0x0080)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (非在世)')
    a.lda_lx(0x7E0800)
    a.and_i(0x000F)
    a.cmp_l(D_F)
    a.br(0xD0, 'cnt_next', 'BNE cnt_next (异势力)')
    a.lda_l(D_CNT); a.op(0x1A); a.sta_l(D_CNT)
    a.label('cnt_next')
    a.op(0x8A)                          # TXA
    a.op(0x18, 0x69, 0x16, 0x00)        # +22
    a.op(0xAA)
    a.br(0x80, 'cnt', 'BRA cnt')
    a.label('cnt_done')
    a.lda_l(D_CNT)
    a.cmp_i(1)
    a.br(0xD0, 'done', 'BNE done (人数!=1)')

    # 命中：忠诚 = 99（保留人德高字节）
    a.op(0x98); a.op(0x18, 0x69, 0x08, 0x08); a.op(0xAA)
    a.lda_lx(0x7E0000)
    a.and_i(0xFF00)
    a.ora_i(0x0063)
    a.sta_lx(0x7E0000)

    a.label('done')
    a.op(0xFA, 0x7A, 0x28)              # PLX; PLY; PLP
    a.emit('LDA $0808,Y; AND #$00FF', 0xB9, 0x08, 0x08, 0x29, 0xFF, 0x00)
    a.jml(0x00, ret_cpu, 'JML $00:%04X (续跑)' % ret_cpu)
    a.resolve()
    return bytes(a.b), a.lst, a.lab


def hook_jml(shim_addr):
    """JML $18:Cxxx 是 4 字节（5C lo hi bank），+ 2 个 NOP = 原 6 字节"""
    return bytes([0x5C, shim_addr & 0xFF, shim_addr >> 8, SHIM_BANK, 0xEA, 0xEA])


def shim_file(shim_addr):
    """bank $18 的 CPU 地址 → 文件偏移（LoROM：file = bank*0x8000 + addr - 0x8000）"""
    return 0x18 * 0x8000 + shim_addr - 0x8000


def ips_record(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def main():
    for j in JOBS:
        tag = j['tag']
        rom = bytearray(open(os.path.join(BASE, j['base']), 'rb').read())

        print('\n===== %s  基线 %s =====' % (tag, j['base']))

        # ---- v9.3 降服骰钩 ----
        duel, lst, _ = build_duel_shim(j['duel_slo'], j['duel_shi'], j['duel_ret'])
        old = bytes(rom[j['duel_hook']:j['duel_hook'] + 7])
        assert old == j['duel_old'], '%s 降服骰钩点 %06X 期望 %s 实际 %s' % (
            tag, j['duel_hook'], j['duel_old'].hex(' '), old.hex(' '))
        rom[j['duel_hook']:j['duel_hook'] + 7] = hook_jml(0xC400) + b'\xEA'
        print('  降服骰钩 %06X  %s -> %s' % (
            j['duel_hook'], old.hex(' '), bytes(rom[j['duel_hook']:j['duel_hook'] + 7]).hex(' ')))
        assert all(x == 0xFF for x in rom[SHIM_FILE:SHIM_FILE + len(duel)]), '降服骰插桩区不是空白'
        rom[SHIM_FILE:SHIM_FILE + len(duel)] = duel
        print('  降服骰插桩 %d 字节 @ $18:C400' % len(duel))

        # ---- v9.4 显示钩 ----
        for file_off, shim_addr, ret_cpu in j['disp']:
            disp, dlst, _ = build_disp_shim(shim_addr, ret_cpu)
            old = bytes(rom[file_off:file_off + 6])
            assert old == HOOK_OLD, '%s 显示钩点 %06X 期望 %s 实际 %s' % (
                tag, file_off, HOOK_OLD.hex(' '), old.hex(' '))
            rom[file_off:file_off + 6] = hook_jml(shim_addr)
            sf = shim_file(shim_addr)
            assert all(x == 0xFF for x in rom[sf:sf + len(disp)]), \
                '%s 显示插桩区 %06X 不是空白' % (tag, sf)
            rom[sf:sf + len(disp)] = disp
            print('  显示钩 %06X  %s -> %s  插桩 %d B @ $18:%04X (文件 %06X)' % (
                file_off, old.hex(' '),
                bytes(rom[file_off:file_off + 6]).hex(' '), len(disp), shim_addr, sf))

        # ---- checksum ----
        rom[0x7FDC:0x7FE0] = b'\x00\x00\x00\x00'
        s = (sum(rom) + 0x1FE) & 0xFFFF
        c = s ^ 0xFFFF
        rom[0x7FDC] = s & 0xFF
        rom[0x7FDD] = s >> 8
        rom[0x7FDE] = c & 0xFF
        rom[0x7FDF] = c >> 8

        dst = os.path.join(BASE, j['out'])
        open(dst, 'wb').write(rom)
        d = open(dst, 'rb').read()
        orig = open(os.path.join(BASE, j['orig']), 'rb').read()
        segs, i = [], 0
        while i < len(d):
            if orig[i] != d[i]:
                k = i
                while k < len(d) and orig[k] != d[k]:
                    k += 1
                segs.append((i, k)); i = k
            else:
                i += 1
        print('  checksum 0x%04X  与原版差 %d 段 / %d 字节' % (
            s, len(segs), sum(k - i for i, k in segs)))
        print('  ROM MD5 %s' % hashlib.md5(d).hexdigest())
        ips = bytearray(b'PATCH')
        for i, k in segs:
            ips += ips_record(i, d[i:k])
        ips += b'EOF'
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ips_path = os.path.join(repo_root, 'patches', 'balance', j['ips'])
        open(ips_path, 'wb').write(ips)
        print('  IPS %s  %d 字节  MD5 %s' % (
            ips_path, len(ips), hashlib.md5(bytes(ips)).hexdigest()))


if __name__ == '__main__':
    main()
