"""
CLI 入口模块 - Command Line Interface
提供命令行界面调用 Python 核心引擎
"""

import click
import pandas as pd
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.process_discovery import ProcessDiscovery
from src.friction_engine import FrictionEngine
from src.report_generator import ReportGenerator

import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """制度执行摩擦系数挖掘器 - CLI"""
    pass


@cli.command()
@click.option(
    "--event-log",
    "-e",
    required=True,
    type=click.Path(exists=True),
    help="HIS事件日志 CSV 文件路径"
)
@click.option(
    "--process-def",
    "-p",
    type=click.Path(exists=True),
    help="制度流程定义 YAML 文件路径"
)
@click.option(
    "--department",
    "-d",
    default="department",
    help="科室列名（默认: department）"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="output",
    help="输出目录（默认: output）"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["json", "markdown", "html"]),
    default="json",
    help="报告格式（默认: json）"
)
def analyze(event_log, process_def, department, output, format):
    """分析事件日志，计算摩擦系数"""
    click.echo(f"[*] 开始分析事件日志: {event_log}")

    os.makedirs(output, exist_ok=True)

    df = pd.read_csv(event_log)
    click.echo(f"[*] 加载 {len(df)} 条事件记录")

    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])

    standard_flow = [
        "入院", "评估", "检查", "诊断", "治疗", "出院"
    ]

    if process_def:
        click.echo(f"[*] 加载制度流程定义: {process_def}")
        import yaml
        with open(process_def, "r", encoding="utf-8") as f:
            def_config = yaml.safe_load(f)
            standard_flow = def_config.get("activities", standard_flow)

    discovery = ProcessDiscovery()
    case_id_col = "case_id" if "case_id" in df.columns else df.columns[0]
    activity_col = "activity" if "activity" in df.columns else df.columns[1]
    timestamp_col = "timestamp"

    try:
        discovery.discover_from_dataframe(
            df, case_id_col, activity_col, timestamp_col, department
        )
        click.echo("[+] 流程发现完成")
    except Exception as e:
        click.echo(f"[!] 流程发现失败: {e}", err=True)

    engine = FrictionEngine()

    dept_friction = engine.calculate_department_friction(
        df=df,
        case_id_col=case_id_col,
        activity_col=activity_col,
        timestamp_col=timestamp_col,
        department_col=department,
        standard_flow=standard_flow
    )

    click.echo("\n[*] 科室摩擦系数:")
    for i, row in dept_friction.iterrows():
        friction = row["avg_friction"]
        risk = "高" if friction > 0.5 else "中" if friction > 0.3 else "低"
        click.echo(
            f"  {row['department']:<15} 摩擦={friction:.3f} [{risk}风险] "
            f"案例={int(row['case_count'])}"
        )

    report_gen = ReportGenerator()
    report = report_gen.generate_department_report(dept_friction, format)

    report_path = os.path.join(output, f"friction_report.{format}")
    report_gen.save_report(report, report_path, format)
    click.echo(f"\n[+] 报告已保存: {report_path}")

    friction_csv = os.path.join(output, "department_friction.csv")
    dept_friction.to_csv(friction_csv, index=False)
    click.echo(f"[+] 科室摩擦系数 CSV 已保存: {friction_csv}")

    click.echo("\n[*] 生成摩擦系数直方图...")
    hist_path = os.path.join(output, "friction_histogram.png")
    engine.generate_friction_histogram(dept_friction, hist_path)
    click.echo(f"[+] 直方图已保存: {hist_path}")


@cli.command()
@click.option(
    "--event-log",
    "-e",
    required=True,
    type=click.Path(exists=True),
    help="HIS事件日志 CSV 文件路径"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="output/violations.csv",
    help="违规路径输出文件"
)
def detect(event_log, output):
    """检测违规路径"""
    click.echo(f"[*] 检测违规路径: {event_log}")

    df = pd.read_csv(event_log)
    click.echo(f"[*] 加载 {len(df)} 条事件记录")

    from src.analysis.violation_detector import ViolationDetector

    detector = ViolationDetector()
    result = detector.detect(
        df,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp",
        department_col="department",
        resource_col="resource"
    )

    # 将 ViolationDetectionResult 转换为列表格式
    violations = []
    for pattern in result.pattern_details:
        for case_id in pattern.affected_case_ids:
            for ev in pattern.evidence:
                if ev.get("case_id") == case_id:
                    violations.append({
                        "case_id": case_id,
                        "type": pattern.pattern_type,
                        "name": pattern.name,
                        "severity": pattern.severity,
                        "detail": pattern.description
                    })

    click.echo(f"\n[*] 检测到 {result.cases_with_violations} 个病例存在违规 (共{result.total_cases}例，违规率{result.violation_rate:.1%})")
    for v in violations[:10]:
        click.echo(f"  - {v['type']}: case={v['case_id']}, severity={v['severity']}")

    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
    pd.DataFrame(violations).to_csv(output, index=False)
    click.echo(f"\n[+] 违规记录已保存: {output}")


@cli.command()
@click.option(
    "--event-log",
    "-e",
    required=True,
    type=click.Path(exists=True),
    help="HIS事件日志 CSV 文件路径"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="output/heatmap.png",
    help="热力图输出文件"
)
@click.option(
    "--department",
    "-d",
    default="department",
    help="科室列名"
)
def visualize(event_log, output, department):
    """生成摩擦系数可视化图表"""
    click.echo(f"[*] 生成可视化: {event_log}")

    df = pd.read_csv(event_log)

    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)

    from src.visualization.charts import generate_department_heatmap

    heatmap_path = generate_department_heatmap(df, department, output)
    click.echo(f"[+] 热力图已保存: {heatmap_path}")


@cli.command()
@click.option(
    "--report",
    "-r",
    required=True,
    type=click.Path(exists=True),
    help="摩擦系数报告 JSON 文件"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="output/analysis_report.md",
    help="分析报告输出路径"
)
@click.option(
    "--llm-endpoint",
    type=str,
    default=None,
    help="LLM API 端点（可选）"
)
@click.option(
    "--api-key",
    type=str,
    default=None,
    help="LLM API 密钥（可选）"
)
def report(report, output, llm_endpoint, api_key):
    """生成 LLM 叙述性分析报告"""
    click.echo(f"[*] 生成分析报告: {report}")

    import json
    with open(report, "r", encoding="utf-8") as f:
        report_data = json.load(f)

    from src.reporting.llm_reporter import LLMReporter

    llm_reporter = LLMReporter(
        llm_endpoint=llm_endpoint,
        llm_api_key=api_key
    )

    analysis = llm_reporter.generate_department_report(report_data)

    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        f.write(analysis)

    click.echo(f"[+] 分析报告已保存: {output}")


if __name__ == "__main__":
    cli()
