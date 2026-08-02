# -*- coding: utf-8 -*-
"""
RulePack ORM类
用于在数据库中存储和管理规则包，以JSON格式存储完整信息
"""
import json
from typing import Dict, List, Optional


class RulePack:
    """
    规则包类，对应数据库中的rulepack表
    以JSON格式存储完整的规则包信息
    """

    def __init__(
        self,
        rulepack_id: str,
        spec_code: str,
        spec_clause: str,
        spec_name: str,
        clause_text: str,
        judge_dimension: str,
        judge_boundary: Dict[str, str],
        keywords: List[str],
        similar_words: List[str],
        triggers: List[Dict],
        disposal_suggestion: str,
    ):
        """
        初始化规则包

        Args:
            rulepack_id: 规则包ID，如 "GB50194-2-11.2.1"
            spec_code: 规范代码，如 "GB50194-2"
            spec_clause: 规范条款号，如 "11.2.1"
            spec_name: 规范名称，如 "建设工程施工现场供用电安全规范"
            clause_text: 条款文本
            judge_dimension: 判断维度
            judge_boundary: 判断边界，包含compliant、non_compliant、doubtful三个键
            keywords: 关键词列表
            similar_words: 相似词列表
            triggers: 触发器列表
            disposal_suggestion: 处置建议

        """
        self.rulepack_id = rulepack_id
        self.spec_code = spec_code
        self.spec_clause = spec_clause
        self.spec_name = spec_name
        self.clause_text = clause_text
        self.judge_dimension = judge_dimension
        self.judge_boundary = judge_boundary
        self.keywords = keywords
        self.similar_words = similar_words
        self.triggers = triggers
        self.disposal_suggestion = disposal_suggestion

    def to_json(self) -> str:
        """
        将RulePack对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        return json.dumps(
            {
                "rulepack_id": self.rulepack_id,
                "spec_code": self.spec_code,
                "spec_clause": self.spec_clause,
                "spec_name": self.spec_name,
                "clause_text": self.clause_text,
                "judge_dimension": self.judge_dimension,
                "judge_boundary": self.judge_boundary,
                "keywords": self.keywords,
                "similar_words": self.similar_words,
                "triggers": self.triggers,
                "disposal_suggestion": self.disposal_suggestion,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "RulePack":
        """
        从JSON字符串创建RulePack对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            RulePack: RulePack对象
        """
        data = json.loads(json_str)
        return cls(
            rulepack_id=data.get("rulepack_id"),
            spec_code=data.get("spec_code"),
            spec_clause=data.get("spec_clause"),
            spec_name=data.get("spec_name"),
            clause_text=data.get("clause_text"),
            judge_dimension=data.get("judge_dimension"),
            judge_boundary=data.get("judge_boundary"),
            keywords=data.get("keywords", []),
            similar_words=data.get("similar_words", []),
            triggers=data.get("triggers", []),
            disposal_suggestion=data.get("disposal_suggestion"),
        )

    def to_dict(self) -> Dict:
        """
        将RulePack对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        return {
            "rulepack_id": self.rulepack_id,
            "spec_code": self.spec_code,
            "spec_clause": self.spec_clause,
            "spec_name": self.spec_name,
            "clause_text": self.clause_text,
            "judge_dimension": self.judge_dimension,
            "judge_boundary": self.judge_boundary,
            "keywords": self.keywords,
            "similar_words": self.similar_words,
            "triggers": self.triggers,
            "disposal_suggestion": self.disposal_suggestion,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "RulePack":
        """
        从字典创建RulePack对象

        Args:
            data: 包含所有字段的字典

        Returns:
            RulePack: RulePack对象
        """
        return cls(
            rulepack_id=data.get("rulepack_id"),
            spec_code=data.get("spec_code"),
            spec_clause=data.get("spec_clause"),
            spec_name=data.get("spec_name"),
            clause_text=data.get("clause_text"),
            judge_dimension=data.get("judge_dimension"),
            judge_boundary=data.get("judge_boundary"),
            keywords=data.get("keywords", []),
            similar_words=data.get("similar_words", []),
            triggers=data.get("triggers", []),
            disposal_suggestion=data.get("disposal_suggestion"),
        )

    def validate(self) -> bool:
        """
        验证RulePack对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        required_fields = [
            "rulepack_id",
            "spec_code",
            "spec_clause",
            "spec_name",
            "clause_text",
            "judge_dimension",
            "judge_boundary",
            "disposal_suggestion",
        ]

        for field in required_fields:
            if not getattr(self, field):
                return False

        # 检查judge_boundary的结构
        if not isinstance(self.judge_boundary, dict):
            return False

        required_boundary_keys = ["compliant", "non_compliant", "doubtful"]
        for key in required_boundary_keys:
            if key not in self.judge_boundary:
                return False

        # 检查列表字段
        if not isinstance(self.keywords, list):
            return False

        if not isinstance(self.similar_words, list):
            return False

        return True

    def get_compliant_description(self) -> str:
        """
        获取合规描述

        Returns:
            str: 合规描述
        """
        return self.judge_boundary.get("compliant", "")

    def get_non_compliant_description(self) -> str:
        """
        获取不合规描述

        Returns:
            str: 不合规描述
        """
        return self.judge_boundary.get("non_compliant", "")

    def get_doubtful_description(self) -> str:
        """
        获取存疑描述

        Returns:
            str: 存疑描述
        """
        return self.judge_boundary.get("doubtful", "")

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 规则包的字符串表示
        """
        return f"RulePack(ID: {self.rulepack_id}, Spec: {self.spec_code}-{self.spec_clause})"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 规则包的官方字符串表示
        """
        return f"RulePack(rulepack_id='{self.rulepack_id}', spec_code='{self.spec_code}', spec_clause='{self.spec_clause}')"
