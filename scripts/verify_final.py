"""Check final-method outputs against raw-derived records and numeric identities."""
from datetime import datetime, timezone
import hashlib
import json
import re

import numpy as np
import pandas as pd
from PIL import Image
from pypdf import PdfReader
from scipy.stats import norm
from threadpoolctl import threadpool_limits

from common import HERE, T, digest, json_write
from mining_common import load_clean_data, split_rows
from svd_analysis import PredictorPreprocessor, PREDICTORS, projection_metrics


def fingerprint(indices):
    return hashlib.sha256(np.sort(np.asarray(indices, dtype='<i8')).tobytes()).hexdigest()


def main():
    data = load_clean_data()
    checks = []
    kde = json.loads((T / 'kde_metadata.json').read_text())
    valid = data.dropna(subset=['_BMI5', 'MENTHLTH'])
    assert len(valid) == kde['eligible_rows']
    train_ids, validation_ids = split_rows(valid, seed=kde['split_seed'])
    assert fingerprint(train_ids) == kde['split_fingerprints']['train_sha256']
    assert fingerprint(validation_ids) == kde['split_fingerprints']['validation_sha256']
    groups = {
        '0 days': valid.MENTHLTH.eq(0),
        '1-13 days': valid.MENTHLTH.between(1, 13),
        '14-30 days': valid.MENTHLTH.between(14, 30),
    }
    summaries = pd.read_csv(T / 'kde_group_summary.csv').set_index('group')
    curves = pd.read_csv(T / 'kde_curves.csv')
    metrics = pd.read_csv(T / 'kde_bandwidth_metrics.csv')
    for group, mask in groups.items():
        values = valid.loc[mask, '_BMI5'].to_numpy()
        row = summaries.loc[group]
        assert row.n == len(values)
        assert np.isclose(row.mean_bmi, values.mean())
        assert np.isclose(row.median_bmi, np.median(values))
        choices = metrics.loc[metrics.group.eq(group)]
        assert choices.selected.sum() == 1
        best = choices.loc[choices.validation_mean_log_density.idxmax()]
        assert best.selected and best.bandwidth == row.selected_bandwidth
        assert int(best.train_n) + int(best.validation_n) == len(values)
        for bandwidth in [0.5, 1.0, 2.0]:
            curve = curves.loc[curves.group.eq(group) & curves.bandwidth.eq(bandwidth)]
            assert np.isfinite(curve[['bmi', 'density']].to_numpy()).all()
            assert curve.density.ge(0).all() and curve.bmi.diff().iloc[1:].gt(0).all()
            assert abs(np.trapezoid(curve.density, curve.bmi) - 1) < 1e-5
            # Independent SciPy evaluation: one Gaussian for every actual row,
            # not the compressed-frequency implementation used to generate CSVs.
            positions = [int(np.abs(curve.bmi.to_numpy() - target).argmin()) for target in [20, 30, 45]]
            sample = curve.iloc[positions]
            direct = norm.pdf(sample.bmi.to_numpy()[:, None], loc=values[None, :], scale=bandwidth).mean(axis=1)
            np.testing.assert_allclose(sample.density, direct, rtol=1e-10, atol=1e-12)
    checks.extend(['kde_raw_sample_counts_and_split_fingerprints',
                   'nine_kde_unit_area_checks', 'kde_matches_direct_per_record_scipy_evaluation',
                   'kde_bandwidth_selection_matches_validation_scores'])

    svd = json.loads((T / 'svd_metadata.json').read_text())
    eligible = data.loc[data.SLEPTIM1.notna()]
    train_ids, holdout_ids = split_rows(eligible, seed=svd['seed'])
    training, holdout = eligible.loc[train_ids], eligible.loc[holdout_ids]
    assert len(eligible) == svd['eligible_rows']
    assert len(training) == svd['train_rows'] and len(holdout) == svd['holdout_rows']
    assert set(svd['input_fields']) == set(PREDICTORS)
    assert not set(PREDICTORS) & {'MENTHLTH', '_MENT14D', '_STATE', 'SEQNO'}
    prep = PredictorPreprocessor().fit(training)
    saved_prep = pd.read_csv(T / 'svd_preprocessing.csv').set_index('variable')
    assert saved_prep.loc['_BMI5', 'train_median'] == training._BMI5.median()
    for variable in PREDICTORS:
        assert saved_prep.loc[variable, 'train_missing_n'] == training[variable].isna().sum()
        assert saved_prep.loc[variable, 'holdout_missing_n'] == holdout[variable].isna().sum()
    for variable in ['SLEPTIM1', '_BMI5']:
        values = training[variable].fillna(training._BMI5.median())
        assert np.isclose(saved_prep.loc[variable, 'train_mean'], values.mean())
        assert np.isclose(saved_prep.loc[variable, 'train_scale'], values.std(ddof=0))
    names = prep.feature_names()
    loadings = pd.read_csv(T / 'svd_loadings.csv')
    components = loadings.pivot(index='component', columns='feature', values='loading').reindex(columns=names).to_numpy()
    assert components.shape == (len(names), len(names))
    np.testing.assert_allclose(components @ components.T, np.eye(len(names)), atol=1e-10)
    dimension = pd.read_csv(T / 'svd_dimension_metrics.csv')
    with threadpool_limits(limits=1):
        actual = projection_metrics(prep.transform(holdout), components)
    for metric, values in actual.items():
        np.testing.assert_allclose(dimension[f'holdout_{metric}'], values, rtol=1e-7, atol=1e-7)
    for sample in ['train', 'holdout']:
        for metric in ['cumulative_variance', 'energy_retained']:
            values = dimension[f'{sample}_{metric}'].to_numpy()
            assert np.isfinite(values).all() and (values >= -1e-8).all() and (values <= 1+1e-8).all()
            assert (np.diff(values) >= -1e-8).all()
        np.testing.assert_allclose(dimension[f'{sample}_relative_error'] ** 2,
                                   1 - dimension[f'{sample}_energy_retained'], atol=1e-10)
    first = int(dimension.loc[dimension.train_cumulative_variance.ge(.9), 'components'].iloc[0])
    assert first == svd['selected_components'] and svd['threshold_met']
    selected = dimension.set_index('components').loc[first]
    assert np.isclose(selected.holdout_relative_error, svd['selected_holdout_relative_error'])
    coverage = pd.read_csv(T / 'svd_split_coverage.csv').set_index('state_fips')
    for column, sample in [('eligible_n', eligible), ('train_n', training), ('holdout_n', holdout)]:
        counts = sample.groupby('_STATE').size().reindex(coverage.index)
        np.testing.assert_array_equal(counts, coverage[column])
    assert abs(svd['explicit_reconstruction_error'] - svd['projection_identity_error']) < 1e-9
    sensitivity = pd.read_csv(T / 'svd_sensitivity.csv').set_index('scenario')
    assert sensitivity.loc['baseline_complete_holdout', 'n_eval'] == sensitivity.loc['complete_training_complete_holdout', 'n_eval']
    checks.extend(['svd_training_only_preprocessing_and_sample_counts', 'svd_saved_basis_orthonormal',
                   'svd_saved_basis_reproduces_all_holdout_metrics', 'svd_variance_and_energy_are_consistent',
                   'svd_smallest_training_threshold_dimension', 'svd_jurisdiction_split_coverage',
                   'svd_explicit_reconstruction_identity', 'missingness_comparison_same_evaluation_rows'])

    for name, extra in [('sleep_activity', []), ('sleep_activity_by_age', ['age_group']),
                        ('sleep_activity_by_income', ['income_group'])]:
        table = pd.read_csv(T / f'{name}.csv')
        required = ['MENTHLTH', 'sleep_group', 'EXERANY2'] + extra
        assert table.n.sum() == data[required].notna().all(axis=1).sum()
        for _, row in table.iterrows():
            mask = data.sleep_group.eq(row.sleep_group) & data.EXERANY2.eq(row.EXERANY2)
            for field in extra:
                mask &= data[field].eq(row[field])
            outcome = data.loc[mask, 'MENTHLTH'].dropna()
            assert len(outcome) == row.n and outcome.sum() == row.sum_days
            assert np.isclose(outcome.mean(), row.mean_days)
    checks.append('activity_results_recounted_with_group_specific_denominators')

    report = PdfReader(HERE / 'documents' / 'final_report.pdf')
    pages = [p.extract_text() or '' for p in report.pages]
    appendix_starts = [i for i, text in enumerate(pages) if re.search(r'Appendix\s+[A-Z]', text[:250])]
    body_pages = appendix_starts[0] if appendix_starts else len(pages)
    assert 1 <= body_pages <= 6, f'Final-report body has {body_pages} pages.'
    text = '\n'.join(pages)
    for term in ['Introduction', 'Exploratory', 'KDE', 'SVD', 'Discussion', 'AI']:
        assert term.lower() in text.lower(), f'Missing report section: {term}'
    assert not re.search(r'[\u3400-\u9fff]', text)
    urls = [str(a.get_object().get('/A', {}).get('/URI', '')) for page in report.pages for a in page.get('/Annots', [])]
    assert any('github.com/LindseyZ1205/CS-6220_Data-Mining_Semester_Project' in url for url in urls)
    assert any('cdc.gov/brfss' in url for url in urls)
    for name in ['kde_bmi.png', 'svd_evaluation.png', 'svd_loadings.png', 'sleep_activity.png']:
        with Image.open(HERE / 'figures' / name) as image:
            image.verify()
    checks.extend(['english_final_report_body_at_most_six_pages', 'report_has_repo_and_data_links',
                   'new_figure_files_are_valid'])
    paths = [p for folder in ['scripts', 'tests', 'tables', 'figures', 'documents']
             for p in (HERE / folder).iterdir() if p.is_file()
             and p.name not in ['verification.json', 'final_verification.json']]
    result = {'checked_utc': datetime.now(timezone.utc).isoformat(), 'all_checks_passed': True,
              'source_rows': len(data), 'kde_rows': len(valid), 'svd_rows': len(eligible),
              'report_body_pages': body_pages, 'report_total_pages': len(pages), 'checks': checks,
              'scope': 'Numerical and artifact verification, not grading approval or evidence of independent student authorship.',
              'file_sha256': {str(p.relative_to(HERE)): digest(p) for p in sorted(paths)}}
    json_write(T / 'final_verification.json', result)
    print(f'Final checks passed: {len(checks)} checks; report body {body_pages} pages.')


if __name__ == '__main__':
    main()
