# safe_checker/orm/Evidence.py
import json
from typing import Optional, Dict


class Evidence:
    """
    证据类
    """

    def __init__(
        self,
        evidence_id: str,
        dimension: str,
        description: str,
        source_frame_id: str,
        rulepack_id: Optional[str] = None,
        raw_content: str = "",
        confidence: float = 1.0,
        bounding_box: Optional[Dict] = None,
        metadata: Optional[Dict] = None,
    ):
        self.evidence_id = evidence_id
        self.dimension = dimension
        self.description = description
        self.source_frame_id = source_frame_id
        self.rulepack_id = rulepack_id
        self.raw_content = raw_content
        self.confidence = confidence
        self.bounding_box = bounding_box or {}
        self.metadata = metadata or {}

    def to_dict(self):
        return {
            "evidence_id": self.evidence_id,
            "type": self.dimension,  # 兼容旧代码，使用dimension作为type
            "dimension": self.dimension,
            "description": self.description,
            "content": self.raw_content,  # 兼容旧代码，使用raw_content作为content
            "source_frame_id": self.source_frame_id,
            "rulepack_id": self.rulepack_id,
            "confidence": self.confidence,
            "bounding_box": self.bounding_box,
            "metadata": self.metadata,
        }

    def to_prompt_str(self):
        return f"[{self.dimension}] {self.description} (Source: {self.source_frame_id})"
