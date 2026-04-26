"""报告导出单元测试"""
import csv
import json
import os
import tempfile
from pathlib import Path

import pytest

from src.alarms.generator import AlarmGenerator
from src.alarms.filters import filter_alarms, sort_alarms
from src.reports.csv_exporter import export_alarms_csv, export_chart_data_csv
from src.reports.json_exporter import export_results_json
from src.models import Alarm, ControlChartResult, DeptBaseline


# ==================== Fixtures ====================

@pytest.fixture
def temp_dir():
    """创建临时目录用于测试"""
    with tempfile.TemporaryDirectory() as td:
        yield td


@pytest.fixture
def sample_alarms():
    """样例告警列表"""
    return [
        Alarm(
            dept_name="心血管内科",
            alarm_level="CRITICAL",
            description="科室「心血管内科」提交节奏三（共3天），持续表现严重偏离控制限（均值超出上限）",
            start_date="2024-01-01",
            duration_days=3,
            drift_types=["XBAR_ABOVE_UCL"],
            suggestion="该科室近期提交时长均值持续偏高，建议核查是否存在集中填报、批量补录或系统延迟等问题"
        ),
        Alarm(
            dept_name="呼吸内科",
            alarm_level="WARN",
            description="科室「呼吸内科」提交节奏二（共2天），持续表现轻度偏离控制限（均值的连续上升趋势）",
            start_date="2024-01-05",
            duration_days=2,
            drift_types=["TREND_UP"],
            suggestion="该科室提交时长呈持续上升趋势，建议关注填报节奏变化，排查人员变动或流程异常"
        ),
        Alarm(
            dept_name="消化内科",
            alarm_level="CRITICAL",
            description="科室「消化内科」提交节奏一（共1天），持续表现明显偏离控制限（离散度超出上限）",
            start_date="2024-01-03",
            duration_days=1,
            drift_types=["S_ABOVE_UCL"],
            suggestion="该科室提交节奏离散程度异常增大，建议核查是否有多人同时操作、提交规则是否有变化"
        ),
    ]


@pytest.fixture
def sample_chart_data():
    """样例控制图数据"""
    return {
        "心血管内科": [
            {
                "date_str": "2024-01-01",
                "xbar": 3.2,
                "ucl_xbar": 4.5,
                "lcl_xbar": 1.5,
                "s_value": 0.5,
                "ucl_s": 1.2,
                "lcl_s": 0.2,
                "is_drift": False,
                "drift_type": "NORMAL"
            },
            {
                "date_str": "2024-01-02",
                "xbar": 4.8,
                "ucl_xbar": 4.5,
                "lcl_xbar": 1.5,
                "s_value": 0.6,
                "ucl_s": 1.2,
                "lcl_s": 0.2,
                "is_drift": True,
                "drift_type": "XBAR_ABOVE_UCL"
            },
            {
                "date_str": "2024-01-03",
                "xbar": 5.0,
                "ucl_xbar": 4.5,
                "lcl_xbar": 1.5,
                "s_value": 0.7,
                "ucl_s": 1.2,
                "lcl_s": 0.2,
                "is_drift": True,
                "drift_type": "XBAR_ABOVE_UCL"
            },
        ],
        "呼吸内科": [
            {
                "date_str": "2024-01-01",
                "xbar": 3.0,
                "ucl_xbar": 4.5,
                "lcl_xbar": 1.5,
                "s_value": 0.4,
                "ucl_s": 1.2,
                "lcl_s": 0.2,
                "is_drift": False,
                "drift_type": "NORMAL"
            },
            {
                "date_str": "2024-01-02",
                "xbar": 3.3,
                "ucl_xbar": 4.5,
                "lcl_xbar": 1.5,
                "s_value": 0.5,
                "ucl_s": 1.2,
                "lcl_s": 0.2,
                "is_drift": True,
                "drift_type": "TREND_UP"
            },
        ]
    }


