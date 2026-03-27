"""
流程挖掘引擎 - Process Miner
使用 PM4Py 从 HIS 事件日志中发现实际流程图，计算模型指标，
与制度定义流程进行结构对比，提取流程变体。
"""

import pandas as pd
import numpy as np
import pm4py
from pm4py.objects.conversion.log import converter as log_converter
from pm4py.objects.conversion.process_tree import converter as pt_converter
from pm4py.algo.discovery.inductive import algorithm as inductive_discovery
from pm4py.discovery import discover_bpmn_inductive
from pm4py.algo.evaluation.generalization.algorithm import apply as generalization_apply
from pm4py.algo.evaluation.simplicity.algorithm import apply as simplicity_apply
# get_variants is accessed via pm4py.get_variants at runtime
from pm4py.visualization.process_tree import visualizer as pt_visualizer
from pm4py.visualization.bpmn import visualizer as bpmn_visualizer
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


@dataclass
class VariantInfo:
    """流程变体信息"""
    activities: List[str]           # 活动序列
    count: int                      # 出现次数
    ratio: float                    # 占比
    case_ids: List[str] = field(default_factory=list)  # 相关案例ID


@dataclass
class ComparisonResult:
    """与标准流程对比结果"""
    missing_steps: List[str]                    # 缺失的步骤
    extra_steps: List[str]                      # 额外的步骤
    order_violations: List[Tuple[str, str]]     # 顺序违规 (actual_before, should_be_before)
    deviation_score: float                      # 偏离分数 (0-1, 0表示完全合规)
    coverage_rate: float                         # 标准流程覆盖率


@dataclass
class DiscoveryResult:
    """流程发现结果"""
    process_tree: Any                           # PM4Py 流程树
    petri_net: Any                             # PM4Py Petri Net (for metrics)
    initial_marking: Any                        # 初始标记
    final_marking: Any                          # 最终标记
    bpmn_model: Any                             # BPMN 模型
    fitness: float                               # fitness 指标
    precision: float                            # precision 指标
    generalization: float                        # generalization 指标
    simplicity: float                            # simplicity 指标
    overall_quality: float                      # 综合质量 (fitness + precision + generalization + simplicity) / 4
    variants: List[VariantInfo]                 # 流程变体列表
    num_cases: int                               # 案例总数
    num_activities: int                         # 活动类型数
    avg_case_length: float                       # 平均案例长度
    activity_stats: pd.DataFrame                # 活动统计
    comparison: Optional[ComparisonResult] = None  # 与标准流程对比结果


