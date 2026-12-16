import unittest

from rims_control import AdaptiveRIMSCutoff


class AdaptiveRIMSCutoffTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = AdaptiveRIMSCutoff(
            near_target_delta_c=5.0,
            cold_mash_delta_c=15.0,
            full_warmup_error_c=10.0,
            hysteresis_c=1.0,
        )

    def test_interpolates_between_tuned_thresholds(self):
        near_cutoff, _ = self.cutoff.update(60.0, 60.0, 60.0, 95.0)
        middle_cutoff, _ = self.cutoff.update(60.0, 60.0, 65.0, 95.0)
        cold_cutoff, _ = self.cutoff.update(60.0, 60.0, 70.0, 95.0)

        self.assertEqual(near_cutoff, 65.0)
        self.assertEqual(middle_cutoff, 70.0)
        self.assertEqual(cold_cutoff, 75.0)

    def test_cutoff_is_capped_by_hard_limit(self):
        cutoff, _ = self.cutoff.update(85.0, 90.0, 95.0, 90.0)

        self.assertEqual(cutoff, 90.0)

    def test_limiter_uses_hysteresis_before_releasing(self):
        _, limited = self.cutoff.update(60.0, 76.0, 70.0, 95.0)
        _, still_limited = self.cutoff.update(60.0, 74.5, 70.0, 95.0)
        _, released = self.cutoff.update(60.0, 74.0, 70.0, 95.0)

        self.assertTrue(limited)
        self.assertTrue(still_limited)
        self.assertFalse(released)

    def test_rejects_reversed_thresholds(self):
        with self.assertRaises(ValueError):
            AdaptiveRIMSCutoff(near_target_delta_c=10, cold_mash_delta_c=5,
                               full_warmup_error_c=10, hysteresis_c=1)


if __name__ == "__main__":
    unittest.main()
