# -*- coding: utf-8 -*-
"""
CheckReport ORM类
用于在数据库中存储和管理检查报告，以JSON格式存储完整信息
"""
import json
from typing import Dict, List, Optional


class CheckReport:
    """
    检查报告类，对应数据库中的check_report表
    以JSON格式存储完整的检查报告信息
    """

    def __init__(
        self,
        final_report_id: str,
        frame_id: str,
        frame_desc: str,
        final_result: str,
        result_statistics: Dict,
        non_compliant_list: List[str],
        doubtful_list: List[str],
        priority_level: str,
        priority_basis: str,
        comprehensive_suggestion: str,
        report_generate_time: str,
    ):
        """
        初始化检查报告

        Args:
            final_report_id: 最终报告ID，如 "REPORT_FRAME-001"
            frame_id: 帧ID，如 "FRAME-001"
            frame_desc: 帧描述
            final_result: 最终结果，如 "NON_COMPLIANT"
            result_statistics: 结果统计，包含compliant、non_compliant、doubtful、total等字段
            non_compliant_list: 不合规列表，包含规则包ID
            doubtful_list: 存疑列表，包含规则包ID
            priority_level: 优先级，如 "HIGH"
            priority_basis: 优先级依据
            comprehensive_suggestion: 综合建议
            report_generate_time: 报告生成时间，如 "2025-10-20 14:32:10"
        """
        self.final_report_id = final_report_id
        self.frame_id = frame_id
        self.frame_desc = frame_desc
        self.final_result = final_result
        self.result_statistics = result_statistics
        self.non_compliant_list = non_compliant_list
        self.doubtful_list = doubtful_list
        self.priority_level = priority_level
        self.priority_basis = priority_basis
        self.comprehensive_suggestion = comprehensive_suggestion
        self.report_generate_time = report_generate_time

    def to_json(self) -> str:
        """
        将CheckReport对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        return json.dumps(
            {
                "final_report_id": self.final_report_id,
                "frame_id": self.frame_id,
                "frame_desc": self.frame_desc,
                "final_result": self.final_result,
                "result_statistics": self.result_statistics,
                "non_compliant_list": self.non_compliant_list,
                "doubtful_list": self.doubtful_list,
                "priority_level": self.priority_level,
                "priority_basis": self.priority_basis,
                "comprehensive_suggestion": self.comprehensive_suggestion,
                "report_generate_time": self.report_generate_time,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "CheckReport":
        """
        从JSON字符串创建CheckReport对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            CheckReport: CheckReport对象
        """
        data = json.loads(json_str)
        return cls(
            final_report_id=data.get("final_report_id"),
            frame_id=data.get("frame_id"),
            frame_desc=data.get("frame_desc"),
            final_result=data.get("final_result"),
            result_statistics=data.get("result_statistics", {}),
            non_compliant_list=data.get("non_compliant_list", []),
            doubtful_list=data.get("doubtful_list", []),
            priority_level=data.get("priority_level"),
            priority_basis=data.get("priority_basis"),
            comprehensive_suggestion=data.get("comprehensive_suggestion"),
            report_generate_time=data.get("report_generate_time"),
        )

    def to_dict(self) -> Dict:
        """
        将CheckReport对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        return {
            "final_report_id": self.final_report_id,
            "frame_id": self.frame_id,
            "frame_desc": self.frame_desc,
            "final_result": self.final_result,
            "result_statistics": self.result_statistics,
            "non_compliant_list": self.non_compliant_list,
            "doubtful_list": self.doubtful_list,
            "priority_level": self.priority_level,
            "priority_basis": self.priority_basis,
            "comprehensive_suggestion": self.comprehensive_suggestion,
            "report_generate_time": self.report_generate_time,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "CheckReport":
        """
        从字典创建CheckReport对象

        Args:
            data: 包含所有字段的字典

        Returns:
            CheckReport: CheckReport对象
        """
        return cls(
            final_report_id=data.get("final_report_id"),
            frame_id=data.get("frame_id"),
            frame_desc=data.get("frame_desc"),
            final_result=data.get("final_result"),
            result_statistics=data.get("result_statistics", {}),
            non_compliant_list=data.get("non_compliant_list", []),
            doubtful_list=data.get("doubtful_list", []),
            priority_level=data.get("priority_level"),
            priority_basis=data.get("priority_basis"),
            comprehensive_suggestion=data.get("comprehensive_suggestion"),
            report_generate_time=data.get("report_generate_time"),
        )

    def validate(self) -> bool:
        """
        验证CheckReport对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        required_fields = [
            "final_report_id",
            "frame_id",
            "frame_desc",
            "final_result",
            "result_statistics",
            "non_compliant_list",
            "doubtful_list",
            "priority_level",
            "priority_basis",
            "comprehensive_suggestion",
            "report_generate_time",
        ]

        for field in required_fields:
            if not getattr(self, field):
                return False

        # 检查result_statistics的结构
        if not isinstance(self.result_statistics, dict):
            return False

        required_statistics_fields = ["compliant", "non_compliant", "doubtful", "total"]
        for key in required_statistics_fields:
            if key not in self.result_statistics:
                return False

        # 检查列表字段
        if not isinstance(self.non_compliant_list, list):
            return False

        if not isinstance(self.doubtful_list, list):
            return False

        # 检查final_result的有效值
        valid_final_results = ["COMPLIANT", "NON_COMPLIANT", "DOUBTFUL"]
        if self.final_result.upper() not in valid_final_results:
            return False

        # 检查priority_level的有效值
        valid_priority_levels = ["HIGH", "MEDIUM", "LOW"]
        if self.priority_level.upper() not in valid_priority_levels:
            return False

        return True

    def get_compliant_count(self) -> int:
        """
        获取合规数量

        Returns:
            int: 合规数量
        """
        return self.result_statistics.get("compliant", 0)

    def get_non_compliant_count(self) -> int:
        """
        获取不合规数量

        Returns:
            int: 不合规数量
        """
        return self.result_statistics.get("non_compliant", 0)

    def get_doubtful_count(self) -> int:
        """
        获取存疑数量

        Returns:
            int: 存疑数量
        """
        return self.result_statistics.get("doubtful", 0)

    def get_total_count(self) -> int:
        """
        获取总数量

        Returns:
            int: 总数量
        """
        return self.result_statistics.get("total", 0)

    def has_non_compliant(self) -> bool:
        """
        判断是否有不合规项

        Returns:
            bool: 是否有不合规项
        """
        return len(self.non_compliant_list) > 0

    def has_doubtful(self) -> bool:
        """
        判断是否有存疑项

        Returns:
            bool: 是否有存疑项
        """
        return len(self.doubtful_list) > 0

    def is_high_priority(self) -> bool:
        """
        判断是否为高优先级

        Returns:
            bool: 是否为高优先级
        """
        return self.priority_level.upper() == "HIGH"

    def is_medium_priority(self) -> bool:
        """
        判断是否为中优先级

        Returns:
            bool: 是否为中优先级
        """
        return self.priority_level.upper() == "MEDIUM"

    def is_low_priority(self) -> bool:
        """
        判断是否为低优先级

        Returns:
            bool: 是否为低优先级
        """
        return self.priority_level.upper() == "LOW"

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 检查报告的字符串表示
        """
        return f"CheckReport(ID: {self.final_report_id}, Frame: {self.frame_id}, Result: {self.final_result}, Priority: {self.priority_level})"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 检查报告的官方字符串表示
        """
        return f"CheckReport(final_report_id='{self.final_report_id}', frame_id='{self.frame_id}', final_result='{self.final_result}', priority_level='{self.priority_level}')"


# 示例用法
if __name__ == "__main__":
    # 示例数据
    sample_data = {
        "final_report_id": "REPORT_FRAME-001",
        "frame_id": "FRAME-001",
        "frame_desc": "施工现场露天区域，放置一台临时配电箱，箱门敞开，顶部无遮挡，周边地面有纸箱堆积，配电箱底部与地面间距目测约10cm",
        "final_result": "NON_COMPLIANT",
        "result_statistics": {
            "compliant": 2,
            "non_compliant": 2,
            "doubtful": 1,
            "total": 5,
        },
        "non_compliant_list": ["RP-001", "RP-004"],
        "doubtful_list": ["RP-003"],
        "priority_level": "HIGH",
        "priority_basis": "不合规项包含配电箱无防雨罩（易进水短路）、箱门未上锁（易误触触电），均为高风险安全隐患",
        "comprehensive_suggestion": "1. 为配电箱加装符合规范的防雨罩；2. 立即关闭配电箱门并上锁，张贴警示标识；3. 现场测量配电箱底部距地面高度，若小于15cm则调整垫脚高度；4. 清理配电箱周边纸箱等易燃物；5. 对存疑的高度问题做人工复核",
        "report_generate_time": "2025-10-20 14:32:10",
    }

    # 创建CheckReport对象
    check_report = CheckReport.from_dict(sample_data)
    print("CheckReport对象创建成功:")
    print(check_report)

    # 验证对象
    print(f"\n对象验证结果: {check_report.validate()}")

    # 转换为JSON
    json_str = check_report.to_json()
    print("\n转换为JSON:")
    print(json_str)

    # 从JSON创建对象
    new_check_report = CheckReport.from_json(json_str)
    print("\n从JSON创建的对象:")
    print(new_check_report)

    # 测试获取统计信息
    print("\n合规数量:", new_check_report.get_compliant_count())
    print("不合规数量:", new_check_report.get_non_compliant_count())
    print("存疑数量:", new_check_report.get_doubtful_count())
    print("总数量:", new_check_report.get_total_count())

    # 测试判断方法
    print("\n是否有不合规项:", new_check_report.has_non_compliant())
    print("是否有存疑项:", new_check_report.has_doubtful())
    print("是否为高优先级:", new_check_report.is_high_priority())
    print("是否为中优先级:", new_check_report.is_medium_priority())
    print("是否为低优先级:", new_check_report.is_low_priority())
