# -*- coding: utf-8 -*-
from langgraph.graph import StateGraph, END
from models.chat_state import ChatState
import logging

# === 节点导入 ===
# L0: 输入数据处理
from workflow.workflow_nodes.ensemble_query_node import ensemble_query_node

# L0.5：判断危险类型
from workflow.workflow_nodes.determine_work_type import determine_work_type

# L1: 触发器匹配
from workflow.workflow_nodes.triggers_match_node import triggers_match_node

# L2: 风险假设生成
from workflow.workflow_nodes.predict_hypothesis_node import predict_hypothesis_node

# L3: 证据规划
from workflow.workflow_nodes.planning_node import planning_node

# L4: 证据采集
from workflow.workflow_nodes.evidence_collection_node import evidence_collection_node

# L5: 核心裁决 (VLM 执行层)
from workflow.workflow_nodes.check_rulepack_node import check_rulepack_node

# L5.5: 小规则检查 (新增)
from workflow.workflow_nodes.check_minor_rules_node import check_minor_rules_node

# L6: 结果输出 (报告生成层)
from workflow.workflow_nodes.output_judgeresult_node import output_judgeresult_node

# L7: 批评反思节点
from workflow.workflow_nodes.critic_node import critic_node

logger = logging.getLogger(__name__)


class WorkflowManager:
    """
    V2 Agentic Workflow Manager
    流程: Input -> Trigger -> Hypothesis -> Planning <-> Evidence -> Adjudication -> Minor Check -> Output
    """

    def __init__(self):
        self.app = None

    def should_continue(self, state: ChatState):
        """
        L3 之后的路由逻辑：
        - 有待办任务 -> 去 L4 (采证)
        - 无待办任务 -> 去 L5 (裁决)
        """
        tasks = state.pending_tasks
        if tasks and len(tasks) > 0:
            logger.info(f"[路由] 规划层产出 {len(tasks)} 个任务 -> 进入 L4 采证")
            return "to_evidence"
        else:
            logger.info("[路由] 规划层无新增任务 -> 进入 L5 裁决")
            return "to_judge"

    def l5_router(self, state: ChatState):
        """
        L5 裁决后的路由逻辑 (Feedback Loop)
        - 如果 L5 需要补证 -> 回到 L3 重规划
        - 否则 -> 进入 L5.5 小规则检查
        """
        if state.need_replan and state.iteration_count < state.max_iterations:
            logger.info("[回环] L5 裁决存疑 -> 回退至 L3 重规划补证任务")
            return "loop_to_planning"
        else:
            logger.info("[终局] L5 裁决完成 -> 进入 L5.5 小规则检查")
            return "to_minor_check"

    def create_workflow(self):
        try:
            workflow = StateGraph(ChatState)

            # --- 1. 注册节点 ---
            workflow.add_node("l0_input", ensemble_query_node)
            workflow.add_node("l0_5_type_determine", determine_work_type)
            workflow.add_node("l1_trigger", triggers_match_node)
            workflow.add_node("l2_hypothesis", predict_hypothesis_node)
            workflow.add_node("l3_planning", planning_node)
            workflow.add_node("l4_evidence", evidence_collection_node)
            workflow.add_node("l5_execute_judge", check_rulepack_node)
            # ★ 新增：小规则检查节点
            workflow.add_node("l5_minor_check", check_minor_rules_node)
            workflow.add_node("l6_output_report", output_judgeresult_node)
            workflow.add_node("l7_critic", critic_node)

            # --- 2. 构建主链路 ---

            # 设定入口
            workflow.set_entry_point("l0_input")

            # 线性流转 L0 -> L0.5 -> L1 -> L2 -> L3
            workflow.add_edge("l0_input", "l0_5_type_determine")
            workflow.add_edge("l0_5_type_determine", "l1_trigger")
            workflow.add_edge("l1_trigger", "l2_hypothesis")
            workflow.add_edge("l2_hypothesis", "l3_planning")

            # --- 3. 构建循环回路 (L3 <-> L4) ---

            workflow.add_conditional_edges(
                "l3_planning",
                self.should_continue,
                {
                    "to_evidence": "l4_evidence",
                    "to_judge": "l5_execute_judge",
                },
            )

            # L4 执行完进入 L5 裁决
            workflow.add_edge("l4_evidence", "l5_execute_judge")

            # --- 4. L5 裁决后路由 ---
            workflow.add_conditional_edges(
                "l5_execute_judge",
                self.l5_router,
                {
                    "loop_to_planning": "l3_planning",
                    "to_minor_check": "l5_minor_check",  # ← 改为小规则检查
                },
            )

            # ★ 新增：小规则检查完成后进入 L6
            workflow.add_edge("l5_minor_check", "l6_output_report")

            # L6 -> L7 -> END
            workflow.add_edge("l6_output_report", "l7_critic")
            workflow.add_edge("l7_critic", END)

            logger.info("V2 Agentic 工作流构建成功（含小规则检查 L5.5）")
            return workflow

        except Exception as e:
            logger.error(f"构建工作流失败: {str(e)}")
            raise

    def get_compiled_workflow(self):
        try:
            workflow = self.create_workflow()
            self.app = workflow.compile()
            return self.app
        except Exception as e:
            logger.error(f"编译工作流失败: {e}")
            raise

    def execute_workflow(self, initial_state: ChatState):
        try:
            app = self.get_compiled_workflow()
            return app.invoke(initial_state)
        except Exception as e:
            logger.error(f"执行失败: {e}")
            raise