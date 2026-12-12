# Sleep duration and mental health

This CS 6220 project studies sleep, physical activity, and self-reported mental health using BRFSS 2025. It also compares patterns within income and age groups.

The final analysis includes descriptive comparisons, Gaussian kernel density
estimation (Module 3), and sparse truncated SVD (Module 4). KDE compares BMI
distributions across mental-health-day groups. SVD evaluates how well the
selected behavioral and demographic fields can be represented with fewer
dimensions. These two supplementary analyses do not establish a causal sleep
effect or a mental-health prediction model.

Start with the [final report](documents/final_report.pdf) or its
[English Markdown version](documents/final_report.md).
See [AI assistance disclosure](AI_USE.md) before using this work for a course
submission. The disclosure records substantive code and writing assistance;
it does not imply instructor permission or acceptance.

## Main findings

- Sleep groups below 6 hours and at least 10 hours report more poor-mental-health
  days than the 7-8-hour groups in this unweighted sample. Activity, age, and
  income comparisons add context; these are associations, not causal effects.
- The three BMI KDEs overlap substantially. Bandwidth 0.5 has the best validation
  score among the three choices, but its advantage over 1 is small.
- Eight SVD input fields expand to 47 encoded columns. Keeping 23 components
  retains 90.07% of holdout predictor variance. This is not mental-health
  prediction accuracy, and dense scores use more storage than the sparse input.

The analysis was also rerun from empty table and figure folders. All 31 compared
numerical CSV tables matched within the recorded tolerance; benchmark runtimes
are machine-dependent and were not compared. See `tables/reproduction_check.json`.

## Project files

| File | Contents |
| --- | --- |
| `documents/final_report.pdf` | Final analysis report, with a figure appendix |
| `documents/final_report.md` | Editable English report with the same findings |
| `tables/kde_bandwidth_metrics.csv` | Validation log-density comparison for BMI bandwidths 0.5, 1, and 2 |
| `tables/svd_dimension_metrics.csv` | Training and held-out variance and reconstruction measures by dimension |
| `tables/svd_sensitivity.csv` | SVD sensitivity to seed and numeric feature scaling |
| `tables/final_verification.json` | Numerical, artifact, and report checks for the final extension |
| `documents/exploration_report.pdf` | Earlier 9-page EDA report; retained as historical context, not the final submission report |
| `documents/progress_summary.pdf` | Earlier codewalk progress summary |
| `documents/Sleep_Mental_Health_Codewalk.ipynb` | Earlier codewalk notes and saved figures; does not execute the new methods |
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

Other summary tables and source information are in `tables/`. EDA, KDE, and SVD
figures are in `figures/`. Analysis and verification scripts are in `scripts/`.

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
.venv/bin/python scripts/extended_eda.py
.venv/bin/python scripts/kde_analysis.py
.venv/bin/python scripts/svd_analysis.py
.venv/bin/python scripts/build_final_report.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/verify_final.py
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

The first five commands after dependency installation reproduce the original
EDA and historical reports. The following commands add the final methods and
report, run focused numerical tests, and verify the resulting artifacts. The
last EDA verification also refreshes fingerprints of all saved outputs.
`verification.json` checks the original data audit; `final_verification.json`
checks the extension. Neither file is a grading or course-policy approval.

The reports, figures, and benchmark measurements are saved project results.
Running verification alone does not regenerate a report. New analysis and
verification runs record their UTC date. The raw inputs and respondent-level
matrices stay local; the repository contains only code, aggregates, and figures.

## Method choices and evaluation

- **KDE:** Keep valid BMI and mental-health answers. Compare 0, 1-13, and 14-30
  poor-mental-health days, which are descriptive groups rather than diagnoses.
  Combine repeated BMI values by their counts; this is exactly the same
  empirical distribution as using every eligible record, not a sample. Each
  group has a Gaussian KDE at bandwidths 0.5, 1, and 2 BMI units. An 80/20 split,
  stratified by jurisdiction with seed 6220, supplies training and validation
  data. The validation scores compare bandwidths; they are not an untouched
  final-test estimate. The displayed descriptive curves use all eligible rows.
- **SVD:** Keep observed sleep and use sleep and BMI as numerical inputs, plus
  age, sex, income, education, activity, and smoking as categorical inputs.
  Only training rows determine the BMI median, numerical scaling, and one-hot
  categories. BMI has a missing indicator, and missing categories are explicit.
  Mental-health days, derived outcomes, record IDs, and jurisdiction are excluded
  from the representation. The 80/20 jurisdiction-stratified split uses seed
  6220. The initial choice keeps the smallest evaluated number of components
  reaching 90% training explained variance. Held-out reconstruction and variance
  describe the retained representation; they do not measure clinical accuracy.
  TruncatedSVD does not center the entire sparse matrix, so explained variance
  and retained uncentered squared-matrix energy are reported separately.
- **Scope:** All current analyses are unweighted. They describe this sample,
  not national prevalence. KDE is supplementary BMI exploration; SVD is a
  representation check. Sleep/activity outcome comparisons remain explicit
  descriptive tables, including separate age and income stratifications.

Implementation references: [scikit-learn TruncatedSVD](https://scikit-learn.org/1.7/modules/generated/sklearn.decomposition.TruncatedSVD.html),
[OneHotEncoder](https://scikit-learn.org/1.7/modules/generated/sklearn.preprocessing.OneHotEncoder.html),
and [SciPy logsumexp](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.logsumexp.html).
