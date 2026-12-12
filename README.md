# Sleep duration and mental health

2025 BRFSS 睡眠、活动与心理健康数据分析，补充收入和年龄分组。

## 文件

| 文件 | 内容 |
| --- | --- |
| `documents/exploration_report.pdf` | 英文分析报告，含变量选择、编码、记录核查、计算实测、四张图和技术方案 |
| `documents/progress_summary.pdf` | 英文简短进展摘要 |
| `documents/discussion_notes_zh.pdf` | 按研究流程组织的中文讨论材料 |
| `tables/variable_selection.csv` | 12 个工作字段的含义、作用和保留理由 |
| `tables/variable_inventory.csv` | 全部 283 列的含义、选择去向、理由和原始空白比例 |
| `tables/coding_audit.csv` | 12 个字段的当年代码本值、转换和逐项频数核对 |
| `tables/cleaning_flow.csv` | 原始人数、编码处理、去重和各分析的有效人数 |
| `tables/duplicate_audit.json` | 整行重复、联合键冲突、缺键和跨州编号重复统计 |
| `tables/record_decisions.csv` | 删除或待核查记录的源行、保留源行、处理及依据；本次无此类记录，只有表头 |
| `tables/chunk_benchmark.csv` | 三种块大小各两次的全量耗时与进程峰值内存 |
| `tables/chunk_coverage.csv` | 全量分块的连续源行范围 |
| `tables/state_coverage.csv` | 各地区源记录、保留记录和分析有效人数 |
| `tables/verification.json` | 独立核查结果与文件指纹 |

其他分组表、描述统计和来源信息位于 `tables/`，四张图位于 `figures/`。

## 分析口径

12 个工作字段中，5 个主要分析变量为 MENTHLTH、SLEPTIM1、EXERANY2、INCOME3、_AGEG5YR；4 个补充变量为 SEXVAR、EDUCA、_BMI5、_SMOKER3；3 个识别或覆盖字段为 _STATE、FMONTH、SEQNO。各图仅要求自身所需字段有效。收入或年龄未出现在某张图中，不意味着已从整体研究中排除。

结果为未加权样本描述。收入和年龄目前分别分组，尚未同时调整；均值、比例和组间差异不作全国总体或因果解释。

变量选择基于研究问题、2025 代码本含义和已观察到的数据可用性，没有使用相关系数阈值。其余 271 列的排除指本次工作表的范围；不代表已证明它们与睡眠或心理健康无关。

MENTHLTH 的 88 转为 0；77、99 和原始空白分别审计后标记不可用。INCOME3 的 7、9 是有效档位。睡眠不填补，代码本允许的 1–24 小时全部保留。

全 283 列的行哈希只用于定位完全重复候选，候选须再逐列核实。完全相同记录保留最早源行；跨州序号重复保留；同州同序号但内容不同或缺键时停止分析，输出待核查记录。本次没有删除或冲突记录。

对 10,000、20,000、40,000 行块各做两次全量实测，默认采用峰值内存较低、耗时接近的 10,000 行设置。没有抽样。时间、峰值 RSS、测试范围和缓存限制见报告及 `compute_environment.json`。

## 输入和来源

从 [CDC 2025 BRFSS 数据与文档](https://www.cdc.gov/brfss/annual_data/annual_2025.html) 下载 SAS Transport 数据和 codebook，解压后放入仓库的 `data/` 目录：

- `LLCP2025.XPT`；原本地文件名末尾带空格的 `LLCP2025.XPT ` 也支持。
- `codebook25_llcp-v2-508.html`。

约 800 MB 的原始 XPT 仅保留在本地，不上传到 GitHub。`data/` 中的输入文件已通过 `.gitignore` 排除。课程项目说明 PDF 不是运行所需输入。

[CDC 2025 BRFSS 数据与文档](https://www.cdc.gov/brfss/annual_data/annual_2025.html)

[CDC 2025 可比性与采集覆盖说明](https://www.cdc.gov/brfss/annual_data/2025/pdf/Compare_2025-508.pdf)

本地读取为 283 列，CDC 页面列出 284 个变量，差异原因尚未确认。

## 运行

使用 Python 3.12，从本仓库根目录运行（macOS 或 Linux）：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/analyze.py
.venv/bin/python scripts/benchmark.py
.venv/bin/python scripts/make_figures.py
.venv/bin/python scripts/build_documents.py
.venv/bin/python scripts/verify.py
```

如果原始输入已在其他本地目录，可先设置 `BRFSS_DATA_DIR`，无需移动或重新下载：

```bash
export BRFSS_DATA_DIR="/path/to/brfss-inputs"
```

`analyze.py --chunk-size 20000` 可使用 20,000 行块进行全量读取。`benchmark.py` 为每次测试启动独立进程，约运行六次完整读取。脚本默认使用 `data/`，也可使用 `BRFSS_DATA_DIR` 指定的输入目录；`common.py` 提供共享的字段规则及记录核查函数。

当前报告、图和 benchmark 数值是已有分析的保存结果；`verification.json` 记录最近的独立核查，不代表所有报告都重新生成。以后运行分析会记录当次 UTC 日期。

PDF 默认使用 macOS Times New Roman 和 Arial Unicode。其他系统可通过 `build_documents.py --english-font /path/to/font.ttf --chinese-font /path/to/chinese.ttf` 指定字体。峰值 RSS 的单位按 macOS 与 Linux 分别转换为十进制 MB。
