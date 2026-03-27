"""
LLM 叙述性报告生成器 - LLM Narrative Report Generator
基于摩擦系数分析结果，生成自然语言的科室合规性叙述报告
"""

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# LLM 配置常量
DEFAULT_LLM_ENDPOINT = "http://localhost:11434/v1/chat/completions"
DEFAULT_LLM_MODEL = "qwen2.5"
ENV_LLM_ENDPOINT = "LLM_API_ENDPOINT"
ENV_LLM_API_KEY = "LLM_API_KEY"
ENV_LLM_MODEL = "LLM_MODEL"


class LLMReporter:
    """
    LLM 叙述性报告生成器

    基于摩擦系数分析结果和违规检测结果，
    生成科室合规性叙述报告，包含：
    - 整体评价
    - 高风险点分析
    - 改进建议
    """

    # 风险等级描述映射
    RISK_LEVELS = {
        "critical": "严重",
        "high": "高",
        "medium": "中",
        "low": "低"
    }

    # 摩擦维度中文名
    DIMENSION_NAMES = {
        "step_missing": "步骤缺失",
        "order_violation": "顺序违规",
        "time_anomaly": "时间异常",
        "forgery": "记录伪造"
    }

    def __init__(
        self,
        llm_endpoint: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        llm_model: Optional[str] = None,
        mock_mode: Optional[bool] = None
    ):
        """
        初始化 LLM 报告生成器

        Args:
            llm_endpoint: LLM API 端点（如 Ollama、本地 API 等）
            llm_api_key: API 密钥（可选，部分接口需要）
            llm_model: 模型名称（如 qwen2.5、gpt-4 等）
            mock_mode: 是否使用 mock 模式；若为 None，则无 API key 时自动启用
        """
        self.llm_endpoint = llm_endpoint or os.environ.get(ENV_LLM_ENDPOINT, DEFAULT_LLM_ENDPOINT)
        self.llm_api_key = llm_api_key or os.environ.get(ENV_LLM_API_KEY, "")
        self.llm_model = llm_model or os.environ.get(ENV_LLM_MODEL, DEFAULT_LLM_MODEL)

        # mock 模式：无 API key 时自动启用 mock（特别是 localhost 无 key 的情况）
        if mock_mode is None:
            self.mock_mode = not self.llm_api_key
        else:
            self.mock_mode = mock_mode

        if self.mock_mode:
            logger.info("LLM 报告生成器运行于 MOCK 模式（不调用真实 LLM）")
        else:
            logger.info(f"LLM 报告生成器将调用: {self.llm_endpoint} (model: {self.llm_model})")

    def generate_department_report(
        self,
        friction_result: Any,
        violation_result: Optional[Any] = None,
        department: Optional[str] = None,
        output_format: str = "markdown"
    ) -> str:
        """
        生成科室合规性叙述报告

        Args:
            friction_result: FrictionAnalysisResult 对象（来自 friction_calculator）
            violation_result: ViolationDetectionResult 对象（可选，来自 violation_detector）
            department: 指定科室；若为 None，则生成全院报告
            output_format: 输出格式（markdown/html/text）

        Returns:
            叙述性报告文本
        """
        logger.info(f"生成{'科室' if department else '全院'}合规性叙述报告...")

        # 构建报告数据摘要
        report_data = self._build_report_summary(friction_result, violation_result, department)

        # 构建 prompt
        prompt = self._build_prompt(report_data, department)

        if self.mock_mode:
            return self._generate_mock_report(report_data, department)
        else:
            return self._call_llm(prompt)

    def _build_report_summary(
        self,
        friction_result: Any,
        violation_result: Optional[Any],
        department: Optional[str]
    ) -> Dict[str, Any]:
        """从分析结果构建报告数据摘要"""
        # 支持两种输入格式：FrictionAnalysisResult 对象 或 dict
        if isinstance(friction_result, dict):
            # 直接使用 dict 格式的报告数据
            data: Dict[str, Any] = {
                "total_cases": friction_result.get("summary", {}).get("total_departments", 0) * 10,  # 估算
                "total_departments": friction_result.get("summary", {}).get("total_departments", 0),
                "overall_friction": friction_result.get("summary", {}).get("avg_friction_overall", 0),
                "high_risk_count": friction_result.get("summary", {}).get("high_risk_count", 0),
                "weights": {"step_missing": 0.35, "order_violation": 0.30, "time_anomaly": 0.20, "forgery": 0.15},
                "violation_distribution": {}
            }
            # 从 department_rankings 构建 high_risk_departments
            rankings = friction_result.get("department_rankings", [])
            data["high_risk_departments"] = [
                (d["department"], d["avg_friction"]) for d in rankings if d["avg_friction"] > 0.3
            ][:5]
        else:
            # FrictionAnalysisResult 对象格式
            data: Dict[str, Any] = {
                "total_cases": friction_result.total_cases,
                "total_departments": friction_result.total_departments,
                "overall_friction": round(friction_result.overall_friction, 3),
                "high_risk_count": len(friction_result.high_risk_departments),
                "weights": friction_result.weights,
                "violation_distribution": friction_result.violation_type_distribution
            }

        # 科室级数据
        if department:
            # 指定科室
            if isinstance(friction_result, dict):
                # 从 dict 格式查找科室数据
                rankings = friction_result.get("department_rankings", [])
                dept_result = next(
                    (d for d in rankings if d.get("department") == department),
                    None
                )
                if dept_result:
                    data["department"] = {
                        "name": dept_result.get("department", department),
                        "friction": dept_result.get("avg_friction", 0),
                        "cases": dept_result.get("case_count", 0),
                        "high_friction_cases": 0,
                        "dimensions": {
                            "step_missing": 0,
                            "order_violation": 0,
                            "time_anomaly": 0,
                            "forgery": 0
                        },
                        "top_violations": []
                    }
            else:
                # FrictionAnalysisResult 对象格式
                dept_result = next(
                    (d for d in friction_result.department_results if d.department == department),
                    None
                )
                if dept_result:
                    data["department"] = {
                        "name": dept_result.department,
                        "friction": round(dept_result.overall_friction, 3),
                        "cases": dept_result.total_cases,
                        "high_friction_cases": dept_result.high_friction_cases,
                        "dimensions": {
                            "step_missing": round(dept_result.avg_step_missing, 3),
                            "order_violation": round(dept_result.avg_order_violation, 3),
                            "time_anomaly": round(dept_result.avg_time_anomaly, 3),
                            "forgery": round(dept_result.avg_forgery, 3)
                        },
                        "top_violations": dept_result.top_violations[:5]
                    }
        else:
            # 全院报告：前5高风险科室
            if isinstance(friction_result, dict):
                rankings = friction_result.get("department_rankings", [])
                # 转换格式以匹配 expected format
                data["top_risk_departments"] = [
                    {"name": d.get("department", ""), "friction": d.get("avg_friction", 0)}
                    for d in rankings[:5]
                ]
            else:
                data["top_risk_departments"] = [
                    {
                        "name": dept,
                        "friction": round(fric, 3)
                    }
                    for dept, fric in friction_result.high_risk_departments[:5]
            ]

        # 违规数据
        if violation_result:
            data["violation_summary"] = {
                "cases_with_violations": violation_result.cases_with_violations,
                "violation_rate": round(violation_result.violation_rate * 100, 1),
                "pattern_counts": {
                    "跳步": violation_result.pattern_counts.get("step_skip", 0),
                    "顺序违规": violation_result.pattern_counts.get("order_violation", 0),
                    "时间倒填": violation_result.pattern_counts.get("backfill", 0),
                    "伪造记录": violation_result.pattern_counts.get("forgery", 0),
                    "快速完成": violation_result.pattern_counts.get("rapid_completion", 0),
                    "绕路": violation_result.pattern_counts.get("detour", 0)
                }
            }

        return data

    def _build_prompt(self, data: Dict[str, Any], department: Optional[str]) -> str:
        """构建 LLM prompt"""
        if department:
            role = f"你是一位医院管理顾问，擅长对特定科室的制度执行摩擦系数数据进行分析和解读。"
            context = self._build_department_context(data)
            instruction = (
                "请基于上述数据，为该科室撰写一份叙述性合规评价报告，要求：\n"
                "1. 整体评价：用通俗语言说明该科室的制度执行情况\n"
                "2. 高风险点：指出摩擦最严重的维度（如步骤缺失、顺序违规等），并解释其业务含义\n"
                "3. 改进建议：给出2-3条可操作的改进建议（面向科室主任/信息科/医务处）\n"
                "语言风格：中式实务、书面语、客观中性、避免有罪推定式叙事\n"
            )
        else:
            role = "你是一位医院管理顾问，擅长对医院制度执行摩擦系数数据进行宏观分析和解读。"
            context = self._build_hospital_context(data)
            instruction = (
                "请基于上述数据，撰写一份全院叙述性合规评价报告，要求：\n"
                "1. 整体评价：用数据叙事说明全院制度执行的整体情况\n"
                "2. 高风险科室：重点分析排名前3的高风险科室及其特征\n"
                "3. 制度执行共性问题：归纳各科室违规的共性模式\n"
                "4. 改进建议：给出面向管理层（医务处、质控办、信息科）的系统性改进建议\n"
                "语言风格：中式实务、书面语、客观中性\n"
            )

        return f"{role}\n\n{context}\n\n{instruction}"

    def _build_department_context(self, data: Dict[str, Any]) -> str:
        """构建科室级报告上下文"""
        dept = data.get("department", {})
        lines = [
            "【数据摘要】",
            f"- 病例总数：{data['total_cases']}",
            f"- 科室名称：{dept.get('name', '未知')}",
            f"- 综合摩擦系数：{dept.get('friction', 0):.3f}",
            f"- 涉及病例数：{dept.get('cases', 0)}",
            f"- 高摩擦病例数：{dept.get('high_friction_cases', 0)}",
            "",
            "【摩擦维度分解】",
        ]

        dims = dept.get("dimensions", {})
        for key, cn_name in self.DIMENSION_NAMES.items():
            val = dims.get(key, 0)
            level = self._friction_to_level(val)
            lines.append(f"- {cn_name}：{val:.3f}（{level}风险）")

        top_v = dept.get("top_violations", [])
        if top_v:
            lines.append("")
            lines.append("【典型违规项】")
            for desc, count in top_v:
                lines.append(f"- {desc}：{count}次")

        v_sum = data.get("violation_summary", {})
        if v_sum:
            lines.append("")
            lines.append("【违规概况】")
            lines.append(f"- 违规病例数：{v_sum.get('cases_with_violations', 0)}")
            lines.append(f"- 违规率：{v_sum.get('violation_rate', 0):.1f}%")

        return "\n".join(lines)

    def _build_hospital_context(self, data: Dict[str, Any]) -> str:
        """构建全院报告上下文"""
        lines = [
            "【全院数据摘要】",
            f"- 病例总数：{data['total_cases']}",
            f"- 科室总数：{data['total_departments']}",
            f"- 全院综合摩擦系数：{data['overall_friction']:.3f}",
            f"- 高风险科室数：{data['high_risk_count']}",
            "",
            "【权重配置】",
        ]

        weights = data.get("weights", {})
        for key, cn_name in self.DIMENSION_NAMES.items():
            w = weights.get(key, 0)
            lines.append(f"- {cn_name}：{w:.0%}")

        top_depts = data.get("top_risk_departments", [])
        if top_depts:
            lines.append("")
            lines.append("【高风险科室排行（前5）】")
            for i, d in enumerate(top_depts, 1):
                lines.append(f"{i}. {d['name']}：摩擦系数 {d['friction']:.3f}")

        v_sum = data.get("violation_summary", {})
        if v_sum:
            lines.append("")
            lines.append("【违规类型分布】")
            for vtype, count in v_sum.get("pattern_counts", {}).items():
                if count > 0:
                    lines.append(f"- {vtype}：{count}次")
            lines.append(f"- 违规率：{v_sum.get('violation_rate', 0):.1f}%")

        return "\n".join(lines)

    def _friction_to_level(self, value: float) -> str:
        """将摩擦系数值转换为风险等级"""
        if value > 0.5:
            return "严重"
        elif value > 0.3:
            return "高"
        elif value > 0.1:
            return "中"
        else:
            return "低"

    def _generate_mock_report(self, data: Dict[str, Any], department: Optional[str]) -> str:
        """生成 Mock 模式下的模板报告（不使用真实 LLM）"""
        if department:
            return self._generate_mock_department_report(data)
        else:
            return self._generate_mock_hospital_report(data)

    def _generate_mock_department_report(self, data: Dict[str, Any]) -> str:
        """生成 Mock 科室报告"""
        dept = data.get("department", {})
        name = dept.get("name", "该科室")
        friction = dept.get("friction", 0)
        level = self._friction_to_level(friction)

        dims = dept.get("dimensions", {})
        worst_dim = max(dims.items(), key=lambda x: x[1]) if dims else (None, 0)
        worst_name = self.DIMENSION_NAMES.get(worst_dim[0], worst_dim[0]) if worst_dim[0] else "未知"

        lines = [
            f"# {name} 制度执行合规性评价报告（MOCK）",
            "",
            "> **说明**：本报告为模板输出，因未检测到有效 LLM 接口（`LLM_API_ENDPOINT` 环境变量未设置或无可用服务）。"
            "如需生成真实 LLM 叙述性报告，请配置本地 Ollama 或其他兼容 LLM API 接口。",
            "",
            "---",
            "",
            "## 一、整体评价",
            "",
            f"该科室本次共分析病例 {dept.get('cases', 0)} 例，综合摩擦系数为 **{friction:.3f}**，风险等级为 **「{level}」**。",
        ]

        if friction > 0.4:
            lines.append("")
            lines.append(
                f"该摩擦系数表明科室在制度执行过程中存在较为明显的偏差，"
                f"建议质控办重点关注并安排现场核查。"
            )
        elif friction > 0.2:
            lines.append("")
            lines.append(
                "该摩擦系数处于中等水平，科室基本能够按照制度流程执行，"
                "但在部分环节仍有改进空间。"
            )
        else:
            lines.append("")
            lines.append(
                "该摩擦系数处于较低水平，表明科室在制度执行方面表现良好，"
                "继续保持现有流程规范。"
            )

        lines.extend([
            "",
            "## 二、高风险维度分析",
            "",
            f"各维度摩擦系数由高到低依次为："
        ])

        sorted_dims = sorted(dims.items(), key=lambda x: x[1], reverse=True)
        for key, val in sorted_dims:
            cn_name = self.DIMENSION_NAMES.get(key, key)
            lines.append(f"- **{cn_name}**：{val:.3f}（{self._friction_to_level(val)}风险）")

        lines.extend([
            "",
            f"其中 **{worst_name}** 维度得分最高（{worst_dim[1]:.3f}），"
            f"建议该科室对照标准流程，重点核查该环节的实际执行情况。"
        ])

        # 改进建议
        lines.extend([
            "",
            "## 三、改进建议",
            "",
            "1. **流程自查**：对照制度流程定义文件，逐项核对实际执行路径，"
            "识别缺失步骤或顺序偏差；",
            "",
            "2. **环节质控**：在 **{worst_name}** 等高摩擦维度对应的业务环节，"
            "增设事前提醒或事后核查机制；",
            "",
            "3. **持续监测**：建议将该科室纳入季度摩擦系数监测名单，"
            "跟踪整改效果。"
        ])

        return "\n".join(lines)

    def _generate_mock_hospital_report(self, data: Dict[str, Any]) -> str:
        """生成 Mock 全院报告"""
        overall = data.get("overall_friction", 0)
        total_depts = data.get("total_departments", 0)
        high_risk = data.get("high_risk_count", 0)
        top_depts = data.get("top_risk_departments", [])

        lines = [
            f"# 全院制度执行合规性评价报告（MOCK）",
            "",
            "> **说明**：本报告为模板输出，因未检测到有效 LLM 接口（`LLM_API_ENDPOINT` 环境变量未设置或无可用服务）。"
            "如需生成真实 LLM 叙述性报告，请配置本地 Ollama 或其他兼容 LLM API 接口。",
            "",
            "---",
            "",
            "## 一、整体评价",
            "",
            f"本次分析覆盖全院 {total_depts} 个科室，共 {data['total_cases']} 例病例。"
            f"全院综合摩擦系数为 **{overall:.3f}**，共有 **{high_risk}** 个科室风险等级为「高」及以上。"
        ]

        if overall > 0.4:
            lines.append("")
            lines.append(
                "全院摩擦系数处于较高水平，制度执行偏离现象较为普遍，"
                "建议院领导层高度重视，由医务处牵头开展全院制度执行专项整治。"
            )
        elif overall > 0.25:
            lines.append("")
            lines.append(
                "全院摩擦系数处于中等水平，大部分科室能够基本按制度执行，"
                "但个别科室偏差较大，需要针对性干预。"
            )
        else:
            lines.append("")
            lines.append(
                "全院摩擦系数处于较低水平，表明医院整体制度执行情况良好，"
                "继续保持现有质量管理机制。"
            )

        if top_depts:
            lines.extend([
                "",
                "## 二、高风险科室分析",
                ""
            ])
            for i, d in enumerate(top_depts[:3], 1):
                level = self._friction_to_level(d["friction"])
                lines.append(f"**{i}. {d['name']}**（摩擦系数 {d['friction']:.3f}，{level}风险）")

        # 共性问题
        v_sum = data.get("violation_summary", {})
        if v_sum:
            pattern_counts = v_sum.get("pattern_counts", {})
            sorted_patterns = sorted(pattern_counts.items(), key=lambda x: x[1], reverse=True)
            top_patterns = [p for p in sorted_patterns if p[1] > 0][:3]

            if top_patterns:
                lines.extend([
                    "",
                    "## 三、制度执行共性问题",
                    ""
                ])
                for vtype, count in top_patterns:
                    lines.append(f"- **{vtype}**：全院共检出 {count} 例，为最常见的违规模式")

        # 改进建议
        lines.extend([
            "",
            "## 四、改进建议",
            "",
            "1. **重点科室督办**：对高风险科室，由医务处/质控办下发整改通知，"
            "要求限期提交整改方案；",
            "",
            "2. **共性问题专项治理**：针对跳步、时间倒填等高频违规模式，"
            "在信息系统层面增加拦截或提示功能（如医嘱闭环校验）；",
            "",
            "3. **建立长效机制**：建议每季度运行一次摩擦系数分析，"
            "将结果纳入科室绩效考核，形成持续改进闭环。"
        ])

        return "\n".join(lines)

    def _call_llm(self, prompt: str) -> str:
        """调用 LLM API 生成报告"""
        import requests

        headers = {
            "Content-Type": "application/json"
        }
        if self.llm_api_key:
            headers["Authorization"] = f"Bearer {self.llm_api_key}"

        payload = {
            "model": self.llm_model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 2000
        }

        try:
            response = requests.post(
                self.llm_endpoint,
                headers=headers,
                json=payload,
                timeout=60
            )
            response.raise_for_status()
            result = response.json()

            # 解析 Ollama / OpenAI 兼容格式
            if "choices" in result:
                return result["choices"][0]["message"]["content"]
            elif "response" in result:
                return result["response"]
            else:
                logger.warning(f"LLM 返回格式未知: {result}")
                return f"LLM 返回：{json.dumps(result, ensure_ascii=False)}"

        except requests.exceptions.Timeout:
            logger.error("LLM API 请求超时")
            return "LLM 报告生成失败：API 请求超时（>60s），请检查 LLM 服务状态。"
        except requests.exceptions.ConnectionError:
            logger.error(f"LLM API 连接失败：{self.llm_endpoint}")
            return (
                "LLM 报告生成失败：无法连接到 LLM 接口。\n"
                f"请确认 {self.llm_endpoint} 可用，或配置正确的 LLM_API_ENDPOINT 环境变量。\n"
                "系统将回退到模板报告。"
            )
        except Exception as e:
            logger.error(f"LLM API 调用失败: {e}")
            return f"LLM 报告生成失败：{str(e)}"

    def generate_high_risk_cases_report(
        self,
        friction_result: Any,
        limit: int = 10
    ) -> str:
        """
        生成高风险病例叙述报告（面向病案质控）

        Args:
            friction_result: FrictionAnalysisResult 对象
            limit: 最多返回病例数

        Returns:
            叙述性报告文本
        """
        high_cases = [
            c for c in friction_result.case_results
            if c.overall_friction >= 0.5
        ][:limit]

        if not high_cases:
            return "本期未发现高风险病例（摩擦系数 >= 0.5）。"

        lines = [
            f"# 高风险病例质控报告（TOP {len(high_cases)}）",
            "",
            "以下病例摩擦系数较高，建议病案室重点核查：",
            ""
        ]

        for i, case in enumerate(high_cases, 1):
            lines.append(f"## {i}. 病例 {case.case_id}（{case.department}）")
            lines.append(f"- 综合摩擦系数：{case.overall_friction:.3f}")
            lines.append(f"- 步骤缺失分：{case.step_missing_score:.3f}")
            lines.append(f"- 顺序违规分：{case.order_violation_score:.3f}")
            lines.append(f"- 时间异常分：{case.time_anomaly_score:.3f}")
            lines.append(f"- 伪造记录分：{case.forgery_score:.3f}")

            if case.missing_steps:
                lines.append(f"- 缺失步骤：{', '.join(case.missing_steps)}")
            if case.order_violations:
                violations_str = ", ".join(
                    [f"{actual}→{should}" for actual, should in case.order_violations[:3]]
                )
                lines.append(f"- 顺序违规：{violations_str}")

            lines.append("")

        return "\n".join(lines)


