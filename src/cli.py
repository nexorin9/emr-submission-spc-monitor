"""CLI命令行工具模块

病案首页提交时效SPC监控预警系统
"""
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Optional

import click

# 版本信息
VERSION = "1.0.0"


@click.group()
@click.version_option(version=VERSION, prog_name="emr-spc-monitor")
@click.pass_context
def cli(ctx):
    """病案首页提交时效SPC监控预警系统

    用 SPC X-bar/S 控制图对各科室每日病案首页平均提交时长进行过程监控，
    检测「提交节奏的统计漂移」而非简单阈值告警，在报送时效退化趋势形成前预警质控办。
    """
    pass


@cli.command("load")
@click.argument("path", type=str)
@click.option(
    "--format",
    "-f",
    "force_format",
    type=click.Choice(["csv", "excel", "json", "auto"]),
    default="auto",
    help="强制指定文件格式"
)
@click.option(
    "--dir/--file",
    "-d/-f",
    "is_directory",
    default=False,
    help="PATH 是目录还是文件"
)
@click.pass_context
def load_command(ctx, path: str, force_format: str, is_directory: bool):
    """加载数据文件或目录

    PATH: 数据文件路径或包含数据文件的目录路径
    """
    from .loaders.loader_facade import DataLoaderFacade

    click.echo(f"正在加载数据: {path}")

    if is_directory or Path(path).is_dir():
        # 加载目录
        records_dict = DataLoaderFacade.load_directory(path)
        total_records = sum(len(records) for records in records_dict.values())
        click.echo(f"成功加载 {len(records_dict)} 个文件，共 {total_records} 条记录")
        for name, records in records_dict.items():
            click.echo(f"  - {name}: {len(records)} 条")
    else:
        # 加载单个文件
        records = DataLoaderFacade.load(path)
        click.echo(f"成功加载 {len(records)} 条记录")
        if records:
            depts = set(r.dept_name for r in records)
            click.echo(f"涉及科室: {', '.join(sorted(depts))}")


