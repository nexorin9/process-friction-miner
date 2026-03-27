"""
制度流程定义加载器 - Process Definition Loader
支持 YAML/JSON 格式的标准流程定义文件
"""

import yaml
import json
from typing import Dict, List, Optional, Set, Any
from dataclasses import dataclass, field
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


@dataclass
class ProcessNode:
    """流程节点定义"""
    id: str                           # 节点唯一标识
    name: str                         # 节点名称（显示用）
    activity_key: str                  # 对应 HIS 事件中的 activity 字段值
    node_type: str = "task"           # 节点类型: task, start, end, parallel, gateway
    required: bool = True             # 是否为必检项目
    department: Optional[str] = None  # 所属科室
    duration_hours: Optional[int] = None  # 标准耗时（小时）
    description: Optional[str] = None # 节点描述


@dataclass
class SequentialConstraint:
    """顺序约束定义"""
    from_node: str    # 前置节点 ID
    to_node: str      # 后置节点 ID
    constraint_type: str = "must_follow"  # 约束类型: must_follow, cannot_precede


@dataclass
class ParallelNodes:
    """并行节点定义（可同时执行）"""
    nodes: List[str]  # 并行执行的节点 ID 列表
    group_id: str     # 并行组 ID


@dataclass
class ProcessDefinition:
    """
    制度流程定义

    包含标准流程的节点、顺序约束、并行节点等信息
    """

    name: str                                 # 流程名称
    version: str = "1.0"                      # 流程定义版本
    description: Optional[str] = None         # 流程描述
    nodes: List[ProcessNode] = field(default_factory=list)           # 流程节点列表
    sequential_constraints: List[SequentialConstraint] = field(default_factory=list)  # 顺序约束列表
    parallel_groups: List[ParallelNodes] = field(default_factory=list)  # 并行节点组列表

    # 快捷访问映射
    _node_map: Dict[str, ProcessNode] = field(default_factory=dict, repr=False)
    _activity_map: Dict[str, ProcessNode] = field(default_factory=dict, repr=False)

    def __post_init__(self):
        """初始化后处理：构建快捷映射"""
        self._node_map = {node.id: node for node in self.nodes}
        self._activity_map = {node.activity_key: node for node in self.nodes}

    def get_node(self, node_id: str) -> Optional[ProcessNode]:
        """根据节点 ID 获取节点"""
        return self._node_map.get(node_id)

    def get_node_by_activity(self, activity_key: str) -> Optional[ProcessNode]:
        """根据 activity 字段值获取节点"""
        return self._activity_map.get(activity_key)

    def get_required_nodes(self) -> List[ProcessNode]:
        """获取所有必检项目节点"""
        return [node for node in self.nodes if node.required]

    def get_optional_nodes(self) -> List[ProcessNode]:
        """获取所有可选项目节点"""
        return [node for node in self.nodes if not node.required]

    def get_successors(self, node_id: str) -> List[str]:
        """获取指定节点的直接后继节点 ID 列表"""
        successors = []
        for constraint in self.sequential_constraints:
            if constraint.from_node == node_id:
                successors.append(constraint.to_node)
        return successors

    def get_predecessors(self, node_id: str) -> List[str]:
        """获取指定节点的直接前置节点 ID 列表"""
        predecessors = []
        for constraint in self.sequential_constraints:
            if constraint.to_node == node_id:
                predecessors.append(constraint.from_node)
        return predecessors

    def get_start_nodes(self) -> List[ProcessNode]:
        """获取起始节点（无前置节点的节点）"""
        all_predecessors = {c.to_node for c in self.sequential_constraints}
        return [node for node in self.nodes if node.id not in all_predecessors]

    def get_end_nodes(self) -> List[ProcessNode]:
        """获取结束节点（无后继节点的节点）"""
        all_successors = {c.from_node for c in self.sequential_constraints}
        return [node for node in self.nodes if node.id not in all_successors]

    def validate(self) -> List[str]:
        """
        验证流程定义的有效性

        Returns:
            错误信息列表（空列表表示验证通过）
        """
        errors = []

        # 检查节点 ID 唯一性
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            errors.append("节点 ID 存在重复")

        # 检查 activity_key 唯一性
        activity_keys = [node.activity_key for node in self.nodes]
        if len(activity_keys) != len(set(activity_keys)):
            errors.append("activity_key 存在重复")

        # 检查约束引用的节点是否存在
        for constraint in self.sequential_constraints:
            if constraint.from_node not in node_ids:
                errors.append(f"约束引用了不存在的节点: {constraint.from_node}")
            if constraint.to_node not in node_ids:
                errors.append(f"约束引用了不存在的节点: {constraint.to_node}")

        # 检查并行组引用的节点是否存在
        for group in self.parallel_groups:
            for node_id in group.nodes:
                if node_id not in node_ids:
                    errors.append(f"并行组引用了不存在的节点: {node_id}")

        return errors

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "nodes": [
                {
                    "id": node.id,
                    "name": node.name,
                    "activity_key": node.activity_key,
                    "node_type": node.node_type,
                    "required": node.required,
                    "department": node.department,
                    "duration_hours": node.duration_hours,
                    "description": node.description
                }
                for node in self.nodes
            ],
            "sequential_constraints": [
                {
                    "from_node": c.from_node,
                    "to_node": c.to_node,
                    "constraint_type": c.constraint_type
                }
                for c in self.sequential_constraints
            ],
            "parallel_groups": [
                {
                    "nodes": g.nodes,
                    "group_id": g.group_id
                }
                for g in self.parallel_groups
            ]
        }


