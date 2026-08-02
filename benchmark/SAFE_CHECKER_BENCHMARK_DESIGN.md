# Safe Checker Benchmark 设计方案（V2）

## 1. 背景与目标

当前系统已具备较完整的结构化输出能力（`check_results`、`final_report`、`rule_adjudications`），但评测仍偏向“单次可用性验证”。为了支持持续迭代（模型、提示词、规则包、流程策略），需要建立一套可复现、可对比、可门禁的基准评测体系。

本方案目标：

- 建立面向 `L5/L6` 的分层评测标准。
- 参考通用 benchmark 设计思想（分类、grounding、一致性、鲁棒性、系统可用性）。
- 支持发布门禁（release gating）与回归分析（regression tracking）。
- 从“单次识别能力评估”升级为“整改闭环健康度评估”，重点关注整改方向是否正确。

## 2. 评测对象与范围

评测对象按流水线分层：

- `L5`：规则级裁决（Violation/Pass/Uncertain）。
- `L6`：报告聚合与一致性（final_result、statistics、priority、建议）。

## 3. 设计原则

- 分任务评测：避免单一总分掩盖问题。
- 主指标 + 护栏指标：既看效果，也看可用性与安全性。
- Uncertain 一等公民：将“可拒答/存疑”纳入核心指标，不以强行判定换高准确率。
- 固定评测版本：数据、脚本、规则版本可追溯。
- 可解释失败：每次评测输出高风险失败样本与归因标签。
- 前后可比优先：整改评测必须先保证评估范围稳定，再比较风险变化。
- 双口径并行：同时统计主风险（剔除台账类存疑）与全量风险（含全部存疑），避免单口径失真。

## 4. Benchmark 套件设计（SafeChecker-Bench v2）

### B1. Rule Adjudication（规则级三分类）

任务：对每条 rulepack 的裁决进行三分类评估。

标签空间：

- `Violation`
- `Pass`
- `Uncertain`

核心指标：

- `Macro-F1`（三分类）
- `Violation Recall`（高风险漏报敏感）
- `Balanced Accuracy`

### B2. Evidence Grounding（证据可追溯性）

任务：评估裁决是否有可核验证据支撑（引用完整、定位合理、与条款相关）。

核心指标：

- `Citation Coverage`：有引用裁决占比。
- `Evidence Precision / Recall`：与人工证据点重合度。
- （可选）`mAP@0.5`：若有标准框标注。

### B3. Report Consistency（报告一致性）

任务：验证 `L6` 结果聚合逻辑与结构完整性。

核心指标：

- `Final Result Consistency`：`final_result` 与 rule 明细一致率。
- `Statistics Reconciliation`：`result_statistics` 对账正确率。
- `List Integrity`：`non_compliant_list/doubtful_list` 去重与完整率。
- `RMR (Rectification Monotonicity Rate)`：before/after 配对样本中，整改后风险不高于整改前的比例。
- `Rule Set Churn Rate`：before/after 配对样本中条款集合变更强度（评估范围漂移程度）。
- `Dual-Risk Delta`：并行输出 `risk_all` 与 `risk_wo_ledger` 的前后变化，识别台账类存疑放大效应。

### B4. Robustness/OOD（鲁棒性）

任务：评估在图像质量下降或场景分布偏移时的性能稳定性。

切片维度：

- 模糊/反光/遮挡/低照/远景/斜视角。
- 新设备类型、新工区、新施工阶段。

核心指标：

- `Delta Macro-F1`（相对基线降幅）。
- `Uncertain Reasonableness`（不确定时是否合理触发存疑，而非误判 Pass）。

### B5. Reliability/Operations（系统可用性）（先不测）

任务：评估端到端运行稳定性与故障兜底能力。

核心指标：

- `E2E Success Rate`（L5/L6 端到端）。
- `P50/P95 Latency`。
- `Fallback Completeness`（失败时报告兜底完整度）。
- `Cost per Sample`（可选）。