@cli.command("detect")
@click.argument("data_path", type=str)
@click.option(
    "--baseline",
    "-b",
    "baseline_path",
    type=str,
    default=None,
    help="基线数据文件路径（JSON格式）"
)
@click.option(
    "--dept",
    "-d",
    "dept_name",
    type=str,
    default=None,
    help="只检测指定科室"
)
@click.option(
    "--min-samples",
    "-m",
    "min_samples",
    type=int,
    default=20,
    help="计算基线的最小样本数"
)
@click.option(
    "--output",
    "-o",
    "output_path",
    type=str,
    default=None,
    help="检测结果输出路径（JSON格式）"
)
@click.option(
    "--save-baseline",
    "-s",
    "save_baseline_path",
    type=str,
    default=None,
    help="保存计算得到的基线到指定路径（JSON格式）"
)
@click.pass_context
def detect_command(ctx, data_path: str, baseline_path: Optional[str], dept_name: Optional[str], min_samples: int, output_path: Optional[str], save_baseline_path: Optional[str]):
    """运行SPC检测

    DATA_PATH: 数据文件路径或目录路径
    """
    from .loaders.loader_facade import DataLoaderFacade
    from .spc.baseline import compute_baseline_from_records_dict
    from .spc.engine import SPCEngine
    from .alarms.generator import AlarmGenerator

    click.echo("=" * 50)
    click.echo("病案首页提交时效SPC检测")
    click.echo("=" * 50)

    # 1. 加载数据
    click.echo("\n[1/4] 加载数据...")
    if Path(data_path).is_dir():
        records_dict = DataLoaderFacade.load_directory(data_path)
    else:
        records = DataLoaderFacade.load(data_path)
        # 按科室分组
        records_dict = {}
        for rec in records:
            if rec.dept_name not in records_dict:
                records_dict[rec.dept_name] = []
            records_dict[rec.dept_name].append(rec)

    if not records_dict:
        click.echo("错误: 未找到有效数据", err=True)
        return

    total_records = sum(len(records) for records in records_dict.values())
    click.echo(f"成功加载 {len(records_dict)} 个科室，共 {total_records} 条记录")

    # 2. 计算/加载基线
    click.echo("\n[2/4] 计算基线...")
    if baseline_path and Path(baseline_path).exists():
        click.echo(f"从文件加载基线: {baseline_path}")
        import json
        with open(baseline_path, "r", encoding="utf-8") as f:
            baseline_data = json.load(f)
        from .models import DeptBaseline
        baselines = {
            name: DeptBaseline(**data)
            for name, data in baseline_data.items()
        }
    else:
        click.echo("从历史数据计算基线...")
        baselines = compute_baseline_from_records_dict(records_dict, min_samples=min_samples)

    valid_baselines = {k: v for k, v in baselines.items() if v is not None}
    click.echo(f"有效基线: {len(valid_baselines)} 个科室")

    # 保存基线到文件
    if save_baseline_path:
        click.echo(f"保存基线到: {save_baseline_path}")
        from .baseline_manager import save_baseline
        if save_baseline(valid_baselines, save_baseline_path):
            click.echo("基线保存成功")
        else:
            click.echo("基线保存失败", err=True)

    # 过滤指定科室
    if dept_name:
        click.echo(f"过滤科室: {dept_name}")
        valid_baselines = {k: v for k, v in valid_baselines.items() if dept_name.lower() in k.lower()}

    if not valid_baselines:
        click.echo("错误: 没有有效的基线数据", err=True)
        return

    # 3. 运行SPC检测
    click.echo("\n[3/4] 运行SPC检测...")
    engine = SPCEngine()
    results = engine.run(records_dict, valid_baselines)

    # 4. 生成告警
    click.echo("\n[4/4] 生成告警...")
    alarm_gen = AlarmGenerator()
    alarms = alarm_gen.generate_alarms(results, valid_baselines)

    # 输出结果摘要
    click.echo("\n" + "=" * 50)
    click.echo("检测结果摘要")
    click.echo("=" * 50)

    total_drift_days = 0
    for dept_name_res, dept_results in results.items():
        drift_days = sum(1 for r in dept_results if r.is_drift)
        total_drift_days += drift_days
        click.echo(f"\n科室: {dept_name_res}")
        click.echo(f"  总天数: {len(dept_results)}")
        click.echo(f"  漂移天数: {drift_days}")
        click.echo(f"  漂移率: {drift_days/len(dept_results)*100:.1f}%")

    click.echo(f"\n总告警数: {len(alarms)}")
    critical_count = sum(1 for a in alarms if a.alarm_level == "CRITICAL")
    warn_count = sum(1 for a in alarms if a.alarm_level == "WARN")
    click.echo(f"  - 严重(CRITICAL): {critical_count}")
    click.echo(f"  - 警告(WARN): {warn_count}")

    if alarms:
        click.echo("\n告警列表:")
        for alarm in alarms[:10]:  # 只显示前10条
            level_str = click.style(
                alarm.alarm_level,
                fg="red" if alarm.alarm_level == "CRITICAL" else "yellow"
            )
            click.echo(f"  [{level_str}] {alarm.dept_name}: {alarm.description[:50]}...")

        if len(alarms) > 10:
            click.echo(f"  ... 还有 {len(alarms) - 10} 条告警")

    # 保存结果
    if output_path:
        click.echo(f"\n保存结果到: {output_path}")
        from .reports.json_exporter import export_results_json
        export_results_json(results, alarms, output_path, baselines)

    click.echo("\n检测完成!")


