# Sleep, physical activity, and mental-health days

CS 6220 final report. The PDF has five main-text pages followed by a figure appendix.

## 1. Introduction and data preparation

### Sleep, physical activity, and mental-health days

Yingzi Zhang | CS 6220 Data Mining | Final report

The main question is how reported poor-mental-health days differ across sleep-duration groups and between people reporting any physical activity outside work and those reporting none. Age and income comparisons check whether the overall pattern also appears within groups. The project describes associations; it does not test whether changing sleep or activity causes better mental health.

Two course methods add different views. Gaussian kernel density estimation (KDE, Module 3) compares BMI distributions across mental-health-day groups. Sparse singular value decomposition (SVD, Module 4) checks whether behavioral and demographic responses can be represented with fewer features. These are supplementary questions, not a prediction model for mental health.

### Data and selected fields

The local BRFSS 2025 SAS Transport file has 356,158 adult survey records and 283 columns. It is about 800 MB. This is a real survey dataset with unavailable answers and coded categories, not a prepared teaching dataset. The CDC page lists 284 variables; the local reader reports 283, and that difference remains unresolved. Source hashes identify the analyzed files. [1, 2]

| Field | Use in this project |
| --- | --- |
| MENTHLTH | Outcome: poor-mental-health days in the past 30 days |
| SLEPTIM1; EXERANY2 | Sleep duration and any physical activity outside work |
| _AGEG5YR; INCOME3 | Age and income groups for descriptive comparisons |
| _BMI5; SEXVAR; EDUCA; _SMOKER3 | BMI for KDE; these fields also add context to SVD |
| _STATE; FMONTH; SEQNO | Record identity, coverage, and split checks; not SVD inputs |

### Preparation choices

The codebook defines MENTHLTH = 88 as zero days. Codes 77 and 99 are unavailable responses, not zero. Raw blanks, unknown answers, and refusals remain separate in the audit. INCOME3 codes 7 and 9 are valid income categories. BMI is divided by 100. Valid sleep answers from 1 to 24 hours are kept, and missing sleep is never filled.

Hashes of all 283 original fields identify possible exact duplicates, which would then be compared field by field. No exact duplicate, conflicting state/sequence key, or incomplete key was found. All 356,158 records remain. Repeated SEQNO values across states are not removed; (_STATE, SEQNO) is a file key, not a lifelong person ID.

## 2. Exploratory analysis and computing

Each comparison uses the valid fields it needs. A person missing income can remain in the overall sleep comparison. The rows below are separate samples, not sequential exclusions.

| Analysis sample | Records | Required valid answers |
| --- | --- | --- |
| Sleep / mental health | 323,552 | Sleep and mental-health days |
| Sleep / activity / mental health | 322,877 | Sleep, activity, and mental-health days |
| Income-stratified comparison | 268,665 | Sleep, mental-health days, and income |
| Age-stratified comparison | 318,532 | Sleep, mental-health days, and age |
| BMI KDE | 318,308 | BMI and mental-health days |
| Sparse SVD | 328,873 | Sleep; other input missingness is handled in training |

### Sleep, activity, age, and income

Mean poor-mental-health days are 9.57 for sleep below 6 hours, 3.45 for 7 hours, 3.15 for 8 hours, and 6.62 for 10 hours or more. The lowest displayed mean is near 7-8 hours. This is a description of the observed groups, not advice about an optimal sleep duration. Figure A1 shows the overall and available-answer comparisons.

Within the below-6-hour group, the mean is 8.73 days with any reported activity and 11.16 without activity. At 8 hours, the corresponding means are 2.84 and 4.28. Activity is associated with a difference within these sleep groups, but health, age, income, and other differences may explain some of it. Activity measures participation, not duration or intensity. Figure A2 shows this comparison.

The pattern is not identical across demographic groups. Among people sleeping below 6 hours, the mean is 12.67 days in the lowest income band and 6.99 in the highest. For ages 50-64, the means at 7 and 8 hours are 3.19 and 3.43. For ages 18-34, they are 5.53 and 4.58. Separate age and income plots are saved in the repository.

The repository also contains sleep/activity comparisons separately within age and income bands. These extend the overall activity table; they still do not jointly adjust for age, income, or other differences.

Income responses are unavailable for 19.95% of all records. Available-income and unavailable-income curves are kept separate so that missing answers are visible. These are unweighted respondent summaries. They are not national prevalence estimates or joint age-and-income adjustment.

### How the full data fit in memory

All 356,158 rows are read in 36 chunks of at most 10,000 rows. Only 12 working fields are retained. Chunking is not sampling: every source row is covered. Counts and outcome sums are combined before means are calculated.

Two full-data benchmark runs for each of 10,000, 20,000, and 40,000 rows gave equal counts and summaries. At 10,000 rows, the saved mean time is 2.44 seconds and mean peak RSS is 470.3 MB; at 20,000 rows they are 2.45 seconds and 498.4 MB. These older local benchmark measurements justify the default; they are not fresh measurements of the KDE/SVD run or a claim of optimal settings.

## 3. Data mining: Gaussian KDE (Module 3)

### Question and method

