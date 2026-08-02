# -*- coding: utf-8 -*-
"""
VLM 触发器匹配模块
用于使用视觉语言模型分析图像并匹配触发器
"""
import json
import logging
from typing import List, Optional

from vlm.vlm_client import get_vlm_client
from orm.query import Query
from orm.trigger_hit import TriggerHit, EvidenceAnchor
from prompt.trigger_prompt_manager import PROMPT_BY_WORK_TYPE, DEFAULT_WORK_TYPE

logger = logging.getLogger(__name__)


class VLMTriggerMatcher:
    """
    VLM 触发器匹配器
    用于使用视觉语言模型分析图像并匹配触发器
    """

    def __init__(self):
        """
        初始化 VLM 触发器匹配器
        """
        self.vlm_client = get_vlm_client()
        self.trigger_prompt = self._resolve_trigger_prompt(None)

    def match_triggers(self, query: Query) -> List[TriggerHit]:
        """
        使用 VLM 分析查询中的图像并匹配触发器

        Args:
            query: 查询对象，包含图像列表和相关信息

        Returns:
            List[TriggerHit]: 触发器命中列表
        """
        try:
            # 检查是否有图像
            if not query.image_frames and not query.video_frame:
                logger.warning("查询中没有图像，无法进行触发器匹配")
                return []

            self.trigger_prompt = self._resolve_trigger_prompt(query.work_type)
            logger.info(f"当前 work_type={query.work_type}, 使用对应 trigger prompt")

            # 分析所有图像
            all_trigger_hits = []

            # 处理image_frames
            for i, image_path in enumerate(query.image_frames):
                logger.info(f"分析图像 {i+1}/{len(query.image_frames)}: {image_path}")

                # 构建消息内容
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": image_path}},
                            {"type": "text", "text": self.trigger_prompt},
                        ],
                    }
                ]

                # 调用 VLM
                response = self.vlm_client.create_chat_completion(
                    messages=messages,
                    temperature=0.1,  # 降低随机性，提高稳定性
                    max_tokens=3000,
                )

                # 解析响应
                if response["content"]:
                    logger.info(f"VLM 响应: {response['content']}")

                    # 提取 JSON 部分
                    json_response = self._extract_json(response["content"])
                    if json_response:
                        # 解析 JSON 响应
                        trigger_hits = self._parse_trigger_hits(
                            json_response, query.query_id, image_path, i
                        )
                        all_trigger_hits.extend(trigger_hits)
                    else:
                        logger.warning(
                            f"无法从 VLM 响应中提取 JSON: {response['content']}"
                        )
                else:
                    logger.warning(f"VLM 没有返回内容: {response['finish_reason']}")

            return all_trigger_hits

        except Exception as e:
            logger.error(f"匹配触发器时出错: {str(e)}")
            return []

    def _extract_json(self, content: str) -> Optional[dict]:
        """
        从 VLM 响应中提取 JSON 部分

        Args:
            content: VLM 响应内容

        Returns:
            Optional[dict]: 解析后的 JSON 字典
        """
        try:
            # 查找 JSON 开始和结束位置
            json_start = content.find("{")
            json_end = content.rfind("}") + 1

            if json_start != -1 and json_end != -1:
                json_str = content[json_start:json_end]
                return json.loads(json_str)
            return None
        except Exception as e:
            logger.error(f"提取 JSON 时出错: {str(e)}")
            return None

    def _parse_trigger_hits(
        self, json_response: dict, query_id: str, image_path: str, frame_index: int
    ) -> List[TriggerHit]:
        """
        解析 VLM 返回的触发器命中结果

        Args:
            json_response: VLM 返回的 JSON 响应
            query_id: 查询 ID
            image_path: 图像路径
            frame_index: 帧索引

        Returns:
            List[TriggerHit]: 触发器命中列表
        """
        trigger_hits = []

        try:
            # 获取触发器命中列表
            if "trigger_hits" in json_response:
                for hit_idx, hit_data in enumerate(json_response["trigger_hits"]):
                    # 创建证据锚点
                    evidence_anchors = []

                    if "evidence_anchors" in hit_data:
                        for anchor_data in hit_data["evidence_anchors"]:
                            anchor = EvidenceAnchor(
                                frame_id=f"frame_{frame_index}_{hit_idx}",
                                region=anchor_data.get("region", {}),
                                timestamp=anchor_data.get("timestamp"),
                            )
                            evidence_anchors.append(anchor)
                    else:
                        # 创建默认证据锚点
                        anchor = EvidenceAnchor(
                            frame_id=f"frame_{frame_index}_{hit_idx}",
                            region={"label": "图像整体"},
                            timestamp=None,
                        )
                        evidence_anchors.append(anchor)

                    # 创建 TriggerHit 对象
                    trigger_id = hit_data.get("trigger_id")
                    if not trigger_id:
                        continue

                    trigger_hit = TriggerHit(
                        hit_id=f"hit_{query_id}_{frame_index}_{hit_idx}",
                        trigger_id=trigger_id,
                        evidence_anchors=evidence_anchors,
                        visibility_tag=hit_data.get("visibility_tag", "外观"),
                        confidence=float(hit_data.get("confidence", 0.0) or 0.0),
                        hit_reason_summary=hit_data.get("hit_reason_summary", ""),
                        query_id=query_id,
                        additional_info={
                            "image_path": image_path,
                            "frame_index": frame_index,
                            # 透传台账三态（若存在）
                            "ledger_state": hit_data.get("ledger_state"),
                        },
                    )

                    # 验证 TriggerHit 对象
                    if trigger_hit.validate():
                        trigger_hits.append(trigger_hit)
                    else:
                        logger.warning(f"无效的 TriggerHit 对象: {trigger_hit}")

        except Exception as e:
            logger.error(f"解析触发器命中时出错: {str(e)}")

        return trigger_hits

    def _resolve_trigger_prompt(self, work_type: Optional[str]) -> str:
        prompt_factory = PROMPT_BY_WORK_TYPE.get(work_type) or PROMPT_BY_WORK_TYPE.get(
            DEFAULT_WORK_TYPE
        )
        return prompt_factory()

    def batch_match_triggers(self, queries: List[Query]) -> List[List[TriggerHit]]:
        """
        批量分析多个查询

        Args:
            queries: 查询列表

        Returns:
            List[List[TriggerHit]]: 每个查询的触发器命中列表
        """
        results = []

        for i, query in enumerate(queries):
            logger.info(f"处理查询 {i+1}/{len(queries)}: {query.query_id}")
            trigger_hits = self.match_triggers(query)
            results.append(trigger_hits)

        return results


def get_vlm_trigger_matcher() -> VLMTriggerMatcher:
    """
    获取 VLM 触发器匹配器实例

    Returns:
        VLMTriggerMatcher: VLM 触发器匹配器实例
    """
    return VLMTriggerMatcher()


# 示例用法
if __name__ == "__main__":
    # 创建示例查询
    sample_query = Query(
        query_id="test_query_001",
        image_frames=["path/to/test_image1.jpg", "path/to/test_image2.jpg"],
        camera_info={"camera_id": "CAM-001"},
        work_type="电气安装",
    )

    # 创建匹配器并进行匹配
    matcher = VLMTriggerMatcher()
    trigger_hits = matcher.match_triggers(sample_query)

    # 打印结果
    print(f"匹配到 {len(trigger_hits)} 个触发器命中")
    for hit in trigger_hits:
        print(f"\n触发器命中:")
        print(f"  ID: {hit.hit_id}")
        print(f"  触发器: {hit.trigger_id}")
        print(f"  可见性: {hit.visibility_tag}")
        print(f"  置信度: {hit.confidence}")
        print(f"  理由: {hit.hit_reason_summary}")
        print(f"  证据锚点数量: {len(hit.evidence_anchors)}")
