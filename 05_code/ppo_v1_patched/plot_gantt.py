
import re
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import sys
import os

# Set font for Chinese characters
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'Microsoft YaHei'] 
plt.rcParams['axes.unicode_minus'] = False

def parse_ppo_result(file_path):
    data = []
    
    current_section = None
    container_pattern = re.compile(r'(待分配|已堆存)(进口|出口)集装箱(\d+)：')
    # Updated regex to capture location with potential spaces and parentheses
    # Matches: 初始箱位 铁路堆场(1, 2, 1) | 到达时刻 16.0 | 离开时刻 44.0
    location_pattern = re.compile(r'(初始箱位|第二箱位)\s+([^\s\|]+(?:\(\d+,\s*\d+,\s*\d+\))?)\s*\|\s*到达时刻\s*(\d+\.?\d*)\s*\|\s*离开时刻\s*(\d+\.?\d*)')
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: File not found at {file_path}")
        return []

    current_container_id = None
    current_container_type = None

    for line in lines:
        line = line.strip()
        
        # Detect container header
        match_container = container_pattern.search(line)
        if match_container:
            status = match_container.group(1) # 待分配/已堆存
            io_type = match_container.group(2) # 进口/出口
            idx = match_container.group(3)
            
            # Construct a short ID, e.g., N1_1, M2_3
            prefix = ""
            if status == "待分配":
                prefix = "N"
            else: # 已堆存
                prefix = "M"
            
            if io_type == "进口":
                prefix += "1"
            else: # 出口
                prefix += "2"
                
            current_container_id = f"{prefix}_{idx}"
            current_container_type = prefix
        
        # Detect location and times
        # Note: A line might contain both container info and location info, or just location info (indentation)
        # The regex assumes the line contains the location info pattern.
        matches_loc = location_pattern.findall(line)
        for match in matches_loc:
            loc_type = match[0] # 初始箱位 or 第二箱位
            location = match[1]
            start_time = float(match[2])
            end_time = float(match[3])
            
            data.append({
                'ContainerID': current_container_id,
                'Type': current_container_type,
                'Location': location,
                'StartTime': start_time,
                'EndTime': end_time,
                'Phase': loc_type
            })

    return data

def plot_gantt(data):
    if not data:
        print("No data to plot.")
        return

    # Prepare data for plotting
    # Y-axis: Locations (sorted)
    # X-axis: Time
    
    locations = sorted(list(set(d['Location'] for d in data)))
    location_map = {loc: i for i, loc in enumerate(locations)}
    
    fig, ax = plt.subplots(figsize=(15, 10))
    
    # Colors for different container types
    colors = {
        'N1': 'skyblue',
        'N2': 'lightgreen',
        'M1': 'orange',
        'M2': 'lightcoral'
    }
    
    for item in data:
        y = location_map[item['Location']]
        start = item['StartTime']
        duration = item['EndTime'] - item['StartTime']
        color = colors.get(item['Type'], 'gray')
        
        # Draw bar
        ax.barh(y, duration, left=start, height=0.6, align='center', color=color, edgecolor='black', alpha=0.8)
        
        # Add text label in the center of the bar
        label_x = start + duration / 2
        label_y = y
        ax.text(label_x, label_y, item['ContainerID'], ha='center', va='center', fontsize=8, color='black')

    # Set Y-ticks
    ax.set_yticks(range(len(locations)))
    ax.set_yticklabels(locations)
    
    # Set labels and title
    ax.set_xlabel('时间 (Time)')
    ax.set_ylabel('箱区箱位 (Location)')
    ax.set_title('集装箱调度甘特图 (Container Dispatch Gantt Chart)')
    
    # Add legend
    from matplotlib.patches import Patch
    legend_elements = [Patch(facecolor=colors[k], edgecolor='black', label=k) for k in colors]
    ax.legend(handles=legend_elements, title="Container Type")
    
    plt.grid(axis='x', linestyle='--', alpha=0.7)
    plt.tight_layout()
    
    output_file = 'gantt_chart.png'
    plt.savefig(output_file, dpi=300)
    print(f"Gantt chart saved to {os.path.abspath(output_file)}")
    # plt.show() # Commented out for non-interactive environments

if __name__ == "__main__":
    # Default file path
    default_path = r"C:\Users\admin\Desktop\drl1120\drl\results\ppo\20251224_174922\ppo_result.txt"
    
    # Allow command line argument override
    file_path = sys.argv[1] if len(sys.argv) > 1 else default_path
    
    print(f"Reading file: {file_path}")
    data = parse_ppo_result(file_path)
    
    if data:
        print(f"Found {len(data)} time segments.")
        plot_gantt(data)
    else:
        print("Failed to extract data.")
