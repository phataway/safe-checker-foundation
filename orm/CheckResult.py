# -*- coding: utf-8 -*-
"""
CheckResult ORM类
用于在数据库中存储和管理检查结果，以JSON格式存储完整信息
"""
import json
from typing import Dict, Optional


class CheckResult:
    """
    检查结果类，对应数据库中的check_result表
    以JSON格式存储完整的检查结果信息
    """

    def __init__(
        self,
        result_id: str,
        rulepack_id: str,
        frame_id: str,
        spec_code: str,
        spec_clause: str,
        judge_result: str,
        judge_basis: str,
        evidence_info: Dict,
        disposal_suggestion: str,
        judge_time: str,
        vlm_model_version: str,
    ):
        """
        初始化检查结果

        Args:
            result_id: 结果ID，如 "RP-001_FRAME-001"
            rulepack_id: 规则包ID，如 "RP-001"
            frame_id: 帧ID，如 "FRAME-001"
            spec_code: 规范代码，如 "GB50194-2014"
            spec_clause: 规范条款号，如 "6.2.3"
            judge_result: 判断结果，如 "NON_COMPLIANT"
            judge_basis: 判断依据
            evidence_info: 证据信息，包含type、storage_path、target_area、description等字段
            disposal_suggestion: 处置建议
            judge_time: 判断时间，如 "2025-10-20 14:30:25"
            vlm_model_version: VLM模型版本，如 "GPT-4V-2025"
        """
        self.result_id = result_id
        self.rulepack_id = rulepack_id
        self.frame_id = frame_id
        self.spec_code = spec_code
        self.spec_clause = spec_clause
        self.judge_result = judge_result
        self.judge_basis = judge_basis
        self.evidence_info = evidence_info
        self.disposal_suggestion = disposal_suggestion
        self.judge_time = judge_time
        self.vlm_model_version = vlm_model_version

    def to_json(self) -> str:
        """
        将CheckResult对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        return json.dumps(
            {
                "result_id": self.result_id,
                "rulepack_id": self.rulepack_id,
                "frame_id": self.frame_id,
                "spec_code": self.spec_code,
                "spec_clause": self.spec_clause,
                "judge_result": self.judge_result,
                "judge_basis": self.judge_basis,
                "evidence_info": self.evidence_info,
                "disposal_suggestion": self.disposal_suggestion,
                "judge_time": self.judge_time,
                "vlm_model_version": self.vlm_model_version,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "CheckResult":
        """
        从JSON字符串创建CheckResult对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            CheckResult: CheckResult对象
        """
        data = json.loads(json_str)
        return cls(
            result_id=data.get("result_id"),
            rulepack_id=data.get("rulepack_id"),
            frame_id=data.get("frame_id"),
            spec_code=data.get("spec_code"),
            spec_clause=data.get("spec_clause"),
            judge_result=data.get("judge_result"),
            judge_basis=data.get("judge_basis"),
            evidence_info=data.get("evidence_info", {}),
            disposal_suggestion=data.get("disposal_suggestion"),
            judge_time=data.get("judge_time"),
            vlm_model_version=data.get("vlm_model_version"),
        )

    def to_dict(self) -> Dict:
        """
        将CheckResult对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        return {
            "result_id": self.result_id,
            "rulepack_id": self.rulepack_id,
            "frame_id": self.frame_id,
            "spec_code": self.spec_code,
            "spec_clause": self.spec_clause,
            "judge_result": self.judge_result,
            "judge_basis": self.judge_basis,
            "evidence_info": self.evidence_info,
            "disposal_suggestion": self.disposal_suggestion,
            "judge_time": self.judge_time,
            "vlm_model_version": self.vlm_model_version,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "CheckResult":
        """
        从字典创建CheckResult对象

        Args:
            data: 包含所有字段的字典

        Returns:
            CheckResult: CheckResult对象
        """
        return cls(
            result_id=data.get("result_id"),
            rulepack_id=data.get("rulepack_id"),
            frame_id=data.get("frame_id"),
            spec_code=data.get("spec_code"),
            spec_clause=data.get("spec_clause"),
            judge_result=data.get("judge_result"),
            judge_basis=data.get("judge_basis"),
            evidence_info=data.get("evidence_info", {}),
            disposal_suggestion=data.get("disposal_suggestion"),
            judge_time=data.get("judge_time"),
            vlm_model_version=data.get("vlm_model_version"),
        )

    def validate(self) -> bool:
        """
        验证CheckResult对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        required_fields = [
            "result_id",
            "rulepack_id",
            "frame_id",
            "spec_code",
            "spec_clause",
            "judge_result",
            "judge_basis",
            "evidence_info",
            "disposal_suggestion",
            "judge_time",
            "vlm_model_version",
        ]

        for field in required_fields:
            if not getattr(self, field):
                return False

        # 检查evidence_info的结构
        if not isinstance(self.evidence_info, dict):
            return False

        required_evidence_fields = [
            "type",
            "storage_path",
            "target_area",
            "description",
        ]
        for key in required_evidence_fields:
            if key not in self.evidence_info:
                return False

        # 检查judge_result的有效值
        valid_judge_results = ["COMPLIANT", "NON_COMPLIANT", "DOUBTFUL"]
        if self.judge_result.upper() not in valid_judge_results:
            return False

        return True

    def get_evidence_type(self) -> str:
        """
        获取证据类型

        Returns:
            str: 证据类型
        """
        return self.evidence_info.get("type", "")

    def get_evidence_path(self) -> str:
        """
        获取证据存储路径

        Returns:
            str: 证据存储路径
        """
        return self.evidence_info.get("storage_path", "")

    def get_evidence_target_area(self) -> str:
        """
        获取证据目标区域

        Returns:
            str: 证据目标区域
        """
        return self.evidence_info.get("target_area", "")

    def get_evidence_description(self) -> str:
        """
        获取证据描述

        Returns:
            str: 证据描述
        """
        return self.evidence_info.get("description", "")

    def is_compliant(self) -> bool:
        """
        判断是否合规

        Returns:
            bool: 是否合规
        """
        return self.judge_result.upper() == "COMPLIANT"

    def is_non_compliant(self) -> bool:
        """
        判断是否不合规

        Returns:
            bool: 是否不合规
        """
        return self.judge_result.upper() == "NON_COMPLIANT"

    def is_doubtful(self) -> bool:
        """
        判断是否存疑

        Returns:
            bool: 是否存疑
        """
        return self.judge_result.upper() == "DOUBTFUL"

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 检查结果的字符串表示
        """
        return f"CheckResult(ID: {self.result_id}, RulePack: {self.rulepack_id}, Result: {self.judge_result})"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 检查结果的官方字符串表示
        """
        return f"CheckResult(result_id='{self.result_id}', rulepack_id='{self.rulepack_id}', judge_result='{self.judge_result}')"


# 示例用法
if __name__ == "__main__":
    # 示例数据
    sample_data = {
        "result_id": "RP-001_FRAME-001",
        "rulepack_id": "RP-001",
        "frame_id": "FRAME-001",
        "spec_code": "GB50194-2014",
        "spec_clause": "6.2.3",
        "judge_result": "NON_COMPLIANT",
        "judge_basis": "配电箱顶部无防雨罩，直接暴露在露天环境，无任何遮雨措施",
        "evidence_info": {
            "type": "screenshot",
            "storage_path": "/data/frame_screenshots/FRAME-001_RP-001.jpg",
            "target_area": "top:120, left:180, width:280, height:190",
            "description": "截图显示配电箱顶部为金属平面，无防雨罩结构",
        },
        "disposal_suggestion": "立即为该配电箱加装符合 GB50194-2014 要求的防雨罩，确保完全覆盖顶部，防止雨水侵入",
        "judge_time": "2025-10-20 14:30:25",
        "vlm_model_version": "GPT-4V-2025",
    }

    # 创建CheckResult对象
    check_result = CheckResult.from_dict(sample_data)
    print("CheckResult对象创建成功:")
    print(check_result)

    # 验证对象
    print(f"\n对象验证结果: {check_result.validate()}")

    # 转换为JSON
    json_str = check_result.to_json()
    print("\n转换为JSON:")
    print(json_str)

    # 从JSON创建对象
    new_check_result = CheckResult.from_json(json_str)
    print("\n从JSON创建的对象:")
    print(new_check_result)

    # 测试获取证据信息
    print("\n证据类型:", new_check_result.get_evidence_type())
    print("证据路径:", new_check_result.get_evidence_path())
    print("证据目标区域:", new_check_result.get_evidence_target_area())
    print("证据描述:", new_check_result.get_evidence_description())

    # 测试结果判断方法
    print("\n是否合规:", new_check_result.is_compliant())
    print("是否不合规:", new_check_result.is_non_compliant())
    print("是否存疑:", new_check_result.is_doubtful())
