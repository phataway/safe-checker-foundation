import logging
from typing import List

from models.chat_state import ChatState
from Trigger.vlm_match_trigger import get_vlm_trigger_matcher
from orm.trigger_hit import TriggerHit

logger = logging.getLogger(__name__)


def triggers_match_node(state: ChatState) -> ChatState:
    """
    触发器匹配节点：使用VLM分析图像并匹配触发器

    Args:
        state: 工作流状态对象，包含new_query字段（Query对象）

    Returns:
        ChatState: 更新后的状态对象，添加trigger_hits字段
    """
    try:
        logger.info("进入触发器匹配节点")

        # 检查是否有查询对象
        if not state.new_query:
            logger.warning("未找到查询对象，跳过触发器匹配")
            state.trigger_hits = []
            return state

        # 获取VLM触发器匹配器
        matcher = get_vlm_trigger_matcher()
        logger.info(f"开始使用VLM匹配触发器: {state.new_query.query_id}")

        # 执行触发器匹配
        trigger_hits: List[TriggerHit] = matcher.match_triggers(state.new_query)

        # 更新状态
        state.trigger_hits = trigger_hits
        logger.info(f"触发器匹配完成，共匹配到 {len(trigger_hits)} 个命中")

        # 记录匹配结果
        for i, hit in enumerate(trigger_hits):
            logger.info(f"  命中 {i+1}: {hit.trigger_id} (置信度: {hit.confidence})")

    except Exception as e:
        logger.error(f"触发器匹配时出错: {str(e)}")
        state.error = f"触发器匹配时出错: {str(e)}"
        state.trigger_hits = []

    return state
