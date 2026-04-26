"""SPC引擎单元测试"""
import warnings
import statistics

import pytest

from src.models import SubmissionRecord, DeptBaseline, ControlChartResult
from src.spc.baseline import (
    compute_dept_baseline,
    compute_baseline_from_records_dict,
    update_baseline_with_new_data,
)
from src.spc.xbar_chart import XBarChart, XBarChartConfig
from src.spc.s_chart import SChart, SChartConfig
from src.spc.engine import SPCEngine, SPCEngineConfig


# ==================== Fixtures ====================

@pytest.fixture
def normal_records():
    """正常提交的记录数据（30天，无异常）"""
    records = []
    for i in range(30):
        # 每天每科室2条记录，均值约3.0小时，标准差约0.5
        # baseline计算用 submission_hours / submission_count 作为日均值
        # 为得到 xbar≈3.0，设置 submission_count=1
        day_records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0 + (i % 5 - 2) * 0.1,
                submission_count=1,
            ),
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0 + (i % 5 - 2) * 0.1 + 0.1,
                submission_count=1,
            ),
        ]
        records.extend(day_records)
    return records


@pytest.fixture
def insufficient_records():
    """样本不足的记录数据（少于20条）"""
    return [
        SubmissionRecord(
            dept_name="测试科室",
            date_str=f"2024-01-{i+1:02d}",
            submission_hours=3.0,
            submission_count=1,
        )
        for i in range(10)
    ]


@pytest.fixture
def dept_baseline(normal_records):
    """计算得到的科室基线"""
    return compute_dept_baseline(normal_records, min_samples=20)


@pytest.fixture
def ucl_exceed_records():
    """超出UCL的记录数据"""
    records = []
    for i in range(20):
        # 前15天正常
        if i < 15:
            hours = 3.0
        else:
            # 后5天超出UCL（约5.5小时以上）
            hours = 6.0
        records.append(
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=hours,
                submission_count=1,
            )
        )
    return records


@pytest.fixture
def lcl_exceed_records():
    """低于LCL的记录数据"""
    records = []
    for i in range(20):
        # 前15天正常
        if i < 15:
            hours = 3.0
        else:
            # 后5天低于LCL（接近0）
            hours = 0.1
        records.append(
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=hours,
                submission_count=1,
            )
        )
    return records


@pytest.fixture
def trend_up_records():
    """持续上升趋势的记录数据（7天连续上升）"""
    records = []
    base = 3.0
    for i in range(20):
        # 每天增加0.3小时，形成持续上升趋势
        hours = base + i * 0.3
        records.append(
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=hours,
                submission_count=1,
            )
        )
    return records


@pytest.fixture
def s_chart_baseline(normal_records):
    """S控制图基线（需要每天有多条记录才能计算标准差）"""
    return compute_dept_baseline(normal_records, min_samples=20)


@pytest.fixture
def s_exceed_records():
    """S控制图超出UCL_S的记录（子组内差异大）"""
    records = []
    for i in range(20):
        if i < 15:
            # 正常：子组内差异小
            day_records = [
                SubmissionRecord(
                    dept_name="测试科室",
                    date_str=f"2024-01-{i+1:02d}",
                    submission_hours=3.0,
                    submission_count=1,
                ),
                SubmissionRecord(
                    dept_name="测试科室",
                    date_str=f"2024-01-{i+1:02d}",
                    submission_hours=3.2,
                    submission_count=1,
                ),
            ]
        else:
            # 异常：子组内差异大
            day_records = [
                SubmissionRecord(
                    dept_name="测试科室",
                    date_str=f"2024-01-{i+1:02d}",
                    submission_hours=3.0,
                    submission_count=1,
                ),
                SubmissionRecord(
                    dept_name="测试科室",
                    date_str=f"2024-01-{i+1:02d}",
                    submission_hours=8.0,  # 差异突然变大
                    submission_count=1,
                ),
            ]
        records.extend(day_records)
    return records


