"""
摩擦分析模块 - Analysis Module

包含摩擦系数计算、违规检测等分析功能
"""

from src.analysis.friction_calculator import (
    FrictionCalculator,
    FrictionAnalysisResult,
    CaseFrictionResult,
    DepartmentFrictionResult,
    calculate_friction_from_csv
)

from src.analysis.violation_detector import (
    ViolationDetector,
    ViolationDetectionResult,
    ViolationPattern,
    ViolationPatternLibrary,
    detect_violations_from_csv
)

__all__ = [
    "FrictionCalculator",
    "FrictionAnalysisResult",
    "CaseFrictionResult",
    "DepartmentFrictionResult",
    "calculate_friction_from_csv",
    "ViolationDetector",
    "ViolationDetectionResult",
    "ViolationPattern",
    "ViolationPatternLibrary",
    "detect_violations_from_csv"
]