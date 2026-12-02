import unittest

from data.manual_quote_check import assess_manual_quote_context


class ManualQuoteContextTests(unittest.TestCase):
    def test_flags_old_quote_wide_spread_and_high_volatility(self):
        result = assess_manual_quote_context(
            quote_age_minutes=20,
            spread_pct=2.0,
            volatility_pct=30,
        )
        self.assertEqual(result["status"], "REVISAR")
        self.assertIn("MANUAL_QUOTE_OLD", result["flags"])
        self.assertIn("SPREAD_ABOVE_REFERENCE_LIMIT", result["flags"])
        self.assertIn("VOLATILITY_ABOVE_REFERENCE_LIMIT", result["flags"])

    def test_clean_inputs_still_never_authorize(self):
        result = assess_manual_quote_context(
            quote_age_minutes=2,
            spread_pct=0.2,
            volatility_pct=10,
        )
        self.assertEqual(result["status"], "SIN_ALERTAS_INFORMATIVAS")
        self.assertFalse(result["authorization"])
        self.assertFalse(result["quote_is_provider_verified"])

    def test_missing_inputs_are_reported(self):
        result = assess_manual_quote_context(
            quote_age_minutes=None,
            spread_pct=0.2,
            volatility_pct=None,
        )
        self.assertIn("QUOTE_AGE_MINUTES_UNAVAILABLE", result["flags"])
        self.assertIn("VOLATILITY_PCT_UNAVAILABLE", result["flags"])
        self.assertFalse(result["authorization"])

    def test_numeric_strings_are_normalized_safely(self):
        result = assess_manual_quote_context(
            quote_age_minutes="20",
            spread_pct="0.2",
            volatility_pct="10",
        )
        self.assertIn("MANUAL_QUOTE_OLD", result["flags"])

    def test_rejects_invalid_values_and_limits(self):
        for invalid in (-1, float("nan"), float("inf")):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    assess_manual_quote_context(
                        quote_age_minutes=invalid,
                        spread_pct=0.2,
                        volatility_pct=10,
                    )
        with self.assertRaises(ValueError):
            assess_manual_quote_context(
                quote_age_minutes=1,
                spread_pct=0.2,
                volatility_pct=10,
                max_spread_pct=-0.1,
            )


if __name__ == "__main__":
    unittest.main()
