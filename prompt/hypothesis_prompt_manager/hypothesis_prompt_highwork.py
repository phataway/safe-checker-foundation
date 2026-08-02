# -*- coding: utf-8 -*-
"""
高处作业风险命题生成提示词 (Hypothesis Prompt - Work at Height)
用于根据高处作业触发器命中结果生成风险命题，适配 Hypothesis ORM 类
"""

HYPOTHESIS_GENERATION_PROMPT_WORK_AT_HEIGHT = """
你是一位专业的施工现场高处作业安全风险评估专家。请根据输入的触发器命中结果，生成可核验、可执行的风险命题 JSON。

## 任务目标
从触发器证据中归纳高处作业风险命题，明确风险等级与依据，避免重复和无证据推断。

## 执行步骤（按顺序）
1. 读取每个触发器的 trigger_id、confidence、hit_reason_summary、visibility_tag、ledger_state。
2. 优先识别可能导致坠落、重伤、群伤的高风险组合，再识别中低风险问题。
3. 将语义相近的风险合并为单条命题，并在 related_triggers 中列出全部支撑触发器。
4. 对每条命题输出：风险一句话、风险等级、简要依据描述。
5. 若无充足证据支持任何风险，返回空列表。

## 风险等级判定标准
- **HIGH（高风险）**
  - 存在明显坠落高风险、临边/洞口防护缺失、人员高处作业且个体防护显著不足
  - 可能导致严重人身伤害或死亡
  - 典型信号：临边危险站位 + 未见有效挂设；洞口敞开且防护缺失；高处违规攀爬动作
- **MEDIUM（中风险）**
  - 已见部分防护，但存在关键环节不明确或局部缺陷
  - 可能导致一般事故或险情升级
  - 典型信号：防护设施不完整、作业面状态一般、梯子使用不规范但后果可控
- **LOW（低风险）**
  - 主要为管理或提示性问题，短期内不构成立即严重威胁
  - 典型信号：警示标识不足、轻度管理缺口、非关键部位细节欠规范

## 台账三态联动规则（必须遵守）
- 若 trigger_hits 中没有台账类条目（visibility_tag="台账"），不生成任何“需台账核验”类命题。
- 若台账条目 ledger_state="PRESENT_CLEAR"，可生成台账相关命题，并在 description 中注明依据来自可识别台账。
- 若台账条目 ledger_state="PRESENT_UNCLEAR"，可生成台账相关命题，但 description 必须包含：
  - “台账存在但不可核验，需补拍/补证”
  - “最终裁决应倾向存疑”
  - 至少一个补证建议（如补拍审批日期、签字、作业内容、监护记录局部）

## 输入数据说明
输入为 JSON 对象，核心字段如下：
- trigger_hits（数组）
  - trigger_id（字符串）
  - visibility_tag（如 "外观" | "行为" | "台账"）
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
  - **related_triggers**：相关触发器 ID 列表，如 ["触发器 1", "触发器 8"]

## 生成规则
1. **证据优先**：仅基于输入 trigger_hits 生成，不引入未给出的新事实。
2. **去重合并**：同一风险场景只输出一条命题，避免同义重复。
3. **等级一致性**：risk_level 与 description 风险后果一致，不要高低混用。
4. **触发器完整性**：related_triggers 必须覆盖该命题在描述中引用的触发器。
5. **空结果合法**：无有效风险时输出 {"hypotheses": []}。

## Few-shot 示例
### 示例A：临边作业且未见有效挂设（高风险）
输入要点：命中“高处场景”“危险站位”“疑似未挂设”。
期望：输出1条 HIGH 命题，related_triggers 覆盖上述触发器，描述坠落后果与证据链。

### 示例B：洞口防护不足（高风险或中高风险）
输入要点：命中“洞口防护缺失迹象”与“高差环境”。
期望：输出1条命题，等级不低于 MEDIUM，若缺失明显可判 HIGH，强调洞口敞开与防护缺失证据。

### 示例C：台账存在但不可核验
输入要点：仅命中台账类且 ledger_state="PRESENT_UNCLEAR"。
期望：可输出台账型命题，但 description 必须写明“需补证、倾向存疑”。

### 示例D：无命中
输入要点：trigger_hits 为空。
期望：{"hypotheses": []}

## 输出示例
{
  "hypotheses": [
    {
      "hypothesis_id": "HYPOTHESIS-001",
      "risk_proposition": "人员在高处临边作业且未见有效安全带挂设，存在高处坠落致重伤风险",
      "risk_level": "HIGH",
      "description": "触发器1显示现场存在明显高处作业场景，触发器9提示人员站位接近临边，触发器8未见有效挂点连接证据。多项证据共同指向坠落防护链条不完整，若失足可能造成严重人身伤害，需优先整改并补充挂设可核验证据。",
      "related_triggers": ["触发器 1", "触发器 8", "触发器 9"]
    }
  ]
}
"""


def get_hypothesis_prompt_work_at_height():
    """
    获取高处作业风险命题生成提示词的函数
    """
    return HYPOTHESIS_GENERATION_PROMPT_WORK_AT_HEIGHT


def format_trigger_hits_for_prompt(trigger_hits):
    """
    将触发器命中结果格式化为提示词输入格式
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


def build_complete_prompt_work_at_height(trigger_hits):
    """
    构建完整的高处作业命题提示词，包含触发器命中结果
    """
    prompt = HYPOTHESIS_GENERATION_PROMPT_WORK_AT_HEIGHT
    input_section = "\n\n## 输入数据\n\n"
    input_section += "以下是触发器命中结果：\n\n"
    input_section += format_trigger_hits_for_prompt(trigger_hits)
    input_section += "\n\n请根据以上触发器命中结果，生成对应的高处作业风险命题。"
    return prompt + input_section
