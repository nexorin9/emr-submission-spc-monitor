"""科室基线建模模块"""
import warnings
from typing import List, Optional, Dict
import statistics

from ..models import SubmissionRecord, DeptBaseline


def compute_dept_baseline(
    records: List[SubmissionRecord],
    min_samples: int = 20
) -> Optional[DeptBaseline]:
    """
    基于历史数据计算各科室的X-bar和S控制图基线参数

    Args:
        records: 科室提交记录列表（按日期排序）
        min_samples: 最小样本数要求，低于此值返回None并警告

    Returns:
        DeptBaseline 对象，若样本不足返回 None
    """
    if not records:
        warnings.warn("记录列表为空，无法计算基线")
        return None

    # 按日期排序（确保顺序）
    sorted_records = sorted(records, key=lambda r: r.date_str)

    # 检查样本数
    if len(sorted_records) < min_samples:
        warnings.warn(
            f"样本数不足：需要至少 {min_samples} 条记录，当前仅 {len(sorted_records)} 条"
        )
        return None

    # 计算子组均值列表（每个子组就是每天的记录）
    # 子组均值 = 提交时长 / 提交量（如果有的话）
    # 但这里更简单：直接使用每日平均提交时长
    daily_means = []
    daily_counts = []
    daily_stds = []

    # 按日期分组
    from collections import defaultdict
    by_date: Dict[str, List[SubmissionRecord]] = defaultdict(list)
    for rec in sorted_records:
        by_date[rec.date_str].append(rec)

    dates_sorted = sorted(by_date.keys())

    # 计算每个子组（每天）的均值
    for date in dates_sorted:
        day_records = by_date[date]
        if not day_records:
            continue

        # 子组均值 = 总提交时长 / 总提交量
        total_hours = sum(r.submission_hours for r in day_records)
        total_count = sum(r.submission_count for r in day_records)

        if total_count > 0:
            mean = total_hours / total_count
        else:
            mean = total_hours if day_records else 0.0

        daily_means.append(mean)
        daily_counts.append(total_count)

        # 如果子组内有多条记录，计算子组内标准差
        if len(day_records) > 1:
            hours_list = [r.submission_hours for r in day_records]
            try:
                std = statistics.stdev(hours_list)
            except statistics.StdevError:
                std = 0.0
            daily_stds.append(std)
        else:
            # 单条记录时，标准差估计为0
            daily_stds.append(0.0)

    if not daily_means:
        warnings.warn("没有有效的日均值数据")
        return None

    # 计算总体均值 Xbar
    xbar = statistics.mean(daily_means)

    # 计算标准差 S（使用合并标准差估计）
    # S = sqrt(sum((ni-1)*Si^2) / sum(ni-1))
    # 其中 ni 是第 i 天的提交量，Si 是第 i 天的标准差

    # 简化方法：直接计算日均值序列的标准差
    if len(daily_means) > 1:
        try:
            s_value = statistics.stdev(daily_means)
        except statistics.StdevError:
            s_value = 0.0
    else:
        s_value = 0.0

    # 计算 3-sigma 控制限（X-bar 控制图）
    ucl_xbar = xbar + 3 * s_value
    lcl_xbar = xbar - 3 * s_value

    # 确保 LCL 非负（提交时长不能为负）
    if lcl_xbar < 0:
        lcl_xbar = 0.0

    # 计算 S 控制图的控制限
    # S 控制图使用卡方分布，但这里用简化方法
    # UCL_S = S * B4（其中 B4 在 n>1 时约 2.0 左右）
    # 简化：使用 3-sigma 原则
    # 由于 S >= 0，UCL_S = 3 * S， LCL_S = 0（或 max(0, S - 3*S) = 0）
    ucl_s = 3 * s_value if s_value > 0 else 0.0
    lcl_s = 0.0

    # 获取第一个记录的科室名作为参考
    dept_name = sorted_records[0].dept_name

    return DeptBaseline(
        dept_name=dept_name,
        xbar=xbar,
        s_value=s_value,
        ucl_xbar=ucl_xbar,
        lcl_xbar=lcl_xbar,
        ucl_s=ucl_s,
        lcl_s=lcl_s,
        sample_count=len(sorted_records),
    )


def compute_baseline_from_records_dict(
    dept_records_dict: Dict[str, List[SubmissionRecord]],
    min_samples: int = 20
) -> Dict[str, Optional[DeptBaseline]]:
    """
    从多个科室的记录字典计算基线

    Args:
        dept_records_dict: 科室名到记录列表的映射
        min_samples: 最小样本数

    Returns:
        科室名到基线的映射（样本不足时为 None）
    """
    result = {}
    for dept_name, records in dept_records_dict.items():
        # 确保记录有正确的科室名
        labeled_records = [
            SubmissionRecord(
                dept_name=dept_name,
                date_str=r.date_str,
                submission_hours=r.submission_hours,
                submission_count=r.submission_count,
            )
            for r in records
        ]
        baseline = compute_dept_baseline(labeled_records, min_samples)
        result[dept_name] = baseline
    return result


def update_baseline_with_new_data(
    baseline: DeptBaseline,
    new_records: List[SubmissionRecord]
) -> DeptBaseline:
    """
    使用新数据更新已有基线（增量计算）

    这是一种简化方法：使用指数加权移动平均
    实际应用中可能需要更复杂的增量算法

    Args:
        baseline: 已有基线
        new_records: 新增记录

    Returns:
        更新后的基线
    """
    if not new_records:
        return baseline

    # 计算新记录的均值
    new_means = []
    from collections import defaultdict
    by_date: Dict[str, List[SubmissionRecord]] = defaultdict(list)
    for rec in new_records:
        by_date[rec.date_str].append(rec)

    for date in sorted(by_date.keys()):
        day_records = by_date[date]
        total_hours = sum(r.submission_hours for r in day_records)
        total_count = sum(r.submission_count for r in day_records)
        if total_count > 0:
            mean = total_hours / total_count
        else:
            mean = total_hours if day_records else 0.0
        new_means.append(mean)

    if not new_means:
        return baseline

    # 指数加权更新（alpha = 0.2）
    alpha = 0.2
    new_xbar = baseline.xbar * (1 - alpha) + statistics.mean(new_means) * alpha

    # 更新标准差（简化估计）
    # 新增标准差基于新数据的离散程度
    if len(new_means) > 1:
        try:
            new_std = statistics.stdev(new_means)
        except statistics.StdevError:
            new_std = baseline.s_value
    else:
        new_std = baseline.s_value

    # 合并标准差估计
    combined_std = baseline.s_value * (1 - alpha) + new_std * alpha

    # 重新计算控制限
    ucl_xbar = new_xbar + 3 * combined_std
    lcl_xbar = new_xbar - 3 * combined_std
    if lcl_xbar < 0:
        lcl_xbar = 0.0

    ucl_s = 3 * combined_std if combined_std > 0 else 0.0

    return DeptBaseline(
        dept_name=baseline.dept_name,
        xbar=new_xbar,
        s_value=combined_std,
        ucl_xbar=ucl_xbar,
        lcl_xbar=lcl_xbar,
        ucl_s=ucl_s,
        lcl_s=0.0,
        sample_count=baseline.sample_count + len(new_records),
    )