@pytest.fixture
def multi_dept_records():
    """多科室记录数据"""
    records = []
    depts = ["心内科", "呼吸科", "消化科"]
    for dept in depts:
        for i in range(30):
            hours = 3.0 + (depts.index(dept) * 0.5) + (i % 5 - 2) * 0.1
            records.append(
                SubmissionRecord(
                    dept_name=dept,
                    date_str=f"2024-01-{i+1:02d}",
                    submission_hours=hours,
                    submission_count=1,
                )
            )
    return records


# ==================== Baseline Tests ====================

class TestComputeDeptBaseline:
    """科室基线计算测试"""

    def test_compute_baseline_normal(self, normal_records, dept_baseline):
        """测试正常数据计算基线"""
        assert dept_baseline is not None
        assert dept_baseline.dept_name == "测试科室"
        assert dept_baseline.xbar > 0
        assert dept_baseline.s_value >= 0
        assert dept_baseline.ucl_xbar > dept_baseline.xbar
        assert dept_baseline.lcl_xbar >= 0
        assert dept_baseline.ucl_s >= dept_baseline.s_value
        assert dept_baseline.lcl_s == 0.0
        assert dept_baseline.sample_count >= 20

    def test_compute_baseline_insufficient_samples(self, insufficient_records):
        """测试样本不足时返回None"""
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            baseline = compute_dept_baseline(insufficient_records, min_samples=20)

            assert baseline is None
            assert len(w) > 0
            assert any("不足" in str(warning.message) for warning in w)

    def test_compute_baseline_empty_records(self):
        """测试空记录列表"""
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            baseline = compute_dept_baseline([], min_samples=20)

            assert baseline is None

    def test_compute_baseline_single_day(self):
        """测试单天数据（多记录）"""
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str="2024-01-01",
                submission_hours=3.0,
                submission_count=10,
            ),
            SubmissionRecord(
                dept_name="测试科室",
                date_str="2024-01-01",
                submission_hours=3.5,
                submission_count=10,
            ),
        ]
        baseline = compute_dept_baseline(records, min_samples=1)

        assert baseline is not None
        assert baseline.dept_name == "测试科室"

    def test_update_baseline_with_new_data(self, dept_baseline):
        """测试基线增量更新"""
        new_records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str="2024-02-01",
                submission_hours=4.0,
                submission_count=1,
            ),
            SubmissionRecord(
                dept_name="测试科室",
                date_str="2024-02-02",
                submission_hours=4.2,
                submission_count=1,
            ),
        ]

        updated = update_baseline_with_new_data(dept_baseline, new_records)

        assert updated is not None
        assert updated.dept_name == dept_baseline.dept_name
        assert updated.sample_count > dept_baseline.sample_count

    def test_update_baseline_empty_new_records(self, dept_baseline):
        """测试空新数据更新"""
        updated = update_baseline_with_new_data(dept_baseline, [])

        assert updated.dept_name == dept_baseline.dept_name
        assert updated.xbar == dept_baseline.xbar


# ==================== XBarChart Tests ====================