@pytest.fixture
def sample_detection_results():
    """样例SPC检测结果"""
    baseline = DeptBaseline(
        dept_name="心血管内科",
        xbar=3.0,
        s_value=0.5,
        ucl_xbar=4.5,
        lcl_xbar=1.5,
        ucl_s=1.2,
        lcl_s=0.2,
        sample_count=30
    )

    return {
        "心血管内科": [
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-01",
                xbar=3.2, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=False,
                drift_type="NORMAL",
                anomaly_points=[]
            ),
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-02",
                xbar=4.8, s_value=0.6,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[1]
            ),
        ]
    }, {"心血管内科": baseline}


@pytest.fixture
def sample_baselines():
    """样例基线数据"""
    return {
        "心血管内科": DeptBaseline(
            dept_name="心血管内科",
            xbar=3.0,
            s_value=0.5,
            ucl_xbar=4.5,
            lcl_xbar=1.5,
            ucl_s=1.2,
            lcl_s=0.2,
            sample_count=30
        ),
        "呼吸内科": DeptBaseline(
            dept_name="呼吸内科",
            xbar=2.8,
            s_value=0.4,
            ucl_xbar=4.0,
            lcl_xbar=1.6,
            ucl_s=1.0,
            lcl_s=0.2,
            sample_count=30
        ),
    }


# ==================== CSV Exporter Tests ====================