KDE asks whether BMI distributions have different shapes among respondents with 0, 1-13, or 14-30 poor-mental-health days. These are response groups, not clinical diagnoses. BMI is a supplementary measure; this comparison does not establish the sleep/activity relationship by itself.

There are 318,308 records with both observed BMI and mental-health days. Records with either value missing are excluded from this analysis only. A Gaussian curve is centered at each observed BMI. Curves are averaged so that the total density integrates to one. Repeated BMI values are combined with their frequency counts; this is an exact computational shortcut, not sampling or survey weighting.

Bandwidths of 0.5, 1, and 2 BMI units are compared. A small width reveals more local bumps; a large width gives a smoother curve and can hide detail. Each group's histogram is normalized separately. Figure B1 overlays all three widths, using all eligible records for the final descriptive curves.

| Mental-health days | n | Mean BMI | Median BMI | Chosen width |
| --- | --- | --- | --- | --- |
| 0 days | 187,825 | 28.17 | 27.32 | 0.5 |
| 1-13 days | 84,416 | 28.51 | 27.37 | 0.5 |
| 14-30 days | 46,067 | 29.67 | 28.29 | 0.5 |

### Bandwidth comparison

An 80/20 split, stratified by reporting jurisdiction with seed 6220, separates 254,646 training records and 63,662 validation records. For each group, a KDE fitted on training records scores that group's validation BMI values. Larger mean log density is better within that group. Stable log-sum calculations avoid numerical underflow. [5]

| Group | h = 0.5 | h = 1 | h = 2 |
| --- | --- | --- | --- |
| 0 days | -3.1146 | -3.1154 | -3.1221 |
| 1-13 days | -3.2165 | -3.2169 | -3.2233 |
| 14-30 days | -3.3666 | -3.3672 | -3.3716 |

The best of these three tested widths is recorded for each group, then the displayed density is refitted using all eligible records. Because this 20% portion helps choose the width, it is validation data, not an untouched final test set. Small differences in validation scores should not be treated as strong evidence for a unique correct bandwidth.

The selected widths are 0 days: 0.5; 1-13 days: 0.5; 14-30 days: 0.5. Group mean BMI values are 28.17 (0 days), 28.51 (1-13 days), 29.67 (14-30 days). Despite these differences, the selected curves have substantial overlap: the pairwise areas under their pointwise minimum range from 0.882 to 0.946. This overlap describes the curves; it is not classification accuracy or a significance test.

A density peak is not a cutoff for health or disease. Gaussian tails extend outside possible BMI values; the full-grid integral is checked, but boundary bias and rounded BMI remain limitations. Conclusions should use broad shape rather than every small peak.

## 4. Data mining: sparse SVD (Module 4)

### Inputs and evaluation

SVD uses 328,873 records with observed sleep; 27,285 records lack sleep and are excluded. Inputs are sleep, BMI, age group, sex, income, education, activity, and smoking. Mental-health days and derived outcome fields are not inputs. The jurisdiction-stratified 80/20 split has 263,098 training records and 65,775 holdout records.

Preprocessing is fitted on training records only. Sleep and BMI are standardized; missing BMI uses the training median plus a missing indicator. Categorical fields use one-hot encoding with an unavailable category. Unknown holdout categories are handled without learning new categories from the holdout. The encoded matrix stays sparse. [3, 4]

The eight input fields become 47 encoded features. TruncatedSVD summarizes them with linear combinations. The full sparse matrix is not centered, so this is not centered PCA. The 90% rule uses cumulative training explained variance, not the share of mental-health differences explained. The first 23 components reach the 90% training-variance rule. The encoded dimension falls by 51.06%; dense component scores do not necessarily save storage compared with the sparse input.

| Components | Train variance | Holdout variance | Holdout error |
| --- | --- | --- | --- |
| 1 | 1.57% | 1.58% | 0.8539 |
| 2 | 19.56% | 19.41% | 0.7727 |
| 5 | 50.82% | 50.81% | 0.6031 |
| 10 | 70.61% | 70.62% | 0.4659 |
| 23 | 90.10% | 90.07% | 0.2709 |
| 47 | 100.00% | 100.00% | 0.0000 |

Explained variance measures variation around feature means. Reconstruction error measures the fraction of the matrix's total norm lost after projection, including its mean structure. These are different quantities. Error is calculated from orthonormal projections and checked against an explicit reconstruction on a small block. The holdout is used to evaluate the training-chosen dimension, not to choose it.

### What the components mean

| Component | Two largest absolute loadings (signed) |
| --- | --- |
| 1 | EXERANY2_1: +0.553; _SMOKER3_4: +0.443 |
| 2 | _BMI5_scaled: +0.727; SLEPTIM1_scaled: -0.673 |
| 3 | SLEPTIM1_scaled: +0.736; _BMI5_scaled: +0.670 |

Component 1 is strongly related to common categories, including any activity outside work and never smoking. Component 2 contrasts BMI with sleep; component 3 combines BMI and sleep in the same direction. These are descriptions of loadings, not named health traits.

