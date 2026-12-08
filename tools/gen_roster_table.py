# -*- coding: utf-8 -*-
"""
从 docs/04-roster.md（初值）+ tools/balance.py（各版本改值/成长倍率）
生成「按本项目数值填写」的名册表：data/roster-189-<版本>.csv / data/roster-219-<版本>.csv

用法:
    python gen_roster_table.py                                        # 默认 v5，生成并自检
    python gen_roster_table.py --variant v4                           # 复现 v4 的表
    python gen_roster_table.py --sfc ../Sangokushi1_Balance_v5.sfc    # 再用成品 ROM 校验初值

做了什么:
  1. 读 04-roster.md 的 225 条初值（体力/攻击/兵法/政治/统率/经验/机动）
  2. 按姓名锁定 CSV 每一行的武将；同名多条（伊籍）用「初值+成长」算出的三项取最接近者
  3. 用该版本的初值 + 成长倍率重算：出场等级数值、十级数值、每级增量
  4. 输出按武将 ID 升序（首列 ID），与 ROM 属性表 $21800+ID*14 对齐；无 ID 行排末尾
  5. 自检：原始表的 攻击/政治/兵法 与公式的偏差逐行统计并打印（189 表应全为 0）
"""
import argparse, csv, io, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from balance import CFG, F, BASE, STRIDE                 # noqa: E402

NAME = {v: k for k, v in F.items()}
LV10 = 10


def load_roster_md():
    """docs/04-roster.md -> {id: dict(姓名,体力,攻击,兵法,政治,统率,经验,机动)}"""
    txt = open(os.path.join(ROOT, 'docs', '04-roster.md'), encoding='utf-8').read()
    rows = {}
    pat = re.compile(r'^\|\s*(\d+)\s*\|\s*([^|]*?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|'
                     r'\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*$', re.M)
    for m in pat.finditer(txt):
        rows[int(m.group(1))] = dict(
            姓名=m.group(2), 体力=int(m.group(3)), 攻击=int(m.group(4)), 兵法=int(m.group(5)),
            政治=int(m.group(6)), 统率=int(m.group(7)), 经验=int(m.group(8)), 机动=int(m.group(9)))
    if len(rows) != 225:
        raise SystemExit('04-roster.md 解析到 %d 条，应为 225 条' % len(rows))
    return rows


