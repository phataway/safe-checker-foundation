import logging
from typing import List

from models.chat_state import ChatState
from Hypothesis.vlm_hypothesis_generate import get_vlm_hypothesis_generator
from orm.Hypothesis import Hypothesis

logger = logging.getLogger(__name__)


def predict_hypothesis_node(state: ChatState) -> ChatState:
    """
    风险命题预测节点：使用VLM根据触发器命中结果生成风险命题

    Args:
        state: 工作流状态对象，包含trigger_hits、frame_image_path、frame_image_data等字段

    Returns:
        ChatState: 更新后的状态对象，添加hypotheses字段
    """
    try:
        logger.info("进入风险命题预测节点")

        # 检查是否有触发器命中结果
        if not state.trigger_hits:
            logger.warning("未找到触发器命中结果，跳过风险命题生成")
            state.hypotheses = []
            return state

        # 获取VLM风险命题生成器
        generator = get_vlm_hypothesis_generator()
        logger.info(f"开始生成风险命题，基于 {len(state.trigger_hits)} 个触发器命中")

        # 准备图像信息
        image_url = None
        image_data = None

        if state.frame_image_data:
            image_data = state.frame_image_data
            logger.info("使用图像数据")
        elif state.frame_image_path:
            image_url = state.frame_image_path
            logger.info(f"使用图像路径: {state.frame_image_path}")

        work_type = state.new_query.work_type if state.new_query else None

        # 并行生成风险命题
        hypotheses: List[Hypothesis] = generator.parallel_generate_hypotheses(
            trigger_hits=state.trigger_hits,
            image_url=image_url,
            image_data=image_data,
            work_type=work_type,
        )

        # 并行关联规则包到风险命题
        if hypotheses:
            logger.info(f"开始并行关联规则包到 {len(hypotheses)} 个风险命题")
            hypotheses = generator.parallel_associate_rulepacks_to_hypotheses(
                hypotheses, state.trigger_hits
            )
            logger.info("规则包关联完成")

        # 更新状态
        state.hypotheses = hypotheses
        logger.info(f"风险命题预测完成，共生成 {len(hypotheses)} 个风险命题")

        # 记录生成结果
        for i, hypothesis in enumerate(hypotheses):
            logger.info(
                f"  命题 {i+1}: {hypothesis.hypothesis_id} - {hypothesis.risk_proposition}"
            )
            logger.info(f"    风险等级: {hypothesis.risk_level}")
            logger.info(f"    关联规则包数量: {len(hypothesis.rulepack_ids)}")

    except Exception as e:
        logger.error(f"风险命题预测时出错: {str(e)}")
        state.error = f"风险命题预测时出错: {str(e)}"
        state.hypotheses = []

    return state