@cli.command("report")
@click.argument("result_path", type=str)
@click.option(
    "--output", "-o",
    "output_path",
    type=str,
    default=None,
    help="报告输出路径"
)
@click.option(
    "--format", "-f",
    "output_format",
    type=click.Choice(["html", "csv", "json", "all"]),
    default="html",
    help="输出格式"
)
@click.option(
    "--template", "-t",
    "template_path",
    type=str,
    default=None,
    help="HTML模板路径"
)
@click.pass_context
def report_command(ctx, result_path: str, output_path: Optional[str], output_format: str, template_path: Optional[str]):
    """生成检测报告

    RESULT_PATH: 检测结果文件路径（JSON格式）
    """
    import json
    from pathlib import Path

    click.echo(f"加载检测结果: {result_path}")

    # 加载结果
    if not Path(result_path).exists():
        click.echo(f"错误: 文件不存在 {result_path}", err=True)
        return

    with open(result_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 解析数据
    from .models import Alarm, ControlChartResult, DeptBaseline

    baselines = {}
    if "baselines" in data and data["baselines"]:
        baselines = {
            name: DeptBaseline(**bdata)
            for name, bdata in data["baselines"].items()
        }

    results = {}
    if "detection_results" in data and data["detection_results"]:
        for dept_name, dept_results in data["detection_results"].items():
            results[dept_name] = [ControlChartResult(**r) for r in dept_results]

    alarms = []
    if "alarms" in data and data["alarms"]:
        alarms = [Alarm(**a) for a in data["alarms"]]

    click.echo(f"加载完成: {len(results)} 个科室, {len(alarms)} 条告警")

    # 准备图表数据
    chart_data = {}
    for dept_name, dept_results in results.items():
        chart_data[dept_name] = [
            {
                "date_str": r.date_str,
                "xbar": r.xbar,
                "ucl_xbar": r.ucl_xbar,
                "lcl_xbar": r.lcl_xbar,
                "s_value": r.s_value,
                "ucl_s": r.ucl_s,
                "lcl_s": r.lcl_s,
                "is_drift": r.is_drift,
                "drift_type": r.drift_type,
            }
            for r in dept_results
        ]

    # 确定输出路径
    if output_path is None:
        result_file = Path(result_path)
        if output_format == "html" or output_format == "all":
            output_path = str(result_file.parent / "report.html")
        elif output_format == "csv":
            output_path = str(result_file.parent / "alarms.csv")
        else:
            output_path = str(result_file.parent / "report.json")

    # 生成报告
    if output_format == "html" or output_format == "all":
        html_path = output_path if output_format == "html" else str(Path(output_path).parent / "report.html")
        click.echo(f"生成HTML报告: {html_path}")
        from .reports.html_generator import generate_html_report
        generate_html_report(alarms, chart_data, html_path, template_path)

    if output_format == "csv" or output_format == "all":
        csv_path = output_path if output_format == "csv" else str(Path(output_path).parent / "alarms.csv")
        click.echo(f"生成CSV报告: {csv_path}")
        from .reports.csv_exporter import export_alarms_csv, export_chart_data_csv
        export_alarms_csv(alarms, csv_path)
        if output_format == "all":
            chart_csv_path = str(Path(output_path).parent / "chart_data.csv")
            export_chart_data_csv(chart_data, chart_csv_path)

    if output_format == "json" or output_format == "all":
        json_path = output_path if output_format == "json" else str(Path(output_path).parent / "report.json")
        click.echo(f"生成JSON报告: {json_path}")
        from .reports.json_exporter import export_results_json
        export_results_json(results, alarms, json_path, baselines)

    click.echo("报告生成完成!")


@cli.command("alarms")
@click.argument("result_path", type=str)
@click.option(
    "--min-level",
    "-l",
    "min_level",
    type=click.Choice(["WARN", "CRITICAL"]),
    default=None,
    help="最低告警级别"
)
@click.option(
    "--min-days",
    "-d",
    "min_days",
    type=int,
    default=None,
    help="最少持续天数"
)
@click.option(
    "--dept",
    "-D",
    "dept_name",
    type=str,
    default=None,
    help="科室名称（模糊匹配）"
)
@click.option(
    "--sort",
    "-s",
    "sort_by",
    type=click.Choice(["level", "days", "dept", "date"]),
    default="level",
    help="排序字段"
)
@click.option(
    "--top",
    "-n",
    "top_n",
    type=int,
    default=None,
    help="只显示前N条"
)
@click.pass_context
def alarms_command(ctx, result_path: str, min_level: Optional[str], min_days: Optional[int], dept_name: Optional[str], sort_by: str, top_n: Optional[int]):
    """查看和过滤告警

    RESULT_PATH: 检测结果文件路径（JSON格式）或包含告警的JSON文件
    """
    import json
    from pathlib import Path

    click.echo(f"加载告警数据: {result_path}")

    # 加载数据
    if not Path(result_path).exists():
        click.echo(f"错误: 文件不存在 {result_path}", err=True)
        return

    with open(result_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 解析告警
    alarms = []
    if "alarms" in data:
        from .models import Alarm
        alarms = [Alarm(**a) for a in data["alarms"]]
    elif isinstance(data, list):
        from .models import Alarm
        alarms = [Alarm(**a) for a in data]

    if not alarms:
        click.echo("未找到告警数据")
        return

    click.echo(f"共 {len(alarms)} 条告警")

    # 过滤
    from .alarms.filters import filter_alarms
    filtered = filter_alarms(
        alarms,
        min_level=min_level,
        min_days=min_days,
        dept_name=dept_name
    )

    click.echo(f"过滤后: {len(filtered)} 条告警")

    # 排序
    from .alarms.filters import sort_alarms
    sorted_alarms = sort_alarms(filtered, by=sort_by, ascending=False)

    # 限制数量
    if top_n:
        sorted_alarms = sorted_alarms[:top_n]

    # 显示
    click.echo("\n告警列表:")
    click.echo("-" * 80)

    for i, alarm in enumerate(sorted_alarms, 1):
        level_color = "red" if alarm.alarm_level == "CRITICAL" else "yellow"
        level_str = click.style(alarm.alarm_level, fg=level_color)

        click.echo(f"\n{i}. [{level_str}] {alarm.dept_name}")
        click.echo(f"   日期: {alarm.start_date} (持续 {alarm.duration_days} 天)")
        click.echo(f"   描述: {alarm.description}")
        click.echo(f"   建议: {alarm.suggestion}")

    click.echo("\n" + "-" * 80)


def main():
    """CLI入口函数"""
    try:
        cli(obj={})
    except Exception as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()