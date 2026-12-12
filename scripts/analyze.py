"""Read the full dataset, audit codes and duplicates, and summarize groups."""
import argparse, json, time, resource, sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from common import *

EXCLUSIONS={
'_MENT14D':'Derived grouping of MENTHLTH; construct the displayed outcome from its audited source values.',
'_TOTINDA':'Derived activity classification; EXERANY2 already supplies the participation item.',
'_INCOMG1':'Alternative income grouping; retain INCOME3 original bands and document the four display bands.',
'_AGE_G':'Imputed age grouping; use reported age groups and show unavailable responses explicitly.',
'_AGE80':'Imputed age measure; reported age bands match the current stratification question.',
'_AGE65YR':'Coarser age grouping; _AGEG5YR supports the four specified bands.',
'LANDSEX4':'Telephone-screening sex item; use the consolidated SEXVAR respondent field.',
'CELLSEX4':'Telephone-screening sex item; use the consolidated SEXVAR respondent field.',
'_SEX':'Alternative calculated sex field; use the documented consolidated SEXVAR field.',
'WEIGHT2':'Raw body weight is not a separate primary exposure; computed BMI is retained for supplementary checks.',
'HEIGHT3':'Raw height is not a separate primary exposure; computed BMI is retained for supplementary checks.',
'_BMI5CAT':'Derived BMI category; retain _BMI5 without imposing a second categorical representation.',
'ADDEPEV3':'Ever-diagnosed depressive disorder differs from days of poor mental health in the past 30 days; defer as a separate health-history analysis.',
'PHYSHLTH':'Physical-health days are a possible future health-context variable; outside the present sleep/activity/demographic comparison.',
'POORHLTH':'Activity-limitation days conditional on physical or mental health are a different outcome; avoid substituting it for MENTHLTH.',
'EMPLOY1':'Employment is a plausible additional socioeconomic context; defer to a separately defined extension rather than claiming no relationship.',
'MARITAL':'Marital status is possible social context; deferred beyond the present income/age stratification.',
'DISPCODE':'Interview disposition is an audit candidate; response availability is currently assessed item by item, not by excluding partial interviews.',
'IDATE':'Interview date is not a primary seasonal exposure; FMONTH is retained specifically for documented sample-month coverage.',
'IMONTH':'Interview month differs from sample file month; current coverage flag follows FMONTH.',
'IDAY':'Interview day is outside annual descriptive comparisons.',
'IYEAR':'Single survey-year file; interview year may cross calendar years and is not a repeated-person key.'}
REASONS={
'_STATE':('State FIPS','Audit / coverage','Identify reporting jurisdiction; combine with annual sequence for a within-file record key.'),
'FMONTH':('Sample file month','Audit / coverage','Check collection-period coverage; this is not necessarily interview month.'),
'SEQNO':('Annual sequence number','Audit / identifier','Retain as text; numbering repeats across states. Not a longitudinal person identifier.'),
'MENTHLTH':('Poor mental health days in past 30 days','Primary outcome','Directly measures the stated outcome; 88 means zero days, not missing.'),
'SLEPTIM1':('Sleep hours per 24 hours','Primary exposure','Directly measures sleep duration; retain all valid 1-24 hours.'),
'EXERANY2':('Any physical activity outside work','Primary grouping','Keep continuity with the sleep/activity question; measures participation, not intensity.'),
'INCOME3':('Annual household income category','Primary stratifier','Examine whether sleep distributions and sleep/outcome patterns differ by income; do not remove because it has missing answers.'),
'_AGEG5YR':('Five-year age category','Primary stratifier','Age composition can differ across sleep groups; compare within age bands.'),
'SEXVAR':('Respondent sex category','Supplementary demographic','Supplementary question: does the sleep/outcome pattern differ by respondent sex? Keep the consolidated two-category item.'),
'EDUCA':('Education category','Supplementary demographic','Supplementary question: do income patterns differ within education levels? Education measures schooling rather than household earnings.'),
'_BMI5':('Computed BMI','Supplementary health measure','Supplementary question: does sleep distribution vary across BMI? Retain computed BMI rather than redundant height and weight fields.'),
'_SMOKER3':('Computed smoking status','Supplementary health measure','Supplementary question: do sleep patterns differ by smoking history? Use the documented four-level summary rather than duplicate tobacco items.')}

