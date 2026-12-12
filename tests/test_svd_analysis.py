"""Checks for leakage prevention and the sparse reconstruction calculation."""
import sys
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from svd_analysis import CATEGORICAL, PredictorPreprocessor, projection_metrics


class SVDChecks(unittest.TestCase):
    def test_training_only_preprocessing(self):
        training = pd.DataFrame({"SLEPTIM1": [6., 7., 8.], "_BMI5": [20., 30., np.nan]})
        for name in CATEGORICAL:
            training[name] = [1., 2., np.nan]
        prep = PredictorPreprocessor().fit(training)
        before = prep.transform(training).toarray()
        mean, scale = prep.scaler.mean_.copy(), prep.scaler.scale_.copy()
        holdout = training.iloc[[0]].copy()
        holdout["SLEPTIM1"] = 10000.
        holdout["_BMI5"] = np.nan
        holdout["INCOME3"] = 999.
        transformed = prep.transform(holdout).toarray()
        self.assertEqual(prep.bmi_median, 25.)
        np.testing.assert_array_equal(prep.scaler.mean_, mean)
        np.testing.assert_array_equal(prep.scaler.scale_, scale)
        np.testing.assert_array_equal(prep.transform(training).toarray(), before)
        self.assertEqual(transformed[0, 2], 1.)
        self.assertNotIn("INCOME3_999", prep.feature_names())
        income_columns = [i for i, name in enumerate(prep.feature_names()) if name.startswith("INCOME3_")]
        self.assertEqual(transformed[0, income_columns].sum(), 0.)
        self.assertNotIn("MENTHLTH", " ".join(prep.feature_names()))

    def test_projection_identity_and_variance(self):
        dense = np.array([[1., 2., 0.], [3., 1., 1.], [0., 4., 1.], [2., 3., 0.]])
        _, _, directions = np.linalg.svd(dense, full_matrices=False)
        metrics = projection_metrics(sparse.csr_matrix(dense), directions)
        for rank in range(1, 4):
            scores = dense @ directions[:rank].T
            explicit = np.linalg.norm(dense - scores @ directions[:rank]) / np.linalg.norm(dense)
            variance = scores.var(axis=0).sum() / dense.var(axis=0).sum()
            self.assertAlmostEqual(metrics["relative_error"][rank - 1], explicit, places=7)
            self.assertAlmostEqual(metrics["cumulative_variance"][rank - 1], variance, places=10)

    def test_missing_sleep_is_not_imputed(self):
        training = pd.DataFrame({"SLEPTIM1": [6., np.nan], "_BMI5": [20., 30.]})
        for name in CATEGORICAL:
            training[name] = 1.
        with self.assertRaises(ValueError):
            PredictorPreprocessor().fit(training)


if __name__ == "__main__":
    unittest.main()
