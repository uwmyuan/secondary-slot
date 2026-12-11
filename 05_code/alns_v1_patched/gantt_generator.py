# -*- coding: utf-8 -*-
"""
ALNS集装箱调度甘特图生成器
从指定results目录的alns_result.txt中提取数据，生成甘特图

用法: python gantt_generator.py [results_dir]
"""

import re
import sys
import os
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib
matplotlib.use('Agg')

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False


def parse_result(filepath):
    """从alns_result.txt解析容器调度数据。"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    solution_data = {}
    # 正则匹配每行容器信息
    # 例: 待分配进口集装箱1：初始箱位 港口堆场(1,2,1) | 到达时刻 3 | 离开时刻 45
    pattern = re.compile(
        r'(待分配进口|待分配出口|已堆存进口|已堆存出口)集装箱(\d+)：'
        r'初始箱位\s+(港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\)\s*\|\s*'
        r'到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)'
    )

    type_map = {
        '待分配进口': 'N1', '待分配出口': 'N2',
        '已堆存进口': 'M1', '已堆存出口': 'M2'
    }
    yard_map = {'港口堆场': 'P', '铁路堆场': 'R'}

    for m in pattern.finditer(content):
        ctype_cn, oid_str, yard_cn, yi, yj, yk, arr, dep = m.groups()
        ctype = type_map[ctype_cn]
        oid = int(oid_str)
        yard_prefix = yard_map[yard_cn]
        yard_label = f'{yard_prefix}({yi},{yj},{yk})'
        name = f'{ctype}[{oid}]'
        solution_data[name] = {
            'type': ctype,
            'yard': yard_label,
            'arrival': float(arr),
            'departure': float(dep),
            'second': None
        }

    # 解析第二箱位
    # 例: 第二箱位 港口堆场(4,1,2) | 到达时刻 21.00 | 离开时刻 22.00
    second_pattern = re.compile(
        r'(待分配进口|待分配出口|已堆存进口|已堆存出口)集装箱(\d+)：.*?'
        r'第二箱位\s+(港口堆场|铁路堆场)\((\d+),(\d+),(\d+)\)\s*\|\s*'
        r'到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)',
        re.DOTALL
    )

    for m in second_pattern.finditer(content):
        ctype_cn, oid_str, yard_cn, yi, yj, yk, sarr, sdep = m.groups()
        ctype = type_map[ctype_cn]
        oid = int(oid_str)
        yard_prefix = yard_map[yard_cn]
        name = f'{ctype}[{oid}]'
        if name in solution_data:
            solution_data[name]['second'] = (
                f'{yard_prefix}({yi},{yj},{yk})',
                float(sarr), float(sdep)
            )

    return solution_data


def get_color(container_type):
    colors = {
        'N1': '#2E86AB', 'N2': '#E94F37',
        'M1': '#4CAF50', 'M2': '#FF9800',
    }
    return colors.get(container_type, '#888888')


def get_figure1(solution_data, max_time=55):
    """图1: 所有集装箱时间线甘特图"""
    fig, ax = plt.subplots(figsize=(18, 14))

    def sort_key(name):
        type_order = {'M1': 0, 'M2': 1, 'N1': 2, 'N2': 3}
        t = name.split('[')[0]
        num = int(name.split('[')[1].rstrip(']'))
        return (type_order.get(t, 4), num)

    sorted_names = sorted(solution_data.keys(), key=sort_key)

    y_pos = 0
    y_labels = []
    y_positions = []
    bar_height = 0.6

    for name in sorted_names:
        data = solution_data[name]
        color = get_color(data['type'])

        # 第一段：初始箱位停留
        ax.barh(y_pos, data['departure'] - data['arrival'],
                left=data['arrival'], height=bar_height,
                color=color, alpha=0.9, edgecolor='black', linewidth=0.5)

        # 标注箱位
        mid1 = (data['arrival'] + data['departure']) / 2
        ax.text(mid1, y_pos, data['yard'], ha='center', va='center',
                fontsize=7, color='white', fontweight='bold')

        # 第二段
        if data['second']:
            second_yard, s_arr, s_dep = data['second']
            ax.plot([data['departure'], s_arr], [y_pos, y_pos],
                    color=color, linestyle='--', linewidth=1.5, alpha=0.7)
            ax.barh(y_pos, s_dep - s_arr,
                    left=s_arr, height=bar_height,
                    color=color, alpha=0.6, edgecolor='black', linewidth=0.5,
                    hatch='///')
            mid2 = (s_arr + s_dep) / 2
            ax.text(mid2, y_pos, second_yard, ha='center', va='center',
                    fontsize=7, color='black', fontweight='bold')

        y_labels.append(name)
        y_positions.append(y_pos)
        y_pos += 1

    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels, fontsize=10)
    ax.set_ylim(-0.5, y_pos - 0.5)
    ax.set_xlim(0, max_time)
    ax.set_xlabel('Time (时刻)', fontsize=12)
    ax.set_title('ALNS集装箱调度甘特图\n所有集装箱时间线', fontsize=14, fontweight='bold')
    ax.grid(axis='x', alpha=0.3, linestyle='-')
    ax.set_axisbelow(True)

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: 待分配进口集装箱'),
        mpatches.Patch(color='#E94F37', label='N2: 待分配出口集装箱'),
        mpatches.Patch(color='#4CAF50', label='M1: 已堆存进口集装箱'),
        mpatches.Patch(color='#FF9800', label='M2: 已堆存出口集装箱'),
        mpatches.Patch(facecolor='#888888', alpha=0.6, hatch='///', label='第二箱位停留'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)

    plt.tight_layout()
    return fig


def get_figure2(solution_data, max_time=55):
    """图2: 按类型分组的甘特图"""
    fig, axes = plt.subplots(4, 1, figsize=(16, 16), sharex=True)

    type_groups = {
        'M1': ('已堆存进口集装箱 (M1)', '#4CAF50'),
        'M2': ('已堆存出口集装箱 (M2)', '#FF9800'),
        'N1': ('待分配进口集装箱 (N1)', '#2E86AB'),
        'N2': ('待分配出口集装箱 (N2)', '#E94F37'),
    }

    for ax, (ctype, (title, color)) in zip(axes, type_groups.items()):
        containers = [(k, v) for k, v in solution_data.items() if k.startswith(ctype)]
        containers.sort(key=lambda x: int(x[0].split('[')[1].rstrip(']')))

        for y_pos, (name, data) in enumerate(containers):
            ax.barh(y_pos, data['departure'] - data['arrival'],
                    left=data['arrival'], height=0.6,
                    color=color, alpha=0.9, edgecolor='black', linewidth=0.5)

            if data['second']:
                s_yard, s_arr, s_dep = data['second']
                ax.barh(y_pos, s_dep - s_arr,
                        left=s_arr, height=0.6,
                        color=color, alpha=0.6, edgecolor='black', linewidth=0.5,
                        hatch='///')

            # 标注
            mid = (data['arrival'] + data['departure']) / 2
            ax.text(mid, y_pos, data['yard'], ha='center', va='center',
                    fontsize=7, color='white', fontweight='bold')

        ax.set_yticks(range(len(containers)))
        ax.set_yticklabels([c[0] for c in containers], fontsize=9)
        ax.set_title(title, fontsize=12, fontweight='bold', loc='left')
        ax.grid(axis='x', alpha=0.3)
        ax.set_ylim(-0.5, len(containers) - 0.5)

    axes[-1].set_xlabel('Time (时刻)', fontsize=12)
    axes[-1].set_xlim(0, max_time)
    fig.suptitle('ALNS集装箱调度甘特图（按类型分组）', fontsize=14, fontweight='bold', y=1.02)

    plt.tight_layout()
    return fig


def get_figure3(solution_data, max_time=55):
    """图3: 堆场箱位占用甘特图"""
    fig, ax = plt.subplots(figsize=(20, 16))

    positions = {}
    for name, data in solution_data.items():
        key = data['yard']
        if key not in positions:
            positions[key] = []
        positions[key].append((data['arrival'], data['departure'], name, data['type']))

        if data['second']:
            key = data['second'][0]
            if key not in positions:
                positions[key] = []
            positions[key].append((data['second'][1], data['second'][2], name, data['type']))

    def yard_sort_key(yard):
        is_port = yard.startswith('P')
        nums = re.findall(r'\d+', yard)
        return (0 if is_port else 1, [int(n) for n in nums])

    sorted_yards = sorted(positions.keys(), key=yard_sort_key)
    color_map = {'N1': '#2E86AB', 'N2': '#E94F37', 'M1': '#4CAF50', 'M2': '#FF9800'}

    for y_pos, yard in enumerate(sorted_yards):
        items = positions[yard]
        for item_arr, item_dep, name, ctype in items:
            color = color_map.get(ctype, '#888888')
            ax.barh(y_pos, item_dep - item_arr,
                    left=item_arr, height=0.7,
                    color=color, alpha=0.85, edgecolor='black', linewidth=0.5)
            mid = (item_arr + item_dep) / 2
            ax.text(mid, y_pos, name, ha='center', va='center',
                    fontsize=7, color='white', fontweight='bold')

        ax.text(-0.5, y_pos, yard, ha='right', va='center', fontsize=9)

    ax.set_yticks(range(len(sorted_yards)))
    ax.set_yticklabels(['' for _ in sorted_yards])
    ax.set_xlim(0, max_time)
    ax.set_xlabel('Time (时刻)', fontsize=12)
    ax.set_title('ALNS集装箱调度甘特图\n堆场箱位占用时间线', fontsize=14, fontweight='bold')

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: 待分配进口'),
        mpatches.Patch(color='#E94F37', label='N2: 待分配出口'),
        mpatches.Patch(color='#4CAF50', label='M1: 已堆存进口'),
        mpatches.Patch(color='#FF9800', label='M2: 已堆存出口'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)
    ax.grid(axis='x', alpha=0.3)
    plt.tight_layout()
    return fig


def generate_gantt(results_dir):
    """从results目录生成甘特图。"""
    result_file = os.path.join(results_dir, 'alns_result.txt')
    if not os.path.exists(result_file):
        print(f"错误: 找不到 {result_file}")
        return

    solution_data = parse_result(result_file)
    if not solution_data:
        print(f"错误: 从 {result_file} 中未解析到容器数据")
        return

    print(f"解析到 {len(solution_data)} 个容器")

    # 计算最大时间
    max_time = 55
    for data in solution_data.values():
        dep = data['departure']
        if data['second']:
            dep = max(dep, data['second'][2])
        max_time = max(max_time, int(dep) + 5)

    print("生成甘特图...")

    fig1 = get_figure1(solution_data, max_time)
    fig1.savefig(os.path.join(results_dir, 'gantt_all.png'), dpi=150, bbox_inches='tight',
                 facecolor='white', edgecolor='none')
    print(f"  已保存: gantt_all.png")

    fig2 = get_figure2(solution_data, max_time)
    fig2.savefig(os.path.join(results_dir, 'gantt_by_type.png'), dpi=150, bbox_inches='tight',
                 facecolor='white', edgecolor='none')
    print(f"  已保存: gantt_by_type.png")

    fig3 = get_figure3(solution_data, max_time)
    fig3.savefig(os.path.join(results_dir, 'gantt_yard.png'), dpi=150, bbox_inches='tight',
                 facecolor='white', edgecolor='none')
    print(f"  已保存: gantt_yard.png")

    # 合并PDF
    from matplotlib.backends.backend_pdf import PdfPages
    with PdfPages(os.path.join(results_dir, 'gantt_all.pdf')) as pdf:
        pdf.savefig(fig1)
        pdf.savefig(fig2)
        pdf.savefig(fig3)
    print(f"  已保存: gantt_all.pdf")

    plt.close('all')
    print("\n甘特图生成完成!")


if __name__ == '__main__':
    if len(sys.argv) > 1:
        results_dir = sys.argv[1]
    else:
        # 默认取最新结果
        base = os.path.dirname(os.path.abspath(__file__))
        rdir = os.path.join(base, 'results')
        dirs = sorted([d for d in os.listdir(rdir) if os.path.isdir(os.path.join(rdir, d))])
        if not dirs:
            print("未找到任何结果目录")
            sys.exit(1)
        results_dir = os.path.join(rdir, dirs[-1])
        print(f"使用最新结果: {results_dir}")

    generate_gantt(results_dir)
