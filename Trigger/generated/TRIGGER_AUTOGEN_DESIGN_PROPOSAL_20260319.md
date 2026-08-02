# Trigger 自动化生成设计方案

## 1. 目标

本方案用于定义 `trigger` 自动化生成的目标架构、数据模型、生成流程和落地路线。核心目标是把当前“配电箱场景下手写 trigger prompt”的方式，升级成一套面向规范全文、可扩展、可聚类、可绑定 `rulepack` 的 trigger 生成体系。

目标包括：

- 从“固定少量 trigger 枚举”升级成“结构化 trigger catalog”
- 支持配电箱之外的更多条款域
- 不再只用 `外观 / 内部 / 台账` 这种粗分类
- 支持从 canonical rulepack 反推 trigger
- 支持 trigger 与 rulepack 的自动绑定和 runtime 编译

## 2. 当前问题

当前 trigger 体系主要存在六类问题：

1. 触发器定义写死在 `prompt/trigger_prompt.py` 中，难以维护。
2. trigger 语义主要围绕“配电箱检查”设计，覆盖面不足。
3. 分类维度过粗，只有 `外观 / 内部 / 台账`，不足以支撑规范全文扩展。
4. trigger 和 rulepack 的绑定主要依赖 legacy dump，导致新增规则难进入 runtime。
5. VLM 识别 prompt 是一份大而静态的清单，容易随 trigger 数量增长而失稳。
6. 缺少 trigger 真源、审计和验证链路。

## 3. 设计原则

1. trigger 负责“召回候选规则”，不负责最终合规裁决。
2. 优先复用已有 trigger，不要轻易增殖。
3. trigger 边界要比 rulepack 更粗，但不能粗到串扰严重。
4. trigger 必须结构化表达，不应长期只存在于 prompt 文本中。
5. trigger 生成应与 canonical rulepack 联动，而不是完全脱离 rulepack 独立生成。
6. 运行时 prompt 应动态编译，而不是手写静态枚举。

## 4. 总体架构

建议建立以下链路：

`spec txt -> Clause IR -> canonical rulepack -> trigger candidates -> canonical trigger catalog -> runtime trigger catalog -> VLM prompt`

这条链路中的关键层次如下：

- `canonical rulepack`：识别哪些规则缺少召回入口
- `trigger candidates`：从 unbound 规则中反推潜在 trigger
- `canonical trigger catalog`：保存完整 trigger 语义
- `runtime trigger catalog`：保存供 VLM 识别使用的 trigger 列表
- `VLM prompt`：从 runtime trigger catalog 动态渲染

### 4.1 什么是 TriggerSpecIR

这里的 `TriggerSpecIR` 可以理解为“trigger 的结构化中间表示”。

它和 `RuleSpecIR` 的关系类似：都不是原始文本，也不是最终运行时最简输出，而是夹在中间、专门用于生成、聚类、绑定、验证和审计的中间层。

可以把相关几层关系理解成：

- `Clause IR`：规范“怎么写”
- `RuleSpecIR`：规则“怎么判”
- `TriggerSpecIR`：规则“怎么被召回”
- `runtime trigger catalog`：VLM “怎么识别”

其中：

- `TriggerSpecIR` 负责表达 trigger 的语义边界、分类体系、正反线索、视角要求和 rulepack 绑定关系
- `runtime trigger catalog` 负责表达最终提供给 VLM 识别链路的可执行 trigger 列表

## 5. trigger 不应再只有粗分类

当前 `visibility_tag` 仍然需要保留，但它只能是 trigger 的一个维度，而不是全部分类。

建议将 trigger 分类拆成四个主轴。

### 5.1 `domain`

表示检查对象所属业务域，例如：

- `distribution_box`
- `cable_wiring`
- `grounding_bonding`
- `electric_tools`
- `protective_devices`
- `special_environment`
- `temporary_lines`
- `inspection_records`
- `power_supply_topology`

作用：

- 解决“当前 trigger 只覆盖配电箱”的问题
- 支撑后续按领域分组渲染 prompt

### 5.2 `signal_type`

表示 trigger 主要召回什么信号，例如：

- `appearance_feature`
- `structural_relation`
- `component_presence`
- `parameter_readability`
- `environment_context`
- `topology_relation`
- `record_evidence`
- `warning_signage`
- `installation_posture`

作用：

- 区分“看到了什么现象”
- 让 VLM 知道自己在找结构、参数、环境还是文档

### 5.3 `evidence_mode`