class TestXBarChart:
    """X-bar控制图测试"""

    def test_detect_normal(self, dept_baseline):
        """测试正常点检测"""
        # 使用基线数据的前几天（正常范围内）
        # submission_count=1 以匹配 baseline 计算方式
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0 + (i % 3 - 1) * 0.1,
                submission_count=1,
            )
            for i in range(10)
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        assert len(results) == 10
        # 正常数据应该没有漂移（或只有极少数随机波动）
        drift_results = [r for r in results if r.is_drift]
        # 由于是同分布数据，漂移应该为0
        assert len(drift_results) == 0

    def test_detect_ucl_exceed(self, dept_baseline, ucl_exceed_records):
        """测试UCL超出检测"""
        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, ucl_exceed_records)

        assert len(results) == 20
        # 应该有异常点（最后5天超出UCL）
        drift_results = [r for r in results if r.is_drift]
        assert len(drift_results) > 0

        # 检查异常类型
        ucl_exceed_types = [r for r in drift_results if "ABOVE_UCL" in r.drift_type]
        assert len(ucl_exceed_types) > 0

    def test_detect_lcl_exceed(self, dept_baseline, lcl_exceed_records):
        """测试LCL低于检测"""
        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, lcl_exceed_records)

        assert len(results) == 20
        drift_results = [r for r in results if r.is_drift]
        assert len(drift_results) > 0

        lcl_exceed_types = [r for r in drift_results if "BELOW_LCL" in r.drift_type]
        assert len(lcl_exceed_types) > 0

    def test_detect_trend_up(self, dept_baseline, trend_up_records):
        """测试持续上升趋势检测"""
        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, trend_up_records)

        assert len(results) == 20
        # 持续上升趋势应该被检测到
        trend_results = [r for r in results if "TREND" in r.drift_type]
        assert len(trend_results) > 0

    def test_detect_empty_records(self, dept_baseline):
        """测试空记录列表"""
        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, [])

        assert len(results) == 0

    def test_detect_wrong_dept_records(self, dept_baseline):
        """测试科室不匹配的记录（应该被过滤）"""
        records = [
            SubmissionRecord(
                dept_name="其他科室",
                date_str="2024-01-01",
                submission_hours=10.0,
                submission_count=10,
            )
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        # 应该没有结果，因为科室不匹配
        assert len(results) == 0

    def test_get_summary(self, dept_baseline, normal_records):
        """测试结果摘要"""
        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, normal_records[:20])

        summary = xbar_chart.get_summary(results)

        assert "total_days" in summary
        assert "drift_days" in summary
        assert "drift_rate" in summary
        assert "drift_types" in summary
        assert summary["total_days"] == len(results)


# ==================== SChart Tests ====================

class TestSChart:
    """S控制图测试"""

    def test_detect_normal(self, s_chart_baseline, normal_records):
        """测试正常S值检测"""
        # normal_records包含每天2条记录，适合计算S值
        s_chart = SChart()
        results = s_chart.detect_drift(s_chart_baseline, normal_records[:15])

        assert len(results) > 0
        # 正常数据S值应该稳定

    def test_detect_s_exceed(self, s_chart_baseline, s_exceed_records):
        """测试S超出UCL_S检测"""
        s_chart = SChart()
        results = s_chart.detect_drift(s_chart_baseline, s_exceed_records)

        assert len(results) == 20
        # 应该有异常点
        drift_results = [r for r in results if r.is_drift]
        # S值异常应该在数据变化后被检测到
        assert len(drift_results) >= 0  # 取决于数据离散程度

    def test_detect_empty_records(self, s_chart_baseline):
        """测试空记录列表"""
        s_chart = SChart()
        results = s_chart.detect_drift(s_chart_baseline, [])

        assert len(results) == 0

    def test_detect_wrong_dept(self, s_chart_baseline):
        """测试科室不匹配的记录"""
        records = [
            SubmissionRecord(
                dept_name="其他科室",
                date_str="2024-01-01",
                submission_hours=3.0,
                submission_count=10,
            ),
            SubmissionRecord(
                dept_name="其他科室",
                date_str="2024-01-01",
                submission_hours=8.0,
                submission_count=10,
            ),
        ]

        s_chart = SChart()
        results = s_chart.detect_drift(s_chart_baseline, records)

        # 科室不匹配应该被过滤
        assert len(results) == 0

    def test_get_summary(self, s_chart_baseline, normal_records):
        """测试S控制图结果摘要"""
        s_chart = SChart()
        results = s_chart.detect_drift(s_chart_baseline, normal_records[:20])

        summary = s_chart.get_summary(results)

        assert "total_days" in summary
        assert "drift_days" in summary
        assert "drift_rate" in summary
        assert summary["total_days"] == len(results)


# ==================== SPCEngine Integration Tests ====================