class ProcessDefinitionLoader:
    """
    制度流程定义加载器

    支持从 YAML/JSON 文件加载流程定义
    """

    @staticmethod
    def load_from_file(file_path: str) -> ProcessDefinition:
        """
        从文件加载流程定义

        Args:
            file_path: 文件路径（支持 .yaml, .yml, .json）

        Returns:
            ProcessDefinition 对象
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        suffix = path.suffix.lower()

        if suffix in [".yaml", ".yml"]:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        elif suffix == ".json":
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .yaml, .yml, .json")

        return ProcessDefinitionLoader._parse_dict(data)

    @staticmethod
    def load_from_dict(data: Dict[str, Any]) -> ProcessDefinition:
        """
        从字典加载流程定义

        Args:
            data: 流程定义字典

        Returns:
            ProcessDefinition 对象
        """
        return ProcessDefinitionLoader._parse_dict(data)

    @staticmethod
    def _parse_dict(data: Dict[str, Any]) -> ProcessDefinition:
        """解析字典为 ProcessDefinition 对象"""
        name = data.get("name", "未命名流程")
        version = data.get("version", "1.0")
        description = data.get("description")

        # 解析节点
        nodes = []
        for node_data in data.get("nodes", []):
            node = ProcessNode(
                id=node_data["id"],
                name=node_data["name"],
                activity_key=node_data["activity_key"],
                node_type=node_data.get("node_type", "task"),
                required=node_data.get("required", True),
                department=node_data.get("department"),
                duration_hours=node_data.get("duration_hours"),
                description=node_data.get("description")
            )
            nodes.append(node)

        # 解析顺序约束
        constraints = []
        for constraint_data in data.get("sequential_constraints", []):
            constraint = SequentialConstraint(
                from_node=constraint_data["from_node"],
                to_node=constraint_data["to_node"],
                constraint_type=constraint_data.get("constraint_type", "must_follow")
            )
            constraints.append(constraint)

        # 解析并行节点组
        parallel_groups = []
        for group_data in data.get("parallel_groups", []):
            group = ParallelNodes(
                nodes=group_data["nodes"],
                group_id=group_data["group_id"]
            )
            parallel_groups.append(group)

        return ProcessDefinition(
            name=name,
            version=version,
            description=description,
            nodes=nodes,
            sequential_constraints=constraints,
            parallel_groups=parallel_groups
        )

    @staticmethod
    def save_to_file(process_def: ProcessDefinition, file_path: str):
        """
        保存流程定义到文件

        Args:
            process_def: 流程定义对象
            file_path: 输出文件路径
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        data = process_def.to_dict()

        if suffix in [".yaml", ".yml"]:
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
        elif suffix == ".json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        logger.info(f"流程定义已保存: {file_path}")


