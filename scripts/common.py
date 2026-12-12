"""Field definitions, missing-value rules, and group boundaries."""
from pathlib import Path
import hashlib, html, os, re
import numpy as np
import pandas as pd
HERE = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get('BRFSS_DATA_DIR', str(HERE / 'data'))).expanduser().resolve()
T = HERE / 'tables'
FIELDS = ['_STATE','FMONTH','SEQNO','MENTHLTH','SLEPTIM1','EXERANY2','_AGEG5YR','SEXVAR','INCOME3','EDUCA','_BMI5','_SMOKER3']
PRIMARY = ['MENTHLTH','SLEPTIM1','EXERANY2','INCOME3','_AGEG5YR']
MISSING = {'MENTHLTH':[77,99],'SLEPTIM1':[77,99],'EXERANY2':[7,9], '_AGEG5YR':[14],'SEXVAR':[], 'INCOME3':[77,99],'EDUCA':[9],'_BMI5':[],'_SMOKER3':[9]}
SLEEP = ['<6','6','7','8','9','>=10']
AGE = ['18-34','35-49','50-64','65+']
INCOME = ['<25k','25k-<50k','50k-<100k','>=100k']
SOURCE = 'https://www.cdc.gov/brfss/annual_data/annual_2025.html'
COVERAGE = 'https://www.cdc.gov/brfss/annual_data/2025/pdf/Compare_2025-508.pdf'

def source():
    paths=[p for p in ROOT.iterdir() if p.is_file() and p.name.rstrip().lower().endswith('.xpt')]
    if len(paths)!=1: raise ValueError(f'Expected one unzipped XPT input in {ROOT}. Set BRFSS_DATA_DIR or see data/README.md.')
    return paths[0]

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(8388608),b''): h.update(b)
    return h.hexdigest()

def codebook():
    def plain(s): return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s))).strip()
    out={}
    for table in re.findall(r'<table\b.*?</table>',(ROOT/'codebook25_llcp-v2-508.html').read_text(),re.S):
        rows=re.findall(r'<tr\b.*?</tr>',table,re.S)
        if not rows: continue
        header=plain(rows[0]); m=re.search(r'SAS Variable Name:\s*([A-Za-z_][A-Za-z0-9_]*)',header)
        if not m: continue
        # Append continued HTML tables instead of replacing earlier codebook categories.
        entry=out.setdefault(m[1],{'header':header,'rows':[]})
        entry['rows'].extend([[plain(c) for c in re.findall(r'<td\b.*?</td>',r,re.S)] for r in rows[2:]])
    return out

def clean(raw):
    """Copy the raw columns and apply item-specific codes while preserving audit provenance."""
    data=raw.copy()
    for name,codes in MISSING.items(): data[name]=data[name].mask(data[name].isin(codes))
    data['MENTHLTH']=data.MENTHLTH.replace({88:0})
    data['_BMI5']=data._BMI5/100
    allowed={'MENTHLTH':range(31),'SLEPTIM1':range(1,25),'EXERANY2':[1,2], '_AGEG5YR':range(1,14),'SEXVAR':[1,2],'INCOME3':range(1,12),'EDUCA':range(1,7),'_SMOKER3':range(1,5)}
    for k,v in allowed.items():
        if not data.loc[data[k].notna(),k].isin(v).all(): raise ValueError(f'Unrecognized code: {k}')
    if not data._BMI5.dropna().between(.01,99.99).all(): raise ValueError('Invalid BMI')
    data['sleep_group']=pd.cut(data.SLEPTIM1,[0,5,6,7,8,9,24],labels=SLEEP)
    data['age_group']=pd.cut(data._AGEG5YR,[0,3,6,9,13],labels=AGE)
    data['income_group']=pd.cut(data.INCOME3,[0,4,6,8,11],labels=INCOME)
    return data

def json_write(path,obj):
    import json
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')

def exact_duplicate_indices(frame):
    """Compare all supplied raw columns and return later exact-duplicate row indices."""
    return frame.index[frame.duplicated(keep='first')].tolist()

def key_issues(frame):
    """Flag conflicting or incomplete keys; the same sequence may appear in different states."""
    conflict=frame.duplicated(['_STATE','SEQNO'],keep=False)
    incomplete=frame[['_STATE','SEQNO']].isna().any(axis=1)
    return conflict,incomplete
