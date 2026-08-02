from typing import Any, Dict, List, Optional
import logging
import os
from datetime import datetime

from llm.llm_client import get_llm_client
from models.chat_state import ChatState
from prompt.check_prompt_manager import L7_PROMPT_BY_WORK_TYPE

logger = logging.getLogger(__name__)
DEFAULT_WORK_TYPE = "TEMPORARY_ELECTRICITY"


def critic_node(state: ChatState) -> ChatState:
    """
    批评反思节点

    输入：
    - 结构化的query
    - L6的最终报告
    - 相应的rulepack

    功能：
    - 调用LLM分析不合理之处
    - 要求给出更改建议
    - 要求给出rulepack更新建议

    输出：
    - 生成MD文件并保存到本地路径
    """
    try:
        logger.info("=== 进入批评反思节点 ===")

        # 获取输入参数
        structured_query = state.new_query
        final_report = state.final_report
        work_type = (structured_query.work_type if structured_query else None) or DEFAULT_WORK_TYPE

        if not structured_query:
            logger.warning("未找到结构化query")
            state.error = "未找到结构化query"
            return state

        if not final_report:
            logger.warning("未找到L6最终报告")
            state.error = "未找到L6最终报告"
            return state

        # 从hypotheses中提取RulePack信息
        rulepacks = []
        seen_rulepack_ids = set()

        if state.hypotheses:
            for hyp in state.hypotheses:
                # 获取假设关联的规则包
                hyp_rulepacks = hyp.get_rulepacks_info()
                if hyp_rulepacks:
                    for rulepack in hyp_rulepacks:
                        rulepack_id = rulepack.get("rulepack_id")
                        if rulepack_id and rulepack_id not in seen_rulepack_ids:
                            rulepacks.append(rulepack)
                            seen_rulepack_ids.add(rulepack_id)

        if not rulepacks:
            logger.warning("未找到rulepack")
            state.error = "未找到rulepack"
            return state

        # 调用VLM分析
        analysis_result = analyze_with_llm(
            final_report, rulepacks, work_type, state.frame_image_data
        )

        # 生成MD文件
        md_content = generate_md_report(structured_query, final_report, analysis_result)

        # 保存MD文件
        save_path = save_md_file(md_content)

        # 更新状态
        state.critic_report_path = save_path
        logger.info(f"批评家报告已保存到: {save_path}")

    except Exception as e:
        logger.error(f"批评家节点执行失败: {str(e)}")
        state.error = f"批评家节点执行失败: {str(e)}"

    return state


def analyze_with_llm(
    final_report: Dict[str, Any],
    rulepacks: List[Dict[str, Any]],
    work_type: str,
    frame_image_data: Optional[str] = None,
) -> Dict[str, Any]:
    """
    调用LLM进行分析
    """
    llm_client = get_llm_client()

    # 构建prompt
    prompt = build_critic_prompt(final_report, rulepacks, work_type)

    # 调用LLM
    response = llm_client.call_model(prompt=prompt, temperature=0.7, max_tokens=8000)

    # 解析结果
    return parse_llm_response(response)


def build_critic_prompt(
    final_report: Dict[str, Any], rulepacks: List[Dict[str, Any]], work_type: str
) -> str:
    """
    构建批评家分析的prompt
    """
    import json

    # 将final_report转换为JSON字符串
    report_json = json.dumps(final_report, ensure_ascii=False, indent=2)

    prompt_factory = L7_PROMPT_BY_WORK_TYPE.get(work_type) or L7_PROMPT_BY_WORK_TYPE.get(
        DEFAULT_WORK_TYPE
    )
    prompt = prompt_factory().replace("{report_json}", report_json)

    rulepacks_json = json.dumps(rulepacks, ensure_ascii=False, indent=2)
    if "{rulepacks}" in prompt:
        prompt = prompt.replace("{rulepacks}", rulepacks_json)

    # 在prompt末尾添加rulepack信息
    rulepacks_str = "\n【额外信息：Rulepacks】\n"
    for i, rulepack in enumerate(rulepacks):
        rulepacks_str += f"- Rulepack {i+1}: {rulepack.get('rulepack_id', 'N/A')}\n"
        rulepacks_str += f"  规范: {rulepack.get('spec_name', 'N/A')} {rulepack.get('spec_clause', 'N/A')}\n"
        rulepacks_str += f"  条款内容: {rulepack.get('clause_text', 'N/A')}\n"
        rulepacks_str += f"  判断维度: {rulepack.get('judge_dimension', 'N/A')}\n"
        if "judge_boundary" in rulepack:
            judge_boundary = rulepack["judge_boundary"]
            rulepacks_str += (
                f"  违规边界: {judge_boundary.get('non_compliant', 'N/A')}\n"
            )
            rulepacks_str += f"  合规边界: {judge_boundary.get('compliant', 'N/A')}\n"
            rulepacks_str += f"  存疑边界: {judge_boundary.get('doubtful', 'N/A')}\n"
    prompt += rulepacks_str

    return prompt