表示主要依赖什么证据模式，例如：

- `single_view_visual`
- `multi_view_visual`
- `ocr_readable`
- `ledger_document`
- `hybrid_visual_ledger`

作用：

- 和 rulepack 的 `evidence_requirements`、`fallback_policy` 对齐
- 帮助决定 VLM 输出的置信度和补拍建议

### 5.4 `inspection_scope`

表示 trigger 的召回粒度，例如：

- `object_level`
- `component_level`
- `relation_level`
- `system_level`

作用：

- 区分“看见一个器件”和“确认一个系统关系”
- 帮助控制 trigger 的范围和误召回率

## 6. TriggerSpecIR 设计

建议引入 `TriggerSpecIR` 作为 trigger 自动化生成的中间层。

建议字段如下：

- `trigger_id`
- `trigger_name`
- `domain`
- `signal_type`
- `evidence_mode`
- `inspection_scope`
- `visibility_tag`
- `semantic_scope`
- `positive_cues`
- `negative_cues`
- `required_views`
- `required_context_slots`
- `bound_rulepack_ids`
- `fallback_policy`
- `example_clause_ids`
- `runtime_enabled`

各字段作用如下。

### 6.1 标识字段

- `trigger_id`：运行时主键
- `trigger_name`：供 prompt 和日志展示

逐字段说明：

- `trigger_id`
  - 含义：trigger 的唯一标识。
  - 作用：在 runtime catalog、命中结果、日志和绑定关系中充当稳定主键。
  - 设计要求：应保持稳定命名，避免因 prompt 调整频繁改 ID。

- `trigger_name`
  - 含义：trigger 的可读名称。
  - 作用：用于 prompt 展示、日志输出和人工理解。
  - 设计要求：应直接表达召回现象，而不是写成最终裁决结论。

### 6.2 分类字段

- `domain`
- `signal_type`
- `evidence_mode`
- `inspection_scope`
- `visibility_tag`

作用：

- 给 trigger 建立多维 taxonomy
- 支撑聚类、重用、验证和 prompt 分组

逐字段说明：

- `domain`
  - 含义：trigger 所属业务域。
  - 作用：把 trigger 从“配电箱专用”扩展到规范全文的多个领域。
  - 设计要求：应优先使用稳定领域词，如 `distribution_box`、`grounding_bonding`。

- `signal_type`
  - 含义：trigger 主要召回的信号类型。
  - 作用：区分是在找外观特征、结构关系、参数可读性还是环境上下文。
  - 设计要求：它描述的是“看到什么信号”，不是“最后判什么结果”。

- `evidence_mode`
  - 含义：trigger 主要依赖的证据模式。
  - 作用：帮助决定识别方式、证据强度和回退策略。
  - 设计要求：应与 rulepack 的 `evidence_requirements` 保持一致方向。

- `inspection_scope`
  - 含义：trigger 的召回粒度。
  - 作用：区分对象级、构件级、关系级、系统级 trigger。
  - 设计要求：粒度要与实际证据能力匹配，避免把系统关系误写成单点现象。

- `visibility_tag`
  - 含义：当前链路中最基础的可见性分类，如 `外观`、`内部`、`台账`。
  - 作用：兼容现有 VLM 识别链路和输出结构。
  - 设计要求：保留它，但不能再把它当成 trigger 的唯一分类。

### 6.3 语义字段

- `semantic_scope`
- `positive_cues`
- `negative_cues`
- `required_views`
- `required_context_slots`

作用：

- 明确 trigger 负责召回什么，不负责什么
- 定义可命中的正向线索
- 定义容易误召回的反向线索
- 定义需要什么视角、什么上下文才能可靠识别

逐字段说明：

- `semantic_scope`
  - 含义：trigger 的语义边界说明。
  - 作用：定义这个 trigger 负责召回哪些现象，不负责哪些现象。
  - 设计要求：尽量简洁明确，避免写成大段业务解释。

- `positive_cues`
  - 含义：触发命中的正向线索。
  - 作用：告诉 VLM 应优先寻找哪些直接可见或可读的特征。
  - 设计要求：应尽量具体、可定位、可复核。

- `negative_cues`
  - 含义：容易造成误召回的反向线索。
  - 作用：抑制相似现象、伪相关现象或经验性误判。
  - 设计要求：重点覆盖高频误召回场景，而不是列出所有不可能情况。