class ProcessMiner:
    """
    流程挖掘引擎

    使用 PM4Py 从 HIS 事件日志中发现实际流程模型，计算质量指标，
    并与制度定义的標準流程进行对比分析。
    """

    def __init__(self):
        """初始化流程挖掘引擎"""
        self.result: Optional[DiscoveryResult] = None
        self.event_log = None
        self.df = None
        self._petri_net = None
        self._initial_marking = None
        self._final_marking = None

    def discover_from_csv(
        self,
        csv_path: str,
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        department_col: Optional[str] = None,
        resource_col: Optional[str] = None
    ) -> DiscoveryResult:
        """
        从 CSV 文件发现流程模型

        Args:
            csv_path: 事件日志 CSV 文件路径
            case_id_col: 案例ID列名
            activity_col: 活动名称列名
            timestamp_col: 时间戳列名
            department_col: 科室列名（可选）
            resource_col: 资源列名（可选）

        Returns:
            DiscoveryResult: 流程发现结果
        """
        logger.info(f"从 CSV 加载事件日志: {csv_path}")

        if not Path(csv_path).exists():
            raise FileNotFoundError(f"文件不存在: {csv_path}")

        df = pd.read_csv(csv_path)
        df[timestamp_col] = pd.to_datetime(df[timestamp_col])

        return self.discover_from_dataframe(
            df, case_id_col, activity_col, timestamp_col, department_col, resource_col
        )

    def discover_from_dataframe(
        self,
        df: pd.DataFrame,
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        department_col: Optional[str] = None,
        resource_col: Optional[str] = None
    ) -> DiscoveryResult:
        """
        从 DataFrame 发现流程模型

        Args:
            df: 事件日志 DataFrame
            case_id_col: 案例ID列名
            activity_col: 活动名称列名
            timestamp_col: 时间戳列名
            department_col: 科室列名（可选）
            resource_col: 资源列名（可选）

        Returns:
            DiscoveryResult: 流程发现结果
        """
        logger.info("开始流程发现...")

        self.df = df.copy()

        # 格式化数据为 PM4Py 事件日志格式 (使用正确的参数名)
        event_log = pm4py.format_dataframe(
            df,
            case_id=case_id_col,
            activity_key=activity_col,
            timestamp_key=timestamp_col
        )

        # 转换为 PM4Py 事件日志对象
        self.event_log = log_converter.apply(event_log)

        # 使用归纳式挖掘算法发现流程树
        process_tree = inductive_discovery.apply(self.event_log)

        # 转换为 Petri Net 以便计算指标
        self._petri_net, self._initial_marking, self._final_marking = pt_converter.apply(process_tree)

        # 尝试发现 BPMN 模型
        bpmn_model = None
        try:
            bpmn_model = discover_bpmn_inductive(self.event_log)
        except Exception as e:
            logger.warning(f"BPMN 模型发现失败: {e}")

        # 计算各项指标
        fitness = self._calculate_fitness()
        precision = self._calculate_precision()
        generalization = self._calculate_generalization()
        simplicity = self._calculate_simplicity()

        # 计算综合质量
        overall_quality = (fitness + precision + generalization + simplicity) / 4

        # 提取流程变体
        variants = self._extract_variants()

        # 计算活动统计
        activity_stats = self._calculate_activity_stats(activity_col)

        # 计算案例长度统计
        case_lengths = df.groupby(case_id_col).size()
        avg_case_length = case_lengths.mean()

        self.result = DiscoveryResult(
            process_tree=process_tree,
            petri_net=self._petri_net,
            initial_marking=self._initial_marking,
            final_marking=self._final_marking,
            bpmn_model=bpmn_model,
            fitness=fitness,
            precision=precision,
            generalization=generalization,
            simplicity=simplicity,
            overall_quality=overall_quality,
            variants=variants,
            num_cases=df[case_id_col].nunique(),
            num_activities=df[activity_col].nunique(),
            avg_case_length=avg_case_length,
            activity_stats=activity_stats,
            comparison=None
        )

        logger.info(f"流程发现完成: {self.result.num_cases} 案例, "
                   f"{self.result.num_activities} 种活动")
        logger.info(f"质量指标 - Fitness: {fitness:.3f}, Precision: {precision:.3f}, "
                   f"Generalization: {generalization:.3f}, Simplicity: {simplicity:.3f}")

        return self.result

    def _calculate_fitness(self) -> float:
        """计算 fitness 指标（Token-based replay）"""
        if self.event_log is None or self._petri_net is None:
            return 0.0

        try:
            fitness_result = pm4py.fitness_token_based_replay(
                self.event_log, self._petri_net, self._initial_marking, self._final_marking
            )
            return float(fitness_result.get("average_trace_fitness", 0.0))
        except Exception as e:
            logger.warning(f"Fitness 计算失败: {e}")
            return 0.0

    def _calculate_precision(self) -> float:
        """计算 Precision 指标"""
        if self.event_log is None or self._petri_net is None:
            return 0.0

        try:
            precision = pm4py.precision_token_based_replay(
                self.event_log, self._petri_net, self._initial_marking, self._final_marking
            )
            return float(precision)
        except Exception as e:
            logger.warning(f"Precision 计算失败: {e}")
            return 0.0

    def _calculate_generalization(self) -> float:
        """计算 Generalization 指标"""
        if self.event_log is None or self._petri_net is None:
            return 0.0

        try:
            generalization = generalization_apply(
                self.event_log, self._petri_net, self._initial_marking, self._final_marking
            )
            return float(generalization)
        except Exception as e:
            logger.warning(f"Generalization 计算失败: {e}")
            return 0.0

    def _calculate_simplicity(self) -> float:
        """计算 Simplicity 指标"""
        if self._petri_net is None:
            return 0.0

        try:
            simplicity = simplicity_apply(self._petri_net)
            return float(simplicity)
        except Exception as e:
            logger.warning(f"Simplicity 计算失败: {e}")
            return 0.0

    def _extract_variants(self) -> List[VariantInfo]:
        """提取流程变体列表"""
        if self.event_log is None:
            return []

        # 使用 pm4py.get_variants 获取变体
        variants_dict = pm4py.get_variants(self.event_log)
        total_traces = sum(len(traces) for traces in variants_dict.values())

        variants = []
        for variant_activities, traces in variants_dict.items():
            # variant_activities 是活动名称元组
            activities = list(variant_activities)
            case_ids = []
            for trace in traces:
                if hasattr(trace, 'attributes') and 'concept:name' in trace.attributes:
                    case_ids.append(trace.attributes['concept:name'])
                else:
                    # 尝试从 trace 属性获取
                    for t in trace:
                        if 'concept:name' in t.attributes:
                            case_ids.append(t.attributes['concept:name'])
                            break

            variant_info = VariantInfo(
                activities=activities,
                count=len(traces),
                ratio=len(traces) / total_traces if total_traces > 0 else 0,
                case_ids=case_ids[:10]  # 最多保留10个案例ID
            )
            variants.append(variant_info)

        # 按出现次数排序，保留前20个
        variants.sort(key=lambda x: x.count, reverse=True)
        return variants[:20]

    def _calculate_activity_stats(self, activity_col: str) -> pd.DataFrame:
        """计算活动统计信息"""
        if self.df is None:
            return pd.DataFrame()

        stats = self.df.groupby(activity_col).size().reset_index(name="count")
        stats["percentage"] = stats["count"] / stats["count"].sum() * 100
        stats = stats.sort_values("count", ascending=False).reset_index(drop=True)
        return stats

    def compare_with_standard(
        self,
        standard_activities: List[str],
        standard_constraints: Optional[List[Tuple[str, str]]] = None
    ) -> ComparisonResult:
        """
        与标准流程定义对比

        Args:
            standard_activities: 标准流程活动列表（按标准顺序）
            standard_constraints: 标准顺序约束列表 [(before_activity, after_activity)]

        Returns:
            ComparisonResult: 对比结果
        """
        if self.result is None or not self.result.variants:
            return ComparisonResult(
                missing_steps=[],
                extra_steps=[],
                order_violations=[],
                deviation_score=0.0,
                coverage_rate=0.0
            )

        # 使用最常见的变体作为实际流程
        most_common_variant = self.result.variants[0].activities
        actual_activities = most_common_variant

        # 计算缺失和额外的步骤
        standard_set = set(standard_activities)
        actual_set = set(actual_activities)

        missing_steps = list(standard_set - actual_set)
        extra_steps = list(actual_set - standard_set)

        # 计算顺序违规
        order_violations = []
        if standard_constraints:
            actual_sequence = {a: i for i, a in enumerate(actual_activities)}
            for before_act, after_act in standard_constraints:
                if before_act in actual_sequence and after_act in actual_sequence:
                    # 如果应该先执行 before_act 但实际先执行了 after_act
                    if actual_sequence[after_act] < actual_sequence[before_act]:
                        order_violations.append((after_act, before_act))

        # 计算偏离分数
        total_issues = len(missing_steps) + len(extra_steps) + len(order_violations)
        max_issues = len(standard_activities) + len(standard_constraints) if standard_constraints else len(standard_activities)
        deviation_score = total_issues / max(max_issues, 1)

        # 计算覆盖率（实际流程覆盖的标准步骤比例）
        coverage_rate = len(actual_set & standard_set) / len(standard_set) if standard_set else 0

        comparison = ComparisonResult(
            missing_steps=missing_steps,
            extra_steps=extra_steps,
            order_violations=order_violations,
            deviation_score=deviation_score,
            coverage_rate=coverage_rate
        )

        # 更新结果
        self.result.comparison = comparison

        logger.info(f"流程对比完成 - 偏离分数: {deviation_score:.3f}, "
                   f"覆盖率: {coverage_rate:.1%}")

        return comparison

    def compare_with_process_definition(
        self,
        process_def  # ProcessDefinition from config
    ) -> ComparisonResult:
        """
        与 ProcessDefinition 对象对比

        Args:
            process_def: ProcessDefinition 对象（来自 config.process_definition）

        Returns:
            ComparisonResult: 对比结果
        """
        # 提取标准活动列表
        standard_activities = [node.activity_key for node in process_def.nodes]

        # 提取顺序约束
        standard_constraints = [
            (c.from_node, c.to_node) for c in process_def.sequential_constraints
        ]

        # 需要将节点ID映射到activity_key
        node_to_activity = {node.id: node.activity_key for node in process_def.nodes}

        # 转换为 activity_key 级别的约束
        activity_constraints = []
        for from_id, to_id in standard_constraints:
            from_act = node_to_activity.get(from_id)
            to_act = node_to_activity.get(to_id)
            if from_act and to_act:
                activity_constraints.append((from_act, to_act))

        return self.compare_with_standard(standard_activities, activity_constraints)

    def get_process_svg(self, format: str = "tree") -> Optional[str]:
        """
        获取流程图 SVG 表示

        Args:
            format: 输出格式 ("tree" 或 "bpmn")

        Returns:
            SVG 字符串或 None
        """
        if self.result is None:
            return None

        try:
            if format == "bpmn" and self.result.bpmn_model:
                return bpmn_visualizer.apply(
                    self.result.bpmn_model,
                    parameters={bpmn_visualizer.Variants.WORKFLOW: {}}
                )
            else:
                return pt_visualizer.apply(
                    self.result.process_tree,
                    parameters={pt_visualizer.Variants.WORKFLOW: {}}
                )
        except Exception as e:
            logger.warning(f"SVG 生成失败: {e}")
            return None

    def save_process_svg(self, output_path: str, format: str = "tree"):
        """
        保存流程图为 SVG 文件

        Args:
            output_path: 输出文件路径
            format: 输出格式 ("tree" 或 "bpmn")
        """
        svg = self.get_process_svg(format)
        if svg:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(svg)
            logger.info(f"流程图已保存: {output_path}")

    def get_variant_dataframe(self) -> pd.DataFrame:
        """
        获取变体统计为 DataFrame

        Returns:
            变体统计 DataFrame
        """
        if self.result is None:
            return pd.DataFrame()

        data = []
        for i, variant in enumerate(self.result.variants):
            data.append({
                "rank": i + 1,
                "activities": " -> ".join(variant.activities),
                "count": variant.count,
                "ratio": f"{variant.ratio:.1%}"
            })

        return pd.DataFrame(data)

    def get_summary(self) -> Dict[str, Any]:
        """
        获取分析摘要

        Returns:
            摘要字典
        """
        if self.result is None:
            return {}

        summary = {
            "num_cases": self.result.num_cases,
            "num_activities": self.result.num_activities,
            "avg_case_length": self.result.avg_case_length,
            "num_variants": len(self.result.variants),
            "metrics": {
                "fitness": self.result.fitness,
                "precision": self.result.precision,
                "generalization": self.result.generalization,
                "simplicity": self.result.simplicity,
                "overall_quality": self.result.overall_quality
            },
            "top_variant": {
                "activities": " -> ".join(self.result.variants[0].activities) if self.result.variants else "",
                "count": self.result.variants[0].count if self.result.variants else 0,
                "ratio": f"{self.result.variants[0].ratio:.1%}" if self.result.variants else "0%"
            }
        }

        if self.result.comparison:
            summary["comparison"] = {
                "missing_steps": self.result.comparison.missing_steps,
                "extra_steps": self.result.comparison.extra_steps,
                "order_violations": [
                    f"{a} -> {b}" for a, b in self.result.comparison.order_violations
                ],
                "deviation_score": self.result.comparison.deviation_score,
                "coverage_rate": f"{self.result.comparison.coverage_rate:.1%}"
            }

        return summary


