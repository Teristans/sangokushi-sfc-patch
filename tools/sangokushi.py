# -*- coding: utf-8 -*-
"""
横山光辉三国志 (SFC) — 补丁工具共用库

所有偏移均为「文件偏移」。LoROM，bank N 的文件偏移 = N * 0x8000。
"""

# ---------------------------------------------------------------- 数据表
TABLE_BASE = 0x21800      # 武将初始属性表起点
REC_STRIDE = 14           # 每条记录字节数
REC_COUNT  = 225          # 武将总数
FIELD_NAMES = ['体力', '攻击', '兵法', '政治', '忠诚', '人德',
               '经验', '统率', '兵力', '士气', '武器', '机动']

# ---------------------------------------------------------------- 运行时结构
# $7E:0800 起，每人 22 字节（含等级等动态字段）
RAM_BASE = 0x0800
RAM_STRIDE = 22

# ---------------------------------------------------------------- 代码位置
NO_ILLNESS_POS = [0x0C09BF, 0x0C09C8]   # BCS -> BRA
NO_ILLNESS_FROM, NO_ILLNESS_TO = 0xB0, 0x80

GROWTH_HOOK_POS = 0x00C976              # 单项成长子程序里的除法 JSL
SHIM_OFF   = 0x0C3316                   # 空白区（两版均为全 0xFF）
SHIM_ADDR  = 0xB316                     # 对应 CPU 地址 $18:B316
SHIM_SEG   = 0x18

# 数学例程地址，两版相差 5 字节（汉化组把例程整体前移）
DIV_ROUTINE = {'jp': 0x01D8FC, 'cht': 0x01D8F7}
MUL_ROUTINE = {'jp': 0x01D8CF, 'cht': 0x01D8CA}

# 无病死补丁在 0xC976 处的原始字节，用来确认 ROM 版本
DIV_HOOK_BYTES = {'jp': bytes.fromhex('22fcd801'), 'cht': bytes.fromhex('22f7d801')}


def parse_record(rom, idx):
    """解析第 idx 条武将记录，返回 dict。"""
    o = TABLE_BASE + REC_STRIDE * idx
    b = rom[o:o + REC_STRIDE]
    return {
        'id': idx,
        '体力': b[0], '攻击': b[1], '兵法': b[2], '政治': b[3],
        '忠诚': b[4], '人德': b[5],
        '经验': b[6] | (b[7] << 8),
        '统率': b[8],
        '兵力': b[9] | (b[10] << 8),
        '士气': b[11], '武器': b[12], '机动': b[13],
    }


def iter_records(rom):
    for i in range(REC_COUNT):
        yield parse_record(rom, i)


# ---------------------------------------------------------------- 校验和
def fix_checksum(data):
    """就地重算 LoROM 校验和（0x7FDC 补码 / 0x7FDE 原值）。"""
    import struct
    d = bytearray(data)
    d[0x7FDC:0x7FE0] = b'\x00' * 4
    s = (sum(d) + 0x1FE) & 0xFFFF
    d[0x7FDC:0x7FE0] = struct.pack('<HH', s ^ 0xFFFF, s)
    return bytes(d), s


def checksum_state(rom):
    """返回 (是否一致, 记录的原值)。"""
    import struct
    d = bytearray(rom)
    d[0x7FDC:0x7FE0] = b'\x00' * 4
    s = (sum(d) + 0x1FE) & 0xFFFF
    ok = struct.unpack('<HH', rom[0x7FDC:0x7FE0]) == (s ^ 0xFFFF, s)
    return ok, s


# ---------------------------------------------------------------- shim 构建
def _jsl(addr):
    return bytes([0x22, addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF])


