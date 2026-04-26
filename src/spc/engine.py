"""SPC引擎整合模块"""
from typing import Dict, List, Optional
from dataclasses import dataclass

from ..models import ControlChartResult, DeptBaseline, SubmissionRecord
from .xbar_chart import XBarChart, XBarChartConfig
from .s_chart import SChart, SChartConfig


@dataclass
class SPCEngineConfig:
    """SPC引擎配置"""
    xbar_config: Optional[XBarChartConfig] = None
    s_config: Optional[SChartConfig] = None
    # 漂移连续性阈值：连续多少天异常才认为是真正漂移（过滤噪声）
    min_drift_days: int = 2


class SPCEngine:
    """SPC引擎整合器

    整合X-bar和S控制图，对各科室提交数据进行联合检测。
    任一控制图检测到异常即标记为漂移。
    """

    def __init__(self, config: Optional[SPCEngineConfig] = None):
        """
        初始化SPC引擎

        Args:
            config: 引擎配置，默认使用标准配置
        """
        self.config = config or SPCEngineConfig()
        self.xbar_chart = XBarChart(self.config.xbar_config)
        self.s_chart = SChart(self.config.s_config)

    def run(
        self,
        dept_records_dict: Dict[str, List[SubmissionRecord]],
        baseline_history: Dict[str, DeptBaseline]
    ) -> Dict[str, List[ControlChartResult]]:
        """
        对所有科室执行SPC检测

        Args:
            dept_records_dict: 科室名到提交记录的映射（记录须包含目标科室的数据）
            baseline_history: 科室名到基线的映射

        Returns:
            科室名到检测结果列表的映射
        """
        results: Dict[str, List[ControlChartResult]] = {}

        for dept_name, baseline in baseline_history.items():
            if baseline is None:
                continue

            # 获取该科室的记录
            dept_records = dept_records_dict.get(dept_name, [])

            # 过滤出该科室的记录
            filtered_records = [r for r in dept_records if r.dept_name == dept_name]

            if not filtered_records:
                continue

            # 运行X-bar控制图检测
            xbar_results = self.xbar_chart.detect_drift(baseline, filtered_records)

            # 运行S控制图检测
            s_results = self.s_chart.detect_drift(baseline, filtered_records)

            # 合并结果：取两者的并集
            merged_results = self._merge_results(xbar_results, s_results)

            if merged_results:
                results[dept_name] = merged_results

        return results

    def _merge_results(
        self,
        xbar_results: List[ControlChartResult],
        s_results: List[ControlChartResult]
    ) -> List[ControlChartResult]:
        """
        合并X-bar和S控制图的检测结果

        合并策略：
        - 任一检测到异常则标记为漂移
        - 漂移类型合并两者的类型
        - 使用X-bar的异常点索引

        Args:
            xbar_results: X-bar控制图检测结果
            s_results: S控制图检测结果

        Returns:
            合并后的检测结果列表
        """
        if not xbar_results and not s_results:
            return []

        if not xbar_results:
            return s_results

        if not s_results:
            return xbar_results

        # 按日期建立S结果的映射
        s_results_map: Dict[str, ControlChartResult] = {
            r.date_str: r for r in s_results
        }

        merged: List[ControlChartResult] = []

        for xbar_res in xbar_results:
            s_res = s_results_map.get(xbar_res.date_str)

            if s_res is None:
                merged.append(xbar_res)
                continue

            # 合并漂移标记：任一异常即标记
            is_drift = xbar_res.is_drift or s_res.is_drift

            # 合并漂移类型
            drift_types = set()
            if xbar_res.drift_type != "NORMAL":
                drift_types.add(xbar_res.drift_type)
            if s_res.drift_type != "NORMAL":
                drift_types.add(s_res.drift_type)

            # 确定最终的漂移类型
            if is_drift:
                # 优先使用X-bar的类型，如果两者都有异常，组合显示
                if xbar_res.is_drift and s_res.is_drift:
                    drift_type = f"COMBINED:{xbar_res.drift_type}+{s_res.drift_type}"
                elif xbar_res.is_drift:
                    drift_type = xbar_res.drift_type
                else:
                    drift_type = s_res.drift_type
            else:
                drift_type = "NORMAL"

            # 合并异常点
            anomaly_points = list(set(xbar_res.anomaly_points + s_res.anomaly_points))

            merged_result = ControlChartResult(
                dept_name=xbar_res.dept_name,
                date_str=xbar_res.date_str,
                xbar=xbar_res.xbar,
                s_value=s_res.s_value,  # 使用S控制图的标准差
                ucl_xbar=xbar_res.ucl_xbar,
                lcl_xbar=xbar_res.lcl_xbar,
                ucl_s=s_res.ucl_s,
                lcl_s=s_res.lcl_s,
                is_drift=is_drift,
                drift_type=drift_type,
                anomaly_points=sorted(anomaly_points)
            )
            merged.append(merged_result)

        return merged

    def get_drift_summary(
        self,
        results: Dict[str, List[ControlChartResult]]
    ) -> List[dict]:
        """
        从检测结果中提取漂移摘要

        Args:
            results: 检测结果字典

        Returns:
            漂移摘要列表，每条包含科室、开始日期、持续天数、异常类型
        """
        summary = []

        for dept_name, dept_results in results.items():
            if not dept_results:
                continue

            # 找出漂移的开始日期和持续天数
            drift_start: Optional[str] = None
            drift_days = 0
            drift_types: set = set()

            for i, res in enumerate(dept_results):
                if res.is_drift:
                    if drift_start is None:
                        drift_start = res.date_str
                    drift_days += 1
                    if res.drift_type != "NORMAL":
                        drift_types.add(res.drift_type)
                else:
                    # 漂移中断，重置
                    if drift_days >= self.config.min_drift_days:
                        summary.append({
                            "dept_name": dept_name,
                            "start_date": drift_start,
                            "duration_days": drift_days,
                            "drift_types": list(drift_types)
                        })
                    drift_start = None
                    drift_days = 0
                    drift_types = set()

            # 处理末尾的漂移
            if drift_days >= self.config.min_drift_days:
                summary.append({
                    "dept_name": dept_name,
                    "start_date": drift_start,
                    "duration_days": drift_days,
                    "drift_types": list(drift_types)
                })

        return summary

    def get_dept_summary(self, results: List[ControlChartResult]) -> dict:
        """
        获取单个科室的检测摘要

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
