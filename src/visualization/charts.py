"""
图表生成器 - Chart Generator
提供科室摩擦系数热力图、违规类型分布柱状图、典型违规路径桑基图、流程对比图等可视化功能
支持 PNG 和 HTML 交互式图表输出
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend for server environments
import seaborn as sns
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


# 设置中文字体支持
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


class ChartGenerator:
    """
    图表生成器

    提供完整的可视化功能：
    - 违规类型分布柱状图
    - 典型违规路径桑基图
    - 流程对比图（制度流程 vs 实际流程）
    - 科室摩擦系数热力图（增强版）
    - HTML 交互式报告
    """

    # 违规类型中文名称映射
    VIOLATION_TYPE_NAMES = {
        "step_skip": "跳步",
        "order_violation": "顺序违规",
        "backfill": "时间倒填",
        "forgery": "伪造记录",
        "multi_person_sign": "多人同人签",
        "rapid_completion": "可疑快速完成",
        "detour": "绕路"
    }

    # 违规类型颜色映射
    VIOLATION_TYPE_COLORS = {
        "step_skip": "#FF6B6B",
        "order_violation": "#FFA94D",
        "backfill": "#FFE066",
        "forgery": "#C92A2A",
        "multi_person_sign": "#748FFC",
        "rapid_completion": "#A9E34B",
        "detour": "#66D9E8"
    }

    def __init__(self, output_dir: Optional[str] = None):
        """
        初始化图表生成器

        Args:
            output_dir: 输出目录路径（可选）
        """
        self.output_dir = Path(output_dir) if output_dir else None
        if self.output_dir:
            self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_violation_distribution_chart(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (12, 6),
        title: str = "违规类型分布统计"
    ) -> plt.Figure:
        """
        生成违规类型分布柱状图

        Args:
            violation_result: ViolationDetectionResult 违规检测结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        if not violation_result.pattern_counts:
            logger.warning("没有违规数据可可视化")
            fig, ax = plt.subplots(figsize=figsize)
            ax.text(0.5, 0.5, "暂无违规数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        # 准备数据
        pattern_types = list(violation_result.pattern_counts.keys())
        counts = list(violation_result.pattern_counts.values())

        # 转换为中文名称并排序
        labels = [self.VIOLATION_TYPE_NAMES.get(pt, pt) for pt in pattern_types]
        sorted_pairs = sorted(zip(labels, counts, pattern_types), key=lambda x: x[1], reverse=True)
        labels, counts, pattern_types = zip(*sorted_pairs)

        # 获取颜色
        colors = [self.VIOLATION_TYPE_COLORS.get(pt, "#888888") for pt in pattern_types]

        # 创建图表
        fig, ax = plt.subplots(figsize=figsize)

        # 绘制水平柱状图
        bars = ax.barh(labels, counts, color=colors, edgecolor="white", linewidth=0.5)

        # 添加数值标签
        for bar, count in zip(bars, counts):
            ax.text(
                count + max(counts) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"{count}",
                va="center",
                fontsize=10
            )

        # 设置标题和标签
        ax.set_xlabel("违规次数", fontsize=11)
        ax.set_ylabel("违规类型", fontsize=11)
        ax.set_title(title, fontsize=13, fontweight="bold")

        # 添加网格线
        ax.grid(axis="x", alpha=0.3, linestyle="--")

        # 设置x轴范围
        ax.set_xlim(0, max(counts) * 1.15 if counts else 1)

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"违规类型分布图已保存: {output_path}")

        return fig

    def generate_department_violation_ranking_chart(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (12, 6),
        title: str = "科室违规排行"
    ) -> plt.Figure:
        """
        生成科室违规排行柱状图

        Args:
            violation_result: ViolationDetectionResult 违规检测结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        if not violation_result.department_violation_ranking:
            logger.warning("没有科室违规数据可可视化")
            fig, ax = plt.subplots(figsize=figsize)
            ax.text(0.5, 0.5, "暂无科室违规数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        # 准备数据
        ranking_data = violation_result.department_violation_ranking[:10]  # 取前10
        departments = [r[0] for r in ranking_data]
        violations = [r[1] for r in ranking_data]
        rates = [r[2] * 100 for r in ranking_data]  # 转换为百分比

        # 创建图表
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize, gridspec_kw={'width_ratios': [2, 1]})

        # 左图：违规次数柱状图
        colors = plt.cm.Reds(np.linspace(0.8, 0.3, len(departments)))
        bars = ax1.barh(departments, violations, color=colors, edgecolor="white", linewidth=0.5)

        for bar, count in zip(bars, violations):
            ax1.text(
                count + max(violations) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"{count}",
                va="center",
                fontsize=9
            )

        ax1.set_xlabel("违规次数", fontsize=11)
        ax1.set_ylabel("科室", fontsize=11)
        ax1.set_title("科室违规次数排行", fontsize=12, fontweight="bold")
        ax1.grid(axis="x", alpha=0.3, linestyle="--")
        ax1.set_xlim(0, max(violations) * 1.15 if violations else 1)

        # 右图：违规率饼图
        if rates:
            ax2.pie(
                rates,
                labels=departments,
                autopct='%1.1f%%',
                colors=colors,
                startangle=90
            )
            ax2.set_title("科室违规率分布", fontsize=12, fontweight="bold")

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"科室违规排行图已保存: {output_path}")

        return fig

    def generate_sankey_diagram(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (16, 10),
        title: str = "典型违规路径桑基图"
    ) -> plt.Figure:
        """
        生成典型违规路径桑基图

        显示从违规类型到具体违规路径的流向

        Args:
            violation_result: ViolationDetectionResult 违规检测结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        try:
            import plotly.graph_objects as go
            from plotly.subplots import make_subplots
            has_plotly = True
        except ImportError:
            has_plotly = False
            logger.warning("plotly 未安装，将生成简化的静态桑基图")

        if not violation_result.typical_violation_paths:
            logger.warning("没有违规路径数据可可视化")
            fig, ax = plt.subplots(figsize=figsize)
            ax.text(0.5, 0.5, "暂无违规路径数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        if has_plotly:
            # 使用 Plotly 生成交互式桑基图
            return self._generate_plotly_sankey(violation_result, output_path, figsize, title)
        else:
            # 使用 Matplotlib 生成简化版本
            return self._generate_matplotlib_sankey(violation_result, output_path, figsize, title)

    def _generate_plotly_sankey(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (16, 10),
        title: str = "典型违规路径桑基图"
    ) -> plt.Figure:
        """使用 Plotly 生成交互式桑基图"""
        import plotly.graph_objects as go

        # 收集所有节点
        nodes = []
        node_labels = []
        node_colors = []

        # 添加违规类型节点
        violation_types_in_paths = set()
        for path in violation_result.typical_violation_paths[:5]:
            for ptype in path.pattern_types:
                violation_types_in_paths.add(ptype)

        # 添加源头节点（违规类型）
        type_nodes = list(violation_types_in_paths)
        for ptype in type_nodes:
            node_labels.append(self.VIOLATION_TYPE_NAMES.get(ptype, ptype))
            node_colors.append(self.VIOLATION_TYPE_COLORS.get(ptype, "#888888"))

        # 添加路径节点（违规路径片段）
        path_labels = []
        for i, path in enumerate(violation_result.typical_violation_paths[:5]):
            path_label = f"路径{i+1}: {'->'.join(path.path_sequence[:3])}..."
            path_labels.append(path_label)
            node_labels.append(path_label)
            node_colors.append("#5B8C5A")  # 绿色表示路径

        # 添加目标节点（病例数）
        case_nodes = []
        for i, path in enumerate(violation_result.typical_violation_paths[:5]):
            case_label = f"涉及{path.occurrence_count}例"
            case_nodes.append(case_label)
            node_labels.append(case_label)
            node_colors.append("#E8A87C")  # 橙色表示病例

        # 创建源、目标和值
        sources = []
        targets = []
        values = []
        link_colors = []

        # 从违规类型到路径
        type_to_path = {}
        for i, path in enumerate(violation_result.typical_violation_paths[:5]):
            for ptype in path.pattern_types:
                if ptype not in type_to_path:
                    type_to_path[ptype] = []
                type_to_path[ptype].append(i)

        for ptype, path_indices in type_to_path.items():
            type_idx = type_nodes.index(ptype)
            for path_idx in path_indices:
                path_node_idx = len(type_nodes) + path_idx
                case_node_idx = len(type_nodes) + len(path_labels) + path_idx
                sources.extend([type_idx, path_node_idx])
                targets.extend([path_node_idx, case_node_idx])
                values.extend([path.occurrence_count, path.occurrence_count])
                # 将 hex 颜色转换为 rgba 格式（添加透明度）
                base_color = self.VIOLATION_TYPE_COLORS.get(ptype, "#888888")
                link_colors.append(self._hex_to_rgba(base_color, 0.5))

        # 创建桑基图
        fig = go.Figure(data=[go.Sankey(
            node=dict(
                pad=15,
                thickness=20,
                line=dict(color="black", width=0.5),
                label=node_labels,
                color=node_colors
            ),
            link=dict(
                source=sources,
                target=targets,
                value=values,
                color=link_colors
            )
        )])

        fig.update_layout(
            title_text=title,
            font_size=10,
            width=figsize[0] * 100,
            height=figsize[1] * 100
        )

        if output_path:
            # 优先保存为 HTML（交互式），如需要 PNG 可安装 kaleido
            html_path = output_path if output_path.endswith('.html') else output_path + '.html'
            fig.write_html(html_path)
            logger.info(f"桑基图已保存: {html_path}")
            # 如果不是以 .html 结尾，也尝试保存 PNG（可能失败如果没有 kaleido）
            if not output_path.endswith('.html'):
                try:
                    fig.write_image(output_path)
                    logger.info(f"桑基图 PNG 已保存: {output_path}")
                except ValueError as e:
                    logger.warning(f"PNG 导出需要 kaleido 包，已保存 HTML: {html_path}")

        # 转换为 matplotlib figure 用于返回
        fig_matplotlib = plt.figure(figsize=figsize)
        plt.text(0.5, 0.5, "交互式桑基图已保存至 HTML", ha='center', va='center', fontsize=14)
        plt.axis('off')
        return fig_matplotlib

    def _generate_matplotlib_sankey(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (16, 10),
        title: str = "典型违规路径分布"
    ) -> plt.Figure:
        """使用 Matplotlib 生成简化的桑基图（堆叠柱状图）"""
        fig, ax = plt.subplots(figsize=figsize)

        # 收集数据
        paths = violation_result.typical_violation_paths[:8]

        if not paths:
            ax.text(0.5, 0.5, "暂无违规路径数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        # 创建路径标签
        path_labels = [f"路径{i+1}" for i in range(len(paths))]
        occurrences = [p.occurrence_count for p in paths]

        # 获取各路径的主要违规类型
        path_types = []
        for p in paths:
            if p.pattern_types:
                main_type = p.pattern_types[0]
                path_types.append(self.VIOLATION_TYPE_NAMES.get(main_type, main_type))
            else:
                path_types.append("未知")

        # 颜色映射
        unique_types = list(set(path_types))
        type_colors = {t: plt.cm.Set2(i / max(len(unique_types), 1))
                      for i, t in enumerate(unique_types)}
        colors = [type_colors[t] for t in path_types]

        # 绘制水平柱状图
        y_pos = np.arange(len(paths))
        bars = ax.barh(y_pos, occurrences, color=colors, edgecolor="white", linewidth=0.5)

        # 添加路径标签
        ax.set_yticks(y_pos)
        ax.set_yticklabels(path_labels)

        # 添加数值标签
        for bar, occ, ptype in zip(bars, occurrences, path_types):
            ax.text(
                occ + max(occurrences) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"{occ}例 ({ptype})",
                va="center",
                fontsize=9
            )

        # 添加图例
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor=type_colors[t], label=t)
            for t in unique_types
        ]
        ax.legend(handles=legend_elements, loc="lower right", fontsize=9)

        ax.set_xlabel("出现次数", fontsize=11)
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.grid(axis="x", alpha=0.3, linestyle="--")
        ax.set_xlim(0, max(occurrences) * 1.25 if occurrences else 1)

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"违规路径图已保存: {output_path}")

        return fig

    def generate_process_comparison_chart(
        self,
        process_result=None,
        standard_activities: Optional[List[str]] = None,
        actual_variants: Optional[Dict[str, int]] = None,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (16, 8),
        title: str = "制度流程 vs 实际执行对比"
    ) -> plt.Figure:
        """
        生成流程对比图（制度流程 vs 实际流程并行展示）

        Args:
            process_result: ProcessMiningResult 流程挖掘结果（可选）
            standard_activities: 标准流程活动列表（可选）
            actual_variants: 实际流程变体及频次（可选）
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize)

        # 左侧：标准流程
        if standard_activities:
            self._draw_process_flow(
                ax1,
                standard_activities,
                title="制度标准流程",
                color="#4CAF50"
            )
        else:
            ax1.text(0.5, 0.5, "暂无标准流程定义", ha='center', va='center', fontsize=12)
            ax1.axis('off')

        # 右侧：实际执行流程（Top 变体）
        if actual_variants:
            top_variants = sorted(actual_variants.items(), key=lambda x: x[1], reverse=True)[:7]
            variant_labels = [f"{v[0][:15]}... ({v[1]}例)" if len(v[0]) > 15
                            else f"{v[0]} ({v[1]}例)" for v in top_variants]
            variant_counts = [v[1] for v in top_variants]

            colors = plt.cm.Blues(np.linspace(0.8, 0.3, len(variant_labels)))
            bars = ax2.barh(variant_labels, variant_counts, color=colors, edgecolor="white")

            for bar, count in zip(bars, variant_counts):
                ax2.text(
                    count + max(variant_counts) * 0.01,
                    bar.get_y() + bar.get_height() / 2,
                    f"{count}",
                    va="center",
                    fontsize=9
                )

            ax2.set_xlabel("病例数", fontsize=11)
            ax2.set_title("实际执行流程 Top 变体", fontsize=12, fontweight="bold")
            ax2.grid(axis="x", alpha=0.3, linestyle="--")
            ax2.set_xlim(0, max(variant_counts) * 1.15 if variant_counts else 1)
        elif process_result and hasattr(process_result, 'variants'):
            # 从 process_result 提取变体
            variants = process_result.variants
            if variants:
                top_variants = sorted(variants.items(), key=lambda x: x[1], reverse=True)[:7]
                variant_labels = [f"变体{i+1}" for i in range(len(top_variants))]
                variant_counts = [v[1] for v in top_variants]

                colors = plt.cm.Blues(np.linspace(0.8, 0.3, len(variant_labels)))
                bars = ax2.barh(variant_labels, variant_counts, color=colors, edgecolor="white")

                for bar, count, (path, _) in zip(bars, variant_counts, top_variants):
                    label = f"{path[:30]}..." if len(path) > 30 else path
                    ax2.text(
                        count + max(variant_counts) * 0.01,
                        bar.get_y() + bar.get_height() / 2,
                        f"{count}",
                        va="center",
                        fontsize=9
                    )

                ax2.set_xlabel("病例数", fontsize=11)
                ax2.set_title("实际执行流程 Top 变体", fontsize=12, fontweight="bold")
                ax2.grid(axis="x", alpha=0.3, linestyle="--")
        else:
            ax2.text(0.5, 0.5, "暂无实际执行数据", ha='center', va='center', fontsize=12)
            ax2.axis('off')

        fig.suptitle(title, fontsize=14, fontweight="bold", y=1.02)
        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"流程对比图已保存: {output_path}")

        return fig

    def _draw_process_flow(
        self,
        ax,
        activities: List[str],
        title: str,
        color: str = "#4CAF50"
    ) -> None:
        """绘制流程图"""
        ax.set_xlim(0, 10)
        ax.set_ylim(-0.5, len(activities) - 0.5)

        for i, activity in enumerate(activities):
            # 绘制节点
            circle = plt.Circle((5, i), 0.4, color=color, ec=color, linewidth=2)
            ax.add_patch(circle)
            ax.text(5, i, f"{i+1}", ha='center', va='center', fontsize=10, color='white', fontweight='bold')
            ax.text(6, i, activity, ha='left', va='center', fontsize=10)

            # 绘制连接箭头
            if i < len(activities) - 1:
                ax.annotate(
                    '',
                    xy=(5, i - 0.6),
                    xytext=(5, i + 0.6),
                    arrowprops=dict(arrowstyle='->', color=color, lw=1.5)
                )

        ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
        ax.axis('off')

    def generate_friction_heatmap(
        self,
        friction_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (12, 8),
        title: str = "科室摩擦维度热力图"
    ) -> plt.Figure:
        """
        生成科室摩擦维度热力图（seaborn）

        Args:
            friction_result: FrictionAnalysisResult 摩擦分析结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        if not friction_result.department_results:
            logger.warning("没有摩擦数据可可视化")
            fig, ax = plt.subplots(figsize=figsize)
            ax.text(0.5, 0.5, "暂无摩擦数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        # 准备数据
        departments = [d.department for d in friction_result.department_results]
        dimensions = ["avg_step_missing", "avg_order_violation", "avg_time_anomaly", "avg_forgery"]
        dimension_labels = ["步骤缺失", "顺序违规", "时间异常", "记录伪造"]

        data = np.array([
            [getattr(d, dim) for dim in dimensions]
            for d in friction_result.department_results
        ])

        # 创建 DataFrame
        df = pd.DataFrame(data, index=departments, columns=dimension_labels)

        # 创建热力图
        fig, ax = plt.subplots(figsize=figsize)

        sns.heatmap(
            df,
            annot=True,
            fmt=".3f",
            cmap="YlOrRd",
            vmin=0,
            vmax=1,
            ax=ax,
            cbar_kws={"label": "摩擦分数"}
        )

        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xlabel("摩擦维度", fontsize=11)
        ax.set_ylabel("科室", fontsize=11)

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"摩擦热力图已保存: {output_path}")

        return fig

    def generate_high_risk_cases_chart(
        self,
        violation_result,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (14, 8),
        title: str = "高风险病例分析"
    ) -> plt.Figure:
        """
        生成高风险病例分析图表

        Args:
            violation_result: ViolationDetectionResult 违规检测结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸
            title: 图表标题

        Returns:
            matplotlib Figure 对象
        """
        if not violation_result.high_risk_cases:
            logger.warning("没有高风险病例数据可可视化")
            fig, ax = plt.subplots(figsize=figsize)
            ax.text(0.5, 0.5, "暂无高风险病例数据", ha='center', va='center', fontsize=14)
            ax.axis('off')
            return fig

        # 准备数据
        cases = violation_result.high_risk_cases[:15]  # 取前15个
        case_ids = [c["case_id"] for c in cases]
        violation_counts = [c["violation_count"] for c in cases]
        departments = [c["department"] for c in cases]

        # 严重程度颜色映射
        severity_colors = {
            "critical": "#C92A2A",
            "high": "#FF6B6B",
            "medium": "#FFA94D",
            "low": "#FFE066"
        }
        colors = [severity_colors.get(c["severity"], "#888888") for c in cases]

        # 创建图表
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize, gridspec_kw={'width_ratios': [3, 1]})

        # 左图：高风险病例柱状图
        y_pos = np.arange(len(case_ids))
        bars = ax1.barh(y_pos, violation_counts, color=colors, edgecolor="white", linewidth=0.5)

        ax1.set_yticks(y_pos)
        ax1.set_yticklabels([f"{cid} ({dept})" for cid, dept in zip(case_ids, departments)], fontsize=8)
        ax1.set_xlabel("违规次数", fontsize=11)
        ax1.set_title("高风险病例排行", fontsize=12, fontweight="bold")
        ax1.grid(axis="x", alpha=0.3, linestyle="--")

        # 添加数值标签
        for bar, count in zip(bars, violation_counts):
            ax1.text(
                count + max(violation_counts) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"{count}",
                va="center",
                fontsize=8
            )

        # 右图：严重程度分布饼图
        severity_counts = {}
        for c in cases:
            sev = c["severity"]
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        if severity_counts:
            labels = [f"{k}: {v}例" for k, v in severity_counts.items()]
            pie_colors = [severity_colors.get(k, "#888888") for k in severity_counts.keys()]
            ax2.pie(severity_counts.values(), labels=labels, colors=pie_colors, autopct='%1.0f%%', startangle=90)
            ax2.set_title("严重程度分布", fontsize=12, fontweight="bold")

        fig.suptitle(title, fontsize=14, fontweight="bold", y=1.02)
        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"高风险病例图已保存: {output_path}")

        return fig

    def generate_html_report(
        self,
        friction_result=None,
        violation_result=None,
        output_path: str = "report.html",
        title: str = "制度执行摩擦系数分析报告"
    ) -> str:
        """
        生成 HTML 交互式报告

        Args:
            friction_result: FrictionAnalysisResult 摩擦分析结果
            violation_result: ViolationDetectionResult 违规检测结果
            output_path: 输出 HTML 文件路径
            title: 报告标题

        Returns:
            生成的 HTML 文件路径
        """
        try:
            import plotly.graph_objects as go
            from plotly.subplots import make_subplots
            import plotly.express as px
            has_plotly = True
        except ImportError:
            has_plotly = False
            logger.warning("plotly 未安装，HTML 报告将仅包含静态图表")

        html_content = self._generate_html_template(title, friction_result, violation_result)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logger.info(f"HTML 报告已生成: {output_path}")
        return output_path

    def _generate_html_template(
        self,
        title: str,
        friction_result,
        violation_result
    ) -> str:
        """生成 HTML 报告模板"""
        # 准备统计数据
        total_cases = 0
        total_departments = 0
        overall_friction = 0.0
        violation_rate = 0.0

        if friction_result:
            total_cases = friction_result.total_cases
            total_departments = friction_result.total_departments
            overall_friction = friction_result.overall_friction

        if violation_result:
            violation_rate = violation_result.violation_rate

        # 生成科室表格 HTML
        dept_table_html = ""
        if friction_result and friction_result.department_results:
            rows = []
            for d in friction_result.department_results:
                friction_level = self._get_friction_level(d.overall_friction)
                rows.append(f"""
                    <tr>
                        <td>{d.department}</td>
                        <td>{d.overall_friction:.3f}</td>
                        <td><span class="level-{friction_level}">{friction_level}</span></td>
                        <td>{d.total_cases}</td>
                        <td>{d.friction_cases}</td>
                        <td>{d.avg_step_missing:.3f}</td>
                        <td>{d.avg_order_violation:.3f}</td>
                        <td>{d.avg_time_anomaly:.3f}</td>
                        <td>{d.avg_forgery:.3f}</td>
                    </tr>
                """)
            dept_table_html = "".join(rows)

        # 生成违规类型表格 HTML
        violation_table_html = ""
        if violation_result and violation_result.pattern_details:
            rows = []
            for p in violation_result.pattern_details:
                rows.append(f"""
                    <tr>
                        <td>{p.name}</td>
                        <td>{p.description}</td>
                        <td>{p.occurrence_count}</td>
                        <td><span class="severity-{p.severity}">{p.severity}</span></td>
                    </tr>
                """)
            violation_table_html = "".join(rows)

        html = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        body {{
            font-family: "Microsoft YaHei", Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #333;
            border-bottom: 3px solid #4CAF50;
            padding-bottom: 10px;
        }}
        h2 {{
            color: #555;
            margin-top: 30px;
            border-left: 4px solid #4CAF50;
            padding-left: 10px;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}
        .card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
        }}
        .card.green {{ background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }}
        .card.orange {{ background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }}
        .card.blue {{ background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); }}
        .card h3 {{ margin: 0; font-size: 14px; opacity: 0.9; }}
        .card .value {{ font-size: 32px; font-weight: bold; margin: 10px 0; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background-color: #4CAF50;
            color: white;
        }}
        tr:hover {{
            background-color: #f5f5f5;
        }}
        .level-low {{ color: #4CAF50; font-weight: bold; }}
        .level-medium {{ color: #FF9800; font-weight: bold; }}
        .level-high {{ color: #F44336; font-weight: bold; }}
        .level-critical {{ color: #9C27B0; font-weight: bold; }}
        .severity-low {{ color: #4CAF50; }}
        .severity-medium {{ color: #FF9800; }}
        .severity-high {{ color: #F44336; }}
        .severity-critical {{ color: #9C27B0; font-weight: bold; }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            text-align: center;
            color: #888;
            font-size: 12px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{title}</h1>

        <div class="summary-cards">
            <div class="card green">
                <h3>分析病例总数</h3>
                <div class="value">{total_cases}</div>
            </div>
            <div class="card blue">
                <h3>涉及科室数</h3>
                <div class="value">{total_departments}</div>
            </div>
            <div class="card orange">
                <h3>全院摩擦系数</h3>
                <div class="value">{overall_friction:.3f}</div>
            </div>
            <div class="card">
                <h3>违规率</h3>
                <div class="value">{violation_rate:.1%}</div>
            </div>
        </div>

        <h2>科室摩擦系数详情</h2>
        <table>
            <thead>
                <tr>
                    <th>科室</th>
                    <th>摩擦系数</th>
                    <th>摩擦等级</th>
                    <th>总病例</th>
                    <th>摩擦病例</th>
                    <th>步骤缺失</th>
                    <th>顺序违规</th>
                    <th>时间异常</th>
                    <th>记录伪造</th>
                </tr>
            </thead>
            <tbody>
                {dept_table_html or '<tr><td colspan="9">暂无数据</td></tr>'}
            </tbody>
        </table>

        <h2>违规类型统计</h2>
        <table>
            <thead>
                <tr>
                    <th>违规类型</th>
                    <th>描述</th>
                    <th>出现次数</th>
                    <th>严重程度</th>
                </tr>
            </thead>
            <tbody>
                {violation_table_html or '<tr><td colspan="4">暂无数据</td></tr>'}
            </tbody>
        </table>

        <div class="footer">
            <p>制度执行摩擦系数挖掘器 - Process Friction Miner</p>
            <p>生成时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>
    </div>
</body>
</html>
        """
        return html

    def _get_friction_level(self, friction: float) -> str:
        """获取摩擦等级"""
        if friction <= 0.2:
            return "低"
        elif friction <= 0.4:
            return "中"
        elif friction <= 0.6:
            return "高"
        else:
            return "严重"

    def _hex_to_rgba(self, hex_color: str, alpha: float = 1.0) -> str:
        """将 hex 颜色转换为 rgba 格式"""
        hex_color = hex_color.lstrip('#')
        if len(hex_color) == 6:
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
            return f'rgba({r},{g},{b},{alpha})'
        return hex_color


# 便捷函数

def generate_violation_distribution_chart(
    violation_result,
    output_path: Optional[str] = None,
    **kwargs
) -> plt.Figure:
    """
    便捷函数：生成违规类型分布柱状图
    """
    generator = ChartGenerator()
    return generator.generate_violation_distribution_chart(
        violation_result, output_path, **kwargs
    )


def generate_sankey_diagram(
    violation_result,
    output_path: Optional[str] = None,
    **kwargs
) -> plt.Figure:
    """
    便捷函数：生成桑基图
    """
    generator = ChartGenerator()
    return generator.generate_sankey_diagram(violation_result, output_path, **kwargs)


def generate_process_comparison_chart(
    process_result=None,
    standard_activities: Optional[List[str]] = None,
    actual_variants: Optional[Dict[str, int]] = None,
    output_path: Optional[str] = None,
    **kwargs
) -> plt.Figure:
    """
    便捷函数：生成流程对比图
    """
    generator = ChartGenerator()
    return generator.generate_process_comparison_chart(
        process_result, standard_activities, actual_variants, output_path, **kwargs
    )


def generate_html_report(
    friction_result=None,
    violation_result=None,
    output_path: str = "report.html",
    **kwargs
) -> str:
    """
    便捷函数：生成 HTML 报告
    """
    generator = ChartGenerator()
    return generator.generate_html_report(
        friction_result, violation_result, output_path, **kwargs
    )


def generate_department_heatmap(
    df: pd.DataFrame,
    department_col: str = "department",
    output_path: str = "output/heatmap.png",
    **kwargs
) -> str:
    """
    便捷函数：生成科室摩擦系数热力图

    Args:
        df: 事件日志 DataFrame
        department_col: 科室列名
        output_path: 输出路径

    Returns:
        输出文件路径
    """
    from src.analysis.friction_calculator import FrictionCalculator
    from src.config.process_definition import get_default_hospitalization_process

    # 计算摩擦系数
    calculator = FrictionCalculator()
    process_def = get_default_hospitalization_process()

    friction_result = calculator.analyze(
        df,
        process_definition=process_def,
        department_col=department_col,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp"
    )

    # 生成热力图
    generator = ChartGenerator()
    generator.generate_friction_heatmap(friction_result, output_path, **kwargs)
    return output_path


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 添加项目路径
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    logging.basicConfig(level=logging.INFO)

    from src.data.his_event_generator import HISEventGenerator
    from src.config.process_definition import get_default_hospitalization_process
    from src.analysis.friction_calculator import FrictionCalculator
    from src.analysis.violation_detector import ViolationDetector

    # 生成测试数据
    print("生成测试事件日志...")
    generator = HISEventGenerator(seed=42)
    df = generator.generate_event_log(
        num_cases=100,
        compliant_ratio=0.4,
        mild_ratio=0.3,
        moderate_ratio=0.2,
        severe_ratio=0.1
    )

    # 获取流程定义
    process_def = get_default_hospitalization_process()

    # 计算摩擦系数
    print("\n计算摩擦系数...")
    calculator = FrictionCalculator()
    friction_result = calculator.analyze(
        df,
        process_definition=process_def,
        department_col="department",
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp"
    )

    # 检测违规
    print("\n检测违规模式...")
    detector = ViolationDetector(process_definition=process_def)
    violation_result = detector.detect(
        df,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp",
        department_col="department",
        resource_col="resource"
    )

    # 生成图表
    print("\n生成可视化图表...")
    output_dir = Path("data/charts")
    output_dir.mkdir(parents=True, exist_ok=True)

    chart_gen = ChartGenerator(output_dir=str(output_dir))

    # 1. 违规类型分布图
    chart_gen.generate_violation_distribution_chart(
        violation_result,
        output_path=str(output_dir / "violation_distribution.png")
    )
    print("  - 违规类型分布图已生成")

    # 2. 科室违规排行图
    chart_gen.generate_department_violation_ranking_chart(
        violation_result,
        output_path=str(output_dir / "department_violation_ranking.png")
    )
    print("  - 科室违规排行图已生成")

    # 3. 桑基图
    chart_gen.generate_sankey_diagram(
        violation_result,
        output_path=str(output_dir / "violation_sankey.png")
    )
    print("  - 违规路径桑基图已生成")

    # 4. 摩擦热力图
    chart_gen.generate_friction_heatmap(
        friction_result,
        output_path=str(output_dir / "friction_heatmap.png")
    )
    print("  - 摩擦热力图已生成")

    # 5. 高风险病例图
    chart_gen.generate_high_risk_cases_chart(
        violation_result,
        output_path=str(output_dir / "high_risk_cases.png")
    )
    print("  - 高风险病例图已生成")

    # 6. 流程对比图
    chart_gen.generate_process_comparison_chart(
        standard_activities=["入院登记", "入院评估", "血常规检查", "生化检查", "影像检查", "术前评估", "手术", "用药治疗", "出院评估", "出院办理"],
        actual_variants={"入院登记->入院评估->血常规检查->生化检查->影像检查->术前评估->手术->用药治疗->出院评估->出院办理": 55},
        output_path=str(output_dir / "process_comparison.png")
    )
    print("  - 流程对比图已生成")

    # 7. HTML 报告
    chart_gen.generate_html_report(
        friction_result=friction_result,
        violation_result=violation_result,
        output_path=str(output_dir / "report.html")
    )
    print("  - HTML 报告已生成")

    print(f"\n所有图表已保存到 {output_dir} 目录")