Reversing every loading sign preserves a component's direction. Components are not natural groups or mental-health scores. A common category can influence an uncentered component. The relative singular-value gap at the selected cutoff is 0.57%, so individual directions near that boundary deserve caution even when total retained variance changes little.

Figure C1 shows the variance/error tradeoff. Figure C2 shows signed loadings. The next page reports seed, feature-weight, and missing-data checks. Neither the 90% threshold nor a low reconstruction error proves a clinical or causal finding.

## 5. Discussion, checks, and reproducibility

### Sensitivity checks

| Check | k | Evaluation n | Relative error |
| --- | --- | --- | --- |
| Baseline | 23 | 65,775 | 0.2709 |
| Different SVD seed | 23 | 65,775 | 0.2709 |
| Half numeric weight | 26 | 65,775 | 0.2505 |
| Baseline on complete holdout | 23 | 51,310 | 0.2592 |
| Complete training on same holdout | 22 | 51,310 | 0.2568 |

The seed check changes the randomized SVD seed on the same split. Its nearly equal results are expected when all candidate directions are fitted; this is not evidence of stability across new samples. The half-numeric-weight check changes the relative importance of sleep and BMI. Its errors use a different feature space and cannot directly rank it against the baseline as a better model.

The complete-input check fits on complete training records and evaluates on the same complete holdout used for its baseline comparison. Preprocessing is frozen to preserve a common feature space. Each fit chooses its own dimension by the same training 90% rule, so this comparison includes both fitting-sample and dimension-selection changes. It does not remove complete-case selection bias or test every imputation strategy.

### Main interpretation and limitations

Sleep-group means differ, activity comparisons add another difference, and age/income groups do not repeat every overall detail. KDE adds a BMI distribution comparison. SVD adds a compact description of mixed behavioral and demographic fields. These methods answer related but separate questions; SVD reconstruction quality is not evidence that sleep or BMI predicts mental-health days.

All results describe the observed, unweighted sample. Self-report, cross-sectional timing, unavailable responses, incomplete jurisdiction coverage, and unmeasured health or social conditions limit interpretation. Age and income comparisons are descriptive, not a causal adjustment. Next steps could compare age and income jointly and use survey-design methods if population inference is intended. No confidence intervals or significance claims are supplied here.

### Reproducing the results

The repository README gives Python dependencies, CDC download instructions, and the script order. The approximately 800 MB raw XPT stays local. The saved audit identifies the exact input files. Scripts regenerate the EDA, KDE and SVD tables, figures, and this report. Earlier exploration_report.pdf and Codewalk notes remain historical materials; final_report.pdf is the current combined report.

[Project repository and reproduction instructions](https://github.com/LindseyZ1205/CS-6220_Data-Mining_Semester_Project)

### AI use disclosure

OpenAI Codex assisted with implementing and testing code, producing figures, and drafting this report and repository documentation. This was substantive assistance. Disclosure does not establish course permission, instructor acceptance, or independent student understanding.

[Full scope of AI assistance](https://github.com/LindseyZ1205/CS-6220_Data-Mining_Semester_Project/blob/main/AI_USE.md)

### Sources

[[1] CDC BRFSS 2025 data and codebook](https://www.cdc.gov/brfss/annual_data/annual_2025.html)

[[2] CDC BRFSS comparability and coverage notes](https://www.cdc.gov/brfss/annual_data/2025/pdf/Compare_2025-508.pdf)

[[3] scikit-learn TruncatedSVD](https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html)

[[4] scikit-learn OneHotEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html)

[[5] SciPy logsumexp](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.logsumexp.html)

## Appendix A. Main descriptive comparisons

![Figure A1. Sleep and mental-health days. Lines use the valid answers needed for each comparison; the income-available and unavailable samples are shown separately.](../figures/sleep_mental.png)

Figure A1. Sleep and mental-health days. Lines use the valid answers needed for each comparison; the income-available and unavailable samples are shown separately.

![Figure A2. Sleep and activity. Every mean and percentage uses respondents with valid sleep, activity, and mental-health answers. These are unweighted associations.](../figures/sleep_activity.png)

Figure A2. Sleep and activity. Every mean and percentage uses respondents with valid sleep, activity, and mental-health answers. These are unweighted associations.

## Appendix B. Density estimation

![Figure B1. Group-normalized BMI histograms and Gaussian KDEs. All valid BMI/outcome records are used for these descriptive curves. Bandwidths are in BMI units; no survey weights are applied.](../figures/kde_bmi.png)

Figure B1. Group-normalized BMI histograms and Gaussian KDEs. All valid BMI/outcome records are used for these descriptive curves. Bandwidths are in BMI units; no survey weights are applied.

## Appendix C. SVD evaluation and loadings

![Figure C1. SVD dimensions, variance, and reconstruction. The selected dimension comes from the training 90% variance rule.](../figures/svd_evaluation.png)

Figure C1. SVD dimensions, variance, and reconstruction. The selected dimension comes from the training 90% variance rule.

![Figure C2. Signed component loadings. Components combine encoded fields and are not diagnoses, clusters, or health scores.](../figures/svd_loadings.png)

Figure C2. Signed component loadings. Components combine encoded fields and are not diagnoses, clusters, or health scores.
