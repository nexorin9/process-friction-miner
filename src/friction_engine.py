"""
摩擦系数计算引擎 - Friction Engine
计算科室级制度执行摩擦系数
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


class FrictionEngine:
    """
    制度执行摩擦系数计算引擎

    摩擦维度：
    - 步骤缺失：跳过制度规定的必检项目
    - 顺序违规：违反制度规定的步骤顺序
    - 时间异常：倒填时间、提前办理等
    - 记录伪造：同一签名重复使用等
    """

    def __init__(self):
        self.friction_weights = {
            "step_missing": 2.0,
            "order_violation": 1.5,
            "time_anomaly": 1.0,
            "record_forgery": 2.5
        }

    def set_weights(
        self,
        step_missing: float = 2.0,
        order_violation: float = 1.5,
        time_anomaly: float = 1.0,
        record_forgery: float = 2.5
    ):
        """设置摩擦系数权重"""
        self.friction_weights = {
            "step_missing": step_missing,
            "order_violation": order_violation,
            "time_anomaly": time_anomaly,
            "record_forgery": record_forgery
        }

    def calculate_case_friction(
        self,
        case_activities: List[str],
        case_timestamps: List[pd.Timestamp],
        standard_flow: List[str]
    ) -> Dict:
        """
        计算单个案例的摩擦系数

        Args:
            case_activities: 案例活动序列
            case_timestamps: 活动时间序列
            standard_flow: 标准流程定义

        Returns:
            单案例摩擦系数详情
        """
        friction_details = {
            "step_missing": 0,
            "order_violation": 0,
            "time_anomaly": 0,
            "record_forgery": 0
        }

        case_set = set(case_activities)
        standard_set = set(standard_flow)

        missing = standard_set - case_set
        friction_details["step_missing"] = len(missing) / max(len(standard_set), 1)

        order_violations = self._count_order_violations(case_activities, standard_flow)
        friction_details["order_violation"] = order_violations / max(len(standard_flow) - 1, 1)

        time_violations = self._detect_time_anomalies(case_timestamps)
        friction_details["time_anomaly"] = time_violations

        total_friction = (
            friction_details["step_missing"] * self.friction_weights["step_missing"] +
            friction_details["order_violation"] * self.friction_weights["order_violation"] +
            friction_details["time_anomaly"] * self.friction_weights["time_anomaly"] +
            friction_details["record_forgery"] * self.friction_weights["record_forgery"]
        )

        max_possible = sum(self.friction_weights.values())
        normalized_friction = min(total_friction / max_possible, 1.0)

        return {
            "total_friction": normalized_friction,
            "details": friction_details,
            "missing_steps": list(missing)
        }

    def _count_order_violations(
        self,
        case_activities: List[str],
        standard_flow: List[str]
    ) -> int:
        """计算顺序违规次数"""
        violations = 0
        standard_positions = {act: i for i, act in enumerate(standard_flow)}

        for i in range(len(case_activities) - 1):
            current = case_activities[i]
            next_act = case_activities[i + 1]

            if current in standard_positions and next_act in standard_positions:
                if standard_positions[current] > standard_positions[next_act]:
                    violations += 1

        return violations

    def _detect_time_anomalies(
        self,
        timestamps: List[pd.Timestamp]
    ) -> float:
        """检测时间异常（倒填时间等）"""
        if len(timestamps) < 2:
            return 0.0

        violations = 0
        for i in range(len(timestamps) - 1):
            if timestamps[i] < timestamps[i + 1]:
                violations += 1

        return violations / (len(timestamps) - 1)

    def calculate_department_friction(
        self,
        df: pd.DataFrame,
        case_id_col: str,
        activity_col: str,
        timestamp_col: str,
        department_col: str,
        standard_flow: List[str]
    ) -> pd.DataFrame:
        """
        计算科室级摩擦系数

        Args:
            df: 事件日志 DataFrame
            case_id_col: 案例ID列名
            activity_col: 活动列名
            timestamp_col: 时间戳列名
            department_col: 科室列名
            standard_flow: 标准流程定义

        Returns:
            科室摩擦系数 DataFrame
        """
        logger.info("计算科室级摩擦系数...")

        department_friction = []

        for dept, group in df.groupby(department_col):
            case_frictions = []

            for case_id, case_group in group.groupby(case_id_col):
                case_group = case_group.sort_values(timestamp_col)
                activities = case_group[activity_col].tolist()
                timestamps = case_group[timestamp_col].tolist()

                case_result = self.calculate_case_friction(
                    activities, timestamps, standard_flow
                )
                case_frictions.append(case_result["total_friction"])

            avg_friction = np.mean(case_frictions) if case_frictions else 0

            dept_info = {
                "department": dept,
                "avg_friction": avg_friction,
                "case_count": len(case_frictions),
                "high_friction_cases": sum(1 for f in case_frictions if f > 0.5),
                "max_friction": max(case_frictions) if case_frictions else 0,
                "min_friction": min(case_frictions) if case_frictions else 0
            }
            department_friction.append(dept_info)

            logger.info(f"科室 {dept}: 平均摩擦系数 = {avg_friction:.3f}")

        result_df = pd.DataFrame(department_friction)
        result_df = result_df.sort_values("avg_friction", ascending=False)

        return result_df

    def calculate_personal_friction(
        self,
        df: pd.DataFrame,
        case_id_col: str,
        activity_col: str,
        timestamp_col: str,
        resource_col: str,
        standard_flow: List[str]
    ) -> pd.DataFrame:
        """
        计算个人级摩擦系数（可选）

        Args:
            df: 事件日志 DataFrame
            case_id_col: 案例ID列名
            activity_col: 活动列名
            timestamp_col: 时间戳列名
            resource_col: 执行人列名
            standard_flow: 标准流程定义

        Returns:
            个人摩擦系数 DataFrame
        """
        logger.info("计算个人级摩擦系数...")

        personal_friction = []

        for resource, group in df.groupby(resource_col):
            case_frictions = []

            for case_id, case_group in group.groupby(case_id_col):
                case_group = case_group.sort_values(timestamp_col)
                activities = case_group[activity_col].tolist()
                timestamps = case_group[timestamp_col].tolist()

                case_result = self.calculate_case_friction(
                    activities, timestamps, standard_flow
                )
                case_frictions.append(case_result["total_friction"])

            avg_friction = np.mean(case_frictions) if case_frictions else 0

            personal_friction.append({
                "resource": resource,
                "avg_friction": avg_friction,
                "case_count": len(case_frictions)
            })

        return pd.DataFrame(personal_friction).sort_values("avg_friction", ascending=False)

    def generate_friction_histogram(
        self,
        department_df: pd.DataFrame,
        output_path: str
    ):
        """生成科室摩擦系数分布直方图"""
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(10, 6))

        frictions = department_df["avg_friction"].values

        ax.hist(frictions, bins=20, edgecolor="black", alpha=0.7)
        ax.set_xlabel("摩擦系数")
        ax.set_ylabel("科室数量")
        ax.set_title("科室摩擦系数分布")

        plt.tight_layout()
        plt.savefig(output_path, dpi=150)
        plt.close()

        logger.info(f"摩擦系数直方图已保存: {output_path}")
