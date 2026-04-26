"""基线数据管理模块

支持基线数据的持久化和复用，避免每次重新计算
"""
import json
from pathlib import Path
from typing import Dict, Optional

from .models import DeptBaseline


def save_baseline(baselines: Dict[str, DeptBaseline], path: str) -> bool:
    """
    将基线数据保存到JSON文件

    Args:
        baselines: 科室名到基线的映射字典
        path: 保存路径

    Returns:
        是否保存成功
    """
    try:
        # 确保目录存在
        Path(path).parent.mkdir(parents=True, exist_ok=True)

        # 转换为可序列化格式
        data = {
            dept_name: {
                "dept_name": baseline.dept_name,
                "xbar": baseline.xbar,
                "s_value": baseline.s_value,
                "ucl_xbar": baseline.ucl_xbar,
                "lcl_xbar": baseline.lcl_xbar,
                "ucl_s": baseline.ucl_s,
                "lcl_s": baseline.lcl_s,
                "sample_count": baseline.sample_count,
            }
            for dept_name, baseline in baselines.items()
        }

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return True
    except Exception as e:
        print(f"保存基线失败: {e}")
        return False


def load_baseline(path: str) -> Optional[Dict[str, DeptBaseline]]:
    """
    从JSON文件加载基线数据

    Args:
        path: 基线文件路径

    Returns:
        科室名到基线的映射字典，加载失败返回None
    """
    try:
        if not Path(path).exists():
            print(f"基线文件不存在: {path}")
            return None

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        baselines = {}
        for dept_name, baseline_data in data.items():
            baselines[dept_name] = DeptBaseline(**baseline_data)

        return baselines
    except Exception as e:
        print(f"加载基线失败: {e}")
        return None


def baseline_to_dict(baseline: DeptBaseline) -> dict:
    """
    将基线对象转换为字典格式

    Args:
        baseline: 基线对象

    Returns:
        字典格式的基线数据
    """
    return {
        "dept_name": baseline.dept_name,
        "xbar": baseline.xbar,
        "s_value": baseline.s_value,
        "ucl_xbar": baseline.ucl_xbar,
        "lcl_xbar": baseline.lcl_xbar,
        "ucl_s": baseline.ucl_s,
        "lcl_s": baseline.lcl_s,
        "sample_count": baseline.sample_count,
    }


def dict_to_baseline(data: dict) -> DeptBaseline:
    """
    将字典转换为基线对象

    Args:
        data: 字典格式的基线数据

    Returns:
        DeptBaseline 对象
    """
    return DeptBaseline(**data)
