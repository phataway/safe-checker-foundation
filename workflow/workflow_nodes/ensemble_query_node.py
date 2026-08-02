import logging
import uuid
from datetime import datetime
from typing import Optional

from models.chat_state import ChatState
from orm.query import Query

logger = logging.getLogger(__name__)


def ensemble_query_node(state: ChatState) -> ChatState:
    """
    组装查询节点：将图片路径、图片数据、语言文本等信息整合成Query对象
    TODO：后续可引入复杂输入，然后将该节点作为处理复杂输入的节点。
    Args:
        state: 工作流状态对象，包含frame_image_path、frame_image_data、frame_description等字段

    Returns:
        ChatState: 更新后的状态对象，添加new_query字段
    """
    try:
        logger.info("开始组装查询对象")

        query_id = f"query_{uuid.uuid4().hex[:12]}"

        image_frames = []
        if state.frame_image_path:
            logger.info(f"添加图像路径到image_frames: {state.frame_image_path}")
            image_frames.append(state.frame_image_path)
        else:
            logger.warning(f"state.frame_image_path为空: {state.frame_image_path}")

        video_frame = None
        if state.frame_image_data:
            logger.info(f"添加图像数据到video_frame: {state.frame_image_data[:20]}...")
            video_frame = state.frame_image_data
        else:
            logger.warning(f"state.frame_image_data为空: {state.frame_image_data}")

        camera_info = {}
        work_area_info = {}
        work_type = None
        additional_info = {}

        if state.frame_description:
            additional_info["description"] = state.frame_description

        if state.frame_id:
            additional_info["frame_id"] = state.frame_id

        query = Query(
            query_id=query_id,
            image_frames=image_frames if image_frames else None,
            video_frame=video_frame,
            camera_info=camera_info,
            timestamp=datetime.now(),
            work_area_info=work_area_info,
            work_type=work_type,
            additional_info=additional_info,
        )

        state.new_query = query
        logger.info(f"成功组装查询对象: {query_id}")

    except Exception as e:
        logger.error(f"组装查询对象时出错: {str(e)}")
        state.error = f"组装查询对象时出错: {str(e)}"
        state.new_query = None

    return state
