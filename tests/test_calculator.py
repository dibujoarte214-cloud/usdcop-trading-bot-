import unittest

from data.calculator import calculate_spot_round_trip, required_sell_price_for_target_return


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

    def test_rejects_nan_and_infinite_inputs(self):
        field_names = (
            "cop_invested",
            "buy_cop_per_usd",
            "sell_cop_per_usd",
            "buy_fee_pct",
            "sell_fee_pct",
            "buy_fixed_cop",
            "sell_fixed_cop",
        )
        for invalid in (float("nan"), float("inf"), float("-inf")):
            for field_name in field_names:
                with self.subTest(value=invalid, field=field_name):
                    arguments = {
                        "cop_invested": 100000,
                        "buy_cop_per_usd": 4000,
                        "sell_cop_per_usd": 4100,
                        "buy_fee_pct": 0,
                        "sell_fee_pct": 0,
                        "buy_fixed_cop": 0,
                        "sell_fixed_cop": 0,
                    }
                    arguments[field_name] = invalid
                    with self.assertRaises(ValueError):
                        calculate_spot_round_trip(**arguments)


    def test_required_sell_price_reaches_target_net_return(self):
        target_price = required_sell_price_for_target_return(
            100000, 4000, 5, buy_fee_pct=1, sell_fee_pct=1,
            buy_fixed_cop=500, sell_fixed_cop=300,
        )
        result = calculate_spot_round_trip(
            100000, 4000, target_price, buy_fee_pct=1, sell_fee_pct=1,
            buy_fixed_cop=500, sell_fixed_cop=300,
        )
        self.assertAlmostEqual(result["net_return_pct"], 5.0)

    def test_required_sell_price_rejects_invalid_target_and_fees(self):
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, -100)
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, 5, sell_fee_pct=100)
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, 5, buy_fixed_cop=100000)


if __name__ == "__main__":
    unittest.main()
