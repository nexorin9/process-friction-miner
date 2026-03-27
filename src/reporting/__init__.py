"""
制度执行摩擦系数挖掘器 - 报告生成模块
"""

from .llm_reporter import LLMReporter, generate_llm_report

__all__ = ["LLMReporter", "generate_llm_report"]
