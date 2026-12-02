import unittest

from data.quote_analysis import compare_executable_quotes


class ExecutableQuoteComparisonTests(unittest.TestCase):
    def test_calculates_buy_premium_sell_discount_and_spread(self):
        result = compare_executable_quotes(
            official_trm=4000,
            platform_buy_cop_per_usd=4100,
            platform_sell_cop_per_usd=3900,
        )
        self.assertAlmostEqual(result["buy_premium_vs_trm_pct"], 2.5)
        self.assertAlmostEqual(result["sell_discount_vs_trm_pct"], -2.5)
        self.assertAlmostEqual(result["platform_spread_cop"], 200)
        self.assertAlmostEqual(result["platform_spread_pct_midpoint"], 5.0)

    def test_equal_quotes_have_zero_spread(self):
        result = compare_executable_quotes(
            official_trm=4000,
            platform_buy_cop_per_usd=4000,
            platform_sell_cop_per_usd=4000,
        )
        self.assertEqual(result["platform_spread_pct_midpoint"], 0)

    def test_rejects_inverted_buy_sell_quotes(self):
        with self.assertRaises(ValueError):
            compare_executable_quotes(
                official_trm=4000,
                platform_buy_cop_per_usd=3900,
                platform_sell_cop_per_usd=4100,
            )

    def test_rejects_non_finite_or_non_positive_values(self):
        for invalid in (0, -1, float("nan"), float("inf")):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    compare_executable_quotes(
                        official_trm=invalid,
                        platform_buy_cop_per_usd=4100,
                        platform_sell_cop_per_usd=3900,
                    )


if __name__ == "__main__":
    unittest.main()
