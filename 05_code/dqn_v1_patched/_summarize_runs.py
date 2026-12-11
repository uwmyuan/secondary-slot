# -*- coding: utf-8 -*-
"""汇总多次运行的关键指标：C21/C23/C24违反、未分配、公式不通过、初始箱位与dat不符"""
import re
import sys
from data_parser import DataParser

dat_file = 'example_bigger2.dat'
args = sys.argv[1:]
if args and args[0].endswith('.dat'):
    dat_file = args[0]
    args = args[1:]
dp = DataParser(dat_file)
sets, params, scalars = dp.parse()
dat_init = {}
for mtype in ('M1', 'M2'):
    for k, v in params['initial_storage'][mtype].items():
        yard, i, j, kk = v
        # 统一坐标：铁路 i+4
        ui = i + 4 if yard == 'R' else i
        dat_init[(mtype, k)] = (ui, j, kk)

for run_dir in args:
    path = f'results/{run_dir}/dqn_result.txt'
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    # 公式不通过数
    m = re.search(r'公式核验统计: 总项 (\d+), 通过 (\d+), 不通过 (\d+)', text)
    formula_fail = int(m.group(3)) if m else -1

    # 堆叠违反(C24-27)
    m = re.search(r'堆叠违反数量\(约束24-27\): (\d+)', text)
    stacking = int(m.group(1)) if m else -1

    # 时空冲突（箱位状态 C21-23）
    pos_state = 0 if '约束(21-27)满足' in text else text.count('同时占用')

    # 未分配
    m = re.search(r'有 (\d+) 个集装箱未分配任何箱位', text)
    if m:
        unassigned = int(m.group(1))
    else:
        unassigned = 0 if '不存在未分配任何箱位的待分配集装箱' in text else -1

    # 初始箱位与dat比对（从报告解析M型初始位）
    mismatch = 0
    mismatch_detail = []
    pat = re.compile(r'已堆存(进口|出口)集装箱(\d+)：初始箱位 (港口|铁路)堆场\((\d+),(\d+),(\d+)\)')
    for mm in pat.finditer(text):
        grp, oid, yard_cn, i, j, k = mm.groups()
        mtype = 'M1' if grp == '进口' else 'M2'
        ui = int(i) + 4 if yard_cn == '铁路' else int(i)
        actual = (ui, int(j), int(k))
        expect = dat_init.get((mtype, int(oid)))
        if expect and actual != expect:
            mismatch += 1
            mismatch_detail.append(f'{mtype}[{oid}]: 报告{actual} vs dat{expect}')

    # 总距离
    m = re.search(r'总运输距离: ([\d.]+)', text)
    dist = m.group(1) if m else '?'

    # 箱数统计（验证全集可见）
    cnt = {}
    for mm in re.finditer(r'\(类型 (\w+)\): (\d+) 个', text):
        cnt[mm.group(1)] = int(mm.group(2))

    # 不通过明细
    fails = [ln.strip() for ln in text.splitlines() if '不通过' in ln and '期望' in ln]

    print(f'--- {run_dir} ---')
    print(f'  D={dist} | 公式不通过={formula_fail} | 堆叠C24-27={stacking} | 时空冲突C21-23={pos_state} | 未分配={unassigned} | 初始箱位不符={mismatch}')
    print(f'  箱数: {cnt}')
    for d in mismatch_detail:
        print(f'    [不符] {d}')
    for fl in set(fails):
        print(f'    [公式] {fl}')
