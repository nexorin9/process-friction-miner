# 制度执行摩擦系数挖掘器

**Process Friction Miner** —— 用流程挖掘技术对比医院制度文档规定的标准流程与 HIS 实际执行轨迹，计算科室级「制度执行摩擦系数」，区分「纸面合规」和「真实执行」。

> 适用于医院等级评审准备、飞行检查自查、科室绩效评估、医保合规审计、医疗质量持续改进等场景。

## 项目背景与痛点

### 现状问题

在医院日常管理中，制度流程往往存在于纸面文档中，但实际执行常常出现偏差：

- **台账与实操脱节**：制度规定 11 个步骤，实际执行中部分患者被"跳步"
- **顺序执行不一致**：制度要求「先评估后检查」，实际操作中「先检查后评估」的现象并不罕见
- **时间记录异常**：事后补录导致时间线倒填，肉眼难以发现
- **纸面合规 ≠ 真实合规**：等级评审时台账完整，但实际执行轨迹已经暴露了大量违规

### 传统做法的局限

| 传统方式 | 局限 |
|----------|------|
| 人工抽查病历 | 样本量小，覆盖率低，依赖检查者经验 |
| 问卷/访谈 | 主观性强，被查对象可能刻意回避问题 |
| HIS 导出 Excel 统计 | 只能看汇总数据，无法分析路径轨迹 |
| 流程图对比 | 靠人工比对，效率低，难以发现隐藏模式 |

### 本工具的解决思路

将 HIS 事件日志视为「黑盒」，通过**流程挖掘（PM4Py）**发现实际执行轨迹，再与制度定义对比，用**摩擦系数**量化偏离程度，让「真实执行情况」一目了然。

## 核心功能

| 功能模块 | 说明 |
|----------|------|
| **流程挖掘** | 使用 PM4Py 从 HIS 事件日志中发现实际流程图，计算 Fitness/Precision 等指标 |
| **摩擦系数计算** | 基于跳过步骤、违规顺序、时间倒填、记录伪造四个维度，计算科室级和个人级摩擦系数 |
| **违规路径检测** | 预定义 7 种违规模式（跳步、绕路、倒填、伪造、多人同人签、可疑快速完成、顺序违规），自动识别并统计 |
| **可视化报告** | 热力图、柱状图、桑基图、流程对比图、HTML 交互式报告 |
| **LLM 叙述性报告** | 对接 Ollama/兼容 API，自动生成科室合规性评价和改进建议（支持 Mock 模板模式） |

## 技术栈

| 层次 | 技术选型 |
|------|----------|
| CLI 入口 | Node.js + Commander.js + Chalk + Ora |
| 核心引擎 | Python 3.10+ + Click |
| 流程挖掘 | PM4Py |
| 数据处理 | Pandas + NumPy |
| 可视化 | Matplotlib + Seaborn + Plotly（可选） |
| LLM 集成 | requests（兼容 Ollama/OpenAI 格式） |
| 违规检测 | 自研规则引擎 |

## 安装说明

### 环境要求

- Python 3.10+
- Node.js 18+（仅在使用 Node.js CLI 时需要）

### 第一步：安装 Python 依赖

```bash
cd process-friction-miner
pip install -r requirements.txt
```

> 如果安装 PM4Py 时遇到问题，请使用：`pip install pm4py --no-cache-dir`

### 第二步（可选）：安装 Node.js CLI

```bash
cd process-friction-miner
npm install
```

Node.js CLI 提供彩色的交互式界面和进度条显示，适合日常使用。

### 第三步：验证安装

```bash
# Python CLI 验证
python -m src.cli --version

# Node.js CLI 验证（如果已安装）
node bin/cli.js --version
```

## 数据格式说明

### 事件日志 CSV 格式

事件日志是本工具的输入，描述每个患者住院期间的操作事件：

| 字段名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| `case_id` | string | 是 | 患者病例唯一标识 |
| `activity` | string | 是 | 活动/步骤名称，如「入院登记」「血常规检查」 |
| `timestamp` | datetime | 是 | 事件发生时间（YYYY-MM-DD HH:MM:SS） |
| `department` | string | 是 | 执行科室，如「内科」「手术室」 |
| `resource` | string | 否 | 执行人/签名人，如「医生A」 |

