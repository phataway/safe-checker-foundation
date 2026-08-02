# -*- coding: utf-8 -*-
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Annotated
import operator
from langgraph.graph.message import add_messages

from orm.CheckReport import CheckReport
from orm.query import Query
from orm.rulepack import RulePack

from orm.Hypothesis import Hypothesis
from orm.trigger_hit import TriggerHit
from orm.Evidence import Evidence


class TaskAction(BaseModel):
    task_id: str
    action_type: str  # e.g., "OCR", "ZOOM_IN", "CHECK_STATE"
    description: str
    target_region: Optional[Dict] = None
    status: str = "PENDING"  # PENDING, DONE


class ChatState(BaseModel):
    """
    聊天状态类，用于存储工作流中的状态信息
    """

    model_config = {"arbitrary_types_allowed": True}
    # 每次消息是追加而非覆盖
    messages: Annotated[List[Any], add_messages] = Field(default_factory=list)
    query: Optional[str] = None
    user_id: str = Field(default="0")
    session_id: str = Field(default="default_session")
    user_name: str = Field(default="default_user")

    # 工作流相关字段
    frame_image_path: Optional[str] = None
    frame_image_data: Optional[str] = None
    frame_description: Optional[str] = None
    frame_id: Optional[str] = None
    error: Optional[str] = None

    # 规则包和检查结果
    retrieved_rulepacks: List[RulePack] = Field(default_factory=list)
    check_results: List[Dict[str, Any]] = Field(default_factory=list)
    final_report: Optional[Dict[str, Any]] = None
    check_report: Optional[CheckReport] = None

    new_query: Optional[Query] = None

    trigger_hits: List[TriggerHit] = Field(default_factory=list)
    hypotheses: List[Hypothesis] = Field(default_factory=list)  # L2 输出的风险假设集

    # --- L3 & L4: 规划与执行 ---
    # 待执行的任务队列 (L3 产出 -> L4 消费)
    pending_tasks: List[TaskAction] = Field(default_factory=list)

    # 已收集的证据池 (L4 产出 -> L3 分析)
    collected_evidence: List[Evidence] = Field(default_factory=list)

    # 迭代控制
    iteration_count: int = Field(default=0)
    max_iterations: int = Field(default=3)  # 防止死循环
    need_replan: bool = Field(default=False)

    # L5 增强字段（不强制使用，保持向后兼容）
    # - evidence_set / verifier_output / adjudications 等由 L5_zy 产出，供回放与审计扩展
    evidence_set: List[Dict[str, Any]] = Field(default_factory=list)
    verifier_output: List[Dict[str, Any]] = Field(default_factory=list)
    adjudications: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    # 批评家节点相关字段
    critic_report_path: Optional[str] = None