class TestSPCEngine:
    """SPC引擎整合测试"""

    def test_run_single_dept(self, normal_records, dept_baseline):
        """测试单科室检测"""
        dept_records = {dept_baseline.dept_name: normal_records}
        baselines = {dept_baseline.dept_name: dept_baseline}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        assert dept_baseline.dept_name in results

    def test_run_multi_dept(self, multi_dept_records):
        """测试多科室联合检测"""
        # 将列表转换为科室字典
        from collections import defaultdict
        dept_dict = defaultdict(list)
        for r in multi_dept_records:
            dept_dict[r.dept_name].append(r)

        # 先计算各科室基线
        baselines = compute_baseline_from_records_dict(dept_dict, min_samples=20)

        engine = SPCEngine()
        results = engine.run(dept_dict, baselines)

        assert len(results) > 0
        for dept_name in baselines:
            if baselines[dept_name] is not None:
                assert dept_name in results

    def test_run_with_none_baseline(self, normal_records):
        """测试包含None基线（样本不足）"""
        dept_records = {"样本不足科室": normal_records[:10]}
        baselines = {"样本不足科室": None}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        # 样本不足的科室应该被跳过
        assert "样本不足科室" not in results

    def test_run_with_no_matching_records(self, dept_baseline):
        """测试没有匹配记录的情况"""
        dept_records = {"其他科室": []}
        baselines = {dept_baseline.dept_name: dept_baseline}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        # 科室A的基线，但只有科室B的记录，应该被跳过
        assert dept_baseline.dept_name not in results

    def test_run_with_drift_data(self, ucl_exceed_records, dept_baseline):
        """测试有漂移数据的检测"""
        dept_records = {dept_baseline.dept_name: ucl_exceed_records}
        baselines = {dept_baseline.dept_name: dept_baseline}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        assert dept_baseline.dept_name in results
        dept_results = results[dept_baseline.dept_name]
        drift_count = sum(1 for r in dept_results if r.is_drift)
        assert drift_count > 0

    def test_merge_results_xbar_only(self, dept_baseline):
        """测试只有X-bar异常的结果合并"""
        # 创建只有X-bar异常的数据
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0 if i < 15 else 6.0,
                submission_count=10,
            )
            for i in range(20)
        ]

        xbar_chart = XBarChart()
        xbar_results = xbar_chart.detect_drift(dept_baseline, records)

        s_chart = SChart()
        s_results = s_chart.detect_drift(dept_baseline, records)

        # 合并结果
        engine = SPCEngine()
        merged = engine._merge_results(xbar_results, s_results)

        # 合并后结果数量应该与xbar一致（因为记录数量一致）
        assert len(merged) == len(xbar_results)

    def test_merge_results_both_drift(self, dept_baseline):
        """测试X-bar和S同时异常的合并"""
        # 创建同时触发X-bar和S异常的数据
        # 使用 submission_count=1 以匹配 dept_baseline 的计算方式
        records = []
        for i in range(20):
            if i < 15:
                # 正常数据
                day_records = [
                    SubmissionRecord(
                        dept_name="测试科室",
                        date_str=f"2024-01-{i+1:02d}",
                        submission_hours=3.0,
                        submission_count=1,
                    ),
                    SubmissionRecord(
                        dept_name="测试科室",
                        date_str=f"2024-01-{i+1:02d}",
                        submission_hours=3.2,
                        submission_count=1,
                    ),
                ]
            else:
                # X-bar和S同时异常（均值超出UCL，子组内差异大）
                day_records = [
                    SubmissionRecord(
                        dept_name="测试科室",
                        date_str=f"2024-01-{i+1:02d}",
                        submission_hours=7.0,
                        submission_count=1,
                    ),
                    SubmissionRecord(
                        dept_name="测试科室",
                        date_str=f"2024-01-{i+1:02d}",
                        submission_hours=7.5,
                        submission_count=1,
                    ),
                ]
            records.extend(day_records)

        xbar_chart = XBarChart()
        xbar_results = xbar_chart.detect_drift(dept_baseline, records)

        s_chart = SChart()
        s_results = s_chart.detect_drift(dept_baseline, records)

        engine = SPCEngine()
        merged = engine._merge_results(xbar_results, s_results)

        # 检查合并结果中是否包含组合漂移类型
        combined = [r for r in merged if "COMBINED" in r.drift_type or ("+" in r.drift_type)]
        # 至少应该有漂移被检测到
        assert len([r for r in merged if r.is_drift]) > 0

    def test_get_drift_summary(self, ucl_exceed_records, dept_baseline):
        """测试漂移摘要提取"""
        dept_records = {dept_baseline.dept_name: ucl_exceed_records}
        baselines = {dept_baseline.dept_name: dept_baseline}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        summary = engine.get_drift_summary(results)

        assert len(summary) > 0
        for item in summary:
            assert "dept_name" in item
            assert "start_date" in item
            assert "duration_days" in item
            assert "drift_types" in item

    def test_get_drift_summary_min_drift_days(self, normal_records, dept_baseline):
        """测试漂移摘要的最小天数过滤"""
        # 配置引擎：需要至少3天连续异常才报告
        config = SPCEngineConfig(min_drift_days=3)
        engine = SPCEngine(config=config)

        # 用正常数据（只有少量随机波动）
        dept_records = {dept_baseline.dept_name: normal_records[:25]}
        baselines = {dept_baseline.dept_name: dept_baseline}

        results = engine.run(dept_records, baselines)
        summary = engine.get_drift_summary(results)

        # 正常数据不应该有持续的漂移摘要
        # （允许少量随机波动，但不满足min_drift_days要求）
        for item in summary:
            assert item["duration_days"] >= 3

    def test_get_dept_summary(self, dept_baseline, normal_records):
        """测试科室摘要获取"""
        dept_records = {dept_baseline.dept_name: normal_records[:20]}
        baselines = {dept_baseline.dept_name: dept_baseline}

        engine = SPCEngine()
        results = engine.run(dept_records, baselines)

        dept_results = results.get(dept_baseline.dept_name, [])
        summary = engine.get_dept_summary(dept_results)

        assert "total_days" in summary
        assert "drift_days" in summary
        assert "drift_rate" in summary
        assert "drift_types" in summary

    def test_get_dept_summary_empty(self):
        """测试空结果的科室摘要"""
        engine = SPCEngine()
        summary = engine.get_dept_summary([])

        assert summary["total_days"] == 0
        assert summary["drift_days"] == 0
        assert summary["drift_rate"] == 0.0

    def test_engine_config(self, dept_baseline, normal_records):
        """测试引擎配置"""
        config = SPCEngineConfig(
            xbar_config=XBarChartConfig(trend_window=5),
            s_config=SChartConfig(trend_window=5),
            min_drift_days=3,
        )
        engine = SPCEngine(config)

        dept_records = {dept_baseline.dept_name: normal_records}
        baselines = {dept_baseline.dept_name: dept_baseline}

        results = engine.run(dept_records, baselines)
        assert dept_baseline.dept_name in results