**示例数据**已保存在 `data/sample_event_log.csv`，包含 100 例患者、1000+ 条事件记录，可直接用于测试。

### 制度流程定义 YAML 格式

`data/default_process.yaml` 是默认的住院标准流程定义，包含 11 个节点和 13 条顺序约束：

```yaml
name: 住院标准流程
nodes:
  - id: start
    name: 入院
    activity_key: 入院登记
    required: true
  - id: admission_assessment
    name: 入院评估
    activity_key: 入院评估
    required: true
  # ... 更多节点
sequential_constraints:
  - constraint_type: must_follow
    from_node: start
    to_node: admission_assessment
  # ... 更多约束
parallel_groups:
  - group_id: admission_checks
    nodes: [blood_test, urine_test, biochemistry, imaging]
```

## 快速开始

### 使用示例数据直接分析（无需配置）

```bash
# 分析摩擦系数
python -m src.cli analyze --event-log data/sample_event_log.csv --process-def data/default_process.yaml --output output/

# 检测违规路径
python -m src.cli detect --event-log data/sample_event_log.csv --output output/violations.csv

# 生成可视化热力图
python -m src.cli visualize --event-log data/sample_event_log.csv --output output/heatmap.png

# 生成 LLM 叙述性报告（Mock 模式，无需配置 API）
python -m src.cli report --report output/department_friction.csv --output output/analysis_report.md
```

### 使用 Node.js CLI（彩色输出）

```bash
# 分析
node bin/cli.js analyze -e data/sample_event_log.csv -p data/default_process.yaml -o output/

# 检测违规
node bin/cli.js detect -e data/sample_event_log.csv -o output/violations.csv

# 可视化
node bin/cli.js visualize -e data/sample_event_log.csv -o output/heatmap.png
```

### 生成自定义模拟数据

```bash
python -m src.data.his_event_generator \
  --output data/ \
  --num-cases 200 \
  --friction medium \
  --seed 42
```

参数说明：
- `--num-cases`：生成病例数（默认 100）
- `--friction`：摩擦程度，可选 `low` / `medium` / `high` / `severe`
- `--seed`：随机种子（用于复现）
- `--compliant-ratio`：合规轨迹占比（默认 0.4）

## 命令详解

### `analyze` - 摩擦系数分析

```bash
python -m src.cli analyze [选项]
```

| 选项 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `-e, --event-log` | 是 | - | 事件日志 CSV 文件路径 |
| `-p, --process-def` | 否 | 内置标准流程 | 制度流程定义 YAML 文件路径 |
| `-d, --department` | 否 | department | 科室列名（对应 CSV 中的列名） |
| `-o, --output` | 否 | output | 输出目录 |
| `-f, --format` | 否 | json | 报告格式：`json` / `markdown` / `html` |

**输出文件：**
- `friction_report.{format}`：摩擦系数报告
- `department_friction.csv`：科室摩擦系数明细
- `friction_histogram.png`：摩擦系数分布直方图

**摩擦系数阈值参考：**

| 摩擦系数范围 | 风险等级 | 建议动作 |
|-------------|----------|----------|
| 0.0 ~ 0.2 | 低 | 正常通过 |
| 0.2 ~ 0.4 | 中 | 关注，可选复查 |
| 0.4 ~ 0.6 | 高 | 重点核查，建议现场抽查 |
| > 0.6 | 严重 | 立即核查，优先处理 |

### `detect` - 违规路径检测

```bash
python -m src.cli detect [选项]
```

| 选项 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `-e, --event-log` | 是 | - | 事件日志 CSV 文件路径 |
| `-o, --output` | 否 | output/violations.csv | 违规记录输出文件 |

**预定义违规模式：**

| 模式 | 说明 | 严重程度 |
|------|------|----------|
| 跳步（step_skip） | 跳过必检项目或标准流程中的必要步骤 | 高 |
| 顺序违规（order_violation） | 违反标准流程的先后顺序 | 中 |
| 时间倒填（backfill） | 记录时间早于前序活动 | 高 |
| 伪造记录（forgery） | 批量相同时间戳或规律性间隔（机器人生成迹象） | 严重 |
| 多人同人签（multi_person_sign） | 同一医护人员在极短时间内处理多个病例 | 中 |
| 可疑快速完成（rapid_completion） | 步骤在异常短的时间（<30分钟）内完成 | 中 |
| 绕路（detour） | 非必要步骤重复执行 | 低 |

