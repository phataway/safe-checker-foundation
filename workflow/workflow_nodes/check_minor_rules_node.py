# -*- coding: utf-8 -*-
"""
小规则检查节点
在大规则裁决完成后，对关联的小规则进行逐条检查
"""
import json
import logging
import re
import sqlite3
from typing import List, Dict, Any

from models.chat_state import ChatState
from vlm import get_vlm_client

logger = logging.getLogger(__name__)


def get_minor_rules_by_major_id(major_rule_id: str) -> List[Dict[str, Any]]:
    """从数据库获取大规则关联的小规则"""
    try:
        conn = sqlite3.connect('RulePack/rulepack.sqlite3')
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT minor_rule_id, content, source, judge_boundary, 
                   keywords, triggers, disposal_suggestion
            FROM minor_rules
            WHERE major_rule_id = ?
        ''', (major_rule_id,))
        results = []
        for row in cursor.fetchall():
            rule = dict(row)
            rule['judge_boundary'] = json.loads(rule['judge_boundary'])
            results.append(rule)
        conn.close()
        return results
    except Exception as e:
        logger.error(f"获取小规则失败: {e}")
        return []


def build_minor_rule_prompt(minor_rule: Dict) -> str:
    """构建小规则检查Prompt"""
    boundary = minor_rule.get('judge_boundary', {})
    return f"""
你是一位专业的建筑施工安全检查专家。请根据图片证据，判断以下小规则是否满足。

小规则内容：{minor_rule.get('content')}
来源规范：{minor_rule.get('source', '')}

合规标准：{boundary.get('compliant', '未定义')}
违规标准：{boundary.get('non_compliant', '未定义')}
存疑标准：{boundary.get('doubtful', '未定义')}

请输出JSON格式：
{{
    "verdict": "COMPLIANT" 或 "NON_COMPLIANT" 或 "DOUBTFUL",
    "reason": "判断理由",
    "confidence": 0.0-1.0
}}
"""


def parse_vlm_response(response: str) -> Dict:
    """解析VLM对小规则的响应"""
    try:
        match = re.search(r'\{[\s\S]*\}', response)
        return json.loads(match.group(0)) if match else {"verdict": "DOUBTFUL", "reason": "解析失败"}
    except:
        return {"verdict": "DOUBTFUL", "reason": "解析失败"}


def check_single_minor_rule(minor_rule: Dict, vlm_client, image_data, image_path) -> Dict:
    """检查单条小规则"""
    try:
        prompt = build_minor_rule_prompt(minor_rule)
        response = vlm_client.call_model(
            prompt=prompt,
            image_data=image_data,
            image_url=image_path if not image_data else None,
            temperature=0.0,
        )
        parsed = parse_vlm_response(response)
        return {
            'minor_rule_id': minor_rule['minor_rule_id'],
            'content': minor_rule['content'],
            'verdict': parsed.get('verdict', 'DOUBTFUL'),
            'reason': parsed.get('reason', ''),
            'confidence': parsed.get('confidence', 0.0),
        }
    except Exception as e:
        logger.error(f"检查小规则 {minor_rule.get('minor_rule_id')} 失败: {e}")
        return {
            'minor_rule_id': minor_rule.get('minor_rule_id'),
            'content': minor_rule.get('content', ''),
            'verdict': 'DOUBTFUL',
            'reason': f"检查失败: {str(e)}",
            'confidence': 0.0,
        }


def check_minor_rules_node(state: ChatState) -> ChatState:
    """
    检查小规则节点
    对大规则裁决结果中合规或存疑的条目，进一步检查其下属小规则
    """
    try:
        logger.info("=== 进入小规则检查节点 ===")

        check_results = state.check_results
        if not check_results:
            logger.warning("无检查结果，跳过小规则检查")
            return state

        vlm_client = get_vlm_client()
        image_data = state.frame_image_data
        image_path = state.frame_image_path

        for result in check_results:
            major_rule_id = result.get('rulepack_id')
            judge_result = result.get('judge_result')

            # 只有合规或存疑时才检查小规则（违规的直接跳过）
            if judge_result == 'NON_COMPLIANT':
                logger.info(f"大规则 {major_rule_id} 已判定违规，跳过小规则检查")
                continue

            # 获取小规则
            minor_rules = get_minor_rules_by_major_id(major_rule_id)
            if not minor_rules:
                logger.info(f"大规则 {major_rule_id} 无关联小规则")
                continue

            logger.info(f"大规则 {major_rule_id} 关联 {len(minor_rules)} 条小规则")

            # 逐条检查小规则
            minor_results = []
            for minor_rule in minor_rules:
                minor_result = check_single_minor_rule(
                    minor_rule,
                    vlm_client,
                    image_data,
                    image_path
                )
                minor_results.append(minor_result)

            # 把小规则检查结果存入metadata
            if 'metadata' not in result:
                result['metadata'] = {}
            result['metadata']['minor_rules'] = minor_results

            # 如果所有小规则都合规，且大规则是DOUBTFUL，提升为COMPLIANT
            if judge_result == 'DOUBTFUL':
                all_compliant = all(r['verdict'] == 'COMPLIANT' for r in minor_results)
                if all_compliant and minor_results:
                    result['judge_result'] = 'COMPLIANT'
                    logger.info(f"小规则全部合规，大规则 {major_rule_id} 从DOUBTFUL提升为COMPLIANT")

        return state

    except Exception as e:
        logger.error(f"小规则检查节点出错: {e}")
        state.error = str(e)
        return state