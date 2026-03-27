"""
违规路径检测器 - Violation Pattern Detector
从 HIS 事件日志中检测典型违规模式：跳步、绕路、倒填、伪造、多人同人签等
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import Counter, defaultdict
import logging
import re

logger = logging.getLogger(__name__)


@dataclass
class ViolationPattern:
    """违规模式定义"""
    pattern_type: str           # 模式类型: step_skip, order_violation, backfill, forgery, multi_person_sign
    name: str                   # 模式名称（中文）
    description: str            # 模式描述
    severity: str               # 严重程度: low, medium, high, critical
    affected_case_ids: List[str] = field(default_factory=list)  # 涉及的病例ID列表
    occurrence_count: int = 0  # 出现次数
    evidence: List[Dict] = field(default_factory=list)  # 证据列表


@dataclass
class ViolationPath:
    """违规路径"""
    path_id: str
    path_sequence: List[str]           # 违规路径活动序列
    occurrence_count: int              # 出现次数
    affected_cases: List[str]          # 涉及的病例ID
    pattern_types: List[str]           # 包含的违规模式类型
    description: str                   # 路径描述


@dataclass
class ViolationDetectionResult:
    """违规检测结果"""
    total_cases: int = 0
    cases_with_violations: int = 0
    violation_rate: float = 0.0       # 违规率

    # 各类型违规统计
    pattern_counts: Dict[str, int] = field(default_factory=dict)
    pattern_details: List[ViolationPattern] = field(default_factory=list)

    # 典型违规路径
    typical_violation_paths: List[ViolationPath] = field(default_factory=list)

    # 违规排行（按科室）
    department_violation_ranking: List[Tuple[str, int, float]] = field(default_factory=list)

    # 高风险病例
    high_risk_cases: List[Dict] = field(default_factory=list)


class ViolationPatternLibrary:
    """
    预定义违规模式库
    """

    # 模式类型常量
    STEP_SKIP = "step_skip"           # 跳步
    ORDER_VIOLATION = "order_violation"  # 顺序违规
    BACKFILL = "backfill"             # 时间倒填
    FORGERY = "forgery"               # 伪造记录
    MULTI_PERSON_SIGN = "multi_person_sign"  # 多人同人签
    RAPID_COMPLETION = "rapid_completion"    # 可疑快速完成
    DETOUR = "detour"                 # 绕路（添加非必要步骤）

    @classmethod
    def get_pattern_info(cls, pattern_type: str) -> Dict[str, str]:
        """获取模式信息"""
        patterns = {
            cls.STEP_SKIP: {
                "name": "跳步",
                "description": "跳过必检项目或标准流程中的必要步骤",
                "severity": "high"
            },
            cls.ORDER_VIOLATION: {
                "name": "顺序违规",
                "description": "违反标准流程的先后顺序",
                "severity": "medium"
            },
            cls.BACKFILL: {
                "name": "时间倒填",
                "description": "记录时间早于前序活动（时间倒填）",
                "severity": "high"
            },
            cls.FORGERY: {
                "name": "伪造记录",
                "description": "存在批量伪造记录的可疑模式",
                "severity": "critical"
            },
            cls.MULTI_PERSON_SIGN: {
                "name": "多人同人签",
                "description": "同一医护人员同时处理多个病例（产能异常）",
                "severity": "medium"
            },
            cls.RAPID_COMPLETION: {
                "name": "可疑快速完成",
                "description": "步骤在异常短的时间内完成",
                "severity": "medium"
            },
            cls.DETOUR: {
                "name": "绕路",
                "description": "添加非必要步骤或重复已完成的步骤",
                "severity": "low"
            }
        }
        return patterns.get(pattern_type, {
            "name": "未知",
            "description": "未知的违规模式",
            "severity": "low"
        })


class ViolationDetector:
    """
    违规路径检测器

    从事件日志中检测预定义的违规模式，统计违规类型分布，
    提取典型违规路径，生成违规模式排行。
    """

    def __init__(self, process_definition=None):
        """
        初始化违规检测器

        Args:
            process_definition: 流程定义对象（可选）
        """
        self.process_definition = process_definition
        self.library = ViolationPatternLibrary()

    def detect(
        self,
        event_log: pd.DataFrame,
        case_id_col: str = "case_id",
        activity_col: str = "activity",
        timestamp_col: str = "timestamp",
        department_col: str = "department",
        resource_col: str = "resource"
    ) -> ViolationDetectionResult:
        """
        检测事件日志中的违规模式

        Args:
            event_log: 事件日志 DataFrame
            case_id_col: 病例ID列名
            activity_col: 活动列名
            timestamp_col: 时间戳列名
            department_col: 科室列名
            resource_col: 资源列名（医护人员）

        Returns:
            ViolationDetectionResult: 违规检测结果
        """
        logger.info(f"开始违规模式检测: {len(event_log)} 条事件")

        # 确保时间戳列是datetime类型
        df = event_log.copy()
        if timestamp_col in df.columns:
            df[timestamp_col] = pd.to_datetime(df[timestamp_col])

        # 获取必检项目列表
        required_activities = self._get_required_activities()

        # 获取标准顺序约束
        standard_order = self._get_standard_order()

        # 统计变量
        total_cases = df[case_id_col].nunique()
        cases_with_violations = set()
        all_patterns: List[ViolationPattern] = []

        # 各类型违规计数器
        pattern_counts: Dict[str, int] = {
            ViolationPatternLibrary.STEP_SKIP: 0,
            ViolationPatternLibrary.ORDER_VIOLATION: 0,
            ViolationPatternLibrary.BACKFILL: 0,
            ViolationPatternLibrary.FORGERY: 0,
            ViolationPatternLibrary.MULTI_PERSON_SIGN: 0,
            ViolationPatternLibrary.RAPID_COMPLETION: 0,
            ViolationPatternLibrary.DETOUR: 0
        }

        # 科室违规统计
        department_violations: Dict[str, int] = defaultdict(int)

        # 高风险病例
        high_risk_cases: List[Dict] = []

        # 违规路径存储: {path_key: [activities, pattern_types, case_ids]}
        violation_paths: Dict[str, Tuple[List[str], List[str], set]] = {}

        # 分析每个病例
        for case_id in df[case_id_col].unique():
            case_df = df[df[case_id_col] == case_id].sort_values(timestamp_col)

            if len(case_df) == 0:
                continue

            case_activities = case_df[activity_col].tolist()
            case_timestamps = case_df[timestamp_col].tolist()
            case_resources = case_df[resource_col].tolist() if resource_col in case_df.columns else []
            case_department = case_df[department_col].iloc[0] if department_col in case_df.columns else "未知"

            case_violations: List[Dict] = []
            path_key = " -> ".join(case_activities)

            # 1. 检测跳步
            skip_violations = self._detect_step_skip(
                case_activities, required_activities
            )
            if skip_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.STEP_SKIP] += len(skip_violations)
                department_violations[case_department] += len(skip_violations)
                case_violations.extend(skip_violations)

                # 记录违规路径
                if path_key not in violation_paths:
                    violation_paths[path_key] = (case_activities, [ViolationPatternLibrary.STEP_SKIP], {case_id})
                else:
                    violation_paths[path_key][1].append(ViolationPatternLibrary.STEP_SKIP)
                    violation_paths[path_key][2].add(case_id)

            # 2. 检测顺序违规
            order_violations = self._detect_order_violation(
                case_activities, standard_order
            )
            if order_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.ORDER_VIOLATION] += len(order_violations)
                department_violations[case_department] += len(order_violations)
                case_violations.extend(order_violations)

                if path_key not in violation_paths:
                    violation_paths[path_key] = (case_activities, [ViolationPatternLibrary.ORDER_VIOLATION], {case_id})
                else:
                    violation_paths[path_key][1].append(ViolationPatternLibrary.ORDER_VIOLATION)
                    violation_paths[path_key][2].add(case_id)

            # 3. 检测时间倒填
            backfill_violations = self._detect_backfill(
                case_df, activity_col, timestamp_col
            )
            if backfill_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.BACKFILL] += len(backfill_violations)
                department_violations[case_department] += len(backfill_violations)
                case_violations.extend(backfill_violations)

                if path_key not in violation_paths:
                    violation_paths[path_key] = (case_activities, [ViolationPatternLibrary.BACKFILL], {case_id})
                else:
                    violation_paths[path_key][1].append(ViolationPatternLibrary.BACKFILL)
                    violation_paths[path_key][2].add(case_id)

            # 4. 检测伪造记录
            forgery_violations = self._detect_forgery(
                case_df, activity_col, timestamp_col
            )
            if forgery_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.FORGERY] += len(forgery_violations)
                department_violations[case_department] += len(forgery_violations)
                case_violations.extend(forgery_violations)

                if path_key not in violation_paths:
                    violation_paths[path_key] = (case_activities, [ViolationPatternLibrary.FORGERY], {case_id})
                else:
                    violation_paths[path_key][1].append(ViolationPatternLibrary.FORGERY)
                    violation_paths[path_key][2].add(case_id)

            # 5. 检测快速完成
            rapid_violations = self._detect_rapid_completion(
                case_df, activity_col, timestamp_col
            )
            if rapid_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.RAPID_COMPLETION] += len(rapid_violations)
                department_violations[case_department] += len(rapid_violations)
                case_violations.extend(rapid_violations)

            # 6. 检测绕路（重复步骤）
            detour_violations = self._detect_detour(case_activities)
            if detour_violations:
                cases_with_violations.add(case_id)
                pattern_counts[ViolationPatternLibrary.DETOUR] += len(detour_violations)
                department_violations[case_department] += len(detour_violations)
                case_violations.extend(detour_violations)

            # 如果有违规，记录为高风险病例
            if case_violations:
                violation_count = len(case_violations)
                severity = self._calculate_case_severity(case_violations)
                high_risk_cases.append({
                    "case_id": case_id,
                    "department": case_department,
                    "violation_count": violation_count,
                    "severity": severity,
                    "violation_types": list(set([v["type"] for v in case_violations])),
                    "activities": case_activities
                })

        # 6. 检测多人同人签（跨病例）
        multi_person_violations = self._detect_multi_person_sign(
            df, case_id_col, resource_col, timestamp_col
        )
        if multi_person_violations:
            for case_id in multi_person_violations["affected_cases"]:
                cases_with_violations.add(case_id)
            pattern_counts[ViolationPatternLibrary.MULTI_PERSON_SIGN] = len(
                multi_person_violations["affected_cases"]
            )

        # 构建违规模式详情
        for pattern_type, count in pattern_counts.items():
            if count > 0:
                info = self.library.get_pattern_info(pattern_type)
                pattern = ViolationPattern(
                    pattern_type=pattern_type,
                    name=info["name"],
                    description=info["description"],
                    severity=info["severity"],
                    occurrence_count=count
                )
                all_patterns.append(pattern)

        # 提取典型违规路径
        typical_paths = self._extract_typical_paths(violation_paths)

        # 科室违规排行
        dept_ranking = [
            (dept, count, count / total_cases if total_cases > 0 else 0)
            for dept, count in department_violations.items()
        ]
        dept_ranking.sort(key=lambda x: x[1], reverse=True)

        # 计算违规率
        violation_rate = len(cases_with_violations) / total_cases if total_cases > 0 else 0

        # 按严重程度排序高风险病例
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        high_risk_cases.sort(key=lambda x: (
            severity_order.get(x["severity"], 4),
            x["violation_count"]
        ), reverse=True)

        result = ViolationDetectionResult(
            total_cases=total_cases,
            cases_with_violations=len(cases_with_violations),
            violation_rate=violation_rate,
            pattern_counts={k: v for k, v in pattern_counts.items() if v > 0},
            pattern_details=all_patterns,
            typical_violation_paths=typical_paths[:10],  # 最多10条典型路径
            department_violation_ranking=dept_ranking,
            high_risk_cases=high_risk_cases[:20]  # 最多20个高风险病例
        )

        logger.info(f"违规检测完成: {result.cases_with_violations}/{result.total_cases} 病例存在违规")
        logger.info(f"违规类型分布: {result.pattern_counts}")

        return result

    def _get_required_activities(self) -> List[str]:
        """从流程定义中获取必检项目列表"""
        if self.process_definition is None:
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
                node.activity_key for node in self.process_definition.get_required_nodes()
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

    def _get_standard_order(self) -> List[Tuple[str, str]]:
        """从流程定义中获取标准顺序约束 [(before, after)]"""
        if self.process_definition is None:
            return []

        try:
            node_to_activity = {node.id: node.activity_key for node in self.process_definition.nodes}
            constraints = []

            for constraint in self.process_definition.sequential_constraints:
                from_act = node_to_activity.get(constraint.from_node)
                to_act = node_to_activity.get(constraint.to_node)
                if from_act and to_act:
                    constraints.append((from_act, to_act))

            return constraints
        except Exception as e:
            logger.warning(f"获取顺序约束失败: {e}")
            return []

    def _detect_step_skip(
        self,
        activities: List[str],
        required_activities: List[str]
    ) -> List[Dict]:
        """检测跳步违规"""
        violations = []
        missing_required = [a for a in required_activities if a not in activities]

        for activity in missing_required:
            violations.append({
                "type": ViolationPatternLibrary.STEP_SKIP,
                "activity": activity,
                "description": f"跳过了必检项目: {activity}"
            })

        return violations

    def _detect_order_violation(
        self,
        activities: List[str],
        standard_order: List[Tuple[str, str]]
    ) -> List[Dict]:
        """检测顺序违规"""
        if not standard_order:
            return []

        violations = []
        activity_positions = {a: i for i, a in enumerate(activities)}

        for before_act, after_act in standard_order:
            if before_act in activity_positions and after_act in activity_positions:
                # 如果应该先执行 before_act 但实际先执行了 after_act
                if activity_positions[after_act] < activity_positions[before_act]:
                    violations.append({
                        "type": ViolationPatternLibrary.ORDER_VIOLATION,
                        "activity": after_act,
                        "expected_after": before_act,
                        "description": f"{after_act} 应该在 {before_act} 之后执行"
                    })

        return violations

    def _detect_backfill(
        self,
        case_df: pd.DataFrame,
        activity_col: str,
        timestamp_col: str
    ) -> List[Dict]:
        """检测时间倒填"""
        violations = []
        case_df = case_df.sort_values(timestamp_col)
        timestamps = case_df[timestamp_col].tolist()

        for i in range(1, len(timestamps)):
            if timestamps[i] < timestamps[i - 1]:
                time_diff_hours = (timestamps[i - 1] - timestamps[i]).total_seconds() / 3600
                violations.append({
                    "type": ViolationPatternLibrary.BACKFILL,
                    "activity": case_df.iloc[i][activity_col],
                    "expected_after": case_df.iloc[i - 1][activity_col],
                    "time_diff_hours": time_diff_hours,
                    "description": f"时间倒填: {case_df.iloc[i][activity_col]} 时间早于 {case_df.iloc[i - 1][activity_col]} {time_diff_hours:.1f} 小时"
                })

        return violations

    def _detect_forgery(
        self,
        case_df: pd.DataFrame,
        activity_col: str,
        timestamp_col: str
    ) -> List[Dict]:
        """检测伪造记录模式"""
        violations = []
        timestamps = case_df[timestamp_col].tolist()

        # 检查1：相同时间戳的多个活动（批量伪造迹象）
        if len(timestamps) > 2:
            time_counts = Counter(timestamps)
            same_time_count = sum(1 for c in time_counts.values() if c > 1)
            if same_time_count > len(timestamps) * 0.3:  # 超过30%的事件在同一时间戳
                violations.append({
                    "type": ViolationPatternLibrary.FORGERY,
                    "indicator": "批量相同时间戳",
                    "count": same_time_count,
                    "description": f"批量伪造: {same_time_count}个事件时间戳完全相同"
                })
                return violations  # 已经检测到伪造，直接返回

        # 检查2：完全相同的时间间隔（机器人生成迹象）
        if len(timestamps) > 3:
            intervals = []
            for i in range(1, len(timestamps)):
                diff = (timestamps[i] - timestamps[i - 1]).total_seconds()
                intervals.append(diff)

            unique_intervals = set(intervals)
            if len(unique_intervals) == 1 and intervals[0] < 60:  # 间隔完全相同且小于1分钟
                violations.append({
                    "type": ViolationPatternLibrary.FORGERY,
                    "indicator": "规律性时间间隔",
                    "interval_seconds": intervals[0],
                    "description": f"可疑规律: 所有事件间隔完全相同 ({intervals[0]}秒)"
                })

        return violations

    def _detect_rapid_completion(
        self,
        case_df: pd.DataFrame,
        activity_col: str,
        timestamp_col: str
    ) -> List[Dict]:
        """检测可疑的快速完成"""
        violations = []
        case_df = case_df.sort_values(timestamp_col)
        timestamps = case_df[timestamp_col].tolist()

        for i in range(1, len(timestamps)):
            diff = (timestamps[i] - timestamps[i - 1]).total_seconds() / 3600  # 转换为小时
            if 0 < diff < 0.5:  # 少于30分钟完成一个步骤
                violations.append({
                    "type": ViolationPatternLibrary.RAPID_COMPLETION,
                    "activity": case_df.iloc[i][activity_col],
                    "previous_activity": case_df.iloc[i - 1][activity_col],
                    "time_diff_hours": diff,
                    "description": f"可疑快速完成: {case_df.iloc[i][activity_col]} 在 {diff*60:.0f} 分钟内完成"
                })

        return violations

    def _detect_detour(self, activities: List[str]) -> List[Dict]:
        """检测绕路（重复步骤）"""
        violations = []

        # 检测重复的活动（非连续重复是正常的，连续重复是绕路）
        seen: Dict[str, int] = {}
        for i, activity in enumerate(activities):
            if activity in seen:
                # 检查是否是连续重复
                if i > 0 and activities[i - 1] == activity:
                    violations.append({
                        "type": ViolationPatternLibrary.DETOUR,
                        "activity": activity,
                        "description": f"绕路/重复: {activity} 被重复执行（连续）"
                    })
            seen[activity] = i

        return violations

    def _detect_multi_person_sign(
        self,
        df: pd.DataFrame,
        case_id_col: str,
        resource_col: str,
        timestamp_col: str
    ) -> Dict[str, Any]:
        """
        检测多人同人签（同一医护人员在短时间内处理多个病例）
        注意：这是一个跨病例的检测
        """
        if resource_col not in df.columns:
            return {"detected": False, "affected_cases": []}

        df = df.sort_values([resource_col, timestamp_col])

        affected_cases = set()
        suspicious_records = []

        for resource in df[resource_col].unique():
            if pd.isna(resource) or resource == "未知":
                continue

            resource_df = df[df[resource_col] == resource].sort_values(timestamp_col)

            if len(resource_df) < 2:
                continue

            # 检查是否有时间重叠（同一时间处理多个病例）
            for i in range(len(resource_df) - 1):
                current_case = resource_df.iloc[i][case_id_col]
                current_time = resource_df.iloc[i][timestamp_col]

                # 检查后续病例是否有时间重叠
                for j in range(i + 1, len(resource_df)):
                    next_case = resource_df.iloc[j][case_id_col]
                    next_time = resource_df.iloc[j][timestamp_col]

                    # 如果两个病例ID不同但时间非常接近（<5分钟）
                    if current_case != next_case:
                        time_diff = abs((next_time - current_time).total_seconds()) / 3600
                        if time_diff < 0.083:  # 5分钟 = 0.083小时
                            affected_cases.add(current_case)
                            affected_cases.add(next_case)
                            suspicious_records.append({
                                "resource": resource,
                                "case_1": current_case,
                                "case_2": next_case,
                                "time_diff_minutes": time_diff * 60
                            })

        return {
            "detected": len(affected_cases) > 0,
            "affected_cases": list(affected_cases),
            "suspicious_records": suspicious_records[:10]  # 最多返回10条
        }

    def _calculate_case_severity(self, violations: List[Dict]) -> str:
        """计算病例严重程度"""
        type_to_severity = {
            ViolationPatternLibrary.FORGERY: 4,
            ViolationPatternLibrary.BACKFILL: 3,
            ViolationPatternLibrary.STEP_SKIP: 3,
            ViolationPatternLibrary.ORDER_VIOLATION: 2,
            ViolationPatternLibrary.RAPID_COMPLETION: 2,
            ViolationPatternLibrary.DETOUR: 1,
            ViolationPatternLibrary.MULTI_PERSON_SIGN: 2
        }

        max_severity = 0
        for v in violations:
            severity = type_to_severity.get(v["type"], 0)
            max_severity = max(max_severity, severity)

        severity_map = {
            4: "critical",
            3: "high",
            2: "medium",
            1: "low"
        }
        return severity_map.get(max_severity, "low")

    def _extract_typical_paths(
        self,
        violation_paths: Dict[str, Tuple[List[str], List[str], set]]
    ) -> List[ViolationPath]:
        """提取典型违规路径"""
        typical_paths = []

        for path_key, (activities, pattern_types, case_ids) in violation_paths.items():
            if len(pattern_types) == 0:
                continue

            path_id = f"VP_{len(typical_paths) + 1:03d}"
            unique_patterns = list(set(pattern_types))
            pattern_names = [self.library.get_pattern_info(p)["name"] for p in unique_patterns]

            typical_paths.append(ViolationPath(
                path_id=path_id,
                path_sequence=activities,
                occurrence_count=len(case_ids),
                affected_cases=list(case_ids)[:5],  # 最多5个示例病例ID
                pattern_types=unique_patterns,
                description=f"包含违规: {', '.join(pattern_names)}"
            ))

        # 按出现次数排序
        typical_paths.sort(key=lambda x: x.occurrence_count, reverse=True)

        return typical_paths

    def get_violation_summary_dataframe(
        self,
        result: ViolationDetectionResult
    ) -> pd.DataFrame:
        """
        获取违规汇总表格

        Args:
            result: 违规检测结果

        Returns:
            DataFrame: 违规类型汇总表
        """
        data = []
        for pattern in result.pattern_details:
            info = self.library.get_pattern_info(pattern.pattern_type)
            data.append({
                "违规类型": pattern.name,
                "模式类型": pattern.pattern_type,
                "出现次数": pattern.occurrence_count,
                "严重程度": pattern.severity,
                "描述": pattern.description
            })

        df = pd.DataFrame(data)
        if len(df) > 0:
            df = df.sort_values("出现次数", ascending=False)
        return df

    def get_department_ranking_dataframe(
        self,
        result: ViolationDetectionResult
    ) -> pd.DataFrame:
        """
        获取科室违规排行

        Args:
            result: 违规检测结果

        Returns:
            DataFrame: 科室违规排行
        """
        data = []
        for dept, count, rate in result.department_violation_ranking:
            data.append({
                "科室": dept,
                "违规次数": count,
                "违规率": f"{rate:.1%}"
            })

        return pd.DataFrame(data)

    def get_high_risk_cases_dataframe(
        self,
        result: ViolationDetectionResult
    ) -> pd.DataFrame:
        """
        获取高风险病例表格

        Args:
            result: 违规检测结果

        Returns:
            DataFrame: 高风险病例表
        """
        data = []
        for case in result.high_risk_cases:
            data.append({
                "病例ID": case["case_id"],
                "科室": case["department"],
                "违规次数": case["violation_count"],
                "严重程度": case["severity"],
                "违规类型": ", ".join(case["violation_types"]),
                "活动序列": " -> ".join(case["activities"][:5]) + ("..." if len(case["activities"]) > 5 else "")
            })

        df = pd.DataFrame(data)
        if len(df) > 0:
            df = df.sort_values(["严重程度", "违规次数"], ascending=[True, False])
        return df


def detect_violations_from_csv(
    csv_path: str,
    process_definition=None,
    **kwargs
) -> ViolationDetectionResult:
    """
    便捷函数：从 CSV 文件检测违规

    Args:
        csv_path: 事件日志 CSV 文件路径
        process_definition: 流程定义对象（可选）
        **kwargs: 传递给 detect 的其他参数

    Returns:
        ViolationDetectionResult: 违规检测结果
    """
    df = pd.read_csv(csv_path)
    detector = ViolationDetector(process_definition=process_definition)
    return detector.detect(df, **kwargs)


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

    # 检测违规
    print("\n检测违规模式...")
    detector = ViolationDetector(process_definition=process_def)
    result = detector.detect(
        df,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp",
        department_col="department",
        resource_col="resource"
    )

    # 输出结果
    print(f"\n违规检测结果:")
    print(f"- 总病例数: {result.total_cases}")
    print(f"- 存在违规的病例: {result.cases_with_violations}")
    print(f"- 违规率: {result.violation_rate:.1%}")

    print(f"\n违规类型分布:")
    for ptype, count in result.pattern_counts.items():
        print(f"  {ptype}: {count}")

    print(f"\n科室违规排行:")
    for dept, count, rate in result.department_violation_ranking[:5]:
        print(f"  {dept}: {count}次 ({rate:.1%})")

    print(f"\n典型违规路径数: {len(result.typical_violation_paths)}")
    for path in result.typical_violation_paths[:3]:
        print(f"  {path.path_id}: {path.description}")
        print(f"    路径: {' -> '.join(path.path_sequence[:5])}...")
        print(f"    出现次数: {path.occurrence_count}")

    # 生成汇总表
    print("\n违规类型汇总表:")
    summary_df = detector.get_violation_summary_dataframe(result)
    print(summary_df.to_string(index=False))

    print("\n高风险病例:")
    high_risk_df = detector.get_high_risk_cases_dataframe(result)
    print(high_risk_df.head(10).to_string(index=False))