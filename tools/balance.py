# -*- coding: utf-8 -*-
"""
数值平衡补丁（v3 / v4）—— 可复现生成脚本

用法:
    python balance.py --rom "Yokoyama Mitsuteru Sangokushi (Japan) (Rev 1).sfc" --out jp_balance_v4
    python balance.py --rom "横山光辉三国志 (繁) (v1.2)(混沌星辰)(8Mb).sfc" --out cht_balance_v4
    python balance.py --rom "..." --out jp_balance_v3 --variant v3      # 历史版本，含吕蒙政治成长

v3 与 v4 的唯一差别：v4 取消了吕蒙（ID 221）的政治成长倍率，其余完全相同。
自动识别日文版/繁中版（靠 0xC976 处的除法 JSL 目标区分），重算 SNES 校验和，输出 .sfc 与 .ips。
"""
import argparse, struct, os

BASE, STRIDE, N = 0x21800, 14, 225
NOILL     = [(0x0C09BF, 0x80), (0x0C09C8, 0x80)]
PATCH_POS = 0x00C976
SHIM_OFF  = 0x0C3316
SHIM_SEG  = 0x18
SHIM_ADDR = 0x8000 + (SHIM_OFF - (SHIM_SEG << 15))        # $B316
TBL_ADDR  = SHIM_ADDR + 0x8A                             # $B3A0（留 0x8A 给代码）
TBL_OFF   = SHIM_OFF + 0x8A

VARIANTS = {'22fcd801': 0x01D8FC, '22f7d801': 0x01D8F7}   # 日文 / 繁中

F = {'体力':0,'攻击':1,'兵法':2,'政治':3,'忠诚':4,'人德':5,'统率':8,'士气':11,'武器':12,'机动':13}

# (ID, 字段, 旧值, 新值)
EDITS = []
def E(i, f, o, n): EDITS.append((i, F[f], o, n))
for i in (145,159,53,69,49): E(i,'机动',5,6)
for i in (214,132,32):      E(i,'机动',6,7)
E(87 ,'体力',89 ,108); E(87 ,'攻击',90 ,118)
E(192,'体力',101,110); E(192,'攻击',90 ,116)
E(144,'体力',81 ,105); E(144,'攻击',84 ,119)
E(57 ,'体力',87 ,107); E(57 ,'攻击',99 ,117)
E(3  ,'体力',97 ,109); E(3  ,'攻击',104,116)
E(208,'体力',94 ,104)
E(28 ,'体力',98 ,106)
E(75 ,'体力',98 ,108)
E(84 ,'体力',96 ,106)
E(213,'体力',84 ,102); E(213,'攻击',88 ,112); E(213,'兵法',72 ,85)
E(213,'统率',55 ,60);  E(213,'机动',5  ,6)
for _i in (211, 29):
    pass
E(211,'体力',90 ,95);  E(211,'兵法',71 ,76);  E(211,'政治',82 ,87)
E(29 ,'体力',79 ,84);  E(29 ,'兵法',95 ,100); E(29 ,'政治',71 ,76)
E(216,'体力',97 ,99);  E(216,'攻击',108,125); E(216,'兵法',77 ,92)
E(216,'政治',65 ,77);  E(216,'统率',55 ,75);  E(216,'机动',5  ,6)

# 成长条目 (ID, 字段偏移, 倍率, 加数)
# 字段偏移：1=攻击  2=兵法  3=政治   （与 $01:C957 的 Y 传参一致）
_GROWTH_COMMON = [(221,1,3,0),   # 呂蒙 攻击 x3
                  (221,2,4,1),   # 呂蒙 兵法 x4+1
                  (117,1,2,0),(117,2,2,0),   # 曹真 攻击/兵法 x2
                  (112,1,2,0),(112,2,2,0),   # 曹休 攻击/兵法 x2
                  (208,1,2,0),   # 李典 攻击 x2
                  (28 ,1,2,0),   # 樂進 攻击 x2
                  (75 ,1,2,0),   # 兀突骨 攻击 x2
                  (84 ,1,2,0)]   # 沙摩柯 攻击 x2

# v3：吕蒙政治也 x3（历史版本，已被 v4 取代）。条目顺序保持与已发布 v3 一致。
GROWTH_V3 = [(221,1,3,0),(221,2,4,1),(221,3,3,0),
             (117,1,2,0),(117,2,2,0),
             (112,1,2,0),(112,2,2,0),
             (208,1,2,0),(28,1,2,0),(75,1,2,0),(84,1,2,0)]
# v4：取消吕蒙政治成长，其余与 v3 相同
GROWTH_V4 = list(_GROWTH_COMMON)

GROWTH_BY_VARIANT = {'v3': GROWTH_V3, 'v4': GROWTH_V4}
GROWTH = GROWTH_V4          # 默认（v4）

def jsl(a):
    return bytes([0x22, a & 0xFF, (a>>8)&0xFF, (a>>16)&0xFF])