def summary(data,keys):
    required=['MENTHLTH']+keys
    eligible=data.loc[data[required].notna().all(axis=1)]
    rows=[]
    groups=eligible.groupby(keys,observed=True,sort=True) if keys else [((),eligible)]
    for label,frame in groups:
        label=label if isinstance(label,tuple) else (label,)
        x=frame.MENTHLTH
        rows.append(dict(zip(keys,label))|{'n':len(x),'sum_days':int(x.sum()),'mean_days':x.mean(),'median_days':x.median(),'days14plus_n':int(x.ge(14).sum()),'days14plus_pct':100*x.ge(14).mean()})
    return pd.DataFrame(rows)

def main():
    p=argparse.ArgumentParser();p.add_argument('--chunk-size',type=int,default=10000);a=p.parse_args()
    if a.chunk_size<1: raise ValueError('chunk-size must be positive')
    T.mkdir(exist_ok=True); start=time.perf_counter(); book=codebook()
    frames=[]; hashes=[]; row_log=[]; types=None; blanks=None; offset=0
    # Hash all original columns to find candidates; compare every column before removing duplicates.
    for number,chunk in enumerate(pd.read_sas(source(),format='xport',chunksize=a.chunk_size),1):
        if types is None:
            types=chunk.dtypes.astype(str).to_dict(); blanks=chunk.isna().sum()*0
        blanks+=chunk.isna().sum()
        frames.append(chunk[FIELDS].copy())
        hashes.append(pd.util.hash_pandas_object(chunk,index=False).to_numpy())
        row_log.append({'chunk':number,'source_row_start':offset+1,'source_row_end':offset+len(chunk),'rows':len(chunk),'jurisdictions':int(chunk._STATE.nunique())})
        offset+=len(chunk)
    raw=pd.concat(frames,ignore_index=True);del frames
    raw['SEQNO']=raw.SEQNO.map(lambda x:x.decode('ascii').strip() if isinstance(x,bytes) else x)
    fullhash=pd.Series(np.concatenate(hashes));del hashes
    candidates=np.flatnonzero(fullhash.duplicated(keep=False).to_numpy())
    delete=[]; duplicate_candidates=0
    if len(candidates):
        wanted=set(candidates.tolist()); pieces=[]; offset=0
        for chunk in pd.read_sas(source(),format='xport',chunksize=a.chunk_size):
            positions=[i for i in range(len(chunk)) if offset+i in wanted]
            if positions:
                part=chunk.iloc[positions].copy();part.index=[offset+i for i in positions];pieces.append(part)
            offset+=len(chunk)
        candidate_frame=pd.concat(pieces)
        delete=exact_duplicate_indices(candidate_frame)
        duplicate_candidates=len(candidate_frame)
    # Keep the earliest exact duplicate and retain cross-state IDs. Stop for conflicting keys.
    retained=raw.drop(index=delete)
    conflict,missingkey=key_issues(retained)
    events=[]
    for i in delete:
        same=(candidate_frame.eq(candidate_frame.loc[i]) | (candidate_frame.isna() & candidate_frame.loc[i].isna())).all(axis=1)
        first=int(candidate_frame.index[same].min())
        events.append({'source_row':i+1,'retained_source_row':first+1,'action':'drop_exact_duplicate','state_fips':raw.loc[i,'_STATE'],'SEQNO':raw.loc[i,'SEQNO'],'reason':'All original columns equal the retained source row'})
    for i in retained.index[conflict|missingkey]:
        events.append({'source_row':i+1,'action':'manual_review','state_fips':raw.loc[i,'_STATE'],'SEQNO':raw.loc[i,'SEQNO'],'reason':'Conflicting combined key or incomplete key'})
    pd.DataFrame(events,columns=['source_row','retained_source_row','action','state_fips','SEQNO','reason']).to_csv(T/'record_decisions.csv',index=False)
    audit={'original_records':len(raw),'original_columns':len(types),'full_row_hash_candidates':duplicate_candidates,'exact_duplicate_rows_removed':len(delete),'retained_rows':len(retained),'conflicting_key_rows':int(conflict.sum()),'incomplete_key_rows':int(missingkey.sum()),'seqno_repeat_rows_beyond_first':int(raw.SEQNO.duplicated().sum()),'seqno_values_spanning_states':int((raw.groupby('SEQNO')._STATE.nunique()>1).sum())}
    json_write(T/'duplicate_audit.json',audit)
    if conflict.any() or missingkey.any(): raise ValueError('Record decisions require review; no analysis exported.')
    example=raw.SEQNO.value_counts().index[0]
    raw.loc[raw.SEQNO.eq(example),['_STATE','SEQNO']].to_csv(T/'cross_state_key_example.csv',index=False)
    data=clean(retained)
    # Match each codebook value or range and recount it from the raw data.
    rules=[]
    for name in FIELDS:
        entry=book[name]
        for row in entry['rows']:
            if len(row)<3: continue
            code,meaning,expected=row[:3]
            if code=='BLANK': mask=raw[name].isna(); action='Unavailable; retain raw blank distinction'
            elif code=='HIDDEN': mask=pd.Series(True,index=raw.index);action='Keep identifier as text'
            elif re.fullmatch(r'\d+\s*-\s*\d+',code):
                lo,hi=map(int,re.split(r'\s*-\s*',code));mask=raw[name].between(lo,hi);action='Keep valid range'
            elif re.fullmatch(r'\d+',code): mask=raw[name].eq(int(code));action='Keep valid category'
            else: raise ValueError((name,code))
            if name in MISSING and code.isdigit() and int(code) in MISSING[name]: action='Unavailable; retain unknown/refused distinction in audit'
            if name=='MENTHLTH' and code=='88': action='Recode to 0 days'
            if name=='_BMI5' and code!='BLANK': action='Divide by 100'
            count=int(mask.sum()); expected_n=int(expected.replace(',',''))
            if count!=expected_n: raise ValueError(f'Codebook frequency mismatch: {name} {code}')
            rules.append({'variable':name,'raw_value_or_range':code,'codebook_meaning':meaning,'conversion':action,'observed_n':count,'codebook_n':expected_n,'matches':True})
    pd.DataFrame(rules).to_csv(T/'coding_audit.csv',index=False)
    json_write(T/'selected_codebook.json',{k:book[k] for k in FIELDS})
    schema=[]; inventory=[]
    for name,dtype in types.items():
        header=book.get(name,{}).get('header','')
        label=re.search(r'Label:\s*(.*?)\s+Section Name:',header)
        meaning=label[1] if label else name
        if name in REASONS:
            meaning,role,reason=REASONS[name]; decision='Retain working field'
        else:
            role='Outside current analysis';decision='Exclude from current working table'
            if name in EXCLUSIONS:
                reason=EXCLUSIONS[name]
            elif name in ['_PSU','_STSTR','_STRWT','_RAWRAKE','_WT2RAKE','_LLCPWT2','_LLCPWT','_CLLCPWT'] or any(word in header.lower() for word in ['weighting','stratum','primary sampling']):
                reason='Survey-design field: current summaries describe unweighted respondents only; required if population inference is added.'
            else:
                reason=f'Question scope uses sleep, mental-health days, activity and demographic context. {meaning} is outside this specified comparison; no claim that it is unrelated or unusable.'
        quality=100*blanks[name]/len(raw)
        inventory.append({'variable':name,'meaning':meaning,'role':role,'decision':decision,'reason':reason,'raw_blank_pct':quality,'basis':'Research-question scope and 2025 codebook; observed raw blanks','codebook_header':header})
        schema.append({'variable':name,'dtype':dtype,'raw_blank_n':int(blanks[name]),'raw_blank_pct':quality})
    pd.DataFrame(schema).to_csv(T/'raw_schema.csv',index=False)
    inv=pd.DataFrame(inventory);inv.to_csv(T/'variable_inventory.csv',index=False)
    inv.loc[inv.variable.isin(FIELDS)].to_csv(T/'variable_selection.csv',index=False)
    missing=[]
    for name,codes in MISSING.items():
        missing.append({'variable':name,'blank_n':int(raw[name].isna().sum()),'coded_unavailable_n':int(raw[name].isin(codes).sum()),'valid_n':int(data[name].notna().sum()),'unavailable_pct':100*data[name].isna().mean()})
    pd.DataFrame(missing).to_csv(T/'missingness.csv',index=False)
    data[['MENTHLTH','SLEPTIM1','_BMI5']].describe().T.rename_axis('variable').to_csv(T/'summary_statistics.csv')
    tables=[([], 'overall'),(['sleep_group'],'sleep_mental'),(['income_group','sleep_group'],'income_sleep_mental'),(['age_group','sleep_group'],'age_sleep_mental'),(['sleep_group','EXERANY2'],'sleep_activity')]
    for keys,name in tables: summary(data,keys).to_csv(T/f'{name}.csv',index=False)
    income_sleep=data.dropna(subset=['income_group','sleep_group']).groupby(['income_group','sleep_group'],observed=True).size().rename('n').reset_index()
    income_sleep['income_valid_n']=income_sleep.groupby('income_group',observed=True).n.transform('sum')
    income_sleep['pct']=100*income_sleep.n/income_sleep.income_valid_n
    income_sleep.to_csv(T/'income_sleep.csv',index=False)
    # Use the same income-available sample for pooled and grouped comparisons.
    summary(data.loc[data.INCOME3.notna()],['sleep_group']).to_csv(T/'sleep_mental_income_available.csv',index=False)
    summary(data.loc[data.INCOME3.isna()],['sleep_group']).to_csv(T/'sleep_mental_income_unavailable.csv',index=False)
    summary(data.loc[data._AGEG5YR.notna()],['sleep_group']).to_csv(T/'sleep_mental_age_available.csv',index=False)
    flow=[{'stage':'Raw records','required_fields':'None','n':len(raw),'excluded_from_retained':0}, {'stage':'After code conversion','required_fields':'None; values recoded, no row deletion','n':len(raw),'excluded_from_retained':0}, {'stage':'After exact-row deduplication','required_fields':'All original columns compared','n':len(data),'excluded_from_retained':len(delete)}]
    specs=[('Sleep and mental health',['MENTHLTH','SLEPTIM1']),('Income and sleep',['INCOME3','SLEPTIM1']),('Sleep and mental health within income',['MENTHLTH','SLEPTIM1','INCOME3']),('Sleep and mental health within age',['MENTHLTH','SLEPTIM1','_AGEG5YR']),('Sleep and mental health with activity',['MENTHLTH','SLEPTIM1','EXERANY2']),('All five primary variables',PRIMARY),('Seven-field completeness diagnostic',['MENTHLTH','SLEPTIM1','EXERANY2','_AGEG5YR','SEXVAR','INCOME3','EDUCA'])]
    for name,cols in specs:
        n=int(data[cols].notna().all(axis=1).sum());flow.append({'stage':name,'required_fields':', '.join(cols),'n':n,'excluded_from_retained':len(data)-n})
    pd.DataFrame(flow).to_csv(T/'cleaning_flow.csv',index=False)
    state=raw.groupby('_STATE').size().rename('source_n').to_frame()
    state['retained_n']=data.groupby('_STATE').size()
    for key,cols in [('sleep_mental_n',['MENTHLTH','SLEPTIM1']),('income_sleep_mental_n',['MENTHLTH','SLEPTIM1','INCOME3']),('age_sleep_mental_n',['MENTHLTH','SLEPTIM1','_AGEG5YR'])]:
        state[key]=data.dropna(subset=cols).groupby('_STATE').size()
    state.fillna(0).astype(int).rename_axis('state_fips').to_csv(T/'state_coverage.csv')
    pd.DataFrame(row_log).to_csv(T/'chunk_coverage.csv',index=False)
    flag=((raw._STATE.eq(13)&raw.FMONTH.between(1,6))|(raw._STATE.eq(40)&raw.FMONTH.between(1,2))|(raw._STATE.eq(41)&raw.FMONTH.between(1,3)))
    json_write(T/'analysis_metadata.json',audit|{'chunk_size':a.chunk_size,'chunks_processed':len(row_log),'rows_processed':offset,'primary_variables':PRIMARY,'working_fields':FIELDS,'sampling':False,'codebook_year':2025,'coverage_flag_n':int(flag.sum()),'coverage_flag_sleep_blank_n':int((flag&raw.SLEPTIM1.isna()).sum()),'coverage_flag_sleep_nonblank_n':int((flag&raw.SLEPTIM1.notna()).sum()),'unusual_valid_sleep_n':int((data.SLEPTIM1.lt(4)|data.SLEPTIM1.gt(12)).sum()),'elapsed_seconds':time.perf_counter()-start,'peak_rss_mb':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1e6 if sys.platform=='darwin' else 1e3)})
    json_write(T/'source_manifest.json',{'dataset_source':SOURCE,'coverage_reference':COVERAGE,'checked_date':datetime.now(timezone.utc).date().isoformat(),'inputs':{p.name:{'bytes':p.stat().st_size,'sha256':digest(p)} for p in [source(),ROOT/'codebook25_llcp-v2-508.html']}})
    print(json.dumps({'records':len(raw),'chunks':len(row_log),'exact_duplicates_removed':len(delete),'conflicts':int(conflict.sum()),'seconds':time.perf_counter()-start}))
if __name__=='__main__': main()
