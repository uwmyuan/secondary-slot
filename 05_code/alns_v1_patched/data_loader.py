from typing import Dict
import re

class DataLoader:
    """数据加载器类，用于加载和处理调度数据"""
    def __init__(self, data_file: str):
        self.data_file = data_file
        self.data = self._load_data()
        
        if 'port_capacity' not in self.data:
            self.data['port_capacity'] = 100
        if 'rail_capacity' not in self.data:
            self.data['rail_capacity'] = 100
        # 新模型不再需要v和C参数，设置默认值以兼容旧代码引用
        if 'v' not in self.data:
            self.data['v'] = 1
        if 'C' not in self.data:
            self.data['C'] = 0

    def _load_data(self) -> Dict:
        """从文件加载数据"""
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 基础解析
            data = self._parse_dat_file(content)
            
            # 关键：获取 M1/M2 原始 ID 列表以进行索引映射
            m1_list = data.get('M1', [])
            m2_list = data.get('M2', [])
            
            # 建立 (ctype, 原始ID) -> pos 的原始映射
            raw_initial_pos = {}
            
            def add_m1_port(entries: Dict):
                for key, val in entries.items():
                    if not isinstance(key, tuple) or len(key) != 5: continue
                    t, m1, i1, j1, k1 = key
                    if int(t) == 0 and float(val) > 0:
                        raw_initial_pos[('M1', int(m1))] = (int(i1), int(j1), int(k1))

            def add_m1_rail(entries: Dict):
                for key, val in entries.items():
                    if not isinstance(key, tuple) or len(key) != 5: continue
                    t, m1, i2, j2, k2 = key
                    if int(t) == 0 and float(val) > 0:
                        raw_initial_pos[('M1', int(m1))] = (int(i2) + 4, int(j2), int(k2))

            def add_m2_port(entries: Dict):
                for key, val in entries.items():
                    if not isinstance(key, tuple) or len(key) != 5: continue
                    t, m2, i1, j1, k1 = key
                    if int(t) == 0 and float(val) > 0:
                        raw_initial_pos[('M2', int(m2))] = (int(i1), int(j1), int(k1))

            def add_m2_rail(entries: Dict):
                for key, val in entries.items():
                    if not isinstance(key, tuple) or len(key) != 5: continue
                    t, m2, i2, j2, k2 = key
                    if int(t) == 0 and float(val) > 0:
                        raw_initial_pos[('M2', int(m2))] = (int(i2) + 4, int(j2), int(k2))

            if 'w1_liein_p' in data: add_m1_port(data['w1_liein_p'])
            if 'w1_liein_r' in data: add_m1_rail(data['w1_liein_r'])
            if 'z1_liein_p' in data: add_m2_port(data['z1_liein_p'])
            if 'z1_liein_r' in data: add_m2_rail(data['z1_liein_r'])

            # 文本回退解析（处理 semicolon 等非标格式）
            blocks = {'w1_liein_p': 'M1_p', 'w1_liein_r': 'M1_r', 'z1_liein_p': 'M2_p', 'z1_liein_r': 'M2_r'}
            for pname, ptype in blocks.items():
                pattern = r'param\s+' + pname + r'\s*:=\s*([^;]+);'
                m = re.search(pattern, content, re.DOTALL)
                if not m: continue
                for line in m.group(1).split('\n'):
                    line = line.split('#')[0].split(';')[0].strip()
                    if not line: continue
                    parts = line.split()
                    if len(parts) >= 6:
                        try:
                            t = int(parts[0]); mid = int(parts[1]); i = int(parts[2]); j = int(parts[3]); k = int(parts[4]); val = float(parts[5])
                            if t == 0 and val > 0:
                                c_type = ptype.split('_')[0]
                                if (c_type, mid) not in raw_initial_pos:
                                    raw_initial_pos[(c_type, mid)] = (i + 4, j, k) if ptype.endswith('_r') else (i, j, k)
                        except: continue

            # 最终映射：保持原始ID，不转换为0-based枚举索引，以匹配数据集
            mapped_initial_pos = {}
            # M1 映射
            for mid in m1_list:
                mid_int = int(mid)
                if ('M1', mid_int) in raw_initial_pos:
                    mapped_initial_pos[('M1', mid_int)] = raw_initial_pos[('M1', mid_int)]
            # M2 映射
            for mid in m2_list:
                mid_int = int(mid)
                if ('M2', mid_int) in raw_initial_pos:
                    mapped_initial_pos[('M2', mid_int)] = raw_initial_pos[('M2', mid_int)]

            if mapped_initial_pos:
                data['initial_positions'] = mapped_initial_pos
            
        except Exception as e:
            print(f"错误：解析数据文件时出错 {e}")
            raise
        return data

    def _parse_dat_file(self, content: str) -> Dict:
        data = {}
        lines = content.split('\n')
        current_param = None
        param_data = {}
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'): continue
                
            if 'set ' in line and ':=' in line:
                m = re.search(r'set\s+([a-zA-Z0-9_]+)', line)
                if m:
                    sname = m.group(1)
                    if sname == 'Tother': sname = 'T'
                    vals = line.split(':=')[1].strip().rstrip(';').split()
                    data[sname] = [int(x) for x in vals]
                continue

            if line.startswith('param ') or ':=' in line:
                if current_param and param_data:
                    data[current_param.split()[0]] = param_data.copy()
                    param_data = {}
                param_line = line.replace('param ', '').strip()
                if ':=' in param_line:
                    parts = param_line.split(':=')
                    pname = parts[0].strip().split()[0]
                    val_part = parts[1].strip().split('#')[0].split(';')[0].strip()
                    if val_part and val_part.replace('.', '').replace('-', '').isdigit():
                        data[pname] = float(val_part)
                        current_param = None
                    else:
                        current_param = pname
                else:
                    current_param = param_line.rstrip(':').strip().split()[0]
            elif current_param and line:
                if '#' in line: line = line.split('#', 1)[0].strip()
                is_end = ';' in line
                if is_end: line = line.split(';', 1)[0].strip()
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        val = float(parts[-1])
                        key = tuple(int(x) for x in parts[:-1]) if len(parts) > 2 else int(parts[0])
                        param_data[key] = val
                    except: pass
                if is_end:
                    if current_param and param_data:
                        data[current_param] = param_data.copy()
                        param_data = {}
                    current_param = None
        
        if current_param and param_data:
            data[current_param] = param_data.copy()
        return data
