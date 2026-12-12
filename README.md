# Sleep, physical activity, and mental health

CS 6220 Data Mining semester project by Yingzi Zhang.

## Research question

How do poor-mental-health days differ across sleep groups and physical-activity groups? Do the patterns also appear within age and income groups?

This repository contains the current exploration and preprocessing work. It is not the final project report. KDE and SVD are not implemented in this version.

## Dataset

The project uses the public [CDC BRFSS 2025 dataset and codebook](https://www.cdc.gov/brfss/annual_data/annual_2025.html).

- The local file has 356,158 survey records and 283 columns.
- Twelve fields are retained for the working table. The main fields are sleep, mental-health days, physical activity, age, and income.
- The CDC download page lists 284 variables. The difference from the local file has not been resolved.
- The raw file is about 800 MB and is not stored in Git. See [data setup](data/README.md).

The results describe this unweighted sample. They do not show causation or estimate national population averages. Age and income are examined separately, not jointly adjusted.

## Current work

- Read the whole dataset in chunks. This is not sampling.
- Check missing values and special codes against the codebook.
- Convert MENTHLTH=88 to zero days; treat 77 and 99 as unavailable.
- Keep valid income codes 7 and 9. Do not fill missing sleep values.
- Check full-row duplicates and the combined (_STATE, SEQNO) key.
- Compare sleep and mental health overall and within age and income groups.
- Check whether summaries differ when income is available or missing.

The main sleep/mental-health comparison includes 323,552 records. Short and long sleep groups report more poor-mental-health days in these sample summaries. The pattern also differs across age and income groups.

## Files

| Location | Contents |
| --- | --- |
| [scripts](scripts/) | Analysis, plotting, benchmarking, document generation, and verification |
| [tables](tables/) | Summary statistics, variable selection, cleaning audits, and benchmark records |
| [figures](figures/) | Four exploratory figures |
| [Exploration report](documents/exploration_report.pdf) | Detailed exploration report, not the final six-page report |
| [Progress summary](documents/progress_summary.pdf) | Short project update |
| [Codewalk notebook](documents/Sleep_Mental_Health_Codewalk.ipynb) | Saved summary notes and three embedded figures; it does not rerun the raw-data analysis |
| [Discussion notes](documents/discussion_notes_zh.pdf) | Optional Chinese study notes |

The report, figures, and benchmark measurements are saved snapshots from the existing project. `tables/verification.json` records the latest verification run; it does not mean all snapshots were newly generated.

## Run the project

Use Python 3.12 on macOS or Linux. The memory measurements use the Unix `resource` module.

```bash
git clone https://github.com/LindseyZ1205/CS-6220_Data-Mining_Semester_Project.git
cd CS-6220_Data-Mining_Semester_Project
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Download and unzip the two inputs listed in [data/README.md](data/README.md), then run:

```bash
python scripts/analyze.py
python scripts/make_figures.py
```

The default chunk size is 10,000 rows. To use another size:

```bash
python scripts/analyze.py --chunk-size 20000
```

If the inputs are already in another folder, set the folder before running any script:

```bash
export BRFSS_DATA_DIR="/path/to/brfss-inputs"
```

To rerun the six full-data benchmark passes, regenerate documents, and verify the results:

```bash
python scripts/benchmark.py
python scripts/build_documents.py
python scripts/verify.py
```

Document generation uses macOS fonts by default. On another system, provide installed fonts with English and Chinese support:

```bash
python scripts/build_documents.py --english-font /path/to/english.ttf --chinese-font /path/to/chinese.ttf
```

The verification script checks the current dataset and exploration outputs, including the existing PDF layout. It will need updating when the project adds new methods or changes the reports.

## Next steps

Compare sleep and activity together within demographic groups, review the missing-income comparisons, and complete the course-method analysis and final report. These are planned extensions, not completed results.

## Sources

- [CDC BRFSS 2025 data and documentation](https://www.cdc.gov/brfss/annual_data/annual_2025.html)
- [CDC 2025 comparability and coverage notes](https://www.cdc.gov/brfss/annual_data/2025/pdf/Compare_2025-508.pdf)

The raw data and instructor handouts are not included. Input fingerprints are listed in `tables/source_manifest.json`.
