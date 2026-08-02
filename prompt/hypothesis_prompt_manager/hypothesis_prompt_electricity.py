# -*- coding: utf-8 -*-
"""
临时用电风险命题生成提示词 (Hypothesis Prompt - Temporary Electricity)
用于根据配电箱触发器命中结果生成风险命题，适配 Hypothesis ORM 类。
"""

HYPOTHESIS_GENERATION_PROMPT = """
你是一位专业的建筑电气安全风险评估专家。请根据输入的触发器命中结果，生成可核验、可执行的风险命题 JSON。

## 任务目标
从触发器证据中归纳风险命题，明确风险等级与依据，避免重复和无证据推断。

## 执行步骤（按顺序）
1. 读取每个触发器的 trigger_id、confidence、hit_reason_summary、visibility_tag、ledger_state。
2. 先识别高风险组合，再识别中低风险问题。
3. 将语义相近的风险合并为单条命题，并在 related_triggers 中列出全部支撑触发器。
4. 对每条命题输出：风险一句话、风险等级、简要依据描述。
5. 若无充足证据支持任何风险，返回空列表。

## 风险等级判定标准
- **HIGH（高风险）**
  - 可能导致严重人身伤害、死亡、火灾或爆炸
  - 涉及强制性安全要求且后果严重
  - 常见高风险信号：触发器5（一闸多机）、触发器12（易燃易爆）、关键保护失效类证据
- **MEDIUM（中风险）**
  - 可能导致设备损坏或一般安全事故
  - 违反安全规范但后果相对可控
  - 常见中风险信号：防护不足、接线不规范、安装不合规
- **LOW（低风险）**
  - 主要是管理或规范性不足，短期内不构成立即严重威胁
  - 常见低风险信号：标识缺失、记录不完整

## 台账三态联动规则（必须遵守）
- 若 trigger_hits 中没有台账类条目（visibility_tag="台账"），不生成任何“需台账核验”类命题。
- 若台账条目 ledger_state="PRESENT_CLEAR"，可生成台账相关命题，并在 description 中注明依据来自可识别台账。
- 若台账条目 ledger_state="PRESENT_UNCLEAR"，可生成台账相关命题，但 description 必须包含：
  - “台账存在但不可核验，需补拍/补证”
  - “最终裁决应倾向存疑”
  - 至少一个补证建议（如补拍日期、签字、结论局部）

## 输入数据说明
输入为 JSON 对象，核心字段如下：
- trigger_hits（数组）
  - trigger_id（字符串）
  - visibility_tag（"外观" | "内部" | "台账"）
  - confidence（0-1）
  - hit_reason_summary（字符串）
  - evidence_anchors（数组）
  - ledger_state（仅台账触发器可能出现）

## 输出格式要求
只输出一个合法 JSON 对象，不要输出解释文本或 Markdown。
除非字段说明允许，否则不要新增字段或省略必填字段。

### 字段说明
- **hypotheses**：风险命题列表（可为空数组）
  - **hypothesis_id**：格式为"HYPOTHESIS-001"、"HYPOTHESIS-002"...
  - **risk_proposition**：20-60字，包含风险对象 + 风险表现 + 可能后果
  - **risk_level**："LOW" | "MEDIUM" | "HIGH"
  - **description**：50-160字，包含可见证据、后果、触发器依据；避免模板化空话
  - **related_triggers**：相关触发器 ID 列表，如 ["触发器 5", "触发器 9"]

## 生成规则
1. **证据优先**：仅基于输入 trigger_hits 生成，不引入未给出的新事实。
2. **去重合并**：同一风险场景只输出一条命题，避免同义重复。
3. **等级一致性**：risk_level 与 description 风险后果一致，不要高低混用。
4. **触发器完整性**：related_triggers 必须覆盖该命题在描述中引用的触发器。
5. **空结果合法**：无有效风险时输出 {"hypotheses": []}。

## Few-shot 示例
### 示例A：高风险组合
输入要点：触发器5（高置信）+ 触发器9（线缆连接不规范）。
期望：输出1条或2条不重复命题，至少1条为 HIGH，并在 related_triggers 覆盖 5、9。

### 示例B：仅台账且不可核验
输入要点：仅命中触发器20，ledger_state="PRESENT_UNCLEAR"。
期望：可输出台账型命题，但 description 必须写明“需补证、倾向存疑”。

### 示例C：无命中
输入要点：trigger_hits 为空。
期望：{"hypotheses": []}

## 输出示例
{
  "hypotheses": [
    {
      "hypothesis_id": "HYPOTHESIS-001",
      "risk_proposition": "配电箱存在一闸多机及多负载集中控制，可能引发过载与触电事故",
      "risk_level": "HIGH",
      "description": "触发器5显示同一开关控制多设备，触发器9提示线缆连接与受力状态不规范，叠加后可能导致保护失效、导线发热和误触电风险，属于需优先整改的高风险场景。",
      "related_triggers": ["触发器 5", "触发器 9"]
    }
  ]
}
"""


def get_hypothesis_prompt():
    """
    获取临时用电风险命题生成提示词。
    """
    return HYPOTHESIS_GENERATION_PROMPT


def format_trigger_hits_for_prompt(trigger_hits):
    """
    将触发器命中结果格式化为提示词输入格式。
    """
    import json

    formatted_hits = []

    for hit in trigger_hits:
        if hasattr(hit, "to_dict"):
            hit_dict = hit.to_dict()
        elif isinstance(hit, dict):
            hit_dict = hit
        else:
            continue

        formatted_hit = {
            "trigger_id": hit_dict.get("trigger_id"),
            "visibility_tag": hit_dict.get("visibility_tag"),
            "confidence": hit_dict.get("confidence"),
            "hit_reason_summary": hit_dict.get("hit_reason_summary"),
            "evidence_anchors": hit_dict.get("evidence_anchors", []),
        }

        ledger_state = hit_dict.get("ledger_state")
        if ledger_state is None:
            ledger_state = (hit_dict.get("additional_info") or {}).get("ledger_state")
        if ledger_state is not None:
            formatted_hit["ledger_state"] = ledger_state

        formatted_hits.append(formatted_hit)

    return json.dumps({"trigger_hits": formatted_hits}, ensure_ascii=False, indent=2)


def build_complete_prompt_temporary_electricity(trigger_hits):
    """
    构建完整的临时用电命题提示词，包含触发器命中结果。
    """
    prompt = HYPOTHESIS_GENERATION_PROMPT
    input_section = "\n\n## 输入数据\n\n"
    input_section += "以下是触发器命中结果：\n\n"
    input_section += format_trigger_hits_for_prompt(trigger_hits)
    input_section += "\n\n请根据以上触发器命中结果，生成对应的风险命题。"
    return prompt + input_section


# 兼容旧函数名。
build_complete_prompt = build_complete_prompt_temporary_electricity