def kv(exp, level):
    """成长常数 k = 等级 − ⌊(初始经验+100)÷100⌋；未到起涨等级按 0（原版不涨）"""
    return max(0, level - (exp + 100) // 100)


GROW = {}          # 运行时按 --variant 填充：{(ID, 字段): (倍率, 加数)}
EDITS_SEL = []     # 运行时按 --variant 填充：当前版本的改表清单


def inc(init, i, f):
    """每级增量 = ⌊初值÷20⌋ × 倍率 + 加数"""
    q = init // 20
    if (i, f) in GROW:
        m, a = GROW[(i, f)]
        return q * m + a
    return q


def val_at(init, i, f, exp, level):
    return init + inc(init, i, f) * kv(exp, level)


def pick_id(row, table, by):
    """按姓名取候选，同名多条时用三项数值最近者；返回 (id, [偏差])"""
    cand = by.get(row['名字'], [])
    if not cand:
        return None, []
    lv = int(row['初始LV'])
    a, p, t = int(row['攻击']), int(row['政治']), int(row['兵法'])
    best = None
    for i in cand:
        r = table[i]
        d = (a - val_at(r['攻击'], i, 1, r['经验'], lv),
             p - val_at(r['政治'], i, 3, r['经验'], lv),
             t - val_at(r['兵法'], i, 2, r['经验'], lv))
        s = sum(abs(x) for x in d)
        if best is None or s < best[1]:
            best = (i, s, d)
    return best[0], list(best[2])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sfc', help='成品 ROM，用于校验属性表初值')
    ap.add_argument('--variant', default='v7.2', choices=sorted(CFG))
    a = ap.parse_args()

    global GROW, EDITS_SEL
    EDITS_SEL, growth, _, _ = CFG[a.variant]
    GROW = {(i, f): (m, x) for i, f, m, x in growth}
    tag_v = a.variant

    table = load_roster_md()
    by = {}
    for i, r in table.items():
        if r['姓名'] != '—':
            by.setdefault(r['姓名'], []).append(i)

    # 该版本的初值
    v4 = {i: dict(r) for i, r in table.items()}
    for i, f, o, n in EDITS_SEL:
        if v4[i][NAME[f]] != o:
            raise SystemExit('ID%d %s 期望初值 %d，04-roster.md 记的是 %d'
                             % (i, NAME[f], o, v4[i][NAME[f]]))
        v4[i][NAME[f]] = n

    if a.sfc:
        d = open(a.sfc, 'rb').read()
        bad = 0
        for i in range(225):
            for f in (0, 1, 2, 3, 8, 13):
                got = d[BASE + STRIDE * i + f]
                if got != v4[i][NAME[f]]:
                    print('  ! ID%d %s ROM=%d 表=%d' % (i, NAME[f], got, v4[i][NAME[f]]))
                    bad += 1
        print('属性表与成品 ROM 比对：%d 项不一致' % bad)
        if bad:
            raise SystemExit('初值与成品 ROM 不符，停止生成')

    def note(i):
        chg = []
        for e in EDITS_SEL:
            if e[0] == i:
                chg.append('%s %d→%d' % (NAME[e[1]], e[2], e[3]))
        for (gi, gf), (m, add) in GROW.items():
            if gi == i:
                chg.append('%s成长 ×%d%s' % (NAME[gf], m, '+%d' % add if add else ''))
        return '；'.join(chg) if chg else '—'

    OUT = ['ID', '名字', '初始LV', '体力', '统率', '机动', '攻击', '政治', '兵法', '仁德',
           '出场城市', '出场年份', '出场要求', '十级攻击', '十级政治', '十级兵法',
           '攻击增长', '政治增长', '兵法增长', '评价', '本项目调整']

    for tag in ('189', '219'):
        src = os.path.join(ROOT, 'data', 'roster-%s.csv' % tag)
        dst = os.path.join(ROOT, 'data', 'roster-%s-%s.csv' % (tag, tag_v))
        rows = list(csv.DictReader(io.open(src, encoding='utf-8-sig', newline='')))
        out, fixed, blanks, unmatched = [], 0, 0, []
        dev = {}           # 姓名 -> 偏差三元组
        for row in rows:
            if not row['初始LV'] or not row['攻击']:
                blanks += 1
                o = {k: row[k] for k in row}
                o.update(ID='', 体力='', 统率='', 本项目调整='')
                out.append(o)
                continue
            i, d = pick_id(row, table, by)
            if i is None:
                unmatched.append(row['名字'])
                o = {k: row[k] for k in row}
                o.update(ID='', 体力='', 统率='', 本项目调整='')
                out.append(o)
                continue
            if any(d):
                dev[row['名字']] = d
            lv = int(row['初始LV'])
            r = v4[i]
            o = {k: row[k] for k in row}
            o.update({
                'ID': i,
                '体力': r['体力'], '统率': r['统率'], '机动': r['机动'],
                '攻击': val_at(r['攻击'], i, 1, r['经验'], lv),
                '政治': val_at(r['政治'], i, 3, r['经验'], lv),
                '兵法': val_at(r['兵法'], i, 2, r['经验'], lv),
                '十级攻击': val_at(r['攻击'], i, 1, r['经验'], LV10),
                '十级政治': val_at(r['政治'], i, 3, r['经验'], LV10),
                '十级兵法': val_at(r['兵法'], i, 2, r['经验'], LV10),
                '攻击增长': inc(r['攻击'], i, 1),
                '政治增长': inc(r['政治'], i, 3),
                '兵法增长': inc(r['兵法'], i, 2),
                '本项目调整': note(i),
            })
            o = {k: str(v) for k, v in o.items()}
            # v7.2：太史慈在野条目 +0 由 3（势力专属）改为 1（任意势力随机发现）
            if tag_v == 'v7.2' and row['名字'] == '太史慈':
                o['出场要求'] = '任意势力（50% 随机）'
                o['本项目调整'] = (o['本项目调整'] + '；太史慈在野状态 3→1（任意势力可发现）'
                                   if o['本项目调整'] != '—' else '太史慈在野状态 3→1（任意势力可发现）')
            if note(i) != '—':
                fixed += 1
            out.append(o)

        # 行序改为武将 ID 升序（与属性表 0x21800+ID*14、运行时 $7E0800+ID*22 对齐）；
        # 无 ID 的空值/未匹配行排到末尾，保持原表相对顺序。
        out.sort(key=lambda r: (r.get('ID') == '', int(r['ID']) if r.get('ID') else 0))

        with io.open(dst, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=OUT + [k for k in out[0] if k not in OUT])
            w.writeheader()
            w.writerows(out)

        print('%s：%d 行（空值 %d，未匹配 %s），%s 改值 %d 行；'
              '原始表数值与公式的偏差行 %d'
              % (os.path.basename(dst), len(rows), blanks, unmatched or '无', tag_v, fixed, len(dev)))
        if dev:
            big = {k: v for k, v in dev.items() if max(abs(x) for x in v) > 1}
            print('    偏差 ±1 的行 %d；偏差 >1 的行 %d %s'
                  % (len(dev) - len(big), len(big), '、'.join(list(big)[:8])))

    print('完成。')


if __name__ == '__main__':
    main()
