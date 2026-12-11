def save_solution(solution, output_file):
    """保存解决方案到文件（保证父目录存在）"""
    # 确保父目录存在
    parent_dir = os.path.dirname(output_file)
    if parent_dir:
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except Exception as e:
            print(f"创建目录失败: {parent_dir}，错误: {e}")
    with open(output_file, 'w', encoding='utf-8') as f:
        # 写入标题
        f.write("===== 集装箱调度解决方案 =====\n\n")
        
        # 写入时间戳
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        # 写入集装箱分配统计
        f.write("===== 集装箱分配统计 =====\n")
        container_types = {
            'M1': '已堆存进口集装箱',
            'M2': '已堆存出口集装箱',
            'N1': '待分配进口集装箱',
            'N2': '待分配出口集装箱'
        }
        
        counts = {}
        try:
            counts['M1'] = len(list(alns.data.get('M1', [])))
            counts['M2'] = len(list(alns.data.get('M2', [])))
            counts['N1'] = len(list(alns.data.get('N1', [])))
            counts['N2'] = len(list(alns.data.get('N2', [])))
            for type_code in container_types:
                f.write(f"{container_types[type_code]} (类型 {type_code}): {counts[type_code]} 个\n")
        except Exception:
            counts = {}
            for type_code in container_types:
                counts[type_code] = sum(1 for c in solution.container_type_map if solution.get_container_type(c) == type_code)
                f.write(f"{container_types[type_code]} (类型 {type_code}): {counts[type_code]} 个\n")
        
        total_count = sum(counts.values())
        f.write(f"所有集装箱总数: {total_count} 个\n\n")
        
        # 写入详细分配方案
        f.write("===== 详细分配方案 =====\n")
        
        # 待分配进口集装箱(N1)
        f.write("\n--- 待分配进口集装箱(N1) ---\n")
        for container in sorted(solution.container_type_map.keys()):
            if solution.get_container_type(container) == 'N1':
                original_id = solution.container_type_map[container]['original_id']
                first_pos = solution.first_position.get(container, "未分配")
                
                # 获取箱位信息
                if isinstance(first_pos, tuple) and len(first_pos) == 3:
                    i, j, k = first_pos
                    # 判断是港口堆场还是铁路堆场
                    if i <= 4:  # 假设i<=4为港口堆场
                        yard_type = "港口堆场"
                        first_pos_str = f"{yard_type}({i},{j},{k})"
                    else:  # 铁路堆场
                        yard_type = "铁路堆场"
                        i2, j2, k2 = i-4, j, k  # 调整索引
                        first_pos_str = f"{yard_type}({i2},{j2},{k2})"
                else:
                    # 将非三元组的箱位转换为三元组
                    # 这里假设非三元组的箱位 is 数字，将其转换为港口堆场的三元组
                    if isinstance(first_pos, int):
                        # 将数字转换为三元组
                        i, j, k = 1, first_pos // 10, first_pos % 10
                        if i <= 4:
                            yard_type = "港口堆场"
                        else:
                            yard_type = "铁路堆场"
                            i = i - 4
                    else:
                        i, j, k = 1, 1, 1  # 默认位置
                        yard_type = "港口堆场"
                    first_pos_str = f"{yard_type}({i},{j},{k})"
                
                arrival_time = solution.arrival_time.get(container, "未设置")
                departure_time = solution.departure_time.get(container, "未设置")
                
                # 判断是否有第二箱位
                has_second_pos = container in solution.second_position
                second_pos = solution.second_position.get(container, None)
                
                if has_second_pos and second_pos:
                    if isinstance(second_pos, tuple) and len(second_pos) == 3:
                        i, j, k = second_pos
                        if i <= 4:  # 港口堆场
                            second_yard_type = "港口堆场"
                            second_pos_str = f"{second_yard_type}({i},{j},{k})"
                        else:  # 铁路堆场
                            second_yard_type = "铁路堆场"
                            i2, j2, k2 = i-4, j, k  # 调整索引
                            second_pos_str = f"{second_yard_type}({i2},{j2},{k2})"
                    else:
                        # 将非三元组的箱位转换为三元组
                        if isinstance(second_pos, int):
                            # 将数字转换为三元组
                            i, j, k = 1, second_pos // 10, second_pos % 10
                            if i <= 4:
                                second_yard_type = "港口堆场"
                            else:
                                second_yard_type = "铁路堆场"
                                i = i - 4
                        else:
                            i, j, k = 1, 1, 1  # 默认位置
                            second_yard_type = "港口堆场"
                        second_pos_str = f"{second_yard_type}({i},{j},{k})"
                    
                    second_arrival_time = solution.second_arrival_time.get(container, "未设置")
                    second_departure_time = solution.second_departure_time.get(container, "未设置")
                else:
                    second_pos_str = "None"
                
                # 获取距离信息
                distance = solution.transport_distance.get(container, 0)
                
                # 输出格式
                arrival_str = (f"{float(arrival_time):.2f}" if isinstance(arrival_time, (int, float)) else arrival_time)
                departure_str = (f"{float(departure_time):.2f}" if isinstance(departure_time, (int, float)) else departure_time)
                f.write(f"待分配进口集装箱{original_id}：初始箱位 {first_pos_str} | 到达时刻 {arrival_str} | 离开时刻 {departure_str}\n")
                
                if has_second_pos and second_pos:
                    second_arrival_str = (f"{float(second_arrival_time):.2f}" if isinstance(second_arrival_time, (int, float)) else second_arrival_time)
                    second_departure_str = (f"{float(second_departure_time):.2f}" if isinstance(second_departure_time, (int, float)) else second_departure_time)
                    f.write(f"           第二箱位 {second_pos_str} | 到达时刻 {second_arrival_str} | 离开时刻 {second_departure_str}\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s1 = segments.get('ship_to_first', 0.0)
                    s2 = segments.get('first_to_second', 0.0)
                    s3 = segments.get('second_to_train', 0.0)
                    f.write(f"           从船到初始箱位的距离：{s1:.2f} | 从初始箱位到第二箱位的距离：{s2:.2f} | 从第二箱位到列车的距离：{s3:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
                else:
                    f.write(f"           第二箱位 None\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s1 = segments.get('ship_to_first', 0.0)
                    s2 = segments.get('first_to_train', 0.0)
                    f.write(f"           从船到初始箱位的距离：{s1:.2f} | 从初始箱位到列车的距离：{s2:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
        
        # 已堆存进口集装箱(M1)
        f.write("\n--- 已堆存进口集装箱(M1) ---\n")
        for container in sorted(solution.container_type_map.keys()):
            if solution.get_container_type(container) == 'M1':
                original_id = solution.container_type_map[container]['original_id']
                first_pos = solution.first_position.get(container, "未分配")
                
                # 获取箱位信息
                if isinstance(first_pos, tuple) and len(first_pos) == 3:
                    i, j, k = first_pos
                    # 判断是港口堆场还是铁路堆场
                    if i <= 4:  # 假设i<=4为港口堆场
                        yard_type = "港口堆场"
                        first_pos_str = f"{yard_type}({i},{j},{k})"
                    else:  # 铁路堆场
                        yard_type = "铁路堆场"
                        i2, j2, k2 = i-4, j, k  # 调整索引
                        first_pos_str = f"{yard_type}({i2},{j2},{k2})"
                else:
                    first_pos_str = str(first_pos)
                
                # 已堆存集装箱到达初始箱位的时刻设为0
                arrival_time = 0
                departure_time = solution.departure_time.get(container, "未设置")
                
                # 判断是否有第二箱位
                has_second_pos = container in solution.second_position
                second_pos = solution.second_position.get(container, None)
                
                if has_second_pos and second_pos:
                    if isinstance(second_pos, tuple) and len(second_pos) == 3:
                        i, j, k = second_pos
                        if i <= 4:  # 港口堆场
                            second_yard_type = "港口堆场"
                            second_pos_str = f"{second_yard_type}({i},{j},{k})"
                        else:  # 铁路堆场
                            second_yard_type = "铁路堆场"
                            i2, j2, k2 = i-4, j, k  # 调整索引
                            second_pos_str = f"{second_yard_type}({i2},{j2},{k2})"
                    else:
                        second_pos_str = str(second_pos)
                    
                    second_arrival_time = solution.second_arrival_time.get(container, "未设置")
                    second_departure_time = solution.second_departure_time.get(container, "未设置")
                else:
                    second_pos_str = "None"
                
                # 获取距离信息
                distance = solution.transport_distance.get(container, 0)
                
                # 输出格式
                arrival_str = str(int(arrival_time)) if isinstance(arrival_time, (int, float)) else arrival_time
                departure_str = str(int(departure_time)) if isinstance(departure_time, (int, float)) else departure_time
                f.write(f"已堆存进口集装箱{original_id}：初始箱位 {first_pos_str} | 到达时刻 {arrival_str} | 离开时刻 {departure_str}\n")
                
                if has_second_pos and second_pos:
                    second_arrival_str = str(int(second_arrival_time)) if isinstance(second_arrival_time, (int, float)) else second_arrival_time
                    second_departure_str = str(int(second_departure_time)) if isinstance(second_departure_time, (int, float)) else second_departure_time
                    f.write(f"           第二箱位 {second_pos_str} | 到达时刻 {second_arrival_str} | 离开时刻 {second_departure_str}\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s1 = segments.get('first_to_second', 0.0)
                    s2 = segments.get('second_to_train', 0.0)
                    f.write(f"           从初始箱位到第二箱位的距离：{s1:.2f} | 从第二箱位到列车的距离：{s2:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
                else:
                    f.write(f"           第二箱位 None\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s = segments.get('first_to_train', 0.0)
                    f.write(f"           从初始箱位到列车的距离：{s:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
            
        # 已堆存出口集装箱(M2)
        f.write("\n--- 已堆存出口集装箱(M2) ---\n")
        for container in sorted(solution.container_type_map.keys()):
            if solution.get_container_type(container) == 'M2':
                original_id = solution.container_type_map[container]['original_id']
                first_pos = solution.first_position.get(container, "未分配")
                
                # 获取箱位信息
                if isinstance(first_pos, tuple) and len(first_pos) == 3:
                    i, j, k = first_pos
                    # 判断是港口堆场还是铁路堆场
                    if i <= 4:  # 假设i<=4为港口堆场
                        yard_type = "港口堆场"
                        first_pos_str = f"{yard_type}({i},{j},{k})"
                    else:  # 铁路堆场
                        yard_type = "铁路堆场"
                        i2, j2, k2 = i-4, j, k  # 调整索引
                        first_pos_str = f"{yard_type}({i2},{j2},{k2})"
                else:
                    first_pos_str = str(first_pos)
                
                # 已堆存集装箱到达初始箱位的时刻设为0
                arrival_time = 0
                departure_time = solution.departure_time.get(container, "未设置")
                
                # 判断是否有第二箱位
                has_second_pos = container in solution.second_position
                second_pos = solution.second_position.get(container, None)
                
                if has_second_pos and second_pos:
                    if isinstance(second_pos, tuple) and len(second_pos) == 3:
                        i, j, k = second_pos
                        if i <= 4:  # 港口堆场
                            second_yard_type = "港口堆场"
                            second_pos_str = f"{second_yard_type}({i},{j},{k})"
                        else:  # 铁路堆场
                            second_yard_type = "铁路堆场"
                            i2, j2, k2 = i-4, j, k  # 调整索引
                            second_pos_str = f"{second_yard_type}({i2},{j2},{k2})"
                    else:
                        second_pos_str = str(second_pos)
                    
                    second_arrival_time = solution.second_arrival_time.get(container, "未设置")
                    second_departure_time = solution.second_departure_time.get(container, "未设置")
                else:
                    second_pos_str = "None"
                
                # 获取距离信息
                distance = solution.transport_distance.get(container, 0)
                
                # 输出格式
                arrival_str = str(int(arrival_time)) if isinstance(arrival_time, (int, float)) else arrival_time
                departure_str = str(int(departure_time)) if isinstance(departure_time, (int, float)) else departure_time
                f.write(f"已堆存出口集装箱{original_id}：初始箱位 {first_pos_str} | 到达时刻 {arrival_str} | 离开时刻 {departure_str}\n")
                
                if has_second_pos and second_pos:
                    second_arrival_str = str(int(second_arrival_time)) if isinstance(second_arrival_time, (int, float)) else second_arrival_time
                    second_departure_str = str(int(second_departure_time)) if isinstance(second_departure_time, (int, float)) else second_departure_time
                    f.write(f"           第二箱位 {second_pos_str} | 到达时刻 {second_arrival_str} | 离开时刻 {second_departure_str}\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s1 = segments.get('first_to_second', 0.0)
                    s2 = segments.get('second_to_ship', 0.0)
                    f.write(f"           从初始箱位到第二箱位的距离：{s1:.2f} | 从第二箱位到船的距离：{s2:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
                else:
                    f.write(f"           第二箱位 None\n")
                    
                    # 分段距离（真实值）
                    segments = solution.transport_segments.get(container, {})
                    s = segments.get('first_to_ship', 0.0)
                    f.write(f"           从初始箱位到船的距离：{s:.2f}\n")
                    f.write(f"           总运输距离：{distance}\n\n")
            
        # 写入总运输距离
        total_distance = sum(solution.transport_distance.values())
        f.write(f"\n总运输距离: {total_distance}\n")
        
        f.write("\n===== 解决方案结束 =====\n")