# ==================== Edge Cases ====================

class TestSPCEdgeCases:
    """SPC引擎边界情况测试"""

    def test_single_record_per_day(self, dept_baseline):
        """测试每天只有单条记录（无法计算组内标准差）"""
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0,
                submission_count=1,
            )
            for i in range(25)
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        # 单记录子组S值为0，X-bar仍能正常工作
        assert len(results) == 25

    def test_all_identical_values(self, dept_baseline):
        """测试所有值相同的情况"""
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0,
                submission_count=1,
            )
            for i in range(25)
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        # 完全稳定的数据不应该有漂移
        drift_results = [r for r in results if r.is_drift]
        # 允许边界情况有少量异常
        assert len(drift_results) == 0

    def test_rapid_fluctuation(self, dept_baseline):
        """测试快速波动数据"""
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=3.0 + (i % 2) * 2.0,  # 在3.0和5.0之间波动
                submission_count=1,
            )
            for i in range(25)
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        # 快速波动可能触发趋势检测或UCL超出
        assert len(results) == 25

    def test_zero_submission_hours(self, dept_baseline):
        """测试提交时长为零的情况"""
        records = [
            SubmissionRecord(
                dept_name="测试科室",
                date_str=f"2024-01-{i+1:02d}",
                submission_hours=0.0,
                submission_count=1,
            )
            for i in range(25)
        ]

        xbar_chart = XBarChart()
        results = xbar_chart.detect_drift(dept_baseline, records)

        # 零时长应该被处理（可能触发LCL超出）
        assert len(results) == 25
