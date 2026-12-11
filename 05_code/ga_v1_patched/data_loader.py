import pyomo.environ as pyo
import importlib.util
import os
import tempfile
import logging
import numpy as np
from typing import Dict, Any, List, Tuple

# 过滤 Pyomo 集合求并集时的冗余警告，保持终端整洁
logging.getLogger('pyomo').setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

def load_model_and_data(model_py_path: str, data_txt_path: str) -> Dict[str, Any]:
    """
    加载 Pyomo 抽象模型与 .txt 数据文件，返回 GA 专用结构化字典。
    核心特性：动态适配集合规模、自动过滤 Constraint.Skip、原生兼容 .txt 格式。
    """
    # 1. 路径校验
    for path, label in [(model_py_path, "模型"), (data_txt_path, "数据")]:
        if not os.path.exists(path):
            raise FileNotFoundError(f"{label}文件未找到: {path}")

    # 2. 动态导入模型文件
    spec = importlib.util.spec_from_file_location("user_model", model_py_path)
    user_mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(user_mod)
    except Exception as e:
        raise ImportError(f"执行模型文件失败: {e}")

    if not hasattr(user_mod, 'model') or not isinstance(user_mod.model, pyo.AbstractModel):
        raise AttributeError(".py 文件中必须定义名为 'model' 的 pyo.AbstractModel 实例")

    abstract_model = user_mod.model

    # 3. 加载数据并实例化（兼容 .dat/.txt 后缀：通过临时 .dat 文件桥接）
    try:
        if data_txt_path.lower().endswith('.txt'):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.dat', delete=False, encoding='utf-8') as tmp:
                with open(data_txt_path, 'r', encoding='utf-8') as src:
                    tmp.write(src.read())
            tmp_path = tmp.name
            instance = abstract_model.create_instance(tmp_path)
            os.unlink(tmp_path)
        elif data_txt_path.lower().endswith('.dat'):
            # .dat 文件直接用 Pyomo 加载
            instance = abstract_model.create_instance(data_txt_path)
        else:
            # 其他后缀尝试当作 .dat 加载
            instance = abstract_model.create_instance(data_txt_path)
    except Exception as e:
        raise ValueError(f"实例化失败，请检查 .txt 内容是否与模型声明匹配:\n{e}")

    # 4. 提取集合并打印动态规模日志
    sets_data = {}
    for s_obj in sorted(instance.component_objects(pyo.Set, active=True), key=lambda x: x.name):
        try:
            sets_data[s_obj.name] = list(s_obj)
        except Exception:
            sets_data[s_obj.name] = []

    max_t = max(sets_data.get('T', [0])) if sets_data.get('T') else 0
    max_k1 = max(sets_data.get('K1', [0])) if sets_data.get('K1') else 0
    max_k2 = max(sets_data.get('K2', [0])) if sets_data.get('K2') else 0
    len_n1, len_n2 = len(sets_data.get('N1', [])), len(sets_data.get('N2', []))
    len_m1, len_m2 = len(sets_data.get('M1', [])), len(sets_data.get('M2', []))

    logger.info(f"动态规模检测: T_max={max_t} | K1_max={max_k1}, K2_max={max_k2} | "
                f"N1={len_n1}, N2={len_n2} | M1={len_m1}, M2={len_m2}")

    # 5. 提取变量（修复 AttributeError：必须从具体变量实例 v_ref 获取 domain）
    var_flat = []
    for v_obj in sorted(instance.component_objects(pyo.Var, active=True), key=lambda x: x.name):
        for idx in v_obj:
            v_ref = v_obj[idx]  # 获取具体变量实例 (VarData)
            domain = v_ref.domain # 从实例读取 domain

            # 根据 domain 确定 GA 类型与边界
            if domain == pyo.Binary:
                ga_type, lb, ub = 'binary', 0, 1
            elif domain in (pyo.Integers, pyo.NonNegativeIntegers, pyo.PositiveIntegers):
                ga_type = 'integer'
                lb = pyo.value(v_ref.lb) if v_ref.lb is not None else 0
                ub = pyo.value(v_ref.ub) if v_ref.ub is not None else 10000
            else:
                ga_type = 'continuous'
                lb = pyo.value(v_ref.lb) if v_ref.lb is not None else -10000
                ub = pyo.value(v_ref.ub) if v_ref.ub is not None else 10000

            idx_tuple = () if idx is None else (idx if isinstance(idx, tuple) else (idx,))
            var_flat.append({
                'idx': idx_tuple,
                'ref': v_ref,
                'ga_type': ga_type,
                'ga_bounds': (lb, ub),
                'pyomo_name': v_obj.name
            })

    # 6. 提取目标函数
    objectives = sorted(instance.component_objects(pyo.Objective, active=True), key=lambda x: x.name)
    if not objectives:
        raise ValueError("未找到目标函数！请检查 model.py 中的 Objective 是否被后续同名组件覆盖。")
    obj_ref = objectives[0]
    obj_multiplier = 1 if obj_ref.sense == pyo.minimize else -1

    # 7. 提取约束实例（自动跳过 Constraint.Skip）
    con_flat = []
    for c_obj in sorted(instance.component_objects(pyo.Constraint, active=True), key=lambda x: x.name):
        for idx in c_obj:
            c_ref = c_obj[idx]
            lb_val = pyo.value(c_ref.lower) if c_ref.lower is not None else -np.inf
            ub_val = pyo.value(c_ref.upper) if c_ref.upper is not None else np.inf
            con_flat.append({
                'ref': c_ref,
                'body_expr': c_ref.body,
                'lower': lb_val,
                'upper': ub_val,
                'name': c_obj.name,
                'idx': idx
            })

    # 8. 提取参数
    params_data = {}
    for p_obj in sorted(instance.component_objects(pyo.Param, active=True), key=lambda x: x.name):
        p_dict = {}
        for idx in p_obj:
            idx_tuple = () if idx is None else (idx if isinstance(idx, tuple) else (idx,))
            p_dict[idx_tuple] = pyo.value(p_obj[idx])
        params_data[p_obj.name] = p_dict

    logger.info(f"模型加载成功 | 变量: {len(var_flat)} | 约束实例: {len(con_flat)} | 目标: {obj_ref.name}")
    
    return {
        'instance': instance,
        'sets': sets_data,
        'params': params_data,
        'var_flat': var_flat,
        'n_vars': len(var_flat),
        'obj_ref': obj_ref,
        'obj_multiplier': obj_multiplier,
        'con_flat': con_flat,
        'n_cons': len(con_flat)
    }