### 补充：B2/B3 诊断性指标（建议纳入）

- `High-Value Citation Rate`：被引用证据中“直接支撑裁决核心点”的占比。
- `Citation Redundancy Index`：单规则证据引用冗余度（用于抑制“整包证据全挂”）。
- `Scope Drift Impact`：条款集合变化与风险变化的相关性（用于识别口径漂移主导回归）。

## 5. 指标权重与门禁策略

建议总分（100 分）：

- B1: 35
- B2: 25
- B3: 20
- B4: 10
- B5: 10

发布硬门槛（任一不满足即阻断）：

- `Violation Recall >= 0.90`
- `B3 Final Result Consistency = 1.00`
- `RMR >= 0.90`（仅在存在 before/after 配对样本的 benchmark 批次启用）
- `E2E Success Rate >= 0.97`

## 5.1 门禁分层策略

- `硬门禁（阻断发布）`：`Violation Recall`、`Final Result Consistency`、`RMR`、`E2E Success Rate`
- `软告警（不阻断但必须复盘）`：`Rule Set Churn Rate`、`RRR`、`Citation Redundancy Index`、`台账类存疑占比`
- `解释要求`：当硬门禁通过但软告警异常时，必须输出归因报告（范围变更/新增违规/新增存疑分解）

## 5.2 指标完整阐释（定义、计算、解释、风险、阈值建议）

本节统一约定：

- `N`：样本总数（或条目总数，按指标定义确定）。
- `TP/FP/FN/TN`：相对某一类别的一对多统计。
- 多分类采用 one-vs-rest 计算每类指标后再聚合。
- 除特别说明外，结果区间均为 `[0, 1]`，越大越好。

### A. B1 规则级三分类指标

#### 1) `Macro-F1`

- **定义**：对 `Violation/Pass/Uncertain` 三个类别分别计算 F1，再做算术平均。
- **计算**：
  - 每类 `F1_c = 2 * Precision_c * Recall_c / (Precision_c + Recall_c)`。
  - `Macro-F1 = (F1_Violation + F1_Pass + F1_Uncertain) / 3`。
- **解释**：平等看待三类，不会被多数类（通常是 Uncertain 或 Pass）“冲高”。
- **风险**：
  - 样本极不均衡时，某一小类轻微波动会显著影响总分。
  - 如果业务更重视 `Violation`，仅看 Macro-F1 可能掩盖高风险漏报。
- **阈值建议**：首版基线建议 `>= 0.75`，成熟阶段可提升至 `>= 0.82`。
- **配套观察**：必须同时看 `Violation Recall` 与混淆矩阵。

#### 2) `Violation Recall`

- **定义**：所有真实违规中，被系统识别为 `Violation` 的比例。
- **计算**：`Recall_Violation = TP_V / (TP_V + FN_V)`。
- **解释**：最关键安全指标，直接对应“漏报风险”。
- **风险**：
  - 提高 Recall 常伴随更多误报（Precision 降低）。
  - 若系统倾向把不确定都打成 Violation，Recall 高但业务负担会变重。
- **阈值建议**：硬门槛 `>= 0.90`（当前已设）。
- **配套观察**：同时约束 `Violation Precision`（建议监控项，非硬门槛）。

#### 3) `Balanced Accuracy`

- **定义**：三类 Recall 的平均值。
- **计算**：`(Recall_V + Recall_P + Recall_U) / 3`。
- **解释**：衡量模型在三类上的整体“覆盖均衡性”。
- **风险**：
  - 与 Macro-F1有信息重叠，但对 Precision 不敏感。
  - 不能单独反映误报成本。
- **阈值建议**：`>= 0.78`（可作为回归告警线）。

### B. B2 证据追溯指标

#### 4) `Citation Coverage`