def parse_llm_response(response: str) -> Dict[str, Any]:
    """
    解析LLM响应
    """
    import json

    try:
        # 尝试解析JSON响应
        parsed_response = json.loads(response)
        return {"analysis": response, "parsed_json": parsed_response}
    except json.JSONDecodeError:
        # 如果解析失败，返回原始响应
        logger.warning("LLM响应不是有效的JSON格式")
        return {"analysis": response}


def generate_md_report(
    structured_query: Dict[str, Any],
    final_report: Dict[str, Any],
    analysis_result: Dict[str, Any],
) -> str:
    """
    生成MD报告内容
    """
    import json

    # 生成报告头部
    header = f"# 安全检查批评家报告\n"
    header += f"生成时间: {datetime.now().isoformat()}\n\n"

    # 添加输入信息摘要
    input_summary = "## 输入信息摘要\n\n"
    input_summary += "### 结构化查询\n"
    input_summary += f"{str(structured_query)}\n\n"

    input_summary += "### L6最终报告摘要\n"
    input_summary += f"- 最终结果: {final_report.get('final_result', 'N/A')}\n"
    input_summary += f"- 优先级: {final_report.get('priority_level', 'N/A')}\n"
    input_summary += (
        f"- 不合规数量: {len(final_report.get('non_compliant_list', []))}\n"
    )
    input_summary += f"- 存疑数量: {len(final_report.get('doubtful_list', []))}\n\n"

    # 添加分析结果
    analysis_content = "## 分析结果\n\n"

    # 检查是否有解析后的JSON
    if "parsed_json" in analysis_result:
        parsed_json = analysis_result["parsed_json"]

        # 添加审计摘要
        if "audit_summary" in parsed_json:
            analysis_content += f"### 审计摘要\n"
            analysis_content += f"{parsed_json['audit_summary']}\n\n"

        # 添加不合理之处
        if "unreasonable_points" in parsed_json:
            analysis_content += f"### 不合理之处\n"
            for point in parsed_json["unreasonable_points"]:
                analysis_content += f"- **ID**: {point.get('id', 'N/A')}\n"
                analysis_content += f"  **严重程度**: {point.get('severity', 'N/A')}\n"
                analysis_content += f"  **类别**: {point.get('category', 'N/A')}\n"
                analysis_content += f"  **位置**: {point.get('where', 'N/A')}\n"
                analysis_content += f"  **描述**: {point.get('description', 'N/A')}\n"
                analysis_content += (
                    f"  **原因**: {point.get('why_unreasonable', 'N/A')}\n"
                )
                analysis_content += f"  **影响**: {point.get('impact', 'N/A')}\n"
                analysis_content += (
                    f"  **需要补证**: {point.get('needs_more_evidence', False)}\n"
                )
                analysis_content += (
                    f"  **建议修复**: {point.get('recommended_fix', 'N/A')}\n\n"
                )

        # 添加RulePack更新建议
        if "rulepack_change_suggestions" in parsed_json:
            analysis_content += f"### RulePack更新建议\n"
            for suggestion in parsed_json["rulepack_change_suggestions"]:
                analysis_content += (
                    f"- **建议ID**: {suggestion.get('suggestion_id', 'N/A')}\n"
                )
                analysis_content += f"  **操作**: {suggestion.get('action', 'N/A')}\n"
                analysis_content += f"  **目标RulePack**: {suggestion.get('target_rulepack_id', 'N/A')}\n"
                analysis_content += (
                    f"  **问题陈述**: {suggestion.get('problem_statement', 'N/A')}\n"
                )
                analysis_content += f"  **建议更改**: {json.dumps(suggestion.get('proposed_change', {}), ensure_ascii=False, indent=4)}\n"
                analysis_content += (
                    f"  **理由**: {suggestion.get('rationale', 'N/A')}\n"
                )
                analysis_content += (
                    f"  **预期影响**: {suggestion.get('expected_effect', 'N/A')}\n\n"
                )
    else:
        # 如果没有解析后的JSON，使用原始分析结果
        analysis_content += analysis_result.get("analysis", "无分析结果")

    # 组合所有内容
    return header + input_summary + analysis_content


def save_md_file(md_content: str) -> str:
    """
    保存MD文件到本地路径
    """
    # 创建保存目录
    save_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "../reports/critic"
    )
    os.makedirs(save_dir, exist_ok=True)

    # 生成文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_name = f"critic_report_{timestamp}.md"
    save_path = os.path.join(save_dir, file_name)

    # 保存文件
    with open(save_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    logger.info(f"MD文件已保存到: {save_path}")
    return save_path