def build_shim(div_routine, vid, mult=3):
    """
    统一倍率版本（v1）：命中指定武将就把商值乘以同一倍率。

    入口状态（在 $01:C957 内，$52/$56 已设为除法参数，Y = 字段偏移）：
        A 无关，X = 记录地址，Y = 1 攻击 / 2 兵法 / 3 政治

    出口：A = 放大后的「初值/20」商值，后续由原代码乘以 k。

    mult 建议用 3：ASL + ADC 自加，不需要额外暂存。
    """
    c = bytearray()
    c += _jsl(div_routine)            # JSL 原除法 -> A = 初值/20
    c += bytes([0x48])                # PHA          保存商
    c += bytes([0xA5, 0x75])          # LDA $75      武将编号
    c += bytes([0x29, 0xFF, 0x00])    # AND #$00FF   只取低字节
    c += bytes([0xC9, vid & 0xFF, vid >> 8])   # CMP #vid
    bne_plain = len(c)
    c += bytes([0xD0, 0x00])          # BNE .plain

    c += bytes([0x68])                # PLA
    c += bytes([0x85, 0x5C])          # STA $5C
    if mult == 2:
        c += bytes([0x0A])            # ASL A
    elif mult == 3:
        c += bytes([0x0A, 0x18, 0x65, 0x5C])   # ASL; CLC; ADC $5C
    elif mult == 4:
        c += bytes([0x0A, 0x0A])      # ASL; ASL
    else:
        raise ValueError('mult 只支持 2/3/4')
    c += bytes([0x6B])                # RTL

    p_plain = len(c)
    c += bytes([0x68])                # PLA
    c += bytes([0x6B])                # RTL

    c[bne_plain + 1] = (p_plain - (bne_plain + 2)) & 0xFF
    return bytes(c)


def _shift_count(mult):
    """把倍率拆成若干次左移；仅支持 1/2/4/8。"""
    if mult == 1: return 0
    if mult == 2: return 1
    if mult == 4: return 2
    if mult == 8: return 3
    raise ValueError('倍率只支持 1/2/4/8')


def build_shim_v2(div_routine, vid, mult_tactic=4, add_tactic=1):
    """
    已验证的 v2 编码器：兵法单独放大为 (商 × mult_tactic + add_tactic)，
    其余字段固定 ×3。mult_tactic 仅支持 2 的幂。
    """
    c = bytearray()
    c += bytes([0x98])                # TYA
    c += bytes([0x85, 0x5E])          # STA $5E
    c += _jsl(div_routine)            # JSL 除法
    c += bytes([0x48])                # PHA
    c += bytes([0xA5, 0x75])          # LDA $75
    c += bytes([0xC9, vid & 0xFF, vid >> 8])
    b1 = len(c); c += bytes([0xD0, 0x00])
    c += bytes([0xA5, 0x5E])          # LDA $5E
    c += bytes([0xC9, 0x02, 0x00])    # CMP #$0002
    b2 = len(c); c += bytes([0xD0, 0x00])
    # 兵法分支
    c += bytes([0x68])                # PLA
    for _ in range(_shift_count(mult_tactic)):
        c += bytes([0x0A])
    for _ in range(add_tactic):
        c += bytes([0x1A])
    b3 = len(c); c += bytes([0x80, 0x00])
    # 其余字段 x3
    p_triple = len(c)
    c += bytes([0x68])                # PLA
    c += bytes([0x85, 0x5C])          # STA $5C
    c += bytes([0x0A])                # ASL
    c += bytes([0x18])                # CLC
    c += bytes([0x65, 0x5C])          # ADC $5C
    b4 = len(c); c += bytes([0x80, 0x00])
    p_plain = len(c)
    c += bytes([0x68])                # PLA
    p_out = len(c)
    c += bytes([0x6B])                # RTL

    c[b1 + 1] = (p_plain - (b1 + 2)) & 0xFF
    c[b2 + 1] = (p_triple - (b2 + 2)) & 0xFF
    c[b3 + 1] = (p_out - (b3 + 2)) & 0xFF
    c[b4 + 1] = (p_out - (b4 + 2)) & 0xFF
    return bytes(c)


# ---------------------------------------------------------------- IPS
def make_ips(original, patched):
    """生成 IPS 补丁字节流。"""
    import struct
    recs = []
    i, n = 0, min(len(original), len(patched))
    while i < n:
        if original[i] != patched[i]:
            j = i
            while j < n and original[j] != patched[j]:
                j += 1
            recs.append((i, patched[i:j]))
            i = j
        else:
            i += 1
    out = bytearray(b'PATCH')
    for off, data in recs:
        out += struct.pack('>I', off)[1:] + struct.pack('>H', len(data)) + data
    out += b'EOF'
    return bytes(out)


def apply_ips(original, ips):
    """把 IPS 补丁应用到原始 ROM 字节。"""
    d = bytearray(original)
    assert ips[:5] == b'PATCH', '不是 IPS 文件'
    i = 5
    while i < len(ips):
        if ips[i:i + 3] == b'EOF':
            break
        off = (ips[i] << 16) | (ips[i + 1] << 8) | ips[i + 2]
        ln = (ips[i + 3] << 8) | ips[i + 4]
        d[off:off + ln] = ips[i + 5:i + 5 + ln]
        i += 5 + ln
    return bytes(d)
