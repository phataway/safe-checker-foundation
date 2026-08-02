# -*- coding: utf-8 -*-
"""
小规则加载脚本
将 minor_rules/ 目录下的所有JSON文件加载到 rulepack.sqlite3 数据库
"""
import json
import sqlite3
from pathlib import Path

# 配置
MINOR_RULES_DIR = "minor_rules"
DB_PATH = "RulePack/rulepack.sqlite3"


def load_minor_rules():
    """加载所有小规则到数据库"""

    # 连接数据库（如果不存在会自动创建）
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # ============================================================
    # SQL 指令就写在这里，由 Python 自动执行，不需要你手动输入
    # ============================================================
    # 创建小规则表（如果不存在）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS minor_rules (
            minor_rule_id TEXT PRIMARY KEY,
            major_rule_id TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT,
            judge_boundary TEXT NOT NULL,
            keywords TEXT,
            triggers TEXT,
            disposal_suggestion TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # ============================================================

    # 检查 minor_rules 文件夹是否存在
    if not Path(MINOR_RULES_DIR).exists():
        print(f"❌ 文件夹 '{MINOR_RULES_DIR}' 不存在，请先创建并放入JSON文件。")
        conn.close()
        return

    # 读取所有JSON文件
    json_files = list(Path(MINOR_RULES_DIR).glob('*.json'))
    if not json_files:
        print(f"❌ '{MINOR_RULES_DIR}' 文件夹下没有找到JSON文件。")
        conn.close()
        return

    print(f"📁 找到 {len(json_files)} 个JSON文件")

    total = 0
    for file_path in json_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                major_id = data.get('major_rule_id')
                major_name = data.get('major_rule_name', '')
                minor_rules = data.get('minor_rules', [])

                if not minor_rules:
                    print(f"⚠️  {file_path.name}: 0条")
                    continue

                for rule in minor_rules:
                    # 插入或替换数据
                    cursor.execute('''
                        INSERT OR REPLACE INTO minor_rules (
                            minor_rule_id, major_rule_id, content, source,
                            judge_boundary, keywords, triggers, disposal_suggestion
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        rule.get('minor_rule_id'),
                        major_id,
                        rule.get('content', ''),
                        rule.get('source', ''),
                        json.dumps(rule.get('judge_boundary', {}), ensure_ascii=False),
                        json.dumps(rule.get('keywords', []), ensure_ascii=False),
                        json.dumps(rule.get('triggers', []), ensure_ascii=False),
                        rule.get('disposal_suggestion', '')
                    ))
                    total += 1

                print(f"✅ {file_path.name}: {len(minor_rules)} 条")

        except json.JSONDecodeError as e:
            print(f"❌ {file_path.name}: JSON格式错误 - {e}")
        except Exception as e:
            print(f"❌ {file_path.name}: {e}")

    # 提交并关闭
    conn.commit()
    conn.close()

    print(f"\n🎉 成功加载 {total} 条小规则到数据库！")


if __name__ == "__main__":
    load_minor_rules()