- `required_views`
  - 含义：可靠识别该 trigger 需要的视角或画面条件。
  - 作用：控制 VLM 什么时候该保守，什么时候可以命中。
  - 设计要求：应和实际取证方式一致，如近景、全景、多角度、开箱视角等。

- `required_context_slots`
  - 含义：识别 trigger 前需要补齐的上下文。
  - 作用：避免只凭局部现象过度召回。
  - 设计要求：应和 rulepack 侧上下文术语尽量对齐。

### 6.4 绑定字段

- `bound_rulepack_ids`
- `example_clause_ids`

作用：

- 定义该 trigger 会拉起哪些 rulepack
- 定义该 trigger 主要服务哪些条款

逐字段说明：

- `bound_rulepack_ids`
  - 含义：该 trigger 直接拉起的 rulepack 列表。
  - 作用：把 trigger 识别层和 rulepack 裁决层接起来。
  - 设计要求：应只绑定真正共享召回入口的规则，避免一触发就拉起过宽的规则集合。

- `example_clause_ids`
  - 含义：该 trigger 典型服务的条款示例。
  - 作用：帮助理解 trigger 的适用范围，也方便后续校验和人工审查。
  - 设计要求：优先列最具代表性的条款，而不是把全部绑定条款重复一遍。

### 6.5 运行字段

- `fallback_policy`
- `runtime_enabled`

作用：

- 指定识别证据不足时如何处理
- 控制是否进入 runtime prompt

逐字段说明：

- `fallback_policy`
  - 含义：trigger 识别阶段的回退策略。
  - 作用：规定证据不足、画面条件差或 OCR 冲突时如何保守处理。
  - 设计要求：应优先保证召回链路稳健，而不是为了多命中而放宽标准。

- `runtime_enabled`
  - 含义：该 trigger 是否进入 runtime catalog。
  - 作用：区分“已设计 trigger”和“当前运行时实际启用的 trigger”。
  - 设计要求：可用于灰度发布、A/B 测试或暂不启用的新 trigger。

## 7. 自动生成流程

### 7.1 入口：从 canonical rulepack 反推 trigger

建议 trigger 生成不要直接从规范全文开始，而是从 canonical rulepack 开始。

优先扫描这些规则：

- `trigger_binding.source == "unbound"`
- `runtime_enabled == false`
- 或虽已绑定 trigger，但误召回/漏召回问题较多

这样做的好处是：

- 只为真正需要召回入口的规则生成 trigger
- 避免从规范全文无差别制造 trigger
- trigger 和 rulepack 可以天然保持一致

### 7.2 候选生成

对每条 unbound 或高风险规则，输入以下信息给 LLM：

- 条款原文与上下文
- `judge_dimension`
- `applicability`
- `evidence_requirements`
- `disambiguation_notes`
- 相邻已有 trigger
- legacy trigger 列表
- critic 中的误召回/漏召回信号

让 LLM 输出三类结果之一：

1. 复用已有 trigger
2. 挂到父级 trigger
3. 创建新 trigger candidate

### 7.3 候选聚类

这是 trigger 自动化的关键步骤。

不能采用“一条 rule 生成一个 trigger”的方式，否则 trigger 会快速膨胀。建议按以下维度聚类：

- `domain`
- `signal_type`
- `visibility_tag`
- 关键视觉对象
- 证据采集方式
- 与已有 trigger 的语义距离

聚类后再生成少量稳定的 trigger，而不是直接保留所有 candidate。

### 7.4 程序化归一化

和 rulepack 一样，trigger 也必须经过统一归一化：

- 规范 `trigger_id`
- 收敛 `domain / signal_type / evidence_mode`
- 去重相似 `positive_cues`
- 去重相似 `negative_cues`
- 规范 `bound_rulepack_ids`
- 规范 `required_views`

### 7.5 产物编译

建议输出两层 trigger 产物：

- `Trigger/generated/gb50194_trigger_canonical.json`
- `Trigger/generated/gb50194_trigger_runtime.json`

规则：

- `canonical` 保留完整 trigger 语义
- `runtime` 仅保留供 VLM 识别和运行绑定使用的字段

## 8. 与现有 `prompt/trigger_prompt.py` 的关系

当前 `prompt/trigger_prompt.py` 的问题，是把 trigger 既当设计真源，又当运行时 prompt 文本。

建议改成两层：

1. `trigger_prompt.py` 只保留模板和渲染器
2. trigger 定义列表来自 `gb50194_trigger_runtime.json`

这样新 trigger 一旦生成成功，就能自动进入下一轮 VLM 识别，而不是手工改 prompt。

