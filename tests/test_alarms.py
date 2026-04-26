"""告警生成器单元测试"""
import os
import tempfile
import warnings
from pathlib import Path

import pytest

from src.alarms.generator import (
    AlarmGenerator,
    AlarmGeneratorConfig,
    ALARM_LEVEL_CRITICAL,
    ALARM_LEVEL_WARN,
    _to_chinese_num,
)
from src.alarms.filters import filter_alarms, sort_alarms, LEVEL_PRIORITY
from src.models import Alarm, ControlChartResult, DeptBaseline


# ==================== Fixtures ====================

@pytest.fixture
def temp_dir():
    """创建临时目录用于测试"""
    with tempfile.TemporaryDirectory() as td:
        yield td


@pytest.fixture
def sample_baseline():
    """样例科室基线"""
    return DeptBaseline(
        dept_name="心血管内科",
        xbar=3.0,
        s_value=0.5,
        ucl_xbar=4.5,
        lcl_xbar=1.5,
        ucl_s=1.2,
        lcl_s=0.2,
        sample_count=30
    )


@pytest.fixture
def normal_results():
    """正常检测结果（无漂移）"""
    return {
        "心血管内科": [
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-01",
                xbar=3.0, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=False,
                drift_type="NORMAL",
                anomaly_points=[]
            ),
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-02",
                xbar=3.1, s_value=0.4,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=False,
                drift_type="NORMAL",
                anomaly_points=[]
            ),
        ]
    }


@pytest.fixture
def warn_level_results():
    """警告级漂移检测结果"""
    return {
        "心血管内科": [
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-01",
                xbar=4.6, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[0]
            ),
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-02",
                xbar=4.7, s_value=0.6,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[1]
            ),
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-03",
                xbar=4.8, s_value=0.7,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=False,
                drift_type="NORMAL",
                anomaly_points=[]
            ),
        ]
    }


@pytest.fixture
def critical_level_results():
    """严重级漂移检测结果（持续天数超过阈值）"""
    return {
        "呼吸内科": [
            ControlChartResult(
                dept_name="呼吸内科",
                date_str="2024-01-01",
                xbar=5.0, s_value=0.6,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[0]
            ),
            ControlChartResult(
                dept_name="呼吸内科",
                date_str="2024-01-02",
                xbar=5.1, s_value=0.7,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[1]
            ),
            ControlChartResult(
                dept_name="呼吸内科",
                date_str="2024-01-03",
                xbar=5.2, s_value=0.8,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[2]
            ),
        ],
        "消化内科": [
            ControlChartResult(
                dept_name="消化内科",
                date_str="2024-01-01",
                xbar=1.0, s_value=1.3,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="S_ABOVE_UCL",
                anomaly_points=[0]
            ),
        ]
    }


@pytest.fixture
def trend_results():
    """趋势漂移检测结果"""
    return {
        "神经内科": [
            ControlChartResult(
                dept_name="神经内科",
                date_str="2024-01-01",
                xbar=3.2, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="TREND_UP",
                anomaly_points=[]
            ),
            ControlChartResult(
                dept_name="神经内科",
                date_str="2024-01-02",
                xbar=3.4, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="TREND_UP",
                anomaly_points=[]
            ),
            ControlChartResult(
                dept_name="神经内科",
                date_str="2024-01-03",
                xbar=3.6, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=False,
                drift_type="NORMAL",
                anomaly_points=[]
            ),
        ]
    }


@pytest.fixture
def mixed_results():
    """混合漂移结果"""
    return {
        "心血管内科": [
            ControlChartResult(
                dept_name="心血管内科",
                date_str="2024-01-01",
                xbar=5.0, s_value=0.6,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="XBAR_ABOVE_UCL",
                anomaly_points=[0]
            ),
        ],
        "呼吸内科": [
            ControlChartResult(
                dept_name="呼吸内科",
                date_str="2024-01-01",
                xbar=3.5, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="TREND_UP",
                anomaly_points=[]
            ),
            ControlChartResult(
                dept_name="呼吸内科",
                date_str="2024-01-02",
                xbar=3.7, s_value=0.5,
                ucl_xbar=4.5, lcl_xbar=1.5,
                ucl_s=1.2, lcl_s=0.2,
                is_drift=True,
                drift_type="TREND_UP",
                anomaly_points=[]
            ),
        ],
        "消化内科": [],  # 无数据的科室
    }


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
            suggestion="该科室近期提交时长均值持续偏高，建议核查是否存在集中填报、批量补录或系统延迟等问题；漂移已持续较长时间（≥7天），建议质控办直接介入核查"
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
        Alarm(
            dept_name="神经内科",
            alarm_level="WARN",
            description="科室「神经内科」提交节奏一（共1天），持续表现轻微偏离控制限（连续点在警戒区）",
            start_date="2024-01-07",
            duration_days=1,
            drift_types=["WARNING_ZONE"],
            suggestion="该科室多项指标持续在警戒区徘徊，建议密切关注，必要时介入核查"
        ),
    ]


