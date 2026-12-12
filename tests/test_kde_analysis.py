"""Numerical checks for the exact weighted KDE implementation."""
import sys
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from kde_analysis import empirical_masses, gaussian_log_density, mental_health_groups


class GaussianKDETests(unittest.TestCase):
    def test_frequency_compression_matches_one_kernel_per_row(self):
        data = np.array([20.0, 20.0, 20.0, 25.0, 30.0, 30.0])
        grid = np.array([0.0, 20.0, 22.0, 30.0, 60.0])
        centers, counts = empirical_masses(data)
        for bandwidth in (0.5, 1.0, 2.0):
            expected = np.exp(-0.5 * ((grid[:, None] - data) / bandwidth) ** 2).mean(axis=1)
            expected /= bandwidth * np.sqrt(2 * np.pi)
            actual = np.exp(gaussian_log_density(grid, centers, counts, bandwidth, block_size=2))
            np.testing.assert_allclose(actual, expected, rtol=1e-13, atol=1e-300)

    def test_unit_area_and_finite_far_tail_log_density(self):
        centers, counts = empirical_masses([20.0, 20.0, 25.0])
        grid = np.linspace(0, 45, 9001)
        density = np.exp(gaussian_log_density(grid, centers, counts, 2.0))
        self.assertAlmostEqual(float(np.trapezoid(density, grid)), 1.0, places=10)
        self.assertTrue(np.isfinite(gaussian_log_density([1e5], centers, counts, 0.5)).all())

    def test_response_group_boundaries(self):
        grouped = mental_health_groups(pd.Series([0, 1, 13, 14, 30, np.nan]))
        self.assertEqual(grouped.iloc[:5].astype(str).tolist(),
                         ["0 days", "1-13 days", "1-13 days", "14-30 days", "14-30 days"])
        self.assertTrue(pd.isna(grouped.iloc[-1]))

    def test_invalid_bandwidth_rejected(self):
        with self.assertRaises(ValueError):
            gaussian_log_density([20], [20], [1], 0)


if __name__ == "__main__":
    unittest.main()