def build_shim(div, tbl_len):
    c = bytearray()
    def at(): return len(c)
    c += jsl(div)
    c += bytes([0x85,0x5E])                      # STA $5E     保存商
    c += bytes([0xA2,0x00,0x00])                 # LDX #$0000
    p_loop = at()
    c += bytes([0xE0, tbl_len & 0xFF, tbl_len>>8])
    b_plain = at(); c += bytes([0xF0,0x00])
    c += bytes([0xA5,0x75])                      # LDA $75     ID
    c += bytes([0xDF, TBL_ADDR&0xFF, TBL_ADDR>>8, SHIM_SEG])
    b_n1 = at(); c += bytes([0xD0,0x00])
    c += bytes([0x98])                           # TYA         字段号（Y 被除法例程保留）
    c += bytes([0xDF, (TBL_ADDR+2)&0xFF, (TBL_ADDR+2)>>8, SHIM_SEG])
    b_n2 = at(); c += bytes([0xD0,0x00])
    c += bytes([0xE2,0x20])                      # SEP #$20
    c += bytes([0xBF, (TBL_ADDR+4)&0xFF, (TBL_ADDR+4)>>8, SHIM_SEG])
    c += bytes([0x85,0x62, 0x64,0x63])           # 倍率 -> $62
    c += bytes([0xBF, (TBL_ADDR+5)&0xFF, (TBL_ADDR+5)>>8, SHIM_SEG])
    c += bytes([0x85,0x64, 0x64,0x65])           # 加数 -> $64
    c += bytes([0xC2,0x20])                      # REP #$20
    c += bytes([0xA5,0x62, 0xC9,0x04,0x00])
    b_m4 = at(); c += bytes([0xF0,0x00])
    c += bytes([0xC9,0x03,0x00])
    b_m3 = at(); c += bytes([0xF0,0x00])
    c += bytes([0xA5,0x5E, 0x0A])
    b_a1 = at(); c += bytes([0x80,0x00])
    c += bytes([0xA5,0x5E, 0x0A, 0x18, 0x65,0x5E])
    b_a2 = at(); c += bytes([0x80,0x00])
    c += bytes([0xA5,0x5E, 0x0A, 0x0A])
    p_add = at()
    c += bytes([0x18, 0x65,0x64, 0x6B])
    p_plain = at()
    c += bytes([0xA5,0x5E, 0x6B])
    p_next = at()
    c += bytes([0xE8]*6)
    b_loop = at(); c += bytes([0x80,0x00])
    for pos, tgt in ((b_plain,p_plain),(b_n1,p_next),(b_n2,p_next),
                     (b_m4,p_add-4+0),(b_m3,p_add-10+2),(b_a1,p_add),(b_a2,p_add),(b_loop,p_loop)):
        pass
    # 精确落点（见 README 中的分支偏移核对）
    def fx(pos, tgt): c[pos+1] = (tgt-(pos+2)) & 0xFF
    fx(b_plain, p_plain); fx(b_n1, p_next); fx(b_n2, p_next)
    fx(b_m4, 74); fx(b_m3, 66); fx(b_a1, p_add); fx(b_a2, p_add); fx(b_loop, p_loop)
    return bytes(c)

def build_table(growth):
    return b''.join(struct.pack('<HHBB', v,f,m,a) for v,f,m,a in growth)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--variant', default='v4', choices=sorted(GROWTH_BY_VARIANT),
                    help='v4=取消吕蒙政治成长（默认）  v3=吕蒙政治也 x3（历史版本）')
    ap.add_argument('--no-noillness', action='store_true')
    a = ap.parse_args()
    growth = GROWTH_BY_VARIANT[a.variant]

    src = open(a.rom,'rb').read()
    d = bytearray(src)
    if bytes(d[PATCH_POS:PATCH_POS+4]).hex() not in VARIANTS:
        raise SystemExit('未知版本：0xC976 = %s（支持 %s）' %
                         (bytes(d[PATCH_POS:PATCH_POS+4]).hex(), list(VARIANTS)))
    div = VARIANTS[bytes(d[PATCH_POS:PATCH_POS+4]).hex()]

    if not a.no_noillness:
        for off,val in NOILL:
            if d[off] != 0xB0: raise SystemExit('0x%06X 不是 BCS(0xB0)' % off)
            d[off] = val

    for i,f,o,n in EDITS:
        p = BASE + STRIDE*i + f
        if d[p] != o: raise SystemExit('ID%d 偏移%d 期望 %d 实际 %d' % (i,f,o,d[p]))
        d[p] = n

    if any(x != 0xFF for x in d[SHIM_OFF:SHIM_OFF+512]):
        raise SystemExit('空白区 0x%06X 已被占用' % SHIM_OFF)
    tbl = build_table(growth)
    shim = build_shim(div, len(tbl))
    if len(shim) > 0x8A: raise SystemExit('shim %d 字节，超出 0x8A 预留' % len(shim))
    d[SHIM_OFF:SHIM_OFF+len(shim)] = shim
    d[TBL_OFF:TBL_OFF+len(tbl)] = tbl
    d[PATCH_POS:PATCH_POS+4] = bytes([0x22, SHIM_ADDR&0xFF, SHIM_ADDR>>8, SHIM_SEG])

    d[0x7FDC:0x7FE0] = b'\x00'*4
    s = (sum(d)+0x1FE) & 0xFFFF
    d[0x7FDC:0x7FE0] = struct.pack('<HH', s^0xFFFF, s)
    d = bytes(d)

    open(a.out+'.sfc','wb').write(d)
    recs=[]; i=0; M=min(len(src),len(d))
    while i<M:
        if src[i]!=d[i]:
            j=i
            while j<M and src[j]!=d[j]: j+=1
            recs.append((i,d[i:j])); i=j
        else: i+=1
    ips=bytearray(b'PATCH')
    for off,data in recs: ips += struct.pack('>I',off)[1:]+struct.pack('>H',len(data))+data
    ips += b'EOF'
    open(a.out+'.ips','wb').write(bytes(ips))

    print('版本: %s (除法 %s)  变体 %s' % ('日文' if div==0x01D8FC else '繁中', hex(div), a.variant))
    print('改表 %d 项，成长条目 %d 条，shim %d 字节，校验和 0x%04X' % (len(EDITS), len(growth), len(shim), s))
    print('差异 %d 字节  ->  %s.sfc / %s.ips' % (sum(len(x[1]) for x in recs), a.out, a.out))

if __name__ == '__main__':
    main()
