import logging
from collections import defaultdict

from models.chat_state import ChatState
from work_type.WorkTypeDeterminer import get_work_type_determiner

logger = logging.getLogger(__name__)


def determine_work_type(state: ChatState) -> ChatState:
    try:
        if not state.new_query:
            logger.warning("未找到查询对象，跳过类型识别")
            return state

        determiner = get_work_type_determiner()
        candidates = determiner.determine(state.new_query)
        scores = defaultdict(float)

        for item in candidates:
            work_type = item.get("work_type")
            confidence = float(item.get("confidence", 0.0) or 0.0)
            confidence = max(0.0, min(1.0, confidence))
            if confidence < 0.35:
                confidence *= 0.1
            if work_type:
                scores[work_type] += confidence

        if scores:
            state.new_query.work_type = max(scores.items(), key=lambda x: x[1])[0]
            logger.info("工种识别结果: %s", state.new_query.work_type)
        else:
            state.new_query.work_type = "TEMPORARY_ELECTRICITY"
            logger.info("工种识别无结果，回退到 TEMPORARY_ELECTRICITY")
    except Exception as exc:
        logger.error("类型识别时出错: %s", exc)
        state.error = f"类型识别时出错: {exc}"
        if state.new_query:
            state.new_query.work_type = "TEMPORARY_ELECTRICITY"
    return state