- **定义**：所有需要给出依据的裁决中，含有效 `citation` 的占比。
- **计算**：`Coverage = #有引用裁决 / #需引用裁决`。
- **解释**：衡量“可追溯性底线”，是审计可复现的第一关。
- **风险**：
  - 只看“有无引用”会产生“空洞引用”（有 ID 但无有效内容）。
  - 容易被模板化填充“刷高”。
- **阈值建议**：首版 `>= 0.95`。
- **配套观察**：结合 `Evidence Precision/Recall` 校验引用质量。

#### 5) `Evidence Precision`

- **定义**：系统给出的证据点中，真正与金标证据相关的比例。
- **计算**：`Precision_E = #命中金标证据点 / #系统给出证据点`。
- **解释**：衡量“证据是否乱引、错引”。
- **风险**：
  - 标注粒度不一致会导致 Precision 人为偏低。
  - 条款本身允许多证据路径时，金标可能不完备。
- **阈值建议**：首版 `>= 0.70`，逐步提升到 `>= 0.80`。

#### 6) `Evidence Recall`

- **定义**：金标关键证据点中，被系统覆盖到的比例。
- **计算**：`Recall_E = #命中金标证据点 / #金标证据点总数`。
- **解释**：衡量“关键证据是否遗漏”。
- **风险**：
  - 追求 Recall 可能导致证据冗余，降低 Precision。
  - 难样本（遮挡/低清）天然上限较低，需按切片看。
- **阈值建议**：首版 `>= 0.70`。

#### 7) （可选）`mAP@0.5`

- **定义**：若有框标注，评估证据定位框在 IoU>=0.5 下的平均精度。
- **计算**：按目标检测标准 mAP 流程。
- **解释**：适合评估“空间定位质量”。
- **风险**：
  - 对标注质量极度敏感。
  - 与文本证据任务耦合度有限，不应强制全量使用。
- **阈值建议**：仅在具备稳定框标注后启用。

### C. B3 报告一致性指标

#### 8) `Final Result Consistency`

- **定义**：`final_result` 是否与 `rule_adjudications` 逻辑一致。
- **计算**：
  - 依据预设规则重算期望结果 `expected_final_result`。
  - `Consistency = #一致样本 / #总样本`。
- **解释**：检验 L6 汇总逻辑正确性，是结构化报告可信性的硬底线。
- **风险**：
  - 一旦小概率错误出现，会直接影响上线可信度。
- **阈值建议**：硬门槛 `= 1.00`。

#### 9) `Statistics Reconciliation`

- **定义**：`result_statistics` 与规则明细计数是否逐字段一致。
- **计算**：
  - 对每个样本重算 `{compliant, non_compliant, doubtful, total}`。
  - 按字段全匹配计为通过。
  - `Reconciliation = #通过样本 / #总样本`。
- **解释**：防止“摘要和正文打架”。
- **风险**：
  - 去重策略变化可能引入边界差异，需固定口径。
- **阈值建议**：建议 `>= 0.995`，长期目标 `= 1.00`。

#### 10) `List Integrity`

- **定义**：`non_compliant_list`、`doubtful_list` 的完整性与去重正确性。
- **计算**（建议拆三项并汇总）：
  - `Duplicate-Free Rate`：无重复比例。
  - `Membership Precision`：列表成员确属该类别比例。
  - `Membership Recall`：应入列表成员被纳入比例。
- **解释**：用于验证列表是否“既不漏也不错也不重”。
- **风险**：
  - rulepack_id 标准化不一致会造成伪错（大小写、前后缀）。
- **阈值建议**：`Duplicate-Free Rate = 1.00`；其余 `>= 0.98`。

#### 11) `RMR (Rectification Monotonicity Rate)`

- **定义**：在可配对的 `before_inspection` / `after_inspection` 样本中，整改后总体风险不高于整改前的比例。
- **计算**：
  - 对每个配对样本定义 `risk = non_compliant + doubtful`（可按业务改为加权风险）。
  - 若 `risk_after <= risk_before` 记为单调通过。
  - `RMR = #单调通过配对数 / #总配对数`。
