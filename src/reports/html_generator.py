"""HTML报告生成器模块"""
import json
import os
from pathlib import Path
from typing import Dict, List, Any

from ..models import Alarm


def generate_html_report(
    alarms: List[Alarm],
    chart_data: Dict[str, Any],
    output_path: str,
    template_path: str = None
) -> None:
    """
    将SPC检测结果生成为完整的HTML报告页面

    Args:
        alarms: 告警列表
        chart_data: 控制图数据（科室名 -> 控制图数据字典）
        output_path: 输出HTML文件路径
        template_path: HTML模板路径（默认为 templates/control_chart.html）
    """
    # 确定模板路径
    if template_path is None:
        # 获取项目根目录
        current_file = Path(__file__).resolve()
        project_root = current_file.parent.parent.parent
        template_path = project_root / "templates" / "control_chart.html"

    # 读取模板
    with open(template_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    # 准备告警数据（转换为模板需要的格式）
    alarm_list = [
        {
            "dept_name": alarm.dept_name,
            "alarm_level": alarm.alarm_level,
            "start_date": alarm.start_date,
            "duration_days": alarm.duration_days,
            "drift_types": alarm.drift_types,
            "description": alarm.description,
            "suggestion": alarm.suggestion,
        }
        for alarm in alarms
    ]

    # 准备图表数据
    # 将Python字典转换为JavaScript对象字面量
    chart_data_js = _convert_chart_data_to_js(chart_data)

    # 注入数据到HTML
    # 在</body>前插入数据初始化脚本
    data_script = f"""
    <script>
        // 内联数据（由Python报告生成器注入）
        window.chartData = JSON.parse('{json.dumps(chart_data, ensure_ascii=False)}');
        window.alarms = JSON.parse('{json.dumps(alarm_list, ensure_ascii=False)}');

        // 页面加载完成后初始化
        document.addEventListener('DOMContentLoaded', function() {{
            if (typeof window.chartData !== 'undefined' && window.chartData) {{
                initPage(window.chartData, window.alarms || []);
            }}
        }});
    </script>
    """

    # 替换原有的内联数据块（如果有）
    # 在</html>前插入数据脚本
    html_content = html_content.replace("</html>", data_script + "\n</html>")

    # 确保输出目录存在
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # 写入HTML文件
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


def _convert_chart_data_to_js(chart_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    转换图表数据格式以适应JavaScript模板

    Args:
        chart_data: Python格式的图表数据

    Returns:
        转换后的图表数据
    """
    return chart_data


def generate_report_with_summary(
    alarms: List[Alarm],
    chart_data: Dict[str, Any],
    output_path: str,
    report_title: str = "病案首页提交时效SPC监控报告",
    template_path: str = None
) -> None:
    """
    生成带摘要信息的完整HTML报告

    Args:
        alarms: 告警列表
        chart_data: 控制图数据
        output_path: 输出HTML文件路径
        report_title: 报告标题
        template_path: HTML模板路径
    """
    generate_html_report(alarms, chart_data, output_path, template_path)
