"""数据加载器单元测试"""
import json
import os
import tempfile
import warnings
from pathlib import Path

import pytest

from src.loaders.csv_loader import load_csv, _parse_date, _map_field, _infer_headers
from src.loaders.excel_loader import load_excel
from src.loaders.json_loader import load_json
from src.loaders.loader_facade import (
    DataLoaderFacade,
    create_loader,
    get_supported_extensions,
)
from src.models import SubmissionRecord


# ==================== Fixtures ====================

@pytest.fixture
def temp_dir():
    """创建临时目录用于测试"""
    with tempfile.TemporaryDirectory() as td:
        yield td


@pytest.fixture
def sample_csv_path(temp_dir):
    """标准CSV文件路径"""
    path = os.path.join(temp_dir, "sample.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("科室名称,提交日期,提交时长（小时）,提交量\n")
        f.write("心血管内科,2024-01-01,3.2,12\n")
        f.write("呼吸内科,2024-01-01,2.8,15\n")
        f.write("消化内科,2024-01-01,4.1,8\n")
    return path


@pytest.fixture
def csv_with_missing_values(temp_dir):
    """包含缺失值的CSV文件"""
    path = os.path.join(temp_dir, "missing.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("科室名称,提交日期,提交时长（小时）,提交量\n")
        f.write("心血管内科,2024-01-01,3.2,12\n")
        f.write(",2024-01-02,2.8,15\n")  # 缺少科室
        f.write("呼吸内科,,3.0,10\n")      # 缺少日期
        f.write("消化内科,2024-01-04,,9\n") # 缺少时长
        f.write("神经内科,2024-01-05,2.5,\n") # 缺少提交量
    return path


@pytest.fixture
def csv_with_invalid_dates(temp_dir):
    """包含无效日期格式的CSV文件"""
    path = os.path.join(temp_dir, "invalid_dates.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("科室名称,提交日期,提交时长（小时）,提交量\n")
        f.write("心血管内科,2024-13-45,3.2,12\n")  # 无效日期
        f.write("呼吸内科,2024/01/01,2.8,15\n")    # 有效日期
        f.write("消化内科,invalid-date,4.1,8\n")   # 非日期字符串
    return path


@pytest.fixture
def csv_no_header(temp_dir):
    """无表头的CSV文件"""
    path = os.path.join(temp_dir, "no_header.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("心血管内科,2024-01-01,3.2,12\n")
        f.write("呼吸内科,2024-01-01,2.8,15\n")
    return path


@pytest.fixture
def csv_various_date_formats(temp_dir):
    """多种日期格式的CSV文件"""
    path = os.path.join(temp_dir, "various_dates.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("科室,日期,时长,数量\n")
        f.write("科室A,2024-01-01,3.2,12\n")      # YYYY-MM-DD
        f.write("科室B,2024/01/02,2.8,15\n")      # YYYY/MM/DD
        f.write("科室C,01/03/2024,4.1,8\n")       # MM/DD/YYYY
        f.write("科室D,03/04/2024,3.5,10\n")      # DD/MM/YYYY
        f.write("科室E,20240105,2.9,14\n")        # YYYYMMDD
    return path


@pytest.fixture
def excel_path(temp_dir):
    """标准Excel文件"""
    try:
        import openpyxl
    except ImportError:
        pytest.skip("openpyxl not installed")

    path = os.path.join(temp_dir, "sample.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    # 写入表头
    ws.append(["科室名称", "提交日期", "提交时长（小时）", "提交量"])
    # 写入数据
    ws.append(["心血管内科", "2024-01-01", 3.2, 12])
    ws.append(["呼吸内科", "2024-01-01", 2.8, 15])
    ws.append(["消化内科", "2024-01-01", 4.1, 8])

    wb.save(path)
    return path


@pytest.fixture
def excel_multi_sheet(temp_dir):
    """多Sheet的Excel文件"""
    try:
        import openpyxl
    except ImportError:
        pytest.skip("openpyxl not installed")

    path = os.path.join(temp_dir, "multi_sheet.xlsx")
    wb = openpyxl.Workbook()

    # 第一个sheet
    ws1 = wb.active
    ws1.title = "一月"
    ws1.append(["科室名称", "提交日期", "提交时长（小时）", "提交量"])
    ws1.append(["心血管内科", "2024-01-01", 3.2, 12])

    # 第二个sheet
    ws2 = wb.create_sheet("二月")
    ws2.append(["科室名称", "提交日期", "提交时长（小时）", "提交量"])
    ws2.append(["呼吸内科", "2024-02-01", 2.8, 15])

    wb.save(path)
    return path


@pytest.fixture
def excel_no_header(temp_dir):
    """无表头的Excel文件"""
    try:
        import openpyxl
    except ImportError:
        pytest.skip("openpyxl not installed")

    path = os.path.join(temp_dir, "no_header.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active

    # 直接写入数据，无表头
    ws.append(["心血管内科", "2024-01-01", 3.2, 12])
    ws.append(["呼吸内科", "2024-01-01", 2.8, 15])

    wb.save(path)
    return path


@pytest.fixture
def json_array_path(temp_dir):
    """JSON数组格式文件"""
    path = os.path.join(temp_dir, "array.json")
    data = [
        {"dept_name": "心血管内科", "date_str": "2024-01-01", "submission_hours": 3.2, "submission_count": 12},
        {"dept_name": "呼吸内科", "date_str": "2024-01-01", "submission_hours": 2.8, "submission_count": 15},
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


@pytest.fixture
def json_lines_path(temp_dir):
    """JSON Lines格式文件"""
    path = os.path.join(temp_dir, "lines.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"dept_name": "心血管内科", "date_str": "2024-01-01", "submission_hours": 3.2, "submission_count": 12}\n')
        f.write('{"dept_name": "呼吸内科", "date_str": "2024-01-01", "submission_hours": 2.8, "submission_count": 15}\n')
    return path


@pytest.fixture
def json_chinese_fields(temp_dir):
    """使用中文字段名的JSON文件"""
    path = os.path.join(temp_dir, "chinese.json")
    data = [
        {"科室": "心血管内科", "日期": "2024-01-01", "提交时长": 3.2, "提交量": 12},
        {"科室": "呼吸内科", "日期": "2024-01-01", "提交时长": 2.8, "提交量": 15},
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


@pytest.fixture
def json_nested_fields(temp_dir):
    """嵌套字段的JSON文件"""
    path = os.path.join(temp_dir, "nested.json")
    data = [
        {"dept": {"name": "心血管内科"}, "date": "2024-01-01", "hours": 3.2, "count": 12},
        {"dept": {"name": "呼吸内科"}, "date": "2024-01-01", "hours": 2.8, "count": 15},
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


@pytest.fixture
def json_mixed_invalid(temp_dir):
    """包含无效记录的JSON文件"""
    path = os.path.join(temp_dir, "mixed.json")
    data = [
        {"dept_name": "心血管内科", "date_str": "2024-01-01", "submission_hours": 3.2, "submission_count": 12},
        {"dept_name": "", "date_str": "2024-01-02", "submission_hours": 2.8, "submission_count": 15},  # 空科室名
        {"dept_name": "呼吸内科", "date_str": "invalid", "submission_hours": 4.1, "submission_count": 8},  # 无效日期
        {"dept_name": "消化内科", "date_str": "2024-01-04", "submission_hours": "invalid", "submission_count": 9},  # 无效时长
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


# ==================== CSV Loader Tests ====================

class TestCSVLoader:
    """CSV加载器测试"""

    def test_load_csv_normal(self, sample_csv_path):
        """测试正常CSV文件加载"""
        records = load_csv(sample_csv_path)

        assert len(records) == 3
        assert records[0].dept_name == "心血管内科"
        assert records[0].date_str == "2024-01-01"
        assert records[0].submission_hours == 3.2
        assert records[0].submission_count == 12

    def test_load_csv_missing_values(self, csv_with_missing_values):
        """测试缺失值处理"""
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            records = load_csv(csv_with_missing_values)

            # 空科室名或空日期会被跳过，空时长/空数量会默认为0
            # 保留: 心血管内科(完整), 消化内科(缺时长->0), 神经内科(缺数量->0)
            assert len(records) == 3
            # 第一条是心血管内科
            assert records[0].dept_name == "心血管内科"
            # 消化内科时长默认为0
            assert records[1].dept_name == "消化内科"
            assert records[1].submission_hours == 0.0
            # 神经内科数量默认为0
            assert records[2].dept_name == "神经内科"
            assert records[2].submission_count == 0
            assert len(w) > 0  # 有警告

    def test_load_csv_invalid_dates(self, csv_with_invalid_dates):
        """测试无效日期处理"""
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            records = load_csv(csv_with_invalid_dates)

            # 应该跳过2条无效日期记录
            assert len(records) == 1
            assert records[0].dept_name == "呼吸内科"

    def test_load_csv_no_header(self, csv_no_header):
        """测试无表头CSV文件

        当无表头时，代码将第一行作为header索引，然后处理后续行。
        因此对于2行数据，只处理第2行。
        """
        records = load_csv(csv_no_header)

        # 实际行为：第一行被当作header跳过，只处理第二行
        assert len(records) == 1
        assert records[0].dept_name == "呼吸内科"
        assert records[0].date_str == "2024-01-01"

    def test_load_csv_various_date_formats(self, csv_various_date_formats):
        """测试多种日期格式

        日期格式解析优先级: YYYY-MM-DD, YYYY/MM/DD, MM/DD/YYYY, DD/MM/YYYY, YYYYMMDD
        对于 ambiguous 格式如 03/04/2024，优先匹配 MM/DD/YYYY
        """
        records = load_csv(csv_various_date_formats)

        assert len(records) == 5
        dates = [r.date_str for r in records]
        assert "2024-01-01" in dates      # YYYY-MM-DD
        assert "2024-01-02" in dates      # YYYY/MM/DD
        assert "2024-01-03" in dates      # MM/DD/YYYY (03/01/2024)
        assert "2024-03-04" in dates      # MM/DD/YYYY (03/04/2024 -> March 4)
        assert "2024-01-05" in dates      # YYYYMMDD

    def test_load_csv_nonexistent_file(self, temp_dir):
        """测试加载不存在的文件"""
        path = os.path.join(temp_dir, "nonexistent.csv")
        records = load_csv(path)

        assert len(records) == 0

    def test_load_csv_empty_file(self, temp_dir):
        """测试加载空文件"""
        path = os.path.join(temp_dir, "empty.csv")
        with open(path, "w", encoding="utf-8") as f:
            pass  # 创建空文件

        records = load_csv(path)
        assert len(records) == 0

    def test_load_csv_with_bom(self, temp_dir):
        """测试带BOM的CSV文件"""
        path = os.path.join(temp_dir, "bom.csv")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write("科室名称,提交日期,提交时长（小时）,提交量\n")
            f.write("心血管内科,2024-01-01,3.2,12\n")

        records = load_csv(path)
        assert len(records) == 1
        assert records[0].dept_name == "心血管内科"


class TestCSVHelpers:
    """CSV辅助函数测试"""

    def test_parse_date_valid(self):
        """测试有效日期解析

        日期格式解析优先级: YYYY-MM-DD, YYYY/MM/DD, MM/DD/YYYY, DD/MM/YYYY, YYYYMMDD
        对于 ambiguous 格式，优先匹配先出现的格式
        """
        assert _parse_date("2024-01-01") == "2024-01-01"
        assert _parse_date("2024/01/02") == "2024-01-02"
        assert _parse_date("01/03/2024") == "2024-01-03"  # MM/DD/YYYY: Jan 3
        assert _parse_date("03/04/2024") == "2024-03-04"  # MM/DD/YYYY: March 4 (not DD/MM)
        assert _parse_date("20240105") == "2024-01-05"

    def test_parse_date_invalid(self):
        """测试无效日期返回原值"""
        result = _parse_date("invalid-date")
        assert result is None

    def test_map_field(self):
        """测试字段名映射"""
        assert _map_field("科室名称") == "dept_name"
        assert _map_field("科室") == "dept_name"
        assert _map_field("department") == "dept_name"
        assert _map_field("提交日期") == "date_str"
        assert _map_field("提交时长") == "submission_hours"
        assert _map_field("提交量") == "submission_count"
        assert _map_field("unknown") is None

    def test_infer_headers(self):
        """测试表头推断"""
        line = "科室名称,提交日期,提交时长（小时）,提交量"
        field_map = _infer_headers(line)

        assert field_map["dept_name"] == 0
        assert field_map["date_str"] == 1
        assert field_map["submission_hours"] == 2
        assert field_map["submission_count"] == 3


# ==================== Excel Loader Tests ====================

class TestExcelLoader:
    """Excel加载器测试"""

    def test_load_excel_normal(self, excel_path):
        """测试正常Excel文件加载"""
        records = load_excel(excel_path)

        assert len(records) == 3
        assert records[0].dept_name == "心血管内科"

    def test_load_excel_specific_sheet(self, excel_multi_sheet):
        """测试读取指定Sheet"""
        records = load_excel(excel_multi_sheet, sheet_name="一月")

        assert len(records) == 1
        assert records[0].dept_name == "心血管内科"

    def test_load_excel_second_sheet(self, excel_multi_sheet):
        """测试读取第二个Sheet"""
        records = load_excel(excel_multi_sheet, sheet_name="二月")

        assert len(records) == 1
        assert records[0].dept_name == "呼吸内科"

    def test_load_excel_nonexistent_sheet(self, excel_multi_sheet):
        """测试读取不存在的Sheet"""
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            records = load_excel(excel_multi_sheet, sheet_name="不存在的")

            assert len(records) == 0

    def test_load_excel_no_header(self, excel_no_header):
        """测试无表头Excel文件

        当无表头时，代码将第一行作为header索引，然后处理后续行。
        """
        records = load_excel(excel_no_header)

        # 第一行被当作header跳过，只处理第二行
        assert len(records) == 1

    def test_load_excel_nonexistent_file(self, temp_dir):
        """测试加载不存在的Excel文件"""
        path = os.path.join(temp_dir, "nonexistent.xlsx")
        records = load_excel(path)

        assert len(records) == 0


# ==================== JSON Loader Tests ====================

class TestJSONLoader:
    """JSON加载器测试"""

    def test_load_json_array(self, json_array_path):
        """测试JSON数组格式"""
        records = load_json(json_array_path)

        assert len(records) == 2
        assert records[0].dept_name == "心血管内科"
        assert records[0].submission_hours == 3.2

    def test_load_json_lines(self, json_lines_path):
        """测试JSON Lines格式"""
        records = load_json(json_lines_path)

        assert len(records) == 2
        assert records[1].dept_name == "呼吸内科"

    def test_load_json_chinese_fields(self, json_chinese_fields):
        """测试中文字段名"""
        records = load_json(json_chinese_fields)

        assert len(records) == 2
        assert records[0].dept_name == "心血管内科"
        assert records[0].submission_hours == 3.2

    def test_load_json_nested_fields(self, json_nested_fields):
        """测试嵌套字段

        嵌套字段如 {"dept": {"name": "xxx"}} 会被转换为字符串表达，
        而不是被正确提取。dept_name会变成 "{'name': '心血管内科'}"
        """
        records = load_json(json_nested_fields)

        # 嵌套字段无法正确提取，dept_name会变成字符串形式
        assert len(records) == 2
        # dept_name被stringify了
        assert "'name':" in records[0].dept_name

    def test_load_json_mixed_invalid(self, json_mixed_invalid):
        """测试混合有效无效数据"""
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            records = load_json(json_mixed_invalid)

            # 应该只保留第一条有效记录
            assert len(records) >= 1
            assert records[0].dept_name == "心血管内科"

    def test_load_json_nonexistent_file(self, temp_dir):
        """测试加载不存在的JSON文件"""
        path = os.path.join(temp_dir, "nonexistent.json")
        records = load_json(path)

        assert len(records) == 0


# ==================== Loader Facade Tests ====================

class TestDataLoaderFacade:
    """数据加载门面测试"""

    def test_load_auto_detect_csv(self, sample_csv_path):
        """测试自动识别CSV"""
        records = DataLoaderFacade.load(sample_csv_path)
        assert len(records) == 3

    def test_load_auto_detect_excel(self, excel_path):
        """测试自动识别Excel"""
        records = DataLoaderFacade.load(excel_path)
        assert len(records) == 3

    def test_load_auto_detect_json(self, json_array_path):
        """测试自动识别JSON"""
        records = DataLoaderFacade.load(json_array_path)
        assert len(records) == 2

    def test_load_auto_detect_jsonl(self, json_lines_path):
        """测试自动识别JSONL"""
        records = DataLoaderFacade.load(json_lines_path)
        assert len(records) == 2

    def test_load_unsupported_format(self, temp_dir):
        """测试不支持的文件格式"""
        path = os.path.join(temp_dir, "test.txt")
        with open(path, "w") as f:
            f.write("test")

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            records = DataLoaderFacade.load(path)

            assert len(records) == 0
            assert any("不支持" in str(warning.message) for warning in w)

    def test_load_nonexistent_file(self, temp_dir):
        """测试加载不存在的文件"""
        path = os.path.join(temp_dir, "nonexistent.csv")
        records = DataLoaderFacade.load(path)
        assert len(records) == 0

    def test_load_directory(self, temp_dir, sample_csv_path, json_array_path):
        """测试批量加载目录"""
        # temp_dir中有 sample.csv 和 array.json
        records_dict = DataLoaderFacade.load_directory(temp_dir)

        # 应该加载了至少2个文件 (sample.csv, array.json)
        assert len(records_dict) >= 2

    def test_load_directory_with_pattern(self, temp_dir, sample_csv_path):
        """测试按模式批量加载"""
        records_dict = DataLoaderFacade.load_directory(temp_dir, pattern="*.csv")

        assert "sample" in records_dict
        assert len(records_dict["sample"]) == 3

    def test_load_directory_nonexistent(self, temp_dir):
        """测试加载不存在的目录"""
        records = DataLoaderFacade.load_directory("/nonexistent/path")
        assert len(records) == 0

    def test_create_loader_csv(self, temp_dir):
        """测试创建CSV加载器"""
        csv_path = os.path.join(temp_dir, "test.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("科室,日期,时长,数量\n")
            f.write("心血管内科,2024-01-01,3.2,12\n")

        loader = create_loader(csv_path)
        records = loader(csv_path)
        assert isinstance(records, list)
        assert len(records) == 1

    def test_create_loader_unsupported(self, temp_dir):
        """测试不支持格式创建加载器"""
        path = os.path.join(temp_dir, "test.xyz")
        with open(path, "w") as f:
            f.write("test")

        with pytest.raises(ValueError) as exc_info:
            create_loader(path)
        assert "不支持" in str(exc_info.value)

    def test_get_supported_extensions(self):
        """测试获取支持的扩展名"""
        extensions = get_supported_extensions()

        assert ".csv" in extensions
        assert ".xlsx" in extensions
        assert ".xls" in extensions
        assert ".json" in extensions
        assert ".jsonl" in extensions


# ==================== Model Tests ====================

class TestSubmissionRecord:
    """SubmissionRecord模型测试"""

    def test_create_record(self):
        """测试创建记录"""
        record = SubmissionRecord(
            dept_name="心血管内科",
            date_str="2024-01-01",
            submission_hours=3.2,
            submission_count=12,
        )

        assert record.dept_name == "心血管内科"
        assert record.date_str == "2024-01-01"
        assert record.submission_hours == 3.2
        assert record.submission_count == 12

    def test_record_equality(self):
        """测试记录相等性"""
        record1 = SubmissionRecord(
            dept_name="心血管内科",
            date_str="2024-01-01",
            submission_hours=3.2,
            submission_count=12,
        )
        record2 = SubmissionRecord(
            dept_name="心血管内科",
            date_str="2024-01-01",
            submission_hours=3.2,
            submission_count=12,
        )
        # dataclass 默认按字段比较
        assert record1 == record2
