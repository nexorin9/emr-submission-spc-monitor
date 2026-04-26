"""数据模型模块"""
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class SubmissionRecord:
    """单条病案提交记录"""
    dept_name: str           # 科室名称
    date_str: str            # 提交日期字符串 (YYYY-MM-DD)
    submission_hours: float  # 提交时长（小时）
    submission_count: int    # 提交量


@dataclass
class ControlChartResult:
    """控制图检测结果"""
    dept_name: str                    # 科室名称
    date_str: str                     # 日期字符串
    xbar: float                       # 子组均值
    s_value: float                    # 子组标准差
    ucl_xbar: float                   # X-bar控制图上限
    lcl_xbar: float                   # X-bar控制图下限
    ucl_s: float                      # S控制图上限
    lcl_s: float                      # S控制图下限
    is_drift: bool                    # 是否漂移
    drift_type: str                   # 漂移类型: NORMAL, XBAR_ABOVE_UCL, XBAR_BELOW_LCL, S_ABOVE_UCL, S_BELOW_LCL, TREND_UP, TREND_DOWN
    anomaly_points: List[int]         # 异常点索引列表


@dataclass
class DeptBaseline:
    """科室基线参数"""
    dept_name: str           # 科室名称
    xbar: float              # 总体均值
    s_value: float           # 总体标准差
    ucl_xbar: float          # X-bar控制上限 (Xbar + 3σ)
    lcl_xbar: float          # X-bar控制下限 (Xbar - 3σ)
    ucl_s: float             # S控制图上限 (基于卡方分布)
    lcl_s: float             # S控制图下限 (基于卡方分布)
    sample_count: int       # 样本数


@dataclass
class Alarm:
    """告警信息"""
    dept_name: str           # 科室名称
    alarm_level: str        # 告警级别: WARN, CRITICAL
    description: str        # 告警描述
    start_date: str         # 漂移开始日期
    duration_days: int      # 持续天数
    drift_types: List[str]  # 漂移类型列表
    suggestion: str          # 整改建议
