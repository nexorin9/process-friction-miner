"""
流程发现模块 - Process Discovery
使用 PM4Py 从 HIS 事件日志中发现实际流程图
"""

import pandas as pd
import pm4py
from pm4py.objects.conversion.log import converter as log_converter
from pm4py.algo.discovery.inductive import algorithm as inductive_discovery
from pm4py.algo.evaluation.replay_fitness import algorithm as replay_algorithm
from typing import Dict, List, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


class ProcessDiscovery:
    """流程发现引擎"""

    def __init__(self):
        self.process_tree = None
        self.bpmn_model = None
        self.fitness = None
        self.precision = None
        self.generalization = None
        self.simplicity = None
        self.variants = []

    def discover_from_csv(
        self,
        csv_path: str,
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        department_col: Optional[str] = None
    ) -> Dict:
        """
        从 CSV 文件发现流程模型

        Args:
            csv_path: 事件日志 CSV 文件路径
            case_id_col: 案例ID列名
            activity_col: 活动名称列名
            timestamp_col: 时间戳列名
            department_col: 科室列名（可选）

        Returns:
            包含流程发现结果的字典
        """
        logger.info(f"从 CSV 加载事件日志: {csv_path}")
        df = pd.read_csv(csv_path)
        df[timestamp_col] = pd.to_datetime(df[timestamp_col])

        return self.discover_from_dataframe(
            df, case_id_col, activity_col, timestamp_col, department_col
        )

    def discover_from_dataframe(
        self,
        df: pd.DataFrame,
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        department_col: Optional[str] = None
    ) -> Dict:
        """
        从 DataFrame 发现流程模型

        Args:
            df: 事件日志 DataFrame
            case_id_col: 案例ID列名
            activity_col: 活动名称列名
            timestamp_col: 时间戳列名
            department_col: 科室列名（可选）

        Returns:
            包含流程发现结果的字典
        """
        logger.info("开始流程发现...")

        event_log = pm4py.format_dataframe(
            df,
            case_id_column=case_id_col,
            activity_column=activity_col,
            timestamp_column=timestamp_col,
            performed_by_column=department_col
        )

        event_log = log_converter.apply(event_log)

        self.process_tree = inductive_discovery.apply(event_log)

        try:
            self.fitness = replay_algorithm.apply(
                event_log, self.process_tree,
                variant=replay_algorithm.Variants.TOKEN_BASED
            )["average_trace_fitness"]
        except Exception as e:
            logger.warning(f"Fitness 计算失败: {e}")
            self.fitness = 0.0

        self.variants = self._extract_variants(event_log)

        result = {
            "process_tree": self.process_tree,
            "fitness": self.fitness,
            "variants": self.variants,
            "num_cases": len(df[case_id_col].unique()),
            "num_activities": len(df[activity_col].unique()),
        }

        logger.info(f"流程发现完成: {result['num_cases']} 案例, {result['num_activities']} 种活动")
        return result

    def _extract_variants(self, event_log) -> List[Dict]:
        """提取流程变体"""
        # 使用 pm4py.get_variants 获取变体
        variants_dict = pm4py.get_variants(event_log)
        variants = []
        for variant, traces in variants_dict.items():
            # variant 是一个 activity tuple
            activities = list(variant)
            count = len(traces) if isinstance(traces, list) else traces
            variants.append({
                "activities": activities,
                "count": count
            })
        variants.sort(key=lambda x: x["count"], reverse=True)
        return variants[:20]

    def get_process_svg(self) -> Optional[str]:
        """获取流程图 SVG 表示"""
        if self.process_tree is None:
            return None
        try:
            return pm4py.view_process_tree(self.process_tree, format="svg")
        except Exception as e:
            logger.warning(f"无法生成 SVG: {e}")
            return None

    def compare_with_standard(
        self,
        standard_activities: List[str]
    ) -> Dict:
        """
        与标准流程定义对比

        Args:
            standard_activities: 标准流程活动列表（按顺序）

        Returns:
            对比结果
        """
        if not self.variants:
            return {"deviation_score": 0, "missing_steps": [], "extra_steps": []}

        most_common = self.variants[0]["activities"] if self.variants else []

        standard_set = set(standard_activities)
        actual_set = set(most_common)

        missing = list(standard_set - actual_set)
        extra = list(actual_set - standard_set)

        deviation_score = (len(missing) + len(extra)) / max(len(standard_set), 1)

        return {
            "deviation_score": deviation_score,
            "missing_steps": missing,
            "extra_steps": extra,
            "standard_activities": standard_activities,
            "actual_activities": most_common
        }

    def get_activity_statistics(self, df: pd.DataFrame, activity_col: str = "activity") -> pd.DataFrame:
        """获取活动统计信息"""
        stats = df.groupby(activity_col).agg({
            "case_id" if "case_id" in df.columns else df.columns[0]: "count"
        }).rename(columns={df.columns[1]: "count"})

        stats["percentage"] = stats["count"] / stats["count"].sum() * 100
        return stats.sort_values("count", ascending=False)
