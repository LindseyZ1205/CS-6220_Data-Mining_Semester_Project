"""Independently reread the data and check code counts, summaries, keys, and outputs."""
import json, re, sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from PIL import Image
from pypdf import PdfReader
from common import HERE,ROOT,T,FIELDS,SOURCE,digest,source,json_write,exact_duplicate_indices,key_issues

def main():
    frames=[]; hashes=[]; blanks=None; types=None
    for c in pd.read_sas(source(),format='xport',chunksize=17000):
        frames.append(c[FIELDS]);hashes.append(pd.util.hash_pandas_object(c,index=False).to_numpy())
        blanks=c.isna().sum() if blanks is None else blanks+c.isna().sum()
        if types is None:types=c.dtypes.astype(str).to_dict()
    raw=pd.concat(frames,ignore_index=True)
    assert not pd.Series(np.concatenate(hashes)).duplicated().any()
    schema=pd.read_csv(T/'raw_schema.csv').set_index('variable')
    for k,v in types.items():assert schema.loc[k,'dtype']==v and schema.loc[k,'raw_blank_n']==blanks[k]
    raw.SEQNO=raw.SEQNO.map(lambda x:x.decode('ascii').strip() if isinstance(x,bytes) else x)
    n=len(raw); meta=json.loads((T/'analysis_metadata.json').read_text())
    assert n==meta['rows_processed']==meta['original_records']
    assert raw.duplicated(['_STATE','SEQNO']).sum()==meta['conflicting_key_rows']==0
    assert meta['exact_duplicate_rows_removed']==0
    coding=pd.read_csv(T/'coding_audit.csv',keep_default_na=False)
    for _,r in coding.iterrows():
        x=raw[r.variable]; code=str(r.raw_value_or_range)
        if code=='BLANK':actual=x.isna().sum()
        elif code=='HIDDEN':actual=len(x)
        elif '-' in code:
            lo,hi=map(int,re.split(r'\s*-\s*',code));actual=x.between(lo,hi).sum()
        else:actual=x.eq(int(code)).sum()
        assert actual==r.observed_n==r.codebook_n
    assert coding.groupby('variable').observed_n.sum().eq(n).all()
    # Select valid raw ranges independently of the main missing-value dictionary.
    d=raw.copy()
    d.MENTHLTH=raw.MENTHLTH.where(raw.MENTHLTH.between(1,30)).mask(raw.MENTHLTH.eq(88),0)
    d.SLEPTIM1=raw.SLEPTIM1.where(raw.SLEPTIM1.between(1,24))
    d.INCOME3=raw.INCOME3.where(raw.INCOME3.between(1,11))
    d._AGEG5YR=raw._AGEG5YR.where(raw._AGEG5YR.between(1,13))
    d.EXERANY2=raw.EXERANY2.where(raw.EXERANY2.isin([1,2]))
    d.EDUCA=raw.EDUCA.where(raw.EDUCA.between(1,6))
    d.SEXVAR=raw.SEXVAR.where(raw.SEXVAR.isin([1,2]))
    d._SMOKER3=raw._SMOKER3.where(raw._SMOKER3.between(1,4))
    d._BMI5=raw._BMI5/100
    for _,r in pd.read_csv(T/'missingness.csv').iterrows():
        assert d[r.variable].notna().sum()==r.valid_n
        assert np.isclose(100*d[r.variable].isna().mean(),r.unavailable_pct)
    for _,r in pd.read_csv(T/'cleaning_flow.csv',keep_default_na=False).iterrows():
        cols=r.required_fields.split(', ')
        expected=int(d[cols].notna().all(axis=1).sum()) if all(c in d.columns for c in cols) else n
        assert r.n==expected and r.excluded_from_retained==n-expected
    flag=((raw._STATE.eq(13)&raw.FMONTH.between(1,6))|(raw._STATE.eq(40)&raw.FMONTH.between(1,2))|(raw._STATE.eq(41)&raw.FMONTH.between(1,3)))
    assert flag.sum()==meta['coverage_flag_n']
    assert (flag&raw.SLEPTIM1.isna()).sum()==meta['coverage_flag_sleep_blank_n']
    masks={'sleep_group':{'<6':d.SLEPTIM1.between(1,5),'6':d.SLEPTIM1.eq(6),'7':d.SLEPTIM1.eq(7),'8':d.SLEPTIM1.eq(8),'9':d.SLEPTIM1.eq(9),'>=10':d.SLEPTIM1.between(10,24)},'income_group':{'<25k':d.INCOME3.between(1,4),'25k-<50k':d.INCOME3.between(5,6),'50k-<100k':d.INCOME3.between(7,8),'>=100k':d.INCOME3.between(9,11)},'age_group':{'18-34':d._AGEG5YR.between(1,3),'35-49':d._AGEG5YR.between(4,6),'50-64':d._AGEG5YR.between(7,9),'65+':d._AGEG5YR.between(10,13)},'EXERANY2':{1:d.EXERANY2.eq(1),2:d.EXERANY2.eq(2)}}
    for name,keys,extra in [('overall',[],pd.Series(True,index=d.index)),('sleep_mental',['sleep_group'],pd.Series(True,index=d.index)),('income_sleep_mental',['income_group','sleep_group'],pd.Series(True,index=d.index)),('age_sleep_mental',['age_group','sleep_group'],pd.Series(True,index=d.index)),('sleep_activity',['sleep_group','EXERANY2'],pd.Series(True,index=d.index)),('sleep_mental_income_available',['sleep_group'],d.INCOME3.notna()),('sleep_mental_income_unavailable',['sleep_group'],d.INCOME3.isna()),('sleep_mental_age_available',['sleep_group'],d._AGEG5YR.notna())]:
        for _,r in pd.read_csv(T/f'{name}.csv').iterrows():
            mask=d.MENTHLTH.notna()&extra
            for k in keys:mask&=masks[k][r[k]]
            x=d.loc[mask,'MENTHLTH']
            assert len(x)==r.n and x.sum()==r.sum_days
            assert np.isclose(x.mean(),r.mean_days,rtol=0,atol=1e-12)
            assert x.median()==r.median_days and x.ge(14).sum()==r.days14plus_n
            assert np.isclose(100*x.ge(14).mean(),r.days14plus_pct,rtol=0,atol=1e-12)
    for _,r in pd.read_csv(T/'income_sleep.csv').iterrows():
        denominator=masks['income_group'][r.income_group]&d.SLEPTIM1.notna()
        assert denominator.sum()==r.income_valid_n
        assert (denominator&masks['sleep_group'][r.sleep_group]).sum()==r.n
        assert np.isclose(100*r.n/r.income_valid_n,r.pct)
    chunks=pd.read_csv(T/'chunk_coverage.csv')
    assert chunks.rows.sum()==n and chunks.source_row_start.iloc[0]==1 and chunks.source_row_end.iloc[-1]==n
    assert np.array_equal(chunks.source_row_start.iloc[1:].to_numpy(),chunks.source_row_end.iloc[:-1].to_numpy()+1)
    state=pd.read_csv(T/'state_coverage.csv').set_index('state_fips')
    assert state.source_n.to_dict()==raw.groupby('_STATE').size().to_dict()
    assert state.retained_n.sum()==n and (state.source_n==state.retained_n).all()
    for col,fields in [('sleep_mental_n',['MENTHLTH','SLEPTIM1']),('income_sleep_mental_n',['MENTHLTH','SLEPTIM1','INCOME3']),('age_sleep_mental_n',['MENTHLTH','SLEPTIM1','_AGEG5YR'])]:
        assert state[col].to_dict()==d.dropna(subset=fields).groupby('_STATE').size().to_dict()
    inv=pd.read_csv(T/'variable_inventory.csv'); assert len(inv)==meta['original_columns']==283 and inv.variable.nunique()==283
    assert inv.decision.eq('Retain working field').sum()==12
    # Use synthetic cases to distinguish exact duplicates from conflicting keys.
    sample=pd.DataFrame({'_STATE':[1,2,1,1], 'SEQNO':['x','x','x','x'], 'answer':[5,5,5,9], 'other':[0,0,0,1]})
    assert exact_duplicate_indices(sample)==[2]
    kept=sample.drop(index=exact_duplicate_indices(sample))
    conflict,incomplete=key_issues(kept)
    assert conflict.tolist()==[True,False,True] and not incomplete.any()
    changed=sample.iloc[[0,2]].copy();changed.loc[2,'other']=3
    assert exact_duplicate_indices(changed)==[]
    conflict,_=key_issues(changed);assert conflict.all()
    missing=sample.iloc[[0]].copy();missing.loc[0,'SEQNO']=None
    _,incomplete=key_issues(missing);assert incomplete.all()
    benchmark=pd.read_csv(T/'chunk_benchmark.csv');assert len(benchmark)==6 and benchmark.all_results_equal.all() and benchmark.rows.eq(n).all()
    assert benchmark.groupby('chunk_size').size().to_dict()=={10000:2,20000:2,40000:2}
    ref=json.loads((T/'benchmark_reference.json').read_text())
    assert ref['state_counts']=={str(int(k)):int(v) for k,v in raw.groupby('_STATE').size().items()}
    assert ref['raw_blank_counts']=={k:int(v) for k,v in blanks.items()}
    manifest=json.loads((T/'source_manifest.json').read_text())
    for name,r in manifest['inputs'].items():assert digest(ROOT/name)==r['sha256']
    expected={'progress_summary.pdf':1,'exploration_report.pdf':9}
    for name,count in expected.items():
        reader=PdfReader(HERE/'documents'/name);assert len(reader.pages)==count,(name,len(reader.pages))
        text='\n'.join(page.extract_text() or '' for page in reader.pages)
        assert any(a.get_object().get('/A',{}).get('/URI')==SOURCE for page in reader.pages for a in page.get('/Annots',[])),name
    # Preserve the earlier EDA snapshots without excluding later course methods.
    base_figures={'income_sleep.png','sleep_mental.png','sleep_mental_by_age.png','sleep_mental_by_income.png'}
    assert base_figures.issubset({p.name for p in (HERE/'figures').glob('*.png')})
    for p in (HERE/'figures').glob('*.png'):
        assert not p.name[0].isdigit()
        with Image.open(p) as im:im.verify()
    result={'checked_date':datetime.now(timezone.utc).date().isoformat(),'independent_read_chunk_size':17000,'rows_verified':n,'all_checks_passed':True,'checks':['all_original_column_hashes_have_no_duplicate_candidates','all_column_types_and_blanks','codebook_range_and_special_code_counts','independent_group_counts_sums_means_medians_percentages','income_sleep_denominators','all_analysis_flow_counts_and_missingness','coverage_period_flags','continuous_chunk_coverage','per_state_source_and_analysis_counts','283_field_inventory_and_12_retained','synthetic_exact_duplicate_cross_state_and_conflict_cases','six_full_data_benchmark_runs_equal','source_hashes','legacy_eda_pdf_page_counts_and_saved_pngs'],'requirement_locations':{'variable_selection':'tables/variable_inventory.csv; variable_selection.csv; report pages 2-3','relationships':'four figures; report pages 7-8','chunking_sampling_compute':'chunk_benchmark.csv; chunk_coverage.csv; state_coverage.csv; report page 6','coding':'coding_audit.csv; selected_codebook.json; report page 4','deduplication':'duplicate_audit.json; record_decisions.csv; report page 5','cleaning_flow':'cleaning_flow.csv; report page 1','presentation_flow':'progress_summary.pdf'},'script_sha256':{p.name:digest(p) for p in sorted((HERE/'scripts').glob('*.py'))},'output_sha256':{str(p.relative_to(HERE)):digest(p) for folder in ['tables','figures','documents'] for p in sorted((HERE/folder).iterdir()) if p.is_file() and p.name!='verification.json'}}
    json_write(T/'verification.json',result);print('Independent verification passed.')
if __name__=='__main__':main()
