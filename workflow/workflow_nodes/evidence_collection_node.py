# -*- coding: utf-8 -*-
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict

from models.chat_state import ChatState
from orm.Evidence import Evidence
from prompt.evidence_prompt_manager import L4_PROMPT_BY_WORK_TYPE
from vlm.vlm_client import get_vlm_client

logger = logging.getLogger(__name__)

DEFAULT_WORK_TYPE = "TEMPORARY_ELECTRICITY"


def _render_l4_prompt(template: str, action_type: str, description: str) -> str:
    return (
        template.replace("{action_type}", str(action_type))
        .replace("{description}", str(description))
        .replace("{{", "{")
        .replace("}}", "}")
    )


def evidence_collection_node(state: ChatState) -> Dict[str, Any]:
    logger.info("--- 进入 L4 证据采集层 (Iteration: %s) ---", state.iteration_count)

    tasks = state.pending_tasks
    image_data = state.frame_image_data
    image_path = state.frame_image_path
    frame_id = state.frame_id or "unknown"
    work_type = (state.new_query.work_type if state.new_query else None) or DEFAULT_WORK_TYPE

    if not tasks:
        logger.warning("L4 收到空任务列表，直接跳过")
        return {"pending_tasks": []}

    if not image_data and not image_path:
        logger.error("缺少图像数据，无法执行视觉采证")
        return {"pending_tasks": []}

    try:
        vlm_client = get_vlm_client()
    except Exception as exc:
        logger.error("VLM 客户端初始化失败: %s", exc)
        return {"pending_tasks": []}

    new_evidence_list = []
    max_workers = min(5, len(tasks))

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                _process_task,
                task,
                vlm_client,
                image_data,
                image_path,
                frame_id,
                state.iteration_count,
                work_type,
            )
            for task in tasks
        ]
        for future in as_completed(futures):
            try:
                result = future.result()
                if result:
                    new_evidence_list.append(result)
            except Exception as exc:
                logger.error("处理任务时出错: %s", exc)

    updated_evidence = (state.collected_evidence or []) + new_evidence_list
    return {"collected_evidence": updated_evidence, "pending_tasks": []}


def _process_task(
    task,
    vlm_client,
    image_data,
    image_path,
    frame_id,
    iteration_count,
    work_type,
):
    task_id = getattr(task, "task_id", "unknown")
    action_type = getattr(task, "action_type", "GENERAL")
    description = getattr(task, "description", "")
    target_region = getattr(task, "target_region", {}) or {}
    rulepack_id = target_region.get("rulepack_id")

    logger.info("正在执行任务 [%s]: %s - %s...", task_id, action_type, description[:30])

    try:
        prompt_factory = L4_PROMPT_BY_WORK_TYPE.get(work_type) or L4_PROMPT_BY_WORK_TYPE.get(
            DEFAULT_WORK_TYPE
        )
        prompt = _render_l4_prompt(prompt_factory(), action_type, description)

        response_content = vlm_client.call_model(
            prompt=prompt,
            image_data=image_data,
            image_url=image_path if not image_data else None,
            temperature=0.0,
        )

        try:
            match = re.search(r"\{[\s\S]*\}", response_content)
            parsed_data = (
                json.loads(match.group(0)) if match else json.loads(response_content)
            )
        except Exception:
            logger.warning(
                "任务 %s JSON 解析失败，触发降级处理。原始输出: %s",
                task_id,
                response_content[:100],
            )
            parsed_data = {
                "is_target_found": True,
                "observation_details": response_content,
            }

        is_found = parsed_data.get("is_target_found", False)
        observation_details = parsed_data.get("observation_details", "未提供细节")
        final_content = f"【目标确认: {'是' if is_found else '否'}】 {observation_details}"

        metadata = {
            "source_task_id": task_id,
            "status": "COLLECTED",
            "is_found": is_found,
        }
        metadata.update(target_region)

        evidence_item = Evidence(
            evidence_id=f"EVD-{task_id[-6:]}-{iteration_count}-{int(time.time() * 1000)}",
            dimension=action_type,
            description=description,
            source_frame_id=frame_id,
            rulepack_id=rulepack_id,
            raw_content=final_content,
            bounding_box=target_region,
            metadata=metadata,
        )
        logger.info("任务 %s 采集完成。目标找到: %s", task_id, is_found)
        return evidence_item
    except Exception as exc:
        logger.error("任务 %s 执行出错: %s", task_id, exc, exc_info=True)
        return Evidence(
            evidence_id=f"ERR-{task_id[-6:]}",
            dimension="ERROR",
            description=f"采集失败: {description}",
            source_frame_id=frame_id,
            rulepack_id=rulepack_id,
            raw_content=str(exc),
            metadata={"source_task_id": task_id, "status": "FAILED"},
        )
