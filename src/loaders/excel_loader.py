"""Excel数据加载器模块"""
import warnings
from typing import List, Optional
from pathlib import Path

from .csv_loader import _map_field, _infer_headers, _parse_date
from ..models import SubmissionRecord


def load_excel(path: str, sheet_name: str = None) -> List[SubmissionRecord]:
    """
    从Excel文件加载病案提交记录

    Args:
        path: Excel文件路径
        sheet_name: 工作表名称，默认读取第一个工作表

    Returns:
        SubmissionRecord 列表
    """
    records = []
    path_obj = Path(path)

    if not path_obj.exists():
        warnings.warn(f"文件不存在: {path}")
        return records

    try:
        import openpyxl
    except ImportError:
        warnings.warn("openpyxl 未安装，无法加载Excel文件")
        return records

    try:
        if sheet_name:
            wb = openpyxl.load_workbook(path, data_only=True)
            if sheet_name not in wb.sheetnames:
                warnings.warn(f"工作表 '{sheet_name}' 不存在，可用: {wb.sheetnames}")
                return records
            ws = wb[sheet_name]
        else:
            wb = openpyxl.load_workbook(path, data_only=True)
            ws = wb.active
    except Exception as e:
        warnings.warn(f"无法打开Excel文件: {e}")
        return records

    # 转换为行数据列表
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        warnings.warn(f"Excel文件为空: {path}")
        return records

    # 跳过空行，查找表头行
    header_idx = None
    field_map = {}
    for i, row in enumerate(rows):
        if not row or not any(c is not None and str(c).strip() for c in row):
            continue
        # 将行转换为逗号分隔的字符串以复用csv推断逻辑
        first_line = ",".join(str(c) if c is not None else "" for c in row)
        field_map = _infer_headers(first_line)
        if field_map:
            header_idx = i
            break

    if header_idx is None:
        # 尝试直接解析（无表头情况）
        if len(rows) >= 2:
            field_map = {"dept_name": 0, "date_str": 1, "submission_hours": 2, "submission_count": 3}
            header_idx = 0
        else:
            warnings.warn(f"无法解析Excel表头: {path}")
            return records

    data_rows = rows[header_idx + 1:]

    # 检查必需字段
    required_fields = {"dept_name", "date_str", "submission_hours", "submission_count"}
    if not required_fields.issubset(field_map.keys()):
        missing = required_fields - set(field_map.keys())
        warnings.warn(f"Excel缺少必需字段: {missing}，尝试推断字段位置")
        if len(rows[header_idx]) >= 4:
            field_map = {"dept_name": 0, "date_str": 1, "submission_hours": 2, "submission_count": 3}

    skip_count = 0
    for line_idx, row in enumerate(data_rows):
        if not row or not any(c is not None and str(c).strip() for c in row):
            continue

        try:
            dept_name = str(row[field_map["dept_name"]]).strip() if row[field_map["dept_name"]] is not None else ""
            date_str = str(row[field_map["date_str"]]).strip() if row[field_map["date_str"]] is not None else ""
            hours_str = str(row[field_map["submission_hours"]]).strip() if row[field_map["submission_hours"]] is not None else ""
            count_str = str(row[field_map["submission_count"]]).strip() if row[field_map["submission_count"]] is not None else ""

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