import unittest

from data.calculator import calculate_spot_round_trip


class SpotCalculatorTests(unittest.TestCase):
    def test_no_fees_and_equal_prices_break_even(self):
        result = calculate_spot_round_trip(100000, 4000, 4000)
        self.assertAlmostEqual(result["usd_received"], 25)
        self.assertAlmostEqual(result["cop_proceeds"], 100000)
        self.assertAlmostEqual(result["net_pnl"], 0)
        self.assertAlmostEqual(result["break_even_sell_price"], 4000)

    def test_buy_and_sell_fees_reduce_result(self):
        result = calculate_spot_round_trip(
            100000, 4000, 4100, buy_fee_pct=1, sell_fee_pct=1
        )
        self.assertLess(result["cop_proceeds"], 102500)
        self.assertGreater(result["break_even_sell_price"], 4000)

    def test_fixed_fees_are_deducted(self):
        result = calculate_spot_round_trip(
            100000, 4000, 4000, buy_fixed_cop=1000, sell_fixed_cop=500
        )
        self.assertAlmostEqual(result["usd_received"], 24.75)
        self.assertAlmostEqual(result["cop_proceeds"], 98500)

    def test_rejects_percentage_fee_of_100_or_more(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, buy_fee_pct=100)

    def test_rejects_fixed_buy_fee_equal_to_capital(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, buy_fixed_cop=100000)

    def test_rejects_negative_cost(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, sell_fixed_cop=-1)


if __name__ == "__main__":
    unittest.main()
