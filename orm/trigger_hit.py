# -*- coding: utf-8 -*-
"""
TriggerHit ORM类
用于在数据库中存储和管理触发器命中记录，包含触发器ID、命中证据锚点、可见性标签、置信度、命中理由摘要等
"""
import json
from typing import Dict, List, Optional, Union
from datetime import datetime


class EvidenceAnchor:
    """
    证据锚点类，用于标识命中的具体位置
    """

    def __init__(
        self,
        frame_id: str,  # 帧ID
        region: Optional[Dict] = None,  # 区域信息，如坐标、边界框等
        timestamp: Optional[Union[str, datetime]] = None,
    ):  # 时间戳
        """
        初始化证据锚点

        Args:
            frame_id: 帧ID
            region: 区域信息，包含坐标、边界框等
            timestamp: 时间戳
        """
        self.frame_id = frame_id
        self.region = region or {}
        self.timestamp = timestamp if timestamp else datetime.now()

    def to_dict(self) -> Dict:
        """
        转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        timestamp_str = self.timestamp
        if isinstance(self.timestamp, datetime):
            timestamp_str = self.timestamp.isoformat()

        return {
            "frame_id": self.frame_id,
            "region": self.region,
            "timestamp": timestamp_str,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "EvidenceAnchor":
        """
        从字典创建EvidenceAnchor对象

        Args:
            data: 包含所有字段的字典

        Returns:
            EvidenceAnchor: EvidenceAnchor对象
        """
        return cls(
            frame_id=data.get("frame_id"),
            region=data.get("region"),
            timestamp=data.get("timestamp"),
        )

    def __str__(self) -> str:
        return f"EvidenceAnchor(Frame: {self.frame_id}, Region: {self.region})"


class TriggerHit:
    """
    触发器命中类，对应数据库中的trigger_hit表
    用于记录触发器的命中信息
    """

    def __init__(
        self,
        hit_id: str,  # 命中记录ID
        trigger_id: str,  # 触发器ID
        evidence_anchors: List[EvidenceAnchor],  # 命中证据锚点列表（帧ID+区域）
        visibility_tag: str,  # 可见性标签，如"外观"、"台账"等
        confidence: float,  # 置信度/可观测性，范围0-1
        hit_reason_summary: str,  # 命中理由摘要
        query_id: Optional[str] = None,  # 关联的查询ID
        additional_info: Optional[Dict] = None,
    ):  # 额外信息
        """
        初始化触发器命中对象

        Args:
            hit_id: 命中记录ID
            trigger_id: 触发器ID
            evidence_anchors: 命中证据锚点列表，每个锚点包含帧ID和区域信息
            visibility_tag: 可见性标签
            confidence: 置信度/可观测性，范围0-1
            hit_reason_summary: 命中理由摘要
            query_id: 关联的查询ID
            additional_info: 额外信息
        """
        self.hit_id = hit_id
        self.trigger_id = trigger_id
        self.evidence_anchors = evidence_anchors
        self.visibility_tag = visibility_tag
        self.confidence = confidence
        self.hit_reason_summary = hit_reason_summary
        self.query_id = query_id
        self.additional_info = additional_info or {}

    def to_json(self) -> str:
        """
        将TriggerHit对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        return json.dumps(
            {
                "hit_id": self.hit_id,
                "trigger_id": self.trigger_id,
                "evidence_anchors": [
                    anchor.to_dict() for anchor in self.evidence_anchors
                ],
                "visibility_tag": self.visibility_tag,
                "confidence": self.confidence,
                "hit_reason_summary": self.hit_reason_summary,
                "query_id": self.query_id,
                "additional_info": self.additional_info,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "TriggerHit":
        """
        从JSON字符串创建TriggerHit对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            TriggerHit: TriggerHit对象
        """
        data = json.loads(json_str)
        evidence_anchors = [
            EvidenceAnchor.from_dict(anchor)
            for anchor in data.get("evidence_anchors", [])
        ]
        return cls(
            hit_id=data.get("hit_id"),
            trigger_id=data.get("trigger_id"),
            evidence_anchors=evidence_anchors,
            visibility_tag=data.get("visibility_tag"),
            confidence=data.get("confidence", 0.0),
            hit_reason_summary=data.get("hit_reason_summary"),
            query_id=data.get("query_id"),
            additional_info=data.get("additional_info"),
        )

    def to_dict(self) -> Dict:
        """
        将TriggerHit对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        return {
            "hit_id": self.hit_id,
            "trigger_id": self.trigger_id,
            "evidence_anchors": [anchor.to_dict() for anchor in self.evidence_anchors],
            "visibility_tag": self.visibility_tag,
            "confidence": self.confidence,
            "hit_reason_summary": self.hit_reason_summary,
            "query_id": self.query_id,
            "additional_info": self.additional_info,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "TriggerHit":
        """
        从字典创建TriggerHit对象

        Args:
            data: 包含所有字段的字典

        Returns:
            TriggerHit: TriggerHit对象
        """
        evidence_anchors = [
            EvidenceAnchor.from_dict(anchor)
            for anchor in data.get("evidence_anchors", [])
        ]
        return cls(
            hit_id=data.get("hit_id"),
            trigger_id=data.get("trigger_id"),
            evidence_anchors=evidence_anchors,
            visibility_tag=data.get("visibility_tag"),
            confidence=data.get("confidence", 0.0),
            hit_reason_summary=data.get("hit_reason_summary"),
            query_id=data.get("query_id"),
            additional_info=data.get("additional_info"),
        )

    def validate(self) -> bool:
        """
        验证TriggerHit对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        if not self.hit_id or not self.trigger_id:
            return False

        # 检查证据锚点
        if not self.evidence_anchors:
            return False

        # 检查可见性标签
        if not self.visibility_tag:
            return False

        # 检查置信度范围
        if not 0 <= self.confidence <= 1:
            return False

        # 检查命中理由摘要
        if not self.hit_reason_summary:
            return False

        return True

    def add_evidence_anchor(self, anchor: EvidenceAnchor) -> None:
        """
        添加证据锚点

        Args:
            anchor: 证据锚点对象
        """
        self.evidence_anchors.append(anchor)

    def get_evidence_count(self) -> int:
        """
        获取证据锚点数量

        Returns:
            int: 证据锚点数量
        """
        return len(self.evidence_anchors)

    def get_frame_ids(self) -> List[str]:
        """
        获取所有帧ID

        Returns:
            List[str]: 帧ID列表
        """
        return [anchor.frame_id for anchor in self.evidence_anchors]

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 触发器命中的字符串表示
        """
        return f"TriggerHit(ID: {self.hit_id}, Trigger: {self.trigger_id}, Confidence: {self.confidence:.2f})"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 触发器命中的官方字符串表示
        """
        return f"TriggerHit(hit_id='{self.hit_id}', trigger_id='{self.trigger_id}', confidence={self.confidence})"


# 示例用法
if __name__ == "__main__":
    # 示例数据
    sample_data = {
        "hit_id": "HIT-20260129-001",
        "trigger_id": "触发器12",
        "evidence_anchors": [
            {
                "frame_id": "FRAME-001",
                "region": {
                    "x": 100,
                    "y": 200,
                    "width": 300,
                    "height": 400,
                    "label": "配电箱",
                },
                "timestamp": "2026-01-29T10:30:00",
            },
            {
                "frame_id": "FRAME-002",
                "region": {
                    "x": 150,
                    "y": 250,
                    "width": 350,
                    "height": 450,
                    "label": "隔离墙",
                },
                "timestamp": "2026-01-29T10:31:00",
            },
        ],
        "visibility_tag": "外观",
        "confidence": 0.85,
        "hit_reason_summary": "检测到易燃易爆场景，电气控制设备安装在隔离墙外，符合触发器条件",
        "query_id": "QUERY-20260129-001",
        "additional_info": {"operator": "张三", "review_status": "待复核"},
    }

    # 创建TriggerHit对象
    trigger_hit = TriggerHit.from_dict(sample_data)
    print("TriggerHit对象创建成功:")
    print(trigger_hit)
    print(f"证据锚点数量: {trigger_hit.get_evidence_count()}")
    print(f"帧ID列表: {trigger_hit.get_frame_ids()}")

    # 验证对象
    print(f"\n对象验证结果: {trigger_hit.validate()}")

    # 转换为JSON
    json_str = trigger_hit.to_json()
    print("\n转换为JSON:")
    print(json_str)

    # 从JSON创建对象
    new_trigger_hit = TriggerHit.from_json(json_str)
    print("\n从JSON创建的对象:")
    print(new_trigger_hit)

    # 添加新的证据锚点
    new_anchor = EvidenceAnchor(
        frame_id="FRAME-003",
        region={
            "x": 200,
            "y": 300,
            "width": 400,
            "height": 500,
            "label": "安全距离标识",
        },
        timestamp="2026-01-29T10:32:00",
    )
    new_trigger_hit.add_evidence_anchor(new_anchor)
    print(f"\n添加新证据锚点后，证据数量: {new_trigger_hit.get_evidence_count()}")
