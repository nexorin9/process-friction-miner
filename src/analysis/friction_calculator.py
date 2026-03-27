"""
摩擦系数计算引擎 - Friction Coefficient Calculator
计算科室级和个人级制度执行摩擦系数，识别违规模式
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend for server environments

logger = logging.getLogger(__name__)


@dataclass
class FrictionDimension:
    """摩擦维度定义"""
    name: str                           # 维度名称
    weight: float                        # 权重
    description: str                     # 描述

    # 各维度统计
    case_count: int = 0                 # 涉及该维度的病例数
    total_violations: int = 0           # 总违规次数
    severity_scores: List[float] = field(default_factory=list)  # 严重度分数列表


@dataclass
class CaseFrictionResult:
    """单病例摩擦分析结果"""
    case_id: str
    department: str

    # 各维度摩擦分数 (0-1)
    step_missing_score: float = 0.0      # 步骤缺失分数
    order_violation_score: float = 0.0   # 顺序违规分数
    time_anomaly_score: float = 0.0       # 时间异常分数
    forgery_score: float = 0.0           # 伪造记录分数

    # 综合摩擦系数
    overall_friction: float = 0.0        # 综合摩擦系数 (0-1, 1表示完全摩擦)

    # 详细违规信息
    missing_steps: List[str] = field(default_factory=list)       # 缺失的必检步骤
    order_violations: List[Tuple[str, str]] = field(default_factory=list)  # 顺序违规 (实际顺序, 应有顺序)
    time_anomalies: List[Dict] = field(default_factory=list)    # 时间异常事件
    forgery_indicators: List[str] = field(default_factory=list)  # 伪造指标

    # 病例元数据
    case_length: int = 0                 # 病例事件数
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


@dataclass
class DepartmentFrictionResult:
    """科室级摩擦分析结果"""
    department: str

    # 综合摩擦系数
    overall_friction: float = 0.0

    # 各维度平均分数
    avg_step_missing: float = 0.0
    avg_order_violation: float = 0.0
    avg_time_anomaly: float = 0.0
    avg_forgery: float = 0.0

    # 统计信息
    total_cases: int = 0
    friction_cases: int = 0              # 存在摩擦的病例数
    high_friction_cases: int = 0         # 高摩擦病例数 (摩擦系数 > 0.5)

    # 摩擦分布 (用于直方图)
    friction_distribution: Dict[str, int] = field(default_factory=dict)  # "low", "medium", "high", "critical"

    # 违规统计
    top_violations: List[Tuple[str, int]] = field(default_factory=list)  # (违规描述, 次数)
    case_results: List[CaseFrictionResult] = field(default_factory=list)


@dataclass
class FrictionAnalysisResult:
    """完整摩擦分析结果"""
    # 整体统计
    total_cases: int = 0
    total_departments: int = 0
    overall_friction: float = 0.0       # 全院摩擦系数

    # 科室级结果
    department_results: List[DepartmentFrictionResult] = field(default_factory=list)

    # 高风险科室排行
    high_risk_departments: List[Tuple[str, float]] = field(default_factory=list)  # (科室, 摩擦系数)

    # 违规类型分布
    violation_type_distribution: Dict[str, int] = field(default_factory=dict)

    # 摩擦维度权重配置
    weights: Dict[str, float] = field(default_factory=dict)

    # 详细病例结果 (可选, 用于深入分析)
    case_results: List[CaseFrictionResult] = field(default_factory=list)


class FrictionCalculator:
    """
    摩擦系数计算引擎

    核心算法：基于制度执行偏离度计算摩擦系数
    摩擦系数 = Σ(维度分数 × 维度权重) / Σ权重

    维度：
    - 步骤缺失：跳过必检项目的程度
    - 顺序违规：违反标准流程顺序的程度
    - 时间异常：时间倒填、异常间隔等
    - 记录伪造：可疑的记录模式
    """

    # 默认权重配置
    DEFAULT_WEIGHTS = {
        "step_missing": 0.35,      # 步骤缺失权重
        "order_violation": 0.30,  # 顺序违规权重
        "time_anomaly": 0.20,     # 时间异常权重
        "forgery": 0.15          # 伪造记录权重
    }

    # 摩擦等级阈值
    FRICTION_LEVELS = {
        "low": (0.0, 0.2),        # 低摩擦
        "medium": (0.2, 0.4),     # 中度摩擦
        "high": (0.4, 0.6),       # 高摩擦
        "critical": (0.6, 1.0)    # 严重摩擦
    }

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        """
        初始化摩擦系数计算引擎

        Args:
            weights: 维度权重配置，若为None则使用默认权重
        """
        self.weights = weights or self.DEFAULT_WEIGHTS.copy()
        self._validate_weights()

    def _validate_weights(self):
        """验证权重配置是否合法"""
        total = sum(self.weights.values())
        if abs(total - 1.0) > 0.001:
            logger.warning(f"权重之和 {total:.3f} 不等于1，已自动归一化")
            for key in self.weights:
                self.weights[key] /= total

    def analyze(
        self,
        event_log: pd.DataFrame,
        process_definition=None,  # ProcessDefinition from config
        department_col: str = "department",
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        include_individual: bool = False
    ) -> FrictionAnalysisResult:
        """
        分析事件日志的摩擦系数

        Args:
            event_log: 事件日志 DataFrame
            process_definition: 流程定义对象（可选，用于识别必检项目）
            department_col: 科室列名
            case_id_col: 案例ID列名
            activity_col: 活动列名
            timestamp_col: 时间戳列名
            include_individual: 是否包含个人级摩擦分析

        Returns:
            FrictionAnalysisResult: 摩擦分析结果
        """
        logger.info(f"开始摩擦系数分析: {len(event_log)} 条事件")

        # 确保时间戳列是datetime类型
        df = event_log.copy()
        if timestamp_col in df.columns:
            df[timestamp_col] = pd.to_datetime(df[timestamp_col])

        # 获取必检项目列表
        required_activities = self._get_required_activities(process_definition)

        # 获取标准顺序约束
        standard_order = self._get_standard_order(process_definition)

        # 分析每个病例
        case_results = []
        department_cases: Dict[str, List[CaseFrictionResult]] = {}

        for case_id in df[case_id_col].unique():
            case_df = df[df[case_id_col] == case_id].sort_values(timestamp_col)

            if len(case_df) == 0:
                continue

            case_result = self._analyze_case(
                case_df,
                case_id,
                required_activities,
                standard_order,
                activity_col,
                timestamp_col,
                department_col
            )

            case_results.append(case_result)

            # 按科室分组
            dept = case_result.department
            if dept not in department_cases:
                department_cases[dept] = []
            department_cases[dept].append(case_result)

        # 计算科室级结果
        department_results = []
        high_risk_departments = []

        for dept, cases in department_cases.items():
            dept_result = self._aggregate_department_results(dept, cases)
            department_results.append(dept_result)

            if dept_result.overall_friction > 0.3:
                high_risk_departments.append((dept, dept_result.overall_friction))

        # 按摩擦系数排序
        high_risk_departments.sort(key=lambda x: x[1], reverse=True)

        # 计算全院摩擦系数
        overall_friction = np.mean([r.overall_friction for r in department_results]) if department_results else 0.0

        # 统计违规类型分布
        violation_distribution = self._count_violation_types(case_results)

        result = FrictionAnalysisResult(
            total_cases=len(case_results),
            total_departments=len(department_results),
            overall_friction=overall_friction,
            department_results=department_results,
            high_risk_departments=high_risk_departments,
            violation_type_distribution=violation_distribution,
            weights=self.weights.copy(),
            case_results=case_results if include_individual else []
        )

        logger.info(f"摩擦分析完成: {result.total_cases} 病例, {result.total_departments} 科室")
        logger.info(f"全院摩擦系数: {overall_friction:.3f}")
        logger.info(f"高风险科室数: {len(high_risk_departments)}")

        return result

    def _get_required_activities(self, process_definition) -> List[str]:
        """从流程定义中获取必检项目列表"""
        if process_definition is None:
            # 使用默认的必检项目列表
            return [
                "入院评估",
                "血常规检查",
                "生化检查",
                "术前评估",
                "手术",
                "出院评估"
            ]

        try:
            return [
                node.activity_key for node in process_definition.get_required_nodes()
            ]
        except Exception as e:
            logger.warning(f"获取必检项目失败: {e}，使用默认值")
            return [
                "入院评估",
                "血常规检查",
                "生化检查",
                "术前评估",
                "手术",
                "出院评估"
            ]

    def _get_standard_order(self, process_definition) -> List[Tuple[str, str]]:
        """从流程定义中获取标准顺序约束 [(before, after)]"""
        if process_definition is None:
            return []

        try:
            # 转换为 (activity_key_before, activity_key_after) 元组
            node_to_activity = {node.id: node.activity_key for node in process_definition.nodes}
            constraints = []

            for constraint in process_definition.sequential_constraints:
                from_act = node_to_activity.get(constraint.from_node)
                to_act = node_to_activity.get(constraint.to_node)
                if from_act and to_act:
                    constraints.append((from_act, to_act))

            return constraints
        except Exception as e:
            logger.warning(f"获取顺序约束失败: {e}")
            return []

    def _analyze_case(
        self,
        case_df: pd.DataFrame,
        case_id: str,
        required_activities: List[str],
        standard_order: List[Tuple[str, str]],
        activity_col: str,
        timestamp_col: str,
        department_col: str
    ) -> CaseFrictionResult:
        """分析单个病例的摩擦系数"""
        activities = case_df[activity_col].tolist()
        timestamps = case_df[timestamp_col].tolist()
        department = case_df[department_col].iloc[0] if department_col in case_df.columns else "未知"

        # 1. 计算步骤缺失分数
        missing_steps, step_missing_score = self._calculate_step_missing_score(
            activities, required_activities
        )

        # 2. 计算顺序违规分数
        order_violations, order_violation_score = self._calculate_order_violation_score(
            activities, standard_order
        )

        # 3. 计算时间异常分数
        time_anomalies, time_anomaly_score = self._calculate_time_anomaly_score(
            case_df, activity_col, timestamp_col
        )

        # 4. 计算伪造记录分数
        forgery_indicators, forgery_score = self._calculate_forgery_score(
            case_df, activity_col, timestamp_col, timestamps
        )

        # 5. 计算综合摩擦系数
        overall_friction = (
            step_missing_score * self.weights["step_missing"] +
            order_violation_score * self.weights["order_violation"] +
            time_anomaly_score * self.weights["time_anomaly"] +
            forgery_score * self.weights["forgery"]
        )

        return CaseFrictionResult(
            case_id=case_id,
            department=department,
            step_missing_score=step_missing_score,
            order_violation_score=order_violation_score,
            time_anomaly_score=time_anomaly_score,
            forgery_score=forgery_score,
            overall_friction=overall_friction,
            missing_steps=missing_steps,
            order_violations=order_violations,
            time_anomalies=time_anomalies,
            forgery_indicators=forgery_indicators,
            case_length=len(activities),
            start_time=timestamps[0] if timestamps else None,
            end_time=timestamps[-1] if timestamps else None
        )

    def _calculate_step_missing_score(
        self,
        activities: List[str],
        required_activities: List[str]
    ) -> Tuple[List[str], float]:
        """计算步骤缺失分数"""
        present_required = [a for a in required_activities if a in activities]
        missing_required = [a for a in required_activities if a not in activities]

        # 分数 = 缺失的必检项目数 / 总必检项目数
        if len(required_activities) == 0:
            score = 0.0
        else:
            score = len(missing_required) / len(required_activities)

        return missing_required, score

    def _calculate_order_violation_score(
        self,
        activities: List[str],
        standard_order: List[Tuple[str, str]]
    ) -> Tuple[List[Tuple[str, str]], float]:
        """计算顺序违规分数"""
        if not standard_order:
            return [], 0.0

        violations = []
        activity_positions = {a: i for i, a in enumerate(activities)}

        for before_act, after_act in standard_order:
            if before_act in activity_positions and after_act in activity_positions:
                # 如果应该先执行 before_act 但实际先执行了 after_act
                if activity_positions[after_act] < activity_positions[before_act]:
                    violations.append((after_act, before_act))

        # 分数 = 违规约束数 / 总约束数
        if len(standard_order) == 0:
            score = 0.0
        else:
            score = len(violations) / len(standard_order)

        return violations, min(score, 1.0)

    def _calculate_time_anomaly_score(
        self,
        case_df: pd.DataFrame,
        activity_col: str,
        timestamp_col: str
    ) -> Tuple[List[Dict], float]:
        """计算时间异常分数"""
        anomalies = []
        case_df = case_df.sort_values(timestamp_col)
        timestamps = case_df[timestamp_col].tolist()

        # 检查时间倒填（后一个事件的时间早于前一个）
        backfill_count = 0
        for i in range(1, len(timestamps)):
            if timestamps[i] < timestamps[i - 1]:
                backfill_count += 1
                anomalies.append({
                    "type": "backfill",
                    "activity": case_df.iloc[i][activity_col],
                    "expected_after": case_df.iloc[i - 1][activity_col],
                    "time_diff_hours": (timestamps[i - 1] - timestamps[i]).total_seconds() / 3600
                })

        # 检查异常短的时间间隔（可疑的快速完成）
        rapid_completions = 0
        for i in range(1, len(timestamps)):
            diff = (timestamps[i] - timestamps[i - 1]).total_seconds() / 3600
            if 0 < diff < 0.5:  # 少于30分钟完成一个步骤
                rapid_completions += 1
                anomalies.append({
                    "type": "rapid_completion",
                    "activity": case_df.iloc[i][activity_col],
                    "previous_activity": case_df.iloc[i - 1][activity_col],
                    "time_diff_hours": diff
                })

        # 从原始数据中获取摩擦类型标记
        if "friction_type" in case_df.columns:
            time_friction = case_df[case_df["friction_type"] == "time_anomaly"]
            backfill_count = max(backfill_count, len(time_friction))

        # 分数计算：考虑倒填次数和快速完成次数
        total_issues = backfill_count + rapid_completions
        # 基准：每个病例平均可能的事件间隔数
        base_events = max(len(timestamps) - 1, 1)
        score = min(total_issues / base_events, 1.0)

        return anomalies, score

    def _calculate_forgery_score(
        self,
        case_df: pd.DataFrame,
        activity_col: str,
        timestamp_col: str,
        timestamps: List[datetime]
    ) -> Tuple[List[str], float]:
        """计算伪造记录分数"""
        indicators = []

        # 检查1：相同时间戳的多个活动（批量伪造迹象）
        if len(timestamps) > 2:
            from collections import Counter
            time_counts = Counter(timestamps)
            same_time_count = sum(1 for c in time_counts.values() if c > 1)
            if same_time_count > 0:
                indicators.append(f"批量记录: {same_time_count}个相同时间戳")
                return indicators, min(same_time_count / len(timestamps), 1.0)

        # 检查2：完全相同的时间间隔（机器人生成迹象）
        if len(timestamps) > 3:
            intervals = []
            for i in range(1, len(timestamps)):
                diff = (timestamps[i] - timestamps[i - 1]).total_seconds()
                intervals.append(diff)

            if len(set(intervals)) == 1 and intervals[0] == 0:
                indicators.append("规律性时间间隔(可疑)")

        # 检查3：周末/深夜的密集活动
        if len(timestamps) > 0:
            night_activity = sum(
                1 for t in timestamps
                if t.hour >= 22 or t.hour < 6
            )
            if night_activity > len(timestamps) * 0.5:
                indicators.append(f"夜间密集活动: {night_activity}次")

        # 分数基于指标数量
        score = min(len(indicators) * 0.3, 1.0)

        return indicators, score

    def _aggregate_department_results(
        self,
        department: str,
        case_results: List[CaseFrictionResult]
    ) -> DepartmentFrictionResult:
        """聚合科室级摩擦结果"""
        if not case_results:
            return DepartmentFrictionResult(department=department)

        total_cases = len(case_results)
        friction_cases = sum(1 for c in case_results if c.overall_friction > 0.1)
        high_friction = sum(1 for c in case_results if c.overall_friction > 0.5)

        # 计算各维度平均值
        avg_step_missing = np.mean([c.step_missing_score for c in case_results])
        avg_order_violation = np.mean([c.order_violation_score for c in case_results])
        avg_time_anomaly = np.mean([c.time_anomaly_score for c in case_results])
        avg_forgery = np.mean([c.forgery_score for c in case_results])

        # 综合摩擦系数
        overall = (
            avg_step_missing * self.weights["step_missing"] +
            avg_order_violation * self.weights["order_violation"] +
            avg_time_anomaly * self.weights["time_anomaly"] +
            avg_forgery * self.weights["forgery"]
        )

        # 摩擦分布
        distribution = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for c in case_results:
            if c.overall_friction <= 0.2:
                distribution["low"] += 1
            elif c.overall_friction <= 0.4:
                distribution["medium"] += 1
            elif c.overall_friction <= 0.6:
                distribution["high"] += 1
            else:
                distribution["critical"] += 1

        # 统计违规排行
        violation_counts: Dict[str, int] = {}
        for c in case_results:
            for missing in c.missing_steps:
                key = f"缺失:{missing}"
                violation_counts[key] = violation_counts.get(key, 0) + 1

            for actual, should in c.order_violations:
                key = f"顺序违规:{actual}应先于{should}"
                violation_counts[key] = violation_counts.get(key, 0) + 1

            for anomaly in c.time_anomalies:
                key = f"时间异常:{anomaly['type']}"
                violation_counts[key] = violation_counts.get(key, 0) + 1

        top_violations = sorted(violation_counts.items(), key=lambda x: x[1], reverse=True)[:5]

        return DepartmentFrictionResult(
            department=department,
            overall_friction=overall,
            avg_step_missing=avg_step_missing,
            avg_order_violation=avg_order_violation,
            avg_time_anomaly=avg_time_anomaly,
            avg_forgery=avg_forgery,
            total_cases=total_cases,
            friction_cases=friction_cases,
            high_friction_cases=high_friction,
            friction_distribution=distribution,
            top_violations=top_violations,
            case_results=case_results
        )

    def _count_violation_types(
        self,
        case_results: List[CaseFrictionResult]
    ) -> Dict[str, int]:
        """统计违规类型分布"""
        distribution: Dict[str, int] = {
            "step_missing": 0,
            "order_violation": 0,
            "time_anomaly": 0,
            "forgery": 0
        }

        for case in case_results:
            if case.step_missing_score > 0:
                distribution["step_missing"] += 1
            if case.order_violation_score > 0:
                distribution["order_violation"] += 1
            if case.time_anomaly_score > 0:
                distribution["time_anomaly"] += 1
            if case.forgery_score > 0:
                distribution["forgery"] += 1

        return distribution

    def generate_friction_histogram(
        self,
        result: FrictionAnalysisResult,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (12, 6)
    ) -> plt.Figure:
        """
        生成科室摩擦系数分布直方图

        Args:
            result: 摩擦分析结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸

        Returns:
            matplotlib Figure 对象
        """
        fig, ax = plt.subplots(figsize=figsize)

        departments = [d.department for d in result.department_results]
        frictions = [d.overall_friction for d in result.department_results]

        # 按摩擦系数排序
        sorted_pairs = sorted(zip(departments, frictions), key=lambda x: x[1], reverse=True)
        departments, frictions = zip(*sorted_pairs)

        # 颜色映射
        colors = []
        for f in frictions:
            if f <= 0.2:
                colors.append("#4CAF50")  # 绿色 - 低摩擦
            elif f <= 0.4:
                colors.append("#FF9800")  # 橙色 - 中摩擦
            elif f <= 0.6:
                colors.append("#F44336")  # 红色 - 高摩擦
            else:
                colors.append("#9C27B0")  # 紫色 - 严重摩擦

        bars = ax.barh(departments, frictions, color=colors, edgecolor="white", linewidth=0.5)

        # 添加数值标签
        for bar, friction in zip(bars, frictions):
            ax.text(
                friction + 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"{friction:.3f}",
                va="center",
                fontsize=9
            )

        ax.set_xlabel("摩擦系数", fontsize=11)
        ax.set_ylabel("科室", fontsize=11)
        ax.set_title("科室级制度执行摩擦系数分布", fontsize=13, fontweight="bold")
        ax.set_xlim(0, max(frictions) * 1.15 if frictions else 1.0)

        # 添加图例
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor="#4CAF50", label="低摩擦 (0-0.2)"),
            Patch(facecolor="#FF9800", label="中摩擦 (0.2-0.4)"),
            Patch(facecolor="#F44336", label="高摩擦 (0.4-0.6)"),
            Patch(facecolor="#9C27B0", label="严重摩擦 (>0.6)")
        ]
        ax.legend(handles=legend_elements, loc="lower right", fontsize=9)

        ax.grid(axis="x", alpha=0.3, linestyle="--")

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"摩擦系数分布图已保存: {output_path}")

        return fig

    def generate_dimension_heatmap(
        self,
        result: FrictionAnalysisResult,
        output_path: Optional[str] = None,
        figsize: Tuple[int, int] = (10, 8)
    ) -> plt.Figure:
        """
        生成摩擦维度热力图

        Args:
            result: 摩擦分析结果
            output_path: 输出路径（可选）
            figsize: 图像尺寸

        Returns:
            matplotlib Figure 对象
        """
        import seaborn as sns

        # 准备数据
        departments = [d.department for d in result.department_results]
        dimensions = ["avg_step_missing", "avg_order_violation", "avg_time_anomaly", "avg_forgery"]
        dimension_labels = ["步骤缺失", "顺序违规", "时间异常", "记录伪造"]

        data = np.array([
            [getattr(d, dim) for dim in dimensions]
            for d in result.department_results
        ])

        # 创建DataFrame
        df = pd.DataFrame(data, index=departments, columns=dimension_labels)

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

        ax.set_title("科室摩擦维度热力图", fontsize=13, fontweight="bold")
        ax.set_xlabel("摩擦维度", fontsize=11)
        ax.set_ylabel("科室", fontsize=11)

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=150, bbox_inches="tight")
            logger.info(f"摩擦维度热力图已保存: {output_path}")

        return fig

    def get_summary_dataframe(self, result: FrictionAnalysisResult) -> pd.DataFrame:
        """
        获取摩擦分析结果汇总 DataFrame

        Args:
            result: 摩擦分析结果

        Returns:
            汇总 DataFrame
        """
        data = []
        for dept in result.department_results:
            data.append({
                "科室": dept.department,
                "摩擦系数": f"{dept.overall_friction:.3f}",
                "病例数": dept.total_cases,
                "摩擦病例数": dept.friction_cases,
                "高摩擦病例": dept.high_friction_cases,
                "步骤缺失": f"{dept.avg_step_missing:.3f}",
                "顺序违规": f"{dept.avg_order_violation:.3f}",
                "时间异常": f"{dept.avg_time_anomaly:.3f}",
                "记录伪造": f"{dept.avg_forgery:.3f}",
                "低摩擦": dept.friction_distribution["low"],
                "中摩擦": dept.friction_distribution["medium"],
                "高摩擦": dept.friction_distribution["high"],
                "严重摩擦": dept.friction_distribution["critical"]
            })

        return pd.DataFrame(data)

    def get_high_friction_cases(
        self,
        result: FrictionAnalysisResult,
        threshold: float = 0.5
    ) -> pd.DataFrame:
        """
        获取高摩擦病例列表

        Args:
            result: 摩擦分析结果
            threshold: 摩擦系数阈值

        Returns:
            高摩擦病例 DataFrame
        """
        high_friction = [
            c for c in result.case_results
            if c.overall_friction >= threshold
        ]

        data = []
        for case in high_friction:
            data.append({
                "case_id": case.case_id,
                "科室": case.department,
                "摩擦系数": f"{case.overall_friction:.3f}",
                "步骤缺失分": f"{case.step_missing_score:.3f}",
                "顺序违规分": f"{case.order_violation_score:.3f}",
                "时间异常分": f"{case.time_anomaly_score:.3f}",
                "伪造分": f"{case.forgery_score:.3f}",
                "缺失步骤": ", ".join(case.missing_steps) if case.missing_steps else "无",
                "顺序违规数": len(case.order_violations),
                "时间异常数": len(case.time_anomalies)
            })

        df = pd.DataFrame(data)
        if len(df) > 0:
            df = df.sort_values("摩擦系数", ascending=False)
        return df


def calculate_friction_from_csv(
    csv_path: str,
    process_definition=None,
    department_col: str = "department",
    case_id_col: str = "case_id",
    activity_col: str = "activity",
    timestamp_col: str = "timestamp",
    weights: Optional[Dict[str, float]] = None
) -> FrictionAnalysisResult:
    """
    便捷函数：从 CSV 文件计算摩擦系数

    Args:
        csv_path: 事件日志 CSV 文件路径
        process_definition: 流程定义对象（可选）
        department_col: 科室列名
        case_id_col: 案例ID列名
        activity_col: 活动列名
        timestamp_col: 时间戳列名
        weights: 维度权重配置

    Returns:
        FrictionAnalysisResult: 摩擦分析结果
    """
    df = pd.read_csv(csv_path)
    calculator = FrictionCalculator(weights=weights)
    return calculator.analyze(
        df,
        process_definition=process_definition,
        department_col=department_col,
        case_id_col=case_id_col,
        activity_col=activity_col,
        timestamp_col=timestamp_col
    )


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 添加项目路径
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    logging.basicConfig(level=logging.INFO)

    from src.data.his_event_generator import HISEventGenerator
    from src.config.process_definition import get_default_hospitalization_process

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
    result = calculator.analyze(
        df,
        process_definition=process_def,
        department_col="department",
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp"
    )

    # 输出结果
    print(f"\n摩擦分析结果:")
    print(f"- 总病例数: {result.total_cases}")
    print(f"- 总科室数: {result.total_departments}")
    print(f"- 全院摩擦系数: {result.overall_friction:.3f}")

    print(f"\n科室摩擦系数排行:")
    for dept, friction in result.high_risk_departments[:5]:
        print(f"  {dept}: {friction:.3f}")

    print(f"\n违规类型分布:")
    for vtype, count in result.violation_type_distribution.items():
        print(f"  {vtype}: {count}")

    # 生成汇总表
    print("\n科室摩擦汇总表:")
    summary_df = calculator.get_summary_dataframe(result)
    print(summary_df.to_string(index=False))

    # 保存图表
    output_dir = Path("data")
    output_dir.mkdir(exist_ok=True)

    calculator.generate_friction_histogram(result, str(output_dir / "friction_histogram.png"))
    calculator.generate_dimension_heatmap(result, str(output_dir / "friction_heatmap.png"))

    print(f"\n图表已保存到 data/ 目录")