"""从核查表与图形生成英文报告、进展摘要和中文讨论材料。"""
from pathlib import Path
import argparse, html, json
import pandas as pd
from PIL import Image as PILImage
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Image,Spacer,PageBreak
from common import *
W=A4[0]-108

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--english-font',type=Path,default=Path('/System/Library/Fonts/Supplemental/Times New Roman.ttf'));ap.add_argument('--chinese-font',type=Path,default=Path('/Library/Fonts/Arial Unicode.ttf'));a=ap.parse_args()
    pdfmetrics.registerFont(TTFont('English',str(a.english_font)));pdfmetrics.registerFont(TTFont('Chinese',str(a.chinese_font)))
    meta=json.loads((T/'analysis_metadata.json').read_text());bench=pd.read_csv(T/'chunk_benchmark.csv');flow=pd.read_csv(T/'cleaning_flow.csv');sel=pd.read_csv(T/'variable_selection.csv');coding=pd.read_csv(T/'coding_audit.csv',keep_default_na=False)
    overall=pd.read_csv(T/'sleep_mental.csv').set_index('sleep_group'); inc=pd.read_csv(T/'income_sleep_mental.csv').set_index(['income_group','sleep_group']); age=pd.read_csv(T/'age_sleep_mental.csv').set_index(['age_group','sleep_group']); incsleep=pd.read_csv(T/'income_sleep.csv').set_index(['income_group','sleep_group'])
    N=lambda stage:int(flow.loc[flow.stage.eq(stage),'n'].iloc[0])
    def p(s):return ('p',s)
    def h(s):return ('h',s)
    def table(rows,widths):return ('t',(rows,widths))
    def figure(name,height=205):return ('i',(name,height))
    def link(label,url):return ('l',(label,url))
    def rowcount(var,code):return int(coding.loc[coding.variable.eq(var)&coding.raw_value_or_range.eq(code),'observed_n'].iloc[0])
    def footer(canvas,doc):
        canvas.setFont('English',9);canvas.drawRightString(A4[0]-54,28,str(doc.page))
    def build(name,pages,zh=False):
        font='Chinese' if zh else 'English';size=10 if zh else 10.5
        body=ParagraphStyle('body',fontName=font,fontSize=size,leading=15.5 if zh else 14.5,spaceAfter=8,wordWrap='CJK' if zh else None)
        title=ParagraphStyle('title',parent=body,fontSize=16,leading=22,spaceAfter=12)
        sub=ParagraphStyle('sub',parent=body,fontSize=12,leading=17,spaceAfter=6)
        cell=ParagraphStyle('cell',parent=body,fontSize=8.7,leading=11.5,spaceAfter=0)
        para=lambda text,style:Paragraph(html.escape(str(text)),style)
        story=[]
        for idx,(heading,blocks) in enumerate(pages):
            if idx:story.append(PageBreak())
            story.append(para(heading,title))
            for kind,val in blocks:
                if kind in ['p','h']:story.append(para(val,body if kind=='p' else sub))
                elif kind=='t':
                    rows,widths=val;t=Table([[para(c,cell) for c in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
                    # 表格只用边线区分表头和表尾，不设底色。
                    t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LINEABOVE',(0,0),(-1,0),.6,'black'),('LINEBELOW',(0,0),(-1,0),.5,'black'),('LINEBELOW',(0,-1),(-1,-1),.5,'black'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4)]));story.extend([t,Spacer(1,9)])
                elif kind=='i':
                    fig_name,maxh=val;path=HERE/'figures'/f'{fig_name}.png'
                    with PILImage.open(path) as im:w,hh=im.size
                    scale=min(W/w,maxh/hh);story.extend([Image(str(path),width=w*scale,height=hh*scale),Spacer(1,8)])
                elif kind=='l':
                    label,url=val;story.append(Paragraph(f'<link href="{html.escape(url,quote=True)}">{html.escape(label)}</link>',body))
        SimpleDocTemplate(str(HERE/'documents'/name),pagesize=A4,leftMargin=54,rightMargin=54,topMargin=43,bottomMargin=43,title=pages[0][0],author='').build(story,onFirstPage=footer,onLaterPages=footer)
    # 每个分析的样本量单独呈现，后几行不是依次删减的清洗步骤。
    flowrows=[['Stage / analysis','Records','Excluded from retained']]+[[r.stage,f'{r.n:,}',f'{r.excluded_from_retained:,}'] for _,r in flow.iterrows()]
    primary=sel[sel.variable.isin(PRIMARY)];other=sel[~sel.variable.isin(PRIMARY)]
    selection_rows=lambda frame:[['Field / meaning','Role','Reason']]+[[r.variable+' / '+r.meaning,r.role,r.reason] for _,r in frame.iterrows()]
    excludes=pd.read_csv(T/'variable_inventory.csv').set_index('variable')
    exnames=['_MENT14D','_TOTINDA','_INCOMG1','_AGE_G','ADDEPEV3','EMPLOY1']
    exrows=[['Deferred / alternative field','Reason']]+[[k,excludes.loc[k,'reason']] for k in exnames]
    coderows=[['Field','Valid raw values','Unavailable codes','Conversion']]
    for k,v,missing,change in [('MENTHLTH','1-30; 88','77; 99; blank','88 -> 0 days'),('SLEPTIM1','1-24','77; 99; blank','Keep valid hours'),('EXERANY2','1-2','7; 9; blank','Keep categories'),('_AGEG5YR','1-13','14; blank','Four display bands'),('SEXVAR','1-2','blank','Keep categories'),('INCOME3','1-11','77; 99; blank','Four display bands'),('EDUCA','1-6','9; blank','Keep categories'),('_BMI5','1-9999','blank','Divide by 100'),('_SMOKER3','1-4','9; blank','Keep categories')]:coderows.append([k,v,missing,change])
    specialrows=[['Field / raw value','Meaning','Count','Action']]
    for k,codes in [('MENTHLTH',['88','77','99','BLANK']),('SLEPTIM1',['77','99','BLANK']),('INCOME3',['7','9','77','99','BLANK'])]:
        for code in codes:
            r=coding[coding.variable.eq(k)&coding.raw_value_or_range.eq(code)].iloc[0]
            meaning=str(r.codebook_meaning).replace('Don’t','Do not')
            specialrows.append([k+' / '+code,meaning,f'{int(r.observed_n):,}','0 days' if k=='MENTHLTH' and code=='88' else 'Keep' if k=='INCOME3' and code in ['7','9'] else 'Unavailable'])
    benchrows=[['Chunk rows','Run','Chunks','Seconds','Peak RSS MB']]+[[f'{int(r.chunk_size):,}',int(r.trial),int(r.chunks),f'{r.elapsed_seconds:.3f}',f'{r.peak_rss_mb:.1f}'] for _,r in bench.iterrows()]
    meanbench=bench.groupby('chunk_size')[['elapsed_seconds','peak_rss_mb']].mean()
    reduction=100*(1-meanbench.loc[10000,'peak_rss_mb']/meanbench.loc[20000,'peak_rss_mb'])
    report=[
    ('Research question and data flow',[
      p('How do reported poor-mental-health days vary with sleep duration, and do these patterns differ within household-income and age groups? Activity outside work remains a comparison variable. The analysis describes respondents in the 2025 BRFSS public-use file; the results are unweighted and do not estimate national prevalence or causal effects.'),
      p(f'The local XPT has {meta["original_records"]:,} rows and {meta["original_columns"]} columns. Each row is one adult survey record. The source page lists 284 variables; the local file reads as 283, and the reason for this difference remains unconfirmed.'),
      p('Workflow: read every chunk -> audit raw codes and record identity -> convert values -> select valid answers for each question -> summarize counts and outcome sums -> compare overall and within groups.'),
      table(flowrows,[285,85,W-370]),
      p('Code conversion changes values rather than deleting rows. Rows below the deduplication stage describe separate analysis samples, not successive exclusions. Five-primary-field completeness is a diagnostic; it is not imposed on every plot.'),link('CDC 2025 BRFSS data and documentation',SOURCE)]),
    ('Why these five primary variables?',[
      p('The working table retains 12 fields: five primary analysis variables, four supplementary variables and three identifier or coverage fields. Seven-field completeness provides a separate missing-data diagnostic. Each analysis selects valid responses for the fields it uses.'),
      table(selection_rows(primary),[135,85,W-220]),
      p('Selection follows the outcome/exposure question, the two requested demographic stratifications and continuity with the activity comparison. Income is retained despite its unavailable answers. Age and income codes are categories; they are not treated as distances between equally spaced numbers.'),
      p(f'Income is unavailable for {100*(1-N("Sleep and mental health within income")/N("Sleep and mental health")):.2f}% of valid sleep/outcome records. Keeping an income-free overall table preserves those responses; income-stratified comparisons then address a different, narrower sample.'),
      p('No pairwise-correlation cutoff was used to select variables. A weak pairwise association would not rule out a subgroup pattern or a relationship involving several variables. The reported comparisons are separate one-factor stratifications, not joint age-and-income adjustment.')]),
    ('Other fields and exclusion decisions',[
      table(selection_rows(other),[130,90,W-220]),
      table(exrows,[100,W-100]),
      p('variable_inventory.csv lists all 283 local columns, their codebook meanings, raw blank shares and current inclusion decisions. Twelve are retained; 271 are outside the current working table. The inventory documents scope decisions, not a claim that every excluded field has no association. Full special-code validation is performed for the 12 retained fields; only raw blankness is measured for other fields.')]),
    ('Codebook checks and conversion rules',[
      p('All conversion rules were checked against the supplied 2025 codebook. coding_audit.csv contains every listed value/range for the 12 working fields, its meaning, observed frequency, codebook frequency and conversion. Every listed frequency matches the local file.'),
      table(coderows,[83,112,120,W-315]),table(specialrows,[95,190,70,W-355]),
      p(f'Raw blanks, unknown answers and refusals remain separate audit categories. A blank does not establish why a question is missing. The state/sample-month coverage flag marks {meta["coverage_flag_n"]:,} rows, including {meta["coverage_flag_sleep_nonblank_n"]:,} nonblank sleep answers; it is not used as an automatic deletion rule. All {meta["unusual_valid_sleep_n"]:,} valid reports outside 4-12 sleep hours remain in the comparisons.')]),
    ('Record identity and duplicate policy',[
      p('The codebook identifies _STATE as State FIPS and SEQNO as Annual Sequence Number. SEQNO repeats across states. The (_STATE, SEQNO) pair is empirically unique and complete in this annual file; it is used as a file record key, not proof of a stable person identifier across years.'),
      table([['Case','Decision','Observed result'],['Same SEQNO across states','Keep separate jurisdiction records',f'{meta["seqno_values_spanning_states"]:,} sequence values span states'],['All original columns identical','Keep earliest source row; log later rows',f'{meta["exact_duplicate_rows_removed"]:,} removed'],['Same state/sequence, different content','Stop analysis and export rows for review',f'{meta["conflicting_key_rows"]:,} conflicting rows'],['Incomplete state/sequence','Stop analysis and review key',f'{meta["incomplete_key_rows"]:,} incomplete rows']],[145,210,W-355]),
      p('The complete-record check hashes all 283 original columns, including fields outside the analysis table, across chunk boundaries. Hash matches are only candidates: any candidates are reread and compared column by column before deletion. Differing excluded-field answers therefore cannot be mistaken for identical records.'),
      p('record_decisions.csv records source row, state, sequence, action and reason for removals or key-review cases. It contains only its header because this file required neither removal nor key review. All rows were retained; the aggregate counts are in duplicate_audit.json.'),
      table([['State FIPS','Annual sequence']]+[[int(r['_STATE']),r['SEQNO']] for _,r in pd.read_csv(T/'cross_state_key_example.csv',dtype={'SEQNO':str}).head(8).iterrows()],[130,W-130]),
      p('For repeated visits, define the observation unit and use a visit-specific key before deciding what is duplicated. For separate question tables, establish one-to-one or one-to-many relationships and compare row counts before and after joining.')]),
    ('Chunking, sampling and measured resources',[
      p(f'The final analysis processes all {meta["original_records"]:,} rows in {meta["chunks_processed"]} blocks of at most {meta["chunk_size"]:,} rows. No respondent sampling is used. chunk_coverage.csv records continuous source-row ranges; state_coverage.csv compares source and retained counts for every reporting jurisdiction, with separate valid-analysis counts.'),
      table(benchrows,[100,55,65,95,W-315]),
      p(f'Each benchmark is a fresh Python subprocess reading the full file. At 10,000 rows, mean peak RSS is {meanbench.loc[10000,"peak_rss_mb"]:.1f} MB versus {meanbench.loc[20000,"peak_rss_mb"]:.1f} MB at 20,000 rows, about {reduction:.1f}% lower. Timing is similar. The default is 10,000 rows because it uses less measured memory with similar elapsed time. The 20,000-row setting also processes the full file successfully.'),
      p(f'The full audit/analysis process separately recorded {meta["peak_rss_mb"]:.1f} MB lifetime peak RSS. This includes Python and imported libraries. Benchmark RSS also includes these allocations; benchmark elapsed time covers reading, counting blanks, selected-record hashing, retaining 12 columns, cleaning and aggregation, and excludes startup/import time. Duplicate auditing and document generation are outside the benchmark workload.'),
      p('All six benchmark runs have exactly equal selected-record hashes, state counts, blank counts and sleep-group counts/sums. Overall means use total outcome sum divided by total valid count. Chunk means are never averaged equally. Row ordering by state causes no truncation bias when every block is processed.'),
      p('Disk caches were not cleared. These are two local runs per size on the machine described in compute_environment.json, not a claim of a globally optimal chunk size. Retaining 12 columns still requires memory proportional to the full retained row count; chunking does not make that table constant in size.')]),
    ('Sleep, income and available answers',[
      figure('sleep_mental',210),figure('income_sleep',210),
      p(f'The overall sleep/outcome comparison includes {N("Sleep and mental health"):,} respondents. Mean poor-mental-health days are {overall.loc["<6","mean_days"]:.2f} for <6 hours, {overall.loc["7","mean_days"]:.2f} for 7 hours, {overall.loc["8","mean_days"]:.2f} for 8 hours and {overall.loc[">=10","mean_days"]:.2f} for >=10 hours. The income-available, income-unavailable and age-available curves use subsets of that same sample; available-field curves provide pooled references for the corresponding stratified plots.'),
      p(f'The income/sleep distribution uses {N("Income and sleep"):,} valid income and sleep responses, without requiring mental-health answers. The share reporting <6 hours is {incsleep.loc[("<25k","<6"),"pct"]:.2f}% in the lowest income group versus {incsleep.loc[(">=100k","<6"),"pct"]:.2f}% in the highest. Income and sleep distributions therefore differ in the observed sample.'),
      p('Display bands are <6, 6, 7, 8, 9 and >=10 hours; all valid 1-24-hour responses are included. Income combines original codes 1-4, 5-6, 7-8 and 9-11 into the four displayed USD bands. These are descriptive groupings, not newly defined clinical thresholds.')]),
    ('Do the patterns change within groups?',[
      figure('sleep_mental_by_income',210),figure('sleep_mental_by_age',210),
      p(f'Income-stratified sleep/outcome comparisons use {N("Sleep and mental health within income"):,} respondents. For <6 hours, mean days are {inc.loc[("<25k","<6"),"mean_days"]:.2f} in the lowest income band and {inc.loc[(">=100k","<6"),"mean_days"]:.2f} in the highest. The contrast between <6 and 8 hours is {inc.loc[("<25k","<6"),"mean_days"]-inc.loc[("<25k","8"),"mean_days"]:.2f} days in the lowest band versus {inc.loc[(">=100k","<6"),"mean_days"]-inc.loc[(">=100k","8"),"mean_days"]:.2f} in the highest. The broad short/long-sleep pattern remains, but levels and contrasts differ.'),
      p(f'Age-stratified comparisons use {N("Sleep and mental health within age"):,} respondents. The 50-64 group has {age.loc[("50-64","7"),"mean_days"]:.2f} days at 7 hours and {age.loc[("50-64","8"),"mean_days"]:.2f} at 8 hours; the 18-34 group has {age.loc[("18-34","7"),"mean_days"]:.2f} and {age.loc[("18-34","8"),"mean_days"]:.2f}. The overall curve does not reproduce every within-age detail.'),
      p('Each plotted point requires valid outcome, sleep and the displayed stratifier. The right panels show the percentage reporting 14-30 days using those same denominators. These comparisons do not isolate an independent income or age effect; they do show why neither variable should be dismissed from the research question.')]),
    ('Technical plan and interpretation',[
      h('Current analysis'),p('The outcome is the number of poor-mental-health days in the past 30 days. Sleep duration is grouped for readable comparisons. Income and age are retained as separate stratifiers; activity participation remains a secondary grouping. Numeric category codes are used as categories, with missing codes converted by item.'),
      h('Planned comparisons'),p('Compare the sleep/activity table with the sleep/outcome table on their respective valid samples. Then examine sleep and activity jointly within income and age groups, recording cell counts before interpreting sparse combinations. Sex, education, BMI and smoking remain available for explicitly defined supplementary checks. An exclusion from one table does not remove a variable from the working dataset.'),
      h('Missingness and computation'),p('Report the denominator for every table. Compare income-available and unavailable outcome patterns before requiring income completeness. Retain the exact-duplicate audit and source-row ledger on each rerun. If the retained table becomes too large, compute additive counts and sums by chunk; if plot sampling becomes necessary, define a reproducible jurisdiction-stratified scheme and report coverage before using it.'),
      h('Interpretation'),p('The findings are descriptive and cross-sectional. Self-report, nonresponse, other health and socioeconomic differences, and survey sampling limit interpretation. There is no basis here for claiming that changing sleep would cause a change in mental health. Unweighted means and percentages describe this respondent sample only.'),
      h('Sources'),link('CDC 2025 BRFSS data, codebook and variable layout',SOURCE),link('CDC comparability document: sample-month coverage and unweighted interpretation',COVERAGE),p('The supplied codebook25_llcp-v2-508.html provides item-specific values and frequencies. The local input hashes, table-level counts and conversions are recorded in source_manifest.json and coding_audit.csv.')])]
    build('exploration_report.pdf',report)
    summary=[p(f'The full 2025 BRFSS file contains {meta["original_records"]:,} adult survey records and {meta["original_columns"]} columns. Twelve working fields are retained: five primary analysis variables, four supplementary variables, and three identifier/coverage fields. The primary variables are mental-health days, sleep, activity, income and age. The five-variable definition does not remove the remaining working fields.'),p(f'All retained-field codebook frequencies match the original file. MENTHLTH=88 becomes zero days; 77 is unknown, 99 is refused, and blanks are kept separate in the audit. The complete-record and combined-key checks found no duplicates requiring removal and no conflicts. All records remain.'),p(f'The overall sleep/outcome sample has {N("Sleep and mental health"):,} records; income-stratified comparisons use {N("Sleep and mental health within income"):,}. Short and long sleep groups report more poor-mental-health days overall, but income and age groups differ in levels and contrasts. For <6 hours, mean days are {inc.loc[("<25k","<6"),"mean_days"]:.2f} in the lowest income band and {inc.loc[(">=100k","<6"),"mean_days"]:.2f} in the highest.'),p(f'Three chunk sizes were tested twice on the full file. Counts, sums, state coverage and selected-record hashes agree across all runs. The default is 10,000 rows ({meta["chunks_processed"]} chunks), with lower measured peak RSS than 20,000 and similar time. No sampling is used. All findings describe unweighted respondents; further comparisons will retain income and age rather than assume they are irrelevant.'),link('CDC 2025 BRFSS data and documentation',SOURCE)]
    build('progress_summary.pdf',[('Variable selection and exploratory progress',summary)])
    notes=[('研究流程与主要发现',[
      h('输入与研究问题'),p(f'输入是一份 {meta["original_records"]:,} 行、{meta["original_columns"]} 列的 2025 BRFSS 年度文件。一行是一条成人调查记录。问题是睡眠时长与过去 30 天心理健康不佳天数怎样关联，以及收入、年龄分组后这种关系是否变化。'),
      h('变量为什么这样选'),p('12 个工作字段一直保留。主要分析明确为 5 个变量：心理健康天数、睡眠、活动、收入、年龄；性别、教育、BMI、吸烟是补充变量；地区、样本月份和序号用于识别与覆盖检查。7 字段完整样本用于缺失诊断，不等于每张图都必须使用这 7 列。变量选择表逐项写明作用与理由，全部 283 列另有去向记录。'),
      h('清洗与有效样本'),p(f'MENTHLTH 的 88 表示没有不佳天数，转为 0；77 表示不知道，99 表示拒答，空白另计。不同字段分别处理，收入的 7 和 9 保留。未填补睡眠。睡眠与心理健康有 {N("Sleep and mental health"):,} 条有效记录，加入收入后为 {N("Sleep and mental health within income"):,} 条。各分析按所需字段选有效回答，不把收入缺失者从所有分析中删除。'),
      h('从图中看到什么'),p(f'最低收入组报告少于 6 小时睡眠的比例为 {incsleep.loc[("<25k","<6"),"pct"]:.2f}%，最高收入组为 {incsleep.loc[(">=100k","<6"),"pct"]:.2f}%。同样少于 6 小时睡眠时，两个收入组心理健康不佳天数均值分别为 {inc.loc[("<25k","<6"),"mean_days"]:.2f} 和 {inc.loc[(">=100k","<6"),"mean_days"]:.2f}。这说明收入需要继续考虑。'),p(f'总体上 8 小时组均值低于 7 小时组，但 50-64 岁组的 7 小时均值为 {age.loc[("50-64","7"),"mean_days"]:.2f}，8 小时为 {age.loc[("50-64","8"),"mean_days"]:.2f}。总体图不能代替年龄组内比较。收入和年龄目前分别分组，尚未同时调整，也不据此解释因果关系。')]),
      ('计算依据、记录规则与下一步',[
      h('分块与抽样'),p(f'全部 {meta["original_records"]:,} 行都处理了，没有只取前几个块，也没有抽样。对 10,000、20,000、40,000 行块各做两次全量实测。三种设置的统计结果一致；10,000 行的峰值内存较低且耗时接近，因此采用每块 10,000 行，共 {meta["chunks_processed"]} 块。'),p(f'10,000 行设置的平均峰值 RSS 为 {meanbench.loc[10000,"peak_rss_mb"]:.1f} MB；20,000 行设置为 {meanbench.loc[20000,"peak_rss_mb"]:.1f} MB。'),p('分块只改变读取安排；抽样会改变参与分析的记录。所有块连续覆盖源行，逐州人数也核对一致。总体均值按有效天数总和除以有效人数计算；不能直接平均每块均值。峰值 RSS 包含 Python 进程和导入库，计时范围与缓存限制写在报告中。'),
      h('重复记录规则'),p(f'跨州 SEQNO 重复保留；全 283 列完全相同才保留最早源行并记录其余源行；同地区与序号但内容不同则停止分析、列出记录核查。实测完全重复删除数为 {meta["exact_duplicate_rows_removed"]}，同键冲突为 {meta["conflicting_key_rows"]}，因此全部保留。联合键是本年度文件的记录键，不能推断为跨年个人键。'),
      h('如果结构变化'),p('同一个人有多次访谈时，先明确行代表人还是访谈，核实标识符能否跨期追踪，再加入访谈期或访谈编号。若数据按题目拆表，先核对行粒度和连接关系，检查连接后是否增加人数。不能仅凭同一个编号重复就删。'),
      h('继续分析的范围'),p('接下来在收入与年龄组中继续比较睡眠和活动的组合，先看各格人数；性别、教育等保留作补充比较。当前四张图都是未加权样本描述。'),link('CDC 数据与代码本',SOURCE)])]
    build('discussion_notes_zh.pdf',notes,True)
    print('Built 9-page report, 1-page summary and 2-page discussion notes.')
if __name__=='__main__':main()
