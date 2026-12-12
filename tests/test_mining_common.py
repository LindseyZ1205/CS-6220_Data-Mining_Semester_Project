"""Check that evaluation splits keep identities and jurisdictions intact."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mining_common import split_rows


class SplitTests(unittest.TestCase):
    def test_source_labels_disjoint_complete_and_reproducible(self):
        frame = pd.DataFrame({'_STATE': [1] * 40 + [2] * 60}, index=np.arange(100) * 3 + 9)
        train, holdout = split_rows(frame)
        self.assertEqual(set(train) | set(holdout), set(frame.index))
        self.assertFalse(set(train) & set(holdout))
        self.assertEqual(frame.loc[holdout, '_STATE'].value_counts().to_dict(), {2: 12, 1: 8})
        again, _ = split_rows(frame)
        np.testing.assert_array_equal(train, again)


if __name__ == '__main__':
    unittest.main()