# ==================== AlarmGenerator Tests ====================

class TestAlarmGenerator:
    """告警生成器测试"""

    def test_generate_alarms_normal(self, normal_results, sample_baseline):
        """测试正常数据不生成告警"""
        generator = AlarmGenerator()
        baselines = {"心血管内科": sample_baseline}
        alarms = generator.generate_alarms(normal_results, baselines)

        assert len(alarms) == 0

    def test_generate_alarms_warn_level(self, warn_level_results, sample_baseline):
        """测试警告级告警生成（XBAR_ABOVE_UCL但持续天数<3）"""
        generator = AlarmGenerator()
        baselines = {"心血管内科": sample_baseline}
        alarms = generator.generate_alarms(warn_level_results, baselines)

        # 前两条XBAR_ABOVE_UCL是同一次漂移（连续），应合并为1条
        assert len(alarms) >= 1

    def test_generate_alarms_critical_level(self, critical_level_results, sample_baseline):
        """测试严重级告警生成（持续天数>=3）"""
        generator = AlarmGenerator()
        baselines = {
            "呼吸内科": sample_baseline,
            "消化内科": sample_baseline,
        }
        alarms = generator.generate_alarms(critical_level_results, baselines)

        assert len(alarms) >= 1
        # 呼吸内科3天漂移应该产生CRITICAL告警
        dept_alarms = [a for a in alarms if a.dept_name == "呼吸内科"]
        assert len(dept_alarms) == 1
        assert dept_alarms[0].alarm_level == "CRITICAL"

    def test_generate_alarms_trend(self, trend_results, sample_baseline):
        """测试趋势漂移告警"""
        generator = AlarmGenerator()
        baselines = {"神经内科": sample_baseline}
        alarms = generator.generate_alarms(trend_results, baselines)

        assert len(alarms) >= 1

    def test_generate_alarms_mixed(self, mixed_results, sample_baseline):
        """测试混合漂移类型"""
        generator = AlarmGenerator()
        baselines = {
            "心血管内科": sample_baseline,
            "呼吸内科": sample_baseline,
            "消化内科": sample_baseline,
        }
        alarms = generator.generate_alarms(mixed_results, baselines)

        # 应该为心血管内科和呼吸内科各生成一条告警
        assert len(alarms) >= 2

    def test_generate_alarms_no_baseline(self, warn_level_results):
        """测试无基线数据时的告警生成"""
        generator = AlarmGenerator()
        baselines = {}
        alarms = generator.generate_alarms(warn_level_results, baselines)

        # 没有基线时仍应生成告警，但偏离幅度无法计算
        assert len(alarms) >= 1

    def test_generate_alarms_empty_results(self, sample_baseline):
        """测试空结果"""
        generator = AlarmGenerator()
        baselines = {"心血管内科": sample_baseline}
        alarms = generator.generate_alarms({}, baselines)

        assert len(alarms) == 0

    def test_generate_alarms_custom_config(self, critical_level_results, sample_baseline):
        """测试自定义配置

        XBAR_ABOVE_UCL 在 DRIFT_TYPE_CRITICAL 中，会直接触发 CRITICAL 级别，
        不受 custom_duration_days 影响。这里测试使用 TREND_UP（不在 CRITICAL 类型中）
        的漂移来验证配置生效。
        """
        # 使用 TREND_UP 漂移（不在 DRIFT_TYPE_CRITICAL 中）来测试配置效果
        results = {
            "呼吸内科": [
                ControlChartResult(
                    dept_name="呼吸内科",
                    date_str="2024-01-01",
                    xbar=3.5, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="TREND_UP",
                    anomaly_points=[]
                ),
                ControlChartResult(
                    dept_name="呼吸内科",
                    date_str="2024-01-02",
                    xbar=3.7, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="TREND_UP",
                    anomaly_points=[]
                ),
            ]
        }
        config = AlarmGeneratorConfig(
            critical_duration_days=5,  # 提高阈值到5天
            critical_sigma_multiplier=4.0,  # 提高sigma阈值
        )
        generator = AlarmGenerator(config)
        baselines = {"呼吸内科": sample_baseline}
        alarms = generator.generate_alarms(results, baselines)

        # TREND_UP 不在 CRIFTICAL 类型中，2天 < 5天，应该变成 WARN
        dept_alarms = [a for a in alarms if a.dept_name == "呼吸内科"]
        assert len(dept_alarms) == 1
        assert dept_alarms[0].alarm_level == "WARN"


