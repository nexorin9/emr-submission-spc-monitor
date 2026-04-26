"""告警过滤和排序模块"""
from typing import List, Optional, Tuple

from ..models import Alarm

# 告警级别常量
ALARM_LEVEL_CRITICAL = "CRITICAL"
ALARM_LEVEL_WARN = "WARN"

# 告警级别优先级（数值越高优先级越高）
LEVEL_PRIORITY = {
    ALARM_LEVEL_CRITICAL: 2,
    ALARM_LEVEL_WARN: 1,
}


def filter_alarms(
    alarms: List[Alarm],
    min_level: Optional[str] = None,
    min_days: Optional[int] = None,
    dept_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Alarm]:
    """
    对告警列表进行过滤

    Args:
        alarms: 告警列表
        min_level: 最低告警级别（返回 >= 此级别的告警）
        min_days: 最少持续天数（返回 >= 此天数的告警）
        dept_name: 科室名称（模糊匹配，不区分大小写）
        start_date: 开始日期（YYYY-MM-DD格式，过滤在此日期之后的告警）
        end_date: 结束日期（YYYY-MM-DD格式，过滤在此日期之前的告警）

    Returns:
        过滤后的告警列表
    """
    result = alarms

    # 按告警级别过滤
    if min_level is not None:
        min_priority = LEVEL_PRIORITY.get(min_level, 0)
        result = [
            a for a in result
            if LEVEL_PRIORITY.get(a.alarm_level, 0) >= min_priority
        ]

    # 按持续天数过滤
    if min_days is not None:
        result = [a for a in result if a.duration_days >= min_days]

    # 按科室名称过滤（模糊匹配，不区分大小写）
    if dept_name is not None:
        dept_lower = dept_name.lower()
        result = [
            a for a in result
            if dept_lower in a.dept_name.lower()
        ]

    # 按开始日期过滤
    if start_date is not None:
        result = [a for a in result if a.start_date >= start_date]

    # 按结束日期过滤
    if end_date is not None:
        result = [a for a in result if a.start_date <= end_date]

    return result


def sort_alarms(
    alarms: List[Alarm],
    by: str = "level",
    ascending: bool = False,
) -> List[Alarm]:
    """
    对告警列表进行排序

    Args:
        alarms: 告警列表
        by: 排序字段，支持:
            - 'level': 按告警级别（CRITICAL > WARN）
            - 'days': 按持续天数
            - 'dept': 按科室名称
            - 'date': 按开始日期
        ascending: 是否升序（默认降序）

    Returns:
        排序后的告警列表
    """
    if by == "level":
        # 按告警级别排序：CRITICAL > WARN
        key_func = lambda a: LEVEL_PRIORITY.get(a.alarm_level, 0)
    elif by == "days":
        # 按持续天数排序
        key_func = lambda a: a.duration_days
    elif by == "dept":
        # 按科室名称排序（忽略大小写）
        key_func = lambda a: a.dept_name.lower()
    elif by == "date":
        # 按开始日期排序
        key_func = lambda a: a.start_date
    else:
        raise ValueError(f"不支持的排序字段: {by}")

    return sorted(alarms, key=key_func, reverse=not ascending)
