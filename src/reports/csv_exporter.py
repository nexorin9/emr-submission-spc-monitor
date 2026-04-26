"""CSV导出模块"""
import csv
from pathlib import Path
from typing import Dict, List, Any

from ..models import Alarm, ControlChartResult


def export_alarms_csv(alarms: List[Alarm], output_path: str) -> None:
    """
    将告警列表导出为CSV格式

    Args:
        alarms: 告警列表
        output_path: 输出CSV文件路径
    """
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "科室",
        "日期",
        "告警级别",
        "描述",
        "持续天数",
        "建议操作"
    ]

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for alarm in alarms:
            writer.writerow({
                "科室": alarm.dept_name,
                "日期": alarm.start_date,
                "告警级别": alarm.alarm_level,
                "描述": alarm.description,
                "持续天数": alarm.duration_days,
                "建议操作": alarm.suggestion
            })


def export_chart_data_csv(
    chart_data: Dict[str, List[Dict[str, Any]]],
    output_path: str
) -> None:
    """
    将控制图数据导出为CSV格式

    Args:
        chart_data: 控制图数据（科室名 -> 控制图结果列表）
                    每条记录包含: date_str, xbar, ucl_xbar, lcl_xbar,
                                  s_value, ucl_s, lcl_s, is_drift, drift_type
        output_path: 输出CSV文件路径
    """
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "科室",
        "日期",
        "提交时长均值",
        "X-bar_UCL",
        "X-bar_LCL",
        "标准差",
        "S_UCL",
        "S_LCL",
        "是否异常"
    ]

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for dept_name, records in chart_data.items():
            for record in records:
                writer.writerow({
                    "科室": dept_name,
                    "日期": record.get("date_str", ""),
                    "提交时长均值": _format_float(record.get("xbar")),
                    "X-bar_UCL": _format_float(record.get("ucl_xbar")),
                    "X-bar_LCL": _format_float(record.get("lcl_xbar")),
                    "标准差": _format_float(record.get("s_value")),
                    "S_UCL": _format_float(record.get("ucl_s")),
                    "S_LCL": _format_float(record.get("lcl_s")),
                    "是否异常": "是" if record.get("is_drift", False) else "否"
                })


def _format_float(value: Any) -> str:
    """格式化浮点数，避免显示 scientific notation"""
    if value is None:
        return ""
    try:
        return f"{float(value):.4f}"
    except (TypeError, ValueError):
        return str(value)