"""JSON数据加载器模块"""
import json
import warnings
from pathlib import Path
from typing import List

from ..models import SubmissionRecord


def _parse_date(date_str: str) -> str:
    """解析日期字符串，返回 YYYY-MM-DD 格式"""
    from datetime import datetime

    date_formats = [
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y%m%d",
    ]
    date_str = date_str.strip()
    for fmt in date_formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return date_str


def _normalize_record(data: dict) -> dict:
    """规范化字段名"""
    field_mapping = {
        "dept_name": ["dept_name", "科室", "科室名称", "department", "dept"],
        "date_str": ["date_str", "日期", "提交日期", "date"],
        "submission_hours": ["submission_hours", "提交时长", "时长", "hours"],
        "submission_count": ["submission_count", "提交量", "数量", "count", "份数"],
    }
    normalized = {}
    for standard_name, aliases in field_mapping.items():
        for alias in aliases:
            if alias in data:
                normalized[standard_name] = data[alias]
                break
    return normalized


def load_json(path: str, sheet_name: str = None) -> List[SubmissionRecord]:
    """
    从JSON文件加载病案提交记录

    Args:
        path: JSON文件路径
        sheet_name: 忽略，保留接口兼容性

    Returns:
        SubmissionRecord 列表
    """
    records = []
    path_obj = Path(path)

    if not path_obj.exists():
        warnings.warn(f"文件不存在: {path}")
        return records

    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read().strip()
    except Exception as e:
        warnings.warn(f"读取JSON文件失败: {path}, 错误: {e}")
        return records

    # 判断是 JSON Lines 还是标准 JSON 数组
    if content.startswith("["):
        # JSON 数组格式
        try:
            data = json.loads(content)
            if isinstance(data, list):
                pass  # 保持原样
            else:
                warnings.warn(f"JSON根类型不支持: {type(data)}")
                return records
        except json.JSONDecodeError as e:
            warnings.warn(f"JSON解析失败: {path}, 错误: {e}")
            return records
    elif content.startswith("{"):
        # 可能是标准 JSON 对象 或 JSON Lines（多行，每行一个对象）
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                data = [data]
            else:
                data = []
        except json.JSONDecodeError:
            # 不是单对象JSON，可能是JSON Lines格式（每行一个JSON对象）
            lines = content.split("\n")
            data = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    data.append(json.loads(line))
                except json.JSONDecodeError as e:
                    warnings.warn(f"JSON Lines 解析失败: {line[:50]}..., 错误: {e}")
                    continue
    else:
        # 纯 JSON Lines 格式（不以 { 或 [ 开头）
        lines = content.split("\n")
        data = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                data.append(json.loads(line))
            except json.JSONDecodeError as e:
                warnings.warn(f"JSON Lines 解析失败: {line[:50]}..., 错误: {e}")
                continue

    for item in data:
        if not isinstance(item, dict):
            continue

        norm = _normalize_record(item)

        dept_name = norm.get("dept_name", "")
        date_str = norm.get("date_str", "")
        hours = norm.get("submission_hours", 0)
        count = norm.get("submission_count", 0)

        if not dept_name or not date_str:
            continue

        try:
            parsed_date = _parse_date(date_str)
            submission_hours = float(hours) if hours else 0.0
            submission_count = int(count) if count else 0
            records.append(SubmissionRecord(
                dept_name=str(dept_name),
                date_str=parsed_date,
                submission_hours=submission_hours,
                submission_count=submission_count,
            ))
        except (ValueError, TypeError) as e:
            warnings.warn(f"记录解析失败: {item}, 错误: {e}")
            continue

    return records