- **解释**：直接衡量“整改是否朝正确方向变化”，是现场闭环效果的核心指标。
- **风险**：
  - 配对质量不一致（拍摄角度、覆盖范围变化）会导致伪回归。
  - 新增规则触发可能提高条目数，需结合 `risk` 定义做统一口径。
- **阈值建议**：首版建议 `>= 0.85`，稳定后提升为门槛 `>= 0.90`。
- **配套观察**：建议同时输出 `RRR (Rectification Regression Rate)` 作为告警项，即 `risk_after > risk_before` 的比例。

#### 11.1) `Rule Set Churn Rate`

- **定义**：before/after 配对样本中，条款集合变化强度（评估范围漂移程度）。
- **计算**：`Churn = 1 - Jaccard(rule_set_before, rule_set_after)`，批次取均值或P95。
- **解释**：用于判断“是否在同一套题上比较整改效果”。
- **风险**：场景覆盖变化会带来合理漂移，需结合图像可观测性切片共同解释。
- **阈值建议**：先设告警线（如均值 `<= 0.25`），逐步收紧。

#### 11.2) `Dual-Risk Delta`

- **定义**：同时输出两种口径的整改前后风险变化：
  - `risk_all = non_compliant + doubtful`
  - `risk_wo_ledger = non_compliant + doubtful_non_ledger`
- **解释**：区分“真实安全风险变化”与“台账类存疑膨胀”。
- **阈值建议**：两口径需同时满足单调性目标；若 `risk_all` 变差但 `risk_wo_ledger` 改善，标记为“台账主导回归”。

### D. B4 鲁棒性指标

#### 12) `Delta Macro-F1`

- **定义**：相对干净基线集，在扰动/OOD 切片上的 Macro-F1 降幅。
- **计算**：
  - `Delta = MacroF1_slice - MacroF1_clean`（通常为负值）。
  - 常用绝对降幅：`Drop = MacroF1_clean - MacroF1_slice`。
- **解释**：衡量模型抗干扰能力和域外泛化能力。
- **风险**：
  - 若切片样本量太小，波动很大，结论不稳。
- **阈值建议**：关键切片 `Drop <= 0.10`；高难切片 `<= 0.15`。

#### 13) `Uncertain Reasonableness`

- **定义**：在证据不足场景中，是否“正确触发 Uncertain”；在证据充分场景中，是否“避免滥用 Uncertain”。
- **计算**（建议分两项）：
  - `UR_shortage = #证据不足且判Uncertain / #证据不足样本`
  - `UR_sufficient = #证据充分且非Uncertain / #证据充分样本`
  - 可加权汇总为一个总分。
- **解释**：平衡“过度保守”和“冒进误判”。
- **风险**：
  - 对“证据是否充分”的金标定义要求很高。
- **阈值建议**：两项均建议 `>= 0.85`。

### E. B5 系统可用性指标

#### 14) `E2E Success Rate`

- **定义**：端到端流程成功返回可解析且字段齐全报告的比例。
- **计算**：`SuccessRate = #成功样本 / #总样本`。
- **解释**：衡量系统稳定性，是上线门禁核心 SLI。
- **风险**：
  - 容易被“静默失败后兜底成功”掩盖，需要区分 `full_success` 与 `fallback_success`。
- **阈值建议**：硬门槛 `>= 0.97`。

#### 15) `P50/P95 Latency`

- **定义**：端到端耗时的 50 分位与 95 分位。
- **计算**：对每样本 wall-clock 耗时取分位数。
- **解释**：
  - `P50` 反映典型体验。
  - `P95` 反映尾部风险与峰值压力表现。
- **风险**：
  - 网络波动会显著影响分位数；需记录环境和并发参数。
- **阈值建议**：按业务 SLA 定，例如 `P95 <= 8s`。

#### 16) `Fallback Completeness`

