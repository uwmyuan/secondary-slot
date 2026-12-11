from solution import Solution


class MetricsMixin:
    def _calculate_transport_distances(self, solution: Solution):
        """计算所有集装箱的运输距离"""
        for container in solution.first_position:
            container_type = solution.get_container_type(container)
            first_pos = solution.first_position[container]
            second_pos = solution.second_position.get(container, None)

            total_distance = 0
            segments = {}

            if container_type == 'N1':  # 待分配进口集装箱
                # 从船到初始箱位的距离
                ship_to_first = self._get_distance('ship', first_pos)
                total_distance += ship_to_first
                segments['ship_to_first'] = ship_to_first

                if second_pos:
                    # 从初始箱位到第二箱位的距离
                    first_to_second = self._get_distance(first_pos, second_pos)
                    total_distance += first_to_second
                    segments['first_to_second'] = first_to_second

                    # 从第二箱位到列车的距离
                    second_to_train = self._get_distance(second_pos, 'train')
                    total_distance += second_to_train
                    segments['second_to_train'] = second_to_train
                else:
                    # 从初始箱位到列车的距离
                    first_to_train = self._get_distance(first_pos, 'train')
                    total_distance += first_to_train
                    segments['first_to_train'] = first_to_train

            elif container_type == 'N2':  # 待分配出口集装箱
                # 从列车到初始箱位的距离
                train_to_first = self._get_distance('train', first_pos)
                total_distance += train_to_first
                segments['train_to_first'] = train_to_first

                if second_pos:
                    # 从初始箱位到第二箱位的距离
                    first_to_second = self._get_distance(first_pos, second_pos)
                    total_distance += first_to_second
                    segments['first_to_second'] = first_to_second

                    # 从第二箱位到船的距离
                    second_to_ship = self._get_distance(second_pos, 'ship')
                    total_distance += second_to_ship
                    segments['second_to_ship'] = second_to_ship
                else:
                    # 从初始箱位到船的距离
                    first_to_ship = self._get_distance(first_pos, 'ship')
                    total_distance += first_to_ship
                    segments['first_to_ship'] = first_to_ship

            elif container_type == 'M1':  # 已堆存进口集装箱
                if second_pos:
                    # 从初始箱位到第二箱位的距离
                    first_to_second = self._get_distance(first_pos, second_pos)
                    total_distance += first_to_second
                    segments['first_to_second'] = first_to_second

                    # 从第二箱位到列车的距离
                    second_to_train = self._get_distance(second_pos, 'train')
                    total_distance += second_to_train
                    segments['second_to_train'] = second_to_train
                else:
                    # M1没有第二箱位：直接使用D(first,train)
                    # Dp_to_train和Dr_to_train已经是数据集中的正确距离
                    first_to_train = self._get_distance(first_pos, 'train')
                    total_distance += first_to_train
                    segments['first_to_train'] = first_to_train

            elif container_type == 'M2':  # 已堆存出口集装箱
                if second_pos:
                    # 从初始箱位到第二箱位的距离
                    first_to_second = self._get_distance(first_pos, second_pos)
                    total_distance += first_to_second
                    segments['first_to_second'] = first_to_second

                    # 从第二箱位到船的距离
                    second_to_ship = self._get_distance(second_pos, 'ship')
                    total_distance += second_to_ship
                    segments['second_to_ship'] = second_to_ship
                else:
                    # M2没有第二箱位：直接使用D(first,ship)
                    # Dr_to_ship和Dp_to_ship已经是数据集中的正确距离
                    first_to_ship = self._get_distance(first_pos, 'ship')
                    total_distance += first_to_ship
                    segments['first_to_ship'] = first_to_ship

            solution.transport_distance[container] = total_distance
            solution.transport_segments[container] = segments

    def _get_distance(self, pos1, pos2):
        """获取两个位置之间的距离，优先使用数据集字典，缺失时回退到默认值"""
        data = self.data

        def is_port_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] <= 4

        def is_rail_tuple(pos):
            return isinstance(pos, tuple) and len(pos) == 3 and pos[0] > 4

        def port_ij(pos):
            if is_port_tuple(pos):
                return (pos[0], pos[1])
            return None

        def rail_ij(pos):
            if is_rail_tuple(pos):
                return (pos[0] - 4, pos[1])
            return None

        def lookup(key, tpl, default):
            dic = data.get(key, {})
            try:
                return float(dic.get(tpl, default))
            except Exception:
                return float(default)

        def lookup_strict(key, tpl):
            dic = data.get(key, {})
            if tpl in dic:
                return float(dic[tpl])
            raise KeyError(f"缺少必要的距离输入: {key}[{tpl}] 未在数据集中定义")

        # 船/列车到箱位
        if pos1 == 'ship':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dship_to_p', (i1, j1), 50.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dship_to_r', (i2, j2), 150.0)
            return 80.0
        if pos1 == 'train':
            if is_port_tuple(pos2):
                i1, j1 = port_ij(pos2)
                return lookup('Dtrain_to_p', (i1, j1), 120.0)
            if is_rail_tuple(pos2):
                i2, j2 = rail_ij(pos2)
                return lookup('Dtrain_to_r', (i2, j2), 30.0)
            return 80.0

        # 箱位到船/列车
        if pos2 == 'ship':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_ship', (i1, j1), 50.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_ship', (i2, j2), 150.0)
            return 80.0
        if pos2 == 'train':
            if is_port_tuple(pos1):
                i1, j1 = port_ij(pos1)
                return lookup('Dp_to_train', (i1, j1), 120.0)
            if is_rail_tuple(pos1):
                i2, j2 = rail_ij(pos1)
                return lookup('Dr_to_train', (i2, j2), 30.0)
            return 80.0

        # 箱位到箱位
        if is_port_tuple(pos1) and is_port_tuple(pos2):
            return 20.0
        if is_rail_tuple(pos1) and is_rail_tuple(pos2):
            return 15.0
        if is_port_tuple(pos1) and is_rail_tuple(pos2):
            i1, j1 = port_ij(pos1)
            i2, j2 = rail_ij(pos2)
            return lookup('Dp_to_r', (i1, j1, i2, j2), 100.0)
        if is_rail_tuple(pos1) and is_port_tuple(pos2):
            i2, j2 = rail_ij(pos1)
            i1, j1 = port_ij(pos2)
            return lookup('Dr_to_p', (i2, j2, i1, j1), 100.0)

        # 默认距离
        return 80.0
