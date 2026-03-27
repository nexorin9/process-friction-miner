# Process Friction Miner

**Process Friction Miner** — Uses process mining technology to compare the standard process defined in hospital policy documents with actual HIS execution traces, calculating a department-level "Process Friction Coefficient" to distinguish between "paper compliance" and "real execution".

> Applicable to hospital grade review preparation, unannounced inspection self-checks, department performance evaluation, medical insurance compliance audits, and continuous medical quality improvement.

## Background & Pain Points

### Current Issues

In daily hospital management, policy processes often exist only in paper documents, while actual execution frequently deviates:

- **Disconnection between records and actual operations**: Policy specifies 11 steps, but some patients are "skipped" during actual execution
- **Inconsistent sequential execution**: Policy requires "assess before examine", but "examine before assess" is not uncommon
- **Abnormal time records**: Backfilling leads to reversed timelines, difficult to detect visually
- **Paper compliance ≠ Real compliance**: During grade reviews, records are complete, but actual execution traces reveal numerous violations

### Limitations of Traditional Approaches

| Traditional Method | Limitations |
|--------------------|-------------|
| Manual medical record sampling | Small sample size, low coverage, relies on inspector experience |
| Questionnaires/interviews | Highly subjective, subjects may deliberately avoid issues |
| HIS export Excel statistics | Only shows aggregated data, cannot analyze path traces |
| Flow chart comparison | Manual comparison, inefficient, difficult to find hidden patterns |

### How This Tool Solves the Problem

Treating HIS event logs as a "black box", we use **Process Mining (PM4Py)** to discover actual execution traces, then compare with policy definitions and quantify deviation using the **Friction Coefficient**, making "real execution status" clear at a glance.

## Core Features

| Feature Module | Description |
|----------------|-------------|
| **Process Mining** | Uses PM4Py to discover actual flowcharts from HIS event logs, calculating Fitness/Precision and other metrics |
| **Friction Coefficient Calculation** | Calculates department-level and individual-level friction coefficients based on four dimensions: skipped steps, violated sequences, backfilled times, and record forgery |
| **Violation Path Detection** | Pre-defines 7 violation patterns (skip, detour, backfill, forgery, multi-person single-signature, suspicious rapid completion, sequence violation), automatically identifying and counting |
| **Visualization Reports** | Heatmaps, bar charts, Sankey diagrams, process comparison charts, HTML interactive reports |
| **LLM Narrative Reports** | Integrates with Ollama/compatible APIs to automatically generate department compliance evaluations and improvement suggestions (supports Mock template mode) |

## Tech Stack

| Layer | Technology |
|-------|------------|
| CLI Entry | Node.js + Commander.js + Chalk + Ora |
| Core Engine | Python 3.10+ + Click |
| Process Mining | PM4Py |
| Data Processing | Pandas + NumPy |
| Visualization | Matplotlib + Seaborn + Plotly (optional) |
| LLM Integration | requests (Ollama/OpenAI compatible) |
| Violation Detection | Custom rule engine |

## Installation

### Requirements

- Python 3.10+
- Node.js 18+ (only needed when using Node.js CLI)

### Step 1: Install Python Dependencies

```bash
cd process-friction-miner
pip install -r requirements.txt
```

> If PM4Py installation fails, use: `pip install pm4py --no-cache-dir`

### Step 2 (Optional): Install Node.js CLI

```bash
cd process-friction-miner
npm install
```

The Node.js CLI provides colorful interactive interface and progress bar display, suitable for daily use.

### Step 3: Verify Installation

```bash
# Python CLI verification
python -m src.cli --version

# Node.js CLI verification (if installed)
node bin/cli.js --version
```

## Data Format

### Event Log CSV Format

The event log is the input to this tool, describing operational events during each patient's hospital stay:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `case_id` | string | Yes | Unique patient case identifier |
| `activity` | string | Yes | Activity/step name, e.g., "Admission Registration", "Blood Routine Test" |
| `timestamp` | datetime | Yes | Event occurrence time (YYYY-MM-DD HH:MM:SS) |
| `department` | string | Yes | Executing department, e.g., "Internal Medicine", "Operating Room" |
| `resource` | string | No | Executor/signer, e.g., "Doctor A" |