- **定义**：失败兜底时，报告关键字段完整率与可读性达标率。
- **计算**：
  - 关键字段清单完整率（如 `final_result/result_statistics/priority/comprehensive_suggestion`）。
  - 可读性检查通过率（非空、非乱码、结构可解析）。
- **解释**：保证失败时仍“可用而非崩溃”。
- **风险**：
  - 兜底内容可能过于泛化，虽完整但无行动价值。
- **阈值建议**：关键字段完整率 `= 1.00`，可读性 `>= 0.99`。

#### 17) （可选）`Cost per Sample`

- **定义**：单样本平均调用成本（模型 token + 资源成本）。
- **计算**：`总成本 / 总样本数`，建议同时给 `P50/P95` 成本分位。
- **解释**：用于版本迭代中的性价比评估。
- **风险**：
  - 与效果存在 trade-off，不能独立作为优化目标。
- **阈值建议**：设预算上限，不设硬质量门槛。

## 6. 数据集设计与切分

## 6.1 样本单位

每个样本由以下要素组成：

- 输入：`image/frame` + `candidate rulepacks`
- 参考标注（gold）：
  - 每条 rulepack 的 `gold_verdict`
  - 关键证据点（文本或框）
  - 是否应触发 `Uncertain`

## 6.2 数据切分

- `dev`：用于调参与提示词迭代。
- `test_public`：可见评测集（趋势监控）。
- `test_private`：隐藏评测集（防过拟合）。

## 6.3 分层采样

- 类别平衡：Violation/Pass/Uncertain 保持合理占比。
- 难度平衡：简单样本、边界样本、高歧义样本。
- 场景平衡：光照、遮挡、角度、室内外、设备类型。

## 7. 评测产物与输出规范

每次基准评测固定产出：

- `metrics_overall.json`
- `metrics_by_slice.json`
- `confusion_matrix.csv`
- `critical_failures.md`
- `run_metadata.json`（模型版本、规则包版本、prompt 版本、时间戳）
- `regression_pairs.csv`（配对样本逐条对照，含 before/after 风险）
- `scope_drift_report.md`（条款集合变化与风险变化关联分析）
- `dual_risk_summary.json`（`risk_all` vs `risk_wo_ledger`）
- `new_violation_non_ledger.csv`（非台账类新增违规清单）
- `new_uncertain_non_ledger.csv`（非台账类新增存疑清单）

建议目录（示例）：

```text
workflow/benchmark/
  datasets/
    dev.jsonl
    test_public.jsonl
    test_private.jsonl
  runs/
    20260305_150000/
      metrics_overall.json
      metrics_by_slice.json
      confusion_matrix.csv
      critical_failures.md
      run_metadata.json
```

## 8. 执行流程

1. 固定版本（模型/提示词/rulepack/workflow commit）。
2. 批量执行样本，收集 `L5/L6` 输出。
3. 计算各子基准指标与总分。
4. 生成失败样本归因（漏报/误报/过度存疑/证据缺失/规则误用）。
5. 与历史基线比较，判断是否通过门禁。

## 9. 首期落地计划（两周）

Week 1：

- 搭建评测数据 schema 与加载器。
- 实现 B1/B3/B5 自动评测（优先保证稳定门禁）。
- 建立首版 `test_public`（100-200 样本）。

Week 2：

- 增加 B2（证据追溯）与 B4（鲁棒性）评测。
- 接入切片统计与回归对比。
- 输出第一版基线报告并冻结阈值。

## 10. 风险与对策

- 标注成本高：先做高风险条款优先标注（top rulepacks），逐步扩展。
- 外部 API 波动：将 B5 独立监控，避免与算法质量混淆。

## 11. 下一步建议

- 先落地 B1/B3/B5，形成最小可用门禁。
- 同步制定 `gold` 标注规范（尤其是 Uncertain 判定边界）。
- 增加高风险条款专项榜单（按 rulepack 维度跟踪回归）。