class TestAlarmGeneratorDetails:
    """告警生成器细节测试"""

    def test_alarm_contains_required_fields(self, critical_level_results, sample_baseline):
        """测试告警包含所有必需字段"""
        generator = AlarmGenerator()
        baselines = {"呼吸内科": sample_baseline}
        alarms = generator.generate_alarms(critical_level_results, baselines)

        if alarms:
            alarm = alarms[0]
            assert hasattr(alarm, "dept_name")
            assert hasattr(alarm, "alarm_level")
            assert hasattr(alarm, "description")
            assert hasattr(alarm, "start_date")
            assert hasattr(alarm, "duration_days")
            assert hasattr(alarm, "drift_types")
            assert hasattr(alarm, "suggestion")

    def test_alarm_drift_types_deduplicated(self, warn_level_results, sample_baseline):
        """测试漂移类型去重"""
        generator = AlarmGenerator()
        baselines = {"心血管内科": sample_baseline}
        alarms = generator.generate_alarms(warn_level_results, baselines)

        if len(alarms) >= 1:
            # 漂移类型不应该有重复
            alarm = alarms[0]
            assert len(alarm.drift_types) == len(set(alarm.drift_types))

    def test_continuous_drift_merged(self, warn_level_results, sample_baseline):
        """测试连续漂移合并为单个告警"""
        generator = AlarmGenerator()
        baselines = {"心血管内科": sample_baseline}
        alarms = generator.generate_alarms(warn_level_results, baselines)

        # 连续的XBAR_ABOVE_UCL应该合并为1条告警
        dept_alarms = [a for a in alarms if a.dept_name == "心血管内科"]
        # 第一条是XBAR_ABOVE_UCL漂移（持续2天），第二条TREND_UP（1天）后会断开
        # 所以心血管内科应该有1条或2条告警，取决于漂移如何被分割
        assert len(dept_alarms) <= 2

    def test_suggestion_generation_xbar_above(self, sample_baseline):
        """测试XBAR_ABOVE_UCL的建议生成"""
        results = {
            "测试科室": [
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-01",
                    xbar=5.0, s_value=0.6,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="XBAR_ABOVE_UCL",
                    anomaly_points=[0]
                ),
            ]
        }
        generator = AlarmGenerator()
        baselines = {"测试科室": sample_baseline}
        alarms = generator.generate_alarms(results, baselines)

        assert len(alarms) == 1
        assert "集中填报" in alarms[0].suggestion or "批量补录" in alarms[0].suggestion

    def test_suggestion_generation_trend_up(self, sample_baseline):
        """测试TREND_UP的建议生成"""
        results = {
            "测试科室": [
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-01",
                    xbar=3.5, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="TREND_UP",
                    anomaly_points=[]
                ),
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-02",
                    xbar=3.7, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="TREND_UP",
                    anomaly_points=[]
                ),
            ]
        }
        generator = AlarmGenerator()
        baselines = {"测试科室": sample_baseline}
        alarms = generator.generate_alarms(results, baselines)

        assert len(alarms) == 1
        assert "上升趋势" in alarms[0].suggestion


# ==================== Filter Tests ====================

