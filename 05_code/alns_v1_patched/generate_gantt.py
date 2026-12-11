# -*- coding: utf-8 -*-
"""
解析 alns_result.txt 并生成甘特图
"""

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib
import re
import os

matplotlib.use('Agg')
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False


def parse_result(filepath):
    """解析 alns_result.txt 提取集装箱调度数据（修复版：逐行解析，正确匹配全部68个箱）"""
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    containers = {}
    current_key = None
    current_data = None
    
    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\n')
        
        # 匹配集装箱标题行
        m = re.match(r'(已堆存进口|已堆存出口|待分配进口|待分配出口)集装箱(\d+)：初始箱位\s+(.+?)\s*\|\s*到达时刻\s+(\d+)\s*\|\s*离开时刻\s+(\d+)', line)
        if m:
            # 保存上一个集装箱
            if current_key:
                containers[current_key] = current_data
            
            ctype_map = {
                '已堆存进口': 'M1',
                '已堆存出口': 'M2',
                '待分配进口': 'N1',
                '待分配出口': 'N2',
            }
            ctype = ctype_map[m.group(1)]
            cid = int(m.group(2))
            current_key = f'{ctype}[{cid}]'
            current_data = {
                'type': ctype,
                'yard': m.group(3).strip(),
                'arrival': float(m.group(4)),
                'departure': float(m.group(5)),
                'second': None,
            }
            i += 1
            continue
        
        # 匹配第二箱位行
        m2 = re.match(r'\s*第二箱位\s+(.+)$', line)
        if m2 and current_data:
            second_raw = m2.group(1).strip()
            if second_raw and second_raw != 'None':
                # 解析第二箱位: "铁路堆场(2,2,1) | 到达时刻 17.00 | 离开时刻 37.00"
                m3 = re.search(r'(.+?)\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', second_raw)
                if m3:
                    current_data['second'] = (m3.group(1).strip(), float(m3.group(2)), float(m3.group(3)))
                else:
                    current_data['second'] = (second_raw, None, None)
            i += 1
            continue
        
        i += 1
    
    # 保存最后一个集装箱
    if current_key:
        containers[current_key] = current_data
    
    return containers


def get_color(container_type):
    colors = {
        'N1': '#2E86AB',
        'N2': '#E94F37',
        'M1': '#4CAF50',
        'M2': '#FF9800',
    }
    return colors.get(container_type, '#888888')


