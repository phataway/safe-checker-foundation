import json
import sqlite3
import os

# 切换到 RulePack 目录
os.chdir('RulePack')

# 连接数据库
conn = sqlite3.connect('rulepack.sqlite3')
cursor = conn.cursor()

# 创建表
cursor.execute('''
CREATE TABLE IF NOT EXISTS rulepacks (
    rulepack_id TEXT PRIMARY KEY,
    spec_code TEXT,
    spec_clause TEXT,
    spec_name TEXT,
    clause_text TEXT,
    judge_dimension TEXT,
    judge_boundary TEXT,
    keywords TEXT,
    similar_words TEXT,
    triggers TEXT,
    disposal_suggestion TEXT
)
''')

# 读取 JSON
with open('jgj59_kengjigongcheng_rulepack_triggers_dump.json', 'r', encoding='utf-8') as f:
    rules = json.load(f)

print(f'读取到 {len(rules)} 条规则')

count = 0
for rule in rules:
    cursor.execute('SELECT 1 FROM rulepacks WHERE rulepack_id = ?', (rule['rulepack_id'],))
    if cursor.fetchone():
        print(f'跳过已存在: {rule["rulepack_id"]}')
        continue

    cursor.execute('''
        INSERT INTO rulepacks (
            rulepack_id, spec_code, spec_clause, spec_name,
            clause_text, judge_dimension, judge_boundary,
            keywords, similar_words, triggers, disposal_suggestion
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        rule['rulepack_id'],
        rule['spec_code'],
        rule['spec_clause'],
        rule['spec_name'],
        rule['clause_text'],
        rule['judge_dimension'],
        json.dumps(rule['judge_boundary'], ensure_ascii=False),
        json.dumps(rule.get('keywords', []), ensure_ascii=False),
        json.dumps(rule.get('similar_words', []), ensure_ascii=False),
        json.dumps(rule.get('triggers', []), ensure_ascii=False),
        rule.get('disposal_suggestion', '')
    ))
    count += 1
    print(f'添加成功: {rule["rulepack_id"]}')

conn.commit()
conn.close()
print(f'\n✅ 共加载 {count} 条新规则')