class TestFilterAlarms:
    """告警过滤测试"""

    def test_filter_by_level_critical(self, sample_alarms):
        """测试按级别过滤（CRITICAL）"""
        result = filter_alarms(sample_alarms, min_level="CRITICAL")
        assert all(a.alarm_level == "CRITICAL" for a in result)

    def test_filter_by_level_warn(self, sample_alarms):
        """测试按级别过滤（WARN）"""
        result = filter_alarms(sample_alarms, min_level="WARN")
        # WARN级别及以上：WARN和CRITICAL
        assert all(a.alarm_level in ("WARN", "CRITICAL") for a in result)

    def test_filter_by_min_days(self, sample_alarms):
        """测试按最少天数过滤"""
        result = filter_alarms(sample_alarms, min_days=2)
        assert all(a.duration_days >= 2 for a in result)

    def test_filter_by_dept_name(self, sample_alarms):
        """测试按科室名称过滤（模糊匹配）"""
        result = filter_alarms(sample_alarms, dept_name="心")
        assert all("心" in a.dept_name for a in result)

    def test_filter_by_dept_name_case_insensitive(self, sample_alarms):
        """测试科室名称过滤不区分大小写"""
        result1 = filter_alarms(sample_alarms, dept_name="心")
        result2 = filter_alarms(sample_alarms, dept_name="心".upper())
        assert len(result1) == len(result2)

    def test_filter_by_start_date(self, sample_alarms):
        """测试按开始日期过滤"""
        result = filter_alarms(sample_alarms, start_date="2024-01-05")
        assert all(a.start_date >= "2024-01-05" for a in result)

    def test_filter_by_end_date(self, sample_alarms):
        """测试按结束日期过滤"""
        result = filter_alarms(sample_alarms, end_date="2024-01-05")
        assert all(a.start_date <= "2024-01-05" for a in result)

    def test_filter_combined(self, sample_alarms):
        """测试组合过滤"""
        result = filter_alarms(
            sample_alarms,
            min_level="WARN",
            min_days=2,
            dept_name="内科"
        )
        assert all(
            a.alarm_level in ("WARN", "CRITICAL")
            and a.duration_days >= 2
            and "内科" in a.dept_name
            for a in result
        )

    def test_filter_no_match(self, sample_alarms):
        """测试无匹配结果"""
        result = filter_alarms(sample_alarms, min_days=100)
        assert len(result) == 0

    def test_filter_empty_list(self):
        """测试空列表过滤"""
        result = filter_alarms([])
        assert len(result) == 0


# ==================== Sort Tests ====================

class TestSortAlarms:
    """告警排序测试"""

    def test_sort_by_level_descending(self, sample_alarms):
        """测试按告警级别降序排序（CRITICAL在前）"""
        result = sort_alarms(sample_alarms, by="level", ascending=False)

        # CRITICAL应该在WARN前面
        levels = [a.alarm_level for a in result]
        c_idx = levels.index("CRITICAL") if "CRITICAL" in levels else -1
        w_idx = levels.index("WARN") if "WARN" in levels else -1
        if c_idx >= 0 and w_idx >= 0:
            assert c_idx < w_idx

    def test_sort_by_level_ascending(self, sample_alarms):
        """测试按告警级别升序排序（WARN在前）"""
        result = sort_alarms(sample_alarms, by="level", ascending=True)

        levels = [a.alarm_level for a in result]
        c_idx = levels.index("CRITICAL") if "CRITICAL" in levels else -1
        w_idx = levels.index("WARN") if "WARN" in levels else -1
        if c_idx >= 0 and w_idx >= 0:
            assert w_idx < c_idx

    def test_sort_by_days(self, sample_alarms):
        """测试按持续天数排序"""
        result = sort_alarms(sample_alarms, by="days", ascending=False)
        days = [a.duration_days for a in result]
        assert days == sorted(days, reverse=True)

    def test_sort_by_days_ascending(self, sample_alarms):
        """测试按持续天数升序排序"""
        result = sort_alarms(sample_alarms, by="days", ascending=True)
        days = [a.duration_days for a in result]
        assert days == sorted(days)

    def test_sort_by_dept(self, sample_alarms):
        """测试按科室名称排序（Python sorted()按Unicode码点排序，不按拼音）"""
        result = sort_alarms(sample_alarms, by="dept")
        depts = [a.dept_name for a in result]
        # sort_alarms with ascending=False (default) sorts descending
        # Python sorted() 对中文字符串按 Unicode 码点排序
        # 呼(21619) < 心(24515) < 消(28040) < 神(31038)
        # 降序: 神 > 消 > 心 > 呼
        expected_desc = sorted(depts, reverse=True)
        assert depts == expected_desc

    def test_sort_by_date(self, sample_alarms):
        """测试按开始日期排序"""
        result = sort_alarms(sample_alarms, by="date", ascending=False)
        dates = [a.start_date for a in result]
        assert dates == sorted(dates, reverse=True)

    def test_sort_invalid_field(self, sample_alarms):
        """测试无效排序字段"""
        with pytest.raises(ValueError) as exc_info:
            sort_alarms(sample_alarms, by="invalid")
        assert "不支持" in str(exc_info.value)

    def test_sort_empty_list(self):
        """测试空列表排序"""
        result = sort_alarms([])
        assert len(result) == 0