class TestAlarmsCSVExporter:
    """告警CSV导出测试"""

    def test_export_alarms_csv_basic(self, temp_dir, sample_alarms):
        """测试基本CSV导出"""
        output_path = os.path.join(temp_dir, "alarms.csv")
        export_alarms_csv(sample_alarms, output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 3
        # 检查表头
        assert "科室" in reader.fieldnames
        assert "日期" in reader.fieldnames
        assert "告警级别" in reader.fieldnames
        assert "描述" in reader.fieldnames
        assert "持续天数" in reader.fieldnames
        assert "建议操作" in reader.fieldnames

    def test_export_alarms_csv_content(self, temp_dir, sample_alarms):
        """测试CSV内容正确性"""
        output_path = os.path.join(temp_dir, "alarms.csv")
        export_alarms_csv(sample_alarms, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 第一条是心血管内科CRITICAL
        assert rows[0]["科室"] == "心血管内科"
        assert rows[0]["告警级别"] == "CRITICAL"
        assert rows[0]["持续天数"] == "3"

        # 第三条是消化内科CRITICAL
        assert rows[2]["科室"] == "消化内科"

    def test_export_alarms_csv_unicode(self, temp_dir, sample_alarms):
        """测试中文Unicode处理"""
        output_path = os.path.join(temp_dir, "alarms.csv")
        export_alarms_csv(sample_alarms, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            content = f.read()

        # 应该包含中文字符
        assert "心血管内科" in content
        assert "呼吸内科" in content
        assert "消化内科" in content

    def test_export_alarms_csv_empty(self, temp_dir):
        """测试空告警列表导出"""
        output_path = os.path.join(temp_dir, "empty.csv")
        export_alarms_csv([], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 空列表只导出表头
        assert len(rows) == 0
        assert "科室" in reader.fieldnames

    def test_export_alarms_csv_creates_parent_dir(self, temp_dir, sample_alarms):
        """测试自动创建父目录"""
        output_path = os.path.join(temp_dir, "subdir", "alarms.csv")
        export_alarms_csv(sample_alarms, output_path)

        assert os.path.exists(output_path)


class TestChartDataCSVExporter:
    """控制图数据CSV导出测试"""

    def test_export_chart_data_csv_basic(self, temp_dir, sample_chart_data):
        """测试基本控制图数据导出"""
        output_path = os.path.join(temp_dir, "chart_data.csv")
        export_chart_data_csv(sample_chart_data, output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 心血管内科3条 + 呼吸内科2条 = 5条
        assert len(rows) == 5

        # 检查表头
        assert "科室" in reader.fieldnames
        assert "日期" in reader.fieldnames
        assert "提交时长均值" in reader.fieldnames
        assert "X-bar_UCL" in reader.fieldnames
        assert "X-bar_LCL" in reader.fieldnames
        assert "标准差" in reader.fieldnames
        assert "S_UCL" in reader.fieldnames
        assert "S_LCL" in reader.fieldnames
        assert "是否异常" in reader.fieldnames

    def test_export_chart_data_csv_values(self, temp_dir, sample_chart_data):
        """测试控制图数据数值格式"""
        output_path = os.path.join(temp_dir, "chart_data.csv")
        export_chart_data_csv(sample_chart_data, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 第一条是心血管内科正常点
        row = rows[0]
        assert row["科室"] == "心血管内科"
        assert row["日期"] == "2024-01-01"
        assert row["是否异常"] == "否"

        # 第二条是心血管内科异常点
        row = rows[1]
        assert row["科室"] == "心血管内科"
        assert row["是否异常"] == "是"

    def test_export_chart_data_csv_decimal_format(self, temp_dir, sample_chart_data):
        """测试数值格式（无科学计数法）"""
        output_path = os.path.join(temp_dir, "chart_data.csv")
        export_chart_data_csv(sample_chart_data, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            content = f.read()

        # 数值应该使用固定格式，不应有科学计数法
        assert "e+" not in content.lower()
        assert "e-" not in content.lower()

    def test_export_chart_data_csv_empty(self, temp_dir):
        """测试空控制图数据导出"""
        output_path = os.path.join(temp_dir, "empty_chart.csv")
        export_chart_data_csv({}, output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 0

    def test_export_chart_data_csv_missing_fields(self, temp_dir):
        """测试缺失字段的处理"""
        chart_data = {
            "测试科室": [
                {
                    "date_str": "2024-01-01",
                    # 缺失其他字段
                }
            ]
        }
        output_path = os.path.join(temp_dir, "partial_chart.csv")
        export_chart_data_csv(chart_data, output_path)

        assert os.path.exists(output_path)


# ==================== JSON Exporter Tests ====================

class TestJSONExporter:
    """JSON导出测试"""

    def test_export_results_json_basic(self, temp_dir, sample_detection_results, sample_baselines):
        """测试基本JSON导出"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "results.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 检查顶层结构
        assert "metadata" in data
        assert "baselines" in data
        assert "detection_results" in data
        assert "alarms" in data

    def test_export_results_json_metadata(self, temp_dir, sample_detection_results, sample_baselines):
        """测试元数据内容"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "metadata.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        metadata = data["metadata"]
        assert metadata["total_departments"] == 1  # 只有心血管内科
        assert metadata["total_alarms"] == len(alarms)
        assert metadata["critical_alarms"] + metadata["warn_alarms"] == len(alarms)

    def test_export_results_json_baselines(self, temp_dir, sample_detection_results, sample_baselines):
        """测试基线数据序列化"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "baselines.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        baselines_data = data["baselines"]
        assert "心血管内科" in baselines_data
        assert baselines_data["心血管内科"]["dept_name"] == "心血管内科"
        assert baselines_data["心血管内科"]["xbar"] == 3.0
        assert baselines_data["心血管内科"]["ucl_xbar"] == 4.5
        assert baselines_data["心血管内科"]["lcl_xbar"] == 1.5

    def test_export_results_json_detection_results(self, temp_dir, sample_detection_results, sample_baselines):
        """测试检测结果序列化"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "detection.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        detection_data = data["detection_results"]
        assert "心血管内科" in detection_data
        assert len(detection_data["心血管内科"]) == 2

        # 检查第一条（正常）
        result1 = detection_data["心血管内科"][0]
        assert result1["is_drift"] is False
        assert result1["drift_type"] == "NORMAL"

        # 检查第二条（异常）
        result2 = detection_data["心血管内科"][1]
        assert result2["is_drift"] is True
        assert result2["drift_type"] == "XBAR_ABOVE_UCL"

    def test_export_results_json_alarms(self, temp_dir, sample_detection_results, sample_baselines):
        """测试告警序列化"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "alarms.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        alarms_data = data["alarms"]
        for alarm_data in alarms_data:
            assert "dept_name" in alarm_data
            assert "alarm_level" in alarm_data
            assert "description" in alarm_data
            assert "start_date" in alarm_data
            assert "duration_days" in alarm_data
            assert "drift_types" in alarm_data
            assert "suggestion" in alarm_data

    def test_export_results_json_without_baselines(self, temp_dir, sample_detection_results):
        """测试不包含基线数据的导出"""
        results, _ = sample_detection_results
        output_path = os.path.join(temp_dir, "no_baselines.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, {})

        export_results_json(results, alarms, output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["baselines"] == {}

    def test_export_results_json_empty_alarms(self, temp_dir, sample_detection_results):
        """测试空告警列表导出"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "empty_alarms.json")

        export_results_json(results, [], output_path, baselines)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["metadata"]["total_alarms"] == 0
        assert data["alarms"] == []

    def test_export_results_json_empty_results(self, temp_dir):
        """测试空检测结果导出"""
        output_path = os.path.join(temp_dir, "empty_results.json")
        export_results_json({}, [], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["metadata"]["total_departments"] == 0
        assert data["detection_results"] == {}

    def test_export_results_json_float_precision(self, temp_dir, sample_detection_results, sample_baselines):
        """测试浮点数精度处理"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "precision.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 检查浮点数精度（保留6位小数）
        xbar = data["baselines"]["心血管内科"]["xbar"]
        assert isinstance(xbar, float)
        # 3.0 应该是 3.0
        assert xbar == 3.0

    def test_export_results_json_creates_parent_dir(self, temp_dir, sample_detection_results, sample_baselines):
        """测试自动创建父目录"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "subdir", "results.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        assert os.path.exists(output_path)

    def test_export_results_json_structure(self, temp_dir, sample_detection_results, sample_baselines):
        """测试JSON结构完整性"""
        results, baselines = sample_detection_results
        output_path = os.path.join(temp_dir, "structure.json")

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        export_results_json(results, alarms, output_path, baselines)

        with open(output_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 验证是有效的JSON
        data = json.loads(content)

        # 验证顶层字段完整
        assert set(data.keys()) == {"metadata", "baselines", "detection_results", "alarms"}

        # 验证metadata字段完整
        metadata_fields = {"total_departments", "total_alarms", "critical_alarms", "warn_alarms"}
        assert set(data["metadata"].keys()) == metadata_fields


# ==================== Integration Tests ====================

class TestExportIntegration:
    """导出功能集成测试"""

    def test_alarms_filter_and_export(self, temp_dir, sample_alarms):
        """测试过滤后导出"""
        # 只导出CRITICAL告警
        critical = filter_alarms(sample_alarms, min_level="CRITICAL")
        output_path = os.path.join(temp_dir, "critical.csv")
        export_alarms_csv(critical, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2  # 只有心血管内科和消化内科
        assert all(row["告警级别"] == "CRITICAL" for row in rows)

    def test_alarms_sort_and_export(self, temp_dir, sample_alarms):
        """测试排序后导出"""
        # 按天数降序
        sorted_alarms = sort_alarms(sample_alarms, by="days", ascending=False)
        output_path = os.path.join(temp_dir, "sorted.csv")
        export_alarms_csv(sorted_alarms, output_path)

        with open(output_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        days = [int(row["持续天数"]) for row in rows]
        assert days == sorted(days, reverse=True)

    def test_multiple_export_formats(self, temp_dir, sample_chart_data, sample_detection_results, sample_baselines):
        """测试多种格式导出"""
        results, baselines = sample_detection_results

        generator = AlarmGenerator()
        alarms = generator.generate_alarms(results, baselines)

        # 导出CSV
        csv_path = os.path.join(temp_dir, "alarms.csv")
        export_alarms_csv(alarms, csv_path)

        # 导出JSON
        json_path = os.path.join(temp_dir, "results.json")
        export_results_json(results, alarms, json_path, baselines)

        # 导出控制图数据CSV
        chart_csv_path = os.path.join(temp_dir, "chart_data.csv")
        export_chart_data_csv(sample_chart_data, chart_csv_path)

        # 验证所有文件都存在
        assert os.path.exists(csv_path)
        assert os.path.exists(json_path)
        assert os.path.exists(chart_csv_path)
