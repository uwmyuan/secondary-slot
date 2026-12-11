# -*- coding: utf-8 -*-
"""
DQN求解器甘特图生成
解析 dqn_result.txt 并生成甘特图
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
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    containers = {}
    current_key = None
    current_data = None

    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\n')

        m = re.match(r'(已堆存进口|已堆存出口|待分配进口|待分配出口)集装箱(\d+)：初始箱位\s+(.+?)\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', line)
        if m:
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

        m2 = re.match(r'\s*第二箱位\s+(.+)$', line)
        if m2 and current_data:
            second_raw = m2.group(1).strip()
            if second_raw and second_raw != 'None':
                m3 = re.search(r'(.+?)\s*\|\s*到达时刻\s+([\d.]+)\s*\|\s*离开时刻\s+([\d.]+)', second_raw)
                if m3:
                    current_data['second'] = (m3.group(1).strip(), float(m3.group(2)), float(m3.group(3)))
                else:
                    current_data['second'] = (second_raw, None, None)
            i += 1
            continue

        i += 1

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


def draw_gantt_all(containers, output_path, title_prefix='DQN'):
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
    ax.set_xlabel('Time', fontsize=12)
    ax.set_title(f'{title_prefix} Container Scheduling Gantt Chart\nAll {len(containers)} containers', fontsize=14, fontweight='bold')
    ax.grid(axis='x', alpha=0.3, linestyle='-')
    ax.set_axisbelow(True)

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: Import (to allocate)'),
        mpatches.Patch(color='#E94F37', label='N2: Export (to allocate)'),
        mpatches.Patch(color='#4CAF50', label='M1: Stored Import'),
        mpatches.Patch(color='#FF9800', label='M2: Stored Export'),
        mpatches.Patch(facecolor='#888888', alpha=0.6, hatch='///', label='Second slot'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  Saved: {output_path}")


def draw_gantt_by_type(containers, output_path, title_prefix='DQN'):
    fig, axes = plt.subplots(4, 1, figsize=(18, 20), sharex=True)
    type_groups = {
        'M1': ('Stored Import (M1)', '#4CAF50'),
        'M2': ('Stored Export (M2)', '#FF9800'),
        'N1': ('Import to Allocate (N1)', '#2E86AB'),
        'N2': ('Export to Allocate (N2)', '#E94F37'),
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

    axes[-1].set_xlabel('Time', fontsize=12)
    axes[-1].set_xlim(0, max_time + 5)
    fig.suptitle(f'{title_prefix} Gantt Chart (by type)', fontsize=14, fontweight='bold', y=1.01)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  Saved: {output_path}")


def draw_gantt_yard(containers, output_path, title_prefix='DQN'):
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
        is_port = 'Port' in yard or '港口' in yard or yard.startswith('P')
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
    ax.set_xlabel('Time', fontsize=12)
    ax.set_title(f'{title_prefix} Yard Slot Occupancy Timeline', fontsize=14, fontweight='bold')

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1: Import (to allocate)'),
        mpatches.Patch(color='#E94F37', label='N2: Export (to allocate)'),
        mpatches.Patch(color='#4CAF50', label='M1: Stored Import'),
        mpatches.Patch(color='#FF9800', label='M2: Stored Export'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)
    ax.grid(axis='x', alpha=0.3)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  Saved: {output_path}")


def draw_gantt_yard_heatmap(containers, output_path, title_prefix='DQN'):
    """堆场占用热力图：x=时间, y=箱位, 颜色=占用密度"""
    fig, axes = plt.subplots(1, 2, figsize=(24, 10))

    # 收集港口和铁路的箱位占用
    for ax_idx, (ax, yard_type, yard_prefix) in enumerate([(axes[0], 'Port', 'P'), (axes[1], 'Rail', 'R')]):
        slots = {}
        for name, data in containers.items():
            yard = data['yard']
            if yard_type == 'Port' and ('Port' not in yard and '港口' not in yard and not yard.startswith('P')):
                continue
            if yard_type == 'Rail' and ('Rail' not in yard and '铁路' not in yard and not yard.startswith('R')):
                continue

            key = data['yard']
            if key not in slots:
                slots[key] = []
            slots[key].append((data['arrival'], data['departure'], name, data['type']))

            if data['second'] and data['second'][1] is not None:
                skey = data['second'][0]
                if yard_type == 'Port' and ('Port' not in skey and '港口' not in skey):
                    continue
                if yard_type == 'Rail' and ('Rail' not in skey and '铁路' not in skey):
                    continue
                if skey not in slots:
                    slots[skey] = []
                slots[skey].append((data['second'][1], data['second'][2], name, data['type']))

        sorted_slots = sorted(slots.keys())
        max_time = 0
        for items in slots.values():
            for a, d, _, _ in items:
                max_time = max(max_time, d)

        color_map = {'N1': '#2E86AB', 'N2': '#E94F37', 'M1': '#4CAF50', 'M2': '#FF9800'}

        for y_pos, slot in enumerate(sorted_slots):
            items = slots[slot]
            for item_arr, item_dep, name, ctype in items:
                color = color_map.get(ctype, '#888888')
                ax.barh(y_pos, item_dep - item_arr, left=item_arr, height=0.8,
                        color=color, alpha=0.9, edgecolor='black', linewidth=0.3)
                if item_dep - item_arr > 5:
                    ax.text((item_arr + item_dep) / 2, y_pos, name,
                            ha='center', va='center', fontsize=5, color='white', fontweight='bold')

            ax.text(-0.5, y_pos, slot.replace('港口堆场', 'P').replace('铁路堆场', 'R'),
                    ha='right', va='center', fontsize=7)

        ax.set_yticks(range(len(sorted_slots)))
        ax.set_yticklabels(['' for _ in sorted_slots])
        ax.set_xlim(0, max_time + 3)
        ax.set_xlabel('Time', fontsize=11)
        ax.set_title(f'{yard_type} Yard', fontsize=13, fontweight='bold')
        ax.grid(axis='x', alpha=0.2)

    legend_elements = [
        mpatches.Patch(color='#2E86AB', label='N1'),
        mpatches.Patch(color='#E94F37', label='N2'),
        mpatches.Patch(color='#4CAF50', label='M1'),
        mpatches.Patch(color='#FF9800', label='M2'),
    ]
    fig.legend(handles=legend_elements, loc='upper center', ncol=4, fontsize=10, bbox_to_anchor=(0.5, 1.02))
    fig.suptitle(f'{title_prefix} Yard Occupancy Detail', fontsize=14, fontweight='bold', y=1.05)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
    plt.close(fig)
    print(f"  Saved: {output_path}")


if __name__ == '__main__':
    import glob, argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('result_file', nargs='?', default=None, help='dqn_result.txt path')
    args = parser.parse_args()

    if args.result_file:
        result_file = args.result_file
    else:
        result_dirs = sorted(glob.glob(os.path.join(os.path.dirname(__file__), 'results', '2026*')))
        if not result_dirs:
            print("No result directories found")
            exit(1)
        result_dir = result_dirs[-1]
        result_file = os.path.join(result_dir, 'dqn_result.txt')

    if not os.path.exists(result_file):
        print(f"Result file not found: {result_file}")
        exit(1)

    result_dir = os.path.dirname(result_file)

    print(f"Parsing: {result_file}")
    containers = parse_result(result_file)
    print(f"Parsed {len(containers)} containers")

    print("\nGenerating gantt charts...")
    draw_gantt_all(containers, os.path.join(result_dir, 'gantt_all_containers.png'))
    draw_gantt_by_type(containers, os.path.join(result_dir, 'gantt_by_type.png'))
    draw_gantt_yard(containers, os.path.join(result_dir, 'gantt_yard_occupancy.png'))
    draw_gantt_yard_heatmap(containers, os.path.join(result_dir, 'gantt_yard_detail.png'))

    print("\nDone!")
