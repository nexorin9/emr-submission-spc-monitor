"""漂移告警生成器模块"""
from typing import Dict, List, Optional
from dataclasses import dataclass

from ..models import Alarm, ControlChartResult, DeptBaseline


# 告警级别常量
ALARM_LEVEL_WARN = "WARN"
ALARM_LEVEL_CRITICAL = "CRITICAL"

# 漂移类型到告警级别的映射
DRIFT_TYPE_CRITICAL = {
    "XBAR_ABOVE_UCL",
    "XBAR_BELOW_LCL",
    "S_ABOVE_UCL",
    "S_BELOW_LCL",
}

DRIFT_TYPE_WARN = {
    "TREND_UP",
    "TREND_DOWN",
    "S_TREND_UP",
    "WARNING_ZONE",
    "S_WARNING_ZONE",
}


@dataclass
class AlarmGeneratorConfig:
    """告警生成器配置"""
    # 漂移天数达到此值则判定为严重
    critical_duration_days: int = 3
    # 偏离控制限多少倍 sigma 视为严重
    critical_sigma_multiplier: float = 3.5
    # 连续警戒区点数达到此值则告警
    warning_zone_threshold: int = 2


class AlarmGenerator:
    """漂移告警生成器

    将SPC检测结果转换为可读的告警信息。
    根据漂移类型、偏离幅度和持续天数确定告警级别。
    """

    def __init__(self, config: Optional[AlarmGeneratorConfig] = None):
        """
        初始化告警生成器

        Args:
            config: 告警生成器配置
        """
        self.config = config or AlarmGeneratorConfig()

    def generate_alarms(
        self,
        results: Dict[str, List[ControlChartResult]],
        baselines: Dict[str, DeptBaseline]
    ) -> List[Alarm]:
        """
        从SPC检测结果生成告警列表

        Args:
            results: SPC检测结果（科室 -> 检测结果列表）
            baselines: 科室基线参数

        Returns:
            告警列表
        """
        alarms: List[Alarm] = []

        for dept_name, dept_results in results.items():
            if not dept_results:
                continue

            # 提取该科室的漂移序列
            drift_sequences = self._extract_drift_sequences(dept_results)

            for sequence in drift_sequences:
                alarm = self._create_alarm(
                    dept_name=dept_name,
                    drift_sequence=sequence,
                    baseline=baselines.get(dept_name)
                )
                if alarm:
                    alarms.append(alarm)

        return alarms

    def _extract_drift_sequences(
        self,
        results: List[ControlChartResult]
    ) -> List[List[ControlChartResult]]:
        """
        从检测结果中提取连续的漂移序列

        Args:
            results: 检测结果列表

        Returns:
            连续的漂移序列列表
        """
        if not results:
            return []

        sequences: List[List[ControlChartResult]] = []
        current_sequence: List[ControlChartResult] = []

        for result in results:
            if result.is_drift:
                current_sequence.append(result)
            else:
                if current_sequence:
                    sequences.append(current_sequence)
                    current_sequence = []

        # 处理末尾的序列
        if current_sequence:
            sequences.append(current_sequence)

        return sequences

    def _create_alarm(
        self,
        dept_name: str,
        drift_sequence: List[ControlChartResult],
        baseline: Optional[DeptBaseline]
    ) -> Optional[Alarm]:
        """
        从漂移序列创建告警

        Args:
            dept_name: 科室名称
            drift_sequence: 漂移序列
            baseline: 基线参数

        Returns:
            告警对象，如果不满足告警条件则返回None
        """
        if not drift_sequence:
            return None

        # 获取漂移信息
        start_date = drift_sequence[0].date_str
        duration_days = len(drift_sequence)

        # 收集所有漂移类型
        drift_types = set()
        max_deviation = 0.0

        for result in drift_sequence:
            if result.drift_type != "NORMAL":
                drift_types.add(result.drift_type)

            # 计算偏离幅度
            if baseline:
                deviation = self._calculate_deviation(result, baseline)
                max_deviation = max(max_deviation, deviation)

        if not drift_types:
            return None

        # 确定告警级别
        alarm_level = self._determine_alarm_level(
            drift_types=drift_types,
            duration_days=duration_days,
            max_deviation=max_deviation
        )

        # 生成描述
        description = self._generate_description(dept_name, drift_types, duration_days, max_deviation)

        # 生成整改建议
        suggestion = self._generate_suggestion(dept_name, drift_types, duration_days)

        return Alarm(
            dept_name=dept_name,
            alarm_level=alarm_level,
            description=description,
            start_date=start_date,
            duration_days=duration_days,
            drift_types=list(drift_types),
            suggestion=suggestion
        )

    def _calculate_deviation(
        self,
        result: ControlChartResult,
        baseline: DeptBaseline
    ) -> float:
        """
        计算偏离幅度（以sigma为单位）

        Returns:
            偏离控制限的倍数（0表示未超出）
        """
        deviation = 0.0

        if result.drift_type == "XBAR_ABOVE_UCL":
            if baseline.s_value > 0:
                deviation = (result.xbar - baseline.ucl_xbar) / baseline.s_value
        elif result.drift_type == "XBAR_BELOW_LCL":
            if baseline.s_value > 0:
                deviation = (baseline.lcl_xbar - result.xbar) / baseline.s_value
        elif result.drift_type in ("S_ABOVE_UCL", "S_BELOW_LCL"):
            if baseline.s_value > 0:
                deviation = abs(result.s_value - baseline.s_value) / baseline.s_value

        return max(0.0, deviation)

    def _determine_alarm_level(
        self,
        drift_types: set,
        duration_days: int,
        max_deviation: float
    ) -> str:
        """
        确定告警级别

        Args:
            drift_types: 漂移类型集合
            duration_days: 持续天数
            max_deviation: 最大偏离幅度

        Returns:
            告警级别
        """
        # 如果有严重类型的漂移，直接判定为严重
        if drift_types & DRIFT_TYPE_CRITICAL:
            return ALARM_LEVEL_CRITICAL

        # 如果持续天数超过阈值，判定为严重
        if duration_days >= self.config.critical_duration_days:
            return ALARM_LEVEL_CRITICAL

        # 如果偏离幅度超过阈值，判定为严重
        if max_deviation >= self.config.critical_sigma_multiplier:
            return ALARM_LEVEL_CRITICAL

        # 其他情况为警告级别
        return ALARM_LEVEL_WARN

    def _generate_description(
        self,
        dept_name: str,
        drift_types: set,
        duration_days: int,
        max_deviation: float
    ) -> str:
        """
        生成告警描述

        Args:
            dept_name: 科室名称
            drift_types: 漂移类型集合
            duration_days: 持续天数
            max_deviation: 最大偏离幅度

        Returns:
            告警描述
        """
        # 描述漂移类型
        type_descriptions = []
        for dt in drift_types:
            desc = self._get_drift_type_description(dt)
            if desc:
                type_descriptions.append(desc)

        type_str = "、".join(type_descriptions) if type_descriptions else "统计漂移"

        # 描述偏离程度
        if max_deviation >= 4.0:
            severity = "严重偏离"
        elif max_deviation >= 3.0:
            severity = "明显偏离"
        elif max_deviation >= 2.0:
            severity = "轻度偏离"
        else:
            severity = "轻微偏离"

        duration_str = _to_chinese_num(duration_days)
        return f"科室「{dept_name}」提交节奏{duration_str}（共{duration_days}天），持续表现{severity}控制限（{type_str}）"

    def _get_drift_type_description(self, drift_type: str) -> str:
        """获取漂移类型的中文描述"""
        descriptions = {
            "XBAR_ABOVE_UCL": "均值超出上限",
            "XBAR_BELOW_LCL": "均值超出下限",
            "S_ABOVE_UCL": "离散度超出上限",
            "S_BELOW_LCL": "离散度超出下限",
            "TREND_UP": "均值的连续上升趋势",
            "TREND_DOWN": "均值的连续下降趋势",
            "S_TREND_UP": "离散度的持续增大趋势",
            "WARNING_ZONE": "连续点在警戒区",
            "S_WARNING_ZONE": "离散度连续在警戒区",
        }
        return descriptions.get(drift_type, drift_type)

    def _generate_suggestion(
        self,
        dept_name: str,
        drift_types: set,
        duration_days: int
    ) -> str:
        """
        生成整改建议

        Args:
            dept_name: 科室名称
            drift_types: 漂移类型集合
            duration_days: 持续天数

        Returns:
            整改建议
        """
        suggestions = []

        # 根据漂移类型给出针对性建议
        if "XBAR_ABOVE_UCL" in drift_types:
            suggestions.append("该科室近期提交时长均值持续偏高，建议核查是否存在集中填报、批量补录或系统延迟等问题")

        if "XBAR_BELOW_LCL" in drift_types:
            suggestions.append("该科室近期提交时长均值异常偏低，建议核查数据记录是否完整、是否存在异常数据录入")

        if "TREND_UP" in drift_types:
            suggestions.append("该科室提交时长呈持续上升趋势，建议关注填报节奏变化，排查人员变动或流程异常")

        if "S_ABOVE_UCL" in drift_types or "S_TREND_UP" in drift_types:
            suggestions.append("该科室提交节奏离散程度异常增大，建议核查是否有多人同时操作、提交规则是否有变化")

        if "WARNING_ZONE" in drift_types or "S_WARNING_ZONE" in drift_types:
            suggestions.append("该科室多项指标持续在警戒区徘徊，建议密切关注，必要时介入核查")

        # 如果持续天数很长，给出通用建议
        if duration_days >= 7:
            suggestions.append("漂移已持续较长时间（≥7天），建议质控办直接介入核查")

        # 如果没有给出具体建议，给出通用建议
        if not suggestions:
            suggestions.append("建议核查该科室是否发生人员变动、流程调整或系统异常")

        return "；".join(suggestions)


# 辅助函数：将数字转换为中文
def _to_chinese_num(days: int) -> str:
    """将数字转换为中文大写（用于天数）"""
    chinese_nums = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]
    if days <= 10:
        return chinese_nums[days]
    elif days < 20:
        return "十" + chinese_nums[days - 10]
    else:
        return str(days)