def get_default_hospitalization_process() -> ProcessDefinition:
    """
    获取默认的住院标准流程定义

    标准住院流程：入院 → 入院评估 → 检查 → 手术 → 用药 → 出院
    """
    data = {
        "name": "住院标准流程",
        "version": "1.0",
        "description": "医院住院患者标准流程定义，包含入院到出院的完整环节",
        "nodes": [
            {
                "id": "start",
                "name": "入院",
                "activity_key": "入院登记",
                "node_type": "start",
                "required": True,
                "department": "入院处",
                "duration_hours": 1,
                "description": "患者入院登记"
            },
            {
                "id": "admission_assessment",
                "name": "入院评估",
                "activity_key": "入院评估",
                "node_type": "task",
                "required": True,
                "department": "内科",
                "duration_hours": 4,
                "description": "入院后首次病情评估"
            },
            {
                "id": "blood_test",
                "name": "血常规检查",
                "activity_key": "血常规检查",
                "node_type": "task",
                "required": True,
                "department": "检验科",
                "duration_hours": 2,
                "description": "血液常规检验"
            },
            {
                "id": "urine_test",
                "name": "尿常规检查",
                "activity_key": "尿常规检查",
                "node_type": "task",
                "required": False,
                "department": "检验科",
                "duration_hours": 2,
                "description": "尿液常规检验"
            },
            {
                "id": "biochemistry",
                "name": "生化检查",
                "activity_key": "生化检查",
                "node_type": "task",
                "required": True,
                "department": "检验科",
                "duration_hours": 3,
                "description": "血液生化检验"
            },
            {
                "id": "imaging",
                "name": "影像检查",
                "activity_key": "影像检查",
                "node_type": "task",
                "required": False,
                "department": "放射科",
                "duration_hours": 4,
                "description": "X光/CT/核磁等影像检查"
            },
            {
                "id": "pre_surgery_assessment",
                "name": "术前评估",
                "activity_key": "术前评估",
                "node_type": "task",
                "required": True,
                "department": "麻醉科",
                "duration_hours": 3,
                "description": "手术前麻醉评估"
            },
            {
                "id": "surgery",
                "name": "手术",
                "activity_key": "手术",
                "node_type": "task",
                "required": True,
                "department": "手术室",
                "duration_hours": 6,
                "description": "外科手术操作"
            },
            {
                "id": "post_op_medication",
                "name": "术后用药",
                "activity_key": "术后用药",
                "node_type": "task",
                "required": True,
                "department": "内科",
                "duration_hours": 24,
                "description": "手术后药物治疗"
            },
            {
                "id": "discharge_assessment",
                "name": "出院评估",
                "activity_key": "出院评估",
                "node_type": "task",
                "required": True,
                "department": "内科",
                "duration_hours": 4,
                "description": "出院前病情评估"
            },
            {
                "id": "discharge",
                "name": "出院办理",
                "activity_key": "出院办理",
                "node_type": "end",
                "required": True,
                "department": "出院处",
                "duration_hours": 1,
                "description": "患者出院手续办理"
            }
        ],
        "sequential_constraints": [
            # 入院后首先进行入院评估
            {"from_node": "start", "to_node": "admission_assessment"},

            # 入院评估后进行各项检查
            {"from_node": "admission_assessment", "to_node": "blood_test"},
            {"from_node": "admission_assessment", "to_node": "urine_test"},
            {"from_node": "admission_assessment", "to_node": "biochemistry"},
            {"from_node": "admission_assessment", "to_node": "imaging"},

            # 检查完成后进行术前评估
            {"from_node": "blood_test", "to_node": "pre_surgery_assessment"},
            {"from_node": "biochemistry", "to_node": "pre_surgery_assessment"},
            {"from_node": "urine_test", "to_node": "pre_surgery_assessment"},
            {"from_node": "imaging", "to_node": "pre_surgery_assessment"},

            # 术前评估后进行手术
            {"from_node": "pre_surgery_assessment", "to_node": "surgery"},

            # 手术后进行术后用药
            {"from_node": "surgery", "to_node": "post_op_medication"},

            # 术后用药后进行出院评估
            {"from_node": "post_op_medication", "to_node": "discharge_assessment"},

            # 出院评估后办理出院
            {"from_node": "discharge_assessment", "to_node": "discharge"}
        ],
        "parallel_groups": [
            # 入院后的检查可以并行
            {
                "group_id": "admission_checks",
                "nodes": ["blood_test", "urine_test", "biochemistry", "imaging"]
            }
        ]
    }

    return ProcessDefinitionLoader.load_from_dict(data)


def save_default_process_definition(output_path: str):
    """
    保存默认流程定义到文件

    Args:
        output_path: 输出文件路径
    """
    process_def = get_default_hospitalization_process()
    ProcessDefinitionLoader.save_to_file(process_def, output_path)
    logger.info(f"默认住院流程定义已保存到: {output_path}")


if __name__ == "__main__":
    # 测试流程定义加载器
    logging.basicConfig(level=logging.INFO)

    # 获取默认流程定义
    process_def = get_default_hospitalization_process()

    print(f"\n流程名称: {process_def.name}")
    print(f"流程版本: {process_def.version}")
    print(f"流程描述: {process_def.description}")
    print(f"\n节点数量: {len(process_def.nodes)}")

    print(f"\n节点列表:")
    for node in process_def.nodes:
        req = "[必检]" if node.required else "[可选]"
        print(f"  {node.id}: {node.name} ({node.activity_key}) {req}")

    print(f"\n顺序约束数量: {len(process_def.sequential_constraints)}")

    print(f"\n起始节点: {[n.id for n in process_def.get_start_nodes()]}")
    print(f"结束节点: {[n.id for n in process_def.get_end_nodes()]}")
    print(f"必检项目: {[n.id for n in process_def.get_required_nodes()]}")
    print(f"可选项目: {[n.id for n in process_def.get_optional_nodes()]}")

    # 验证流程定义
    errors = process_def.validate()
    if errors:
        print(f"\n验证错误: {errors}")
    else:
        print(f"\n流程定义验证通过!")

    # 保存为 YAML 文件
    yaml_path = "data/default_process.yaml"
    save_default_process_definition(yaml_path)
    print(f"\n默认流程定义已保存到: {yaml_path}")