## 9. 与 `VLMTriggerMatcher` 的集成方式

当前 `Trigger/vlm_match_trigger.py` 的职责不需要大改，但输入方式需要变化。

建议改成：

- 启动时动态加载 `runtime trigger catalog`
- 按 `domain` 或 `visibility_tag + signal_type` 分组组织 prompt
- 对同一图片分组识别，而不是一次塞进所有 trigger

这样可以带来三个收益：

- prompt 更短，稳定性更高
- 更适合规范全文扩展
- 更容易做 trigger 级别的错误分析

## 10. trigger 与 rulepack 的自动绑定

这是 trigger 自动化真正产生业务价值的地方。

### 10.1 当前问题

现在 `rulepack` 的 runtime 启用强依赖 legacy trigger，导致新规则即使在 canonical 中生成了，也可能无法进入 runtime。

### 10.2 建议做法

在生成出 trigger catalog 后，再做一次回填：

- 新 trigger 的 `bound_rulepack_ids` 写回 rulepack 的 `trigger_binding`
- 重新编译 runtime rulepack
- 让原本 `unbound` 的规则能够进入 runtime

### 10.3 绑定优先级

建议优先级如下：

1. 复用同域、同信号类型的已有 trigger
2. 若子项可继承父级 trigger，则优先继承
3. 只有当现有 trigger 都不适用时，才新增 trigger

## 11. 验证体系

trigger 自动化同样需要验证，而不是只看“有没有生成”。

### 11.1 结构验证

检查：

- 是否有重复 `trigger_id`
- taxonomy 字段是否规范
- 是否存在无绑定 rulepack 的 runtime trigger
- 是否存在无 trigger 绑定的关键 runtime rulepack

### 11.2 覆盖验证

检查：

- runtime rulepack 中有多少条具备 trigger 绑定
- 各章节、各领域的 trigger 覆盖率
- unbound rulepack 是否明显下降

### 11.3 行为验证

检查：

- trigger 召回率是否提升
- 无关条款误召回是否下降
- trigger 数量是否可控
- 分组 prompt 是否比单一大 prompt 更稳定

## 12. 建议优先扩展的领域

第一阶段不建议一口气全覆盖所有领域，建议优先做这些：

1. `distribution_box`
2. `protective_devices`
3. `grounding_bonding`
4. `electric_tools`
5. `special_environment`
6. `inspection_records`

原因：

- 与当前 runtime 关联最强
- 可利用现有 legacy trigger 和 rulepack 做迁移
- 视觉/参数/台账三种证据类型都比较典型

## 13. 当前短板

如果不做 trigger 自动化，后续会持续遇到这些瓶颈：

- canonical 规则增加了，但 runtime 不一定增加
- 新条款难以接入现有召回链路
- prompt 越写越长，VLM 稳定性下降
- trigger 和 rulepack 的边界越来越难维护

## 14. 落地路线

### 阶段 1：建立 trigger 真源

- 定义 `TriggerSpecIR`
- 新建 `Trigger/trigger_reverser.py`
- 产出 canonical/runtime trigger catalog

### 阶段 2：改造 trigger prompt

- 将 `prompt/trigger_prompt.py` 改成动态渲染
- 从 runtime trigger catalog 生成 VLM 识别清单

### 阶段 3：联动 rulepack

- 从 canonical rulepack 扫描 unbound 规则
- 自动生成或复用 trigger
- 回填 `trigger_binding`
- 重新编译 runtime rulepack

### 阶段 4：回归与验证

- 用 benchmark 样本比较 before/after 召回质量
- 检查 trigger 膨胀情况
- 检查误召回与漏召回是否下降

## 15. 成功标准

当满足以下条件时，可认为 trigger 自动化体系进入稳定阶段：

- trigger 已不再依赖手写静态 prompt 清单
- 运行时 trigger 可覆盖配电箱之外的主要规范域
- unbound runtime rulepack 数量明显下降
- 新增 rulepack 可以通过 trigger 自动进入 runtime
- VLM prompt 仍保持稳定、可控和可解释

## 16. 结论

trigger 自动化生成的目标，不是“让 LLM 再写一份更长的 trigger prompt”，而是建立一套以 `canonical rulepack` 为输入、以 `trigger catalog` 为中间层、以动态 prompt 为运行输出的召回系统。

只有当 trigger 也被结构化、编译化、验证化之后，rulepack 自动化生成才算真正从“离线设计资产”走向“可运行的规范执行系统”。