**Sample data** is saved in `data/sample_event_log.csv`, containing 100 patients and 1000+ event records, ready for testing.

### Policy Process Definition YAML Format

`data/default_process.yaml` is the default inpatient standard process definition, containing 11 nodes and 13 sequential constraints:

```yaml
name: Inpatient Standard Process
nodes:
  - id: start
    name: Admission
    activity_key: admission_registration
    required: true
  - id: admission_assessment
    name: Admission Assessment
    activity_key: admission_assessment
    required: true
  # ... more nodes
sequential_constraints:
  - constraint_type: must_follow
    from_node: start
    to_node: admission_assessment
  # ... more constraints
parallel_groups:
  - group_id: admission_checks
    nodes: [blood_test, urine_test, biochemistry, imaging]
```

## Quick Start

### Analyze Using Sample Data Directly (No Configuration Needed)

```bash
# Analyze friction coefficient
python -m src.cli analyze --event-log data/sample_event_log.csv --process-def data/default_process.yaml --output output/

# Detect violation paths
python -m src.cli detect --event-log data/sample_event_log.csv --output output/violations.csv

# Generate visualization heatmap
python -m src.cli visualize --event-log data/sample_event_log.csv --output output/heatmap.png

# Generate LLM narrative report (Mock mode, no API configuration needed)
python -m src.cli report --report output/department_friction.csv --output output/analysis_report.md
```

### Use Node.js CLI (Colorful Output)

```bash
# Analyze
node bin/cli.js analyze -e data/sample_event_log.csv -p data/default_process.yaml -o output/

# Detect violations
node bin/cli.js detect -e data/sample_event_log.csv -o output/violations.csv

# Visualize
node bin/cli.js visualize -e data/sample_event_log.csv -o output/heatmap.png
```

### Generate Custom Simulated Data

```bash
python -m src.data.his_event_generator \
  --output data/ \
  --num-cases 200 \
  --friction medium \
  --seed 42
```

Parameters:
- `--num-cases`: Number of cases to generate (default: 100)
- `--friction`: Friction level, options: `low` / `medium` / `high` / `severe`
- `--seed`: Random seed (for reproducibility)
- `--compliant-ratio`: Proportion of compliant traces (default: 0.4)

## Command Reference

### `analyze` - Friction Coefficient Analysis

```bash
python -m src.cli analyze [options]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `-e, --event-log` | Yes | - | Event log CSV file path |
| `-p, --process-def` | No | Built-in standard process | Policy process definition YAML file path |
| `-d, --department` | No | department | Department column name (corresponds to column name in CSV) |
| `-o, --output` | No | output | Output directory |
| `-f, --format` | No | json | Report format: `json` / `markdown` / `html` |

**Output Files:**
- `friction_report.{format}`: Friction coefficient report
- `department_friction.csv`: Department friction coefficient details
- `friction_histogram.png`: Friction coefficient distribution histogram

**Friction Coefficient Threshold Reference:**

| Friction Coefficient Range | Risk Level | Recommended Action |
|---------------------------|------------|-------------------|
| 0.0 ~ 0.2 | Low | Pass normally |
| 0.2 ~ 0.4 | Medium | Monitor, optional review |
| 0.4 ~ 0.6 | High | Priority inspection, on-site sampling recommended |
| > 0.6 | Severe | Immediate investigation, priority handling |

### `detect` - Violation Path Detection

```bash
python -m src.cli detect [options]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `-e, --event-log` | Yes | - | Event log CSV file path |
| `-o, --output` | No | output/violations.csv | Violation record output file |

**Pre-defined Violation Patterns:**

| Pattern | Description | Severity |
|---------|-------------|----------|
| Step Skip (step_skip) | Skipping required inspection items or necessary steps in standard process | High |
| Sequence Violation (order_violation) | Violating the sequence of standard process | Medium |
| Time Backfill (backfill) | Record time earlier than preceding activity | High |
| Record Forgery (forgery) | Batch identical timestamps or regular intervals (robot generation signs) | Severe |
| Multi-Person Single Signature (multi_person_sign) | Same medical staff handling multiple cases in extremely short time | Medium |
| Suspicious Rapid Completion (rapid_completion) | Steps completed in abnormally short time (<30 minutes) | Medium |
| Detour (detour) | Unnecessary step repetition | Low |

