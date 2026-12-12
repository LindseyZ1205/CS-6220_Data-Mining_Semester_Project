"""Build the English final report from executed EDA, KDE, and SVD outputs."""

from pathlib import Path
import argparse
import html
import json
from datetime import datetime, timezone

import pandas as pd
from matplotlib import font_manager
from PIL import Image as PILImage
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from common import HERE, SOURCE, COVERAGE, T


REPO = "https://github.com/LindseyZ1205/CS-6220_Data-Mining_Semester_Project"
SOURCES = [
    ("CDC BRFSS 2025 data and codebook", SOURCE),
    ("CDC BRFSS comparability and coverage notes", COVERAGE),
    ("scikit-learn TruncatedSVD", "https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html"),
    ("scikit-learn OneHotEncoder", "https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html"),
    ("SciPy logsumexp", "https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.logsumexp.html"),
]
TITLE = "Sleep, physical activity, and mental-health days"
W = A4[0] - 96


def number(value):
    return f"{int(value):,}"


def percent(value):
    return f"{100 * float(value):.2f}%"


def load_json(name):
    return json.loads((T / name).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--english-font", type=Path)
    args = parser.parse_args()
    regular = args.english_font or Path(font_manager.findfont("DejaVu Sans"))
    bold = Path(font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold")))
    pdfmetrics.registerFont(TTFont("Report", str(regular)))
    pdfmetrics.registerFont(TTFont("ReportBold", str(bold)))
    pdfmetrics.registerFontFamily("Report", normal="Report", bold="ReportBold")

    meta = load_json("analysis_metadata.json")
    kde = load_json("kde_metadata.json")
    svd = load_json("svd_metadata.json")
    sleep = pd.read_csv(T / "sleep_mental.csv").set_index("sleep_group")
    activity = pd.read_csv(T / "sleep_activity.csv").set_index(["sleep_group", "EXERANY2"])
    income = pd.read_csv(T / "income_sleep_mental.csv").set_index(["income_group", "sleep_group"])
    age = pd.read_csv(T / "age_sleep_mental.csv").set_index(["age_group", "sleep_group"])
    flow = pd.read_csv(T / "cleaning_flow.csv")
    missing = pd.read_csv(T / "missingness.csv").set_index("variable")
    kg = pd.read_csv(T / "kde_group_summary.csv")
    kb = pd.read_csv(T / "kde_bandwidth_metrics.csv")
    overlap = pd.read_csv(T / "kde_overlap.csv")
    dims = pd.read_csv(T / "svd_dimension_metrics.csv")
    loadings = pd.read_csv(T / "svd_loadings.csv")
    sensitivity = pd.read_csv(T / "svd_sensitivity.csv")
    benchmark = pd.read_csv(T / "chunk_benchmark.csv").groupby("chunk_size")[["elapsed_seconds", "peak_rss_mb"]].mean()

    def count(stage):
        return int(flow.loc[flow.stage.eq(stage), "n"].iloc[0])

    p = lambda text: ("p", text)
    h = lambda text: ("h", text)
    table = lambda rows, widths: ("t", (rows, widths))
    figure = lambda filename, caption, height: ("i", (filename, caption, height))
    link = lambda label, url: ("l", (label, url))

    variables = [
        ["Field", "Use in this project"],
        ["MENTHLTH", "Outcome: poor-mental-health days in the past 30 days"],
        ["SLEPTIM1; EXERANY2", "Sleep duration and any physical activity outside work"],
        ["_AGEG5YR; INCOME3", "Age and income groups for descriptive comparisons"],
        ["_BMI5; SEXVAR; EDUCA; _SMOKER3", "BMI for KDE; these fields also add context to SVD"],
        ["_STATE; FMONTH; SEQNO", "Record identity, coverage, and split checks; not SVD inputs"],
    ]
    samples = [
        ["Analysis sample", "Records", "Required valid answers"],
        ["Sleep / mental health", number(count("Sleep and mental health")), "Sleep and mental-health days"],
        ["Sleep / activity / mental health", number(int(activity.n.sum())), "Sleep, activity, and mental-health days"],
        ["Income-stratified comparison", number(count("Sleep and mental health within income")), "Sleep, mental-health days, and income"],
        ["Age-stratified comparison", number(count("Sleep and mental health within age")), "Sleep, mental-health days, and age"],
        ["BMI KDE", number(kde["eligible_rows"]), "BMI and mental-health days"],
        ["Sparse SVD", number(svd["eligible_rows"]), "Sleep; other input missingness is handled in training"],
    ]
    kde_rows = [["Mental-health days", "n", "Mean BMI", "Median BMI", "Chosen width"]]
    for row in kg.itertuples():
        kde_rows.append([row.group, number(row.n), f"{row.mean_bmi:.2f}", f"{row.median_bmi:.2f}", f"{row.selected_bandwidth:g}"])
    score_rows = [["Group", "h = 0.5", "h = 1", "h = 2"]]
    for group in kg.group:
        scores = kb[kb.group.eq(group)].set_index("bandwidth")
        score_rows.append([group] + [f"{scores.loc[b, 'validation_mean_log_density']:.4f}" for b in [0.5, 1, 2]])

    selected = int(svd["selected_components"])
    feature_count = int(svd["encoded_features"])
    chosen_dimensions = sorted(set([1, 2, 5, 10, selected, int(dims.components.max())]))
    dim_rows = [["Components", "Train variance", "Holdout variance", "Holdout error"]]
    for k in chosen_dimensions:
        match = dims[dims.components.eq(k)]
        if not len(match):
            continue
        row = match.iloc[0]
        dim_rows.append([str(k), percent(row.train_cumulative_variance), percent(row.holdout_cumulative_variance), f"{row.holdout_relative_error:.4f}"])
    loading_rows = [["Component", "Two largest absolute loadings (signed)"]]
    for component in sorted(loadings.component.unique())[:3]:
        rows = loadings[loadings.component.eq(component)].sort_values("absolute_loading", ascending=False).head(2)
        loading_rows.append([str(int(component)), "; ".join(f"{r.feature}: {r.loading:+.3f}" for r in rows.itertuples())])
    sensitivity_labels = {
        "baseline": "Baseline",
        "alternate_seed": "Different SVD seed",
        "half_numeric_weight": "Half numeric weight",
        "baseline_complete_holdout": "Baseline on complete holdout",
        "complete_training_complete_holdout": "Complete training on same holdout",
    }
    sensitivity_rows = [["Check", "k", "Evaluation n", "Relative error"]]
    for row in sensitivity.itertuples():
        sensitivity_rows.append([sensitivity_labels.get(row.scenario, row.scenario), str(int(row.selected_components)), number(row.n_eval), f"{row.holdout_relative_error:.4f}"])

    short_any = activity.loc[("<6", 1.0), "mean_days"]
    short_none = activity.loc[("<6", 2.0), "mean_days"]
    eight_any = activity.loc[("8", 1.0), "mean_days"]
    eight_none = activity.loc[("8", 2.0), "mean_days"]
    threshold_text = (
        f"The first {selected} components reach the 90% training-variance rule."
        if svd["threshold_met"] else
        f"The fitted range does not reach 90%; {selected} components are retained as the tested maximum."
    )
    widths_text = "; ".join(f"{row.group}: {row.selected_bandwidth:g}" for row in kg.itertuples())
    means_text = ", ".join(f"{row.mean_bmi:.2f} ({row.group})" for row in kg.itertuples())
    pages = [
        ("1. Introduction and data preparation", [
            h(TITLE),
            p("Yingzi Zhang | CS 6220 Data Mining | Final report"),
            p("The main question is how reported poor-mental-health days differ across sleep-duration groups and between people reporting any physical activity outside work and those reporting none. Age and income comparisons check whether the overall pattern also appears within groups. The project describes associations; it does not test whether changing sleep or activity causes better mental health."),
            p("Two course methods add different views. Gaussian kernel density estimation (KDE, Module 3) compares BMI distributions across mental-health-day groups. Sparse singular value decomposition (SVD, Module 4) checks whether behavioral and demographic responses can be represented with fewer features. These are supplementary questions, not a prediction model for mental health."),
            h("Data and selected fields"),
            p(f"The local BRFSS 2025 SAS Transport file has {number(meta['original_records'])} adult survey records and {meta['original_columns']} columns. It is about 800 MB. This is a real survey dataset with unavailable answers and coded categories, not a prepared teaching dataset. The CDC page lists 284 variables; the local reader reports 283, and that difference remains unresolved. Source hashes identify the analyzed files. [1, 2]"),
            table(variables, [175, W - 175]),
            h("Preparation choices"),
            p("The codebook defines MENTHLTH = 88 as zero days. Codes 77 and 99 are unavailable responses, not zero. Raw blanks, unknown answers, and refusals remain separate in the audit. INCOME3 codes 7 and 9 are valid income categories. BMI is divided by 100. Valid sleep answers from 1 to 24 hours are kept, and missing sleep is never filled."),
            p(f"Hashes of all {meta['original_columns']} original fields identify possible exact duplicates, which would then be compared field by field. No exact duplicate, conflicting state/sequence key, or incomplete key was found. All {number(meta['retained_rows'])} records remain. Repeated SEQNO values across states are not removed; (_STATE, SEQNO) is a file key, not a lifelong person ID."),
        ]),
        ("2. Exploratory analysis and computing", [
            p("Each comparison uses the valid fields it needs. A person missing income can remain in the overall sleep comparison. The rows below are separate samples, not sequential exclusions."),
            table(samples, [169, 78, W - 247]),
            h("Sleep, activity, age, and income"),
            p(f"Mean poor-mental-health days are {sleep.loc['<6', 'mean_days']:.2f} for sleep below 6 hours, {sleep.loc['7', 'mean_days']:.2f} for 7 hours, {sleep.loc['8', 'mean_days']:.2f} for 8 hours, and {sleep.loc['>=10', 'mean_days']:.2f} for 10 hours or more. The lowest displayed mean is near 7-8 hours. This is a description of the observed groups, not advice about an optimal sleep duration. Figure A1 shows the overall and available-answer comparisons."),
            p(f"Within the below-6-hour group, the mean is {short_any:.2f} days with any reported activity and {short_none:.2f} without activity. At 8 hours, the corresponding means are {eight_any:.2f} and {eight_none:.2f}. Activity is associated with a difference within these sleep groups, but health, age, income, and other differences may explain some of it. Activity measures participation, not duration or intensity. Figure A2 shows this comparison."),
            p(f"The pattern is not identical across demographic groups. Among people sleeping below 6 hours, the mean is {income.loc[('<25k', '<6'), 'mean_days']:.2f} days in the lowest income band and {income.loc[('>=100k', '<6'), 'mean_days']:.2f} in the highest. For ages 50-64, the means at 7 and 8 hours are {age.loc[('50-64', '7'), 'mean_days']:.2f} and {age.loc[('50-64', '8'), 'mean_days']:.2f}. For ages 18-34, they are {age.loc[('18-34', '7'), 'mean_days']:.2f} and {age.loc[('18-34', '8'), 'mean_days']:.2f}. Separate age and income plots are saved in the repository."),
            p("The repository also contains sleep/activity comparisons separately within age and income bands. These extend the overall activity table; they still do not jointly adjust for age, income, or other differences."),
            p(f"Income responses are unavailable for {missing.loc['INCOME3', 'unavailable_pct']:.2f}% of all records. Available-income and unavailable-income curves are kept separate so that missing answers are visible. These are unweighted respondent summaries. They are not national prevalence estimates or joint age-and-income adjustment."),
            h("How the full data fit in memory"),
            p(f"All {number(meta['original_records'])} rows are read in {meta['chunks_processed']} chunks of at most {number(meta['chunk_size'])} rows. Only 12 working fields are retained. Chunking is not sampling: every source row is covered. Counts and outcome sums are combined before means are calculated."),
            p(f"Two full-data benchmark runs for each of 10,000, 20,000, and 40,000 rows gave equal counts and summaries. At 10,000 rows, the saved mean time is {benchmark.loc[10000, 'elapsed_seconds']:.2f} seconds and mean peak RSS is {benchmark.loc[10000, 'peak_rss_mb']:.1f} MB; at 20,000 rows they are {benchmark.loc[20000, 'elapsed_seconds']:.2f} seconds and {benchmark.loc[20000, 'peak_rss_mb']:.1f} MB. These older local benchmark measurements justify the default; they are not fresh measurements of the KDE/SVD run or a claim of optimal settings."),
        ]),
        ("3. Data mining: Gaussian KDE (Module 3)", [
            h("Question and method"),
            p("KDE asks whether BMI distributions have different shapes among respondents with 0, 1-13, or 14-30 poor-mental-health days. These are response groups, not clinical diagnoses. BMI is a supplementary measure; this comparison does not establish the sleep/activity relationship by itself."),
            p(f"There are {number(kde['eligible_rows'])} records with both observed BMI and mental-health days. Records with either value missing are excluded from this analysis only. A Gaussian curve is centered at each observed BMI. Curves are averaged so that the total density integrates to one. Repeated BMI values are combined with their frequency counts; this is an exact computational shortcut, not sampling or survey weighting."),
            p("Bandwidths of 0.5, 1, and 2 BMI units are compared. A small width reveals more local bumps; a large width gives a smoother curve and can hide detail. Each group's histogram is normalized separately. Figure B1 overlays all three widths, using all eligible records for the final descriptive curves."),
            table(kde_rows, [143, 80, 89, 89, W - 401]),
            h("Bandwidth comparison"),
            p(f"An 80/20 split, stratified by reporting jurisdiction with seed 6220, separates {number(kde['train_rows'])} training records and {number(kde['validation_rows'])} validation records. For each group, a KDE fitted on training records scores that group's validation BMI values. Larger mean log density is better within that group. Stable log-sum calculations avoid numerical underflow. [5]"),
            table(score_rows, [143, (W - 143) / 3, (W - 143) / 3, (W - 143) / 3]),
            p("The best of these three tested widths is recorded for each group, then the displayed density is refitted using all eligible records. Because this 20% portion helps choose the width, it is validation data, not an untouched final test set. Small differences in validation scores should not be treated as strong evidence for a unique correct bandwidth."),
            p(f"The selected widths are {widths_text}. Group mean BMI values are {means_text}. Despite these differences, the selected curves have substantial overlap: the pairwise areas under their pointwise minimum range from {overlap.overlap_area.min():.3f} to {overlap.overlap_area.max():.3f}. This overlap describes the curves; it is not classification accuracy or a significance test."),
            p("A density peak is not a cutoff for health or disease. Gaussian tails extend outside possible BMI values; the full-grid integral is checked, but boundary bias and rounded BMI remain limitations. Conclusions should use broad shape rather than every small peak."),
        ]),
        ("4. Data mining: sparse SVD (Module 4)", [
            h("Inputs and evaluation"),
            p(f"SVD uses {number(svd['eligible_rows'])} records with observed sleep; {number(svd['excluded_missing_sleep'])} records lack sleep and are excluded. Inputs are sleep, BMI, age group, sex, income, education, activity, and smoking. Mental-health days and derived outcome fields are not inputs. The jurisdiction-stratified 80/20 split has {number(svd['train_rows'])} training records and {number(svd['holdout_rows'])} holdout records."),
            p("Preprocessing is fitted on training records only. Sleep and BMI are standardized; missing BMI uses the training median plus a missing indicator. Categorical fields use one-hot encoding with an unavailable category. Unknown holdout categories are handled without learning new categories from the holdout. The encoded matrix stays sparse. [3, 4]"),
            p(f"The eight input fields become {feature_count} encoded features. TruncatedSVD summarizes them with linear combinations. The full sparse matrix is not centered, so this is not centered PCA. The 90% rule uses cumulative training explained variance, not the share of mental-health differences explained. {threshold_text} The encoded dimension falls by {svd['reduction_pct']:.2f}%; dense component scores do not necessarily save storage compared with the sparse input."),
            table(dim_rows, [87, 136, 136, W - 359]),
            p("Explained variance measures variation around feature means. Reconstruction error measures the fraction of the matrix's total norm lost after projection, including its mean structure. These are different quantities. Error is calculated from orthonormal projections and checked against an explicit reconstruction on a small block. The holdout is used to evaluate the training-chosen dimension, not to choose it."),
            h("What the components mean"),
            table(loading_rows, [75, W - 75]),
            p("Component 1 is strongly related to common categories, including any activity outside work and never smoking. Component 2 contrasts BMI with sleep; component 3 combines BMI and sleep in the same direction. These are descriptions of loadings, not named health traits."),
            p(f"Reversing every loading sign preserves a component's direction. Components are not natural groups or mental-health scores. A common category can influence an uncentered component. The relative singular-value gap at the selected cutoff is {100 * svd['selected_cutoff_relative_singular_gap']:.2f}%, so individual directions near that boundary deserve caution even when total retained variance changes little."),
            p("Figure C1 shows the variance/error tradeoff. Figure C2 shows signed loadings. The next page reports seed, feature-weight, and missing-data checks. Neither the 90% threshold nor a low reconstruction error proves a clinical or causal finding."),
        ]),
        ("5. Discussion, checks, and reproducibility", [
            h("Sensitivity checks"),
            table(sensitivity_rows, [238, 36, 99, W - 373]),
            p("The seed check changes the randomized SVD seed on the same split. Its nearly equal results are expected when all candidate directions are fitted; this is not evidence of stability across new samples. The half-numeric-weight check changes the relative importance of sleep and BMI. Its errors use a different feature space and cannot directly rank it against the baseline as a better model."),
            p("The complete-input check fits on complete training records and evaluates on the same complete holdout used for its baseline comparison. Preprocessing is frozen to preserve a common feature space. Each fit chooses its own dimension by the same training 90% rule, so this comparison includes both fitting-sample and dimension-selection changes. It does not remove complete-case selection bias or test every imputation strategy."),
            h("Main interpretation and limitations"),
            p("Sleep-group means differ, activity comparisons add another difference, and age/income groups do not repeat every overall detail. KDE adds a BMI distribution comparison. SVD adds a compact description of mixed behavioral and demographic fields. These methods answer related but separate questions; SVD reconstruction quality is not evidence that sleep or BMI predicts mental-health days."),
            p("All results describe the observed, unweighted sample. Self-report, cross-sectional timing, unavailable responses, incomplete jurisdiction coverage, and unmeasured health or social conditions limit interpretation. Age and income comparisons are descriptive, not a causal adjustment. Next steps could compare age and income jointly and use survey-design methods if population inference is intended. No confidence intervals or significance claims are supplied here."),
            h("Reproducing the results"),
            p("The repository README gives Python dependencies, CDC download instructions, and the script order. The approximately 800 MB raw XPT stays local. The saved audit identifies the exact input files. Scripts regenerate the EDA, KDE and SVD tables, figures, and this report. Earlier exploration_report.pdf and Codewalk notes remain historical materials; final_report.pdf is the current combined report."),
            link("Project repository and reproduction instructions", REPO),
            h("AI use disclosure"),
            p("OpenAI Codex assisted with implementing and testing code, producing figures, and drafting this report and repository documentation. This was substantive assistance. Disclosure does not establish course permission, instructor acceptance, or independent student understanding."),
            link("Full scope of AI assistance", REPO + "/blob/main/AI_USE.md"),
            h("Sources"),
            *[link(f"[{i}] {label}", url) for i, (label, url) in enumerate(SOURCES, 1)],
        ]),
        ("Appendix A. Main descriptive comparisons", [
            figure("sleep_mental.png", "Figure A1. Sleep and mental-health days. Lines use the valid answers needed for each comparison; the income-available and unavailable samples are shown separately.", 280),
            figure("sleep_activity.png", "Figure A2. Sleep and activity. Every mean and percentage uses respondents with valid sleep, activity, and mental-health answers. These are unweighted associations.", 280),
        ]),
        ("Appendix B. Density estimation", [
            figure("kde_bmi.png", "Figure B1. Group-normalized BMI histograms and Gaussian KDEs. All valid BMI/outcome records are used for these descriptive curves. Bandwidths are in BMI units; no survey weights are applied.", 620),
        ]),
        ("Appendix C. SVD evaluation and loadings", [
            figure("svd_evaluation.png", "Figure C1. SVD dimensions, variance, and reconstruction. The selected dimension comes from the training 90% variance rule.", 175),
            figure("svd_loadings.png", "Figure C2. Signed component loadings. Components combine encoded fields and are not diagnoses, clusters, or health scores.", 405),
        ]),
    ]

    styles = {
        "p": ParagraphStyle("Body", fontName="Report", fontSize=9.5, leading=13.1, spaceAfter=7),
        "h": ParagraphStyle("Subheading", fontName="ReportBold", fontSize=10.5, leading=14, spaceBefore=5, spaceAfter=6),
        "title": ParagraphStyle("Title", fontName="ReportBold", fontSize=15, leading=19, spaceAfter=12),
        "cell": ParagraphStyle("Cell", fontName="Report", fontSize=8, leading=10.5),
        "caption": ParagraphStyle("Caption", fontName="Report", fontSize=8.3, leading=11.3, spaceAfter=12),
        "link": ParagraphStyle("Link", fontName="Report", fontSize=8, leading=10.7, spaceAfter=3),
    }

    def paragraph(text, style="p"):
        return Paragraph(html.escape(str(text)), styles[style])

    story = []
    markdown = [f"# {TITLE}", "", "CS 6220 final report. The PDF has five main-text pages followed by a figure appendix.", ""]
    for index, (heading, blocks) in enumerate(pages):
        if index:
            story.append(PageBreak())
        story.append(paragraph(heading, "title"))
        markdown.extend([f"## {heading}", ""])
        for kind, content in blocks:
            if kind in {"p", "h"}:
                story.append(paragraph(content, kind))
                markdown.extend([("### " if kind == "h" else "") + content, ""])
            elif kind == "t":
                rows, widths = content
                rendered = Table([[paragraph(cell, "cell") for cell in row] for row in rows], colWidths=widths, repeatRows=1, hAlign="LEFT")
                rendered.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEABOVE", (0, 0), (-1, 0), .5, colors.HexColor("#657687")),
                    ("LINEBELOW", (0, 0), (-1, 0), .5, colors.HexColor("#657687")),
                    ("LINEBELOW", (0, -1), (-1, -1), .5, colors.HexColor("#657687")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.extend([rendered, Spacer(1, 8)])
                markdown.append("| " + " | ".join(str(c).replace("|", "/") for c in rows[0]) + " |")
                markdown.append("| " + " | ".join("---" for _ in rows[0]) + " |")
                markdown.extend("| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in rows[1:])
                markdown.append("")
            elif kind == "l":
                label, url = content
                story.append(Paragraph(f'<link href="{html.escape(url, quote=True)}" color="#204e70">{html.escape(label)}</link>', styles["link"]))
                markdown.extend([f"[{label}]({url})", ""])
            elif kind == "i":
                filename, caption, maximum_height = content
                path = HERE / "figures" / filename
                with PILImage.open(path) as image:
                    width, height = image.size
                scale = min(W / width, maximum_height / height)
                story.extend([Image(str(path), width=width * scale, height=height * scale), Spacer(1, 7), paragraph(caption, "caption")])
                markdown.extend([f"![{caption}](../figures/{filename})", "", caption, ""])

    def footer(canvas, doc):
        canvas.setFont("Report", 8)
        canvas.setFillColor(colors.HexColor("#58616b"))
        canvas.drawString(48, 25, "CS 6220 | Sleep, activity, and mental-health days")
        canvas.drawRightString(A4[0] - 48, 25, str(doc.page))

    dest = HERE / "documents"
    dest.mkdir(exist_ok=True)
    path = dest / "final_report.pdf"
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=48, rightMargin=48, topMargin=41, bottomMargin=42,
                      title=TITLE, author="Yingzi Zhang (AI assistance disclosed)").build(story, onFirstPage=footer, onLaterPages=footer)
    reader = PdfReader(path)
    texts = [page.extract_text() for page in reader.pages]
    main_pages = next(i for i, text in enumerate(texts) if "Appendix A. Main descriptive comparisons" in text)
    if main_pages > 6:
        raise ValueError(f"Report body is {main_pages} pages; the limit is six.")
    if main_pages != 5:
        raise ValueError(f"Expected five main-text pages; got {main_pages}. Review layout before release.")
    if len(reader.pages) != 8:
        raise ValueError(f"Expected three appendix pages; total is {len(reader.pages)}. Review layout before release.")
    (dest / "final_report.md").write_text("\n".join(markdown), encoding="utf-8")
    (T / "final_report_metadata.json").write_text(json.dumps({
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "body_pages": main_pages,
        "appendix_pages": len(reader.pages) - main_pages,
        "total_pages": len(reader.pages),
        "main_text_limit": 6,
        "repository_link": REPO,
        "language": "English",
        "sources": [{"label": label, "url": url} for label, url in SOURCES],
        "ai_assistance_disclosed": True,
    }, indent=2) + "\n")
    print(f"Built final_report.pdf: {main_pages} main-text pages + {len(reader.pages) - main_pages} figure appendix pages.")


if __name__ == "__main__":
    main()
