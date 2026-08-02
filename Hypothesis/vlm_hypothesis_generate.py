# -*- coding: utf-8 -*-
"""
VLM风险命题生成模块
用于将触发器命中结果传给VLM，生成风险命题
"""

import json
import logging
from typing import List, Optional, Any, Dict

from vlm.vlm_client import get_vlm_client
from orm.Hypothesis import Hypothesis
from orm.trigger_hit import TriggerHit
from prompt.hypothesis_prompt_manager import build_hypothesis_prompt

logger = logging.getLogger(__name__)


class VLMHypothesisGenerator:
    """
    VLM风险命题生成器
    用于将触发器命中结果传给VLM，生成风险命题
    """

    def __init__(self):
        """
        初始化VLM风险命题生成器
        """
        self.vlm_client = get_vlm_client()

    def generate_hypotheses(
        self,
        trigger_hits: List,
        image_url: Optional[str] = None,
        image_data: Optional[str] = None,
        work_type: Optional[str] = None,
    ) -> List[Hypothesis]:
        """
        生成风险命题

        Args:
            trigger_hits: 触发器命中列表，可以是TriggerHit对象列表或字典列表
            image_url: 图像URL（可选）
            image_data: 图像数据（base64编码，可选）

        Returns:
            List[Hypothesis]: 生成的风险命题对象列表
        """
        try:
            # 构建完整提示词
            prompt = build_hypothesis_prompt(trigger_hits, work_type)
            logger.info(f"构建完整提示词成功，长度: {len(prompt)}")

            # 构建消息内容
            content = []

            # 添加图像
            if image_data:
                # 优先使用图像数据（base64编码）
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_data}"},
                    }
                )
                logger.info("使用base64图像数据")
            elif image_url:
                # 只有当没有图像数据时才使用图像路径
                content.append({"type": "image_url", "image_url": {"url": image_url}})
                logger.info(f"使用图像路径: {image_url}")

            # 添加文本提示
            content.append({"type": "text", "text": prompt})

            # 构建消息
            messages = [{"role": "user", "content": content}]

            # 调用VLM模型
            logger.info("开始调用VLM模型生成风险命题")
            response = self.vlm_client.create_chat_completion(
                messages=messages,
                temperature=0.1,  # 降低随机性，确保输出格式正确
                max_tokens=3000,  # 增加最大令牌数，确保能生成完整的JSON
            )

            logger.info(f"VLM模型响应长度: {len(response['content'])}")
            logger.debug(f"VLM模型原始响应: {response['content']}")

            # 解析VLM响应
            if response["content"]:
                hypotheses = self._parse_response(response["content"])
                logger.info(f"成功解析VLM响应，生成了 {len(hypotheses)} 个风险命题")
                return hypotheses
            else:
                logger.error("VLM模型未返回内容")
                return []

        except Exception as e:
            logger.error(f"生成风险命题时出错: {str(e)}")
            return []

    def _parse_response(self, response: str) -> List[Hypothesis]:
        """
        解析VLM响应，转换为Hypothesis对象列表

        Args:
            response: VLM模型的响应字符串

        Returns:
            List[Hypothesis]: 转换后的Hypothesis对象列表
        """
        try:
            # 提取JSON部分
            json_response = self._extract_json(response)
            if not json_response:
                logger.error("VLM响应中未找到有效的JSON格式")
                return []

            # 检查是否包含hypotheses字段
            if "hypotheses" not in json_response:
                logger.error("VLM响应中未找到hypotheses字段")
                return []

            hypotheses_data = json_response["hypotheses"]
            hypotheses = []

            # 转换为Hypothesis对象
            for hyp_data in hypotheses_data:
                # 确保必要字段存在
                if (
                    "hypothesis_id" not in hyp_data
                    or "risk_proposition" not in hyp_data
                ):
                    logger.warning(f"跳过无效的风险命题数据: {hyp_data}")
                    continue

                # 创建Hypothesis对象
                hypothesis = Hypothesis(
                    hypothesis_id=hyp_data.get("hypothesis_id"),
                    risk_proposition=hyp_data.get("risk_proposition"),
                    rulepack_ids=[],  # 这里可以根据需要从其他地方获取规则包ID
                    risk_level=hyp_data.get("risk_level", "MEDIUM"),
                    description=hyp_data.get("description", ""),
                    related_triggers=hyp_data.get("related_triggers", []),
                )

                # 验证对象
                if hypothesis.validate():
                    hypotheses.append(hypothesis)
                else:
                    logger.warning(f"跳过无效的Hypothesis对象: {hyp_data}")

            return hypotheses

        except json.JSONDecodeError as e:
            logger.error(f"解析VLM响应JSON时出错: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"处理VLM响应时出错: {str(e)}")
            return []

    def _extract_json(self, content: str) -> Optional[dict]:
        """
        从VLM响应中提取JSON部分

        Args:
            content: VLM响应内容

        Returns:
            Optional[dict]: 解析后的JSON字典
        """
        try:
            # 查找JSON开始和结束位置
            start_idx = content.find("{")
            end_idx = content.rfind("}") + 1

            if start_idx == -1 or end_idx == 0:
                logger.error("VLM响应中未找到有效的JSON格式")
                return None

            json_str = content[start_idx:end_idx]
            logger.debug(f"提取的JSON字符串: {json_str}")

            # 解析JSON
            return json.loads(json_str)

        except json.JSONDecodeError as e:
            logger.error(f"解析JSON时出错: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"提取JSON时出错: {str(e)}")
            return None

    def batch_generate_hypotheses(
        self,
        trigger_hits_list: List[List],
        image_urls: Optional[List[str]] = None,
        image_data_list: Optional[List[str]] = None,
    ) -> List[List[Hypothesis]]:
        """
        批量生成风险命题

        Args:
            trigger_hits_list: 触发器命中列表的列表
            image_urls: 图像URL列表（可选）
            image_data_list: 图像数据列表（base64编码，可选）

        Returns:
            List[List[Hypothesis]]: 每个输入的风险命题对象列表
        """
        results = []

        for i, trigger_hits in enumerate(trigger_hits_list):
            logger.info(f"处理批处理任务 {i+1}/{len(trigger_hits_list)}")

            image_url = image_urls[i] if image_urls and i < len(image_urls) else None
            image_data = (
                image_data_list[i]
                if image_data_list and i < len(image_data_list)
                else None
            )

            hypotheses = self.generate_hypotheses(trigger_hits, image_url, image_data)
            results.append(hypotheses)

        return results

    def associate_rulepacks_to_hypotheses(
        self,
        hypotheses: List[Hypothesis],
        trigger_hits: Optional[List[Any]] = None,
    ) -> List[Hypothesis]:
        """
        根据风险假设中的触发器ID检索相关的RulePack并关联到Hypothesis对象

        Args:
            hypotheses: VLM生成的风险假设合集

        Returns:
            List[Hypothesis]: 更新后的风险假设对象列表
        """
        try:
            from RulePack.rulepack_manager import get_rulepack_manager

            # 获取RulePack管理器
            rulepack_manager = get_rulepack_manager()
            logger.info("成功获取RulePack管理器")

            # 为每个假设关联RulePack
            updated_hypotheses = []

            for hypothesis in hypotheses:
                logger.info(f"处理风险假设: {hypothesis.hypothesis_id}")

                # 获取假设关联的触发器
                related_triggers = hypothesis.related_triggers
                logger.info(f"关联的触发器: {related_triggers}")

                # 使用辅助方法处理单个假设
                updated_hypothesis = self._associate_rulepacks_to_single_hypothesis(
                    hypothesis, trigger_hits
                )
                updated_hypotheses.append(updated_hypothesis)

                logger.info(
                    f"成功关联 {len(updated_hypothesis.rulepack_ids)} 个RulePack到风险假设"
                )

            logger.info(
                f"完成所有风险假设的RulePack关联，共处理 {len(updated_hypotheses)} 个假设"
            )
            return updated_hypotheses

        except Exception as e:
            logger.error(f"关联RulePack时出错: {str(e)}")
            return hypotheses

    def parallel_generate_hypotheses(
        self,
        trigger_hits: List,
        image_url: Optional[str] = None,
        image_data: Optional[str] = None,
        work_type: Optional[str] = None,
    ) -> List[Hypothesis]:
        """
        并行生成风险命题

        Args:
            trigger_hits: 触发器命中列表
            image_url: 图像URL（可选）
            image_data: 图像数据（base64编码，可选）

        Returns:
            List[Hypothesis]: 生成的风险命题对象列表
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        if not trigger_hits:
            return []

        # 为每个触发器创建单独的任务
        futures = []
        hypotheses = []

        # 限制并发数，避免API调用过多
        max_workers = min(5, len(trigger_hits))

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 为每个触发器提交一个任务
            for trigger_hit in trigger_hits:
                future = executor.submit(
                    self.generate_hypotheses,
                    [trigger_hit],  # 每个任务只处理一个触发器
                    image_url,
                    image_data,
                    work_type,
                )
                futures.append(future)

            # 收集所有结果
            for future in as_completed(futures):
                try:
                    result = future.result()
                    hypotheses.extend(result)
                except Exception as e:
                    logger.error(f"并行生成风险命题时出错: {str(e)}")

        return hypotheses

    def parallel_associate_rulepacks_to_hypotheses(
        self, hypotheses: List[Hypothesis], trigger_hits: Optional[List[Any]] = None
    ) -> List[Hypothesis]:
        """
        并行关联规则包到风险命题

        Args:
            hypotheses: 风险命题列表
            trigger_hits: 触发器命中列表（可选）

        Returns:
            List[Hypothesis]: 更新后的风险命题对象列表
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        if not hypotheses:
            return []

        # 限制并发数
        max_workers = min(10, len(hypotheses))

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 为每个假设提交一个任务
            futures = {
                executor.submit(
                    self._associate_rulepacks_to_single_hypothesis,
                    hypothesis,
                    trigger_hits,
                ): hypothesis
                for hypothesis in hypotheses
            }

            # 收集所有结果
            updated_hypotheses = []
            for future in as_completed(futures):
                try:
                    result = future.result()
                    if result:
                        updated_hypotheses.append(result)
                except Exception as e:
                    logger.error(f"并行关联规则包时出错: {str(e)}")

        return updated_hypotheses

    def _associate_rulepacks_to_single_hypothesis(
        self, hypothesis: Hypothesis, trigger_hits: Optional[List[Any]] = None
    ) -> Hypothesis:
        """
        为单个风险命题关联规则包

        Args:
            hypothesis: 风险命题对象
            trigger_hits: 触发器命中列表（可选）

        Returns:
            Hypothesis: 更新后的风险命题对象
        """
        try:
            from RulePack.rulepack_manager import get_rulepack_manager

            # 获取RulePack管理器
            rulepack_manager = get_rulepack_manager()

            # 规则选择层上下文
            selection_ctx = _derive_rulepack_selection_context(trigger_hits or [])

            # 获取假设关联的触发器
            related_triggers = hypothesis.related_triggers

            # 检索相关的RulePack
            associated_rulepacks = []
            associated_rulepack_ids = []

            for trigger_id in related_triggers:
                # 标准化触发器ID
                normalized_trigger_id = trigger_id.replace(" ", "")

                # 检索相关的RulePack
                rulepacks_for_trigger = rulepack_manager.search_by_trigger_id(
                    normalized_trigger_id
                )

                # 规则选择层过滤
                rulepacks_for_trigger = _filter_rulepacks_by_context(
                    rulepacks_for_trigger, selection_ctx
                )

                for rulepack in rulepacks_for_trigger:
                    if rulepack.rulepack_id not in associated_rulepack_ids:
                        associated_rulepacks.append(rulepack)
                        associated_rulepack_ids.append(rulepack.rulepack_id)

            # 更新Hypothesis对象
            hypothesis.rulepack_ids = associated_rulepack_ids
            hypothesis.rulepacks = [rp.to_dict() for rp in associated_rulepacks]

            return hypothesis

        except Exception as e:
            logger.error(f"为单个风险命题关联RulePack时出错: {str(e)}")
            return hypothesis


def _derive_rulepack_selection_context(trigger_hits: List[Any]) -> Dict[str, Any]:
    """
    从 trigger_hits 推导规则选择层上下文。

    台账三态（ledger_state）来自 visibility_tag="台账" 的命中：
    - PRESENT_CLEAR / PRESENT_UNCLEAR / ABSENT
    """
    ledger_states: List[str] = []
    for hit in trigger_hits or []:
        if hasattr(hit, "to_dict"):
            h = hit.to_dict()
        elif isinstance(hit, dict):
            h = hit
        else:
            continue

        if str(h.get("visibility_tag") or "") != "台账":
            continue

        ls = h.get("ledger_state")
        if ls is None:
            ls = (h.get("additional_info") or {}).get("ledger_state")
        if ls:
            ledger_states.append(str(ls))

    if "PRESENT_CLEAR" in ledger_states:
        ledger_state = "PRESENT_CLEAR"
    elif "PRESENT_UNCLEAR" in ledger_states:
        ledger_state = "PRESENT_UNCLEAR"
    else:
        ledger_state = "ABSENT"

    return {"ledger_state": ledger_state}


def _is_ledger_only_rulepack(rulepack: Any) -> bool:
    """
    启发式判断“仅台账类条款”：
    - judge_dimension 明确包含“仅台账/台账条件”
    - 或 rulepack.triggers 的 visibility_tag 标注为台账/仅台账
    """
    jd = str(getattr(rulepack, "judge_dimension", "") or "")
    if "仅台账" in jd or "台账条件" in jd:
        return True

    triggers = getattr(rulepack, "triggers", []) or []
    for t in triggers:
        if isinstance(t, dict):
            vt = str(t.get("visibility_tag") or "")
            if "台账" in vt:
                return True
    return False


def _filter_rulepacks_by_context(
    rulepacks: List[Any], ctx: Dict[str, Any]
) -> List[Any]:
    """
    规则选择层过滤策略 ：
    - 门未开时：内部条款仍保留（不在这里过滤）
    - 台账不存在（ABSENT）：跳过所有“仅台账类条款”
    - 台账存在但不可识别 / 清晰可识别：允许进入（后续在 L5 输出存疑/补证）
    """
    ledger_state = str(ctx.get("ledger_state") or "ABSENT")

    filtered: List[Any] = []
    for rp in rulepacks or []:
        if ledger_state == "ABSENT" and _is_ledger_only_rulepack(rp):
            continue
        filtered.append(rp)
    return filtered


def get_vlm_hypothesis_generator() -> VLMHypothesisGenerator:
    """
    获取VLM风险命题生成器实例

    Returns:
        VLMHypothesisGenerator: VLM风险命题生成器实例
    """
    return VLMHypothesisGenerator()


# 示例用法
if __name__ == "__main__":
    # 示例用法
    from orm.trigger_hit import EvidenceAnchor

    # 创建示例触发器命中结果
    sample_trigger_hits = [
        TriggerHit(
            hit_id="HIT-001",
            trigger_id="触发器 7",
            evidence_anchors=[
                EvidenceAnchor(
                    frame_id="FRAME-001",
                    region={
                        "x": 100,
                        "y": 200,
                        "width": 300,
                        "height": 400,
                        "label": "配电箱",
                    },
                    timestamp="2026-01-29T10:30:00",
                )
            ],
            visibility_tag="外观",
            confidence=0.9,
            hit_reason_summary="检测到配电箱位于户外，无防雨罩，符合户外/防护触发器条件",
        ),
        TriggerHit(
            hit_id="HIT-002",
            trigger_id="触发器 9",
            evidence_anchors=[
                EvidenceAnchor(
                    frame_id="FRAME-002",
                    region={
                        "x": 150,
                        "y": 250,
                        "width": 350,
                        "height": 450,
                        "label": "线缆",
                    },
                    timestamp="2026-01-29T10:31:00",
                )
            ],
            visibility_tag="外观",
            confidence=0.85,
            hit_reason_summary="检测到线缆无固定，与锐边接触，符合进出线/连接触发器条件",
        ),
    ]

    print("开始通过VLM生成风险命题...")

    # 创建生成器并生成风险命题
    generator = VLMHypothesisGenerator()
    hypotheses = generator.generate_hypotheses(sample_trigger_hits)

    print(f"\n生成结果：")
    print(f"共生成 {len(hypotheses)} 个风险命题")

    for i, hypothesis in enumerate(hypotheses):
        print(f"\n风险命题 {i+1}:")
        print(f"ID: {hypothesis.hypothesis_id}")
        print(f"命题: {hypothesis.risk_proposition}")
        print(f"风险等级: {hypothesis.risk_level}")
        print(f"描述: {hypothesis.description}")
        print(f"关联触发器: {hypothesis.related_triggers}")

    # 示例：关联RulePack
    print(f"\n\n关联RulePack：")
    hypotheses_with_rulepacks = generator.associate_rulepacks_to_hypotheses(hypotheses)

    for i, hypothesis in enumerate(hypotheses_with_rulepacks):
        print(f"\n风险命题 {i+1} (关联RulePack后):")
        print(f"ID: {hypothesis.hypothesis_id}")
        print(f"关联的RulePack数量: {len(hypothesis.rulepack_ids)}")
        print(f"RulePack IDs: {hypothesis.rulepack_ids}")