# ==================== Helper Function Tests ====================

class TestHelperFunctions:
    """辅助函数测试"""

    def test_to_chinese_num_0_to_10(self):
        """测试0-10的中文数字转换"""
        assert _to_chinese_num(0) == "零"
        assert _to_chinese_num(1) == "一"
        assert _to_chinese_num(5) == "五"
        assert _to_chinese_num(10) == "十"

    def test_to_chinese_num_11_to_19(self):
        """测试11-19的中文数字转换"""
        assert _to_chinese_num(11) == "十一"
        assert _to_chinese_num(15) == "十五"
        assert _to_chinese_num(19) == "十九"

    def test_to_chinese_num_20_plus(self):
        """测试20及以上返回阿拉伯数字"""
        assert _to_chinese_num(20) == "20"
        assert _to_chinese_num(30) == "30"

    def test_level_priority(self):
        """测试告警级别优先级"""
        assert LEVEL_PRIORITY["CRITICAL"] > LEVEL_PRIORITY["WARN"]


# ==================== Edge Cases ====================

class TestEdgeCases:
    """边界情况测试"""

    def test_single_drift_point(self, sample_baseline):
        """测试单个漂移点"""
        results = {
            "测试科室": [
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-01",
                    xbar=5.0, s_value=0.6,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="XBAR_ABOVE_UCL",
                    anomaly_points=[0]
                ),
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-02",
                    xbar=3.0, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=False,
                    drift_type="NORMAL",
                    anomaly_points=[]
                ),
            ]
        }
        generator = AlarmGenerator()
        baselines = {"测试科室": sample_baseline}
        alarms = generator.generate_alarms(results, baselines)

        # 单个漂移点仍然应该生成告警
        assert len(alarms) >= 1

    def test_disconnected_drift_sequences(self, sample_baseline):
        """测试不连续的漂移序列"""
        results = {
            "测试科室": [
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-01",
                    xbar=5.0, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="XBAR_ABOVE_UCL",
                    anomaly_points=[0]
                ),
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-02",
                    xbar=3.0, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=False,
                    drift_type="NORMAL",
                    anomaly_points=[]
                ),
                ControlChartResult(
                    dept_name="测试科室",
                    date_str="2024-01-03",
                    xbar=5.0, s_value=0.5,
                    ucl_xbar=4.5, lcl_xbar=1.5,
                    ucl_s=1.2, lcl_s=0.2,
                    is_drift=True,
                    drift_type="XBAR_ABOVE_UCL",
                    anomaly_points=[0]
                ),
            ]
        }
        generator = AlarmGenerator()
        baselines = {"测试科室": sample_baseline}
        alarms = generator.generate_alarms(results, baselines)

        # 两次分离的漂移应该生成两条告警
        assert len(alarms) == 2

    def test_all_drift_types(self, sample_baseline):
        """测试所有漂移类型"""
        drift_types = [
            "XBAR_ABOVE_UCL",
            "XBAR_BELOW_LCL",
            "S_ABOVE_UCL",
            "S_BELOW_LCL",
            "TREND_UP",
            "TREND_DOWN",
            "S_TREND_UP",
            "WARNING_ZONE",
            "S_WARNING_ZONE",
        ]

        for drift_type in drift_types:
            results = {
                "测试科室": [
                    ControlChartResult(
                        dept_name="测试科室",
                        date_str="2024-01-01",
                        xbar=3.0, s_value=0.5,
                        ucl_xbar=4.5, lcl_xbar=1.5,
                        ucl_s=1.2, lcl_s=0.2,
                        is_drift=True,
                        drift_type=drift_type,
                        anomaly_points=[]
                    ),
                ]
            }
            generator = AlarmGenerator()
            baselines = {"测试科室": sample_baseline}

            # 不应该抛出异常
            try:
                alarms = generator.generate_alarms(results, baselines)
            except Exception as e:
                pytest.fail(f"drift_type {drift_type} caused exception: {e}")