### `visualize` - Visualization Chart Generation

```bash
python -m src.cli visualize [options]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `-e, --event-log` | Yes | - | Event log CSV file path |
| `-o, --output` | No | output/heatmap.png | Output file path |
| `-d, --department` | No | department | Department column name |

**Output Chart Types:**
- `friction_heatmap.png`: Department friction coefficient heatmap (colored by friction dimension)
- `violation_distribution.png`: Violation type distribution bar chart
- `violation_sankey.png.html`: Typical violation path Sankey diagram (Plotly interactive)
- `department_violation_ranking.png`: Department violation count ranking
- `high_risk_cases.png`: High-risk case distribution chart
- `process_comparison.png`: Policy process vs actual execution comparison chart
- `report.html`: HTML interactive report (contains all charts)

### `report` - LLM Narrative Report Generation

```bash
python -m src.cli report [options]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `-r, --report` | Yes | - | Friction coefficient report JSON file |
| `-o, --output` | No | output/analysis_report.md | Output report path |
| `--llm-endpoint` | No | http://localhost:11434/v1/chat/completions | LLM API endpoint |
| `--api-key` | No | empty | API key (optional, some interfaces require it) |

**Mock Mode (Automatically enabled when LLM API is unavailable):**
When `LLM_API_ENDPOINT` environment variable or API Key is not detected, the system automatically generates a template report, usable without any configuration.

**Configuring Real LLM (e.g., Ollama):**

```bash
export LLM_API_ENDPOINT="http://localhost:11434/v1/chat/completions"
export LLM_MODEL="qwen2.5"
# Or specify directly in command
python -m src.cli report -r output/friction_report.json -o output/analysis_report.md \
  --llm-endpoint "http://localhost:11434/v1/chat/completions" \
  --api-key ""
```

## Project Structure

```
process-friction-miner/
├── bin/
│   └── cli.js                 # Node.js CLI entry point
├── data/
│   ├── sample_event_log.csv  # Sample HIS event log (100 cases)
│   ├── default_process.yaml  # Default inpatient standard process definition
│   └── charts/                # Generated chart output directory
├── src/
│   ├── __init__.py
│   ├── cli.py                 # Python CLI entry point (Click)
│   ├── process_discovery.py   # Process discovery (PM4Py)
│   ├── friction_engine.py    # Friction coefficient calculation engine
│   ├── report_generator.py   # Report generation
│   ├── config/
│   │   └── process_definition.py  # Process definition loader
│   ├── data/
│   │   └── his_event_generator.py # Simulated data generator
│   ├── mining/
│   │   └── process_miner.py  # Process mining wrapper
│   ├── analysis/
│   │   ├── friction_calculator.py  # Friction coefficient calculation
│   │   └── violation_detector.py  # Violation path detection
│   ├── visualization/
│   │   └── charts.py         # Chart generator
│   └── reporting/
│       └── llm_reporter.py   # LLM narrative report generator
├── package.json
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
└── README.md
```

## Architecture Design

### Data Flow

```
Event Log (CSV)
    │
    ▼
┌─────────────────┐
│ Data Loading Module │ ← Policy Process Definition (YAML)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Process Discovery Module │ → Actual Flowchart + Variant List
│ (PM4Py)         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     ┌─────────────────┐
│ Friction Coefficient Engine │     │ Violation Detection Module │
│ - Step missing      │     │ - 7 violation patterns    │
│ - Sequence violation │     │ - Typical path extraction │
│ - Time anomaly       │     │ - Department violation ranking │
│ - Record forgery     │     └────────┬────────┘
└────────┬────────┘              │
         │                       │
         ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│ Visualization Module │     │ LLM Report Module     │
│ - Heatmap        │     │ - Narrative evaluation │
│ - Bar chart       │     │ - Improvement suggestions │
│ - Sankey diagram   │     │ - Mock/Real mode       │
│ - HTML report     │     └────────┬────────┘
└─────────────────┘              │
         │                       │
         ▼                       ▼
    Chart/Report Files      Markdown/HTML Report
```