def generate_llm_report(
    friction_result: Any,
    violation_result: Optional[Any] = None,
    department: Optional[str] = None,
    llm_endpoint: Optional[str] = None,
    llm_api_key: Optional[str] = None,
    llm_model: Optional[str] = None,
    output_path: Optional[str] = None
) -> str:
    """
    便捷函数：生成 LLM 叙述性报告

    Args:
        friction_result: FrictionAnalysisResult 对象
        violation_result: ViolationDetectionResult 对象（可选）
        department: 指定科室（可选）
        llm_endpoint: LLM API 端点（可选，从环境变量读取）
        llm_api_key: API 密钥（可选）
        llm_model: 模型名称（可选）
        output_path: 输出文件路径（可选）

    Returns:
        报告文本
    """
    reporter = LLMReporter(
        llm_endpoint=llm_endpoint,
        llm_api_key=llm_api_key,
        llm_model=llm_model
    )

    report = reporter.generate_department_report(
        friction_result=friction_result,
        violation_result=violation_result,
        department=department
    )

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(report)
        logger.info(f"LLM 报告已保存: {output_path}")

    return report


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 添加项目路径
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    logging.basicConfig(level=logging.INFO)

    # 测试 mock 模式报告生成
    from src.analysis.friction_calculator import FrictionCalculator
    from src.analysis.violation_detector import ViolationDetector
    from src.data.his_event_generator import HISEventGenerator
    from src.config.process_definition import get_default_hospitalization_process

    print("生成测试事件日志...")
    generator = HISEventGenerator(seed=42)
    df = generator.generate_event_log(
        num_cases=100,
        compliant_ratio=0.4,
        mild_ratio=0.3,
        moderate_ratio=0.2,
        severe_ratio=0.1
    )

    process_def = get_default_hospitalization_process()

    print("计算摩擦系数...")
    calculator = FrictionCalculator()
    friction_result = calculator.analyze(
        df,
        process_definition=process_def,
        department_col="department",
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp"
    )

    print("检测违规模式...")
    detector = ViolationDetector(process_definition=process_def)
    violation_result = detector.detect(
        df,
        case_id_col="case_id",
        activity_col="activity",
        timestamp_col="timestamp",
        department_col="department",
        resource_col="resource"
    )

    # 测试全院报告（mock 模式）
    print("\n=== 全院 LLM 报告（MOCK）===")
    report = generate_llm_report(
        friction_result=friction_result,
        violation_result=violation_result,
        department=None
    )
    print(report)

    # 测试科室报告（mock 模式）
    print("\n=== 科室 LLM 报告（MOCK）===")
    if friction_result.department_results:
        dept_name = friction_result.department_results[0].department
        report = generate_llm_report(
            friction_result=friction_result,
            violation_result=violation_result,
            department=dept_name
        )
        print(report)
