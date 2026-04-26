"""S控制图检测引擎模块"""
from typing import List, Optional
from dataclasses import dataclass

from ..models import ControlChartResult, DeptBaseline, SubmissionRecord


@dataclass
class SChartConfig:
    """S控制图配置"""
    trend_window: int = 7          # 连续N点趋势检测窗口
    warning_zone_sigma: float = 2.0 # 警戒区sigma倍数


class SChart:
    """S控制图检测器

    用于检测提交时长的离散程度异常，即提交节奏是否稳定。
    当标准差持续增大时，说明该科室的提交节奏变得不稳定。
    """

    def __init__(self, config: Optional[SChartConfig] = None):
        """
        初始化S控制图

        Args:
            config: 控制图配置，默认使用标准配置
        """
        self.config = config or SChartConfig()

    def _calculate_s(self, records: List[SubmissionRecord]) -> float:
        """计算子组标准差"""
        if len(records) < 2:
            return 0.0
        xbar = sum(r.submission_hours for r in records) / len(records)
        variance = sum((r.submission_hours - xbar) ** 2 for r in records) / (len(records) - 1)
        return variance ** 0.5

    def _detect_ucl_lcl_violation(
        self,
        s_value: float,
        baseline: DeptBaseline
    ) -> Optional[str]:
        """检测是否超出S控制图UCL/LCL控制限"""
        if s_value > baseline.ucl_s:
            return "S_ABOVE_UCL"
        if s_value < baseline.lcl_s:
            return "S_BELOW_LCL"
        return None

    def _detect_trend(
        self,
        s_sequence: List[float]
    ) -> Optional[str]:
        """
        检测连续上升趋势（标准差持续增大代表提交节奏不稳定）

        连续7点及以上呈现上升趋势视为异常
        """
        if len(s_sequence) < self.config.trend_window:
            return None

        # 检查最后N个点
        window = s_sequence[-self.config.trend_window:]
        if all(window[i] < window[i+1] for i in range(len(window)-1)):
            return "S_TREND_UP"
        return None

    def _detect_warning_zone(
        self,
        s_value: float,
        baseline: DeptBaseline
    ) -> bool:
        """检测是否落在2-sigma警戒区"""
        warning_ucl = baseline.s_value + self.config.warning_zone_sigma * baseline.s_value
        # S值下限警戒区较少关注，但为完整性加入
        warning_lcl = max(0, baseline.s_value - self.config.warning_zone_sigma * baseline.s_value)

        # 在警戒区但未超出控制限
        if s_value > warning_ucl or s_value < warning_lcl:
            # 但未超出3-sigma控制限
            if s_value <= baseline.ucl_s and s_value >= baseline.lcl_s:
                return True
        return False

    def detect_drift(
        self,
        baseline: DeptBaseline,
        new_records: List[SubmissionRecord]
    ) -> List[ControlChartResult]:
        """
        对每日提交数据进行S控制图分析

        Args:
            baseline: 科室基线参数
            new_records: 新的提交记录列表

        Returns:
            ControlChartResult列表，每条记录对应一个日期的检测结果
        """
        if not new_records:
            return []

        # 按日期分组
        date_records: dict = {}
        for record in new_records:
            if record.dept_name != baseline.dept_name:
                continue
            if record.date_str not in date_records:
                date_records[record.date_str] = []
            date_records[record.date_str].append(record)

        results: List[ControlChartResult] = []
        s_sequence: List[float] = []
        drift_types_set: set = set()

        # 按日期排序
        sorted_dates = sorted(date_records.keys())

        for idx, date_str in enumerate(sorted_dates):
            records_for_day = date_records[date_str]

            # 计算当日S值
            s_value = self._calculate_s(records_for_day)
            xbar = sum(r.submission_hours for r in records_for_day) / len(records_for_day) if records_for_day else 0.0

            s_sequence.append(s_value)

            # 检测异常类型
            drift_type = "NORMAL"
            is_drift = False

            # 1. 检测UCL_S/LCL_S超出
            violation = self._detect_ucl_lcl_violation(s_value, baseline)
            if violation:
                drift_type = violation
                is_drift = True
                drift_types_set.add(violation)

            # 2. 检测连续上升趋势（标准差持续增大）
            if len(s_sequence) >= self.config.trend_window:
                trend = self._detect_trend(s_sequence)
                if trend:
                    drift_type = trend
                    is_drift = True
                    if "S_TREND" not in drift_types_set:
                        drift_types_set.add(trend)

            # 3. 检测2-sigma警戒区
            if self._detect_warning_zone(s_value, baseline):
                if len(s_sequence) >= 2:
                    prev_s = s_sequence[-2]
                    if self._detect_warning_zone(prev_s, baseline):
                        if "S_WARNING_ZONE" not in drift_types_set and not is_drift:
                            drift_types_set.add("S_WARNING_ZONE")

            result = ControlChartResult(
                dept_name=baseline.dept_name,
                date_str=date_str,
                xbar=xbar,
                s_value=s_value,
                ucl_xbar=baseline.ucl_xbar,
                lcl_xbar=baseline.lcl_xbar,
                ucl_s=baseline.ucl_s,
                lcl_s=baseline.lcl_s,
                is_drift=is_drift,
                drift_type=drift_type if is_drift else "NORMAL",
                anomaly_points=[]  # S chart异常点索引由engine统一计算
            )
            results.append(result)

        return results

    def get_summary(self, results: List[ControlChartResult]) -> dict:
        """
        获取检测结果摘要

        Args:
            results: 检测结果列表

        Returns:
            包含统计信息的字典
        """
        if not results:
            return {
                "total_days": 0,
                "drift_days": 0,
                "drift_rate": 0.0,
                "drift_types": {}
            }

        drift_days = sum(1 for r in results if r.is_drift)
        drift_types: dict = {}
        for r in results:
            if r.drift_type != "NORMAL":
                drift_types[r.drift_type] = drift_types.get(r.drift_type, 0) + 1

        return {
            "total_days": len(results),
            "drift_days": drift_days,
            "drift_rate": drift_days / len(results) if results else 0.0,
            "drift_types": drift_types
        }