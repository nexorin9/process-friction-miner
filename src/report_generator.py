"""
报告生成模块 - Report Generator
生成摩擦系数分析报告
"""

import pandas as pd
import json
from typing import Dict, List, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ReportGenerator:
    """摩擦系数分析报告生成器"""

    def __init__(self):
        self.report_sections = []

    def generate_department_report(
        self,
        department_df: pd.DataFrame,
        output_format: str = "json"
    ) -> Dict:
        """
        生成科室分析报告

        Args:
            department_df: 科室摩擦系数 DataFrame
            output_format: 输出格式 (json/markdown/html)

        Returns:
            报告内容
        """
        logger.info("生成科室分析报告...")

        report = {
            "generated_at": datetime.now().isoformat(),
            "summary": self._generate_summary(department_df),
            "department_rankings": self._generate_rankings(department_df),
            "risk_assessment": self._assess_risk_levels(department_df)
        }

        if output_format == "markdown":
            return self._to_markdown(report)
        elif output_format == "html":
            return self._to_html(report)
        else:
            return report

    def _generate_summary(self, df: pd.DataFrame) -> Dict:
        """生成报告摘要"""
        return {
            "total_departments": len(df),
            "avg_friction_overall": round(df["avg_friction"].mean(), 3),
            "max_friction_dept": df.loc[df["avg_friction"].idxmax(), "department"],
            "max_friction_value": round(df["avg_friction"].max(), 3),
            "min_friction_dept": df.loc[df["avg_friction"].idxmin(), "department"],
            "min_friction_value": round(df["avg_friction"].min(), 3),
            "high_risk_count": len(df[df["avg_friction"] > 0.5]),
            "medium_risk_count": len(df[(df["avg_friction"] > 0.3) & (df["avg_friction"] <= 0.5)]),
            "low_risk_count": len(df[df["avg_friction"] <= 0.3])
        }

    def _generate_rankings(self, df: pd.DataFrame) -> List[Dict]:
        """生成科室排名"""
        rankings = []
        for i, row in df.iterrows():
            rankings.append({
                "rank": len(rankings) + 1,
                "department": row["department"],
                "avg_friction": round(row["avg_friction"], 3),
                "case_count": int(row["case_count"])
            })
        return rankings

    def _assess_risk_levels(self, df: pd.DataFrame) -> Dict:
        """风险等级评估"""
        high_risk = df[df["avg_friction"] > 0.5]["department"].tolist()
        medium_risk = df[(df["avg_friction"] > 0.3) & (df["avg_friction"] <= 0.5)]["department"].tolist()
        low_risk = df[df["avg_friction"] <= 0.3]["department"].tolist()

        return {
            "high_risk_departments": high_risk,
            "medium_risk_departments": medium_risk,
            "low_risk_departments": low_risk
        }

    def _to_markdown(self, report: Dict) -> str:
        """转换为 Markdown 格式"""
        md = f"""# 制度执行摩擦系数分析报告

生成时间: {report['generated_at']}

## 摘要

| 指标 | 值 |
|------|-----|
| 参检科室数 | {report['summary']['total_departments']} |
| 平均摩擦系数 | {report['summary']['avg_friction_overall']:.3f} |
| 最高摩擦科室 | {report['summary']['max_friction_dept']} ({report['summary']['max_friction_value']:.3f}) |
| 最低摩擦科室 | {report['summary']['min_friction_dept']} ({report['summary']['min_friction_value']:.3f}) |

## 科室排名（按摩擦系数降序）

| 排名 | 科室 | 摩擦系数 | 案例数 |
|------|------|----------|--------|
"""

        for item in report["department_rankings"]:
            md += f"| {item['rank']} | {item['department']} | {item['avg_friction']:.3f} | {item['case_count']} |\n"

        md += f"""
## 风险评估

### 高风险科室（摩擦系数 > 0.5）
{', '.join(report['risk_assessment']['high_risk_departments']) if report['risk_assessment']['high_risk_departments'] else '无'}

### 中风险科室（0.3 < 摩擦系数 ≤ 0.5）
{', '.join(report['risk_assessment']['medium_risk_departments']) if report['risk_assessment']['medium_risk_departments'] else '无'}

### 低风险科室（摩擦系数 ≤ 0.3）
{', '.join(report['risk_assessment']['low_risk_departments']) if report['risk_assessment']['low_risk_departments'] else '无'}
"""

        return md

    def _to_html(self, report: Dict) -> str:
        """转换为 HTML 格式"""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>制度执行摩擦系数分析报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #4CAF50; color: white; }}
        .high-risk {{ color: red; font-weight: bold; }}
        .medium-risk {{ color: orange; }}
        .low-risk {{ color: green; }}
    </style>
</head>
<body>
    <h1>制度执行摩擦系数分析报告</h1>
    <p>生成时间: {report['generated_at']}</p>

    <h2>摘要</h2>
    <table>
        <tr><th>指标</th><th>值</th></tr>
        <tr><td>参检科室数</td><td>{report['summary']['total_departments']}</td></tr>
        <tr><td>平均摩擦系数</td><td>{report['summary']['avg_friction_overall']:.3f}</td></tr>
        <tr><td>最高摩擦科室</td><td>{report['summary']['max_friction_dept']} ({report['summary']['max_friction_value']:.3f})</td></tr>
        <tr><td>最低摩擦科室</td><td>{report['summary']['min_friction_dept']} ({report['summary']['min_friction_value']:.3f})</td></tr>
    </table>

    <h2>科室排名</h2>
    <table>
        <tr><th>排名</th><th>科室</th><th>摩擦系数</th><th>案例数</th></tr>
"""

        for item in report["department_rankings"]:
            risk_class = "high-risk" if item["avg_friction"] > 0.5 else "medium-risk" if item["avg_friction"] > 0.3 else "low-risk"
            html += f"""        <tr class="{risk_class}">
            <td>{item['rank']}</td>
            <td>{item['department']}</td>
            <td>{item['avg_friction']:.3f}</td>
            <td>{item['case_count']}</td>
        </tr>
"""

        html += """    </table>
</body>
</html>"""

        return html

    def save_report(
        self,
        report: Dict,
        output_path: str,
        format: str = "json"
    ):
        """保存报告到文件"""
        with open(output_path, "w", encoding="utf-8") as f:
            if format == "json":
                json.dump(report, f, ensure_ascii=False, indent=2)
            else:
                f.write(str(report))

        logger.info(f"报告已保存: {output_path}")

    def generate_summary_text(self, department_df: pd.DataFrame) -> str:
        """生成纯文本摘要（用于 CLI 输出）"""
        lines = []
        lines.append("=" * 50)
        lines.append("制度执行摩擦系数分析报告")
        lines.append("=" * 50)
        lines.append("")

        lines.append(f"参检科室数: {len(department_df)}")
        lines.append(f"平均摩擦系数: {department_df['avg_friction'].mean():.3f}")
        lines.append(f"")

        lines.append("科室排名（按摩擦系数降序）:")
        lines.append("-" * 40)
        for i, (_, row) in enumerate(department_df.iterrows()):
            friction = row["avg_friction"]
            risk = "高" if friction > 0.5 else "中" if friction > 0.3 else "低"
            lines.append(
                f"  {i+1:2d}. {row['department']:<15} "
                f"摩擦={friction:.3f} "
                f"[{risk}风险] "
                f"案例={int(row['case_count'])}"
            )

        return "\n".join(lines)
