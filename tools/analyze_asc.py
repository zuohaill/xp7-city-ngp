#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""小鹏P7 E2平板ASC报文解析器
用法: python analyze_asc.py 文件名.asc
输出: 每个CAN ID的周期/字节规律/校验规律/时间抽样
"""
import re
import sys
from collections import defaultdict, Counter

def load(path):
    pat = re.compile(r'^\s*(\d+\.\d+)\s+(\d+)\s+([0-9A-Fa-f]+)\s+(RX|TX)\s+d\s+(\d+)\s+(.*)$')
    byid = defaultdict(list)
    for l in open(path, encoding='utf-8', errors='replace'):
        m = pat.match(l)
        if m:
            t = float(m.group(1))
            cid = m.group(3).upper()
            data = [int(x, 16) for x in m.group(6).split()]
            byid[cid].append((t, data))
    return byid

def report(byid):
    total = sum(len(v) for v in byid.values())
    dur = max(max(t for t, _ in v) for v in byid.values())
    print('总条数 %d, 时长 %.1fs, 共 %d 个ID' % (total, dur, len(byid)))
    for cid, msgs in sorted(byid.items()):
        period = (msgs[-1][0] - msgs[0][0]) / max(1, len(msgs) - 1)
        print('\n===== ID %s  %d条  周期%.0fms =====' % (cid, len(msgs), period * 1000))
        n = max(len(d) for _, d in msgs)
        for i in range(n):
            vals = [d[i] for _, d in msgs if len(d) > i]
            uniq = sorted(set(vals))
            if len(uniq) == 1:
                print('  字节%d: 恒定 0x%02X' % (i, vals[0]))
            else:
                # 检查是否 0-F / 10-F 循环计数器
                cyc = all(((vals[j+1] - vals[j]) % 256) in (1, -15, 16, -1)
                          for j in range(min(len(vals)-1, 500)))
                if cyc:
                    print('  字节%d: 滚动计数器 %d~%d' % (i, min(vals), max(vals)))
                else:
                    print('  字节%d: 变化 %d~%d (%d种值)' % (i, min(vals), max(vals), len(uniq)))
        # 校验规律: byte6+byte7 是否恒定 mod 256
        ks = set((d[-2] + d[-1]) % 256 for _, d in msgs if len(d) >= 8)
        if len(ks) == 1:
            print('  [校验规律] 字节6+字节7 = 0x%02X (mod 256) 全部成立' % ks.pop())
        # 每10秒抽样
        for target in range(0, int(dur), 10):
            best = min(msgs, key=lambda x: abs(x[0] - target))
            print('   t=%5.1fs  %s' % (best[0], ' '.join('%02X' % b for b in best[1])))

if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else 'xiaopeng-p7-20261021163741.asc'
    report(load(path))
