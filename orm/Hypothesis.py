# -*- coding: utf-8 -*-
"""
Hypothesis ORM类
用于在数据库中存储和管理风险命题，关联配套的规则包
"""
import json
from typing import Dict, List, Optional


class Hypothesis:
    """
    风险命题类，对应数据库中的hypothesis表
    用于存储风险命题及其关联的规则包信息
    """

    def __init__(
        self,
        hypothesis_id: str,
        risk_proposition: str,
        rulepack_ids: List[str],
        rulepacks: Optional[List[Dict]] = None,
        risk_level: str = "MEDIUM",
        description: str = "",
        create_time: str = "",
        related_triggers: Optional[List[str]] = None,
    ):
        """
        初始化风险命题

        Args:
            hypothesis_id: 风险命题ID，如 "HYPOTHESIS-001"
            risk_proposition: 风险命题，字符串格式
            rulepack_ids: 关联的规则包ID列表，如 ["RP-001", "RP-002"]
            rulepacks: 规则包详细信息列表，可选，字典格式列表
            risk_level: 风险等级，如 "LOW", "MEDIUM", "HIGH"
            description: 风险描述
            create_time: 创建时间，如 "2025-10-20 14:32:10"
            related_triggers: 关联的触发器ID列表，如 ["触发器 1", "触发器 7"]
        """
        self.hypothesis_id = hypothesis_id
        self.risk_proposition = risk_proposition
        self.rulepack_ids = rulepack_ids
        self.rulepacks = rulepacks or []
        self.risk_level = risk_level
        self.description = description
        self.create_time = create_time
        self.related_triggers = related_triggers or []

    def to_json(self) -> str:
        """
        将Hypothesis对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        return json.dumps(
            {
                "hypothesis_id": self.hypothesis_id,
                "risk_proposition": self.risk_proposition,
                "rulepack_ids": self.rulepack_ids,
                "rulepacks": self.rulepacks,
                "risk_level": self.risk_level,
                "description": self.description,
                "create_time": self.create_time,
                "related_triggers": self.related_triggers,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "Hypothesis":
        """
        从JSON字符串创建Hypothesis对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            Hypothesis: Hypothesis对象
        """
        data = json.loads(json_str)
        return cls(
            hypothesis_id=data.get("hypothesis_id"),
            risk_proposition=data.get("risk_proposition"),
            rulepack_ids=data.get("rulepack_ids", []),
            rulepacks=data.get("rulepacks", []),
            risk_level=data.get("risk_level", "MEDIUM"),
            description=data.get("description", ""),
            create_time=data.get("create_time", ""),
            related_triggers=data.get("related_triggers", []),
        )

    def to_dict(self) -> Dict:
        """
        将Hypothesis对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        return {
            "hypothesis_id": self.hypothesis_id,
            "risk_proposition": self.risk_proposition,
            "rulepack_ids": self.rulepack_ids,
            "rulepacks": self.rulepacks,
            "risk_level": self.risk_level,
            "description": self.description,
            "create_time": self.create_time,
            "related_triggers": self.related_triggers,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "Hypothesis":
        """
        从字典创建Hypothesis对象

        Args:
            data: 包含所有字段的字典

        Returns:
            Hypothesis: Hypothesis对象
        """
        return cls(
            hypothesis_id=data.get("hypothesis_id"),
            risk_proposition=data.get("risk_proposition"),
            rulepack_ids=data.get("rulepack_ids", []),
            rulepacks=data.get("rulepacks", []),
            risk_level=data.get("risk_level", "MEDIUM"),
            description=data.get("description", ""),
            create_time=data.get("create_time", ""),
            related_triggers=data.get("related_triggers", []),
        )

    def validate(self) -> bool:
        """
        验证Hypothesis对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        required_fields = ["hypothesis_id", "risk_proposition"]

        for field in required_fields:
            if not getattr(self, field):
                return False

        # 检查rulepack_ids是否为列表（允许为空列表）
        if not isinstance(self.rulepack_ids, list):
            return False

        # 检查rulepacks是否为列表
        if not isinstance(self.rulepacks, list):
            return False

        # 检查related_triggers是否为列表
        if not isinstance(self.related_triggers, list):
            return False

        # 检查risk_level的有效值
        valid_risk_levels = ["LOW", "MEDIUM", "HIGH"]
        if self.risk_level.upper() not in valid_risk_levels:
            return False

        return True

    def get_rulepacks_info(self) -> List[Dict]:
        """
        获取规则包信息列表

        Returns:
            List[Dict]: 规则包信息字典列表
        """
        return self.rulepacks

    def is_high_risk(self) -> bool:
        """
        判断是否为高风险

        Returns:
            bool: 是否为高风险
        """
        return self.risk_level.upper() == "HIGH"

    def is_medium_risk(self) -> bool:
        """
        判断是否为中风险

        Returns:
            bool: 是否为中风险
        """
        return self.risk_level.upper() == "MEDIUM"

    def is_low_risk(self) -> bool:
        """
        判断是否为低风险

        Returns:
            bool: 是否为低风险
        """
        return self.risk_level.upper() == "LOW"

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 风险命题的字符串表示
        """
        return f"Hypothesis(ID: {self.hypothesis_id}, Risk: {self.risk_level}, Proposition: {self.risk_proposition[:50]}...)"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 风险命题的官方字符串表示
        """
        return f"Hypothesis(hypothesis_id='{self.hypothesis_id}', risk_level='{self.risk_level}', rulepack_ids={self.rulepack_ids})"


# 示例用法
if __name__ == "__main__":
    # 示例数据
    sample_data = {
        "hypothesis_id": "HYPOTHESIS-001",
        "risk_proposition": "配电箱无防雨罩，可能导致雨水进入引发短路",
        "rulepack_ids": ["RP-001", "RP-002"],
        "rulepacks": [
            {
                "rulepack_id": "RP-001",
                "spec_code": "GB50194-2",
                "spec_clause": "11.2.1",
                "spec_name": "建设工程施工现场供用电安全规范",
                "clause_text": "配电箱应装设防雨罩",
                "judge_dimension": "防护措施",
                "judge_boundary": {
                    "compliant": "配电箱装有符合规范的防雨罩",
                    "non_compliant": "配电箱无防雨罩",
                    "doubtful": "防雨罩损坏或不符合规范",
                },
                "keywords": ["配电箱", "防雨罩"],
                "similar_words": ["配电柜", "防水罩"],
                "triggers": [],
                "disposal_suggestion": "为配电箱加装符合规范的防雨罩",
            },
            {
                "rulepack_id": "RP-002",
                "spec_code": "GB50194-2",
                "spec_clause": "11.2.2",
                "spec_name": "建设工程施工现场供用电安全规范",
                "clause_text": "配电箱应安装在干燥、通风、不易受机械损伤的场所",
                "judge_dimension": "安装位置",
                "judge_boundary": {
                    "compliant": "配电箱安装在干燥、通风、不易受机械损伤的场所",
                    "non_compliant": "配电箱安装在潮湿、通风不良或易受机械损伤的场所",
                    "doubtful": "配电箱安装位置存在潜在风险",
                },
                "keywords": ["配电箱", "安装位置"],
                "similar_words": ["配电柜", "放置位置"],
                "triggers": [],
                "disposal_suggestion": "将配电箱移至干燥、通风、不易受机械损伤的场所",
            },
        ],
        "risk_level": "HIGH",
        "description": "在施工现场露天区域，配电箱无防雨罩，遇到雨天可能导致雨水进入，引发短路甚至触电事故",
        "create_time": "2025-10-20 14:32:10",
        "related_triggers": ["触发器 7", "触发器 9"],
    }

    # 创建Hypothesis对象
    hypothesis = Hypothesis.from_dict(sample_data)
    print("Hypothesis对象创建成功:")
    print(hypothesis)

    # 验证对象
    print(f"\n对象验证结果: {hypothesis.validate()}")

    # 转换为JSON
    json_str = hypothesis.to_json()
    print("\n转换为JSON:")
    print(json_str)

    # 从JSON创建对象
    new_hypothesis = Hypothesis.from_json(json_str)
    print("\n从JSON创建的对象:")
    print(new_hypothesis)

    # 测试获取规则包信息
    print("\n规则包信息列表:")
    for i, rulepack in enumerate(new_hypothesis.get_rulepacks_info()):
        print(f"\n规则包 {i+1}:")
        print(f"  ID: {rulepack.get('rulepack_id')}")
        print(f"  规范: {rulepack.get('spec_name')}")
        print(f"  条款: {rulepack.get('spec_clause')}")
        print(f"  处置建议: {rulepack.get('disposal_suggestion')}")

    # 测试风险等级判断
    print("\n是否为高风险:", new_hypothesis.is_high_risk())
    print("是否为中风险:", new_hypothesis.is_medium_risk())
    print("是否为低风险:", new_hypothesis.is_low_risk())

    # 测试关联触发器字段
    print("\n关联的触发器:", new_hypothesis.related_triggers)
