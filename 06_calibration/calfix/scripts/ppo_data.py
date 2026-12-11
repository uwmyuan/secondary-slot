"""
数据加载模块
用于加载和解析集装箱码头调度问题的实例数据
"""

import numpy as np

class DataLoader:
    """
    数据加载器类
    负责从文件中读取和解析集装箱码头调度问题的数据
    """
    
    def load_example6C(self, path):
        """
        加载example6C格式的数据文件
        
        参数:
            path (str): 数据文件路径
            
        返回:
            dict: 包含所有解析后数据的字典，包括：
                - 集装箱集合：I1, I2, J1coast, J1notcoast, J2
                - 时间参数：Aimp, Aexp, Limp_n, Lexp_n, Limp_m, Lexp_m
                - 位置参数：w1_liein_p, w1_liein_r, z1_p, z1_liein_r
                - 距离矩阵：Dship_to_p, Dship_to_r, Dtrain_to_p, Dp_to_ship, Dr_to_ship, Dr_to_train
                - 位置间距离：Dp_to_r, Dr_to_p
                - containers: 集装箱详细信息列表
        """
        with open(path, "r", encoding="utf-8") as f:
            txt = f.read()
            
        def parse_pairs(block):
            """
            解析键值对数据块（两个元素一行）
            
            参数:
                block (str): 待解析的数据块
                
            返回:
                list: 解析后的数值列表
            """
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            arr = []
            for l in lines:
                parts = l.split()
                if len(parts)>=2 and parts[0].isdigit():
                    arr.append(int(parts[1]))
            return arr
            
        def parse_triples(block):
            """
            解析三元组数据块（三个元素一行）
            
            参数:
                block (str): 待解析的数据块
                
            返回:
                dict: 以元组为键，浮点数为值的字典
            """
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            out = {}
            for l in lines:
                p = l.split()
                if len(p)>=3 and p[0].isdigit():
                    out[(int(p[0]), int(p[1]))] = float(p[2])
            return out
            
        def parse_quintuples(block):
            """
            解析五元组数据块（五个元素一行）
            
            参数:
                block (str): 待解析的数据块
                
            返回:
                dict: 以四元组为键，浮点数为值的字典
            """
            lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
            out = {}
            for l in lines:
                p = l.split()
                if len(p)>=5 and p[0].isdigit():
                    out[(int(p[0]), int(p[1]), int(p[2]), int(p[3]))] = float(p[4])
            return out
            
        # 提取数据块的辅助函数
        get = lambda key: self._extract(txt, key)
        
        # 提取各种集合
        I1 = self._extract_set(txt, "set I1 :=")           # 第一类进口集装箱集合
        I2 = self._extract_set(txt, "set I2 :=")           # 第二类出口集装箱集合
        J1coast = self._extract_set(txt, "set J1coast :=") # 海侧第一类集装箱堆场集合
        J1notcoast = self._extract_set(txt, "set J1notcoast :=") # 陆侧第一类集装箱堆场集合
        J2 = self._extract_set(txt, "set J2 :=")           # 第二类集装箱堆场集合
        K1 = self._extract_set(txt, "set K1 :=")           # 第一类堆场层位集合
        K2 = self._extract_set(txt, "set K2 :=")           # 第二类堆场层位集合
        
        # 提取时间参数
        Aimp = parse_pairs(get("param Aimp :="))         # 进口集装箱到达时间
        Aexp = parse_pairs(get("param Aexp :="))         # 出口集装箱到达时间
        Limp_n = parse_pairs(get("param Limp_n :="))     # 进口集装箱最晚离开时间(N1类型)
        Lexp_n = parse_pairs(get("param Lexp_n :="))     # 出口集装箱最晚离开时间(N2类型)
        Limp_m = parse_pairs(get("param Limp_m :="))     # 进口集装箱最晚离开时间(M类型)
        Lexp_m = parse_pairs(get("param Lexp_m :="))     # 出口集装箱最晚离开时间(M类型)
        
        # 提取位置参数
        w1_p = self._parse_positions(get("param w1_liein_p :="))     # 第一类集装箱初始堆放位置
        w1_r = self._parse_positions(get("param w1_liein_r :="))     # 第一类集装箱再堆放位置
        z1_p = self._parse_positions(get("param z1_liein_p :="))     # 第一类集装箱最终堆放位置
        z1_r = self._parse_positions(get("param z1_liein_r :="))     # 第一类集装箱再堆放最终位置
        
        # 提取距离矩阵
        Dship_to_p = parse_triples(get("Dship_to_p :="))    # 船舶到第一类堆场距离
        Dship_to_r = parse_triples(get("Dship_to_r :="))    # 船舶到第二类堆场距离
        Dtrain_to_p = parse_triples(get("Dtrain_to_p :="))  # 火车到第一类堆场距离
        Dtrain_to_r = parse_triples(get("Dtrain_to_r :="))  # 火车到第二类堆场距离
        Dp_to_ship = parse_triples(get("Dp_to_ship :="))    # 第一类堆场到船舶距离
        Dr_to_ship = parse_triples(get("Dr_to_ship :="))    # 第二类堆场到船舶距离
        Dr_to_train = parse_triples(get("Dr_to_train :="))  # 第二类堆场到火车距离
        Dp_to_train = parse_triples(get("Dp_to_train :="))  # 第一类堆场到火车距离
        
        # 提取位置间距离
        Dp_to_r = parse_quintuples(get("Dp_to_r :="))       # 第一类堆场到第二类堆场距离
        Dr_to_p = parse_quintuples(get("Dr_to_p :="))       # 第二类堆场到第一类堆场距离
        
        # 构建集装箱信息列表
        containers = []
        # 处理进口集装箱(N1类型)
        for i,a in enumerate(Aimp):
            l = Limp_n[i] if i < len(Limp_n) else a+2
            containers.append({"type":"N1","A":a,"L":l,"allow_second":True})
        # 处理出口集装箱(N2类型)
        for i,a in enumerate(Aexp):
            l = Lexp_n[i] if i < len(Lexp_n) else a+2
            containers.append({"type":"N2","A":a,"L":l,"allow_second":True})
        
        # 构建M1初始位置映射 (m_id -> (yard_type, i, j, k))
        # w1_p格式: (m_id, i, j, k) 表示M1-m_id初始在港口堆场(i,j,k)
        m1_pos_map = {}
        for pos_tuple in w1_p:
            if len(pos_tuple) >= 4:
                m_id, i, j, k = pos_tuple[0], pos_tuple[1], pos_tuple[2], pos_tuple[3]
                m1_pos_map[m_id] = ("P", i, j, k)
        for pos_tuple in w1_r:
            if len(pos_tuple) >= 4:
                m_id, i, j, k = pos_tuple[0], pos_tuple[1], pos_tuple[2], pos_tuple[3]
                m1_pos_map[m_id] = ("R", i, j, k)
        
        # 处理已堆存进口集装箱(M1类型) - 初始位置已知，只决策第二箱位
        for m_id in range(1, len(Limp_m) + 1):
            l = Limp_m[m_id - 1]
            init_pos = m1_pos_map.get(m_id)
            containers.append({
                "type": "M1",
                "A": 0,  # 已在位，到达时刻为0
                "L": l,  # 离港时刻(deadline)
                "allow_second": True,  # 允许二次分配
                "initial_pos": init_pos,  # 已知初始位置
                "m_id": m_id
            })
        
        # 构建M2初始位置映射 (m_id -> (yard_type, i, j, k))
        m2_pos_map = {}
        for pos_tuple in z1_p:
            if len(pos_tuple) >= 4:
                m_id, i, j, k = pos_tuple[0], pos_tuple[1], pos_tuple[2], pos_tuple[3]
                m2_pos_map[m_id] = ("P", i, j, k)
        for pos_tuple in z1_r:
            if len(pos_tuple) >= 4:
                m_id, i, j, k = pos_tuple[0], pos_tuple[1], pos_tuple[2], pos_tuple[3]
                m2_pos_map[m_id] = ("R", i, j, k)
        
        # 处理已堆存出口集装箱(M2类型) - 初始位置已知，只决策第二箱位
        for m_id in range(1, len(Lexp_m) + 1):
            l = Lexp_m[m_id - 1]
            init_pos = m2_pos_map.get(m_id)
            containers.append({
                "type": "M2",
                "A": 0,  # 已在位，到达时刻为0
                "L": l,  # 离港时刻(deadline)
                "allow_second": True,  # 允许二次分配
                "initial_pos": init_pos,  # 已知初始位置
                "m_id": m_id
            })
            
        # 返回所有解析后的数据
        return {
            "I1":I1,"I2":I2,"J1coast":J1coast,"J1notcoast":J1notcoast,"J2":J2,
            "K1":K1 if K1 else [1, 2],"K2":K2 if K2 else [1, 2],
            "Aimp":Aimp,"Aexp":Aexp,"Limp_n":Limp_n,"Lexp_n":Lexp_n,"Limp_m":Limp_m,"Lexp_m":Lexp_m,
            "w1_liein_p":w1_p,"w1_liein_r":w1_r,"z1_liein_p":z1_p,"z1_liein_r":z1_r,
            "Dship_to_p":self._to_array(Dship_to_p, len(I1), len(J1coast)+len(J1notcoast)),
            "Dship_to_r":self._to_array(Dship_to_r, len(I2), len(J2)),
            "Dtrain_to_p":self._to_array(Dtrain_to_p, len(I1), len(J1coast)+len(J1notcoast)),
            "Dtrain_to_r":self._to_array(Dtrain_to_r, len(I2), len(J2)),
            "Dp_to_ship":self._to_array(Dp_to_ship, len(I1), len(J1coast)+len(J1notcoast)),
            "Dr_to_ship":self._to_array(Dr_to_ship, len(I2), len(J2)),
            "Dr_to_train":self._to_array(Dr_to_train, len(I2), len(J2)),
            "Dp_to_train":self._to_array(Dp_to_train, len(I1), len(J1coast)+len(J1notcoast)),
            "Dp_to_r":Dp_to_r,"Dr_to_p":Dr_to_p,
            "containers":containers
        }

    def _extract(self, txt, key):
        """
        从文本中提取指定关键字后的数据块
        
        参数:
            txt (str): 源文本
            key (str): 关键字
            
        返回:
            str: 提取出的数据块文本
        """
        i = txt.find(key)
        if i == -1:
            return ""
        j = txt.find(";", i)
        return txt[i+len(key):j]

    def _extract_set(self, txt, key):
        """
        从文本中提取集合并转换为整数列表
        
        参数:
            txt (str): 源文本
            key (str): 关键字
            
        返回:
            list: 整数列表
        """
        block = self._extract(txt, key)
        return [int(x) for x in block.strip().split() if x.isdigit()]

    def _parse_positions(self, block):
        """
        解析位置信息数据块（EQFINAL 修复：只接受第 6 字段 val>0 的占用记录）

        dat 中 w1_liein_p / w1_liein_r / z1_liein_p / z1_liein_r 的第 6 字段
        val 表示占用标志。生成器以 val=0 写入占位行，该行不代表任何箱位占用。
        冻结版本忽略该字段，导致 M1-1 被 w1_liein_r 的占位行覆盖到 ("R",1,1,1)，
        与 M2-4 产生 C21 同槽冲突。ALNS 侧按 val>0.5 判断占用，此处与之对齐。

        返回仍为 4 元组 (index, i, j, k)，保持 ppo_env.py 的解包接口不变。
        """
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        out = []
        for l in lines:
            p = l.split()
            if len(p) >= 6:
                try:
                    val = float(p[5])
                except ValueError:
                    continue
                if val <= 0:
                    continue
                out.append((int(p[1]), int(p[2]), int(p[3]), int(p[4])))
        return out

    def _to_array(self, mapping, h, w):
        """
        将映射字典转换为二维数组
        
        参数:
            mapping (dict): 键为元组(i,j)，值为数值的字典
            h (int): 数组高度
            w (int): 数组宽度
            
        返回:
            np.ndarray: 转换后的二维numpy数组
        """
        arr = np.zeros((h, w), dtype=np.float32)
        for (i,j),v in mapping.items():
            if 1<=i<=h and 1<=j<=w:
                arr[i-1,j-1] = float(v)
        return arr