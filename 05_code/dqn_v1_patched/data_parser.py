import re
import os

class DataParser:
    def __init__(self, filename):
        self.filename = filename
        self.sets = {}
        self.params = {}
        self.scalars = {
            'M': 10000, 'C': 2, 'v': 6, 'g': 1, 'q': 1e-4, 'epsilon': 0
        }
        
    def parse(self):
        print(f"[解析] 正在读取 {self.filename} ...")
        if not os.path.exists(self.filename):
            raise FileNotFoundError(f"找不到文件：{self.filename}")
            
        with open(self.filename, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 1. 解析集合
        set_pattern = re.compile(r'set\s+(\w+)\s*:=\s*([\d\s]+);')
        for match in set_pattern.finditer(content):
            name = match.group(1)
            values = list(map(int, match.group(2).split()))
            self.sets[name] = values
        print(f"[解析] 找到集合：{list(self.sets.keys())}")
        
        # 2. 解析 1 维参数 (Aimp, Limp_n 等)
        param_1d_names = ['Aimp', 'Limp_n', 'Aexp', 'Lexp_n', 'Limp_m', 'Lexp_m']
        param_pattern = re.compile(r'(?:param\s+)?(\w+)\s*:=\s*(.*?);', re.DOTALL)
        for match in param_pattern.finditer(content):
            name = match.group(1)
            if name not in param_1d_names:
                continue
            raw = match.group(2)
            raw = re.sub(r'#.*', '', raw)
            vals = re.findall(r'[\d.]+', raw)
            if len(vals) > 0 and len(vals) % 2 == 0:
                data = {int(vals[i]): float(vals[i+1]) for i in range(0, len(vals), 2)}
                self.params[name] = data
        
        # 3. 解析 2 维距离参数
        dist_2d_names = ['Dship_to_p', 'Dship_to_r', 'Dtrain_to_p', 'Dp_to_ship',
                         'Dp_to_train', 'Dr_to_ship', 'Dr_to_train', 'Dtrain_to_r']
        for name in dist_2d_names:
            self.params[name] = {}  # 默认空字典（距离为0）
            pattern = rf'(?:param\s+)?{name}\s*:=\s*(.*?);'
            match = re.search(pattern, content, re.DOTALL)
            if match:
                vals = re.findall(r'[\d.]+', match.group(1))
                data = {}
                for i in range(0, len(vals), 3):
                    if i+2 < len(vals):
                        k1, k2, v = int(vals[i]), int(vals[i+1]), float(vals[i+2])
                        data[(k1, k2)] = v
                self.params[name] = data
        
        # 4. 解析 4 维距离参数 (Dp_to_r, Dr_to_p)
        for name in ['Dp_to_r', 'Dr_to_p']:
            pattern = rf'(?:param\s+)?{name}\s*:=\s*(.*?);'
            match = re.search(pattern, content, re.DOTALL)
            if match:
                vals = re.findall(r'[\d.]+', match.group(1))
                data = {}
                for i in range(0, len(vals), 5):
                    if i+4 < len(vals):
                        k1, k2, k3, k4, v = int(vals[i]), int(vals[i+1]), int(vals[i+2]), int(vals[i+3]), float(vals[i+4])
                        data[(k1, k2, k3, k4)] = v
                self.params[name] = data
        
        # 5. 解析初始堆存 (w1_liein_p 等)
        storage = {'M1': {}, 'M2': {}}
        for key, m_type in [('w1_liein_p', 'M1'), ('w1_liein_r', 'M1'), 
                            ('z1_liein_p', 'M2'), ('z1_liein_r', 'M2')]:
            pattern = rf'param\s+{key}\s*:=\s*(.*?);'
            match = re.search(pattern, content, re.DOTALL)
            if match:
                vals = re.findall(r'[\d.]+', match.group(1))
                yard = 'P' if 'p' in key else 'R'
                for i in range(0, len(vals), 6):
                    if i+5 < len(vals):
                        t, m, ii, j, k, v = map(int, map(float, vals[i:i+6]))
                        if v == 1:
                            storage[m_type][m] = (yard, ii, j, k)
        self.params['initial_storage'] = storage
        
        print(f"[解析] 完成。参数数量：{len(self.params)}")
        print(f"[解析] 标量参数：{self.scalars}")
        return self.sets, self.params, self.scalars

if __name__ == "__main__":
    parser = DataParser('example6C.txt')
    sets, params, scalars = parser.parse()