class ReportGenerator:
    def __init__(self, env):
        self.env = env
        
    def generate(self, filename='DQN_Result_Report.txt'):
        total_dist = sum(c['total_dist'] for c in self.env.decision_log)
        all_wl = list(self.env.workload_b1) + list(self.env.workload_b2)
        # 根据用户要求，极差是所有箱区（共6个）的极差，即使某些箱区工作量为0也应该算作0
        max_wl = max(all_wl)
        min_wl = min(all_wl)
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("集装箱优化结果完整报告\n")
            f.write("="*80 + "\n")
            
            f.write("【目标函数值】\n")
            f.write("-"*40 + "\n")
            f.write(f"总运输距离目标值：{total_dist:.1f}\n")
            f.write(f"箱区工作量最大值：{max_wl:.1f}\n")
            f.write(f"箱区工作量最小值：{min_wl:.1f}\n")
            f.write(f"箱区工作量极差：{max_wl - min_wl:.1f}\n")
            
            # Debug: 打印各个箱区的工作量以便核对
            f.write("各箱区工作量明细：\n")
            f.write(f"第1箱区：{self.env.workload_b1[0]:.0f}\n")
            f.write(f"第2箱区：{self.env.workload_b1[1]:.0f}\n")
            f.write(f"第3箱区：{self.env.workload_b1[2]:.0f}\n")
            f.write(f"第4箱区：{self.env.workload_b1[3]:.0f}\n")
            f.write(f"第5箱区：{self.env.workload_b2[0]:.0f}\n")
            f.write(f"第6箱区：{self.env.workload_b2[1]:.0f}\n")
            f.write("-"*40 + "\n")
            
            self._write_section(f, "已堆存进口集装箱详情", 'M1')
            self._write_section(f, "已堆存出口集装箱详情", 'M2')
            self._write_section(f, "待分配出口集装箱详情", 'N2')
            self._write_section(f, "待分配进口集装箱详情", 'N1')
            
            f.write("【统计信息】\n")
            f.write("-"*40 + "\n")
            for t in ['M1', 'M2', 'N2', 'N1']:
                count = len([c for c in self.env.decision_log if c['type'] == t])
                name = "已堆存进口" if t=='M1' else "已堆存出口" if t=='M2' else "待分配出口" if t=='N2' else "待分配进口"
                f.write(f"{name}集装箱数量：{count}\n")
            f.write(f"集装箱总数量：{len(self.env.decision_log)}\n")
            f.write("="*80 + "\n")
            f.write("报告生成完成\n")
            f.write("="*80 + "\n")
            
    def _write_section(self, f, title, type_code):
        f.write(f"【{title}】\n")
        f.write("-"*40 + "\n")
        containers = [c for c in self.env.decision_log if c['type'] == type_code]
        containers.sort(key=lambda x: x['id'])
        
        prefix_map = {
            'M1': '已堆存进口集装箱',
            'M2': '已堆存出口集装箱',
            'N2': '待分配出口集装箱',
            'N1': '待分配进口集装箱'
        }
        prefix = prefix_map.get(type_code, '')
        
        for c in containers:
            if c['init_slot'] is None:
                c['init_slot'] = (1, 1, 1)
            if c['init_yard'] is None:
                c['init_yard'] = 'P'
            
            yard_name = "港口堆场" if c['init_yard'] == 'P' else "铁路堆场"
            i, j, k = c['init_slot']
            f.write(f"{prefix}{c['id']}：初始箱位 {yard_name}（{i},{j},{k}）| ")
            f.write(f"到达时刻 {int(c['t_arr'])} | ")
            f.write(f"离开时刻 {int(c['t_dep'])} | ")
            
            # 根据集装箱类型显示 D1 距离
            if c['type'] == 'N1':
                if c['init_yard'] == 'P':
                    d1 = self.env.params['Dship_to_p'].get((i, j), 0)
                else:
                    d1 = self.env.params['Dship_to_r'].get((i, j), 0)
                f.write(f"从船到初始箱位的运输距离：{d1}\n")
            elif c['type'] == 'N2':
                if c['init_yard'] == 'P':
                    d1 = self.env.params['Dtrain_to_p'].get((i, j), 0)
                else:
                    d1 = 0
                f.write(f"从列车到初始箱位的运输距离：{d1}\n")
            
            if c['has_second'] and c['second_yard']:
                sec_yard = "港口堆场" if c['second_yard'] == 'P' else "铁路堆场"
                i2, j2, k2 = c['second_slot'] if c['second_slot'] else (1, 1, 1)
                f.write(f"第二箱位 {sec_yard}（{i2},{j2},{k2}）| ")
                f.write(f"到达时刻 {int(c['t_arr2'])} | ")
                f.write(f"离开时刻 {int(c['t_decal'])}\n")
                f.write(f"从初始箱位到第二箱位的运输距离：{c['d3']:.1f} | ")
                
                if c['type'] in ['N1', 'M1']:
                    f.write(f"从第二箱位到列车的运输距离：{c['d2']:.1f}\n")
                else:
                    f.write(f"从第二箱位到船的运输距离：{c['d2']:.1f}\n")
            else:
                f.write(f"第二箱位 None\n")
                target = "列车" if c['group'] == 'Import' else "船"
                f.write(f"从初始箱位到{target}的运输距离：{c['d2']:.1f}\n")
            
            f.write(f"总运输距离：{c['total_dist']:.1f}\n")
        f.write("\n")