def discover_process_from_csv(
    csv_path: str,
    case_id_col: str = "case_id",
    activity_col: str = "activity",
    timestamp_col: str = "timestamp",
    department_col: Optional[str] = None
) -> DiscoveryResult:
    """
    便捷函数：从 CSV 文件发现流程

    Args:
        csv_path: 事件日志 CSV 文件路径
        case_id_col: 案例ID列名
        activity_col: 活动名称列名
        timestamp_col: 时间戳列名
        department_col: 科室列名（可选）

    Returns:
        DiscoveryResult: 流程发现结果
    """
    miner = ProcessMiner()
    return miner.discover_from_csv(
        csv_path, case_id_col, activity_col, timestamp_col, department_col
    )


if __name__ == "__main__":
    # 测试流程挖掘引擎
    logging.basicConfig(level=logging.INFO)

    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    from src.data.his_event_generator import HISEventGenerator
    from src.config.process_definition import get_default_hospitalization_process

    # 生成测试数据
    print("生成测试事件日志...")
    generator = HISEventGenerator(seed=42)
    df = generator.generate_event_log(
        num_cases=50,
        compliant_ratio=0.4,
        mild_ratio=0.3,
        moderate_ratio=0.2,
        severe_ratio=0.1
    )

    # 保存测试数据
    test_csv = "data/test_event_log.csv"
    generator.save_to_csv(df, test_csv)
    print(f"测试数据已保存: {test_csv}")

    # 执行流程发现
    print("\n执行流程发现...")
    miner = ProcessMiner()
    result = miner.discover_from_csv(
        test_csv,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp",
        department_col="department"
    )

    # 输出结果
    print(f"\n流程发现结果:")
    print(f"- 案例数: {result.num_cases}")
    print(f"- 活动类型数: {result.num_activities}")
    print(f"- 平均案例长度: {result.avg_case_length:.1f}")
    print(f"- 变体数量: {len(result.variants)}")

    print(f"\n质量指标:")
    print(f"- Fitness: {result.fitness:.3f}")
    print(f"- Precision: {result.precision:.3f}")
    print(f"- Generalization: {result.generalization:.3f}")
    print(f"- Simplicity: {result.simplicity:.3f}")
    print(f"- Overall Quality: {result.overall_quality:.3f}")

    print(f"\n最常见变体 ({result.variants[0].count} 例, {result.variants[0].ratio:.1%}):")
    print(f"  {' -> '.join(result.variants[0].activities)}")

    # 与标准流程对比
    print("\n与标准住院流程对比...")
    process_def = get_default_hospitalization_process()
    comparison = miner.compare_with_process_definition(process_def)

    print(f"- 偏离分数: {comparison.deviation_score:.3f}")
    print(f"- 覆盖率: {comparison.coverage_rate:.1%}")
    print(f"- 缺失步骤: {comparison.missing_steps}")
    print(f"- 额外步骤: {comparison.extra_steps}")
    print(f"- 顺序违规: {comparison.order_violations}")