def draw_gantt_all(containers, output_path, title_suffix=''):
    fig, ax = plt.subplots(figsize=(20, 16))

    def sort_key(name):
        type_order = {'M1': 0, 'M2': 1, 'N1': 2, 'N2': 3}
        t = name.split('[')[0]
        num = int(name.split('[')[1].rstrip(']'))
        return (type_order.get(t, 4), num)

    sorted_names = sorted(containers.keys(), key=sort_key)
    y_pos = 0
    y_labels = []
    y_positions = []
    bar_height = 0.6

    max_time = 0
    for name in sorted_names:
        data = containers[name]
        color = get_color(data['type'])
        arr, dep = data['arrival'], data['departure']
        max_time = max(max_time, dep)
        if data['second'] and data['second'][2] is not None:
            max_time = max(max_time, data['second'][2])

        ax.barh(y_pos, dep - arr, left=arr, height=bar_height,
                color=color, alpha=0.9, edgecolor='black', linewidth=0.5)

        if data['second'] and data['second'][1] is not None:
            s_yard, s_arr, s_dep = data['second']
            ax.plot([dep, s_arr], [y_pos, y_pos], color=color, linestyle='--', linewidth=1.5, alpha=0.7)
            ax.barh(y_pos, s_dep - s_arr, left=s_arr, height=bar_height,
                    color=color, alpha=0.6, edgecolor='black', linewidth=0.5, hatch='///')
            max_time = max(max_time, s_dep)

        # 箱位标签
        label_text = f"{data['yard']}"
        if data['second']:
            label_text += f" -> {data['second'][0]}"
        ax.text(arr - 1, y_pos, label_text, ha='right', va='center', fontsize=7)

        y_labels.append(name)
        y_positions.append(y_pos)
        y_pos += 1

    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels, fontsize=9)
    ax.set_ylim(-0.5, y_pos - 0.5)
    ax.set_xlim(0, max_time + 5)
    ax.set_xlabel('Time (时刻)', fontsize=12)
    ax.set_title(f'ALNS集装箱调度甘特图{title_suffix}\n所有{len(containers)}个集装箱时间线', fontsize=14, fontweight='bold')
    ax.grid(axis='x', alpha=0.3, linestyle='-')
    ax.set_axisbelow(True)

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: 待分配进口'),
        mpatches.Patch(color='#E94F37', label='N2: 待分配出口'),
        mpatches.Patch(color='#4CAF50', label='M1: 已堆存进口'),
        mpatches.Patch(color='#FF9800', label='M2: 已堆存出口'),
        mpatches.Patch(facecolor='#888888', alpha=0.6, hatch='///', label='第二箱位停留'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  已保存: {output_path}")


def draw_gantt_by_type(containers, output_path, title_suffix=''):
    fig, axes = plt.subplots(4, 1, figsize=(18, 20), sharex=True)
    type_groups = {
        'M1': ('已堆存进口集装箱 (M1)', '#4CAF50'),
        'M2': ('已堆存出口集装箱 (M2)', '#FF9800'),
        'N1': ('待分配进口集装箱 (N1)', '#2E86AB'),
        'N2': ('待分配出口集装箱 (N2)', '#E94F37'),
    }

    max_time = 0
    for data in containers.values():
        max_time = max(max_time, data['departure'])
        if data['second'] and data['second'][2] is not None:
            max_time = max(max_time, data['second'][2])

    for ax, (ctype, (title, color)) in zip(axes, type_groups.items()):
        items = [(k, v) for k, v in containers.items() if k.startswith(ctype)]
        items.sort(key=lambda x: int(x[0].split('[')[1].rstrip(']')))

        for y_pos, (name, data) in enumerate(items):
            ax.barh(y_pos, data['departure'] - data['arrival'],
                    left=data['arrival'], height=0.6,
                    color=color, alpha=0.9, edgecolor='black', linewidth=0.5)

            if data['second'] and data['second'][1] is not None:
                s_yard, s_arr, s_dep = data['second']
                ax.barh(y_pos, s_dep - s_arr, left=s_arr, height=0.6,
                        color=color, alpha=0.6, edgecolor='black', linewidth=0.5, hatch='///')

            ax.text(data['arrival'] - 0.5, y_pos, f"{data['yard']}",
                    ha='right', va='center', fontsize=8)

        ax.set_yticks(range(len(items)))
        ax.set_yticklabels([c[0] for c in items], fontsize=9)
        ax.set_title(title, fontsize=12, fontweight='bold', loc='left')
        ax.grid(axis='x', alpha=0.3)
        ax.set_ylim(-0.5, len(items) - 0.5)

    axes[-1].set_xlabel('Time (时刻)', fontsize=12)
    axes[-1].set_xlim(0, max_time + 5)
    fig.suptitle(f'ALNS集装箱调度甘特图（按类型分组）{title_suffix}', fontsize=14, fontweight='bold', y=1.01)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  已保存: {output_path}")


def draw_gantt_yard(containers, output_path, title_suffix=''):
    fig, ax = plt.subplots(figsize=(22, 18))

    positions = {}
    for name, data in containers.items():
        key = data['yard']
        if key not in positions:
            positions[key] = []
        positions[key].append((data['arrival'], data['departure'], name, data['type']))

        if data['second'] and data['second'][1] is not None:
            key = data['second'][0]
            if key not in positions:
                positions[key] = []
            positions[key].append((data['second'][1], data['second'][2], name, data['type']))

    def yard_sort_key(yard):
        is_port = '港口' in yard or yard.startswith('P')
        return (0 if is_port else 1, yard)

    sorted_yards = sorted(positions.keys(), key=yard_sort_key)
    color_map = {'N1': '#2E86AB', 'N2': '#E94F37', 'M1': '#4CAF50', 'M2': '#FF9800'}

    max_time = 0
    for y_pos, yard in enumerate(sorted_yards):
        items = positions[yard]
        for item_arr, item_dep, name, ctype in items:
            color = color_map.get(ctype, '#888888')
            ax.barh(y_pos, item_dep - item_arr, left=item_arr, height=0.7,
                    color=color, alpha=0.85, edgecolor='black', linewidth=0.5)
            mid = (item_arr + item_dep) / 2
            ax.text(mid, y_pos, name, ha='center', va='center',
                    fontsize=6, color='white', fontweight='bold')
            max_time = max(max_time, item_dep)

        ax.text(-1, y_pos, yard, ha='right', va='center', fontsize=9)

    ax.set_yticks(range(len(sorted_yards)))
    ax.set_yticklabels(['' for _ in sorted_yards])
    ax.set_xlim(0, max_time + 5)
    ax.set_xlabel('Time (时刻)', fontsize=12)
    ax.set_title(f'ALNS集装箱调度甘特图 - 堆场箱位占用时间线\n{title_suffix}', fontsize=14, fontweight='bold')

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: 待分配进口'),
        mpatches.Patch(color='#E94F37', label='N2: 待分配出口'),
        mpatches.Patch(color='#4CAF50', label='M1: 已堆存进口'),
        mpatches.Patch(color='#FF9800', label='M2: 已堆存出口'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)
    ax.grid(axis='x', alpha=0.3)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  已保存: {output_path}")


if __name__ == '__main__':
    result_dir = r'C:\Users\admin\WorkBuddy\container\alns1118\results\20260526_192018'
    result_file = os.path.join(result_dir, 'alns_result.txt')

    print(f"解析结果文件: {result_file}")
    containers = parse_result(result_file)
    print(f"共解析到 {len(containers)} 个集装箱")

    print("\n生成甘特图...")
    draw_gantt_all(containers, os.path.join(result_dir, 'gantt_all_containers.png'))
    draw_gantt_by_type(containers, os.path.join(result_dir, 'gantt_by_type.png'))
    draw_gantt_yard(containers, os.path.join(result_dir, 'gantt_yard_occupancy.png'))

    # 合并PDF
    print("\n生成PDF...")
    with PdfPages(pdf_path) as pdf:
        # 图1
        containers_sorted = dict(sorted(containers.items(), key=lambda x: (
            {'M1': 0, 'M2': 1, 'N1': 2, 'N2': 3}.get(x[1]['type'], 4),
            int(x[0].split('[')[1].rstrip(']'))
        )))
        fig, ax = plt.subplots(figsize=(20, 16))
        y_pos = 0
        max_time = 0
        for name, data in containers_sorted.items():
            color = get_color(data['type'])
            arr, dep = data['arrival'], data['departure']
            max_time = max(max_time, dep)
            ax.barh(y_pos, dep - arr, left=arr, height=0.6, color=color, alpha=0.9, edgecolor='black', linewidth=0.5)
            if data['second'] and data['second'][1] is not None:
                s_yard, s_arr, s_dep = data['second']
                ax.plot([dep, s_arr], [y_pos, y_pos], color=color, linestyle='--', linewidth=1.5, alpha=0.7)
                ax.barh(y_pos, s_dep - s_arr, left=s_arr, height=0.6, color=color, alpha=0.6, edgecolor='black', linewidth=0.5, hatch='///')
                max_time = max(max_time, s_dep)
            y_pos += 1
        ax.set_yticks(range(y_pos))
        ax.set_yticklabels(list(containers_sorted.keys()), fontsize=8)
        ax.set_ylim(-0.5, y_pos - 0.5)
        ax.set_xlim(0, max_time + 5)
        ax.set_xlabel('Time (时刻)', fontsize=12)
        ax.set_title('ALNS集装箱调度甘特图 - 20260526_192018', fontsize=14, fontweight='bold')
        ax.grid(axis='x', alpha=0.3)
        pdf.savefig(fig, bbox_inches='tight', facecolor='white')
        plt.close(fig)

        # 图2: yard occupancy
        positions = {}
        for name, data in containers.items():
            key = data['yard']
            if key not in positions: positions[key] = []
            positions[key].append((data['arrival'], data['departure'], name, data['type']))
            if data['second'] and data['second'][1] is not None:
                key = data['second'][0]
                if key not in positions: positions[key] = []
                positions[key].append((data['second'][1], data['second'][2], name, data['type']))

        def yard_sort_key(yard):
            is_port = '港口' in yard or yard.startswith('P')
            return (0 if is_port else 1, yard)

        sorted_yards = sorted(positions.keys(), key=yard_sort_key)
        color_map = {'N1': '#2E86AB', 'N2': '#E94F37', 'M1': '#4CAF50', 'M2': '#FF9800'}
        fig, ax = plt.subplots(figsize=(22, 18))
        max_time = 0
        for y_pos, yard in enumerate(sorted_yards):
            items = positions[yard]
            for item_arr, item_dep, name, ctype in items:
                color = color_map.get(ctype, '#888888')
                ax.barh(y_pos, item_dep - item_arr, left=item_arr, height=0.7, color=color, alpha=0.85, edgecolor='black', linewidth=0.5)
                mid = (item_arr + item_dep) / 2
                ax.text(mid, y_pos, name, ha='center', va='center', fontsize=6, color='white', fontweight='bold')
                max_time = max(max_time, item_dep)
            ax.text(-1, y_pos, yard, ha='right', va='center', fontsize=9)
        ax.set_yticks(range(len(sorted_yards)))
        ax.set_yticklabels(['' for _ in sorted_yards])
        ax.set_xlim(0, max_time + 5)
        ax.set_xlabel('Time (时刻)', fontsize=12)
        ax.set_title('堆场箱位占用时间线 - 20260526_192018', fontsize=14, fontweight='bold')
        ax.grid(axis='x', alpha=0.3)
        pdf.savefig(fig, bbox_inches='tight', facecolor='white')
        plt.close(fig)

    print(f"  已保存PDF: {pdf_path}")
    print("\n甘特图生成完成!")