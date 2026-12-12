"""Reuse audited records and reproducible jurisdiction-stratified splits."""
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from common import FIELDS, ROOT, T, clean, digest, key_issues, source


def load_clean_data(chunk_size=10000):
    """Load the exact release audited by analyze.py; keep source-row indices.

    The audit is a prerequisite, not a new duplicate policy. Raw inputs and
    respondent-level matrices remain local and are never exported by this module.
    """
    if chunk_size < 1:
        raise ValueError('chunk_size must be positive')
    required = ['source_manifest.json', 'analysis_metadata.json', 'record_decisions.csv']
    if any(not (T / name).exists() for name in required):
        raise ValueError('Run scripts/analyze.py before the course-method analysis.')
    manifest = json.loads((T / 'source_manifest.json').read_text())
    xpt = source()
    for name, expected in manifest['inputs'].items():
        path = xpt if name.rstrip().lower().endswith('.xpt') else ROOT / name
        if digest(path) != expected['sha256']:
            raise ValueError('Input release changed. Run scripts/analyze.py to audit it first.')
    frames = []
    with pd.read_sas(xpt, format='xport', chunksize=chunk_size) as reader:
        for chunk in reader:
            frames.append(chunk[FIELDS].copy())
    raw = pd.concat(frames, ignore_index=True)
    raw['SEQNO'] = raw.SEQNO.map(
        lambda x: x.decode('ascii').strip() if isinstance(x, bytes) else x
    )
    metadata = json.loads((T / 'analysis_metadata.json').read_text())
    if len(raw) != metadata['original_records']:
        raise ValueError('Row count differs from the audited input.')
    decisions = pd.read_csv(T / 'record_decisions.csv')
    if not decisions.empty:
        if decisions.action.ne('drop_exact_duplicate').any():
            raise ValueError('Resolve record-review decisions before analysis.')
        raw = raw.drop(index=decisions.source_row.astype(int).to_numpy() - 1)
    conflict, incomplete = key_issues(raw)
    if conflict.any() or incomplete.any() or len(raw) != metadata['retained_rows']:
        raise ValueError('Retained record keys do not match the completed audit.')
    return clean(raw)


def split_rows(frame, seed=6220):
    """Return source-row LABELS for 80/20 train/evaluation sets, not positions.

    Jurisdiction proportions are approximately preserved within the eligible
    sample. These are record splits; no stable longitudinal person ID is assumed.
    KDE calls its evaluation part validation when it selects bandwidth from it.
    """
    if not frame.index.is_unique or frame['_STATE'].isna().any():
        raise ValueError('A unique row index and observed jurisdiction are required.')
    train, evaluation = train_test_split(
        frame.index.to_numpy(), test_size=0.2, random_state=seed,
        stratify=frame['_STATE'].to_numpy(),
    )
    if np.intersect1d(train, evaluation).size:
        raise AssertionError('Training and evaluation records overlap.')
    return train, evaluation
