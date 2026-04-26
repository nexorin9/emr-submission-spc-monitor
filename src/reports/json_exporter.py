"""JSON导出模块"""
import json
from pathlib import Path
from typing import Dict, List, Any

from ..models import Alarm, ControlChartResult, DeptBaseline


def export_results_json(
    results: Dict[str, List[ControlChartResult]],
    alarms: List[Alarm],
    output_path: str,
    baselines: Dict[str, DeptBaseline] = None
) -> None:
    """
    将完整检测结果导出为JSON格式

    Args:
        results: SPC检测结果（科室 -> 检测结果列表）
        alarms: 告警列表
        output_path: 输出JSON文件路径
        baselines: 科室基线参数（可选）
    """
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    export_data = {
        "metadata": {
            "total_departments": len(results),
            "total_alarms": len(alarms),
            "critical_alarms": sum(1 for a in alarms if a.alarm_level == "CRITICAL"),
            "warn_alarms": sum(1 for a in alarms if a.alarm_level == "WARN")
        },
        "baselines": _serialize_baselines(baselines) if baselines else {},
        "detection_results": _serialize_results(results),
        "alarms": _serialize_alarms(alarms)
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)


def _serialize_baselines(
    baselines: Dict[str, DeptBaseline]
) -> Dict[str, Any]:
    """序列化基线数据"""
    if not baselines:
        return {}

    result = {}
    for dept_name, baseline in baselines.items():
        result[dept_name] = {
            "dept_name": baseline.dept_name,
            "xbar": baseline.xbar,
            "s_value": baseline.s_value,
            "ucl_xbar": baseline.ucl_xbar,
            "lcl_xbar": baseline.lcl_xbar,
            "ucl_s": baseline.ucl_s,
            "lcl_s": baseline.lcl_s,
            "sample_count": baseline.sample_count
        }
    return result


def _serialize_results(
    results: Dict[str, List[ControlChartResult]]
) -> Dict[str, List[Dict[str, Any]]]:
    """序列化检测结果"""
    serialized = {}

    for dept_name, dept_results in results.items():
        serialized[dept_name] = [
            _serialize_control_chart_result(r) for r in dept_results
        ]

    return serialized


def _serialize_control_chart_result(result: ControlChartResult) -> Dict[str, Any]:
    """序列化单条控制图结果"""
    return {
        "dept_name": result.dept_name,
        "date_str": result.date_str,
        "xbar": _format_float(result.xbar),
        "s_value": _format_float(result.s_value),
        "ucl_xbar": _format_float(result.ucl_xbar),
        "lcl_xbar": _format_float(result.lcl_xbar),
        "ucl_s": _format_float(result.ucl_s),
        "lcl_s": _format_float(result.lcl_s),
        "is_drift": result.is_drift,
        "drift_type": result.drift_type,
        "anomaly_points": result.anomaly_points
    }


def _serialize_alarms(alarms: List[Alarm]) -> List[Dict[str, Any]]:
    """序列化告警列表"""
    return [
        {
            "dept_name": alarm.dept_name,
            "alarm_level": alarm.alarm_level,
            "description": alarm.description,
            "start_date": alarm.start_date,
            "duration_days": alarm.duration_days,
            "drift_types": alarm.drift_types,
            "suggestion": alarm.suggestion
        }
        for alarm in alarms
    ]


def _format_float(value: Any) -> float:
    """格式化浮点数"""
    if value is None:
        return 0.0
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return 0.0