### `visualize` - 可视化图表生成

```bash
python -m src.cli visualize [选项]
```

| 选项 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `-e, --event-log` | 是 | - | 事件日志 CSV 文件路径 |
| `-o, --output` | 否 | output/heatmap.png | 输出文件路径 |
| `-d, --department` | 否 | department | 科室列名 |

**输出图表类型：**
- `friction_heatmap.png`：科室摩擦系数热力图（按摩擦维度分色）
- `violation_distribution.png`：违规类型分布柱状图
- `violation_sankey.png.html`：典型违规路径桑基图（Plotly 交互式）
- `department_violation_ranking.png`：科室违规次数排行
- `high_risk_cases.png`：高风险病例分布图
- `process_comparison.png`：制度流程 vs 实际执行对比图
- `report.html`：HTML 交互式报告（含所有图表）

### `report` - LLM 叙述性报告生成

```bash
python -m src.cli report [选项]
```

| 选项 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `-r, --report` | 是 | - | 摩擦系数报告 JSON 文件 |
| `-o, --output` | 否 | output/analysis_report.md | 输出报告路径 |
| `--llm-endpoint` | 否 | http://localhost:11434/v1/chat/completions | LLM API 端点 |
| `--api-key` | 否 | 空 | API 密钥（可选，部分接口需要） |

**Mock 模式（无 LLM API 时自动启用）：**
当检测不到 `LLM_API_ENDPOINT` 环境变量或 API Key 时，系统自动生成模板报告，无需任何配置即可使用。

**配置真实 LLM（如 Ollama）：**

```bash
export LLM_API_ENDPOINT="http://localhost:11434/v1/chat/completions"
export LLM_MODEL="qwen2.5"
# 或直接在命令中指定
python -m src.cli report -r output/friction_report.json -o output/analysis_report.md \
  --llm-endpoint "http://localhost:11434/v1/chat/completions" \
  --api-key ""
```

## 项目结构

```
process-friction-miner/
├── bin/
│   └── cli.js                 # Node.js CLI 入口
├── data/
│   ├── sample_event_log.csv  # 示例 HIS 事件日志（100例）
│   ├── default_process.yaml  # 默认住院标准流程定义
│   └── charts/                # 生成的图表输出目录
├── src/
│   ├── __init__.py
│   ├── cli.py                 # Python CLI 入口（Click）
│   ├── process_discovery.py   # 流程发现（PM4Py）
│   ├── friction_engine.py    # 摩擦系数计算引擎
│   ├── report_generator.py   # 报告生成
│   ├── config/
│   │   └── process_definition.py  # 流程定义加载器
│   ├── data/
│   │   └── his_event_generator.py # 模拟数据生成器
│   ├── mining/
│   │   └── process_miner.py  # 流程挖掘封装
│   ├── analysis/
│   │   ├── friction_calculator.py  # 摩擦系数计算
│   │   └── violation_detector.py  # 违规路径检测
│   ├── visualization/
│   │   └── charts.py         # 图表生成器
│   └── reporting/
│       └── llm_reporter.py   # LLM 叙述性报告生成器
├── package.json
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
└── README.md
```

## 架构设计

### 数据流

```
事件日志 (CSV)
    │
    ▼
┌─────────────────┐
│ 数据加载模块     │ ← 制度流程定义 (YAML)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ 流程发现模块     │ → 实际流程图 + 变体列表
│ (PM4Py)         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     ┌─────────────────┐
│ 摩擦系数引擎     │     │ 违规检测模块      │
│ - 步骤缺失      │     │ - 7种违规模式     │
│ - 顺序违规      │     │ - 典型路径提取    │
│ - 时间异常      │     │ - 科室违规排行    │
│ - 记录伪造      │     └────────┬────────┘
└────────┬────────┘              │
         │                       │
         ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│ 可视化模块       │     │ LLM 报告模块     │
│ - 热力图        │     │ - 叙述性评价     │
│ - 柱状图        │     │ - 改进建议       │
│ - 桑基图        │     │ - Mock/真实模式  │
│ - HTML 报告     │     └────────┬────────┘
└─────────────────┘              │
         │                       │
         ▼                       ▼
    图表/报告文件          Markdown/HTML 报告
```

