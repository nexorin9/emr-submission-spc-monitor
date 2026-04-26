"""CSV数据加载器模块"""
import csv
import warnings
from datetime import datetime
from typing import List, Optional
from pathlib import Path

from ..models import SubmissionRecord


def _parse_date(date_str: str) -> Optional[str]:
    """解析日期字符串，返回 YYYY-MM-DD 格式"""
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
    return None


def _map_field(name: str) -> Optional[str]:
    """将可能的表头字段名映射到标准字段名"""
    name_lower = name.lower().strip()
    mapping = {
        "科室": "dept_name",
        "科室名称": "dept_name",
        "department": "dept_name",
        "dept": "dept_name",
        "日期": "date_str",
        "提交日期": "date_str",
        "date": "date_str",
        "提交日期": "date_str",
        "提交时长": "submission_hours",
        "时长": "submission_hours",
        "hours": "submission_hours",
        "提交时长（小时）": "submission_hours",
        "提交量": "submission_count",
        "数量": "submission_count",
        "count": "submission_count",
        "份数": "submission_count",
    }
    return mapping.get(name_lower)


def _infer_headers(first_line: str) -> dict:
    """根据首行内容推断字段映射"""
    headers = [h.strip() for h in first_line.split(",")]
    field_map = {}
    for i, header in enumerate(headers):
        mapped = _map_field(header)
        if mapped:
            field_map[mapped] = i
    return field_map


def load_csv(path: str, sheet_name: str = None) -> List[SubmissionRecord]:
    """
    从CSV文件加载病案提交记录

    Args:
        path: CSV文件路径
        sheet_name: 忽略，保留接口兼容性

    Returns:
        SubmissionRecord 列表
    """
    records = []
    path_obj = Path(path)

    if not path_obj.exists():
        warnings.warn(f"文件不存在: {path}")
        return records

    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        lines = list(reader)

    if not lines:
        warnings.warn(f"CSV文件为空: {path}")
        return records

    # 跳过空行，查找表头行
    header_idx = None
    field_map = {}
    for i, line in enumerate(lines):
        if not line or not any(c.strip() for c in line):
            continue
        field_map = _infer_headers(",".join(line))
        if field_map:
            header_idx = i
            break

    if header_idx is None:
        # 尝试直接解析（无表头情况）
        if len(lines) >= 2:
            field_map = {"dept_name": 0, "date_str": 1, "submission_hours": 2, "submission_count": 3}
            header_idx = 0
        else:
            warnings.warn(f"无法解析CSV表头: {path}")
            return records

    data_lines = lines[header_idx + 1:]

    # 检查必需字段
    required_fields = {"dept_name", "date_str", "submission_hours", "submission_count"}
    if not required_fields.issubset(field_map.keys()):
        missing = required_fields - set(field_map.keys())
        warnings.warn(f"CSV缺少必需字段: {missing}，尝试推断字段位置")
        # 使用位置推断
        if len(lines[header_idx]) >= 4:
            field_map = {"dept_name": 0, "date_str": 1, "submission_hours": 2, "submission_count": 3}

    skip_count = 0
    for line_idx, line in enumerate(data_lines):
        if not line or not any(c.strip() for c in line):
            continue

        try:
            dept_name = line[field_map["dept_name"]].strip()
            date_str = line[field_map["date_str"]].strip()
            hours_str = line[field_map["submission_hours"]].strip()
            count_str = line[field_map["submission_count"]].strip()

            # 跳过空值
            if not dept_name or not date_str:
                skip_count += 1
                continue

            # 解析日期
            parsed_date = _parse_date(date_str)
            if not parsed_date:
                skip_count += 1
                warnings.warn(f"行 {header_idx + line_idx + 2}: 日期格式无法解析: '{date_str}'")
                continue

            # 解析数值
            try:
                submission_hours = float(hours_str) if hours_str else 0.0
            except ValueError:
                skip_count += 1
                warnings.warn(f"行 {header_idx + line_idx + 2}: 提交时长解析失败: '{hours_str}'")
                continue

            try:
                submission_count = int(count_str) if count_str else 0
            except ValueError:
                skip_count += 1
                warnings.warn(f"行 {header_idx + line_idx + 2}: 提交量解析失败: '{count_str}'")
                continue

            records.append(SubmissionRecord(
                dept_name=dept_name,
                date_str=parsed_date,
                submission_hours=submission_hours,
                submission_count=submission_count,
            ))
        except IndexError:
            skip_count += 1
            warnings.warn(f"行 {header_idx + line_idx + 2}: 字段数量不足")
            continue

    if skip_count > 0:
        warnings.warn(f"共跳过 {skip_count} 条异常数据")

    return records
