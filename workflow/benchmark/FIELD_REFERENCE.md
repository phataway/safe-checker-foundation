# Benchmark 字段对照说明

## 1. Sample 顶层字段

| 字段                      | 是否必填               | 作用                                    | 在 benchmark 中怎么用                                        |
| ------------------------- | ---------------------- | --------------------------------------- | ------------------------------------------------------------ |
| `sample_id`               | 是                     | 样本唯一 ID                             | 贯穿 loader、runner、artifact，作为主键                      |
| `split`                   | 是                     | 数据切分名，如 `train/dev/test`         | 写入 `run_metadata.json`，用于统计不同 split                 |
| `image_path`              | 是                     | 图片路径，可相对 JSONL 文件目录         | runner 会把它传给工作流做实际推理                            |
| `query`                   | 是                     | 给工作流的查询语句                      | 影响 L0-L6 执行输入                                          |
| `slice_tags`              | 否，但强烈建议         | 样本切片标签，如 `clean/blur/occlusion` | B4 按切片统计 `Delta Macro-F1` 和 `Uncertain Reasonableness` |
| `pair_id`                 | 否                     | 整改配对 ID                             | B3 用来把 before/after 样本配成一组                          |
| `pair_stage`              | 否                     | `before` 或 `after`                     | B3 计算 `RMR/RRR/Rule Set Churn` 时必需                      |
| `evidence_sufficiency`    | 否                     | `sufficient` 或 `insufficient`          | B4 用它评估 `Uncertain` 是否触发得合理                       |
| `benchmark_hypotheses`    | strict-scope 时必填    | benchmark 人工控题的命题列表            | runner 会用它覆盖 L2 自动检索结果                            |
| `gold_rule_adjudications` | 是                     | 每个 rulepack 的 gold 标签              | B1/B3/B4 的核心真值来源                                      |
| `gold_evidence_points`    | 否，但做 B2 时强烈建议 | 每个 rulepack 的 gold 证据点            | B2 用它算 citation/evidence 指标                             |

## 2. Sample 扩展字段

除了上面这些固定字段，其他顶层键都会被 loader 收进 `sample.metadata`。

样例里放了这些扩展示例：

- `frame_description`
- `source_camera_id`
- `collection_batch`
- `annotation_owner`
- `business_scene`
- `expected_use`
- `tags`

这些字段不会影响 loader 校验，但会被 runner 保留下来，可用于调试、筛选和后续分析。

## 3. `benchmark_hypotheses[]` 字段

| 字段                     | 是否必填 | 作用                                   |
| ------------------------ | -------- | -------------------------------------- |
| `hypothesis_id`          | 是       | 命题唯一 ID                            |
| `risk_proposition`       | 是       | 对风险命题的自然语言描述               |
| `candidate_rulepack_ids` | 是       | 该命题允许进入后续评估的 rulepack 列表 |

其他键都会进 `hypothesis.metadata`。样例里故意加了：

- `description`
- `business_priority`
- `why_in_scope`
- `expected_observable`
- `notes`

理解方式：

- `risk_proposition` 是“这条命题在说什么”
- `candidate_rulepack_ids` 是“允许评哪些条款”
- 其他 metadata 是“给人工和调试看的补充背景”

## 4. `gold_rule_adjudications[]` 字段

| 字段                       | 是否必填 | 作用                                                 |
| -------------------------- | -------- | ---------------------------------------------------- |
| `rulepack_id`              | 是       | 对应哪条 rulepack                                    |
| `gold_verdict`             | 是       | `Violation / Pass / Uncertain` 三分类真值            |
| `should_trigger_uncertain` | 是       | 该条款在当前样本下是否应该走 `Uncertain`             |
| `rule_type`                | 否       | 规则类型标签，如 `appearance / ledger / readability` |
| `is_ledger_rule`           | 否       | 是否台账类规则，影响 Dual-Risk 分析                  |

其他键都会进 `gold_rule_adjudication.metadata`。样例里加了：

- `adjudication_reason`
- `adjudicator`
- `review_round`

理解方式：

- `gold_verdict` 是最核心的监督信号
- `should_trigger_uncertain` 更偏“为什么这里该存疑”的解释信号
- `is_ledger_rule` 主要服务 B3 里的 `risk_all` 和 `risk_wo_ledger`

## 5. `gold_evidence_points[]` 字段

| 字段          | 是否必填                        | 作用                                           |
| ------------- | ------------------------------- | ---------------------------------------------- |
| `rulepack_id` | 是                              | 这条证据对应哪个 rulepack                      |
| `match_keys`  | `match_keys` 与 `bbox` 至少一个 | 文本匹配关键词，用于 citation 文本命中         |
| `bbox`        | `match_keys` 与 `bbox` 至少一个 | 标准框，用于 IoU / `mAP@0.5`                   |
| `frame_id`    | 否                              | 证据所在帧 ID，视频场景更有用                  |
| `importance`  | 否                              | `core` 或 `supporting`，用于高价值引用率等诊断 |

其他键都会进 `gold_evidence_point.metadata`。样例里加了：

- `evidence_kind`
- `note`

理解方式：

- `match_keys` 偏文本对齐
- `bbox` 偏视觉定位对齐
- `importance=core` 更适合表示“直接支撑裁决的关键证据”

