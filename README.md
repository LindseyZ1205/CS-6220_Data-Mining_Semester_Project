# Sleep duration and mental health

This CS 6220 project studies sleep, physical activity, and self-reported mental health using BRFSS 2025. It also compares patterns within income and age groups.

## Project files

| File | Contents |
| --- | --- |
| `documents/exploration_report.pdf` | Exploration report with variable selection, cleaning checks, benchmarks, and four figures |
| `documents/progress_summary.pdf` | Short progress summary |
| `documents/Sleep_Mental_Health_Codewalk.ipynb` | Saved summary notes and three figures for the codewalk |
| `tables/variable_selection.csv` | Meanings, roles, and selection reasons for the 12 working fields |
| `tables/variable_inventory.csv` | Selection decisions and raw missingness for all 283 columns |
| `tables/coding_audit.csv` | Codebook values, conversion rules, and frequency checks |
| `tables/cleaning_flow.csv` | Record counts and valid samples for each analysis |
| `tables/duplicate_audit.json` | Exact-duplicate and combined-key checks |
| `tables/record_decisions.csv` | Record decisions; this run has no removals or conflicts |
| `tables/chunk_benchmark.csv` | Two full-data benchmark runs for each of three chunk sizes |
| `tables/chunk_coverage.csv` | Continuous source-row ranges for all chunks |
| `tables/state_coverage.csv` | Source, retained, and valid-analysis counts by jurisdiction |
| `tables/verification.json` | Independent verification results and file fingerprints |

Other summary tables and source information are in `tables/`. The four exploratory figures are in `figures/`. Analysis and verification scripts are in `scripts/`.

## Analysis choices

The working table has 12 fields:

- Main analysis: MENTHLTH, SLEPTIM1, EXERANY2, INCOME3, and _AGEG5YR.
- Additional variables: SEXVAR, EDUCA, _BMI5, and _SMOKER3.
- Record identity and coverage: _STATE, FMONTH, and SEQNO.

Each analysis uses valid answers for the fields it needs. A field missing from one plot is not removed from the overall study.

The results describe an unweighted sample. Age and income are examined separately, not jointly adjusted. The results do not estimate national population averages or show causal effects.

Variable selection follows the research question, codebook meanings, and data availability. No correlation cutoff was used. The other 271 columns are outside this working table; this does not mean they are unrelated to sleep or mental health.

MENTHLTH=88 becomes zero days. Codes 77 and 99, and raw blanks, are audited separately and marked unavailable. INCOME3 codes 7 and 9 are valid categories. Missing sleep is not filled, and all valid reports from 1 to 24 hours are retained.

Row hashes use all 283 original columns to find possible duplicates. Any candidates are compared column by column. The earliest exact duplicate is kept. Repeated sequence numbers across states are retained. Conflicting or incomplete combined keys stop the analysis for review. No records were removed in this dataset.

Chunk sizes of 10,000, 20,000, and 40,000 rows were each tested twice on the full dataset. The default is 10,000 rows because the saved benchmark showed lower peak memory with similar elapsed time. All records are processed; chunking is not sampling.

## Data source and download

Download the SAS Transport dataset and codebook from the [CDC BRFSS 2025 page](https://www.cdc.gov/brfss/annual_data/annual_2025.html). Unzip them into the repository's `data/` directory:

```text
data/
  LLCP2025.XPT
  codebook25_llcp-v2-508.html
```

The reader also accepts the original XPT filename with a trailing space. Keep exactly one unzipped XPT file in the input directory.

The raw XPT is about 800 MB and stays local. Raw inputs are excluded from Git by `.gitignore`. The instructor's project-guidelines PDF is not required to run the project.

The local file has 356,158 records and 283 columns. The CDC page lists 284 variables; the reason for this difference remains unconfirmed. Input fingerprints are recorded in `tables/source_manifest.json`.

See the [CDC comparability and coverage notes](https://www.cdc.gov/brfss/annual_data/2025/pdf/Compare_2025-508.pdf) for survey coverage details.

## Run the project

Use Python 3.12 on macOS or Linux. Run these commands from the repository root:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/analyze.py
.venv/bin/python scripts/benchmark.py
.venv/bin/python scripts/make_figures.py
.venv/bin/python scripts/build_documents.py
.venv/bin/python scripts/verify.py
```

If the inputs are already in another local directory, set this variable before running the scripts:

```bash
export BRFSS_DATA_DIR="/path/to/brfss-inputs"
```

To use 20,000-row chunks:

```bash
.venv/bin/python scripts/analyze.py --chunk-size 20000
```

`benchmark.py` starts a separate process for each of six full-data runs. `common.py` contains shared coding rules and record checks. Peak RSS is converted to decimal MB using the correct units for macOS and Linux.

The PDF generator uses macOS Times New Roman by default. On another system, provide an installed font:

```bash
.venv/bin/python scripts/build_documents.py --english-font /path/to/font.ttf
```

The reports, figures, and benchmark measurements are saved project results. `verification.json` records the latest independent check; it does not mean every report was regenerated. New analysis and verification runs record their UTC date.
