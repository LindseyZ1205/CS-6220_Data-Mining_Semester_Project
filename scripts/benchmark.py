"""Benchmark chunk sizes in separate processes using all rows, counts, sums, and state coverage."""
import argparse, hashlib, json, os, platform, resource, subprocess, sys, time
import numpy as np
import pandas as pd
from common import *

def worker(size):
    start=time.perf_counter(); frames=[]; blank=None; chunks=0; h=hashlib.sha256(); rows=0
    for c in pd.read_sas(source(),format='xport',chunksize=size):
        chunks+=1;rows+=len(c)
        blank=c.isna().sum() if blank is None else blank+c.isna().sum()
        # Update row hashes in source order so chunk boundaries do not change the digest.
        h.update(pd.util.hash_pandas_object(c[FIELDS],index=False).to_numpy(dtype='<u8').tobytes())
        frames.append(c[FIELDS].copy())
    raw=pd.concat(frames,ignore_index=True);del frames
    data=clean(raw)
    eligible=data.dropna(subset=['MENTHLTH','SLEPTIM1'])
    groups=eligible.groupby('sleep_group',observed=True).MENTHLTH.agg(['count','sum'])
    result={'rows':rows,'chunks':chunks,'selected_record_hash':h.hexdigest(),'raw_blank_counts':{k:int(v) for k,v in blank.items()},'state_counts':{str(int(k)):int(v) for k,v in raw.groupby('_STATE').size().items()},'sleep_group_counts':groups['count'].astype(int).to_dict(),'sleep_group_sums':groups['sum'].astype(int).to_dict()}
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {'chunk_size':size,'elapsed_seconds':time.perf_counter()-start,'peak_rss_mb':peak/(1e6 if sys.platform=='darwin' else 1e3),'result':result}

def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',type=int);a=p.parse_args()
    if a.worker:
        print(json.dumps(worker(a.worker)));return
    runs=[];reference=None
    # Vary the order between trials; warm-cache timings do not measure cold-read performance.
    for trial,sizes in [(1,[10000,20000,40000]),(2,[40000,20000,10000])]:
        for size in sizes:
            proc=subprocess.run([sys.executable,__file__,'--worker',str(size)],capture_output=True,text=True,check=True)
            if proc.stderr: raise RuntimeError(proc.stderr)
            r=json.loads(proc.stdout); value=r.pop('result'); chunks=value.pop('chunks')
            if reference is None: reference=value
            assert value==reference,'Block-size-dependent summaries or state coverage'
            r.update(trial=trial,rows=value['rows'],chunks=chunks,all_results_equal=True);runs.append(r)
            print(json.dumps(r),flush=True)
    pd.DataFrame(runs).to_csv(T/'chunk_benchmark.csv',index=False)
    json_write(T/'benchmark_reference.json',reference)
    json_write(T/'compute_environment.json',{'python':platform.python_version(),'platform':platform.platform(),'machine':platform.machine(),'logical_cpu_count':os.cpu_count(),'measurement':'Fresh Python subprocess per run; ru_maxrss is lifetime peak resident set including interpreter and imports; decimal MB. Elapsed time covers read, raw blank counting, selected-field hashing, retention, cleaning and aggregation; excludes startup/import time. Main duplicate audit and PDF generation are outside benchmark scope. No disk-cache flush; results are local measurements, not a global optimum.','chunk_sizes':[10000,20000,40000],'repetitions':2,'default_chunk_size':10000})
if __name__=='__main__':main()