### 摩擦系数计算公式

```
综合摩擦系数 = Σ(各维度摩擦分 × 权重) / Σ权重

各维度计算方式：
- 步骤缺失 = 缺失必检项数 / 标准流程总必检项数
- 顺序违规 = 顺序违规次数 / (标准流程步骤数 - 1)
- 时间异常 = 时间倒填次数 / (事件总数 - 1)
- 记录伪造 = 检测到伪造迹象 ? 1.0 : 0.0

默认权重：步骤缺失=2.0, 顺序违规=1.5, 时间异常=1.0, 记录伪造=2.5
```

## 输出报告示例

### 科室摩擦系数报告（JSON）

```json
{
  "summary": {
    "total_departments": 8,
    "total_cases": 100,
    "avg_friction_overall": 0.312,
    "high_risk_count": 2
  },
  "department_rankings": [
    {"department": "内科", "avg_friction": 0.487, "case_count": 18, "risk_level": "高"},
    {"department": "手术室", "avg_friction": 0.423, "case_count": 12, "risk_level": "高"},
    {"department": "检验科", "avg_friction": 0.251, "case_count": 22, "risk_level": "中"}
  ],
  "weights": {
    "step_missing": 0.35,
    "order_violation": 0.30,
    "time_anomaly": 0.20,
    "forgery": 0.15
  }
}
```

### LLM 叙述性报告（Mock 模板示例）

报告包含以下章节：

- **一、整体评价**：用通俗语言说明该科室/全院的制度执行情况
- **二、高风险维度分析**：指出摩擦最严重的维度及其业务含义
- **三、改进建议**：给出面向科室主任/信息科/医务处的可操作建议

## 常见问题

### Q: 事件日志从哪里导出？

**A:** 大多数 HIS 系统支持导出患者轨迹数据。可以联系信息科，通过以下方式获取：
- 直接从 HIS 数据库查询事件表
- 从病案信息系统导出归档数据
- 从集成平台（ESB/消息队列）抓取事件日志

字段映射：使用 `--department` 参数指定科室列名，使用 `--case-id` 等参数映射到 CSV 列名。

### Q: 如何处理没有时间戳的事件日志？

**A:** 当前版本需要时间戳字段进行顺序分析和时间异常检测。如果数据没有时间戳，可以：
1. 使用顺序号字段代替（按操作顺序排列）
2. 在生成模拟数据时添加时间戳
3. 自行补充时间维度数据

### Q: 摩擦系数多高算「异常」？

**A:** 参考阈值见上文命令详解部分。但具体阈值应根据医院实际情况调整：
- 三甲医院：建议摩擦系数 > 0.3 即重点关注
- 二甲医院：建议摩擦系数 > 0.4 再干预
- 初建制度执行监测：重点关注 > 0.5 的科室

### Q: 支持其他类型的事件日志吗？

**A:** 当前版本主要针对住院患者流程（HIS 事件日志）优化。门诊、急诊流程可通过修改 YAML 流程定义文件适配。

### Q: LLM 报告需要额外配置吗？

**A:** 不需要。系统内置 Mock 模板报告，不调用任何外部 API 也能生成叙述性分析。如需使用真实 LLM：
1. 安装 [Ollama](https://ollama.com/)：`ollama serve`
2. 拉取模型：`ollama pull qwen2.5`
3. 配置环境变量或使用命令行参数指定端点

### Q: 如何批量分析多个科室？

**A:** 使用 `--department` 参数指定科室列名后，系统自动按科室分组计算摩擦系数，所有科室结果一次性输出到 `department_friction.csv`。

### Q: 图表输出格式？

**A:**
- 静态图：PNG 格式（Matplotlib 生成）
- 交互图：HTML 格式（Plotly 生成，如安装了 plotly）
- 桑基图：`.html` 文件，可在浏览器中交互查看

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