### Friction Coefficient Calculation Formula

```
Composite Friction Coefficient = Σ(Dimension Friction Score × Weight) / ΣWeights

Dimension Calculation Methods:
- Step Missing = Number of Missing Required Items / Total Required Items in Standard Process
- Sequence Violation = Number of Sequence Violations / (Number of Standard Process Steps - 1)
- Time Anomaly = Number of Time Backfills / (Total Events - 1)
- Record Forgery = Detected Forgery Signs ? 1.0 : 0.0

Default Weights: Step Missing=2.0, Sequence Violation=1.5, Time Anomaly=1.0, Record Forgery=2.5
```

## Sample Output Reports

### Department Friction Coefficient Report (JSON)

```json
{
  "summary": {
    "total_departments": 8,
    "total_cases": 100,
    "avg_friction_overall": 0.312,
    "high_risk_count": 2
  },
  "department_rankings": [
    {"department": "Internal Medicine", "avg_friction": 0.487, "case_count": 18, "risk_level": "High"},
    {"department": "Operating Room", "avg_friction": 0.423, "case_count": 12, "risk_level": "High"},
    {"department": "Laboratory", "avg_friction": 0.251, "case_count": 22, "risk_level": "Medium"}
  ],
  "weights": {
    "step_missing": 0.35,
    "order_violation": 0.30,
    "time_anomaly": 0.20,
    "forgery": 0.15
  }
}
```

### LLM Narrative Report (Mock Template Example)

Report contains the following sections:

- **I. Overall Evaluation**: Explains the department/hospital-wide policy execution status in plain language
- **II. High-Risk Dimension Analysis**: Points out the most severe friction dimensions and their business implications
- **III. Improvement Suggestions**: Provides actionable recommendations for department heads, IT department, and medical affairs office

## FAQ

### Q: Where does the event log export from?

**A:** Most HIS systems support exporting patient trajectory data. Contact your IT department through:
- Direct database query of HIS event tables
- Export archived data from medical record information system
- Capture event logs from integration platform (ESB/message queue)

Field mapping: Use `--department` parameter to specify department column name, use `--case-id` and other parameters to map to CSV column names.

### Q: How to handle event logs without timestamps?

**A:** Current version requires timestamp field for sequence analysis and time anomaly detection. If your data lacks timestamps:
1. Use sequence number field instead (ordered by operation sequence)
2. Add timestamps when generating simulated data
3. Manually supplement time dimension data

### Q: How high is "abnormal" for friction coefficient?

**A:** Reference thresholds are in the Command Reference section above. However, specific thresholds should be adjusted based on actual hospital conditions:
- Tertiary (Grade A) hospitals: Recommend key attention when friction coefficient > 0.3
- Secondary (Grade B) hospitals: Recommend intervention when friction coefficient > 0.4
- Newly established policy execution monitoring: Focus on departments with > 0.5

### Q: Does it support other types of event logs?

**A:** Current version is primarily optimized for inpatient flow (HIS event logs). Outpatient and emergency flows can be adapted by modifying the YAML process definition file.

### Q: Does LLM reporting require additional configuration?

**A:** No. The system has a built-in Mock template report and can generate narrative analysis without calling any external API. To use a real LLM:
1. Install [Ollama](https://ollama.com/): `ollama serve`
2. Pull model: `ollama pull qwen2.5`
3. Configure environment variables or use command-line parameters to specify endpoint

### Q: How to batch analyze multiple departments?

**A:** After specifying the department column name with `--department` parameter, the system automatically groups by department and calculates friction coefficients, outputting all department results to `department_friction.csv` at once.

### Q: What chart output formats?

**A:**
- Static images: PNG format (generated by Matplotlib)
- Interactive images: HTML format (generated by Plotly, if installed)
- Sankey diagrams: `.html` file, viewable interactively in browser

## License

MIT License