"""Checks for the missingness cutoff and interpolation semantics requested."""

from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from prepare_analysis import filter_and_interpolate


class PreparationTests(unittest.TestCase):
    def test_exactly_twenty_percent_is_retained_before_imputation(self):
        frame = pd.DataFrame({"keep": [1., np.nan, 3., 4., 5.],
                              "drop": [1., np.nan, np.nan, 4., 5.]},
                             index=pd.date_range("2020-01-01", periods=5, freq="MS"))
        original = frame.copy(deep=True)
        filled, mask, audit = filter_and_interpolate(frame, 0.2)
        self.assertEqual(list(filled.columns), ["keep"])
        self.assertEqual(filled.iloc[1, 0], 2.)
        self.assertEqual(int(mask.sum().sum()), 1)
        self.assertEqual(int(audit.loc["drop", "missing_months"]), 2)
        pd.testing.assert_frame_equal(frame, original)

    def test_multimonth_gap_uses_equal_months_and_preserves_observations(self):
        # February has fewer days; the requested monthly linear interpolation
        # still advances by one price unit per month.
        frame = pd.DataFrame({"price": [10., np.nan, np.nan, 13.]},
                             index=pd.date_range("2020-01-01", periods=4, freq="MS"))
        filled, _, _ = filter_and_interpolate(frame, 0.5)
        np.testing.assert_array_equal(filled["price"].to_numpy(), [10., 11., 12., 13.])

    def test_leading_and_trailing_gaps_are_not_filled(self):
        frame = pd.DataFrame({"price": [np.nan, 2., np.nan, 6., np.nan]},
                             index=pd.date_range("2020-01-01", periods=5, freq="MS"))
        filled, mask, audit = filter_and_interpolate(frame, 0.6)
        self.assertTrue(pd.isna(filled.iloc[0, 0]))
        self.assertTrue(pd.isna(filled.iloc[-1, 0]))
        self.assertEqual(filled.iloc[2, 0], 4.)
        self.assertEqual(int(mask.sum().sum()), 1)
        self.assertEqual(int(audit.loc["price", "remaining_missing_months"]), 2)

    def test_nonconsecutive_calendar_is_rejected(self):
        frame = pd.DataFrame({"price": [1., 3.]},
                             index=pd.to_datetime(["2020-01-01", "2020-03-01"]))
        with self.assertRaisesRegex(ValueError, "complete, increasing"):
            filter_and_interpolate(frame, 0.2)


if __name__ == "__main__":
    unittest.main()
