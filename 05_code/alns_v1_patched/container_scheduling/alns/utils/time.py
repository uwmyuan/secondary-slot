"""
时间计算工具模块 - 新版模型（不依赖距离D、速度v、常数C）

新模型时间公式:
- N1到达: Aimp[n] + 1
- N2到达: Aexp[n] + 1
- M1/M2到达: 0
- 无第二箱位离开: L - 2
- 有第二箱位时第二箱位离开: L - 2
- 有第二箱位时第一箱位离开: N类 >= A+2, M类 >= 1; 最大 <= L-4 (确保2nd_arr <= L-3)
- 第二箱位到达: 第一箱位离开 + 1
- 第二箱位到达约束: <= L - 3
"""


def compute_arrival_time(ctype: str, A: float) -> int:
    """计算到达时刻
    N1/N2: A + 1; M1/M2: 0
    """
    if ctype in ('M1', 'M2'):
        return 0
    return int(A) + 1


def compute_departure_time_no_second(L: float) -> int:
    """无第二箱位时的离开时刻: L - 2"""
    return int(L) - 2


def compute_second_departure(L: float) -> int:
    """第二箱位离开时刻: L - 2"""
    return int(L) - 2


def compute_second_arrival(first_dep: float) -> int:
    """第二箱位到达时刻: 第一箱位离开 + 1"""
    return int(first_dep) + 1


def compute_first_dep_range_with_second(ctype: str, A: float, L: float):
    """计算有第二箱位时第一箱位离开时刻的可行范围
    N类: min = A + 2, M类: min = 1
    max = L - 4 (确保 2nd_arr = dep+1 <= L-3)
    返回 (min_dep, max_dep)
    """
    if ctype in ('M1', 'M2'):
        min_dep = 1
    else:
        min_dep = int(A) + 2
    max_dep = int(L) - 4
    return min_dep, max_dep


def compute_departure_time_with_second(ctype: str, A: float, L: float) -> dict:
    """计算有第二箱位时的完整时间
    返回 {'first_dep', 'second_arr', 'second_dep'} 或 None(不可行)
    """
    min_dep, max_dep = compute_first_dep_range_with_second(ctype, A, L)
    if min_dep > max_dep:
        return None
    # 选择最早离开（为堆叠留更多空间）
    first_dep = min_dep
    second_arr = compute_second_arrival(first_dep)
    second_dep = compute_second_departure(L)
    return {
        'first_dep': first_dep,
        'second_arr': second_arr,
        'second_dep': second_dep,
    }
