"""X-bar控制图检测引擎模块"""
from typing import List, Optional
from dataclasses import dataclass

from ..models import ControlChartResult, DeptBaseline, SubmissionRecord


@dataclass
class XBarChartConfig:
    """X-bar控制图配置"""
    # Westgard规则配置
    trend_window: int = 7          # 连续N点趋势检测窗口
    trend_threshold: int = 7       # 连续N点中有M点超出控制限视为趋势
    warning_zone_sigma: float = 2.0 # 警戒区sigma倍数


class XBarChart:
    """X-bar控制图检测器"""

    def __init__(self, config: Optional[XBarChartConfig] = None):
        """
        初始化X-bar控制图

        Args:
            config: 控制图配置，默认使用标准Westgard规则变体
        """
        self.config = config or XBarChartConfig()

    def _calculate_xbar(self, records: List[SubmissionRecord]) -> float:
        """计算子组均值"""
        if not records:
            return 0.0
        total_hours = sum(r.submission_hours for r in records)
        return total_hours / len(records)

    def _calculate_s(self, records: List[SubmissionRecord]) -> float:
        """计算子组标准差"""
        if len(records) < 2:
            return 0.0
        xbar = self._calculate_xbar(records)
        variance = sum((r.submission_hours - xbar) ** 2 for r in records) / (len(records) - 1)
        return variance ** 0.5

    def _detect_ucl_lcl_violation(
        self,
        xbar: float,
        s_value: float,
        baseline: DeptBaseline
    ) -> Optional[str]:
        """检测是否超出UCL/LCL控制限"""
        if xbar > baseline.ucl_xbar:
            return "XBAR_ABOVE_UCL"
        if xbar < baseline.lcl_xbar:
            return "XBAR_BELOW_LCL"
        return None

    def _detect_trend(
        self,
        xbar_sequence: List[float],
        baseline: DeptBaseline
    ) -> Optional[str]:
        """
        检测连续上升/下降趋势（Westgard规则7变体）

        连续7点及以上呈现上升或下降趋势视为异常
        """
        if len(xbar_sequence) < self.config.trend_window:
            return None

        # 检查最后N个点
        window = xbar_sequence[-self.config.trend_window:]
        if all(window[i] < window[i+1] for i in range(len(window)-1)):
            return "TREND_UP"
        if all(window[i] > window[i+1] for i in range(len(window)-1)):
            return "TREND_DOWN"
        return None

    def _detect_warning_zone(
        self,
        xbar: float,
        baseline: DeptBaseline
    ) -> bool:
        """检测是否落在2-sigma警戒区"""
        warning_ucl = baseline.xbar + self.config.warning_zone_sigma * baseline.s_value
        warning_lcl = baseline.xbar - self.config.warning_zone_sigma * baseline.s_value

        # 在警戒区但未超出控制限
        if xbar > warning_ucl or xbar < warning_lcl:
            # 但未超出3-sigma控制限
            if xbar <= baseline.ucl_xbar and xbar >= baseline.lcl_xbar:
                return True
        return False

    def detect_drift(
        self,
        baseline: DeptBaseline,
        new_records: List[SubmissionRecord]
    ) -> List[ControlChartResult]:
        """
        对每日提交数据进行X-bar控制图分析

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
        xbar_sequence: List[float] = []
        anomaly_points: List[int] = []
        drift_types_set: set = set()

        # 按日期排序
        sorted_dates = sorted(date_records.keys())

        for idx, date_str in enumerate(sorted_dates):
            records_for_day = date_records[date_str]

            # 计算当日X-bar和S
            xbar = self._calculate_xbar(records_for_day)
            s_value = self._calculate_s(records_for_day)

            xbar_sequence.append(xbar)

            # 检测异常类型
            drift_type = "NORMAL"
            is_drift = False

            # 1. 检测UCL/LCL超出
            violation = self._detect_ucl_lcl_violation(xbar, s_value, baseline)
            if violation:
                drift_type = violation
                is_drift = True
                anomaly_points.append(idx)
                drift_types_set.add(violation)

            # 2. 检测连续趋势（需要至少trend_window个点）
            if len(xbar_sequence) >= self.config.trend_window:
                trend = self._detect_trend(xbar_sequence, baseline)
                if trend:
                    drift_type = trend
                    is_drift = True
                    if "TREND" not in drift_types_set:
                        drift_types_set.add(trend)

            # 3. 检测2-sigma警戒区（连续多个点落在警戒区）
            # 如果当前点在警戒区
            if self._detect_warning_zone(xbar, baseline):
                # 检查前一点是否也在警戒区（方向相同）
                if len(xbar_sequence) >= 2:
                    prev_xbar = xbar_sequence[-2]
                    if self._detect_warning_zone(prev_xbar, baseline):
                        # 连续2点在警戒区，标记为轻微趋势
                        if "WARNING_ZONE" not in drift_types_set and not is_drift:
                            drift_types_set.add("WARNING_ZONE")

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
                anomaly_points=anomaly_points.copy()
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
